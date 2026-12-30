"""Admitted one-rate operators. Each row of a Port is a complete lane trace."""
import math
import operator
import re
from collections import namedtuple

import fxgraph_lib as G
import fxword
from fxword import (B, D, S, FLOAT, ROUND, Fraction, binary, cast, floating,
                    grid, integer, real, require, wide)

RULE = "Inherit: Inherit via internal rule"
FIRST = "Inherit: Same as first input"
SAME = "Inherit: Same as input"
VALUE = "Inherit: Inherit from 'Constant value'"
BACK = "Inherit: Inherit via back propagation"
RW = "Real World Value (RWV)"
SI = "Stored Integer (SI)"
CAST = dict(OutDataTypeStr=RULE, RndMeth="Floor", SaturateOnIntegerOverflow="off")
MULTI = dict(InputSameDT="off", **CAST)
SAMPLE = "Elements as channels (sample based)"
MATH = dict(OutDataTypeStr=FIRST, RndMeth="Floor", SaturateOnIntegerOverflow="on")
OPERATORS = {}


Port = namedtuple("Port", "t lanes")
Port.__annotations__ = {"t": str, "lanes": list}


def block(name, defaults, *variable):
    """A fixed field is accepted only at the recorded setting, even when explicit."""
    def register(fn):
        OPERATORS[name] = defaults, set(variable), fn
        return fn
    return register


def prepare(op, fields):
    """Resolve only the fixed dialog of one block, before its first operation."""
    defaults, variable, fn = OPERATORS[op]
    fixed = construction_fields(op)
    require(all(fields[k] == fixed[k] for k in fields.keys() & fixed.keys()))
    fields = {k: v for k, v in fields.items() if k not in fixed}
    require(fields.keys() <= defaults.keys())
    p = dict(defaults, **fields)
    for k, v in fields.items():
        if k == "RndMeth":
            require(v in ROUND)
        elif k == "SaturateOnIntegerOverflow":
            require(v in ("on", "off"))
        elif k not in variable:
            require(v == defaults[k])
    return fn, p


def evaluate(op, fields, ports, n, pin):
    fn, p = prepare(op, fields)
    return fn(p, ports, n, pin)


