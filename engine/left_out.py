"""Parameters that mean one thing left out of a request and another left out of a saved model. A request takes the value of the library block; a saved model
leaves a parameter out where it equals the block type's built-in value. Where the two differ, somebody who copies a block from a model file as the file has it
gets the answer of another design. So an answer names each of them that was left out, with the value used: it changes nothing else."""
import re
from fxpattern import Late

ON = ("off", "on")   # (value used here, value of a saved model that leaves it out)
LOGICAL = ("boolean", "Inherit: Logical (boolean or double, by the model's setting BooleanDataType)")
TABLE = {
    "Abs": {"SaturateOnIntegerOverflow": ON}, "Bias": {"SaturateOnIntegerOverflow": ON},
    "DataTypeConversion": {"SaturateOnIntegerOverflow": ON, "RndMeth": ("Floor", "Zero")},
    "Switch": {"SaturateOnIntegerOverflow": ON, "InputSameDT": ON, "Criteria": ("u2 > Threshold", "u2 >= Threshold")},
    "MultiportSwitch": {"SaturateOnIntegerOverflow": ON, "InputSameDT": ON},
    "RelationalOperator": {"Operator": ("<=", ">="), "RndMeth": ("Simplest", "Nearest"), "InputSameDT": ON, "OutDataTypeStr": LOGICAL},
    "LogicalOperator": {"AllPortsSameDT": ON, "OutDataTypeStr": LOGICAL},
    "ShiftArithmetic": {"BitShiftNumber": ("8", "0")},
    "Selector": {"Indices": ("[1 3]", "1")}, "Mux": {"Inputs": ("2", "4")}, "Demux": {"Outputs": ("2", "4")},
    "DiscreteIntegrator": {"InitialConditionSetting": ("Auto", "Output")},
    # (SampleTime of the Unit Delay and the integrator: a saved model writes -1 out, a recording, and leaves out only a 1 that was set on purpose;
    # beside another period that is a second rate, which this release does not answer in any case)
    # (Rate Limiter, SampleTimeMode: left out it is 'continuous', with which Simulink does not run a fixed-point signal, so no model that runs leaves it out)
    "Lookup1D": {"InternalRulePriority": ("Speed", "Precision"), "RndMeth": ("Simplest", "Floor")},
    "Lookup2D": {"InternalRulePriority": ("Speed", "Precision"), "RndMeth": ("Simplest", "Floor")},
}
SAYS = "left out here, so the library's value was used; a model file that leaves it out means the other value"
_FIX = Late(r"fixdt\(([01]),(\d+),(-?\d+)\)")


def _numbers(t):
    """(lowest, highest, fraction length) of a type's stored integers, or None"""
    if t == "boolean":
        return 0, 1, 0
    m = _FIX.fullmatch(str(t).replace(" ", ""))
    if not m:
        return None
    s, w, f = map(int, m.groups())
    return (-(1 << (w - 1)) if s else 0), (1 << (w - s)) - 1, f


def _fits(a, b):
    """whether every value of type a stands in the range of type b, also after a rounding up or down to its last place"""
    a, b = _numbers(a), _numbers(b)
    if not a or not b:
        return False
    up = max(a[2], b[2])
    step = 0 if b[2] >= a[2] else 1 << (up - b[2])
    low, high = a[0] << (up - a[2]), a[1] << (up - a[2])
    if step:   # (to the next multiple of the last place, below and above)
        low, high = low // step * step, -(-high // step) * step
    return low >= b[0] << (up - b[2]) and high <= b[1] << (up - b[2])


def _no_effect(kind, name, own, data, period, own_block):
    """only what is plain from the types: equal input types make the rule on unlike ones empty; a value that always fits needs no saturation; no fraction bit
    lost, no rounding"""
    known = bool(data) and None not in data
    if kind == "DataTypeConversion" and "Stored Integer" in str(own_block.get("ConvertRealWorld", "")):   # (the integer itself goes over, not the value)
        own, data = _FIX.sub(r"fixdt(\1,\2,0)", str(own)), [_FIX.sub(r"fixdt(\1,\2,0)", str(t)) if t else t for t in data]
    if name in ("InputSameDT", "AllPortsSameDT") or (kind, name) == ("RelationalOperator", "RndMeth"):
        return known and len(set(data + ([own] if name == "AllPortsSameDT" else []))) == 1   # (all ports: the output is one of them)
    if name == "SampleTime":
        return period == 1
    if name == "InitialConditionSetting":   # (recorded: Output and Auto are the same at Forward Euler, and differ from the first step on at the two others)
        return "Forward Euler" in str(own_block.get("IntegratorMethod", "Integration: Forward Euler"))
    if name == "SaturateOnIntegerOverflow" and kind in ("DataTypeConversion", "Switch", "MultiportSwitch"):
        return known and all(_fits(t, own) for t in data)
    if kind == "Abs":
        return known and bool(_numbers(data[0])) and _numbers(data[0])[0] == 0 and _fits(data[0], own)
    if (kind, name) == ("DataTypeConversion", "RndMeth"):
        a, b = _numbers(data[0]) if known else None, _numbers(own)
        return bool(a and b) and b[2] >= a[2]
    return False


def _period(req):
    out = {str(b.get("SampleTime", "-1")).strip() for b in req["design"]["blocks"].values() if isinstance(b, dict) and b.get("type") == "Inport"} - {"-1"}
    out |= {str((req.get("hw") or {}).get("FixedStep", "")).strip()} - {""}
    try:
        return {float(x) for x in out}.pop() if len({float(x) for x in out}) == 1 else None if out else 1
    except ValueError:
        return None


