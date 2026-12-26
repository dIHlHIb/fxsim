""
import json
import fxgraph_lib as G
import fxnum
import blockspec

_CONST_KIND = blockspec.NUMERIC_VALUES["Constant"]["Value"]

INTERNAL = "\x1d"
ELEMENTWISE = ("Gain", "Sum", "Product", "UnitDelay", "Delay", "DataTypeConversion", "Saturation", "Abs",
               "UnaryMinus", "MinMax", "Switch", "RelationalOperator", "LogicalOperator", "Outport", "Inport",
               "Constant", "ShiftArithmetic", "CompareToConstant", "Rounding", "Signum", "DiscreteFir",
               "MultiportSwitch",
               "BitwiseOperator",
               "ExtractBits")
STRUCT = ("Mux", "Demux", "Selector")

VECPARAM = {"Gain": ("Gain",), "UnitDelay": ("InitialCondition",),
            "Saturation": ("UpperLimit", "LowerLimit"), "Constant": ("Value",),
            "ShiftArithmetic": ("BitShiftNumber",)}

COLLAPSE = ("Sum", "MinMax", "LogicalOperator", "BitwiseOperator")


def _checked(text, where, kind="any"):
    ""
    c = fxnum.canonical(text, kind)
    if isinstance(c, fxnum.NumError):
        raise G.GraphError(c.code, where, c.message)
    return c


def _ints(text, where="design"):
    c = _checked(text, where)
    rows = _expand(c, where)
    if len(rows) > 1 and all(len(r) == 1 for r in rows):


        raise G.GraphError("UNSUPPORTED", where, "a column of integers %r is not supported here; write a row "
                           "('[a b ...]')" % str(text)[:60])
    if len(rows) > 1 or not rows or not rows[0]:


        raise G.GraphError("BAD_PARAM", where, "a non-empty row of integers is required, got %r" % str(text)[:60])
    vals = [float(v) for r in rows for v in r]
    if any(v != v or v in (float("inf"), float("-inf")) for v in vals):

        raise G.GraphError("BAD_PARAM", where, "finite integer values required, got %r" % str(text)[:60])
    if any(v != int(v) for v in vals):
        raise G.GraphError("BAD_PARAM", where, "integer values required, got %r" % str(text)[:60])
    return [int(v) for v in vals]


def _num(c, where):
    if isinstance(c, fxnum.NumError):
        raise G.GraphError(c.code, where, c.message)
    return c


def _width(b, n):
    ""
    w = int(_num(fxnum.dims(b.get("PortDimensions", "1")), "design.blocks.%s.PortDimensions" % n))
    return 1 if w == -1 else w






MATRIX_BLOCKS = ("Gain", "Sum", "Product", "Abs", "Saturation", "DataTypeConversion", "UnitDelay", "Constant", "Outport")


def _dims2(b, n):
    ""
    t = str(b.get("PortDimensions", "1")).strip()
    if t.startswith("["):
        c = fxnum.canonical(t, "vector")
        if not isinstance(c, fxnum.NumError):
            els = c.strip("[]").split()
            if len(els) == 2:
                try:
                    m_, n_ = int(els[0]), int(els[1])
                except ValueError:
                    m_ = n_ = 0
                if m_ > 1 and n_ > 1:
                    return m_ * n_, (m_, n_)
    return _width(b, n), None


def _pmat(text):
    ""
    try:
        rows = _expand(_checked(text, "design"), "design") if str(text).strip().startswith("[") else []
    except G.GraphError:
        return None
    if len(rows) > 1 and len({len(r) for r in rows}) == 1 and len(rows[0]) > 1:
        return (len(rows), len(rows[0]))
    return None


def _collapse_form(b, t):
    ""
    if t == "Sum":
        return str(b.get("Inputs", "+")).replace("|", "").strip() in ("+", "1")
    return str(b.get("Inputs", "2")).strip() in ("*", "1")


def _collapse_mode(b, n):
    ""
    mode = str(b.get("CollapseMode", "All dimensions")).strip()
    if mode not in ("All dimensions", "Specified dimension"):
        raise G.GraphError("BAD_PARAM", "design.blocks.%s.CollapseMode" % n, "CollapseMode %r is not a Simulink value "
                           "('All dimensions' or 'Specified dimension')" % mode)
    d = _num(fxnum.canonical(b.get("CollapseDim", "1"), "int"), "design.blocks.%s.CollapseDim" % n)
    return mode, int(d)


def _matrix_w(n, b, t, ins, ws, ish, psh, shape, key, mkey, mcollapse):
    ""
    where = "design.blocks." + n
    if t not in MATRIX_BLOCKS:
        raise G.GraphError("UNSUPPORTED", where, "%s %s on a matrix signal or with a matrix parameter is not recorded "
                           "(recorded with matrices: %s)" % (t, n, ", ".join(MATRIX_BLOCKS)))
    if t in ("Gain", "Product"):
        mult = str(b.get("Multiplication", "Element-wise(K.*u)" if t == "Gain" else "Element-wise(.*)")).strip()
        if not mult.startswith("Element-wise"):
            raise G.GraphError("UNSUPPORTED", where + ".Multiplication", "%s %s with Multiplication %r on a matrix: "
                               "only element-wise multiplication is recorded" % (t, n, mult))
    if t in ("Sum", "Product") and len(ins) == 1 and _collapse_form(b, t):
        sh = ish[0]
        if sh is None:
            raise G.GraphError("UNSUPPORTED", where, "a collapsing %s with a matrix parameter is not recorded" % t)
        mode, d = _collapse_mode(b, n)
        if mode == "All dimensions":
            w, out = 1, None
        elif d == 1:
            w, out = sh[1], (1, sh[1])
        elif d == 2:
            w, out = sh[0], (sh[0], 1)
        else:
            raise G.GraphError("UNSUPPORTED", where + ".CollapseDim", "%s %s: CollapseDim %d on a %d x %d matrix is "
                               "not recorded (recorded: 1 and 2)" % (t, n, d, sh[0], sh[1]))
        mcollapse[n] = ("matrix", mode, d, sh)
        mkey[n] = {"block": t, "shape": list(sh), "params": {}, "collapse": [mode, d]}
        if out is not None:
            shape[key] = out
        return w
    ops = [("input %d" % (j + 1), sh, w_) for j, (w_, sh) in enumerate(zip(ws, ish)) if w_ > 1]
    pkind = {}
    for k_ in VECPARAM.get(t, ()):
        if k_ in b and t != "Constant":
            cnt = len(_ints_or_vals(b[k_], "%s.%s" % (where, k_), count_only=True))
            pkind[k_] = "matrix" if psh.get(k_) else ("scalar" if cnt == 1 else "vector")
            if cnt > 1:
                ops.append((k_, psh.get(k_), cnt))
    shapes = {sh for _, sh, _ in ops}
    if any(not lab.startswith("input") and sh is None for lab, sh, _ in ops) and any(ish):

        raise G.GraphError("UNSUPPORTED", where, "%s %s: a 1-D vector parameter on a matrix signal is not recorded; "
                           "write the parameter as a matrix of the signal's shape or as a scalar" % (t, n))
    if len(shapes) != 1 or None in shapes:
        desc = ", ".join("%s %s" % (lab, "%d x %d" % sh if sh else "a 1-D vector of %d" % cnt) for lab, sh, cnt in ops)
        if t == "UnitDelay" and "InitialCondition" in [lab for lab, _, _ in ops]:
            raise G.GraphError("BAD_PARAM", where + ".InitialCondition", "Unit Delay %s: the initial condition's "
                               "dimensions do not match the signal's (%s; Simulink: InvalidICForUnitDelaySampleBased)"
                               % (n, desc))
        raise G.GraphError("TYPE_MISMATCH", where, "%s %s: operands of different dimensions (%s; Simulink reports a "
                           "port dimension mismatch)" % (t, n, desc))
    if any(w_ == 1 for w_ in ws) and t != "Outport":
        raise G.GraphError("UNSUPPORTED", where, "%s %s: a scalar signal with a matrix operand is not recorded"
                           % (t, n))
    sh = shapes.pop()
    shape[key] = sh
    if t != "Outport":
        mkey[n] = {"block": t, "shape": list(sh), "params": pkind, "collapse": None}
    return sh[0] * sh[1]


