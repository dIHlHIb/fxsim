"""Block parameters that evaluate to Inf, -Inf or NaN, or overflow binary64 (1e400), in 42 requests (lookup tables,
prelookups, integrators, FIR rate changers, Gain, Sum, Unit Delay): fxgraph and fxexport must refuse them (UNSUPPORTED,
or an export refusal), never INTERNAL."""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
fails = []
for k, line in enumerate(open(os.path.join(HERE, "requests.jsonl"))):
    r = json.loads(line); req = r.get("request", r)
    for tool in ("fxgraph", "fxexport"):
        q = dict(req)
        if tool == "fxexport":
            q = {kk: vv for kk, vv in q.items() if kk in ("design", "fixed_step", "hw", "inputs", "nsteps", "stop_time")}
            q = dict(q, name="nf%d" % k, out=os.path.join("runs", "nonfinite_param", "nf%d" % k))
        p = subprocess.run([sys.executable, "-I", "-B", os.path.join(ROOT, "engine", tool)], input=json.dumps(q),
                           capture_output=True, text=True, cwd=ROOT)
        o = json.loads(p.stdout)
        if o.get("code") not in ("UNSUPPORTED", "UNSUPPORTED_EXPORT"):
            fails.append((k, tool, o.get("code"), o.get("message", "")[:100]))
for f in fails[:20]:
    print("FAIL", f)
print("%d requests x 2 tools, %d failures" % (k + 1, len(fails)))
sys.exit(1 if fails else 0)
