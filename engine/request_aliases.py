"""Refusal-only public JSON syntax. Numeric defaults belong to canonical blocks."""
from collections import defaultdict
import math
import re

import fxnum
from parameter_names import NAMES

_NAMES = {
    "Logic": "LogicalOperator", "RelOp": "RelationalOperator",
    "Multiply": "Product", "Add": "Sum", "Saturate": "Saturation",
    "AbsoluteValue": "Abs", "SquareRoot": "Sqrt",
    "FIR": "DiscreteFir", "FIRFilter": "DiscreteFir",
    "DiscreteFIRFilter": "DiscreteFir", "DiscreteFIR": "DiscreteFir",
    "MultiPortSwitch": "MultiportSwitch", "Unit Delay": "UnitDelay",
    "Data Type Conversion": "DataTypeConversion",
    "DiscreteTimeIntegrator": "DiscreteIntegrator", "MathFunction": "Math",
}
_FIELDS = {
    "UnitDelay": {"InitialValue": "InitialCondition"},
    "Delay": {"InitialValue": "InitialCondition"},
    "RelationalOperator": {"RelOp": "Operator"},
    "MinMax": {"Operator": "Function"},
    "BitwiseOperator": {"Operator": "logicop"},
    "ShiftArithmetic": {"Direction": "BitShiftDirection", "Bits": "BitShiftNumber"},
}
_NUMBER = r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_ROW = re.compile(r"\s*\[\s*(" + _NUMBER + r")(?:\s*,\s*|\s+)(" + _NUMBER +
                  r")(?:\s*,\s*|\s+)(" + _NUMBER + r")\s*\]\s*")


def _matrix(value):
    """Rectangular literal rows, with independent real scalar entries.
    Use the engine's scalar parser. No general evaluator or MATLAB code."""
    if not isinstance(value, str) or len(value) > 8192:
        return None
    t = value.strip(" \t")
    if not t.startswith("[") or not t.endswith("]") or not re.fullmatch(
            r"(?:sqrt|[0-9+*/().eE^,; \t-])+", t[1:-1]):
        return None
    rows = []
    for row in t[1:-1].split(";"):
        # If commas separate entries, blanks around binary signs could be a
        # second expression in MATLAB. Require compact entries in either form.
        parts = re.split(r"[ \t]*,[ \t]*|[ \t]+", row.strip())
        if not parts or (rows and len(parts) != len(rows[0])):
            return None
        result = []
        for s in parts:
            if not s or len(s) > 128:
                return None
            val = fxnum.canonical(s, "scalar")
            if isinstance(val, fxnum.NumError):
                return None
            try:
                num = float(val)
            except (ValueError, OverflowError):
                return None
            if not math.isfinite(num):
                return None
            result.append(repr(num))
        rows.append(result)
    return "[" + "; ".join(" ".join(r) for r in rows) + "]"