def _mux_inputs(b, n):
    ""
    where = "design.blocks.%s.Inputs" % n
    v = _num(fxnum.canonical(b.get("Inputs", "2"), "vector"), where)

    if v.startswith("[") or str(b.get("Inputs", "2")).strip().startswith("["):
        raise G.GraphError("UNSUPPORTED", where, "a Mux with a list of input widths %r is not supported; give the "
                           "number of inputs" % str(b.get("Inputs"))[:60])
    return int(_num(fxnum.canonical(v, "int"), where))


def _expand(text, where):
    ""
    rows = []
    for r in text.strip().strip("[]").split(";"):
        els = []
        for e in r.replace(",", " ").split():
            if ":" in e:
                v = fxnum._range_values(e)
                if v is None:
                    raise G.GraphError("UNSUPPORTED", where, "colon range %r with steps not exact in binary is not "
                                       "evaluated; write the values out" % e)
                els += v
            else:
                els.append(e)
        if els:
            rows.append(els)
    return rows


STRUCT_PARAMS = {"Selector": {"NumberOfDimensions", "IndexMode", "IndexOptions", "IndexOptionArray", "IndexParamArray",
                              "Indices", "OutputSizes", "OutputSizeArray", "InputPortWidth", "SampleTime",
                              "RuntimeRangeChecks"},
                 "Demux": {"Outputs", "DisplayOption", "BusSelectionMode"},
                 "Mux": {"Inputs", "DisplayOption", "UseBusObject", "BusObject", "NonVirtualBus"}}


def check_ports(spec):
    ""
    outs = [(n, b) for n, b in spec["blocks"].items() if isinstance(b, dict) and b.get("type") == "Outport"]
    nums = []
    for n, b in outs:
        if "Port" in b:
            try:
                v = float(str(b["Port"]).strip())
            except ValueError:
                raise G.GraphError("BAD_PARAM", "design.blocks.%s.Port" % n, "Outport Port must be a number")
            if v != int(v) or v < 1:
                raise G.GraphError("BAD_PARAM", "design.blocks.%s.Port" % n, "Outport Port must be a positive integer")
            nums.append(int(v))
    if nums and sorted(nums) != list(range(1, len(nums) + 1)) or (nums and len(nums) != len(outs)):
        raise G.GraphError("BAD_PARAM", "design.blocks.%s.Port" % outs[0][0], "Outport numbers %s: Simulink needs "
                           "them numbered 1..%d without gaps (Simulink:Engine:BadOutportNum)" % (sorted(nums), len(outs)))
    other = set().union(*G.LIB_DIALOG_PARAMS.values()) | {k for d in G.DEFAULTS.values() for k in d}
    for n, b in spec["blocks"].items():
        own = STRUCT_PARAMS.get(b.get("type")) if isinstance(b, dict) else None
        if own is None:
            continue
        for k in b:
            if k != "type" and not k.startswith("_") and k not in own and k in other and\
                    k not in ("Description", "Tag", "Priority"):

                raise G.GraphError("BAD_PARAM", "design.blocks.%s.%s" % (n, k), "%s has no parameter %s (Simulink "
                                   "rejects it)" % (b["type"], k))
    if not has_vectors(spec):
        for n, b in outs:
            if str(b.get("PortDimensions", "-1")).strip() not in ("-1", "") and _width(b, n) != 1:
                raise G.GraphError("TYPE_MISMATCH", "design.blocks.%s.PortDimensions" % n, "Outport %s: "
                                   "PortDimensions %s but the signal is a scalar (Simulink reports a port dimension "
                                   "mismatch)" % (n, b["PortDimensions"]))








VEC_CONST_WIDTHS = (2, 3)
VEC_CONST_TYPES = ("fixdt(1,32,16)",)


def vec_const_outport(spec):
    ""
    blocks = spec.get("blocks") if isinstance(spec, dict) else None
    lines = spec.get("lines") if isinstance(spec, dict) else None
    if not isinstance(blocks, dict) or not isinstance(lines, list) or len(blocks) != 2 or len(lines) != 1:
        return None
    ks = [n for n, b in blocks.items() if isinstance(b, dict) and b.get("type") == "Constant"]
    ys = [n for n, b in blocks.items() if isinstance(b, dict) and b.get("type") == "Outport"]
    if len(ks) != 1 or len(ys) != 1 or not isinstance(lines[0], dict):
        return None
    k, y = ks[0], ys[0]
    b, ob, ln = blocks[k], blocks[y], lines[0]
    if ln.get("src") != k or ln.get("dst") != y or str(ln.get("sport", 1)).strip() != "1" or\
            str(ln.get("dport", 1)).strip() != "1":
        return None
    if set(b) - {"type", "Value", "OutDataTypeStr", "SampleTime", "VectorParams1D"} or\
            set(ob) - {"type", "Port"} or str(ob.get("Port", "1")).strip() != "1":
        return None
    ot = str(b.get("OutDataTypeStr", "")).replace(" ", "")
    if ot not in VEC_CONST_TYPES or str(b.get("SampleTime", "1")).strip() != "1" or\
            str(b.get("VectorParams1D", "on")).strip() != "on":
        return None
    v = b.get("Value")
    if not isinstance(v, str) or not v.strip() or _pmat(v):
        return None
    try:
        c = _checked(v, "design", _CONST_KIND)
        if not c.startswith("["):
            return None
        rows = _expand(c, "design")
        vals = [float(x) for x in rows[0]] if len(rows) == 1 else None
    except (G.GraphError, ValueError):
        return None
    if vals is None or len(vals) not in VEC_CONST_WIDTHS or\
            any(x != x or x in (float("inf"), float("-inf")) for x in vals):
        return None
    if any(x * 65536 != int(x * 65536) or not -2 ** 31 <= x * 65536 < 2 ** 31 for x in vals):
        return None
    return k


def has_vectors(spec):
    ""
    return any(b.get("type") in STRUCT or _dims2(b, n)[0] > 1
               for n, b in spec["blocks"].items() if b.get("type") in STRUCT + ("Inport",)) or\
        any(k in b and _pmat(b[k]) for b in spec["blocks"].values() for k in VECPARAM.get(b.get("type"), ())) or\
        any(b.get("type") == "Delay" and str(b.get("InitialCondition", "0")).strip().startswith("[")
            for b in spec["blocks"].values()) or\
        any(b.get("type") == "ShiftArithmetic" and _vec_shift(b) for b in spec["blocks"].values()) or\
        any(b.get("type") == "Gain" and _vec_gain(b) for b in spec["blocks"].values()) or\
        any(b.get("type") == "DiscreteFir" and _fir_col(b) for b in spec["blocks"].values())









FIR_COL_ROWS = (2, 3)


def _fir_col(b):
    ""
    t = str(b.get("Coefficients", "")).strip()
    if not t.startswith("[") or t.endswith("'"):
        return None
    try:
        rows = _expand(_checked(t, "design"), "design")
    except G.GraphError:
        return None
    if len(rows) > 1 and all(len(r) == 1 for r in rows):
        return [r[0] for r in rows]
    return None


def _fir_col_gate(n, b, ws, ins, consumers, blocks, looped):
    ""
    where = "design.blocks.%s.Coefficients" % n
    rows = _fir_col(b)
    head = "Discrete FIR Filter %s: a column of coefficients %r gives one filter per row (a vector output) in " \
        "Simulink; recorded and answered only for" % (n, str(b.get("Coefficients"))[:60])
    shape = " a 2 x 1 or 3 x 1 column of nonzero integers in -127..127 on a scalar int8 input, host hardware, every other FIR " \
        "parameter at its default and the output straight into Outports"
    if len(rows) not in FIR_COL_ROWS:
        raise G.GraphError("UNSUPPORTED", where, "%s%s (this one has %d rows); write the coefficients as a row "
                           "[b0 b1 ...] for one filter, or record this shape to open it" % (head, shape, len(rows)))
    try:
        vals = [float(v) for v in rows]
    except ValueError:
        vals = [None]
    if any(v is None or v != v or v != int(v) or abs(v) > 127 or v == 0 for v in vals):
        raise G.GraphError("UNSUPPORTED", where, "%s%s (coefficients %s are not all such integers)"
                           % (head, shape, rows))
    extra = sorted(k for k in b if k not in ("type", "Coefficients") and k not in G.COSMETIC_COMMON)
    if extra:
        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, extra[0]), "%s%s (%s is set)"
                           % (head, shape, extra[0]))
    if len(ins) != 1 or ws != [1]:
        raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "%s%s (the input has width %s)"
                           % (head, shape, ws))
    if looped or not consumers or any((blocks.get(c) or {}).get("type") != "Outport" for c in consumers):
        raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "%s%s (its output goes to %s)"
                           % (head, shape, ", ".join(sorted(consumers)) or "nothing"))
    return [repr(v) for v in vals]


