"""Sample-based, feed-forward lane graphs at one host clock.

A Port is homogeneous. Its rows are complete lane histories, in port order.
Only the parameters declared local in a rule are indexed. Everything else
(including a table or coefficient polynomial) belongs to the operator.
"""
import math
import operator
import re
from fractions import Fraction
from collections import namedtuple
from graphlib import TopologicalSorter, CycleError

import fxgraph_lib as G
import fxvector as V
from fxirule import cast

HOST = "Intel->x86-64 (Windows64)"
RATES = (.125, .5, 1, 2)
SAMPLE = "Elements as channels (sample based)"
BOOL = G.BOOL
OVERFLOW = "SimulinkFixedPoint:util:fxpParameterOverflow"
MULTIPLE = "MATLAB:MException:MultipleErrors "
REL = {"==": operator.eq, "~=": operator.ne, "<": operator.lt, "<=": operator.le,
       ">": operator.gt, ">=": operator.ge}
CHANGE = {"DetectChange": operator.ne, "DetectIncrease": operator.gt, "DetectDecrease": operator.lt}
EDGE = {"DetectRisePositive": operator.gt, "DetectRiseNonnegative": operator.ge,
        "DetectFallNegative": operator.lt, "DetectFallNonpositive": operator.le}

# Public spellings only. No implicit parameter forwarding to another block.
FIELDS = {
    "BusCreator": "Inputs", "BusSelector": "OutputSignals",
    "Ground": "", "SignalSpecification": "OutDataTypeStr", "ZeroOrderHold": "SampleTime",
    "Step": "Time InitialValue FinalValue SampleTime OutDataTypeStr VectorParams1D",
    "Ramp": "start slope InitialOutput VectorParams1D", "RoundingFunction": "Operator",
    "DataTypeConversion": "OutDataTypeStr RndMeth SaturateOnIntegerOverflow ConvertRealWorld",
    "LogicalOperator": "Inputs Operator OutDataTypeStr",
    "Product": "Inputs InputSameDT Multiplication OutDataTypeStr RndMeth SaturateOnIntegerOverflow",
    "Gain": "Gain Multiplication ParamDataTypeStr OutDataTypeStr RndMeth SaturateOnIntegerOverflow",
    "Sqrt": "Operator OutDataTypeStr RndMeth SaturateOnIntegerOverflow",
    **{k: "Numerator Denominator InitialStates FilterStructure OutDataTypeStr RndMeth "
       "SaturateOnIntegerOverflow SampleTime InputProcessing NumCoefDataTypeStr DenCoefDataTypeStr "
       "NumProductDataTypeStr DenProductDataTypeStr" for k in ("DiscreteFilter", "DiscreteTransferFcn")},
    **{k: "NumberOfTableDimensions ExtrapMethod InterpMethod BreakpointsForDimension1 "
       "BreakpointsForDimension2 TableDataTypeStr Table OutDataTypeStr RndMeth SaturateOnIntegerOverflow"
       for k in ("Lookup1D", "Lookup2D")},
    "DirectLookupND": "NumberOfTableDimensions TableDataTypeStr Table InputsSelectThisObjectFromTable",
    "TappedDelay": "NumDelays DelayOrder vinit samptime includeCurrent",
    "SaturationDynamic": "OutDataTypeStr RndMeth DoSatur",
    "DeadZone": "LowerValue UpperValue SaturateOnIntegerOverflow",
    "RateLimiter": "RisingSlewLimit FallingSlewLimit InitialCondition SampleTimeMode",
    "WrapToZero": "Threshold",
    "Inport": "SampleTime PortDimensions Port OutDataTypeStr",
    "Outport": "Port PortDimensions",
    "BitSlice": "lidx ridx", "BitConcat": "numInputs",
    "BitShift": "mode N", "BitRotate": "mode N", "BitReduce": "mode",
    "CompareToZero": "relop OutDataTypeStr",
    **{k: "vinit InputProcessing OutDataTypeStr" for k in (*CHANGE, *EDGE)},
    "Memory": "InitialCondition InheritSampleTime",
}
STRUCTURAL = {"Inport", "Outport"}
SAMPLED = {"Memory", "BitReduce", "TappedDelay", "SaturationDynamic", "Ground",
           "Step", "Ramp", "RoundingFunction", "BusCreator", "BusSelector"}
EXPORT = "Sample-based lane simulation has no export form. Use fxgraph or export the supported scalar blocks separately."


def candidate(q):
    d = q.get("design") if isinstance(q, dict) else None
    blocks = d.get("blocks") if isinstance(d, dict) else None
    if not isinstance(blocks, dict) or not blocks:
        return False
    if any(not isinstance(b, dict) or not isinstance(b.get("type"), str) for b in blocks.values()):
        return False
    kinds = {b["type"] for b in blocks.values()}
    if kinds & SAMPLED and not kinds <= FIELDS.keys():
        name = next(n for n,b in blocks.items() if b["type"] not in FIELDS)
        raise G.GraphError("UNSUPPORTED", "design.blocks."+name,
                           f"{blocks[name]['type']} cannot share the sampled lane path. "
                           "Run the sampled branch separately with typed Inports and Outports")
    if not kinds <= FIELDS.keys() or not kinds - STRUCTURAL:
        return False
    inputs = q.get("inputs", {})
    if not isinstance(inputs, dict):
        return False
    if kinds & SAMPLED:
        return True
    if any(isinstance(x, dict) and x.get("type") == "boolean" for x in inputs.values()):
        return True
    # Existing fixed arithmetic (in particular matrix Gain) keeps its own
    # validation, even on a vector whose parameters fail before simulation.
    arithmetic = {"Gain", "LogicalOperator", "Product", "DataTypeConversion"}
    return bool(kinds - STRUCTURAL - arithmetic) and any("[" in x for x in inputs)


def require(ok, reason, hint, stop=None, *, where=""):
    if not ok:
        e = G.GraphError("SIMULINK_ERROR" if stop else "UNSUPPORTED", where, reason + ". " + hint)
        if stop:
            e.more = {"error_id": stop}
        raise e


def choice(value, options, key):
    require(value in options, f"{key}={value!r} is outside the sampled settings",
            f"Use {key}={next(iter(options))!r} or one of {tuple(options)}")
    return value


