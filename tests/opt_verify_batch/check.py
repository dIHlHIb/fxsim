"""fxopt's batched verification gives the answers of one launch per input set: damaged batch transport (missing,
extra or reordered lines, a broken line, another request's hash, a crash) falls back to single launches with the
clean result; an error reply inside a batch (early / middle / late) gives exactly the result of the same failure in
its own launch and is never retried away; many small batches give the clean result."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EX = "skill/fxsim/examples/03_opt_fir.json"
TIMERS = ("timing", "timing_s", "attempt_id", "run_dir", "last_pass_run_dir", "core_cpu_s", "seconds")
def strip(x):
    if isinstance(x, dict):
        return {k: strip(v) for k, v in x.items() if not (k in TIMERS or k.endswith(("_s", "_ms"))
                or (k == "passes" and isinstance(v, list) and all(isinstance(e, str) for e in v)))}
    if isinstance(x, list): return [strip(v) for v in x]
    return x
fails = []
def expect(what, ok, a=None, b=None):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)
        if a is not None:
            show(a, b)
def show(a, b, p=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b: print("     only", p + "/" + k); continue
            show(a[k], b[k], p + "/" + k)
    elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)): show(x, y, f"{p}[{i}]")
    elif a != b: print("     diff", p, repr(a)[:120], "|", repr(b)[:120])
# a request field of the wrong JSON kind is refused as BAD_PARAM (input_ranges null, never INTERNAL)
_req = json.loads((ROOT / EX).read_text()); _req["input_ranges"] = None
_p = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "engine/fxopt")], input=json.dumps(_req), text=True,
                    capture_output=True, cwd=ROOT, timeout=600,
                    env=dict(os.environ, FXGRAPH_RUNLOG=os.devnull, FXGRAPH_ERRLOG=os.devnull))
_r = json.loads(_p.stdout)
expect("input_ranges null: BAD_PARAM at input_ranges, not INTERNAL", _p.returncode == 1 and _r.get("code") ==
       "BAD_PARAM" and _r.get("where") == "input_ranges" and "must be an object" in _r.get("message", ""), _r, {})
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp) / "t"
    shutil.copytree(ROOT, t, ignore=shutil.ignore_patterns(".git", "runs", "__pycache__"), symlinks=True)
    (t / "runs").mkdir()
    os.rename(t / "engine/fxgraph", t / "engine/fxgraph.real")
    shutil.copy2(HERE / "fxgraph_fault", t / "engine/fxgraph"); os.chmod(t / "engine/fxgraph", 0o755)
    log = Path(tmp) / "launches.jsonl"
    # fixed work: a budget no pass reaches, so slower single launches cannot change budget-dependent fields
    fixed = json.loads((t / EX).read_text()); fixed["time_budget_s"] = 900; fixed["time_limit_s"] = 86400
    (t / "runs" / "fixed.json").write_text(json.dumps(fixed))
    def opt(fault="", target="", tree=t):
        env = dict(os.environ, FXGRAPH_RUNLOG=os.devnull, FXGRAPH_ERRLOG=os.devnull, FXTEST_FAULT=fault, FXTEST_TARGET=target,
                   FXTEST_LOG=str(log))
        log.write_text("")
        p = subprocess.run([sys.executable, "-I", "-B", str(tree / "engine/fxopt"), str(tree / "runs" / "fixed.json")], capture_output=True,
                           text=True, env=env, cwd=tree, timeout=1800)
        launches = [json.loads(l) for l in log.read_text().splitlines()]
        try: out = strip(json.loads(p.stdout))
        except ValueError: out = {"raw": p.stdout[-500:], "err": p.stderr[-500:]}
        return (p.returncode, out), launches
    clean, launches = opt()
    batches = [l["shas"] for l in launches if l["batch"]]
    expect("clean run batches its verification and answers ok", clean[0] == 0 and clean[1].get("status") == "ok" and batches)
    for fault in ("missing", "extra", "reorder", "badjson", "samesize", "crash"):
        r, l = opt(fault)
        expect(f"batch transport fault '{fault}': same result as the clean run, through single launches",
               r == clean and any(not x["batch"] for x in l), r, clean)
    first = batches[0]
    for pos, i in (("early", 0), ("middle", len(first) // 2), ("late", len(first) - 1)):
        in_batch, _ = opt("error", first[i])
        alone, l = opt("refuse_batches_error", first[i])
        expect(f"error reply {pos} in a batch = the same failure in its own launch",
               in_batch == alone and any(not x["batch"] for x in l), in_batch, alone)
        expect(f"error reply {pos} is not retried away (result differs from the clean run)", in_batch != clean)
    # every launch answers in full and then exits 1: the batch is untaken and the first set is blamed, as unbatched
    batched, _ = opt("exit1_all")
    alone, _ = opt("exit1_singles")
    expect("complete replies with an abnormal exit: the same failure (first input set) as single launches",
           batched == alone and batched != clean, batched, alone)
    # a batch that hangs after its first reply: stopped after one request's budget (5 s in this copy), the remaining
    # sets run alone; same result as the clean run and no wait for the hang
    src0 = (t / "engine/fxopt").read_text()
    (t / "engine/fxopt").write_text(src0.replace("VERIFY_BATCH_TIMEOUT = 900", "VERIFY_BATCH_TIMEOUT = 5  ", 1))
    import time as _time
    t0 = _time.monotonic(); hung, _ = opt("hang_batch"); took = _time.monotonic() - t0
    (t / "engine/fxopt").write_text(src0)
    expect("a hanging batch: same result as the clean run, stopped well before the hang ends (%.0f s)" % took,
           hung == clean and took < 100, hung, clean)
    # many small batches / the byte bound: the limits lowered in this copy only
    src = (t / "engine/fxopt").read_text()
    for what, new in (("at most 4 requests per batch", src.replace("VERIFY_BATCH = 32 ", "VERIFY_BATCH = 4  ", 1)),
                      ("the byte bound (every batch over it splits)",
                       src.replace("VERIFY_BATCH_BYTES = 8 << 20", "VERIFY_BATCH_BYTES = 2048   ", 1))):
        assert new != src
        (t / "engine/fxopt").write_text(new)
        small, l = opt()
        expect(f"{what}: same result as the clean run, more launches", small == clean and len(l) > len(launches), small, clean)
    (t / "engine/fxopt").write_text(src)
print("PASS fxopt batched verification" if not fails else "FAIL %d fxopt batched verification cases" % len(fails))
sys.exit(bool(fails))