def _rewrite(name, b, ports):
    """Translate one block. Return a source signedness constraint if needed."""
    from fxgraph_lib import GraphError

    def require(test, field, message):
        if not test:
            raise GraphError("BAD_PARAM", "design.blocks." + name + "." + field, message)

    def pair():
        require(ports == [1, 2], "type", "Connect both operands once, on ports 1 and 2.")

    def shift_count(field):
        x = b.get(field)
        count = fxnum.canonical(x, "int") if isinstance(x, str) and len(x) < 160 else None
        require(isinstance(count, str) and re.fullmatch(r"[0-9]+", count), field,
                "Supply a nonnegative integer shift count. Negative counts are refused in shorthand.")

    def rename(src, dst):
        require(dst not in b and isinstance(b.get(src), str), src,
                "Supply just one text value for %s or %s." % (src, dst))
        b[dst] = b.pop(src)

    old = b.get("type")
    sign = None
    if old in _NAMES and old not in NAMES:
        if old in ("Multiply", "Add"):
            pair()
            require("Inputs" not in b and "Multiplication" not in b, "Inputs",
                    "Use the canonical block to specify input signs or a multiplication mode.")
        if old == "SquareRoot":
            require("Operator" not in b, "Operator", "Use Sqrt to specify the operator.")
        if old == "Logic":
            op = str(b.get("Operator", "")).strip()
            require(op, "Operator", "Specify the gate operator.")
            if op.upper() == "NOT":
                require(str(b.get("Inputs", "1")).strip() == "1" and ports == [1], "Inputs",
                        "NOT has one input. Remove a conflicting Inputs count and wire only port 1.")
            else:
                count = str(b.get("Inputs", "2"))
                require(count == str(len(ports)) and ports == list(range(1, len(ports)+1)), "Inputs",
                        "Wire every declared gate input once, starting at port 1.")
        if _NAMES[old] == "DiscreteFir":
            # A bare FIR names the library block. Leave its dialog taps
            # omitted so the canonical compiler owns the default and notice.
            bare = old == "FIR" and set(b) == {"type"} and ports == [1]
            if bare:
                sign = 1
            require("Coefficients" in b or bare, "Coefficients", "Give the dialog taps explicitly.")
            require(str(b.get("CoefSource", "Dialog parameters")).strip().lower() in ("dialog parameters", "dialog"), "CoefSource",
                    "Coefficients would be inactive with this CoefSource. Choose dialog taps or a canonical port-fed filter.")
        if old == "RelOp":
            require(bool(str(b.get("Operator", b.get("RelOp", ""))).strip()), "Operator",
                    "Specify the comparison explicitly on RelOp.")
            if b.get("Operator", b.get("RelOp")) not in ("isInf", "isNaN", "isFinite"):
                pair()
        if old == "MathFunction":
            require(b.get("Operator") in ("square", "magnitude^2", "reciprocal"), "Operator",
                    "Specify square, magnitude^2 or reciprocal explicitly.")
        b["type"] = _NAMES[old]
    elif old in ("Divide", "Subtract"):
        pair()
        require("Inputs" not in b and "Multiplication" not in b, "Inputs",
                "Remove the competing signs or use the canonical operation.")
        # These are the original Divide and Subtract signs.
        b.update(type="Product" if old == "Divide" else "Sum", Inputs="*/" if old == "Divide" else "+-")
    elif old in ("Min", "Max"):
        require(not {"Function", "Operator"} & b.keys(), "Function", "Specify min or max only once.")
        require(str(b.get("Inputs", "1")) == str(len(ports)), "Inputs",
                "MinMax defaults to one input. Write Inputs explicitly for multiple ports.")
        b.update(type="MinMax", Function=old.lower())
    elif old == "DeadZone" and ("Start" in b or "End" in b):
        rename("Start", "LowerValue")
        rename("End", "UpperValue")
    elif old == "Shift":
        if not {"BitShiftDirection", "BitShiftNumber"} <= b.keys():
            return None
        b["type"] = "ShiftArithmetic"
        sign = 1
    elif old == "ShiftRight" or (old == "BitShift" and ("BitShiftDirection" in b or "BitShiftNumber" in b)):
        require("mode" not in b and "N" not in b and ports == [1], "type",
                "Supply one direction and count and one unsigned data input.")
        if old == "ShiftRight":
            rename("ShiftAmount", "N")
            direction = "Right"
        else:
            rename("BitShiftNumber", "N")
            direction = b.pop("BitShiftDirection", None)
        require(direction in ("Left", "Right"), "BitShiftDirection", "Specify Left or Right.")
        shift_count("N")
        b.update(type="BitShift", mode="Shift %s Logical" % direction)
        sign = 0

    t = b["type"]
    arithmetic = t == "ShiftArithmetic" and (old == "Shift" or "Direction" in b or "Bits" in b)
    if arithmetic:
        require(ports == [1] and b.get("BitShiftNumberSource", "Dialog") == "Dialog", "type",
                "Use one port and a constant dialog count.")
        require(("Bits" in b or "BitShiftNumber" in b) and ("Direction" in b or "BitShiftDirection" in b),
                "BitShiftNumber", "Supply the direction and count together.")
    for src, dst in _FIELDS.get(t, {}).items():
        if src in b:
            rename(src, dst)
    if arithmetic:
        shift_count("BitShiftNumber")
    if t == "RelationalOperator" and b.get("Operator") == "!=":
        b["Operator"] = "~="
    if t == "BitwiseOperator" and str(b.get("logicop", "")).strip() == "NOT":
        require(str(b.get("NumInputPorts", "1")).strip() == "1" and ports == [1], "NumInputPorts",
                "Bitwise NOT has one operand. Correct the count and wiring.")
    if t == "ExtractBits" and ("LowerBit" in b or "UpperBit" in b):
        require(not {"bitsToExtract", "numBits", "bitIdxRange"} & b.keys(), "bitIdxRange",
                "Supply one range convention only.")
        lo, hi = b.pop("LowerBit", None), b.pop("UpperBit", None)
        require(all(isinstance(x, str) and re.fullmatch(r"[0-9]{1,3}", x) for x in (lo, hi))
                and int(lo) <= int(hi) < 128, "LowerBit", "Use unsigned inclusive endpoints in increasing order.")
        # Preserve the library scaling unless outScalingMode was actually written.
        b.update(bitsToExtract="Range of bits", bitIdxRange=f"[{lo} {hi}]")
        sign = 0
    if t == "BiquadFilter" and ("Numerator" in b or "Denominator" in b):
        require("BiQuadCoeffs" not in b and all(isinstance(b.get(k), str) for k in ("Numerator", "Denominator")),
                "BiQuadCoeffs", "Use one pair of normalized triples or one BiQuadCoeffs row.")
        num, den = (_ROW.fullmatch(b.pop(k)) for k in ("Numerator", "Denominator"))
        require(num and den and re.fullmatch(r"1(?:\.0+)?", den[1]), "Denominator",
                "Supply three numerator and three denominator entries with a0 equal to one.")
        b["BiQuadCoeffs"] = "[" + " ".join(num.groups() + den.groups()) + "]"
    if t == "BitwiseOperator" and str(b.get("UseBitMask", "on")).strip().lower() == "on" and \
            re.fullmatch(r"0[xX][0-9a-fA-F]{1,2}", str(b.get("BitMask", ""))):
        b["BitMask"] = str(int(b["BitMask"], 16))
    if t == "Gain" and str(b.get("Multiplication", "")).strip().startswith("Matrix(K*u)") and \
            re.search(r"sqrt|[/^*]", str(b.get("Gain", ""))):
        value = _matrix(b.get("Gain"))
        if value is not None:
            b["Gain"] = value
    return sign