def _vec_gain(b):
    ""
    try:
        return len(_ints_or_vals(b.get("Gain", "1"), "design", count_only=True)) > 1
    except G.GraphError:
        return False


def _vec_shift(b):
    ""
    t = str(b.get("BitShiftNumber", "0")).strip().rstrip(";").strip()
    if not (t.startswith("[") and t.endswith("]")):
        return False
    try:
        return len(_ints_or_vals(t, "design", count_only=True)) > 1
    except Exception:
        return False


def refuse_vectors(spec, tool):
    ""
    if isinstance(spec, dict) and isinstance(spec.get("blocks"), dict) and has_vectors(spec):
        raise G.GraphError("UNSUPPORTED", "design", "%s does not handle vector signals, Mux / Demux / Selector or "
                           "per-step Delay initial conditions yet (fxgraph and fxopt do)" % tool)


EB_VEC_WIDTHS = (2, 3, 4)
EB_VEC_MODES = ("Upper half", "Lower half", "Range of bits")


def _eb_vector_gate(n, b, ins, ws, ish, blocks, srcs, wof, assumed, n_as0):
    ""
    where = "design.blocks." + n
    if any(tuple(x) in assumed for x in ins) or len(assumed) > n_as0:
        raise G.GraphError("UNSUPPORTED", where, "a feedback loop through Extract Bits %s on a vector signal is not "
                           "recorded: write the loop per element" % n)
    if any(ish):
        raise G.GraphError("UNSUPPORTED", where, "Extract Bits %s on a matrix signal is not recorded (recorded: 1-D "
                           "vectors of width 2 - 4)" % n)
    w = ws[0]
    if w not in EB_VEC_WIDTHS:
        raise G.GraphError("UNSUPPORTED", where, "Extract Bits %s on a vector signal of width %d is not recorded "
                           "(recorded: widths 2, 3, 4); split it, or record this width to open it" % (n, w))
    mode = str(b.get("bitsToExtract", "Upper half")).strip()
    if mode not in EB_VEC_MODES:
        raise G.GraphError("UNSUPPORTED", where + ".bitsToExtract", "Extract Bits %s on a vector signal with "
                           "bitsToExtract %r is not recorded (recorded on vectors: %s)"
                           % (n, mode, ", ".join(EB_VEC_MODES)))
    src, sp = ins[0]
    st = blocks.get(src, {}).get("type")
    if st == "Mux":
        mins = [wof(*srcs[src][j]) for j in sorted(srcs.get(src, {}))]
        if any(x != 1 for x in mins):
            raise G.GraphError("UNSUPPORTED", where, "Extract Bits %s fed by Mux %s of vector signals (widths %s) is "
                               "not recorded (recorded: a Mux of scalar signals)" % (n, src, mins))
    elif st != "Inport":
        raise G.GraphError("UNSUPPORTED", where, "Extract Bits %s on a vector signal from %s %s is not recorded "
                           "(recorded: a vector Inport, or a Mux of scalar signals)" % (n, st, src))


def _matrix(text, where="design"):
    return [[float(v) for v in r] for r in _expand(_checked(text, where), where)]


def _delay_ic(n, b, w):
    ""

    N = int(_num(fxnum.canonical(b.get("DelayLength", blockspec.JSON_LIBRARY_DEFAULTS["Delay"]["DelayLength"]), "int"),
                 "design.blocks.%s.DelayLength" % n))
    m = _matrix(b.get("InitialCondition", "0"), "design.blocks.%s.InitialCondition" % n)
    flat = [v for r in m for v in r]
    if len(flat) == 1:
        return [flat[0]] * w
    if str(b.get("DelayLengthSource", "Dialog")).strip() == "Input port" and w == 1 and len(m) == 1 and\
            str(b.get("InitialConditionSource", "Dialog")).strip() != "Input port":


        return [tuple(flat)]
    if str(b.get("DelayLengthSource", "Dialog")).strip() == "Input port":


        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.InitialCondition" % n, "a non-scalar initial condition "
                           "with the delay length from a port is not supported here; give one scalar value")
    if w == 1 and (N == 1 or (len(m) == N and all(len(r) == 1 for r in m))):



        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.InitialCondition" % n, "initial condition %r on a scalar "
                           "signal with delay length %d: Simulink accepts this shape but its meaning is not recorded; "
                           "write a scalar or a row of %d values" % (b.get("InitialCondition"), N, N))
    if N == 1:
        if len(flat) != w:


            raise G.GraphError("BAD_PARAM", "design.blocks.%s.InitialCondition" % n, "%d initial values for width %d "
                               "(a unit delay needs a scalar or one value per element)" % (len(flat), w))
        return flat
    if len(m) == 1 and len(m[0]) == N:
        if w > 1:



            raise G.GraphError("BAD_PARAM", "design.blocks.%s.InitialCondition" % n, "a length-%d initial condition "
                               "vector on a signal of width %d: Simulink needs a scalar or a %d x %d matrix (one row "
                               "per element; SimulinkBlocks:Delay:InvalidICForSampleBasedNonScalarInput)"
                               % (N, w, w, N))
        return [list(m[0]) for _ in range(w)]
    if len(m) == w and all(len(r) == N for r in m):
        return [list(r) for r in m]
    if w == 1 and len(m) > 1:


        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.InitialCondition" % n, "a %d x %d initial condition on a "
                           "scalar signal widens the output in Simulink; not supported here -- write a scalar or a row "
                           "of %d values" % (len(m), len(m[0]), N))

    raise G.GraphError("BAD_PARAM", "design.blocks.%s.InitialCondition" % n,
                       "the last dimension of a non-scalar initial condition must equal the delay length %d "
                       "(SimulinkBlocks:Delay:ICDimensionAndDelayLengthMismatch)" % N)




SEL_DEFAULTS = {"NumberOfDimensions": "1", "IndexMode": "One-based", "IndexOptions": "Index vector (dialog)",
                "Indices": "[1 3]", "OutputSizes": "1", "InputPortWidth": "3"}


def structural_assumed(spec):
    ""
    out = {}
    for n, b in (spec.get("blocks") or {}).items():
        if isinstance(b, dict) and b.get("type") == "Selector":
            miss = {k: v for k, v in SEL_DEFAULTS.items() if k not in b}
            if str(b.get("IndexOptions", SEL_DEFAULTS["IndexOptions"])) != "Starting index (dialog)":
                miss.pop("OutputSizes", None)
            if miss:
                out[n] = miss
    return out


def _demux_parts(n, b):
    ""
    where = "design.blocks.%s.Outputs" % n
    if str(b.get("BusSelectionMode", "off")).strip() == "on":
        if str(b.get("Outputs", "2")).strip() == "1":

            raise G.GraphError("UNSUPPORTED", "design.blocks.%s.BusSelectionMode" % n, "Demux in bus selection mode is "
                               "not supported; set BusSelectionMode off")
        raise G.GraphError("PORT_TYPE_INVALID", "design.blocks.%s.BusSelectionMode" % n, "Demux in bus selection mode "
                           "cannot split a vector signal (Simulink DemuxSplittingInBusMode); set BusSelectionMode off")
    text = str(b.get("Outputs", "2")).strip()
    vals = _ints(text, where)
    if text.startswith("["):
        if any(v == -1 for v in vals):
            raise G.GraphError("UNSUPPORTED", where, "Demux Outputs %s: -1 (a width taken from the signal) is not "
                               "supported; give every width" % text)
        if not vals or any(v < 1 for v in vals):
            raise G.GraphError("PORT_TYPE_INVALID", where, "Demux Outputs %s: every width must be positive (Simulink "
                               "MuxOrDemuxBadVectorParam)" % text)
        return ("widths", vals)
    if len(vals) != 1 or vals[0] < 1:
        raise G.GraphError("PORT_TYPE_INVALID", where, "Demux Outputs %s: the number of outputs must be at least 1 "
                           "(Simulink MuxOrDemuxBadNumPortsParam)" % text)
    return ("count", vals[0])