def rows(text, key, low=None, high=None):
    data = V._expand(V._checked(text, key), key)
    require(data and len(data) <= 16 and all(1 <= len(row) <= 16 for row in data),
            f"invalid size for {key}", "Write a scalar or an explicit short row")
    vals = [[float(x) for x in r] for r in data]
    for r in vals:
        for x in r:
            require(math.isfinite(x), f"nonfinite {key}", "Write finite numbers")
            if low is not None:
                require(low <= x <= high, f"{key}={x} outside {low}..{high}",
                        f"Use {key}={min(high,max(low,x))} within the signal range")
    return vals


def vector(text, key, low=None, high=None):
    data = rows(text, key, low, high)
    require(len(data) == 1, f"matrix {key}", "Use a scalar or one row")
    return data[0]


def integer(text, key, stop=None):
    v = vector(text, key)
    require(len(v) == 1 and v[0].is_integer(), f"{key} needs one integer", f"Use {key}=1", stop)
    return int(v[0])


def bounds(t, w=64, f=58, minimum=2, bottom=-1):
    require(t != BOOL and minimum <= t[1] <= w and bottom <= t[2] <= f,
            f"{G._tstr(t)} outside the fixed input range",
            f"Use fixdt(1,16,0) or a {minimum}..{w}-bit word with fraction {bottom}..{f}")


def parameter(v, t, key):
    if t == BOOL:
        return int(v != 0)
    s, w, f = t
    scaled = Fraction(v) * Fraction(2) ** f
    lo, hi = -(s << (w-1)), (1 << (w-s))-1
    require(lo-1 < scaled <= hi+1, f"{key} overflows {G._tstr(t)}",
            f"Write a representable {key}, for example 0", OVERFLOW)
    return G.fc._quant_param(v, s, w, f)


def names(n, w):
    return [n] if w == 1 else [f"{n}[{i+1}]" for i in range(w)]


class Port(namedtuple("Port", "t lanes")):   # a type and its list of lanes
    __slots__ = ()

    @property
    def width(self):
        return len(self.lanes)

    @property
    def bits(self):
        return 1 if self.t == BOOL else self.t[1]


def expand(values, width, key):
    require(len(values) in (1, width), f"{key} has {len(values)} elements",
            f"Write one value or {width} elements")
    return values * width if len(values) == 1 else values


def lift(ports, kernel, local=None, *, broadcast=()):
    """One independent invocation per lane. Check width before reading data."""
    width = max(x.width for x in ports)
    for i, x in enumerate(ports):
        require(x.width == width or (i in broadcast and x.width == 1),
                f"port {i+1} has width {x.width}", f"Use {width} lanes at this port")
    params = {k: expand(v, width, k) for k, v in (local or {}).items()}
    lanes = []
    for i in range(width):
        args = [x.lanes[i if x.width > 1 else 0] for x in ports]
        t, data = kernel(args, {k: v[i] for k, v in params.items()})
        require(not lanes or t == out, "lane types disagree", "Write one common output type")
        out = t
        lanes.append(list(data))
    return Port(out, lanes)


def pack(ports):
    def one(xs, local):
        def join(row):
            word = 0
            for v, x in zip(row, ports):
                word = (word << x.bits) | (v & ((1 << x.bits)-1))
            return word
        return (0, bits, 0), map(join, zip(*xs))
    if len(ports) == 1:
        x = ports[0]
        bounds(x.t)
        require(x.width > 1, "one input needs a vector", "Use two lanes or two ports")
        ports = [Port(x.t, [lane]) for lane in x.lanes]
    else:
        shape = "".join("b" if x.t == BOOL else "w" for x in ports)
        choice(shape, ("ww", "bw", "wb", "www", "wwb", "wwww", "wwwb"), "word/boolean order")
        for i, x in enumerate(ports):
            if x.t != BOOL:
                bounds(x.t, 64 if i == 0 or shape == "bw" else 16,
                       58 if i == 0 or shape == "bw" else 3)
        if any(x.width == 1 for x in ports) and any(x.width > 1 for x in ports):
            require(shape == "ww" and ports[1].t == (0, 8, 0), "unsupported scalar suffix",
                    "Use an unsigned 8-bit integer suffix on port 2 or matching vectors")
    bits = sum(x.bits for x in ports)
    require(3 <= bits <= 96, f"concatenation needs {bits} bits", "Use 3..96 output bits")
    return lift(ports, one, broadcast=(1,))


