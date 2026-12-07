#!/usr/bin/env python3
"""Lock: Direct Lookup export packages of these designs, as MATLAB package checks of them found:
 - 3-D Element tables written as reshape(...) whose index inputs leave the table warn
   (DirectLookupNdBlockIndexOutOfRangeWarnMsg / ...NumOfIndexOutOfRangeWarnMsg): the package allows both;
 - a 2-D Column selection is written as 'Vector', the value Simulink reads back,
   and the read-back model gives the same outputs."""
import glob
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IDS = ["Simulink:blocks:DirectLookupNdBlockIndexOutOfRangeWarnMsg",
       "Simulink:blocks:DirectLookupNdBlockNumOfIndexOutOfRangeWarnMsg"]
fails = 0
for case in json.load(open(os.path.join(ROOT, "engine", "check_dlut_export_package.json"))):
    out = os.path.join("runs", "check_dlut_export_package", case["id"])
    shutil.rmtree(os.path.join(ROOT, out), ignore_errors=True)
    req = dict(case["request"], out=out)
    p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "engine", "fxexport")], cwd=ROOT,
                       input=json.dumps(req), capture_output=True, text=True, timeout=600)
    io_ = glob.glob(os.path.join(ROOT, out, "**", "*_io.json"), recursive=True)
    man = glob.glob(os.path.join(ROOT, out, "**", "manifest.json"), recursive=True)
    if not io_ or not man:
        fails += 1
        print("FAIL %s: not exported: %s" % (case["id"], (p.stdout + p.stderr)[-300:]))
        continue
    d = json.load(open(io_[0]))
    m = json.load(open(man[0]))
    warns = sorted(w["id"] for w in d.get("warnings_allowed", []))
    sel = [bp.get("value") for bp in d.get("block_params", [])
           if bp.get("param") == "InputsSelectThisObjectFromTable"]
    errs = []
    if warns != (IDS if case["warns"] else []):
        errs.append("warnings_allowed %s" % warns)
    if sel != [case["select_written"]]:
        errs.append("InputsSelectThisObjectFromTable written %s" % sel)
    if not m.get("roundtrip", {}).get("outputs_equal"):
        errs.append("read-back outputs not equal")
    shutil.rmtree(os.path.join(ROOT, out), ignore_errors=True)
    if errs:
        fails += 1
        print("FAIL %s: %s" % (case["id"], "; ".join(errs)))
shutil.rmtree(os.path.join(ROOT, "runs", "check_dlut_export_package"), ignore_errors=True)
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