def _sel_indices(n, b):
    ""
    if "IndexOptionArray" in b:


        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.IndexOptionArray" % n, "Selector: IndexOptionArray is not "
                           "read by this engine (which of its spellings Simulink accepts is not recorded); give the "
                           "option in IndexOptions and the indices in Indices")
    if "IndexParamArray" in b:

        raise G.GraphError("BAD_PARAM", "design.blocks.%s.IndexParamArray" % n, "Selector: IndexParamArray is not "
                           "supported; give the indices in Indices (e.g. \"[2]\")")
    if "OutputSizeArray" in b:


        txt = str(b["OutputSizeArray"]).strip()
        raise G.GraphError("UNSUPPORTED" if txt.startswith("{") else "BAD_PARAM",
                           "design.blocks.%s.OutputSizeArray" % n, "Selector OutputSizeArray %r: %s; give the size in "
                           "OutputSizes" % (txt[:40], "not supported" if txt.startswith("{") else
                                            "Simulink needs a cell array of character vectors (InvSelBlkMxArrayParam)"))
    b = dict(SEL_DEFAULTS, **b)
    if str(b.get("NumberOfDimensions", "1")) != "1":
        raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "Selector: one dimension only")
    mode = str(b.get("IndexMode", "One-based"))
    if mode not in ("One-based", "Zero-based"):
        raise G.GraphError("BAD_PARAM", "design.blocks.%s.IndexMode" % n, "One-based or Zero-based")

    off = 1 if mode == "Zero-based" else 0
    opt = str(b.get("IndexOptions", "Index vector (dialog)"))
    if opt == "Index vector (dialog)":
        return [i + off for i in _ints(b.get("Indices", "1"), "design.blocks.%s.Indices" % n)]
    if opt == "Starting index (dialog)":
        st, size = _ints(b.get("Indices", "1"), "design.blocks.%s.Indices" % n),\
            _ints(b.get("OutputSizes", "1"), "design.blocks.%s.OutputSizes" % n)
        if len(st) != 1 or len(size) != 1 or size[0] < 1:
            raise G.GraphError("BAD_PARAM", "design.blocks." + n, "Selector starting index: one start and one output size")
        return [st[0] + off + j for j in range(size[0])]
    raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "Selector: 'Index vector (dialog)' or 'Starting index "
                       "(dialog)' only (index ports are not supported)")


