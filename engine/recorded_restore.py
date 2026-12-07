"""Exact-design restoration of a short list of listed designs.

Each listed design was verified against Simulink with an earlier version of this engine, which matched it word for
word; those engine versions are kept read-only under engine/frozen_a/ and engine/frozen_b/ (their Python path only,
the files that path uses).  A request reaches one only when its design is the listed design text exactly: the same blocks with the same
parameters, each value the same JSON value character for character (no default filled in, no whitespace, number or
type spelling normalised -- MATLAB reads text in ways a normalisation can change, and a spelling the engine rejects
must keep its refusal), the same lines (in any order), the same hardware settings, the same input port types and the
same other top-level fields.  Input values, their length and the step count are the caller's; the frozen engine
checks them as the engine does.  The frozen engine runs the listed design text on the caller's inputs.  Anything
else -- one setting or one character away included -- never reaches it and gets this engine's own answer or refusal;
no rule of this engine is widened by the list.  Reachable through fxgraph JSON requests on engine python or auto; the
C engine refuses a listed design (after the frozen engine has checked the request), and the fxsim facade and fxexport
use this engine's own rules."""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN = {e: os.path.join(HERE, e) for e in ("frozen_a", "frozen_b")}   # earlier engine versions, read-only
_LIST = None
C_MESSAGE = ("this listed design is answered on its Python path only (no C-core form); "
             "use engine auto or python")
FREE_KEYS = ("engine", "detail", "inputs", "nsteps", "stop_time")   # the caller's run, not the design


def recorded():
    """digest -> {"id", "receipt", "engine", "design", "hw"} of the listed designs."""
    global _LIST
    if _LIST is None:
        with open(os.path.join(HERE, "recorded_restore.json")) as f:
            _LIST = json.load(f)
    return _LIST


def _exact(v):
    """A JSON value as its exact text (types kept apart: 1, 1.0, "1" and true all differ)."""
    return json.dumps(v, sort_keys=True, ensure_ascii=True, allow_nan=False)


def canonical(req):
    """The design part of a request as exact text, or None for anything but a plain JSON design request."""
    if not isinstance(req, dict):
        return None
    d = req.get("design")
    if not isinstance(d, dict) or set(d) != {"blocks", "lines"} or not isinstance(d["blocks"], dict) \
            or not isinstance(d["lines"], list):
        return None
    if not all(isinstance(b, dict) for b in d["blocks"].values()) or \
            not all(isinstance(ln, dict) for ln in d["lines"]):
        return None
    ins = req.get("inputs")
    if not isinstance(ins, dict) or not all(isinstance(v, dict) and set(v) == {"s", "wl", "fl", "ints"}
                                            for v in ins.values()):
        return None
    return dict(blocks={n: _exact(b) for n, b in d["blocks"].items()},
                lines=sorted(_exact(ln) for ln in d["lines"]),
                input_types={n: _exact([v["s"], v["wl"], v["fl"]]) for n, v in ins.items()},
                hw=_exact(req["hw"]) if "hw" in req else None,
                rest={k: _exact(v) for k, v in req.items() if k not in FREE_KEYS + ("design", "hw")})


def digest(req):
    c = canonical(req)
    return None if c is None else hashlib.sha256(json.dumps(c, sort_keys=True).encode()).hexdigest()


def match(req):
    """The listed entry a request's design matches (python / auto only), else None."""
    if not isinstance(req, dict) or req.get("engine", "auto") not in ("python", "auto") \
            or req.get("detail", "full") not in ("full", "summary"):
        return None
    try:
        dg = digest(req)
        return recorded().get(dg) if dg is not None else None
    except Exception:   # a request this module cannot read (or a missing list) is the engine's own business
        return None


def answer(req):
    """The frozen engine's reply for a listed design, else None (then the engine answers or refuses on its own)."""
    entry = match(req)
    if entry is None:
        return None
    wire = {k: req[k] for k in req if k not in ("engine", "detail", "design", "hw")}
    wire.update(design=entry["design"], engine="python")
    if entry.get("hw") is not None:
        wire["hw"] = entry["hw"]
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "FXGRAPH_RUNLOG": os.devnull,
           "FXGRAPH_ERRLOG": os.devnull, "PYTHONDONTWRITEBYTECODE": "1", "LC_ALL": "C"}
    try:
        root = FROZEN[entry["engine"]]
        p = subprocess.run([sys.executable, "-I", "-B", os.path.join(root, "engine", "fxgraph")], cwd=root,
                           input=json.dumps(wire) + "\n", text=True, capture_output=True, timeout=600, env=env)
        out = [ln for ln in p.stdout.splitlines() if ln.strip()]
        res = json.loads(out[0]) if len(out) == 1 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if not isinstance(res, dict) or res.get("status") != "ok":
        return None
    res.pop("input_sha256", None)
    res.setdefault("metrics", {})["restored_from_receipt"] = dict(design=entry["id"], receipt=entry["receipt"],
                                                                   engine="%s python path" % entry["engine"])
    return res
