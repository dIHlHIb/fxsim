"""Repeated runs give byte-identical replies (timers aside) for lowered MATLAB Function designs, whose internal
schedule used to follow the per-process string hash seed: each request, with and without diagnostics, under three
fresh processes with random hash seeds and under PYTHONHASHSEED 0, 1 and 2."""
import json, os, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
reqs = json.loads((HERE / "cases.json").read_text())
lines = []
for r in reqs:
    lines.append(json.dumps(r))
    if r.get("diagnostics") is not True:
        lines.append(json.dumps(dict(r, diagnostics=True)))
env = dict(os.environ, FXGRAPH_RUNLOG=os.devnull, FXGRAPH_ERRLOG=os.devnull)
def strip(x):
    if isinstance(x, dict): return {k: strip(v) for k, v in x.items() if k != "timing_ms"}
    if isinstance(x, list): return [strip(v) for v in x]
    return x
runs = [([sys.executable, "-I", "-B", str(ROOT / "engine/fxgraph")], env)] * 3 + \
       [([sys.executable, "-B", str(ROOT / "engine/fxgraph")], dict(env, PYTHONHASHSEED=str(s))) for s in range(3)]
replies = []
for cmd, e in runs:
    p = subprocess.run(cmd, input="\n".join(lines) + "\n", text=True, capture_output=True, env=e, cwd=ROOT, timeout=1800)
    out = [strip(json.loads(l)) for l in p.stdout.splitlines()]
    assert len(out) == len(lines), (len(out), p.stderr[-300:])
    replies.append(out)
fails = 0
for j in range(len(lines)):
    variants = {json.dumps(r[j], sort_keys=True) for r in replies}
    internal = any("\x1d" in s for s in replies[0][j].get("schedule", []))
    ok = len(variants) == 1 and internal
    fails += not ok
    print(("ok   " if ok else "FAIL ") + "request %d: %d distinct replies over %d runs%s" % (
        j, len(variants), len(runs), "" if internal else " (no lowered internals in the schedule)"))
print("PASS schedule determinism" if not fails else "FAIL %d schedule determinism cases" % fails)
sys.exit(bool(fails))