def scalarise(spec):
    ""
    blocks = spec["blocks"]
    G.check_empty_constants(spec)

    port_types = [e for e in spec.get("port_types") or [] if isinstance(e, dict)]
    if any(not isinstance(blocks.get(e.get("block")), dict) or blocks[e["block"]].get("type") != "Inport"
           for e in port_types):
        raise G.GraphError("UNSUPPORTED", "design.port_types", "typed subsystem ports on a computed signal in a "
                           "design with vector signals")
    srcs = {}
    for ln in spec["lines"]:
        if str(ln.get("sport", 1)).strip().lower() == "state":

            if not G.STATEPORT_FEEDBACK:
                raise G.state_port_refusal(ln.get("src"))
            raise G.GraphError("UNSUPPORTED", "design.blocks.%s.ShowStatePort" % ln.get("src"), "the integrator "
                               "state port in a design with vector signals is not supported")
        try:
            sp_, dp_ = int(str(ln.get("sport", 1)).strip()), int(str(ln.get("dport", 1)).strip())
        except ValueError:

            raise G.GraphError("BAD_CONNECTION", "design.lines", "line %s -> %s: sport / dport must be integers"
                               % (ln.get("src"), ln.get("dst")))
        if sp_ != 1 and (blocks.get(ln["src"]) or {}).get("type") != "Demux":

            raise G.GraphError("BAD_CONNECTION", "design.blocks." + str(ln["src"]), "%s has no output port %d"
                               % (ln["src"], sp_))
        srcs.setdefault(ln["dst"], {})[dp_] = (ln["src"], sp_)
    nin = {}
    for n, b in blocks.items():
        t = b["type"]
        if t == "Mux":
            nin[n] = _mux_inputs(b, n)
            ports = sorted(srcs.get(n, {}))
            if ports and ports[-1] > nin[n]:


                raise G.GraphError("BAD_CONNECTION", "design.lines", "Mux %s has %d input port(s)%s but a line goes into "
                                   "port %d; Simulink cannot connect it -- set Inputs to %d"
                                   % (n, nin[n], " (Inputs left out: the library default)" if "Inputs" not in b else "",
                                      ports[-1], ports[-1]))
        elif t in ("Demux", "Selector"):
            nin[n] = 1
        else:
            nin[n] = max(srcs.get(n, {}).keys(), default=0)
    width = {}
    shape = {}
    lut_tshape = {}
    col_gain = set()
    fir_col = {}
    mkey, mcollapse = {}, {}

    active, assumed = set(), set()

    def wof(n, sp=1):
        key = (n, sp)
        if key in width:
            return width[key]
        if key in active:



            assumed.add(key)
            return 1
        active.add(key)
        try:
            return _wof(n, sp, key)
        finally:
            active.discard(key)

    def _wof(n, sp, key):
        b = blocks[n]
        t = b["type"]
        if t in G.PENDING_TYPES:


            raise G.GraphError("UNSUPPORTED", "design.blocks.%s.type" % n, G.PENDING_TYPES[t])
        ins = [srcs[n][k] for k in sorted(srcs.get(n, {}))]
        need = nin.get(n) if t == "Mux" else (1 if t in ("Demux", "Selector") else None)
        if t == "Selector" and "(port)" in str(b.get("IndexOptions", "")):


            raise G.GraphError("UNSUPPORTED", "design.blocks.%s.IndexOptions" % n, "Selector %s IndexOptions %r: "
                               "indices from an input port are not supported (only dialog indices)"
                               % (n, b.get("IndexOptions")))
        extra_ = [k for k in sorted(srcs.get(n, {})) if need is not None and k > need]
        if extra_:
            raise G.GraphError("BAD_CONNECTION", "design.blocks." + n, "%s %s has %d input port(s) but a line goes into "
                               "port %d; Simulink cannot connect it" % (t, n, need, extra_[0]))
        if need is not None and sorted(srcs.get(n, {})) != list(range(1, need + 1)):


            raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "%s %s: input port(s) %s not connected; Simulink "
                               "grounds an unconnected input (0), which is not supported here -- connect "
                               "every input (a Constant 0 of the right type where a zero is meant)"
                               % (t, n, ", ".join(str(k) for k in range(1, need + 1) if k not in srcs.get(n, {}))))


        if t == "Inport":
            w, sh_ = _dims2(b, n)
            if sh_:
                shape[key] = sh_
        elif t == "Constant":
            w = len(_ints_or_vals(b.get("Value", "0"), "design.blocks.%s.Value" % n, _CONST_KIND, count_only=True))
            if w == 0:


                raise G.GraphError("UNSUPPORTED", "design.blocks.%s.Value" % n, "Constant %s: Value %r has no "
                                   "element; a signal without elements is not recorded" % (n, str(b.get("Value"))[:40]))
            sh_ = _pmat(b.get("Value", "0"))
            if sh_:
                shape[key] = sh_
                mkey[n] = {"block": t, "shape": list(sh_), "params": {"Value": "matrix"}, "collapse": None}
        elif t == "Mux":
            w = sum(wof(*s) for s in ins)
        elif t == "Demux":
            n_as = len(assumed)
            total = wof(*ins[0])
            dp0_ = _demux_parts(n, b)
            fits_ = total % dp0_[1] == 0 if dp0_[0] == "count" else sum(dp0_[1]) == total
            if (tuple(ins[0]) in assumed or len(assumed) > n_as) and not fits_:
                raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "a feedback loop through Demux %s (a vector "
                                   "signal) is not supported: write the loop per element" % n)
            parts = _demux_parts(n, b)
            if parts[0] == "count":
                k = parts[1]
                if total % k:
                    raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "Demux: width %d not divisible by %d" % (total, k))
                parts = [total // k] * k
            else:
                parts = parts[1]
            if sum(parts) != total:
                raise G.GraphError("BAD_PARAM", "design.blocks." + n + ".Outputs", "widths %s do not sum to %d" % (parts, total))
            if not 1 <= sp <= len(parts):


                raise G.GraphError("BAD_CONNECTION", "design.blocks." + n, "Demux %s has %d output port(s) (Outputs "
                                   "%s); a line leaves its port %d" % (n, len(parts), b.get("Outputs", "2"), sp))
            w = parts[sp - 1]
        elif t == "Selector":
            idx = _sel_indices(n, b)
            n_as = len(assumed)
            w_in = wof(*ins[0])
            ipw_ = _ipw_text(n, b)
            if (tuple(ins[0]) in assumed or len(assumed) > n_as) and\
                    ((ipw_ not in ("-1", "") and ipw_ != str(w_in)) or any(i > w_in for i in idx)):


                raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "a feedback loop through Selector %s (a vector "
                                   "signal) is not supported: write the loop per element" % n)
            ipw = ipw_
            if ipw not in ("-1", "") and ipw != str(wof(*ins[0])):


                raise G.GraphError("TYPE_MISMATCH", "design.blocks." + n + ".InputPortWidth",
                                   "Selector %s: InputPortWidth %s but the input signal has width %d (Simulink reports "
                                   "a port dimension mismatch); set InputPortWidth to %d or -1 (inherited)"
                                   % (n, ipw, wof(*ins[0]), wof(*ins[0])))
            if any(i < 1 or i > wof(*ins[0]) for i in idx):
                raise G.GraphError("BAD_PARAM", "design.blocks." + n + ".Indices",
                                   "index outside the input width %d" % wof(*ins[0]))
            w = len(idx)
        else:
            if t in ("Lookup1D", "Lookup2D") and _lut_port_srcs(b, t):



                ws = [wof(*s) for s in ins]
                tsh_ = shape.get(tuple(ins[len(ins) - len(_lut_port_srcs(b, t))])) if "T" in _lut_port_srcs(b, t)\
                    else None
                _lut_port_widths(n, b, ws, t, tsh_)
                lut_tshape[n] = tsh_
                w = 1
                width[key] = w
                if key in assumed:
                    raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "a feedback loop through a 1-D Lookup "
                                       "Table with its table / breakpoints from ports is not supported")
                return w
            if t not in ELEMENTWISE:
                ws = [wof(*s) for s in ins]
                if any(x > 1 for x in ws):
                    raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "%s on a vector signal" % t)
                w = 1
            else:
                n_as0 = len(assumed)
                ws = [wof(*s) for s in ins] or [1]
                ish = [shape.get(tuple(s)) for s in ins]
                psh = {k_: _pmat(b[k_]) for k_ in VECPARAM.get(t, ()) if k_ in b and t != "Constant"}
                if t == "Gain" and str(b.get("Multiplication", "")).strip().startswith("Matrix"):
                    psh = {}
                if t == "ExtractBits" and (any(ish) or max(ws) > 1 or any(tuple(x) in assumed for x in ins)):
                    _eb_vector_gate(n, b, ins, ws, ish, blocks, srcs, wof, assumed, n_as0)
                if any(ish) or any(psh.values()):
                    if any(tuple(x) in assumed for x in ins) or len(assumed) > n_as0:
                        raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "a feedback loop through %s %s (a "
                                           "matrix signal) is not supported" % (t, n))
                    w = _matrix_w(n, b, t, ins, ws, ish, psh, shape, key, mkey, mcollapse)
                    width[key] = w
                    if key in assumed and w != 1:
                        raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "feedback loop through a matrix "
                                           "signal is not supported")
                    return w
                if len(ins) == 1 and ws[0] > 1 and t in ("Sum", "Product") and _collapse_form(b, t) and\
                        (t == "Product" or str(b.get("CollapseMode", "All dimensions")).strip() == "Specified dimension"):




                    mode_, d_ = _collapse_mode(b, n)
                    if mode_ == "Specified dimension" and d_ != 1:
                        raise G.GraphError("BAD_PARAM", "design.blocks.%s.CollapseDim" % n, "%s %s: CollapseDim %d on "
                                           "a 1-D vector of width %d exceeds its one dimension (Simulink: "
                                           "InvalidOperationDimExceedsBound)" % (t, n, d_, ws[0]))
                    mcollapse[n] = ("vector", mode_, d_, (ws[0],))
                    mkey[n] = {"block": t, "shape": [ws[0]], "params": {}, "collapse": [mode_, d_]}
                    width[key] = 1
                    return 1
                if t == "MultiportSwitch" and len(ws) == 2 and ws[1] > 1:

                    raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "Multiport Switch with one vector data "
                                       "port (it selects an element of the vector) is not supported")
                if t == "MultiportSwitch" and ws[0] > 1:
                    raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "Multiport Switch with a vector control "
                                       "signal (width %d) is not recorded; use a scalar control" % ws[0])
                port_src = (t == "Delay" and (str(b.get("DelayLengthSource", "Dialog")) == "Input port" or
                                              str(b.get("InitialConditionSource", "Dialog")) == "Input port")) or\
                    (t == "ShiftArithmetic" and str(b.get("BitShiftNumberSource", "Dialog")) == "Input port")
                if port_src and max(ws) > 1:
                    if t == "Delay" and len(ws) > 1 and ws[1] > 1:


                        raise G.GraphError("PORT_TYPE_INVALID", "design.blocks." + n, "Delay %s with its length or "
                                           "initial condition from port 2: Simulink rejects a %d-wide signal there "
                                           "(the length port is scalar; a vector initial condition is not accepted "
                                           "for sample-based input)" % (n, ws[1]))

                    raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "%s with a parameter from an input port on "
                                       "a vector signal is not recorded; use scalar signals, or record this shape to "
                                       "open it" % t)
                if t == "DiscreteFir" and _fir_col(b):
                    cons_ = sorted({d_ for d_, m_ in srcs.items() if any(s_ == n for s_, _ in m_.values())})
                    fir_col[n] = _fir_col_gate(n, b, ws, ins, cons_, blocks,
                                               any(tuple(x) in assumed for x in ins) or len(assumed) > n_as0)
                    width[key] = len(fir_col[n])
                    return width[key]
                pw = [len(_ints_or_vals(b[k], "design.blocks.%s.%s" % (n, k), count_only=True)) for k in VECPARAM.get(t, ())
                      if k in b and t != "Constant"]
                w = max(ws + pw)
                if t == "Gain" and str(b.get("Multiplication", "")).strip() == "Matrix(K*u)":



                    K = _matrix(b.get("Gain", "1"), "design.blocks.%s.Gain" % n)
                    if any(str(v).strip().lstrip("+-").lower() in ("inf", "nan") for r in K for v in r):

                        raise G.GraphError("BAD_PARAM", "design.blocks.%s.Gain" % n, "Gain values must be finite "
                                           "(Simulink rejects inf / NaN), got %r" % b.get("Gain"))
                    mm, nn = len(K), len(K[0]) if K else 0
                    if nn == 1 and mm > 1 and ws == [1]:


                        col_gain.add(n)
                        width[key] = mm
                        return mm
                    if (mm, nn) not in MATGAIN_SHAPES and (mm, nn) not in _matgain_tuple_shapes():
                        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.Gain" % n, "Gain Matrix(K*u) with a %d x %d "
                                           "matrix is not recorded (recorded: %s); record this shape to open it"
                                           % (mm, nn, ", ".join("%dx%d" % x for x in sorted(MATGAIN_SHAPES))))
                    if (len(ws) != 1 or ws[0] != nn) and\
                            (any(tuple(x) in assumed for x in ins) or len(assumed) > n_as0):

                        raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "a feedback loop through Gain "
                                           "Matrix(K*u) %s (a vector signal) is not supported" % n)
                    if len(ws) != 1 or ws[0] != nn:
                        raise G.GraphError("TYPE_MISMATCH", "design.blocks." + n, "Gain Matrix(K*u): K has %d "
                                           "columns but the input has width %s (Simulink: dimension mismatch)"
                                           % (nn, ws))
                    width[key] = mm
                    if key in assumed and mm != 1:



                        raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "a feedback loop through Gain "
                                           "Matrix(K*u) %s (a vector signal, width %d) is not supported" % (n, mm))
                    return mm



                if t in ("Gain", "Product") and w > 1 and\
                        not str(b.get("Multiplication", "Element-wise(K.*u)")).startswith("Element-wise"):
                    raise G.GraphError("UNSUPPORTED", "design.blocks." + n + ".Multiplication",
                                       t + " %s on a vector (input widths %s, gain width %s): only element-wise "
                                       "multiplication is supported (matrix products not yet observed)"
                                       % (b.get("Multiplication"), ws, pw or [1]))
                if any(x not in (1, w) for x in ws + pw):
                    raise G.GraphError("TYPE_MISMATCH", "design.blocks." + n, "input / parameter widths %s differ"
                                       % (ws + pw))
                np_ = _declared_ports(b, t)
                if np_ is not None and np_ > len(ins):


                    raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "%s %s has %d input ports%s but %d "
                                       "connected; Simulink grounds an unconnected input (0), which is not "
                                       "supported here -- connect every port (a Constant 0 where a zero is meant), or "
                                       "set Inputs for the ports you use" % (t, n, np_, " (Inputs left out: the "
                                       "library default %s)" % ("'|++'" if t == "Sum" else "'2'") if "Inputs" not in b
                                       else "", len(ins)))
                if w > 1 and len(ins) == 1 and t in COLLAPSE and _one_input(b, t):
                    w = 1
                elif w > 1 and t == "Product" and len(ins) == 1 and str(b.get("Inputs", "2")).strip() in ("1", "*", "/"):
                    raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "one-input Product over a vector "
                                       "(collapse) is not supported")
                elif w > 1 and t == "Sum" and len(ins) == 1 and str(b.get("Inputs", "+")).replace("|", "").strip()\
                        not in ("+", "1"):


                    raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "one-input Sum %r over a vector: only "
                                       "\"+\" (sum of the elements) has been recorded" % b.get("Inputs"))
        if t in STRUCT and any(shape.get(tuple(s)) for s in ins):


            raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "%s %s on a matrix signal is not supported" % (t, n))
        width[key] = w
        if key in assumed and w != 1:
            raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "feedback loop through a vector signal (width %d) "
                               "is not supported: write the loop per element" % w)
        return w

    for n in blocks:
        if blocks[n]["type"] == "Demux":
            dp_ = _demux_parts(n, blocks[n])
            k = dp_[1] if dp_[0] == "count" else len(dp_[1])
            for sp in range(1, k + 1):
                wof(n, sp)
        else:
            wof(n)

    for n, b in blocks.items():
        if b["type"] == "Outport" and str(b.get("PortDimensions", "-1")).strip() not in ("-1", ""):
            w_o = _width(b, n)
            if (n, 1) in width and width[(n, 1)] != w_o:

                raise G.GraphError("TYPE_MISMATCH", "design.blocks.%s.PortDimensions" % n, "Outport %s: "
                                   "PortDimensions %s but the signal has width %d (Simulink reports a port dimension "
                                   "mismatch)" % (n, b["PortDimensions"], width[(n, 1)]))

    def elem(n, sp, k):
        ""
        b = blocks[n]
        t = b["type"]
        ins = [srcs[n][j] for j in sorted(srcs.get(n, {}))]
        if t == "Mux":
            for s in ins:
                ws = wof(*s)
                if k <= ws:
                    return elem(s[0], s[1], k)
                k -= ws
            raise G.GraphError("INTERNAL", "design.blocks." + n, "Mux element out of range")
        if t == "Demux":
            off = sum(width[(n, j)] for j in range(1, sp))
            return elem(ins[0][0], ins[0][1], off + k)
        if t == "Selector":
            idx = _sel_indices(n, b)
            return elem(ins[0][0], ins[0][1], idx[k - 1])
        return n if width[(n, 1)] == 1 else "%s[%d]" % (n, k)

    out_blocks, out_lines, ties, element = {}, [], {}, {}
    for n, b in blocks.items():
        t = b["type"]
        if t in STRUCT:
            continue
        w = width[(n, 1)]
        ins = [srcs[n][j] for j in sorted(srcs.get(n, {}))]
        if t == "Gain" and str(b.get("Multiplication", "")).strip() == "Matrix(K*u)" and n not in col_gain:
            _matgain_lower(n, b, ins, wof, elem, out_blocks, out_lines, element)
            continue
        if t in ("Lookup1D", "Lookup2D") and _lut_port_srcs(b, t):
            tsh_ = lut_tshape.get(n)
            _lutport_lower(n, b, ins, wof, elem, out_blocks, out_lines, element, t, tsh_)
            continue
        if n in mcollapse:
            kind_, mode_, d_, sh_ = mcollapse[n]
            s0, sp0 = ins[0]
            if kind_ == "vector" or mode_ == "All dimensions":
                groups = [list(range(1, (sh_[0] if kind_ == "vector" else sh_[0] * sh_[1]) + 1))]
            elif d_ == 1:
                groups = [[j * sh_[0] + i + 1 for i in range(sh_[0])] for j in range(sh_[1])]
            else:
                groups = [[j * sh_[0] + i + 1 for j in range(sh_[1])] for i in range(sh_[0])]
            for gi, grp in enumerate(groups, start=1):
                name = n if len(groups) == 1 else "%s[%d]" % (n, gi)
                nb = {key: v for key, v in b.items() if key not in ("PortDimensions", "CollapseMode", "CollapseDim")}
                if t == "Sum":
                    nb["Inputs"] = "+" * len(grp)
                    nb["_VecReduce"] = "1"
                else:
                    nb["Inputs"] = "*" * len(grp)
                nb["_MatKey"] = json.dumps(mkey[n], sort_keys=True)
                if len(groups) > 1 and gi > 1:
                    nb["_Tie"] = "%s[1]" % n
                    ties[name] = "%s[1]" % n
                out_blocks[name] = nb
                element[name] = (n, gi)
                for port, e in enumerate(grp, start=1):
                    out_lines.append({"src": elem(s0, sp0, e), "dst": name, "dport": port})
            continue
        if w == 1 and len(ins) == 1 and t in COLLAPSE and _one_input(b, t) and wof(*ins[0]) > 1:
            m = wof(*ins[0])
            nb = {key: v for key, v in b.items() if key != "PortDimensions"}
            if t == "Sum":
                nb["Inputs"] = "+" * m
                nb["_VecReduce"] = "1"
            elif t == "BitwiseOperator":
                nb["NumInputPorts"] = str(m)
            else:
                nb["Inputs"] = str(m)
            out_blocks[n] = nb
            element[n] = (n, 1)
            s0, sp0 = ins[0]
            for kk in range(1, m + 1):
                out_lines.append({"src": elem(s0, sp0, kk), "dst": n, "dport": kk})
            continue
        for k in range(1, w + 1):
            name = n if w == 1 else "%s[%d]" % (n, k)
            nb = {key: v for key, v in b.items() if key != "PortDimensions"}
            mat_ = (n, 1) in shape
            if n in col_gain:
                nb.pop("Multiplication", None)


                nb["_ColGain"] = "%dx1" % w
            if n in fir_col:
                nb["Coefficients"] = "[%s]" % fir_col[n][k - 1]
                nb["_FirCol"] = "%dx1" % w
            if n in mkey:
                nb["_MatKey"] = json.dumps(mkey[n], sort_keys=True)
            if t == "ExtractBits" and w > 1:
                nb["_VecEB"] = str(w)
            if t == "Constant" and w > 1:
                nb["Value"] = repr(float(_ints_or_vals(b["Value"], "design.blocks.%s.Value" % n, _CONST_KIND,
                                                       matrix=mat_)[k - 1]))
            if t == "Delay":
                ic = _delay_ic(n, b, w)[k - 1]
                if isinstance(ic, tuple):
                    nb["InitialCondition"] = "[%s]" % " ".join(repr(float(v)) for v in ic)
                    ic = None
                if isinstance(ic, list) and (str(b.get("ExternalReset", "None")) not in ("None", "none") or
                                             str(b.get("ShowEnablePort", "off")) == "on"):


                    raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "Delay with one initial value per step and "
                                       "an enable or reset port is not supported here")
                if isinstance(ic, list):
                    nb["_ICSteps"] = ic
                elif ic is not None:
                    nb["InitialCondition"] = repr(float(ic))
            for key in VECPARAM.get(t, ()):
                if t != "Constant" and key in b and len(_ints_or_vals(b[key], count_only=True)) > 1:
                    nb[key] = repr(float(_ints_or_vals(b[key], "design.blocks.%s.%s" % (n, key), matrix=mat_)[k - 1]))
                    if t == "Gain":


                        nb["_GainVec"] = "[%s]" % " ".join(
                            repr(v) for v in _ints_or_vals(b[key], "design.blocks.%s.%s" % (n, key), matrix=mat_))
            if w > 1 and k > 1:
                nb["_Tie"] = "%s[1]" % n
                ties[name] = "%s[1]" % n
            out_blocks[name] = nb
            element[name] = (n, k)
            for port, (s, sp) in enumerate(ins, start=1):
                kk = k if wof(s, sp) > 1 else 1
                out_lines.append({"src": elem(s, sp, kk), "dst": name, "dport": port})
    out_blocks, out_lines = _expand_step_ic(out_blocks, out_lines)
    scalar = {"blocks": out_blocks, "lines": out_lines}



    groups = [{"blocks": sorted({elem(n, 1, k) for k in range(1, width[(n, 1)] + 1)}), "where": "design.blocks." + n}
              for n, b in blocks.items() if b["type"] == "Mux"]
    groups = [g for g in groups if len(g["blocks"]) > 1]
    if groups:
        scalar["same_types"] = groups
    if port_types:
        scalar["port_types"] = [dict(e, block=x) for e in port_types
                                for x in ([e["block"]] if e["block"] in out_blocks else
                                          sorted(k for k in out_blocks if k.startswith(e["block"] + "[")))]
    return scalar, {"width": {f"{n}:{p}": w for (n, p), w in width.items()},
                                                       "element": element, "ties": ties}