def literals(s, width=1):
    s = s.strip()
    bracket = s.startswith("[") and s.endswith("]")
    tokens = re.split(r"\s*,\s*|\s+", s[1:-1].strip() if bracket else s)
    require(len(tokens) == 1 or (bracket and len(tokens) == width))
    require(all(re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", t) for t in tokens))
    values = list(map(float, tokens))
    require(all(map(math.isfinite, values)))
    return values * width if len(values) == 1 else values


def param(s, t):
    x = floating(literals(s)[0], t)
    require(math.isfinite(x))
    return x


def point(ports, to, fn):
    width = max(len(p.lanes) for p in ports)
    require(all(len(p.lanes) in (1, width) for p in ports))
    ys = []
    for i in range(width):
        columns = [p.lanes[i if len(p.lanes) > 1 else 0] for p in ports]
        ys.append([fn(row, i, width) for row in zip(*columns, strict=True)])
    return Port(to, ys)


def reduction(ports):
    if len(ports) == 1:
        a, = ports
        require(len(a.lanes) >= 2)
        return [Port(a.t, [lane]) for lane in a.lanes]
    return ports


def types(ports):
    return [a.t for a in ports]


def float_out(p, ts):
    t = p["OutDataTypeStr"]
    if t == RULE:
        t = wide(ts)
    require(t in FLOAT or (t == "fixdt(1,12,5)" and D in ts))
    return t


@block("Constant", dict(Value="1", VectorParams1D="on", OutDataTypeStr=VALUE, SampleTime="inf"),
       "Value", "OutDataTypeStr")
def constant(p, ports, n, pin):
    require(not ports)
    t = p["OutDataTypeStr"]
    t = D if t == VALUE else t
    require(t in FLOAT)
    return Port(t, [[param(p["Value"], t)] * n])


@block("Gain", dict(Gain="1", Multiplication="Element-wise(K.*u)", ParamDataTypeStr=RULE, **CAST),
       "Gain", "ParamDataTypeStr", "OutDataTypeStr")
def gain(p, ports, n, pin):
    a, = ports
    pt = p["ParamDataTypeStr"]
    pt = a.t if pt == RULE else pt
    require(a.t in FLOAT and pt in FLOAT)
    k = param(p["Gain"], pt)
    to = float_out(p, [a.t, pt])
    require(to in FLOAT)
    work = wide([a.t, pt, to])
    return point(ports, to, lambda row, i, w: floating(binary(row[0], k, "*", work), to))


# (a test 42 designs that the original has found right: operators, input types, output, what the sample holds, the width)
NAN_RIGHT = {("**", (D, D), S, "two", 1), ("**", (D, D), S, "two", 2), ("**", (S, D), S, "two", 1), ("**", (S, D), S, "two", 2),
             ("*/", (S, D), S, "zero", 1), ("*/", (S, S), D, "zero", 1), ("+++", (D, D, D), S, "two", 1), ("+++", (S, S, S), D, "two", 1)}


def one_nan(row, ops, ts, to, width, plain=True):
    """Which NaN comes out of two of them, and what a NaN over a zero gives, hangs on the kernel where the inputs and the output are not all of one floating type: the original has the other
    word there than this rule had (a NaN over 0, single into double, two elements: a test). Answered are the forms of NAN_RIGHT only"""
    if all(t == to for t in ts):
        return
    bad = {fxword.word(floating(v, D), D) for v, t in zip(row, ts) if t in FLOAT and math.isnan(v)}
    for what, there in (("two", len(bad) > 1), ("zero", bad and any(o == "/" and not v for o, v in zip(ops, row)))):
        require(not there or plain and (ops, tuple(ts), to, what, width) in NAN_RIGHT)


def signs(p, ports, chars):
    ops = p["Inputs"].replace("|", "")
    if ops in ("1", "2", "3", "4"):
        ops = chars[0] * int(ops)
    require(1 <= len(ops) <= 4 and len(ops) == len(ports) and set(ops) <= set(chars))
    return ops


@block("Sum", dict(Inputs="++", AccumDataTypeStr=RULE, **MULTI),
       "Inputs", "AccumDataTypeStr", "OutDataTypeStr")
def add(p, ports, n, pin):
    ops = signs(p, ports, "+-")
    ts = types(ports)
    to = float_out(p, ts)
    work = p["AccumDataTypeStr"]
    if work == RULE:
        work = wide(ts + [to])
    require(work in FLOAT)
    reduce = len(ports) == 1
    ports = reduction(ports)
    if reduce:
        ops *= len(ports)
    order = list(range(len(ports)))
    if ops.find("+") > 0:
        order.insert(0, order.pop(ops.index("+")))
    seed = reduce and ops[0] == "+" and (work != ts[0] or work != to)

    kinds, plain = types(ports), not reduce and p["AccumDataTypeStr"] == RULE

    def fold(row, i, w):
        one_nan(row, ops, kinds, to, w, plain)
        v = 0.0 if seed or ops[order[0]] == "-" else None
        for j in order:
            long_into_single(ports[j].t, work)
            z = floating(real(row[j], ports[j].t), work)
            v = z if v is None else binary(v, z, ops[j], work)
        return cast(v, to, p)
    return point(ports, to, fold)


@block("Product", dict(Inputs="2", Multiplication="Element-wise(.*)", **MULTI),
       "Inputs", "OutDataTypeStr")
def product(p, ports, n, pin):
    ops = signs(p, ports, "*/")
    ts = types(ports)
    to = float_out(p, ts[:2])
    if "/" in ops:
        require(ops in ("*/", "*//", "*/*", "*//*", "//", "/*", "/*/", "/**"))
        require(to in FLOAT and all(t in FLOAT for t in ts))
        # A converting kernel starts at its first numerator. Preserve the
        # relative order of the remaining operands and every rounding point.
        first = ops.find("*")
        if first > 0 and any(t != to for t in ts):
            ports = [ports[first], *ports[:first], *ports[first+1:]]
            ops = "*" + ops[:first] + ops[first+1:]
            ts = types(ports)
        elif first < 0:
            require(all(t == to for t in ts))
    reduce = len(ports) == 1
    if reduce:
        ports = reduction(ports)
        ops *= len(ports)
    chain = len(ports) > 2
    work = wide(ts + [to])

    kinds = types(ports)

    def fold(row, i, w):
        one_nan(row, ops, kinds, to, w, not reduce)
        # Long products store each completed pair in the output type. A double
        # destination already widens the very first multiply.
        v = None
        for j, op in enumerate(ops):
            t = ports[j].t
            precision = work
            if chain:
                precision = wide([t, to] + ([] if j == 0 else [ts[0] if j == 1 else to]))
            long_into_single(t, precision)
            z = floating(real(row[j], t), precision)
            if v is None:
                v = z if op == "*" else binary(1., z, "/", precision)
            else:
                v = binary(floating(v, precision), z, op, precision)
                if chain:
                    v = floating(v, to)
        return cast(v, to, p)
    return point(ports, to, fold)


@block("MinMax", dict(Function="min", Inputs="1", **MULTI), "Function", "Inputs", "OutDataTypeStr")
def minmax(p, ports, n, pin):
    require(p["Inputs"] in ("1", "2", "3", "4") and int(p["Inputs"]) == len(ports))
    require(p["Function"] in ("min", "max"))
    ts = types(ports)
    to = float_out(p, ts)
    later = len(ports) > 1 and all(t == to for t in ts)
    better = operator.lt if p["Function"] == "min" else operator.gt
    ports = reduction(ports)

    def extreme(row, i, w):
        best = real(row[0], ports[0].t)
        for v, port in zip(row[1:], ports[1:]):
            v = real(v, port.t)
            if math.isnan(best):
                if later or not math.isnan(v):
                    best = v
            elif better(v, best) or (later and best == v):
                best = v
        return cast(best, to, p)
    return point(ports, to, extreme)


@block("Abs", dict(CAST, OutDataTypeStr=SAME))
def absolute(p, ports, n, pin):
    a, = ports
    require(a.t in FLOAT)
    return point(ports, a.t, lambda row, i, w: abs(row[0]))


@block("Signum", {})
def sign(p, ports, n, pin):
    a, = ports
    require(a.t in FLOAT)

    def sign_of(row, i, w):
        x, = row
        if math.isnan(x):
            return x
        return math.copysign(1., x) if x else 0.
    return point(ports, a.t, sign_of)


REL = {"==": operator.eq, "~=": operator.ne, ">": operator.gt, ">=": operator.ge,
       "<": operator.lt, "<=": operator.le}


@block("CompareToConstant", dict(relop="<=", const="3.0", OutDataTypeStr=B),
       "relop", "const", "OutDataTypeStr")
def compare(p, ports, n, pin):
    a, = ports
    to = p["OutDataTypeStr"]
    require(a.t in FLOAT and to in (B, "uint8"))
    k = param(p["const"], a.t)
    rel = REL[p["relop"]]
    return point(ports, to, lambda row, i, w: int(rel(row[0], k)))


@block("RelationalOperator", dict(Operator="<=", InputSameDT="off", OutDataTypeStr=B, RndMeth="Simplest"),
       "Operator", "OutDataTypeStr")
def relational(p, ports, n, pin):
    to = p["OutDataTypeStr"]
    require(to in (B, "fixdt(0,8,0)") and len(ports) == 2 and all(t in FLOAT for t in types(ports)))
    rel = REL[p["Operator"]]
    return point(ports, B if to == B else "uint8", lambda row, i, w: int(rel(*row)))


@block("LogicalOperator", dict(Operator="AND", Inputs="2", OutDataTypeStr=B, AllPortsSameDT="off"), "Operator")
def logical(p, ports, n, pin):
    require(len(ports) == 2 and all(t in (B, "uint8") for t in types(ports)))
    fn = {"AND": operator.and_, "OR": operator.or_, "XOR": operator.xor}[p["Operator"]]
    return point(ports, B, lambda row, i, w: int(fn(*row)))


@block("Switch", dict(Criteria="u2 > Threshold", Threshold="0", **MULTI),
       "Criteria", "Threshold", "OutDataTypeStr")
def switch(p, ports, n, pin):
    a, c, b = ports
    to = float_out(p, [a.t, b.t])
    criterion = p["Criteria"]
    require(c.t in FLOAT or (c.t == B and criterion == "u2 ~= 0"))
    compare = {"u2 > Threshold": operator.gt, "u2 >= Threshold": operator.ge,
               "u2 ~= 0": operator.ne}[criterion]
    literals(p["Threshold"])
    k = 0 if criterion == "u2 ~= 0" else param(p["Threshold"], c.t)

    def select(row, i, w):
        j = 0 if compare(row[1], k) else 2
        return cast(real(row[j], ports[j].t), to, p)
    return point(ports, to, select)


@block("MultiportSwitch", dict(DataPortOrder="One-based contiguous", Inputs="3",
                               DataPortForDefault="Last data port", DiagnosticForDefault="Error", **MULTI),
       "DataPortOrder", "Inputs", "DataPortForDefault", "DiagnosticForDefault")
def multiport(p, ports, n, pin):
    require(p["Inputs"] in ("3", "4"))
    count = int(p["Inputs"])
    extra = {"Additional data port": 1, "Last data port": 0}[p["DataPortForDefault"]]
    base = {"One-based contiguous": 1, "Zero-based contiguous": 0}[p["DataPortOrder"]]
    require(len(ports) == 1+count+extra and p["DiagnosticForDefault"] in ("None", "Error"))
    require(len(ports[0].lanes) == 1 and all(t in FLOAT for t in types(ports)))
    require(len(set(types(ports[1:]))) == 1)

    def select(row, i, w):
        require(math.isfinite(row[0]) and -(2**31) <= row[0] < 2**31)
        j = int(row[0])-base
        if not 0 <= j < count:
            require(p["DiagnosticForDefault"] == "None")
            return row[-1]
        return row[1+j]
    return point(ports, ports[1].t, select)


@block("Saturation", dict(UpperLimit="0.5", LowerLimit="-0.5", OutDataTypeStr=SAME, RndMeth="Floor"),
       "LowerLimit", "UpperLimit")
def saturate(p, ports, n, pin):
    a, = ports
    lo, hi = (param(p[k], a.t) for k in ("LowerLimit", "UpperLimit"))
    require(lo < hi)
    return point(ports, a.t, lambda row, i, w: lo if row[0] <= lo else hi if row[0] >= hi else row[0])


@block("DeadZone", dict(UpperValue="0.5", LowerValue="-0.5", SaturateOnIntegerOverflow="on"),
       "LowerValue", "UpperValue")
def deadzone(p, ports, n, pin):
    a, = ports
    lo, hi = (param(p[k], a.t) for k in ("LowerValue", "UpperValue"))
    require(lo < hi)

    def shift(row, i, w):
        x, = row
        if math.isnan(x):
            return x
        return 0. if lo <= x <= hi else floating(x-(hi if x > hi else lo), a.t)
    return point(ports, a.t, shift)


@block("UnitDelay", dict(InitialCondition="0", InputProcessing=SAMPLE, SampleTime="-1"), "InitialCondition")
def history(p, ports, n, pin):
    a, = ports
    length = int(p.get("DelayLength", "1"))
    require(1 <= length <= 8 or length == 11)
    require(a.t in FLOAT or (a.t == B and p["InitialCondition"] == "0"))
    init = literals(p["InitialCondition"], len(a.lanes))
    out = []
    for v, lane in zip(init, a.lanes):
        v = 0 if a.t == B else floating(v, a.t)
        require(math.isfinite(v))
        out.append(([v]*length + lane)[:n])
    return Port(a.t, out)


@block("Delay", dict(DelayLengthSource="Dialog", DelayLength="2", InitialConditionSource="Dialog",
                     InitialCondition="0", ExternalReset="None", ShowEnablePort="off",
                     InputProcessing=SAMPLE, SampleTime="-1"), "DelayLength", "InitialCondition")
def delay(p, ports, n, pin):
    require(p["DelayLength"] in ("1", "2", "3", "4", "5", "7", "8", "11"))
    literals(p["InitialCondition"])
    return history(p, ports, n, pin)


@block("Memory", dict(InitialCondition="0", InheritSampleTime="off"), "InitialCondition", "InheritSampleTime")
def memory(p, ports, n, pin):
    require(p["InheritSampleTime"] in ("on", "off") and ports[0].t in FLOAT)
    return history(p, ports, n, pin)


@block("Mux", dict(Inputs="2"), "Inputs")
def mux(p, ports, n, pin):
    require(2 <= len(ports) <= 8 and p["Inputs"] == str(len(ports)))
    require(ports[0].t in FLOAT and len(set(types(ports))) == 1)
    return Port(ports[0].t, [lane for a in ports for lane in a.lanes])


@block("Demux", dict(Outputs="2"), "Outputs")
def demux(p, ports, n, pin):
    a, = ports
    require(a.t in FLOAT and len(a.lanes) >= 2 and p["Outputs"] == str(len(a.lanes)))
    return [Port(a.t, [lane]) for lane in a.lanes]


@block("Selector", dict(NumberOfDimensions="1", IndexMode="One-based", InputPortWidth="3",
                        IndexOptions="Index vector (dialog)", Indices="[1 3]", OutputSizes="1"),
       "InputPortWidth", "Indices", "IndexMode")
def selector(p, ports, n, pin):
    a, = ports
    require(a.t in FLOAT and p["InputPortWidth"] == str(len(a.lanes)))
    base = {"One-based": 1, "Zero-based": 0}[p["IndexMode"]]
    text = p["Indices"].strip()
    require(re.fullmatch(r"\[\s*\d+(?:(?:\s*,\s*|\s+)\d+)*\s*\]|\d+", text))
    ids = [int(x)-base for x in re.findall(r"\d+", text)]
    require(all(0 <= j < len(a.lanes) for j in ids))
    return Port(a.t, [a.lanes[j] for j in ids])


@block("SignalSpecification", dict(OutDataTypeStr="Inherit: auto", Dimensions="-1", SampleTime="-1"),
       "OutDataTypeStr")
def specification(p, ports, n, pin):
    a, = ports
    require(a.t == p["OutDataTypeStr"] and a.t in FLOAT)
    return a


def long_word(t, width, stored):
    """int64 and uint64 into single at a Data Type Conversion. Native: LONG64 0, 5, 10 and the like, Windows: fraction 0 and 4, width 1 to 3, rounded once. Everything else is refused with its reason."""
    s, w, f = grid(t)
    if w != 64 or f not in (0, 4) or stored or width > 3:
        import fxfloatsim
        raise G.GraphError("UNSUPPORTED", "design", fxfloatsim.LONG_TO_SINGLE % t)


def long_into_single(t, to):
    """at the blocks that were not compared with Simulink on such words"""
    if to == S and t not in FLOAT and t != B and grid(t)[1] - grid(t)[0] > 53:
        import fxfloatsim
        raise G.GraphError("UNSUPPORTED", "design", fxfloatsim.LONG_TO_SINGLE % t)


@block("DataTypeConversion", dict(CAST, OutDataTypeStr=BACK, ConvertRealWorld=RW),
       "OutDataTypeStr", "ConvertRealWorld")
def convert(p, ports, n, pin):
    a, = ports
    to = p["OutDataTypeStr"]
    if to == BACK:
        to = pin or D
    require(p["ConvertRealWorld"] in (RW, SI))
    stored = p["ConvertRealWorld"] == SI
    if a.t not in FLOAT:
        require(to in FLOAT)
        s, w, f = grid(a.t)
        if to == S and w - s > 53:
            long_word(a.t, len(a.lanes), stored)
    elif to not in FLOAT:
        require(grid(to)[1] in (8, 12, 16))

    def sample(row, i, width):
        v = real(row[0], a.t, stored)
        return cast(v, to, p, stored, a.t if a.t in FLOAT else None)
    return point(ports, to, sample)


def root(x, t):
    if not x or not math.isfinite(x):
        return x
    a, b = x.as_integer_ratio()
    k = (a.bit_length()-b.bit_length())//2 - (52 if t == D else 23)
    a, b = a << max(-2*k, 0), b << max(2*k, 0)
    z = math.isqrt(a//b)
    delta = 4*a-b*(2*z+1)**2
    return math.ldexp(z+int(delta > 0 or delta == 0 and z & 1), k)


@block("RoundingFunction", dict(Operator="floor"), "Operator")
@block("Math", dict(Operator="exp", **MATH), "Operator")
@block("Sqrt", dict(Operator="sqrt", **MATH), "Operator")
def elementary(p, ports, n, pin):
    a, = ports
    t, k = a.t, p["Operator"]
    require(t in FLOAT)

    def sample(row, i, width):
        v, = row
        if k == "sqrt":
            require(v >= 0)
            return root(v, t) if v else 0.
        if k == "signedSqrt":
            return math.copysign(root(abs(v), t), v) if v else 0.
        if k in ("square", "magnitude^2"):
            return binary(v, v, "*", t)
        if k == "reciprocal":
            require(v != 0)
            return binary(1., v, "/", t)
        mode = {"ceil": "Ceiling", "floor": "Floor", "round": "Round", "fix": "Zero"}[k]
        if not math.isfinite(v):
            return v
        return math.copysign(float(abs(integer(Fraction(v), mode))), v)
    return point(ports, t, sample)


def construction_fields(op):
    """Allow redundant recorder fields only at their measured values."""
    p = {}
    if op not in ("Memory", "CompareToConstant", "Constant", "UnitDelay", "Delay", "SignalSpecification"):
        p["SampleTime"] = "-1"
    if op in ("Gain", "Sum", "Product", "MinMax", "Abs", "Switch", "MultiportSwitch", "Saturation",
              "DataTypeConversion", "Constant", "Math", "Sqrt"):
        p.update(OutMin="[]", OutMax="[]", LockScale="off")
    if op in ("Signum", "Abs", "MinMax", "RelationalOperator", "CompareToConstant", "Switch", "Saturation", "DeadZone"):
        p["ZeroCross"] = "off"
    if op in ("UnitDelay", "Delay", "Memory"):
        p.update(StateSignalObject="", StateName="", StateMustResolveToSignalObject="off",
                 StateStorageClass="Auto", CodeGenStateStorageTypeQualifier="")
    if op in ("Saturation", "DeadZone"):
        p["LinearizeAsGain"] = "on"
    if op == "Saturation":
        p["OutputSaturationStatus"] = "off"
    if op in ("Sum", "MinMax", "Product"):
        p.update(CollapseMode="All dimensions", CollapseDim="1")
    if op in ("Sum", "LogicalOperator"):
        p["IconShape"] = "round" if op == "Sum" else "rectangular"
    if op == "Gain":
        p.update(ParamMin="[]", ParamMax="[]")
    if op in ("MultiportSwitch", "Switch"):
        p["AllowDiffInputSizes"] = "off"
    if op == "MultiportSwitch":
        p["DataPortIndices"] = "{1,2,3}"
    if op == "Delay":
        p.update(DelayLengthUpperLimit="100", DiagnosticForDelayLength="None", UseCircularBuffer="off",
                 RemoveDelayLengthCheckInGeneratedCode="off", PreventDirectFeedthrough="off")
    if op == "Memory":
        p.update(LinearizeMemory="off", LinearizeAsDelay="off", LinearizeAsUnitDelay="off")
    if op in ("Math", "Sqrt"):
        p["OutputSignalType"] = "auto"
    if op == "Sqrt":
        p.update(SqrtAlgorithmType="Exact", RsqrtAlgorithmType="Exact", AlgorithmType="Exact",
                 Iterations="3", IntermediateResultsDataTypeStr="Inherit: Inherit from input")
    if op in ("Mux", "Demux"):
        p["DisplayOption"] = "bar"
    if op == "SignalSpecification":
        p.update(Complexity="auto", SamplingMode="auto", DimensionsMode="auto", Unit="inherit",
                 OutMin="[]", OutMax="[]", VarSizeSig="Inherit", BusOutputAsStruct="off")
    return p