def unary(k, b, x):
    t, width = x.t, x.bits
    mask = (1 << width)-1
    if t == BOOL:
        choice(k, ("BitReduce", "Memory", "CompareToZero", *CHANGE), "block on boolean")
    else:
        if k == "Memory":
            bounds(t, 63, 49)
        else:
            bounds(t)
    if k == "BitReduce":
        fn = choice(b.get("mode", "AND"), ("AND", "OR", "XOR"), "mode")
        def reduce(v):
            u = v & mask
            return int(u == mask) if fn == "AND" else int(u != 0) if fn == "OR" else u.bit_count() & 1
        return lift([x], lambda args, p: ((0, 1, 0), map(reduce, args[0])))
    if k == "BitSlice":
        hi, lo = (integer(b.get(key, default), key) for key, default in (("lidx", "7"), ("ridx", "0")))
        require(0 <= lo <= min(hi, 62) and lo < width and hi <= min(66, width+7),
                "invalid extraction interval",
                f"Use 0 <= ridx <= {min(width-1,62)} and ridx <= lidx <= {min(66,width+7)}")
        size = hi-lo+1
        return lift([x], lambda a, p: ((0, size, 0), (((v & mask) >> lo) & ((1 << size)-1) for v in a[0])))
    if k in ("BitShift", "BitRotate"):
        require(k != "BitRotate" or ("N" in b and "mode" in b), "unwritten rotation",
                "Write N=1 and mode=Rotate Left")
        count = integer(b.get("N", "0"), "N", MULTIPLE+"Stateflow:translate:SFcnErrorStatus")
        limit = min(51, width-1)
        require(0 <= count <= limit, f"count {count} outside 0..{limit} for {width} bits",
                f"Use one scalar N={min(max(count,0),limit)}")
        modes = ("Rotate Left", "Rotate Right") if k == "BitRotate" else (
            "Shift Left Logical", "Shift Right Logical", "Shift Right Arithmetic")
        mode = choice(b.get("mode", modes[0]), modes, "mode")
        def transform(v):
            u = v & mask
            if k == "BitRotate":
                n = (count if mode == "Rotate Left" else -count) % width
                u = (u << n) | (u >> (width-n))
            elif mode == "Shift Right Arithmetic":
                return v >> count
            elif mode == "Shift Right Logical":
                u >>= count
            else:
                u <<= count
            return cast(u, t[2], t, "Floor", False)
        return lift([x], lambda a, p: (t, map(transform, a[0])))
    if k == "Memory":
        choice(b.get("InheritSampleTime", "off"), ("on", "off"), "InheritSampleTime")
        ic = vector(b.get("InitialCondition", "0"), "InitialCondition", 0, 6.5)
        return lift([x], lambda a, p: (t, [parameter(p["InitialCondition"], t, "InitialCondition")] + a[0][:-1]), {"InitialCondition": ic})
    target = choice(b.get("OutDataTypeStr", "boolean"), ("boolean", "uint8"), "OutDataTypeStr")
    out = BOOL if target == "boolean" else (0, 8, 0)
    if k == "CompareToZero":
        test = REL[choice(b.get("relop", "<="), REL, "relop")]
        return lift([x], lambda a, p: (out, (int(test(v, 0)) for v in a[0])))
    choice(b.get("InputProcessing", SAMPLE), (SAMPLE,), "InputProcessing")
    ic = vector(b.get("vinit", "0"), "vinit")
    def detect(args, p):
        values, = args
        prev = parameter(p["vinit"], t if k in CHANGE else out, "vinit")
        if k in CHANGE:
            require(0 <= p["vinit"] <= 5, "vinit outside 0..5", "Use vinit=0")
            return out, (int(CHANGE[k](a, z)) for a, z in zip(values, [prev]+values[:-1]))
        choice(p["vinit"], (0, 1), "initial predicate")
        truth = [EDGE[k](v, 0) for v in values]
        return out, (int(a and not z) for a, z in zip(truth, [prev]+truth[:-1]))
    return lift([x], detect, {"vinit": ic})


ROUND = ("Floor", "Ceiling", "Convergent", "Nearest", "Round", "Simplest", "Zero")
RULE = "Inherit: Inherit via internal rule"


def written(text, w=64, f=53, minimum=2, bottom=-1):
    m = re.fullmatch(r"fixdt\( *([01]) *, *(\d+) *, *(-?\d+) *\)", text or "")
    require(m, f"unresolved type {text!r}", "Write a binary-point type such as fixdt(1,16,8)")
    t = tuple(map(int, m.groups()))
    bounds(t, w, f, minimum, bottom)
    return t


def taps(b, x):
    bounds(x.t, f=61)
    require(x.width == 1, "TappedDelay input width", "Connect one scalar word")
    choice(b.get("samptime", "-1"), ("-1",), "samptime")
    depth = integer(b.get("NumDelays", "4"), "NumDelays")
    choice(depth, (4, 1, 2, 3, 5, 6, 7, 8, 12, 16), "resolved NumDelays")
    current = choice(b.get("includeCurrent", "off"), ("off", "on"), "includeCurrent") == "on"
    newest = choice(b.get("DelayOrder", "Oldest"), ("Oldest", "Newest"), "DelayOrder") == "Newest"
    ic = expand(vector(b.get("vinit", "0"), "vinit", -22, 33), depth, "vinit")
    # vinit enumerates delayed outputs in display order. Build chronological storage.
    prefix = [parameter(v, x.t, "vinit") for v in ic]
    if newest:
        prefix.reverse()
    seq = prefix + x.lanes[0]
    result = [seq[i:i+len(x.lanes[0])] for i in range(depth+current)]
    return Port(x.t, result[::-1] if newest else result)


def dynamic(b, ports):
    require(len(ports) == 3 and len({x.t for x in ports}) == 1, "dynamic port types or count",
            "Wire upper, data, lower in that order using one fixed type")
    hi, data, lo = ports
    bounds(data.t, f=61)
    require(hi.width == lo.width and hi.width in (1, data.width), "unequal limit widths",
            "Use two scalar limits or two vectors matching data")
    same = "Inherit: Same as second input"
    spec = b.get("OutDataTypeStr", same)
    out = data.t if spec == same else written(spec, 63, 45)
    mode = choice(b.get("RndMeth", "Floor"), ROUND, "RndMeth")
    sat = choice(b.get("DoSatur", "off"), ("off", "on"), "DoSatur") == "on"
    def lane(args, local):
        values = []
        for h, x, l in zip(*args):
            require(l <= h or h <= x <= l, "input strictly outside crossed limits",
                    "Order lower <= upper or keep the input between the two values")
            v = h if x > h else max(l, x)
            values.append(cast(v, data.t[2], out, mode, sat))
        return out, values
    return lift(ports, lane, broadcast=(0, 2))


def scalar(b, ports, period, local=None):
    """Reuse Design's type inference, scalar guards and state kernels.
    Compilation can be shared for equal parameters. Design.run resets state.
    The entire sampled graph stays in Python, including nested scalar runs.
    """
    inputs = {f"x{i}": x.t for i, x in enumerate(ports)}
    blocks = {x: dict(type="Inport", SampleTime=str(period)) for x in inputs}
    lines = [dict(src=x, dst="op", dport=i+1) for i, x in enumerate(inputs)]
    lines.append(dict(src="op", dst="y"))
    compiled = {}
    def lane(args, values):
        key = tuple(values.values())
        try:
            if key not in compiled:
                op = dict(b, **{k: str(v) for k, v in values.items()})
                design = dict(blocks=dict(blocks, op=op, y=dict(type="Outport")), lines=lines)
                d = G.Design(design, None)
                d.compile(inputs)
                compiled[key] = d
            d = compiled[key]
            return d.otype["y"], d.run(dict(zip(inputs, args)), len(args[0]), ["y"])["y"]
        except G.GraphError as e:
            e.where = e.where.removeprefix("design.blocks.op").lstrip(".")
            e.message += ". Use settings accepted on a single channel first"
            raise
    return lift(ports, lane, local)


