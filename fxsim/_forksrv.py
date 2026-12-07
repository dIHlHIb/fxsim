"""Engine launches through a per-session, per-tool fork server (engine/fxzygote).

run(tree, tool, payload, hits_w, env) returns a subprocess.CompletedProcess equal to what
subprocess.run([sys.executable, "-I", "-B", engine/<tool>], cwd=tree, input=payload, text=True, capture_output=True,
pass_fds=(hits_w,), env=...) gives, or None when the server cannot take this request (the caller then launches a fresh
process, as before). Every request still runs in its own freshly forked process. A server is reused only while the
environment (apart from the two per-request variables), the interpreter, resource limits, umask, nice and every file
under engine/, ref/ and fxsim/ (inode, size, mtime, ctime) are what they were when it started; otherwise it is replaced.
Servers belong to this process only: the control channel is an inherited socketpair (no path in the file system) and
a server exits when this process closes it. FXSIM_FORK_SERVER=1 / 0 forces the servers on / off; unset, they
are on for Linux and macOS (see enabled())."""
import io
import json
import locale
import os
import selectors
import socket
import subprocess
import sys
import threading

PER_REQUEST = ("FXSIM_LOOKUP_HITS_FD", "FXSIM_MEMORY_IO")
_LOCK = threading.Lock()
_SERVERS = {}          # tool -> _Server
_DISABLED = {}         # tool -> the reason its server declined (fork unsafe) in this process


def _limits():
    try:
        import resource
        return tuple(resource.getrlimit(getattr(resource, n)) for n in sorted(dir(resource)) if n.startswith("RLIMIT_"))
    except ImportError:
        return ()


def _umask():
    m = os.umask(0)
    os.umask(m)
    return m


def _tree_stamp(tree):
    out = []
    for top in ("engine", "ref", "fxsim"):   # fxsim/: engine modules import fxsim._output_paths
        for dirpath, dirnames, filenames in os.walk(os.path.join(tree, top)):
            dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
            for f in sorted(filenames):
                if f.endswith(".pyc"):
                    continue
                st = os.stat(os.path.join(dirpath, f))
                out.append((dirpath, f, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns))
    return tuple(out)


def _fingerprint(tree):
    env = tuple(sorted((k, v) for k, v in os.environ.items() if k not in PER_REQUEST))
    return (str(tree), sys.executable, env, _limits(), _umask(), os.nice(0) if hasattr(os, "nice") else None,
            _tree_stamp(str(tree)))


class _Server:
    def __init__(self, tree, tool, fingerprint, wait=True):
        self.fingerprint = fingerprint
        parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        env = {k: v for k, v in os.environ.items() if k not in PER_REQUEST}
        self.proc = subprocess.Popen([sys.executable, "-I", "-B", os.path.join(str(tree), "engine", "fxzygote"), tool,
                                      str(child.fileno())], cwd=str(tree), env=env, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, pass_fds=(child.fileno(),))
        child.close()
        self.sock = parent
        self.reader = parent.makefile("rb")
        self.pending = True
        if wait:
            self.hello()

    def hello(self):
        """Read the server's ready line (a prestarted server is read only when its tool is first used)."""
        if self.pending:
            self.pending = False
            hello = self.reader.readline()
            info = json.loads(hello) if hello else {}
            self.ready = bool(info.get("ready"))
            self.reason = info.get("reason") or ("the server did not start" if not hello else "")
        return self.ready

    def close(self):
        try:
            self.sock.close()
        finally:
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def _server(tree, tool):
    fp = _fingerprint(tree)
    s = _SERVERS.get(tool)
    if s is not None and (s.fingerprint != fp or s.proc.poll() is not None):
        s.close()
        s = _SERVERS.pop(tool)
        s = None
    if s is None:
        s = _Server(tree, tool, fp)
        _SERVERS[tool] = s
    if not s.hello():
        s.close()
        _SERVERS.pop(tool, None)
        _DISABLED[tool] = s.reason
        return None
    return s


# Which tools a script will ask for, from its text: the servers of those tools start together, before the first
# request, so their start-up overlaps instead of adding up. Only start-up timing changes: every request still checks
# the fingerprint (a prestarted server built under other settings is replaced), and a server that did not start
# declines exactly as before.
_PRESTART = (("save_system", ("fxgraph", "fxexport", "fxslx")),
             ("sim(", ("fxgraph",)))


def prestart(tree, source):
    if not enabled() or not hasattr(socket, "send_fds"):
        return
    tools = []
    for marker, names in _PRESTART:
        if marker in source:
            tools += [t for t in names if t not in tools]
    if not tools:
        return
    with _LOCK:
        try:
            fp = None
            for tool in tools:
                if tool not in _SERVERS and tool not in _DISABLED:
                    fp = fp or _fingerprint(tree)
                    _SERVERS[tool] = _Server(tree, tool, fp, wait=False)
                    _trace(tool, "prestart")
        except OSError:      # the request path starts (or declines) the server as before
            return