def _inactive(b):
    t = b["type"]
    keys = set()
    if t == "LogicalOperator" and b.get("Operator") == "NOT":
        keys.add("Inputs")
    if t == "BitwiseOperator":
        if str(b.get("UseBitMask", "on")).strip() == "on":
            keys.add("NumInputPorts")
        else:
            keys.update(("BitMask", "BitMaskRealWorld"))
        if b.get("logicop") == "NOT":
            keys.update(("UseBitMask", "BitMask", "BitMaskRealWorld"))
    if t == "DiscreteIntegrator" and b.get("LimitOutput", "off") == "off":
        keys.update(("LowerSaturationLimit", "UpperSaturationLimit"))
    if t == "DiscreteFir" and b.get("FilterStructure", "Direct form") == "Direct form":
        keys.add("TapSumDataTypeStr")
    if t == "BiquadFilter":
        keys.update(("ICnum", "ICden", "FilterObject"))
    if t == "ShiftArithmetic" and b.get("CheckOORBitShift", "off") == "off":
        keys.add("DiagnosticForOORShift")
    if t == "MultiportSwitch" and b.get("DataPortOrder") != "Specify indices":
        keys.add("DataPortIndices")
    if t == "DataTypeConversion" and b.get("OutDataTypeStr") == "boolean":
        keys.update(("ConvertRealWorld", "RndMeth", "SaturateOnIntegerOverflow"))
    if t == "MinMax" and str(b.get("Inputs", "1")) != "1":
        keys.update(("CollapseMode", "CollapseDim"))
    if t == "Delay" and b.get("DelayLengthSource", "Dialog") == "Dialog":
        keys.add("DelayLengthUpperLimit")
    if t == "Switch" and b.get("Criteria") == "u2 ~= 0":
        keys.add("Threshold")
    if t == "Switch" and b.get("OutDataTypeStr") == "boolean":
        keys.update(("RndMeth", "SaturateOnIntegerOverflow"))
    return sorted(keys & b.keys())


def _notice(name, original, b):
    from blockspec import DEFAULTS, JSON_LIBRARY_DEFAULTS
    from fxiir import BQ_DEFAULTS
    t = b["type"]
    defaults = dict(BQ_DEFAULTS if t == "BiquadFilter" else DEFAULTS.get(t, {}))
    defaults.update(JSON_LIBRARY_DEFAULTS.get(t, {}))
    defaults = {k: v for k, v in defaults.items() if k not in b}
    if t == "LogicalOperator" and b.get("Operator") == "NOT":
        defaults.pop("Inputs", None)
    if t == "ExtractBits":
        defaults.pop("numBits", None)
    return dict(code="REQUEST_ALIAS", block=name, written=original, effective=b, defaults=defaults,
                inactive=_inactive(b), ignored=[], message="Request shorthand translated to " + t + ".")


