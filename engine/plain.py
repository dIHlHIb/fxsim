"""E1 answers plain designs: one sample rate, no condition of any kind, scalars and plain vectors only. Everything else is refused here by name, before the design is read further."""
import re
import once_each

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


# a port that is answered where it is the block's only one and nothing the block gives comes back to it: compared with Simulink so
OPEN = {"Delay": {"ShowEnablePort": ("on",), "ExternalReset": ("rising", "falling", "either", "level", "level hold"), "InitialConditionSource": ("input port",)},
        "HDLCounter": {"CountResetPort": ("on",), "CountLoadPort": ("on",), "CountEnbPort": ("on",), "CountDirPort": ("on",)},
        "DiscreteIntegrator": {"ExternalReset": ("rising", "falling", "either", "level", "sampled level"), "InitialConditionSource": ("external",)}}


def behind(design, start):
    """the names of all blocks that the output of start reaches, over lines and tags"""
    blocks, lines = design.get("blocks") or {}, design.get("lines") or ()
    todo, seen = [start], set()
    while todo:
        n = todo.pop()
        b = blocks.get(n) if isinstance(blocks.get(n), dict) else {}
        next_ = [x.get("dst") for x in lines if isinstance(x, dict) and x.get("src") == n]
        if b.get("type") == "Goto":
            next_ += [m for m, c in blocks.items() if isinstance(c, dict) and c.get("type") == "From" and c.get("GotoTag") == b.get("GotoTag")]
        for m in next_:
            if m not in seen:
                seen.add(m)
                todo.append(m)
    return seen


def opened(design, n, b):
    """whether the control port of the block n is one that is answered; None: it has none. A second one, or a way from the block back to it, is not"""
    own = [k for k, v in OPEN.get(b["type"], {}).items() if str(b.get(k, "")).strip().lower() in v]
    if not own:
        return None
    others = [k for k, plain in PORTS.items() if k in b and k not in own and str(b[k]).strip().lower() not in plain + ("",)]
    if len(own) > 1 or others:
        return False
    into = {x.get("src") for x in design.get("lines") or () if isinstance(x, dict) and x.get("dst") == n and (
        b["type"] == "HDLCounter" or str(x.get("dport", 1)) not in ("1", "1.0"))}
    back = behind(design, n)
    return n not in into and not into & back


LISTS = ("Table", "BiQuadCoeffs", "ScaleValues", "CaseConditions", "BreakpointsData", "OutValues", "TimeValues")   # tables and lists: no signal takes their shape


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


MATRIX = " gives a matrix; the shape cannot be said in this release"


def shape(b):
    passed = _PLAIN.key(b)
    if passed in _PLAIN:
        return None
    found = _shape(b)
    if found is None:
        _PLAIN.add(passed)
    return found


_PLAIN = once_each.Fine()


def _shape(b):
    """(parameter, what it is) of a row, a column or a matrix that a block declares or makes, or None"""
    kind = b["type"]
    for k in ("PortDimensions", "Dimensions"):
        if len(re.findall(r"-?\d+", str(b.get(k, "")))) > 1:
            return k, "a signal of the size %s, no scalar and no plain vector" % b[k]
    if kind == "Reshape" and str(b.get("OutputDimensionality", "1-D array")).strip() != "1-D array":
        return "OutputDimensionality", "OutputDimensionality '%s' of Reshape%s" % (str(b["OutputDimensionality"]).strip()[:60], MATRIX)
    if kind == "Concatenate" and not str(b.get("Mode", "Vector")).strip().startswith("Vector"):
        return "Mode", "Mode '%s' of Concatenate%s" % (str(b["Mode"]).strip()[:60], MATRIX)
    if kind == "Selector" and str(b.get("NumberOfDimensions", "1")).strip() != "1":
        return "NumberOfDimensions", "a Selector in more than one dimension"
    how = str(b.get("Multiplication", "Element-wise")).strip()
    if (kind == "Product" and how == "Matrix(*)" and str(b.get("Inputs", "2")).strip() in ("2", "**")) or (
            kind == "Gain" and how == "Matrix(u*K)" and size_of(b.get("Gain", "1")) == (1, 1)):
        return None   # (of scalars alone, which meeting.check asks once the widths are known)
    if kind == "Product" and not how.startswith("Element-wise") or kind == "Gain" and not how.startswith(("Element-wise", "Matrix(K*u)")):
        return "Multiplication", "a matrix product that can give a row or a matrix"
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
        if "\n" in re.sub(r"\.\.\.[^\n]*\n", " ", v).strip() and "[" in v:   # (MATLAB ends a row at a line break too)
            return k, "%s written over several lines, a column or a matrix" % k
        if re.search(r";|\breshape\b|[\])\w.]\s*\.?'", v) and re.search(r"[\[(\d]", v):
            return k, "%s = %s, a column or a matrix" % (k, v[:60])
    return None


def scalars_only(b):
    """whether the block, as it is set, was compared with Simulink on scalars only"""
    kind, how = b.get("type"), str(b.get("Multiplication", "")).strip()
    return kind == "Product" and how == "Matrix(*)" or kind == "Gain" and how == "Matrix(u*K)" or kind == "Math" and str(b.get("Operator", "")).strip() in ("transpose", "hermitian", "conj")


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
        port = opened(design, n, b)
        for k, plain in PORTS.items():
            if k in b and str(b[k]).strip().lower() not in plain + ("",) and not port:
                if port is False:
                    return "blocks.%s.%s" % (n, k), "%s = %s beside another port of this kind, or fed from what the block gives; one such port, fed from elsewhere, is answered" % (k, b[k])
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
        raise GraphError("UNSUPPORTED", "%s.%s" % (where, found[0]), (found[1] if found[1].endswith(MATRIX) else "") or "this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here stands %s"
                         % found[1])
