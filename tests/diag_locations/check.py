"""Diagnostics locations: a list parameter's notes carry the
element subscript even for element 1 (a Delay's stages); a vector Discrete FIR's element copies note the user's
Coefficients[j]; a Direct Lookup Table's internal switch does not show as a Multiport Switch warning; the
floating-point path's answer has simulink_warnings. Further cases (more_locations.json): Direct Lookup Table[r,c] / Column vector names and
cost, HDL RAM / Data Store initial-value locations, float-path option refusals, single integrator precision notes."""
from pathlib import Path
import json
import subprocess

here = Path(__file__).resolve().parent


def run(q, engine="python"):
    p = subprocess.run([here.parents[1] / 'engine/fxgraph'], input=json.dumps(dict(q, engine=engine)), text=True,
                       capture_output=True)
    return json.loads(p.stdout)


def chain(blk, ins):
    return {"design": {"blocks": {"u": {"type": "Inport"}, "D": blk, "y": {"type": "Outport"}},
                       "lines": [{"src": "u", "dst": "D"}, {"src": "D", "dst": "y"}]}, "inputs": ins}


s84 = {"s": 1, "wl": 8, "fl": 4}
for ic, want in (("[0.1 0.25 0.3]", ["design.blocks.D.InitialCondition[1]", "design.blocks.D.InitialCondition[3]"]),
                 ("[0.3 0.25 0.1]", ["design.blocks.D.InitialCondition[1]", "design.blocks.D.InitialCondition[3]"])):
    r = run(chain({"type": "Delay", "DelayLength": "3", "InitialCondition": ic}, {"u": dict(s84, ints=[1, 2, 3, 4])}))
    assert sorted(r["parameter_quantization"]) == want, (ic, r.get("parameter_quantization"))
r = run(chain({"type": "UnitDelay", "InitialCondition": "0.1"}, {"u": dict(s84, ints=[1, 2])}))
assert list(r["parameter_quantization"]) == ["design.blocks.D.InitialCondition"], r["parameter_quantization"]

fir = {"type": "DiscreteFir", "Coefficients": "[0.1 0.25 0.3]", "CoefDataTypeStr": "fixdt(1,16,8)",
       "OutDataTypeStr": "fixdt(1,32,16)", "AccumDataTypeStr": "fixdt(1,32,16)", "ProductDataTypeStr": "fixdt(1,32,16)"}
q = {"design": {"blocks": {"u": {"type": "Inport", "PortDimensions": "2"}, "B": fir, "y": {"type": "Outport"}},
                "lines": [{"src": "u", "dst": "B"}, {"src": "B", "dst": "y"}]},
     "inputs": {"u[1]": dict(s84, ints=[1, 2, 3, 4]), "u[2]": dict(s84, ints=[5, 6, 7, 8])}}
for engine in ("python", "auto"):
    r = run(q, engine)
    assert sorted(r["parameter_quantization"]) == ["design.blocks.B.Coefficients[1]", "design.blocks.B.Coefficients[3]"], \
        (engine, r.get("parameter_quantization"))

dl = {"type": "DirectLookupND", "NumberOfTableDimensions": "1", "InputsSelectThisObjectFromTable": "Element",
      "Table": "[1.25 -3.5 7.0625 2 0.5]", "TableDataTypeStr": "fixdt(1,16,4)"}
q = {"design": {"blocks": {"x1": {"type": "Inport"}, "B": dl, "y": {"type": "Outport"}},
                "lines": [{"src": "x1", "dst": "B", "dport": 1}, {"src": "B", "dst": "y"}]},
     "inputs": {"x1": {"s": 0, "wl": 8, "fl": 0, "ints": [0, 4, 3, 9]}}}
for engine in ("python", "auto"):
    w = run(q, engine)["simulink_warnings"]
    assert not any("Multiport Switch" in u["why"] or "MPSwitch" in str(u) for u in w["unchecked"] + w["expected"]), w
    assert [u["block"] for u in w["unchecked"]] == ["B"] and w["unchecked"][0]["why"].startswith("Direct Lookup"), w
