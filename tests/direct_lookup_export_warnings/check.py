"""A 2-D Direct Lookup Table with off-grid table values (notes keyed Table[r,c]) and an out-of-range index under
the Warning diagnostic: the exported package allows Simulink's two out-of-range warnings, which a MATLAB run of
these designs raises."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import tempfile

here = Path(__file__).resolve().parent
root = here.parents[1]
want = {"Simulink:blocks:DirectLookupNdBlockIndexOutOfRangeWarnMsg",
        "Simulink:blocks:DirectLookupNdBlockNumOfIndexOutOfRangeWarnMsg"}
(root / "runs").mkdir(exist_ok=True)
for f in ("direct_a02.json", "dscale_a8020.json"):
    q = json.loads((here / f).read_text())
    d = tempfile.mkdtemp(dir=root / "runs")
    try:
        q = dict(q, out=os.path.join(d, "pkg"))
        q.setdefault("name", "probe_" + f[:-5])
        r = json.loads(subprocess.run([root / "engine/fxexport"], input=json.dumps(q), text=True,
                                      capture_output=True).stdout)
        assert r["status"] == "ok", (f, r)
        io = json.loads(next(Path(d, "pkg").glob("*_io.json")).read_text())
        assert {w["id"] for w in io["warnings_allowed"]} == want, (f, io["warnings_allowed"])
    finally:
        shutil.rmtree(d)
print("PASS two off-grid 2-D Direct Lookup exports allow the out-of-range warnings")
