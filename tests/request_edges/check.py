"""Malformed requests get a structured request error, never INTERNAL: fxslx path / out holding a NUL character
(open() would raise ValueError) answer BAD_PARAM."""
import json, os, shutil, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
# a real .slx to read, so that the out check of write_types is reached
PKG = "runs/request_edges_%d" % os.getpid()
_req = dict(json.loads((ROOT / "skill/fxsim/examples/05_export_fir.json").read_text()), out=PKG, name="edges")
_r = json.loads(subprocess.run([sys.executable, "-I", "-B", str(ROOT / "engine/fxexport")], input=json.dumps(_req), text=True,
                               capture_output=True, cwd=ROOT).stdout)
SLX = next((PKG + "/" + n for n in os.listdir(ROOT / PKG) if n.endswith(".slx")), None) if _r.get("status") == "ok" else None
CASES = [
    ("fxslx", {"op": "list", "path": "model\u0000.slx"}, "BAD_PARAM", "path"),
    ("fxslx", {"op": "read", "path": "a.slx\u0000"}, "BAD_PARAM", "path"),
    ("fxslx", {"op": "write_types", "path": SLX, "out": "runs/x\u0000.slx", "blocks": {}}, "BAD_PARAM", "out"),
]
fails = 0
for tool, req, code, where in CASES:
    p = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "engine" / tool)], input=json.dumps(req), text=True,
                       capture_output=True, cwd=ROOT)
    r = json.loads(p.stdout)
    ok = r.get("code") == code and (where is None or r.get("where") == where) and r.get("code") != "INTERNAL"
    print(("ok   " if ok else "FAIL ") + "%s %s -> %s %s" % (tool, json.dumps(req)[:60], r.get("code"), r.get("where")))
    fails += not ok
shutil.rmtree(ROOT / PKG, ignore_errors=True)
if SLX is None:
    print("FAIL could not export the input model"); fails += 1
print("PASS request edges" if not fails else "FAIL %d request edges" % fails)
sys.exit(1 if fails else 0)