dl2 = dict(dl, DiagnosticForOutOfRangeInput="None")
q["design"]["blocks"]["B"] = dl2
assert run(q)["simulink_warnings"] == {"expected": [], "unchecked": [], "overflow_evaluated": False}
q["design"]["blocks"]["B"] = dict(dl, TableDataTypeStr="Inherit: Inherit from 'Table data'")
r = run(q)
assert r["status"] == "ok" and r["metrics"]["engine"] == "python-float" and "simulink_warnings" in r, r

# further diagnostics locations (more_locations.json holds the requests)
F1B = json.loads((here / "more_locations.json").read_text())
for engine in ("python", "auto"):
    # D1: a 2-D Direct Lookup table's off-grid entries as Table[r,c]
    r = run(F1B["D1_dlut2d_table_index"], engine)
    assert sorted(r["parameter_quantization"]) == ["design.blocks.B.Table[%s]" % rc for rc in
                                                   ("1,2", "2,1", "2,3", "3,3")], r.get("parameter_quantization")
    # D2: a fixed-point Column Direct Lookup reports its vector as B[1] .. B[R] and its cost under B (outputs and
    # table entries); an Element 2-D table's cost grows with the table
    r = run(F1B["D2_dlut_column_cost"], engine)
    assert sorted(r["outputs"]) == ["B[1]", "B[2]", "x1", "y[1]", "y[2]"], sorted(r["outputs"])
    assert {"B[1]", "B[2]"} <= set(r["compiled_types"]), r["compiled_types"]
    assert sorted(r["cost"]["by_block"]) == ["B", "x1"] and r["cost"]["by_block"]["B"]["hwbits"] == 2 * 16 + 6 * 16, \
        r["cost"]["by_block"]
    r = run(F1B["D2_dlut_column_outputs_B"], engine)
    assert r["status"] == "error" and "B[1]" in r["message"] and "vector" in r["message"], r
    r = run(F1B["D2_ref_dlut_element_cost"], engine)
    assert r["cost"]["by_block"]["B"]["hwbits"] == 16 + 6 * 16, r["cost"]["by_block"]
    # D3: an HDL RAM's initial value under RAMInitialValue, a Data Store's under the Data Store Memory's InitialValue
    for k in ("D3_hdlram_Simple", "D3_hdlram_Dualp", "D3_hdlram_Single"):
        r = run(F1B[k], engine)
        assert list(r["parameter_quantization"]) == ["design.blocks.R.RAMInitialValue"], (k, r["parameter_quantization"])
    r = run(F1B["D3_datastore"], engine)
    assert list(r["parameter_quantization"]) == ["design.blocks.M.InitialValue"], r["parameter_quantization"]
    # D4: the floating-point path refuses diagnostics / cost / outputs "all" instead of dropping them
    q = dict(F1B["D4_float_no_diagnostics"])
    for k, v in (("diagnostics", True), ("cost", True), ("outputs", "all"), ("outputs", ["C"])):
        o = {"diagnostics": False, "cost": False, "outputs": "outports"}
        o[k] = v
        r = run(dict(q, **o), engine)
        assert r["status"] == "error" and r["code"] == "UNSUPPORTED" and r["where"] == k, (k, r)
    r = run(dict(q, diagnostics=False, cost=False, outputs=["y"]), engine)
    assert r["status"] == "ok" and list(r["outputs"]) == ["y"], r
    # D6: a single integrator's initial condition / limits rounded to single are listed
    r = run(F1B["D6_zD6_s_FE_ic_01"], engine)
    assert r["parameter_quantization"] == {"design.blocks.S.InitialCondition": {
        "written": "0.1", "type": "single", "used": "0.10000000149011612", "why": "rounded to the type's precision"}}, r
    r = run(F1B["D6_zD6_s_FE_lim_01"], engine)
    assert sorted(r["parameter_quantization"]) == ["design.blocks.S.LowerSaturationLimit",
                                                   "design.blocks.S.UpperSaturationLimit"], r["parameter_quantization"]
print("PASS list subscripts, vector FIR copies, Direct Lookup switch notes, float-path warnings field, further locations")
