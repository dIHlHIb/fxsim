"""Malformed requests on the floating-point path (hw as a string, lines null) are refused like on the fixed-point
engine -- BAD_PARAM hw / MISSING_FIELD design.lines -- not INTERNAL; plus an on-grid Direct Lookup Table export with
an out-of-range index under Warning allows Simulink's two clamp warnings."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import tempfile

here = Path(__file__).resolve().parent
root = here.parents[1]
want = {"hw_string_a.json": ("BAD_PARAM", "hw"), "hw_string_b.json": ("BAD_PARAM", "hw"),
        "lines_null.json": ("MISSING_FIELD", "design.lines")}
for f, (code, where) in want.items():
    q = json.loads((here / f).read_text())
    for backend in ("python", "c", "auto"):
        r = json.loads(subprocess.run([root / "engine/fxgraph"], input=json.dumps(dict(q, engine=backend)), text=True,
                                      capture_output=True).stdout)
        assert (r.get("code"), r.get("where")) == (code, where), (f, backend, r)
for row in json.loads((here / "more.json").read_text()):   # malformed lines / float samples: no INTERNAL
    for backend in ("python", "c", "auto"):
        r = json.loads(subprocess.run([root / "engine/fxgraph"], input=json.dumps(dict(row["request"], engine=backend)),
                                      text=True, capture_output=True).stdout)
        assert r.get("code") == row["code"], (backend, row, r)
q = {"design": {"blocks": {"x1": {"type": "Inport"}, "B": {"type": "DirectLookupND", "NumberOfTableDimensions": "1",
                                                         "Table": "[1 2 3 4]", "TableDataTypeStr": "fixdt(1,8,0)"},
                           "y": {"type": "Outport"}},
                "lines": [{"src": "x1", "dst": "B", "dport": 1}, {"src": "B", "dst": "y"}]},
     "inputs": {"x1": {"s": 0, "wl": 8, "fl": 0, "ints": [0, 1, 7, 3, 9, 2]}}, "name": "dlut_ongrid"}
(root / "runs").mkdir(exist_ok=True)
d = tempfile.mkdtemp(dir=root / "runs")
try:
    r = json.loads(subprocess.run([root / "engine/fxexport"], input=json.dumps(dict(q, out=os.path.join(d, "pkg"))),
                                  text=True, capture_output=True).stdout)
    assert r["status"] == "ok", r
    io = json.loads(next(Path(d, "pkg").glob("*_io.json")).read_text())
    assert {w["id"] for w in io["warnings_allowed"]} == {"Simulink:blocks:DirectLookupNdBlockIndexOutOfRangeWarnMsg",
                                                        "Simulink:blocks:DirectLookupNdBlockNumOfIndexOutOfRangeWarnMsg"}, io["warnings_allowed"]
finally:
    shutil.rmtree(d)
print("PASS malformed float-path requests refused by parameter; on-grid Direct Lookup export allows its clamp warnings")