_MG_TUPLE_SHAPES = None


def _matgain_tuple_shapes():
    ""
    global _MG_TUPLE_SHAPES
    if _MG_TUPLE_SHAPES is None:
        import json as _json
        import os as _os
        p_ = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "matgain_domain.json")
        sh = set()
        if _os.path.exists(p_):
            for t in _json.load(open(p_)):
                m_, n_ = (int(x) for x in str(t[6]).split("x"))
                sh.add((m_, n_))
        r_ = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "matgain_regions.json")
        if _os.path.exists(r_):
            for hws in _json.load(open(r_)).values():
                for a in hws.values():
                    for t in a["shape"]:
                        m_, n_ = (int(x) for x in t.split("x"))
                        sh.add((m_, n_))
        _MG_TUPLE_SHAPES = {x for x in sh - MATGAIN_SHAPES if x[1] >= 2}
    return _MG_TUPLE_SHAPES


MATGAIN_SHAPES = {(m, n) for m in range(1, 5) for n in range(2, 5)}


def _ipw_text(n, b):
    ""
    t = str(b.get("InputPortWidth", SEL_DEFAULTS["InputPortWidth"])).strip()
    try:
        v = float(t) if t else -1.0
    except ValueError:
        return t
    if v != v or v in (float("inf"), float("-inf")) or v != int(v):
        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.InputPortWidth" % n, "Selector %s: InputPortWidth %r is "
                           "not an integer; how Simulink reads it is not recorded" % (n, t))
    return str(int(v))


