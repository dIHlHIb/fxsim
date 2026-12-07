"""A complex Unit Delay with a nonzero initial condition: each part (real and imaginary) must be exact in its part
type, else UNSUPPORTED. An inexact part used to end in an internal NameError, or, for an inexact real part next to
an exact imaginary part, to be answered unchecked."""
import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
base = json.loads((Path(__file__).parent / "design.json").read_text())
CASES = [("0.5+0.25i", "ok"), ("0.3+0.2i", "UNSUPPORTED"), ("0.3+0.25i", "UNSUPPORTED"), ("0.5+0.2i", "UNSUPPORTED")]
fails = 0
for ic, want in CASES:
    req = json.loads(json.dumps(base)); req["design"]["blocks"]["d"]["InitialCondition"] = ic
    r = json.loads(subprocess.run([sys.executable, "-I", "-B", str(ROOT / "engine/fxgraph")], input=json.dumps(req), text=True,
                                  capture_output=True, cwd=ROOT).stdout)
    got = "ok" if r.get("status") == "ok" else r.get("code")
    ok = got == want and (want == "ok" or "InitialCondition" in str(r.get("where")))
    print(("ok   " if ok else "FAIL ") + "IC %s -> %s %s" % (ic, got, r.get("where")))
    fails += not ok
print("PASS complex unit delay ic" if not fails else "FAIL %d complex unit delay ic" % fails)
sys.exit(1 if fails else 0)