def assumed(req, types):
    """{"says": the sentence, "left_out": [{"parameter", "used", "model_file", "blocks"}]} or None. types: the compiled type of each block, as in the reply"""
    try:
        blocks, found, types = req["design"]["blocks"], {}, types or {}
        for n, b in sorted(blocks.items()):
            for name, (used, other) in TABLE.get(b.get("type") if isinstance(b, dict) else None, {}).items():
                if name in b or name == "BitShiftNumber" and str(b.get("BitShiftNumberSource", "Dialog")).strip() != "Dialog":
                    continue
                if name == "Indices" and str(b.get("IndexOptions", "Index vector (dialog)")).strip() != "Index vector (dialog)":
                    continue
                into = {x.get("dport", 1): x["src"] for x in req["design"].get("lines") or () if x.get("dst") == n}
                skip = {"Switch": (2,), "MultiportSwitch": (1,)}.get(b["type"], ())
                data = [types.get(s) if "/" not in s or s in types else None for p, s in sorted(into.items()) if p not in skip]
                if not _no_effect(b["type"], name, types.get(n), data, _period(req), b):
                    found.setdefault((name, used, other), []).append(n)
        if not found:
            return None
        return {"says": SAYS, "left_out": [{"parameter": k[0], "used": k[1], "model_file": k[2], "blocks": v} for k, v in sorted(found.items())]}
    except Exception:   # (the words are no reason to lose an answer)
        return None


def _outputs(res):
    return {n: {k: v for k, v in y.items() if k in ("type", "s", "wl", "fl", "slope", "ints", "bool", "vals", "hex")} for n, y in (res.get("outputs") or {}).items()}


def _plain(req, types, counted, name, n):
    """what the setting written the other way gives at one block, where that is plain without a run: "not known" (ports of unlike types under a rule that
    asks for one type: the engine refuses them), "same" (ports of one type; a block that wrapped at no step has nothing to saturate), or None"""
    b = req["design"]["blocks"][n]
    if name in ("InputSameDT", "AllPortsSameDT") or (b["type"], name) == ("RelationalOperator", "RndMeth"):
        skip = {"Switch": (2,), "MultiportSwitch": (1,)}.get(b["type"], ())
        ports = [x for x in req["design"]["lines"] if x["dst"] == n and x.get("dport", 1) not in skip]
        known = [types.get(x["src"]) or types.get(x["src"] + "[1]") if x.get("sport", 1) == 1 else None for x in ports]
        if name == "AllPortsSameDT":
            known.append(types.get(n) or types.get(n + "[1]"))
        if not ports or not all(known) or not all(_numbers(t) for t in known):
            return None
        return "same" if len(set(known)) == 1 else "not known" if name != "RndMeth" else None
    if name == "SaturateOnIntegerOverflow" and counted:
        lanes = [n] if n in types else [x for x in types if x.startswith(n + "[")]   # (a vector is counted value by value)
        if lanes and all(_numbers(types[x]) and x in counted and not counted[x].get("wraps") for x in lanes):
            return "same"
    return None


def other_answer(req, res, run, counted=None):
    """[a warning] for each setting left out here whose value in a model file would give another answer on these inputs, or one that is not known: the design is
    run with all of them written first, and one by one only where that differs. run: a design to its answer, or None where
    the design is not run again: then each is named, and that it was not checked"""
    import json
    named = assumed(req, res.get("compiled_types"))
    if not named:
        return []
    mine, rows = _outputs(res), named["left_out"]

    def with_(some):
        d = json.loads(json.dumps(req["design"]))
        for r in some:
            for n in r["blocks"]:
                d["blocks"][n][r["parameter"]] = r["model_file"]
        try:
            other = run(d)
            return "same" if _outputs(other) == mine else "another answer"
        except Exception:
            return "not known"
    rows = [r for r in rows if r["parameter"] != "OutDataTypeStr"]   # (the model's Logical rule is boolean as long as its BooleanDataType is on)
    if not rows:
        return []
    sure = {}
    if run is not None and "outputs" not in req:   # (where other signals than the Outports are asked for, every setting is run)
        types = res.get("compiled_types") or {}
        for i, r in enumerate(rows):
            said = [_plain(req, types, counted, r["parameter"], n) for n in r["blocks"]]
            sure[i] = "not known" if "not known" in said else "same" if set(said) == {"same"} else None
        if "not known" not in sure.values():
            # (all of them together, those too that change nothing alone: with another branch taken, a value may come to a cast that saturates)
            together = with_(rows) if None in sure.values() else "same"
            if together == "same":
                return []
            if len(rows) == 1:   # (asked already)
                sure[0] = together
    elif run is not None and with_(rows) == "same":
        return []
    out = []
    for i, r in enumerate(rows):
        what = "unchecked" if run is None else sure.get(i) or with_([r])
        if what != "same":
            out.append(dict(code="LEFT_OUT", block=", ".join(r["blocks"]), message="%s left out: %s was used; in a model file a left-out one is %s, %s" % (
                r["parameter"], r["used"], r["model_file"], "with another answer on these inputs" if what == "another answer" else
                "and whether that gives another answer here was not checked" if what == "unchecked" else "which this release does not answer")))
    return out
