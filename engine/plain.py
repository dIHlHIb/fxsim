"""E1 answers plain designs: one sample rate, no condition of any kind, scalars and plain vectors only. Everything else is refused here by name, before the design is read further."""
import re

CONDITIONS = {"EnablePort": "an enabled subsystem", "TriggerPort": "a triggered subsystem", "ResetPort": "a resettable subsystem",
              "ActionPort": "an action subsystem", "StateControl": "a synchronous subsystem", "EnabledOutport": "a conditional subsystem",
              "If": "an If block", "SwitchCase": "a Switch Case block", "Merge": "a Merge of conditional subsystems", "ForEach": "a For Each subsystem"}
PORTED = {"UnitDelayEnabledSynchronous": "an enable port", "UnitDelayResettableSynchronous": "a reset port",
          "UnitDelayEnabledResettableSynchronous": "enable and reset ports", "TappedDelayEnabledSynchronous": "an enable port",
          "HDLRAM": "a write enable", "HDLFIFO": "push and pop ports", "HDLFIRFilter": "a valid port", "HDLFIRDecimator": "a valid port"}
RATES = ("Downsample", "Upsample", "RateTransition", "FIRDecimation", "FIRInterpolation", "CICDecimation", "CICInterpolation", "Repeat", "ZeroOrderHold",
         "HDLFIRDecimator")
PORTS = {"ShowEnablePort": ("off",), "ExternalReset": ("none",), "InitialConditionSource": ("dialog", "internal"), "InitialStatesSource": ("dialog",),
         "CountResetPort": ("off",), "CountLoadPort": ("off",), "CountEnbPort": ("off",), "CountDirPort": ("off",), "rst_port": ("off",),
         "ResetInputPort": ("off",), "EnableInputPort": ("off",), "ShowStatePort": ("off",)}


LISTS = ("Table", "BiQuadCoeffs", "ScaleValues", "CaseConditions", "BreakpointsData", "OutValues")   # tables and lists: no signal takes their shape


def size_of(text):
    """(rows, columns) of a matrix written out in numbers, or None"""
    t = str(text).strip()
    body = t[1:-1] if t.startswith("[") and t.endswith("]") else t
    if "[" in body or "]" in body:
        return None
    rows = [[x for x in re.split(r"[\s,]+", line.strip()) if x] for line in re.split(r"[;\n]", body) if line.strip()]
    if not rows or len({len(x) for x in rows}) != 1:
        return None
    return len(rows), len(rows[0])


def gain_fits(b, width):
    """whether Matrix(K*u) gives a scalar or a plain vector: K one number, or u a vector and as many columns in K as u has values (of a scalar u a larger
    K makes a column or a row)"""
    size = size_of(b.get("Gain", "1"))
    return size is not None and (size == (1, 1) or width > 1 and size[1] == width)


def shape(b):
    """(parameter, what it is) of a row, a column or a matrix that a block declares or makes, or None"""
    kind = b["type"]
    for k in ("PortDimensions", "Dimensions"):
        if len(re.findall(r"-?\d+", str(b.get(k, "")))) > 1:
            return k, "a signal of the size %s, no scalar and no plain vector" % b[k]
    if kind == "Reshape" and str(b.get("OutputDimensionality", "1-D array")).strip() != "1-D array":
        return "OutputDimensionality", "a Reshape into %s" % b["OutputDimensionality"]
    if kind == "Concatenate" and not str(b.get("Mode", "Vector")).strip().startswith("Vector"):
        return "Mode", "a multidimensional concatenation"
    if kind == "Selector" and str(b.get("NumberOfDimensions", "1")).strip() != "1":
        return "NumberOfDimensions", "a Selector in more than one dimension"
    how = str(b.get("Multiplication", "Element-wise")).strip()
    if kind == "Product" and not how.startswith("Element-wise") or kind == "Gain" and not how.startswith(("Element-wise", "Matrix(K*u)")):
        return "Multiplication", "a matrix product that can give a row or a matrix"
    if kind == "Math" and str(b.get("Operator", "")).strip() in ("transpose", "hermitian"):
        return "Operator", "a transpose"
    if kind == "DirectLookupND" and "Matrix" in str(b.get("InputsSelectThisObjectFromTable", "")):
        return "InputsSelectThisObjectFromTable", "a matrix out of a table"
    if kind == "Constant" and str(b.get("VectorParams1D", "on")).strip().lower() != "on" and "[" in str(b.get("Value", "")):
        return "VectorParams1D", "a Constant that keeps its row or column"
    for k, v in sorted(b.items()):
        if k == "Gain" and how.startswith("Matrix(K*u)"):
            if re.search(r"'|[A-Za-z]{2}", str(v).replace("e", "")):
                return k, "a gain matrix that is not written out in numbers"
            continue   # (its size against the signal is checked once the widths are known: gain_fits)
        if k in LISTS or k.startswith("Breakpoints") or k in ("Script", "Description", "Tag", "Name", "AttributesFormatString") or k.endswith("DataTypeStr"):
            continue
        v = re.sub(r"(?<![\])\w.'])'[^']*'", "0", str(v))   # (the quotes around a text, bin2dec('1101'), are no transpose)
        if re.search(r";|\breshape\b|[\])\w.]\s*\.?'", v) and re.search(r"[\[(\d]", v):
            return k, "%s = %s, a column or a matrix" % (k, v[:60])
    return None


def reason(design):
    """(place under design, what it is) of the first thing that is not plain, or None"""
    blocks = design.get("blocks") if isinstance(design, dict) else None
    periods = {}
    for n, b in sorted(blocks.items()) if isinstance(blocks, dict) else ():   # (by name: the order of the JSON says nothing)
        if not isinstance(b, dict) or not isinstance(b.get("type"), str):
            continue
        kind = b["type"]
        if kind in CONDITIONS:
            return "blocks.%s" % n, CONDITIONS[kind]
        if kind in PORTED:
            return "blocks.%s" % n, "a %s, a block with %s" % (kind, PORTED[kind])
        if kind in RATES:
            return "blocks.%s" % n, "a %s, a block that changes or sets a sample rate" % kind
        for k, plain in PORTS.items():
            if k in b and str(b[k]).strip().lower() not in plain + ("",):
                return "blocks.%s.%s" % (n, k), "%s = %s, a control or an initial value from a port" % (k, b[k])
        found = shape(b)
        if found:
            return "blocks.%s.%s" % (n, found[0]), found[1]
        for k in ("SampleTime", "tsamp", "samptime", "CountSampTime"):
            text = str(b.get(k, "-1")).strip()
            if text in ("-1", "", "inf", "Inf", "[inf 0]", "[Inf 0]"):
                continue
            parts = text.strip("[]").replace(",", " ").split()
            if len(parts) == 2 and not re.fullmatch(r"[+-]?0*\.?0*", parts[1]):
                return "blocks.%s.%s" % (n, k), "a sample time with an offset"
            periods.setdefault(_period(parts[0] if parts else text), (n, k))
            if len(periods) > 1:
                return "blocks.%s.%s" % (n, k), "a second sample rate"
    return None


def _period(text):
    from fractions import Fraction
    try:
        return Fraction(text)
    except (ValueError, ZeroDivisionError):
        return text


def check(design, where="design"):
    found = reason(design)
    if found:
        from fxgraph_lib import GraphError
        raise GraphError("UNSUPPORTED", "%s.%s" % (where, found[0]), "this release answers designs with one sample rate and without conditions, on scalars and plain vectors; here stands %s"
                         % found[1])