def candidate(req, error, notes):
    """One transaction. A later refusal carries the rewrites already attempted."""
    if error.code not in ("UNKNOWN_BLOCK_TYPE", "BAD_PARAM", "UNSUPPORTED", "BAD_CONNECTION", "MISSING_FIELD"):
        return None
    d = req.get("design") if isinstance(req, dict) else None
    if not isinstance(d, dict) or not isinstance(d.get("blocks"), dict) or not isinstance(d.get("lines"), list):
        return None
    ports = defaultdict(list)
    for line in d["lines"]:
        if not isinstance(line, dict) or not isinstance(line.get("dst"), str) or not isinstance(line.get("src"), str):
            return None
        p = line.get("dport", 1)
        if type(p) is not int:
            return None
        ports[line["dst"]].append(p)
    blocks = d["blocks"].copy()
    changed = False
    for name, old in d["blocks"].items():
        if not isinstance(old, dict) or not isinstance(old.get("type"), str):
            return None
        b = old.copy()
        sign = _rewrite(name, b, sorted(ports[name]))
        if old == b:
            continue
        at = "design.blocks." + name
        changed |= error.where == at or str(error.where).startswith(at + ".")
        note = _notice(name, old, b)
        if sign is not None:
            note["required_input_sign"] = sign
        notes.append(note)
        blocks[name] = b
    if not changed:
        notes.clear()
        return None
    # Reject an inactive conflicting setting even when a different block
    # triggered the retry. Canonical successes never pass through here.
    from fxgraph_lib import GraphError
    for name, b in blocks.items():
        where = "design.blocks." + name
        if b["type"] == "DiscreteFir" and "Coefficients" in b and str(b.get("CoefSource", "")).strip().lower() == "input port":
            raise GraphError("BAD_PARAM", where + ".Coefficients", "Coefficients are inactive with an input port source.")
        if b["type"] == "LogicalOperator" and str(b.get("Operator", "")).strip() == "NOT" and str(b.get("Inputs", "1")) != "1":
            raise GraphError("BAD_PARAM", where + ".Inputs", "NOT is unary. Remove the conflicting count.")
    return dict(req, design=dict(d, blocks=blocks))


def checked(req, res, notes):
    """Require the actual compiled input type. Do not assume a wire's sign."""
    import fxgraph_lib as G
    blocks = req["design"]["blocks"]
    types = res.get("compiled_types") or {}
    ignored = res.get("ignored_parameters") or {}
    wires = {w["dst"]:w["src"] for w in req["design"]["lines"] if w.get("dport", 1) == 1}
    for note in notes:
        name = note["block"]
        b = blocks[name]
        if "required_input_sign" in note:
            sign = note["required_input_sign"]
            source = wires.get(name)
            typ = str(types.get(source))
            m = re.fullmatch(r"fixdt\(([01]),(\d+),-?\d+\)", typ)
            if not m or int(m[1]) != sign:
                raise G.GraphError("BAD_PARAM", "design.blocks." + name + ".type",
                                   "This shorthand requires a known %s input. Specify the canonical operation." %
                                   ("signed" if sign else "unsigned"))
            if b["type"] == "ExtractBits" and int(note["written"]["UpperBit"]) >= int(m[2]):
                raise G.GraphError("BAD_PARAM", "design.blocks." + name + ".UpperBit",
                                   "UpperBit is outside the input word. Use an in-range bitIdxRange.")
        from parameter_door import EVERY
        fields = set(b) & EVERY
        for owner, keys in ignored.items():
            if owner == name or (owner.startswith(name + "[") and owner not in blocks):
                fields.update(k for k in keys if k in b)
        note["ignored"] = sorted(fields)
        for key, value in (res.get("assumed_defaults") or {}).get(name, {}).items():
            if key not in b and key not in ("Inputs", "numBits"):
                note["defaults"].setdefault(key, value)
        if fields or note["inactive"]:
            note["message"] += " Review the inactive and ignored field lists."
    return dict(res, warnings=list(res.get("warnings") or []) + notes)
