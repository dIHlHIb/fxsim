#!/usr/bin/env python3
"""Lock: an exported off-grid Direct Lookup Table with DiagnosticForOutOfRangeInput 'Warning' and out-of-range
index inputs lists Simulink's two clamp warnings as expected, for 1-D and 2-D tables (2-D parameter notes are
located as Table[r,c]).
In-range inputs list none."""
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IDS = ["Simulink:blocks:DirectLookupNdBlockIndexOutOfRangeWarnMsg",
       "Simulink:blocks:DirectLookupNdBlockNumOfIndexOutOfRangeWarnMsg"]


def design(table, nports):
    blocks = {"u%d" % k: {"type": "Inport", "SampleTime": "1"} for k in range(1, nports + 1)}
    blocks["B"] = {"type": "DirectLookupND", "NumberOfTableDimensions": str(nports),
                   "InputsSelectThisObjectFromTable": "Element", "Table": table, "TableDataTypeStr": "fixdt(1,8,4)",
                   "DiagnosticForOutOfRangeInput": "Warning", "RemoveProtectionInput": "off", "SampleTime": "-1"}
    blocks["y"] = {"type": "Outport"}
    lines = [{"src": "u%d" % k, "dst": "B", "dport": k, "sport": 1} for k in range(1, nports + 1)]
    return {"blocks": blocks, "lines": lines + [{"src": "B", "dst": "y", "dport": 1, "sport": 1}]}


def export(name, des, ints):
    out = os.path.join("runs", "check_dlut_export_warn", name)
    shutil.rmtree(os.path.join(ROOT, out), ignore_errors=True)
    req = {"design": des, "nsteps": len(ints[0]), "name": name, "hw": {"ProdHWDeviceType": "ASIC/FPGA"}, "out": out,
           "inputs": {"u%d" % (k + 1): {"s": 1, "wl": 16, "fl": 0, "ints": w} for k, w in enumerate(ints)}}
    p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "engine", "fxexport")], cwd=ROOT,
                       input=json.dumps(req), capture_output=True, text=True, timeout=600)
    io_ = [os.path.join(dp, f) for dp, _, fs in os.walk(os.path.join(ROOT, out)) for f in fs if f.endswith("_io.json")]
    if not io_:
        return None, p.stdout[-400:] + p.stderr[-400:]
    got = sorted(w["id"] for w in json.load(open(io_[0])).get("warnings_allowed", []))
    shutil.rmtree(os.path.join(ROOT, out), ignore_errors=True)
    return got, ""


T2 = "[-8.0 -7.984375 -7.96875 -7.953125;-0.15625 -0.09375 0.09375 0.15625;7.890625 7.90625 7.921875 7.9375]"
T1 = "[-8.0 -7.984375 -0.09375 0.15625 7.9375]"
CASES = [
    ("dlw_2d_out", design(T2, 2), [[-1, 0, 1, 2, 3, 3], [-1, 0, 1, 2, 3, 4]], IDS),
    ("dlw_2d_in", design(T2, 2), [[0, 1, 2, 0, 1, 2], [0, 1, 2, 3, 3, 0]], []),
    ("dlw_1d_out", design(T1, 1), [[-1, 0, 2, 4, 5, 6]], IDS),
    ("dlw_1d_in", design(T1, 1), [[0, 1, 2, 3, 4, 0]], []),
]
fails = 0
for name, des, ints, want in CASES:
    got, err = export(name, des, ints)
    if got != want:
        fails += 1
        print("FAIL %s: expected warnings %s, got %s %s" % (name, want, got, err))
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
