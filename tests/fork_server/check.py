"""The facade's per-session fork servers (engine/fxzygote, fxsim/_forksrv.py) give exactly what fresh engine processes
give. Every case runs with the servers forced off (FXSIM_FORK_SERVER=0) and on (=1), and compares exit codes, printed output,
generated files and the engine log lines (wall-clock stamps aside):
README delay script (all 14 calls through the servers; its three servers start together before the first request),
prestarted servers that are never used, a word-length sweep, an engine refusal, an engine timeout,
a crashing engine (SIGKILL), the server killed during a request, an environment change and a same-size source edit
within one session (the server must be replaced), an import that starts a thread (the server declines; fresh
processes) and the README script in sessions with different hash seeds."""
import hashlib, json, os, shutil, signal, subprocess, sys, tempfile, textwrap, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
fails = []


def expect(what, ok, detail=None):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)
        if detail is not None:
            print("     " + json.dumps(detail, default=str)[:1500])


def strip(x):
    if isinstance(x, dict): return {k: strip(v) for k, v in x.items() if k not in ("time", "timing_ms")}
    if isinstance(x, list): return [strip(v) for v in x]
    return x


def readme_script(tree):
    r = (tree / "README.md").read_text()
    return r.split("Save this script as `delay_demo.m`")[1].split("```matlab\n")[1].split("```")[0]


SWEEP = textwrap.dedent("""\
    m='sweep_demo';
    new_system(m);
    set_param(m,'SolverType','Fixed-step','Solver','FixedStepDiscrete','FixedStep','1','StopTime','511',...
        'SaveOutput','on','SaveTime','on','SaveFormat','Dataset','ReturnWorkspaceOutputs','on');
    add_block('simulink/Sources/In1',[m '/x'],'OutDataTypeStr','fixdt(1,16,14)','SampleTime','1');
    add_block('simulink/Math Operations/Gain',[m '/g'],'Gain','0.7','OutDataTypeStr','fixdt(1,20,16)');
    add_block('simulink/Signal Attributes/Data Type Conversion',[m '/c'],'OutDataTypeStr','fixdt(1,12,8)');
    add_block('simulink/Sinks/Out1',[m '/y']);
    add_line(m,'x/1','g/1'); add_line(m,'g/1','c/1'); add_line(m,'c/1','y/1');
    ds=Simulink.SimulationData.Dataset;
    ds=ds.addElement(timeseries(fi(sin((0:511)'/37)*0.9,1,16,14),(0:511)'), 'x');
    set_param(m,'LoadExternalInput','on','ExternalInput','ds');
    for w = 9:12
        set_param([m '/c'],'OutDataTypeStr',['fixdt(1,' num2str(w) ',' num2str(w-4) ')']);
        out = sim(m);
        v = out.yout.getElement(1).Values.Data;
        disp(bin(v(512)));
    end
    close_system(m,0);
    """)
REFUSED = SWEEP.replace("'Gain','0.7'", "'Gain','0.7','ParamDataTypeStr','fixdt(1,8,2^3)'")