def limit_parameters(k, b, ports, period):
    x, = ports
    choice(period, (1, 2), "SampleTime")
    bounds(x.t, f=61)
    if k == "DeadZone":
        axes = {"LowerValue": (-4, 5), "UpperValue": (0, 16.5)}
        choice(b.get("SaturateOnIntegerOverflow", "on"), ("on", "off"), "SaturateOnIntegerOverflow")
    elif k == "RateLimiter":
        axes = {"RisingSlewLimit": (0, 12.2), "FallingSlewLimit": (-10, 0), "InitialCondition": (0, 9)}
    else:
        require("Threshold" in b, "default threshold outside the sampled range",
                "Write Threshold explicitly, such as Threshold=1")
        axes = {"Threshold": (0, 143.5)}
        for v in vector(b.get("Threshold", "255"), "Threshold"):
            parameter(v, x.t, "Threshold")
    return {key: vector(b[key], key, *axis) for key, axis in axes.items() if key in b}


def check_lookup(k, b, ports):
    dims = integer(b.get("NumberOfTableDimensions", "1" if k == "Lookup1D" else "2"), "NumberOfTableDimensions")
    require(dims in (1, 2) and len(ports) == dims and len({p.t for p in ports}) == 1
            and all(p.width == ports[0].width for p in ports),
            "coordinate types, widths or count disagree", "Use one or two matching coordinate ports")
    t = ports[0].t
    bounds(t, f=61)
    require("Table" in b, "missing Table", "Write three sites per dimension")
    table = rows(b["Table"], "Table")
    require(len(table) == (1 if dims == 1 else 3) and all(len(r) == 3 for r in table),
            "table shape", "Use a three-element row or a 3 by 3 matrix")
    if k == "DirectLookupND":
        choice(b.get("InputsSelectThisObjectFromTable", "Element"), ("Element",), "InputsSelectThisObjectFromTable")
        require(t[2] == 0 and (dims == 1 or 8 <= t[1] <= 63), "direct index type",
                "Use unscaled 8-bit integer coordinates")
        written(b.get("TableDataTypeStr"), 63, 60)
    else:
        require(k == f"Lookup{dims}D" and (dims == 2 or "BreakpointsForDimension2" not in b),
                "lookup dimension mismatch", "Match the number of grids to the block dimension")
        choice(b.get("ExtrapMethod"), ("Clip",), "ExtrapMethod")
        choice(b.get("InterpMethod", "Linear point-slope"), ("Flat", "Nearest", "Linear point-slope"), "InterpMethod")
        for i in range(dims):
            key = f"BreakpointsForDimension{i+1}"
            require(key in b, f"missing {key}", "Write an increasing row of three explicit sites")
            sites = vector(b[key], key)
            require(len(sites) == 3, "wrong grid length", "Use three sites per axis")
            grid = [parameter(v, t, key) for v in sites]
            require(grid[0] < grid[1] < grid[2], "non-increasing quantized grid",
                    "Separate consecutive breakpoints by at least one input LSB",
                    MULTIPLE+"Simulink:blocks:PreLookupNonMonotonicErr")
            vector(b[key], key, -2, 4)
        choice(b.get("OutDataTypeStr"), ("Inherit: Same as first input", "fixdt(1,16,9)"), "OutDataTypeStr")
        choice(b.get("TableDataTypeStr", "Inherit: Same as output"),
               ("Inherit: Same as output", "fixdt(1,16,10)"), "TableDataTypeStr")
    rows(b["Table"], "Table", -12 if dims == 2 or k == "DirectLookupND" else -6,
         24.7 if dims == 2 or k == "DirectLookupND" else 20.7)


def filter_parameters(k, b, ports):
    x, = ports
    bounds(x.t, f=53)
    require(x.t[0], "unsigned IIR signal", "Use a signed fixed input",
            MULTIPLE+"SimulinkBlock:Foundation:SignedOnlyPortDType" if k == "DiscreteFilter" else None)
    choice(b.get("InputProcessing", SAMPLE), (SAMPLE,), "InputProcessing")
    choice(b.get("FilterStructure", "Direct form II"), ("Direct form II",), "FilterStructure")
    choice(b.get("SampleTime", "-1"), ("-1",), "SampleTime")
    require("Numerator" in b and "Denominator" in b, "unwritten coefficients",
            "Write Numerator=[0.5 0.25] and Denominator=[1 -0.5]")
    num = vector(b["Numerator"], "Numerator", -1, 1)
    den = vector(b["Denominator"], "Denominator", -.875, 1)
    depth = len(den)-1
    require(1 <= depth <= 3 and len(num) in (depth, depth+1) and (depth != 3 or len(num) == 4) and den[0] == 1,
            "unsupported polynomial length or leading coefficient",
            "Use a monic denominator of length 2..4 and an equal length numerator (one shorter at depths 1 or 2 is also supported)")
    spec = b.get("OutDataTypeStr", RULE)
    if spec != RULE:
        ot = written(spec, 16, 12, 16, 5)
        require(ot[0], "unsigned output", "Use fixdt(1,16,9)")
    for name, value in (("Coef", "fixdt(1,16,13)"), ("Product", "fixdt(1,24,14)")):
        keys = ["Num"+name+"DataTypeStr", "Den"+name+"DataTypeStr"]
        if any(key in b for key in keys):
            for key in keys:
                choice(b.get(key), (value,), key)
    state = rows(b.get("InitialStates", "0"), "InitialStates", 0, 4)
    if len(state) == 1 and len(state[0]) in (1, depth):
        return None
    require(len(state) == depth and all(len(row) == x.width for row in state),
            "state matrix shape", "Use a scalar InitialStates or, at depth one, one row of channel values")
    def column(v):
        return str(v[0]) if depth == 1 else "["+" ".join(map(str, v))+"]"
    return {"InitialStates": [column(col) for col in zip(*state)]}


