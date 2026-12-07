import contextvars
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

from . import _forksrv


class FxError(ValueError):
    """The complete fxsim refusal is available as .detail."""
    def __init__(self, code, where, message, **extra):
        self.code, self.where, self.message = code, where, message
        self.detail = dict(code=code, where=where, message=message, **extra)
        super().__init__(f"Error using fxsim at {where} [{code}]\n{message}")


def require(condition, where, message, code="UNSUPPORTED"):
    if not condition:
        raise FxError(code, where, message)


def options(args, kwargs, where):
    require(len(args) % 2 == 0, where, "Expected parameter name/value pairs.", "BAD_PARAM")
    values = dict(kwargs)
    for key, value in zip(args[::2], args[1::2]):
        require(isinstance(key, str) and key not in values, where,
                f"Invalid or duplicate parameter {key!r}.", "BAD_PARAM")
        values[key] = value
    return values


def root():
    configured = os.environ.get("FXSIM_ROOT")
    choices = [Path(configured)] if configured else [Path(__file__).absolute().parents[1], Path.cwd(), Path(__file__).resolve().parents[1]]
    for path in choices:
        if (path / "engine/fxgraph").is_file() and (path / "ref/fxcore.py").is_file():
            return path.resolve()
    raise FxError("ENGINE_NOT_FOUND", "FXSIM_ROOT", "Set FXSIM_ROOT to the writable fxsim directory.")


@lru_cache(maxsize=2)
def core(tree):
    spec = importlib.util.spec_from_file_location("_fxsim_core", tree / "ref/fxcore.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def needs_step_count(reply):
    return (reply.get("code") == "BAD_PARAM" and reply.get("where") == "stop_time"
            and reply.get("message", "").removeprefix("engine: ") == "only for multirate designs (use nsteps)")


def prestart(source):
    """Start the engine servers a script's text will need, together (start-up timing only)."""
    _forksrv.prestart(root(), source)


def run(tool, request, *, memory=False, probe_horizon=False):
    tree = root()
    try:
        payload = json.dumps(request, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise FxError("BAD_INPUT", tool, str(exc)) from exc
    # The engine reports not-yet-supported 1-D Lookup hits on a pipe instead of refusing: the operation that asked for
    # the run refuses only where it gives its own answer or writes its own files (gate), so that any other refusal on
    # the way comes first, unchanged.
    hits_r, hits_w = os.pipe()
    try:
        env = dict(os.environ, FXSIM_LOOKUP_HITS_FD=str(hits_w), FXSIM_MEMORY_IO=str(int(memory)))
        # a freshly forked child of this session's pre-imported server for the tool, else a fresh process
        p = _forksrv.run(tree, tool, payload, hits_w, env) or \
            subprocess.run([sys.executable, "-I", "-B", str(tree / "engine" / tool)], cwd=tree,
                           input=payload, text=True, capture_output=True, pass_fds=(hits_w,), env=env)
    finally:
        os.close(hits_w)
        with os.fdopen(hits_r, "rb") as f:
            reported = f.read().decode("utf-8", "replace")
    try:
        reply = json.loads(p.stdout)
    except ValueError:
        raise FxError("ENGINE_FAILED", tool, p.stderr.strip() or f"Invalid response (exit {p.returncode}).")
    entry = reply.pop("_facade_log", None)
    if entry and not memory and not (probe_horizon and needs_step_count(reply)):
        logs = OPERATION_LOGS.get()
        if logs is None:
            _append_log(entry)
        else:
            logs.append(entry)
    if reply.get("status") == "error":
        raise FxError(**reply)
    require(p.returncode == 0 and reply.get("status") == "ok", tool, "Incomplete engine response.", "ENGINE_FAILED")
    hits = LOOKUP_HITS.get()
    for line in reported.splitlines():   # hits of an answered run only, into the calling operation's own record
        for where, message in json.loads(line):
            if hits is not None:
                hits.append((where, message, hashlib.sha256(payload.encode("utf-8")).hexdigest()))
    return reply


# the engine's next_step for this refusal (engine/fxgraph_lib.py LOOKUP_NEXT_STEP)
LOOKUP_NEXT_STEP = ("refused, not answered: this 1-D Lookup Table configuration is not supported yet; report where + "
                    "message if the design needs it")
# (where, message, engine input_sha256) of the answered engine runs of the operation running in this context: each
# outermost public call has its own list (a context variable: concurrent calls in other threads do not see it); a
# nested public call takes part in its caller's list
LOOKUP_HITS = contextvars.ContextVar("fxsim_lookup_hits", default=None)


OPERATION_LOGS = contextvars.ContextVar("fxsim_operation_logs", default=None)


def _append_log(entry):
    path, line = entry
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a") as f:
            f.write(line)
    except OSError:
        pass


def operation(fn):
    """A public operation: the lookup hits it collects are its own (gate)."""
    from functools import wraps

    @wraps(fn)
    def run_operation(*args, **kwargs):
        if LOOKUP_HITS.get() is not None:   # nested in a public call: its caller's record
            return fn(*args, **kwargs)
        token = LOOKUP_HITS.set([])
        logs = []
        log_token = OPERATION_LOGS.set(logs)
        try:
            result = fn(*args, **kwargs)
            for entry in logs:
                _append_log(entry)
            return result
        finally:
            OPERATION_LOGS.reset(log_token)
            LOOKUP_HITS.reset(token)
    return run_operation


def pending():
    """Whether the operation running in this context has a not-yet-supported 1-D Lookup hit (gate will refuse)."""
    return bool(LOOKUP_HITS.get())


def gate():
    """Called where an operation is about to give its answer or write its files, after all its own checks: an engine
    answer of the operation that involved a not-yet-supported 1-D Lookup Table refuses it here."""
    hits = LOOKUP_HITS.get()
    if hits:
        where, message, sha = hits[0]
        raise FxError("UNSUPPORTED", where, message, status="error", input_sha256=sha, refusal_kind="not_supported",
                      next_step=LOOKUP_NEXT_STEP)