def _text(data):
    # what subprocess.run(text=True) does with captured output: locale decoding, universal newlines
    return data.decode(locale.getpreferredencoding(False)).replace("\r\n", "\n").replace("\r", "\n")


def _trace(tool, what):
    path = os.environ.get("FXSIM_FORK_SERVER_TRACE")   # internal: lets the tests see which path a call took
    if path:
        with open(path, "a") as f:
            f.write("%s %s\n" % (tool, what))


def run(tree, tool, payload, hits_w, env):
    r = _run(tree, tool, payload, hits_w, env)
    _trace(tool, "server" if r is not None else ("declined: " + _DISABLED[tool] if tool in _DISABLED else "fallback"))
    return r


def enabled():
    """FXSIM_FORK_SERVER=1 / 0 forces the servers on / off. Unset: on for Linux (and WSL) and macOS, where a script
    that asks the engine many times saves the per-process start-up on each call, with identical output; off elsewhere -- Windows-native Python has no fork. A
    server that finds its process unsafe to fork still declines, and the request runs in a fresh process."""
    v = os.environ.get("FXSIM_FORK_SERVER")
    if v in ("0", "1"):
        return v == "1"
    return sys.platform.startswith("linux") or sys.platform == "darwin"


def _run(tree, tool, payload, hits_w, env):
    if not enabled() or tool in _DISABLED or not hasattr(socket, "send_fds"):
        return None
    with _LOCK:
        try:
            s = _server(tree, tool)
        except OSError:
            return None
        if s is None:
            return None
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        err_r, err_w = os.pipe()
        st_r, st_w = os.pipe()
        meta = {"env": env, "cwd": str(tree), "argv0": os.path.join(str(tree), "engine", tool), "hits_fd": hits_w}
        try:
            body = json.dumps(meta).encode("utf-8")
            head = len(body).to_bytes(8, "big")
            if socket.send_fds(s.sock, [head], [in_r, out_w, err_w, hits_w, st_w]) != len(head):
                raise OSError("short control header")
            s.sock.sendall(body)
        except OSError:
            for fd in (in_r, in_w, out_r, out_w, err_r, err_w, st_r, st_w):
                os.close(fd)
            s.close()
            _SERVERS.pop(tool, None)
            return None
        for fd in (in_r, out_w, err_w, st_w):
            os.close(fd)
        # write the request and read both outputs together (as subprocess.communicate does)
        sel = selectors.DefaultSelector()
        data = payload.encode(locale.getpreferredencoding(False))
        os.set_blocking(in_w, False)
        if data:
            sel.register(in_w, selectors.EVENT_WRITE)
        else:
            os.close(in_w)
        sel.register(out_r, selectors.EVENT_READ)
        sel.register(err_r, selectors.EVENT_READ)
        sel.register(st_r, selectors.EVENT_READ)
        chunks = {out_r: [], err_r: [], st_r: []}
        sent = 0
        while sel.get_map():
            for key, _ in sel.select():
                fd = key.fd
                if fd == in_w:
                    try:
                        sent += os.write(in_w, data[sent:sent + 65536])
                    except BrokenPipeError:
                        sent = len(data)
                    if sent >= len(data):
                        sel.unregister(in_w)
                        os.close(in_w)
                else:
                    piece = os.read(fd, 65536)
                    if piece:
                        chunks[fd].append(piece)
                    else:
                        sel.unregister(fd)
                        os.close(fd)
        sel.close()
        status = b"".join(chunks[st_r]).split()
        wired = bool(status) and status[0] == b"wired"
        own = status[1] if wired and len(status) > 1 else b""
        line = s.reader.readline()
        if not wired:
            # the child never took the request over (it could not set up its descriptors, or the server failed
            # first): nothing of the request ran, so it runs in a fresh process as before
            if not line:
                s.close()
                _SERVERS.pop(tool, None)
            return None
        if line:
            rc = json.loads(line)["rc"]              # as subprocess reports it (-signal when killed)
        else:                                        # the server died during the request
            s.close()
            _SERVERS.pop(tool, None)
            if not own:
                return subprocess.CompletedProcess(
                    [sys.executable, "-I", "-B", os.path.join(str(tree), "engine", tool)], -9,
                    _text(b"".join(chunks[out_r])), _text(b"".join(chunks[err_r]) or
                                                          b"fork server ended during the request"))
            rc = int(own)
        args = [sys.executable, "-I", "-B", os.path.join(str(tree), "engine", tool)]
        return subprocess.CompletedProcess(args, rc, _text(b"".join(chunks[out_r])), _text(b"".join(chunks[err_r])))