def scalar_settings(q, name, types):
    """Settings independently covered by the sampled rule on a scalar port.

    Called only after scalar compilation and simulation have succeeded. Reuse
    the same validators, without running a second simulation or admitting any
    other setting, input pairing, device or clock by association.
    """
    from meeting import _bits
    design = q["design"]
    blocks = design["blocks"]
    b = blocks[name]
    k = b["type"]
    hw = q.get("hw") or {}
    if (set(b) - {"type"} - set(FIELDS[k].split()) or set(hw) - {"FixedStep", "ProdHWDeviceType"}
            or hw.get("ProdHWDeviceType", HOST) != HOST or not all(isinstance(v, str) for v in b.values())):
        return set()
    parents = [line["src"] for line in design["lines"] if line["dst"] == name]
    if len(parents) != (2 if k == "Lookup2D" else 1):
        return set()
    ports = [Port(_bits(types.get(n)), [[]]) for n in parents]
    if any(p.t is None for p in ports):
        return set()
    try:
        clocks = {Fraction(str(v.get("SampleTime", "1"))) for v in blocks.values()
                  if v.get("type") == "Inport" or "SampleTime" in v}
        clocks.discard(-1)
        if "FixedStep" in hw:
            clocks.add(Fraction(str(hw["FixedStep"])))
        period = next(iter(clocks), 1)
        if len(clocks) > 1 or period not in RATES:
            return set()
        if k in ("DeadZone", "RateLimiter"):
            params = limit_parameters(k, b, ports, period)
            if k == "DeadZone":
                return {key for key, v in params.items() if len(v) == 1 and v[0].is_integer()}
            ic = params.get("InitialCondition", [])
            if len(ic) == 1 and math.frexp(ic[0])[0] == .5 and b.get("SampleTimeMode", "inherited") == "inherited":
                return {"InitialCondition"}
        elif k == "Lookup2D":
            rounding(b)
            check_lookup(k, b, ports)
            key = "BreakpointsForDimension2"
            a, m, z = vector(b[key], key)
            if a < 0 < z and m-a == z-m:
                return {key}
        else:
            rounding(b)
            filter_parameters(k, b, ports)
            covered = set()
            for key in ("InitialStates", "Numerator"):
                v = vector(b.get(key, "0"), key)
                if len(v) == 1 and v[0] > 0 and (v[0].is_integer() or math.frexp(v[0])[0] == .5):
                    covered.add(key)
            return covered
    except (G.GraphError, ValueError, OverflowError, ZeroDivisionError):
        pass
    return set()


def rounding(b):
    return (choice(b.get("RndMeth", "Floor"), ROUND, "RndMeth"),
            choice(b.get("SaturateOnIntegerOverflow", "off"), ("on", "off"), "SaturateOnIntegerOverflow") == "on")


def boolean(k, b, ports):
    require(len(ports) == (2 if k in ("LogicalOperator", "Product") else 1),
            "wrong Boolean operand count", "Use two logical inputs, two factors or one conversion input")
    first = ports[0]
    if k == "LogicalOperator":
        choice(b.get("Inputs", "2"), ("2",), "Inputs")
        choice(b.get("OutDataTypeStr", "boolean"), ("boolean",), "OutDataTypeStr")
        op = choice(b.get("Operator", "AND"), ("AND", "OR", "XOR"), "Operator")
        fn = {"AND": operator.and_, "OR": operator.or_, "XOR": operator.xor}[op]
        require(all(x.t == BOOL for x in ports), "logical operands", "Use two boolean signals")
        return lift(ports, lambda a, p: (BOOL, map(fn, *a)), broadcast=(0,))
    mode, sat = rounding(b)
    spec = b.get("OutDataTypeStr")
    if k == "Product":
        choice(b.get("Multiplication", "Element-wise(.*)"), ("Element-wise(.*)",), "Multiplication")
        choice(b.get("InputSameDT", "off"), ("off",), "InputSameDT")
        choice(b.get("Inputs", "**"), ("**",), "Inputs")
        require((first.t == BOOL) != (ports[1].t == BOOL), "expected one Boolean factor",
                "Use fixed times boolean at equal widths, or a scalar boolean first")
        if first.t == BOOL:
            require(first.width == 1, "first Boolean factor has multiple lanes", "Put the matching word vector first")
        other = ports[int(first.t == BOOL)]
        bounds(other.t, f=65)
        out = written(spec)
        def multiply(args, params):
            return out, (cast(x*y, other.t[2], out, mode, sat) for x,y in zip(*args))
        return lift(ports, multiply, broadcast=(0,) if first.t == BOOL else ())
    if k == "DataTypeConversion" and first.t != BOOL:
        require(False, "fixed-to-fixed conversion is unavailable on this sampled path",
                "Log the fixed signal at an Outport and convert it in a separate fixed graph")
    require(first.t == BOOL, "expected Boolean input", "Use type=boolean and 0/1 samples")
    if k == "DataTypeConversion":
        choice(b.get("ConvertRealWorld", "Real World Value (RWV)"), ("Real World Value (RWV)",), "ConvertRealWorld")
        out = written(spec)
        return lift(ports, lambda a, p: (out, (cast(v, 0, out, mode, sat) for v in a[0])))
    choice(b.get("Multiplication", "Element-wise(K.*u)"), ("Element-wise(K.*u)",), "Multiplication")
    values = vector(b.get("Gain", "1"), "Gain", -1.3, 2.5)
    require(len(values) == 1 and values[0] != 0, "unverified coefficient", "Use one nonzero gain such as 1.25")
    g = values[0]
    p = choice(b.get("ParamDataTypeStr", RULE), (RULE, "fixdt(1,16,11)"), "ParamDataTypeStr")
    if p == RULE:
        # Smallest host container holding the exact coefficient, capped at 32 bits.
        sign, power = int(g < 0), math.frexp(abs(g))[1]
        for size in (8, 16, 32):
            f = size - sign - power + int(math.frexp(g)[0] == -.5)
            coef = (sign, size, f)
            if (Fraction(g) * Fraction(2)**f).denominator == 1:
                break
    else:
        coef = written(p)
    value = parameter(g, coef, "Gain")
    out = coef if spec == RULE else written(spec)
    return lift(ports, lambda a, p: (out, (cast(value*v, coef[2], out, mode, sat) for v in a[0])))