def session(tree, mode, script, extra_env=None, name="s.m"):
    """One fxsim-matlab session running script; returns everything observable."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / name).write_text(script)
        env = dict(os.environ, PATH=f"{tree/'engine'}:{os.environ['PATH']}", FXSIM_FORK_SERVER=str(mode),
                   FXGRAPH_RUNLOG=str(d / "run.log"), FXGRAPH_ERRLOG=str(d / "err.log"),
                   FXSIM_FORK_SERVER_TRACE=str(d / "trace.txt"), **(extra_env or {}))
        p = subprocess.run(["fxsim-matlab", "-batch", "run('%s');" % name], cwd=d, env=env, capture_output=True,
                           text=True, timeout=1800)
        files = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(d.iterdir())
                 if f.name not in ("run.log", "err.log", "trace.txt")}
        logs = {n: [strip(json.loads(l)) for l in (d / n).read_text().splitlines()] if (d / n).exists() else []
                for n in ("run.log", "err.log")}
        trace = (d / "trace.txt").read_text().split("\n")[:-1] if (d / "trace.txt").exists() else []
        out = (p.stdout + "\n--stderr--\n" + p.stderr).replace(str(d), "<DIR>")
    return {"rc": p.returncode, "out": out, "files": files, "logs": logs}, trace


def both(what, tree, script, extra_env=None, want_server=None):
    off, _ = session(tree, 0, script, extra_env)
    on, trace = session(tree, 1, script, extra_env)
    expect(what + ": same with and without the servers", off == on, {"off": off, "on": on})
    if want_server is not None:
        expect(what + ": %s" % want_server.__doc__, want_server(trace), trace)
    return off


def all_server(trace):
    """every engine call served by a forked child (on macOS a server may decline, with its reason recorded)"""
    trace = [t for t in trace if not t.endswith(" prestart")]
    if sys.platform == "darwin":
        return bool(trace) and all(t.endswith(" server") or (" declined: " in t and t.split(" declined: ", 1)[1].strip())
                                   for t in trace)
    return bool(trace) and all(t.endswith(" server") for t in trace)


def copy_tree(tmp):
    t = Path(tmp) / "tree"
    shutil.copytree(ROOT, t, ignore=shutil.ignore_patterns(".git", "runs", "__pycache__"), symlinks=True)
    (t / "runs").mkdir()
    return t


demo = readme_script(ROOT)
r = both("README delay script", ROOT, demo, want_server=all_server)
expect("README delay script: exit 0, the script and its four output files", r["rc"] == 0 and len(r["files"]) == 5)
_on, _trace_on = session(ROOT, 1, demo)
_first = next((i for i, t in enumerate(_trace_on) if not t.endswith(" prestart")), len(_trace_on))
expect("README delay script: the fxgraph / fxexport / fxslx servers start together, before the first request",
       sorted(t.split()[0] for t in _trace_on[:_first]) == ["fxexport", "fxgraph", "fxslx"], _trace_on)
_t0 = time.time()
_never, _ = session(ROOT, 1, "% save_system and sim( appear only in this comment\nx = 1;\n")
expect("prestarted servers that are never used: the session ends at once, exit 0",
       _never["rc"] == 0 and time.time() - _t0 < 15, _never)
import importlib.util as _u
_spec = _u.spec_from_file_location("_forksrv_under_test", ROOT / "fxsim/_forksrv.py")
_fs = _u.module_from_spec(_spec); _spec.loader.exec_module(_fs)
_saved = os.environ.pop("FXSIM_FORK_SERVER", None)
expect("default: servers on for Linux and macOS only", _fs.enabled() == (sys.platform.startswith("linux") or sys.platform == "darwin"))
os.environ["FXSIM_FORK_SERVER"] = "1"; _on = _fs.enabled()
os.environ["FXSIM_FORK_SERVER"] = "0"; _off = _fs.enabled()
expect("FXSIM_FORK_SERVER=1 / 0 force on / off", _on and not _off)
os.environ.pop("FXSIM_FORK_SERVER", None)
if _saved is not None:
    os.environ["FXSIM_FORK_SERVER"] = _saved
both("word-length sweep (4 widths)", ROOT, SWEEP, want_server=all_server)
def limited_session(tree, mode, script, nofile=None, extra_env=None):
    """session() under a soft open-file limit (the child resets it before exec)."""
    import resource
    def pre():
        if nofile:
            soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
            resource.setrlimit(resource.RLIMIT_NOFILE, (nofile, hard))
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "s.m").write_text(script)
        env = dict(os.environ, PATH=f"{tree/'engine'}:{os.environ['PATH']}", FXSIM_FORK_SERVER=str(mode),
                   FXGRAPH_RUNLOG=str(d / "run.log"), FXGRAPH_ERRLOG=str(d / "err.log"),
                   FXSIM_FORK_SERVER_TRACE=str(d / "trace.txt"), **(extra_env or {}))
        p = subprocess.run(["fxsim-matlab", "-batch", "run('s.m');"], cwd=d, env=env, capture_output=True, text=True,
                           timeout=1800, preexec_fn=pre)
        files = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(d.iterdir())
                 if f.name not in ("run.log", "err.log", "trace.txt")}
        logs = {n: [strip(json.loads(l)) for l in (d / n).read_text().splitlines()] if (d / n).exists() else []
                for n in ("run.log", "err.log")}
        trace = (d / "trace.txt").read_text().split("\n")[:-1] if (d / "trace.txt").exists() else []
        out = (p.stdout + "\n--stderr--\n" + p.stderr).replace(str(d), "<DIR>")
    return {"rc": p.returncode, "out": out, "files": files, "logs": logs}, trace


for nofile in (1024, 256):
    off, _ = limited_session(ROOT, 0, demo, nofile=nofile)
    on, trace = limited_session(ROOT, 1, demo, nofile=nofile)
    expect("open-file soft limit %d: README script same with and without the servers, exit 0" % nofile,
           off == on and off["rc"] == 0, {"off": off, "on": on})
    expect("open-file soft limit %d: %s" % (nofile, all_server.__doc__), all_server(trace), trace)
for size in (8000, 12000, 100000):
    big = {"FXTEST_BIG_VARIABLE": "x" * size}
    off, _ = limited_session(ROOT, 0, demo, extra_env=big)
    on, trace = limited_session(ROOT, 1, demo, extra_env=big)
    expect("environment with a %d-byte variable: README script same with and without the servers, exit 0" % size,
           off == on and off["rc"] == 0, {"off": off, "on": on})
    expect("environment with a %d-byte variable: %s" % (size, all_server.__doc__), all_server(trace), trace)
r = both("engine refusal", ROOT, REFUSED)
expect("engine refusal: the session fails", r["rc"] != 0)
r = both("engine timeout (FXGRAPH_TIMEOUT_S=0.000001)", ROOT, SWEEP, {"FXGRAPH_TIMEOUT_S": "0.000001"})
expect("engine timeout: the session fails", r["rc"] != 0)
for seed in ("0", "1"):
    s1, _ = session(ROOT, 1, demo, {"PYTHONHASHSEED": seed})
    s0, _ = session(ROOT, 0, demo, {"PYTHONHASHSEED": seed})
    expect("hash seed %s: README script same through the servers and fresh processes" % seed, s0 == s1)

with tempfile.TemporaryDirectory() as tmp:
    t = copy_tree(tmp)
    real = (t / "engine/fxgraph").read_text()
    # a crashing engine
    (t / "engine/fxgraph").write_text("#!/usr/bin/env python3\nimport os\nimport signal\nos.kill(os.getpid(), signal.SIGKILL)\n")
    r = both("engine killed by SIGKILL", t, demo)
    expect("engine killed by SIGKILL: the session fails", r["rc"] != 0)
    # an import that starts a thread: the server declines and fresh processes answer
    (t / "engine/_starts_a_thread.py").write_text("import threading, time\nthreading.Thread(target=time.sleep, args=(60,), daemon=True).start()\n")
    (t / "engine/fxgraph").write_text(real.replace("import fxgraph_lib as G  # noqa: E402",
                                                   "import _starts_a_thread  # noqa: E402\nimport fxgraph_lib as G  # noqa: E402", 1))
    _, trace = session(t, 1, demo)
    off, _ = session(t, 0, demo)
    on, _ = session(t, 1, demo)
    expect("thread at import: the fxgraph server declines, fresh processes answer, same result",
           off == on and any(x.startswith("fxgraph declined: threads") for x in trace) and not any(x == "fxgraph server" for x in trace),
           trace)
    (t / "engine/fxgraph").write_text(real)
    (t / "engine/_starts_a_thread.py").unlink()
    # a preloaded module that reads the environment when imported: a changed variable must reach it (new server)
    (t / "engine/_reads_env_at_import.py").write_text("import os\nSEEN = os.environ.get('FXTEST_IMPORT_ENV', 'unset')\n")
    (t / "engine/fxgraph").write_text("#!/usr/bin/env python3\nimport json\nimport os\nimport sys\n"
                                      "HERE = os.path.dirname(os.path.abspath(__file__))\nsys.path.insert(0, HERE)\n"
                                      "import _reads_env_at_import as R  # noqa: E402\nsys.stdin.read()\n"
                                      "print(json.dumps({'status': 'ok', 'seen': R.SEEN}))\n")
    envdrv = textwrap.dedent(r'''
        import json, os, sys
        sys.path.insert(0, sys.argv[1])
        from fxsim import _backend as B
        seen = [B.run("fxgraph", {"x": 1})["seen"]]
        os.environ["FXTEST_IMPORT_ENV"] = "changed"
        seen.append(B.run("fxgraph", {"x": 1})["seen"])
        print(json.dumps(seen))
        ''')
    got = {}
    for mode in ("0", "1"):
        env = dict(os.environ, FXSIM_FORK_SERVER=mode, FXGRAPH_RUNLOG=os.devnull, FXGRAPH_ERRLOG=os.devnull)
        env.pop("FXTEST_IMPORT_ENV", None)
        p = subprocess.run([sys.executable, "-B", "-c", envdrv, str(t)], capture_output=True, text=True, env=env, timeout=600)
        got[mode] = p.stdout.strip() or p.stderr[-400:]
    expect("environment read by a preloaded module at import: a change mid-session is seen, as by a fresh process",
           got["0"] == got["1"] == '["unset", "changed"]', got)
    (t / "engine/fxgraph").write_text(real)
    (t / "engine/_reads_env_at_import.py").unlink()

    # in one Python session: the server killed during a request; an environment change; a same-size source edit
    driver = textwrap.dedent(r'''
        import json, os, signal, sys, threading, time
        sys.path.insert(0, sys.argv[1])
        from fxsim import _backend as B, _forksrv as F
        REQ = {"design": {"blocks": {"u": {"type": "Inport"}, "g": {"type": "Gain", "Gain": "3"}, "y": {"type": "Outport"}},
                          "lines": [{"src": "u", "dst": "g"}, {"src": "g", "dst": "y"}]},
               "inputs": {"u": {"s": 1, "wl": 16, "fl": 0, "ints": [1, 2, 3] * 40}}}
        BAD = dict(REQ, design={"blocks": dict(REQ["design"]["blocks"], g={"type": "Nope"}), "lines": REQ["design"]["lines"]})
        def call(req):
            try:
                r = B.run("fxgraph", req)
                return {k: v for k, v in r.items() if k != "timing_ms"}
            except Exception as e:
                return {"error": type(e).__name__, "detail": str(e)}
        out = {}
        out["first"] = call(REQ)
        if sys.argv[2] == "kill":
            def killer():
                time.sleep(0.15)
                s = F._SERVERS.get("fxgraph")
                if s is not None:
                    os.kill(s.proc.pid, signal.SIGKILL)
            th = threading.Thread(target=killer); th.start()
            out["killed_during"] = call(REQ)
            th.join()
            out["after_kill"] = call(REQ)
        out["bad"] = call(BAD)
        os.environ["FXGRAPH_MAX_WORK"] = "1"
        out["max_work_1"] = call(REQ)
        del os.environ["FXGRAPH_MAX_WORK"]
        lib = os.path.join(sys.argv[1], "engine", "fxgraph_lib.py")
        st = os.stat(lib); src = open(lib).read()
        open(lib, "w").write(src.replace("accepted types: ", "ACCEPTED types: ", 1))
        os.utime(lib, ns=(st.st_atime_ns, st.st_mtime_ns))
        out["edited_bad"] = call(BAD)
        open(lib, "w").write(src); os.utime(lib, ns=(st.st_atime_ns, st.st_mtime_ns))
        out["restored_bad"] = call(BAD)
        print(json.dumps(out, sort_keys=True))
        ''')
    # a slow engine for the kill case: the real tool after a pause, so the server can be killed meanwhile
    slow = real.replace("def main():", "def main():\n    time.sleep(0.6)", 1)
    assert slow != real and "import time" in real
    res = {}
    for mode in ("0", "1"):
        env = dict(os.environ, FXSIM_FORK_SERVER=mode, FXGRAPH_RUNLOG=os.devnull, FXGRAPH_ERRLOG=os.devnull)
        (t / "engine/fxgraph").write_text(slow)
        p = subprocess.run([sys.executable, "-B", "-c", driver, str(t), "kill"], capture_output=True, text=True,
                           env=env, timeout=600)
        (t / "engine/fxgraph").write_text(real)
        res[mode] = json.loads(p.stdout) if p.stdout.strip() else {"stderr": p.stderr[-800:]}
    expect("server killed during a request: the request still answers, as a fresh process does",
           res["0"].get("killed_during") == res["1"].get("killed_during") and "error" not in res["1"].get("killed_during", {"error": 1}),
           res)
    for k in ("first", "after_kill", "bad", "max_work_1", "edited_bad", "restored_bad"):
        expect("in-session sequence, %s: same with and without the servers" % k, res["0"].get(k) == res["1"].get(k),
               {m: res[m].get(k) for m in res})
    expect("environment change (FXGRAPH_MAX_WORK=1) is honoured", "LIMIT" in json.dumps(res["1"].get("max_work_1")))
    expect("same-size source edit is honoured", "ACCEPTED types" in json.dumps(res["1"].get("edited_bad"))
           and "ACCEPTED types" not in json.dumps(res["1"].get("restored_bad")))
# an edit in fxsim/ (fxsim/_output_paths.py is imported by the preloaded engine modules) replaces the server
with tempfile.TemporaryDirectory() as tmp2:
    t2 = copy_tree(tmp2)
    import importlib.util as _u2
    _spec2 = _u2.spec_from_file_location("_forksrv_stamp", t2 / "fxsim/_forksrv.py")
    _fs2 = _u2.module_from_spec(_spec2); _spec2.loader.exec_module(_fs2)
    before = _fs2._fingerprint(t2)
    op = t2 / "fxsim/_output_paths.py"
    st = os.stat(op); text = op.read_text()
    op.write_text(text[:-1] + ("#" if text[-1] != "#" else " "))
    os.utime(op, ns=(st.st_atime_ns, st.st_mtime_ns))
    expect("a same-size edit of fxsim/_output_paths.py (mtime put back) changes the reuse fingerprint",
           _fs2._fingerprint(t2) != before)
print("PASS fork server cases" if not fails else "FAIL %d fork server cases" % len(fails))
sys.exit(bool(fails))