LUT_PORT_PARAMS = ("TableSource", "BreakpointsForDimension1Source", "BreakpointsForDimension2Source")


def _lut_port_srcs(b, t="Lookup1D"):
    ""
    items = [("T", "TableSource"), ("B", "BreakpointsForDimension1Source")]
    if t == "Lookup2D":
        items.append(("C", "BreakpointsForDimension2Source"))
    return [c for c, k in items if str(b.get(k, "Dialog")).strip() == "Input port"]


def _lut_port_widths(n, b, ws, t="Lookup1D", tshape=None):
    ""
    if t == "Lookup2D":
        return _lut2_port_widths(n, b, ws, tshape)
    srcs = _lut_port_srcs(b)
    if len(ws) != 1 + len(srcs):
        raise G.GraphError("BAD_CONNECTION", "design.blocks." + n, "1-D Lookup Table %s with %s from input ports has "
                           "%d input ports (u, then %s); %d connected" % (n, " and ".join(
                               {"T": "the table", "B": "the breakpoints"}[c] for c in srcs), 1 + len(srcs),
                               ", ".join({"T": "table", "B": "breakpoints"}[c] for c in srcs), len(ws)))
    if ws[0] != 1:
        raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "1-D Lookup Table %s with ports: a vector input u "
                           "(width %d) is not recorded" % (n, ws[0]))
    out = dict(zip(srcs, ws[1:]))
    for c, k in (("T", "Table"), ("B", "BreakpointsForDimension1")):
        if c not in out:
            out[c] = len(_ints_or_vals(b.get(k, "[]"), "design.blocks.%s.%s" % (n, k), count_only=True))
    if out["T"] != out["B"]:
        raise G.GraphError("TYPE_MISMATCH", "design.blocks." + n, "1-D Lookup Table %s: the table has %d values and "
                           "the breakpoints %d (Simulink reports a dimension mismatch)" % (n, out["T"], out["B"]))
    return out


def _lut2_port_widths(n, b, ws, tshape):
    srcs = _lut_port_srcs(b, "Lookup2D")
    where = "design.blocks." + n
    if len(ws) != 2 + len(srcs):
        raise G.GraphError("BAD_CONNECTION", where, "2-D Lookup Table %s with data from input ports has %d input ports "
                           "(u1, u2, then %s); %d connected" % (n, 2 + len(srcs), ", ".join(
                               {"T": "table", "B": "breakpoints 1", "C": "breakpoints 2"}[c] for c in srcs), len(ws)))
    if ws[0] != 1 or ws[1] != 1:
        raise G.GraphError("UNSUPPORTED", where, "2-D Lookup Table %s with ports: vector inputs are not recorded" % n)
    got = dict(zip(srcs, ws[2:]))
    m_ = got.get("B")
    n_ = got.get("C")
    if m_ is None:
        m_ = len(_ints_or_vals(b.get("BreakpointsForDimension1", "[]"), where + ".BreakpointsForDimension1",
                               count_only=True))
    if n_ is None:
        n_ = len(_ints_or_vals(b.get("BreakpointsForDimension2", "[]"), where + ".BreakpointsForDimension2",
                               count_only=True))
    if "T" in got:
        if tshape is None or tuple(tshape) != (m_, n_):
            raise G.GraphError("TYPE_MISMATCH", where, "2-D Lookup Table %s: the table port must be a %d x %d matrix "
                               "signal (the breakpoints' lengths); it is %s (Simulink reports a dimension mismatch)"
                               % (n, m_, n_, "%d x %d" % tuple(tshape) if tshape else "width %d" % got["T"]))
    else:
        tsh = _pmat(b.get("Table", ""))
        if tsh is not None and tuple(tsh) != (m_, n_):
            raise G.GraphError("TYPE_MISMATCH", where, "2-D Lookup Table %s: the table must be a %d x %d matrix (the "
                               "breakpoints' lengths)" % (n, m_, n_))
    return {"T": m_ * n_, "B": m_, "C": n_}


def _lutport_lower(n, b, ins, wof, elem, out_blocks, out_lines, element, t="Lookup1D", tshape=None):
    ""
    ws = [wof(*s) for s in ins]
    wid = _lut_port_widths(n, b, ws, t, tshape)
    srcs = _lut_port_srcs(b, t)
    nu = 2 if t == "Lookup2D" else 1
    nb = {k: v for k, v in b.items() if k not in LUT_PORT_PARAMS and k != "PortDimensions"}

    nb["_LutPorts"] = " ".join("%s%d" % (c, wid[c]) for c in srcs) +\
        (" M%d N%d" % (wid["B"], wid["C"]) if t == "Lookup2D" else "")
    out_blocks[n] = nb
    element[n] = (n, 1)
    for j in range(nu):
        s0, sp0 = ins[j]
        out_lines.append({"src": elem(s0, sp0, 1), "dst": n, "dport": j + 1})
    port = nu + 1
    for j, c in enumerate(srcs, start=nu):
        s_, sp_ = ins[j]
        for kk in range(1, wid[c] + 1):
            out_lines.append({"src": elem(s_, sp_, kk), "dst": n, "dport": port})
            port += 1