def source(k, b, period, ticks):
    step = k == "Step"
    if step:
        spec = b.get("OutDataTypeStr", "double")
        require(not spec.startswith("fixdt("), "direct fixed Step type",
                "Use double Step followed by DataTypeConversion",
                "Simulink:Parameters:InvParamSetting Simulink:DataType:UdtEvalsToUnsupportedFixdt")
        choice(spec, ("double",), "OutDataTypeStr")
    choice(b.get("VectorParams1D", "on"), ("on",), "VectorParams1D")
    time, initial, arg = ("Time", "InitialValue", "FinalValue") if step else ("start", "InitialOutput", "slope")
    onset = vector(b.get(time, "1" if step else "0"), time, 0, 78)
    a = vector(b.get(initial, "0"), initial, 0, 10.2)
    z = vector(b.get(arg, "1"), arg, *([-10, 18] if step else [-1, 3.25]))
    require(len(onset) == 1 and 1 <= len(a) == len(z) <= 5, "source dimensions",
            f"Use scalar {time} and equal widths 1..5 for {initial} and {arg}")
    def lane(args, p):
        start = onset[0]
        if step:
            return "double", (p[arg] if i*period >= start else p[initial] for i in range(ticks))
        return "double", (p[initial]+max(0., i*period-start)*p[arg] for i in range(ticks))
    return lift([Port("double", [[]]*len(a))], lane, {initial: a, arg: z})


def sampled(k, b, ports):
    require(len(ports) == 1, "sampled boundary", "Wire one source")
    x, = ports
    if k in ("SignalSpecification", "ZeroOrderHold"):
        return x
    if k == "RoundingFunction":
        modes = {"floor": "Floor", "ceil": "Ceiling", "fix": "Zero", "round": "Round"}
        mode = modes[choice(b.get("Operator", "floor"), modes, "Operator")]
        require(x.t == "double", "Rounding Function rejects fixed input",
                "Use Ramp, ZeroOrderHold, RoundingFunction then fixed conversion",
                MULTIPLE+"Simulink:blocks:PortValidationInputError")
        def whole(v):
            return G.fc._round_quot(*v.as_integer_ratio(), mode)
        return lift(ports, lambda a, p: ("double", map(whole, a[0])))
    choice(b.get("ConvertRealWorld", "Real World Value (RWV)"), ("Real World Value (RWV)",), "ConvertRealWorld")
    out = written(b.get("OutDataTypeStr"), f=45)
    mode, sat = rounding(b)
    def convert(value):
        n, den = value.as_integer_ratio()
        return cast(n, den.bit_length()-1, out, "Zero" if mode == "Simplest" else mode, sat)
    return lift(ports, lambda a, p: (out, map(convert, a[0])))


def boundaries(blocks, wires):
    """Prove the double chains end in casts. Resolve Ground from its receiver."""
    children = {n: [] for n in blocks}
    for dest, ins in wires.items():
        for n, _ in ins.values():
            children[n].append(dest)
    ground = {}
    for n, b in blocks.items():
        k = b["type"]
        links = children[n]
        path = [blocks[m]["type"] for m in links]
        if k == "BusCreator":
            require(path and all(v in ("BusCreator", "BusSelector") for v in path), "bus output",
                    "Send a two- or three-leaf bus to a BusSelector")
        if k == "Ground":
            require(not wires[n] and path == ["SignalSpecification"], "unresolved Ground",
                    "Connect Ground to one typed SignalSpecification then ZeroOrderHold")
            spec = blocks[links[0]].get("OutDataTypeStr")
            # Same sampled zero and stored grid as fixdt(1,16,0).
            ground[n] = (1, 16, 0) if spec == "int16" else written(spec, 63, 49)
        if k in ("Step", "Ramp"):
            require(not wires[n] and links and all(t == ("DataTypeConversion" if k == "Step" else "ZeroOrderHold")
                                                  or k == "Step" and b.get("OutDataTypeStr", "").startswith("fixdt(")
                                                  for t in path), "source path",
                    "Use Step directly into a cast or Ramp through ZeroOrderHold into a cast")
        if k in ("Step", "ZeroOrderHold"):
            require("SampleTime" in b and b["SampleTime"] != "-1", "unresolved source clock",
                    "Write SampleTime=1 or the graph period")
        if k in ("SignalSpecification", "ZeroOrderHold", "RoundingFunction"):
            require(len(wires[n]) == 1, f"{n} needs one input", "Wire port 1")
            prev = blocks[next(iter(wires[n].values()))[0]]["type"]
            if k == "SignalSpecification":
                require(prev == "Ground" and path == ["ZeroOrderHold"], "unresolved Ground path",
                        "Use Ground, SignalSpecification, ZeroOrderHold")
            if k == "ZeroOrderHold":
                require(prev in ("Ramp", "SignalSpecification") and links, "unsupported sampling path",
                        "Use a typed Ground or a Ramp at the written clock")
                if prev == "Ramp":
                    require(all(t in ("RoundingFunction", "DataTypeConversion") for t in path),
                            "double output", "Follow the sampled Ramp with a fixed cast")
            if k == "RoundingFunction" and prev == "ZeroOrderHold":
                require(links and all(t == "DataTypeConversion" for t in path), "unconverted rounding output",
                        "Connect to a fixed DataTypeConversion")
    return ground


def bus(k, b, ports):
    if k == "BusCreator":
        count = integer(b.get("Inputs", "2"), "Inputs")
        try:
            G.bus_inputs(b.get("Inputs", "2"), "")
        except G.GraphError as e:
            raise G.GraphError(e.code, "Inputs", e.message) from None
        require(count == len(ports) and count in (2, 3), "bus arity",
                "Use two or three leaves, optionally nesting the first pair")
        if isinstance(ports[0], dict):
            require(count == 2 and len(ports[0]) == 2, "unsupported nesting",
                    "Place one two-leaf bus on port 1 and a fixed scalar on port 2")
            bundle = {"signal1."+key: port for key, port in ports[0].items()}
        else:
            require(all(isinstance(x, Port) for x in ports), "sub-bus on wrong port", "Use port 1")
            data, flag = ports[:2]
            bounds(data.t, f=64)
            require(data.width == flag.width and flag.t == BOOL, "unmatched bus leaves",
                    "Use fixed and boolean signals of equal width")
            bundle = {"signal1": data, "signal2": flag}
        if count == 3 or isinstance(ports[0], dict):
            tail = ports[-1]
            require(isinstance(tail, Port) and tail.width == 1, "invalid final leaf", "Use one fixed scalar")
            bounds(tail.t, f=65)
            bundle["signal"+str(count)] = tail
        return bundle
    require(len(ports) == 1 and isinstance(ports[0], dict) and len(ports[0]) in (2, 3),
            "expected a virtual bus", "Connect a BusCreator with two or three leaves")
    fields = [v.strip() for v in b.get("OutputSignals", "").split(",")]
    require(len(set(fields)) == len(fields) and all(fields), "empty or duplicate selection",
            "List each selected leaf once, in output order")
    for name in fields:
        require(name in ports[0], f"missing leaf {name!r}", "Choose from "+", ".join(ports[0]),
                "Simulink:Bus:SigHierPropBusSelOutputDoesNotMatchInput")
    return [ports[0][name] for name in fields]


def evaluate(k, b, ports, period, ticks):

    if k in ("Step", "Ramp"):
        return source(k, b, period, ticks)
    if k in ("ZeroOrderHold", "SignalSpecification", "RoundingFunction") or (
            k == "DataTypeConversion" and ports and ports[0].t == "double"):
        return sampled(k, b, ports)
    if k in ("DataTypeConversion", "LogicalOperator", "Product", "Gain"):
        return boolean(k, b, ports)
    if k in ("Lookup1D", "Lookup2D", "DiscreteTransferFcn", "DiscreteFilter", "Sqrt"):
        rounding(b)
    if k in ("Lookup1D", "Lookup2D", "DirectLookupND"):
        check_lookup(k, b, ports)
        return scalar(b, ports, period)
    if k in ("Sqrt", "DiscreteFilter", "DiscreteTransferFcn"):
        require(len(ports) == 1, "wrong port count", "Use one input")
        if k != "Sqrt":
            return scalar(b, ports, period, filter_parameters(k, b, ports))
        x, = ports
        bounds(x.t, f=61)
        choice(b.get("Operator", "sqrt"), ("sqrt",), "Operator")
        require(all(min(data) >= 0 for data in x.lanes), "negative radicand",
                "Supply only nonnegative samples", "SimulinkFixedPoint:util:fxpSqrt_negativeinputnotsupported")
        if b.get("OutDataTypeStr") != RULE:
            written(b.get("OutDataTypeStr"), 64, 31, 4, 0)
        return scalar(b, ports, period)
    if k == "SaturationDynamic":
        return dynamic(b, ports)
    if k in ("TappedDelay", "RateLimiter", "DeadZone", "WrapToZero"):
        require(len(ports) == 1, "wrong port count", "Use a single input")
        if k == "TappedDelay":
            return taps(b, ports[0])
        return scalar(b, ports, period, limit_parameters(k, b, ports, period))
    if k == "BitConcat":
        count = integer(b.get("numInputs", "2"), "numInputs")
        require(1 <= count <= 4 and count == len(ports), "BitConcat port count",
                "Wire numInputs=1..4 in high-to-low order")
        return pack(ports)
    require(len(ports) == 1, f"{k} needs one input", "Connect port 1 only")
    if k == "Outport":
        return ports[0]
    return unary(k, b, ports[0])


def check_dimensions(b, port):
    if "PortDimensions" in b:
        choice(integer(b["PortDimensions"], "PortDimensions"), (port.width, -1), "PortDimensions")
    if "OutDataTypeStr" in b:
        choice(b["OutDataTypeStr"], (G._tstr(port.t), "Inherit: auto"), "OutDataTypeStr")