def _matgain_lower(n, b, ins, wof, elem, out_blocks, out_lines, element):
    ""
    import blockspec as _bs
    known = set(_bs.LIB_DIALOG_PARAMS.get("Gain", ())) | {"type", "_Tie"}
    bad = sorted(k for k in b if k not in known and not k.startswith("_"))
    if bad:


        raise G.GraphError("BAD_PARAM", "design.blocks.%s.%s" % (n, bad[0]), "Gain has no parameter %s (Simulink "
                           "rejects it)" % bad[0])
    honoured = {"type", "Gain", "Multiplication", "OutDataTypeStr", "ParamDataTypeStr", "RndMeth",
                "SaturateOnIntegerOverflow", "OutMin", "OutMax", "ParamMin", "ParamMax", "LockScale"}
    rng_ = sorted(k for k in ("OutMin", "OutMax", "ParamMin", "ParamMax") if str(b.get(k, "[]")).strip() not in ("[]", ""))
    if rng_:

        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, rng_[0]), "design range %s = %r is not "
                           "supported: Simulink uses design minimum / maximum values to choose types and to check "
                           "parameters, which this engine does not model; leave it '[]'" % (rng_[0], b[rng_[0]]))
    other = sorted(k for k in b if k not in honoured and not k.startswith("_") and
                   not (k == "SampleTime" and str(b[k]).strip() in ("-1", "")))
    if other:
        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, other[0]), "Gain Matrix(K*u) with %s %r is not "
                           "recorded" % (other[0], b[other[0]]))
    ot_ = str(b.get("OutDataTypeStr", "Inherit: Inherit via internal rule")).strip()
    if ot_.startswith("Inherit") and ot_ not in ("Inherit: Inherit via internal rule", "Inherit: Same as input"):

        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.OutDataTypeStr" % n, "Gain Matrix(K*u) with output type "
                           "%r is not recorded (internal rule or an explicit fixdt)" % ot_)
    K = _expand(_checked(b.get("Gain", "1"), "design.blocks.%s.Gain" % n), "design.blocks.%s.Gain" % n)
    mm, nn = len(K), len(K[0])
    allk = "[%s]" % " ".join(v for r in K for v in r)
    s0, sp0 = ins[0]
    ot = str(b.get("OutDataTypeStr", "Inherit: Inherit via internal rule")).strip()
    for i in range(mm):
        row = n if mm == 1 else "%s[%d]" % (n, i + 1)
        out_blocks[row] = {"type": "Sum", "Inputs": "+" * nn, "_MatGain": n,

                           "_MatGainKey": json.dumps([b.get("ParamDataTypeStr", "Inherit: Inherit via internal rule"),
                                                      ot, "%dx%d" % (mm, nn)]),


                           "OutDataTypeStr": "Inherit: Same as first input" if ot in (
                               "Inherit: Inherit via internal rule", "Inherit: Same as input") else ot,
                           "RndMeth": b.get("RndMeth", "Floor"),
                           "SaturateOnIntegerOverflow": b.get("SaturateOnIntegerOverflow", "off")}
        element[row] = (n, i + 1)
        for j in range(nn):
            g = "%s%s/g%d_%d" % (INTERNAL, n, i + 1, j + 1)
            out_blocks[g] = {"type": "Gain", "Gain": K[i][j], "_GainVec": allk, "_MatGain": n}
            if ot != "Inherit: Inherit via internal rule":


                out_blocks[g].update(OutDataTypeStr=ot, RndMeth=b.get("RndMeth", "Floor"),
                                     SaturateOnIntegerOverflow=b.get("SaturateOnIntegerOverflow", "off"))
            if "ParamDataTypeStr" in b:
                out_blocks[g]["ParamDataTypeStr"] = b["ParamDataTypeStr"]
            out_lines.append({"src": elem(s0, sp0, j + 1), "dst": g, "dport": 1})
            if nn == 2:
                out_lines.append({"src": g, "dst": row, "dport": j + 1})
        if nn > 2:





            gs_ = ["%s%s/g%d_%d" % (INTERNAL, n, i + 1, j + 1) for j in range(nn)]
            prev = gs_[0]
            for j in range(1, nn):
                dst = row if j == nn - 1 else "%s%s/s%d_%d" % (INTERNAL, n, i + 1, j)
                if dst != row:
                    out_blocks[dst] = dict(out_blocks[row])
                    out_blocks[dst]["Inputs"] = "++"
                out_lines.append({"src": prev, "dst": dst, "dport": 1})
                out_lines.append({"src": gs_[j], "dst": dst, "dport": 2})
                prev = dst
            out_blocks[row]["Inputs"] = "++"


def _expand_step_ic(blocks, lines):
    ""
    out_b, out_l = {}, list(lines)
    for n, b in blocks.items():
        if b.get("type") != "Delay" or "_ICSteps" not in b:
            out_b[n] = b
            continue



        ip = str(b.get("InputProcessing", "Elements as channels (sample based)")).strip()
        if ip not in ("Elements as channels (sample based)", "Inherited"):
            raise G.GraphError("UNSUPPORTED", "design.blocks.%s.InputProcessing" % n, "Delay %s with InputProcessing "
                               "%r is not supported (frame-based processing is not modelled); use 'Elements as "
                               "channels (sample based)'" % (n, ip))


        at_default = {"ExternalReset": ("none",), "ShowEnablePort": ("off",), "DelayLengthSource": ("dialog",),
                      "InitialConditionSource": ("dialog",), "PreventDirectFeedthrough": ("off",)}
        extra = sorted(k for k in b if k not in ("type", "DelayLength", "InitialCondition", "InputProcessing",
                                                 "_ICSteps", "_Tie", "SampleTime")
                       and str(b[k]).strip().lower() not in at_default.get(k, ()))
        if extra or str(b.get("SampleTime", "-1")).strip() not in ("-1", ""):
            raise G.GraphError("UNSUPPORTED", "design.blocks.%s" % n, "Delay %s with one initial value per step: %s "
                               "is not supported with this form; give a scalar initial condition"
                               % (n, ", ".join(extra or ["SampleTime"])))
        ic = b["_ICSteps"]
        N = len(ic)
        stages = ["%s%s/d%d" % (INTERNAL, n, j) for j in range(1, N)] + [n]
        for j, x in enumerate(stages, start=1):
            out_b[x] = {"type": "UnitDelay", "InitialCondition": repr(float(ic[N - j]))}
            if "_Tie" in b:
                out_b[x]["_Tie"] = b["_Tie"] if x == n else "%s%s/d%d" % (INTERNAL, b["_Tie"], j)
        out_l = [dict(ln, dst=stages[0]) if ln["dst"] == n else ln for ln in out_l]
        out_l += [{"src": stages[j], "dst": stages[j + 1], "dport": 1} for j in range(N - 1)]
    return out_b, out_l


def _ints_or_vals(text, where="design", kind="any", count_only=False, matrix=False):
    ""
    t = _checked(text, where, kind)
    if not t.startswith("["):
        return [t]
    rows = _expand(t, where)
    if len(rows) > 1 and any(len(r) > 1 for r in rows):





        if (count_only or matrix) and len({len(r) for r in rows}) == 1:

            return [float(v) for c in zip(*rows) for v in c]
        raise G.GraphError("UNSUPPORTED", where, "matrix value %r: matrix parameters and signals are not supported "
                           "here; write a row vector (Simulink would take a matrix column by column, e.g. [1 2; 3 4] "
                           "as [1 3 2 4]; Simulink itself rejects a matrix fed to Mux / Demux / Selector or against a "
                           "1-D vector)" % text)
    return [float(v) for r in rows for v in r]


def _declared_ports(b, t):
    ""
    if t not in ("Sum", "Product"):
        return None
    v = str(b.get("Inputs", "|++" if t == "Sum" else "2")).strip()
    if v.isdigit():
        return int(v)
    ops = v.replace("|", "")
    chars = "+-" if t == "Sum" else "*/"
    if ops and all(c in chars for c in ops):
        return len(ops)
    return None


def _one_input(b, t):
    ""
    if t == "BitwiseOperator":


        return str(b.get("NumInputPorts", "1")).strip() == "1" and str(b.get("UseBitMask", "on")).strip() == "off"\
            and str(b.get("logicop", "AND")).strip() != "NOT"
    if t == "LogicalOperator":


        return str(b.get("Operator", "AND")).strip() != "NOT" and str(b.get("Inputs", "")).strip() == "1"
    if "Inputs" not in b:


        return t == "MinMax"
    v = str(b["Inputs"]).strip()
    if t == "Sum":
        v = v.replace("|", "")
        return v in ("+", "1")
    return v == "1"