def run(q, read_inputs, max_work):
    """Validate the whole graph, then evaluate in signal order. No partial answers."""
    G.check_request_fields(q, ("design", "inputs", "nsteps", "outputs", "hw", "engine",
                               "detail", "diagnostics", "cost"))
    require(q.get("engine", "auto") in ("auto", "python"), "no native lane implementation",
            "Use engine=auto or python", where="engine")
    require(q.get("diagnostics", False) is False and q.get("cost", False) is False,
            "no event counts or cost for the sampled path", "Omit diagnostics and cost", where="diagnostics" if q.get("diagnostics", False) is not False else "cost")
    hw = q.get("hw", {})
    require(isinstance(hw, dict) and set(hw) <= {"ProdHWDeviceType", "FixedStep"}
            and hw.get("ProdHWDeviceType", HOST) == HOST, "sampled path is Intel only",
            f"Use ProdHWDeviceType={HOST}", where="hw")
    d = q["design"]
    blocks, lines = d["blocks"], d.get("lines")
    require(set(d) == {"blocks", "lines"} and isinstance(lines, list)
            and len(blocks) <= G.MAX_BLOCKS, "invalid sampled graph", "Use only blocks and lines")
    wires = {n: {} for n in blocks}
    for line in lines:
        require(isinstance(line, dict) and set(line) <= {"src","dst","sport","dport"}
                and all(isinstance(line.get(key), str) and line[key] in blocks for key in ("src","dst")),
                "unknown wire or endpoint", "Use src, dst and one-based sport and dport")
        i, j = line.get("sport", 1), line.get("dport", 1)
        src, dst = line["src"], line["dst"]
        require(type(i) is int and type(j) is int and 1 <= i <= 5 and 1 <= j <= 4
                and j not in wires[dst] and blocks[src]["type"] != "Outport",
                f"invalid connection to {dst}", "Wire each port once in order from 1")
        wires[dst][j] = src, i
    try:
        order = list(TopologicalSorter({n: {x for x, _ in w.values()} for n, w in wires.items()}).static_order())
    except CycleError:
        require(False, "feedback on sampled path", "Use feed-forward wiring")
    V.check_ports(d)
    keys, clocks = {}, set()
    def clock(v):
        p = float(Fraction(str(v)))
        clocks.add(p)
    if "FixedStep" in hw:
        clock(hw["FixedStep"])
    for n, b in blocks.items():
        k = b["type"]
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", n), f"unsupported block name {n!r}",
                "Use a letter followed by letters, digits or underscores")
        extra = set(b) - set(FIELDS[k].split()) - {"type"}
        if extra:
            raise G.GraphError("UNSUPPORTED", f"design.blocks.{n}.{min(extra)}",
                               f"{n} ({k}) does not take {sorted(extra)}. Use {FIELDS[k] or 'no parameters'}")
        require(all(isinstance(v, str) for v in b.values()), f"{n} dialog values must be strings",
                "Quote each value, including numbers")
        if k == "RateLimiter" and b.get("SampleTimeMode", "inherited") != "inherited":
            raise G.GraphError("UNSUPPORTED", f"design.blocks.{n}.SampleTimeMode",
                               f"RateLimiter SampleTimeMode={b['SampleTimeMode']!r}. Use SampleTimeMode='inherited'")
        # Invalid delay counts stop during dialog validation, before other
        # branches attempt type propagation (including Ground receivers).
        if k == "TappedDelay":
            depth = integer(b.get("NumDelays", "4"), "NumDelays")
            if depth < -1 or depth == 0:
                e = G.GraphError("SIMULINK_ERROR", "design.blocks."+n+".NumDelays",
                                 "Invalid NumDelays. Use a positive depth such as 4")
                e.more = {"error_id": "SimulinkFixedPoint:util:fxpNumDelayPositiveOrInherited"}
                raise e
        if k == "Inport" and "SampleTime" not in b:
            clock("1")
        if "SampleTime" in b and b["SampleTime"] != "-1":
            clock(b["SampleTime"])
        if k == "Inport":
            require(not wires[n], f"{n} is an input", "Remove its incoming wire")
            data = q.get("inputs", {})
            width = 1 if n in data else sum(x.startswith(n+"[") for x in data)
            require(1 <= width <= 5, f"{n} has width {width}", "Use a scalar or 2..5 indexed lanes",
                    where="inputs."+n)
            keys[n] = names(n, width)
    require(len(clocks) <= 1, f"different periods {sorted(clocks)}", "Use one shared SampleTime=1")
    period = choice(next(iter(clocks), 1), RATES+(.25,), "SampleTime")
    if period == .25:
        source_clock = next((f"design.blocks.{n}.SampleTime" for n, b in blocks.items()
                             if "SampleTime" in b and b["SampleTime"] != "-1"), "hw.FixedStep")
        require(all(b["type"] in ("Outport", "Ramp", "Step", "ZeroOrderHold", "RoundingFunction", "DataTypeConversion")
                    for b in blocks.values()), "quarter-second clock is source only",
                "SampleTime=0.5 is the nearest slower supported period and changes the timing", where=source_clock)
    ground = boundaries(blocks, wires)
    class Inputs:
        # Validate in block and lane order even if several rows are invalid.
        inports = dict.fromkeys(x for seq in keys.values() for x in seq)
        multirate = False
    types, data, length = read_inputs(q, Inputs)
    ticks = q.get("nsteps", length)
    require(type(ticks) is int and 1 <= ticks <= G.MAX_STEPS and (length is None or ticks <= length)
            and ticks * len(blocks) * 5 <= max_work, "invalid or excessive nsteps", "Supply a short trace and nsteps=1 or more")
    signals, logged, compiled, outputs = {}, {}, {}, []
    compiled_ports = {}
    connected = {edge for ins in wires.values() for edge in ins.values()}
    for n in order:
        b = blocks[n]
        k = b["type"]
        try:
            incoming = wires[n]
            require(set(incoming) == set(range(1, len(incoming)+1)), "missing input port", "Number ports from 1")
            require(all(x in signals for x in incoming.values()), "unknown source port", "Use an existing sport, starting at 1")
            ports = [signals[incoming[i+1]] for i in range(len(incoming))]
            if k in ("BusCreator", "BusSelector"):
                require((n, 1) in connected,
                        "unused bus", "Connect a BusSelector and one Outport per chosen leaf")
                value = bus(k, b, ports)
                if k == "BusCreator":
                    signals[n, 1] = value
                else:
                    for i, leaf in enumerate(value, 1):
                        require((n, i) in connected, f"unwired selection {i}",
                                "Wire each sport to an Outport or remove it from OutputSignals")
                        signals[n, i] = leaf
                        if i == 1:
                            compiled[n] = G._tstr(leaf.t)
                        else:
                            compiled_ports.setdefault(n, {})[str(i)] = G._tstr(leaf.t)
                continue
            require(all(isinstance(x, Port) for x in ports), "bus used as a signal",
                    "Select a leaf with BusSelector first")
            if k == "Ground":
                port = Port(ground[n], [[0]*ticks])
            elif n in keys:
                t = types[keys[n][0]]
                require(all(types[x] == t for x in keys[n]), "mixed lane types", f"Use {G._tstr(t)} throughout")
                if t != BOOL:
                    bounds(t, f=65)
                require(all(type(v) is int for x in keys[n] for v in data[x]),
                        "non-integer sample", "Write stored integer samples")
                port = Port(t, [data[x][:ticks] for x in keys[n]])
            else:
                port = evaluate(k, b, ports, period, ticks)
            signals[n, 1] = port
            if k in ("Inport", "Outport"):
                check_dimensions(b, port)
            for name, words in zip(names(n, port.width), port.lanes):
                if port.t == "double":
                    compiled[name] = "double"
                    continue
                compiled[name] = G._tstr(port.t)
                logged[name] = (port.t, words)
                if k == "Outport":
                    outputs.append(name)
        except G.GraphError as e:
            e.where = "design.blocks."+n + ("."+e.where if e.where else "")
            e.message = k + ": " + e.message
            raise
    want = q.get("outputs", "outports")
    wanted = outputs if want == "outports" else list(logged) if want == "all" else want
    require(isinstance(wanted, list) and wanted and all(isinstance(x,str) and x in logged for x in wanted),
            "unavailable outputs", "Wire an Outport or list individual lanes such as y[1]")
    ans = {}
    for n in wanted:
        t, xs = logged[n]
        ans[n] = ({"type": "boolean", "bool": xs} if t == BOOL else
                  {"type": compiled[n], "s": t[0], "wl": t[1], "fl": t[2], "ints": xs})
    return dict(status="ok", compiled_types=compiled, compiled_port_types=compiled_ports, outputs=ans,
                hw={"ProdHWDeviceType": HOST}, hw_default="ProdHWDeviceType" not in hw,
                metrics=dict(engine="python", nblocks=len(blocks), nsteps=ticks),
                export=dict(possible=False, code="UNSUPPORTED", where="design", message=EXPORT))


def answer(q, read_inputs, max_work):
    try:
        return run(q, read_inputs, max_work)
    except G.GraphError as exc:
        if not exc.where:
            exc.where = "design"
        raise
    except (ValueError, OverflowError, ZeroDivisionError) as exc:
        raise G.GraphError("BAD_PARAM", "design", f"Invalid number ({exc}). Use finite decimal values and SampleTime=1") from exc
