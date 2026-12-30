"""Ideal models: scalar graphs in double at one ordinary period, after every earlier route has refused.

One rounding per operation and block. What this route adds: Discrete Derivative, long FIR filters, the library setting of
the Biquad Filter, long delays, any recorded period, a written `double` where the rule gives double anyway, coefficients
written as arithmetic. A loop needs one written type; a value outside the finite numbers is refused.

Admission is counted, not listed by hand: `tags` names the mechanisms and the notations of a graph, ideal_domain.json
holds those that at least three recorded, equal designs contain (see docs/en/IDEAL.md).
"""
from collections import deque
from graphlib import CycleError, TopologicalSorter
import json
import math
from pathlib import Path
import re

import fxclock
import fxfloat as F
import fxgraph_lib as G
import fxnum
import fxsrcwave
import fxstate
from fxstate_defaults import DF, TF, BQ, RATE, DTI, FE, BE, TR, LIB, AUTO, SAME, SAMPLE

D, S, B = "double", "single", "boolean"
FIRST = "Inherit: Same as first input"
AUTO_PORT = "Inherit: auto"
POINT = "Linear point-slope"
DECIDES = ("RelationalOperator", "CompareToConstant", "CompareToZero", "LogicalOperator")
CONST = "Inherit: Inherit from 'Constant value'"
FLOATING = (AUTO, D)
ROUNDING = ("Ceiling", "Convergent", "Floor", "Nearest", "Round", "Simplest", "Zero")
RELATIONS = {"==": lambda a, b: a == b, "~=": lambda a, b: a != b, "<": lambda a, b: a < b,
             "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}
LOGIC = {"AND": all, "OR": any, "NAND": lambda v: not all(v), "NOR": lambda v: not any(v),
         "XOR": lambda v: sum(v) % 2 == 1, "NOT": lambda v: not v[0]}
QUIET = {"OutMin": "[]", "OutMax": "[]", "LockScale": "off"}   # inactive on a finite double
UNTIMED = ("Bias", "CompareToConstant", "CompareToZero", "DiscreteDerivative", RATE, BQ)   # no such dialog field
LONGEST = 1000      # samples of one Delay
TAPS = 64           # coefficients of one filter
TICKS = 3000        # samples of one request
ANGLE = 823549.0    # 2^19 pi / 2, the end of the medium argument reduction
MENDED = ("Bias", "Trigonometry", "DiscreteDerivative")
DOMAIN = Path(__file__).with_name("ideal_domain.json")


class Decline(Exception):
    """Outside this route: the earlier refusal stands."""


def need(condition, why=""):
    if not condition:
        raise Decline(why)


def number(text):
    need(isinstance(text, str) and len(text) <= 200)
    v = fxnum.canonical(text, "scalar")
    need(not isinstance(v, fxnum.NumError), "number")
    x = float(v)
    need(math.isfinite(x), "number")
    return x


_ONES = re.compile(r"ones\(\s*1\s*,\s*([1-9][0-9]{0,2})\s*\)")


def vector(text):
    """A row of coefficients. A scalar, arithmetic inside or behind the brackets, or ones(1,n)."""
    need(isinstance(text, str) and len(text) <= 4000)
    text = _ONES.sub(lambda m: "[" + " ".join(["1"] * int(m[1])) + "]", text)
    v = fxnum.canonical(text, "vector")
    need(not isinstance(v, fxnum.NumError), "vector")
    v = str(v).strip()
    row = [float(x) for x in v.strip("[]").replace(",", " ").split()]
    need(1 <= len(row) <= TAPS and all(map(math.isfinite, row)), "vector")
    return row


def written(row):
    return "[" + " ".join(map(repr, row)) + "]"


def columns(text):
    """A bracketed matrix as the reshape form the established table reader takes: the same values by columns."""
    if not text.strip().startswith("["):
        return text
    need(re.fullmatch(r"\s*\[[^\[\]]*\]\s*", text), "Table")
    rows = [vector("[" + r + "]") for r in text.strip()[1:-1].split(";")]
    need(len(rows) >= 2 and len({len(r) for r in rows}) == 1, "Table")
    return "reshape([%s],[%d %d])" % (" ".join(repr(r[j]) for j in range(len(rows[0])) for r in rows), len(rows), len(rows[0]))


_CLOCK = re.compile(r"\s*([0-9.]+(?:[eE][+-]?[0-9]+)?)\s*(?:/\s*([0-9.]+(?:[eE][+-]?[0-9]+)?)\s*)?")


def period(text):
    m = _CLOCK.fullmatch(text) if isinstance(text, str) else None
    need(m, "period")
    try:
        t = float(m[1]) / float(m[2]) if m[2] else float(m[1])
    except (ValueError, ZeroDivisionError):
        raise Decline("period")
    need(t == 1 or 1e-6 <= t <= .25, "period")
    return t


# ---------------------------------------------------------------- blocks without memory
# KINDS[type](block, input types, period) -> (output type, function of the input values)

def signs(b, default, ports, allowed):
    ops = b.get("Inputs", default).replace("|", "").replace(" ", "")
    if ops.isdigit():
        need(len(ops) == 1)
        ops = allowed[0] * int(ops)
    need(ops and set(ops) <= set(allowed) and len(ops) == ports, "Inputs")
    return ops


def gain(b, ts, T):
    # A single operand meets the coefficient in single, then the product is formed in double.
    k = number(b.get("Gain", "1"))
    if ts[0] == S:
        need(b.get("OutDataTypeStr") == D and b.get("ParamDataTypeStr", AUTO) == AUTO)
        k = F.to_single(k)
        need(math.isfinite(k))
    return D, lambda x: x * k


def add(b, ts, T):
    ops = signs(b, "++", len(ts), "+-")
    need(2 <= len(ops) <= 8)
    first = ops.find("+")
    rest = [(j, o == "+") for j, o in enumerate(ops) if j != first]

    def run(*xs):
        a = xs[first] if first >= 0 else 0.
        for j, plus in rest:
            a = a + xs[j] if plus else a - xs[j]
        return a
    return D, run


def product(b, ts, T):
    ops = signs(b, "**", len(ts), "*/")
    need(2 <= len(ops) <= 4 and ops[0] == "*" and ops.count("/") <= 1)

    def run(*xs):
        a = xs[0]
        for o, x in zip(ops[1:], xs[1:]):
            need(o == "*" or x != 0, "division by zero")
            a = a * x if o == "*" else a / x
        return a
    return D, run


def root(b, ts, T):
    op = b.get("Operator", "sqrt")
    need(op in ("sqrt", "signedSqrt"))
    if op == "signedSqrt":
        return D, lambda x: math.copysign(math.sqrt(abs(x)), x) if x else 0.

    def run(x):
        need(x > 0 or x == 0 and math.copysign(1, x) > 0, "root of a negative number")
        return math.sqrt(x)
    return D, run


def power(b, ts, T):
    op = b.get("Operator", "exp")
    need(op in ("square", "magnitude^2", "reciprocal"))
    if op != "reciprocal":
        return D, lambda x: x * x

    def run(x):
        need(x != 0, "division by zero")
        return 1. / x
    return D, run


def extreme(b, ts, T):
    need(b.get("Inputs", "1") == str(len(ts)) and 2 <= len(ts) <= 8)
    low = b.get("Function", "min") == "min"
    need(low or b.get("Function") == "max")

    def run(*xs):
        a = xs[0]
        for x in xs[1:]:
            if x == a or (x < a if low else x > a):   # the later of two equal values, visible on signed zeros
                a = x
        return a
    return D, run


def switch(b, ts, T):
    rule = b.get("Criteria", "u2 > Threshold")
    if ts[1] == B:
        need(rule == "u2 ~= 0", "Criteria")
        return D, lambda x, c, y: x if c else y
    need(rule in ("u2 >= Threshold", "u2 > Threshold", "u2 ~= 0"), "Criteria")
    limit = number(b.get("Threshold", "0"))
    if rule == "u2 ~= 0":
        return D, lambda x, c, y: x if c != 0 else y
    if rule == "u2 > Threshold":
        return D, lambda x, c, y: x if c > limit else y
    return D, lambda x, c, y: x if c >= limit else y


def clamp(b, ts, T):
    lo, hi = number(b.get("LowerLimit", "-0.5")), number(b.get("UpperLimit", "0.5"))
    need(lo <= hi)
    return D, lambda x: hi if x >= hi else lo if x <= lo else x   # (the upper limit is asked first: seen where both are zeros of unlike sign, 30 December 2026)


def dead(b, ts, T):
    lo, hi = number(b.get("LowerValue", "-0.5")), number(b.get("UpperValue", "0.5"))
    need(lo <= hi)
    return D, lambda x: x - lo if x < lo else x - hi if x > hi else 0.


def compare(b, ts, T):
    op = RELATIONS.get(b.get("Operator", "<="))
    need(op)
    return B, lambda x, y: int(op(x, y))


def constant_compare(b, ts, T):
    op = RELATIONS.get(b.get("relop", "<="))
    need(op)
    c = number(b.get("const", "3.0")) if b["type"] == "CompareToConstant" else 0.
    return B, lambda x: int(op(x, c))


def logic(b, ts, T):
    op = b.get("Operator", "AND")
    need(op in LOGIC and all(t == B for t in ts))
    need(len(ts) == 1 if op == "NOT" else 2 <= len(ts) <= 8 and b.get("Inputs", "2") == str(len(ts)))
    return B, lambda *xs: int(LOGIC[op](xs))


def convert(b, ts, T):
    need(b.get("OutDataTypeStr") == D and b.get("ConvertRealWorld", "Real World Value (RWV)") == "Real World Value (RWV)")
    return D, float


def table(b, ts, T):
    """The established explicit-grid point-slope table, one sample at a time."""
    import fxfloatsim
    need(b.get("InterpMethod", POINT) == POINT and b.get("ExtrapMethod", "Linear") in ("Clip", "Linear"))
    need(b.get("RndMeth", "Simplest") == "Simplest" and b.get("SaturateOnIntegerOverflow", "off") == "off")
    # a table entry of minus zero has its own first-cell rule
    need(not re.search(r"-\s*0*\.?0*(?![0-9.])", b["Table"]), "Table")
    p = {k: v for k, v in b.items() if k != "SampleTime"}
    kind = b["type"]
    if kind == "Lookup2D":
        p["Table"] = columns(p["Table"])

    def run(*xs):
        try:
            t, y = fxfloatsim._lookup(kind, p, ts, [[x] for x in xs], 1, "table", True)
        except F.FloatError as e:
            raise Decline(e.message)
        need(t == D)
        return y[0]
    return D, run


def offset(b, ts, T):
    c = number(b.get("Bias", "0.0"))
    # a zero Bias hands its input on, the sign of a zero included; an addition would turn -0 into +0
    return D, (lambda x: x + c) if c else (lambda x: x)


def trig(b, ts, T):
    op = b.get("Operator", "sin")
    need(op in ("sin", "cos") and b.get("ApproximationMethod", "None") == "None")
    # N1c uses the shared double kernel on Windows and Apple silicon.
    fn = fxsrcwave.fsin if op == "sin" else fxsrcwave.fcos

    def run(x):
        need(abs(x) < ANGLE, "angle")
        return fn(x)
    return D, run


def simple(fn):
    return lambda b, ts, T: (D, fn)


ROUND = {"RndMeth", "SaturateOnIntegerOverflow"}
# type: (constructor, input count or None, free fields, accepted output rules or None where the block has no such field)
KINDS = {
    "Gain": (gain, 1, {"Gain"}, FLOATING),
    "Sum": (add, None, {"Inputs"}, (*FLOATING, FIRST)),
    "Product": (product, None, {"Inputs"}, (*FLOATING, FIRST)),
    "Abs": (simple(abs), 1, set(), (*FLOATING, SAME)),
    "Sqrt": (root, 1, {"Operator"}, (*FLOATING, FIRST)),
    "Math": (power, 1, {"Operator"}, (*FLOATING, FIRST)),
    "UnaryMinus": (simple(lambda x: -x), 1, set(), None),
    "Signum": (simple(lambda x: math.copysign(1., x) if x else 0.), 1, set(), None),
    "MinMax": (extreme, None, {"Function", "Inputs"}, FLOATING),
    "Switch": (switch, 3, {"Criteria", "Threshold"}, FLOATING),
    "Saturation": (clamp, 1, {"UpperLimit", "LowerLimit"}, (SAME, D)),
    "DeadZone": (dead, 1, {"UpperValue", "LowerValue"}, None),
    "RelationalOperator": (compare, 2, {"Operator"}, (B,)),
    "CompareToConstant": (constant_compare, 1, {"relop", "const"}, (B,)),
    "CompareToZero": (constant_compare, 1, {"relop"}, (B,)),
    "LogicalOperator": (logic, None, {"Operator", "Inputs"}, (B,)),
    "DataTypeConversion": (convert, 1, {"ConvertRealWorld"}, (D,)),
    "Lookup1D": (table, 1, {"BreakpointsForDimension1", "Table", "InterpMethod", "ExtrapMethod"}, (FIRST, D)),
    "Lookup2D": (table, 2, {"BreakpointsForDimension1", "BreakpointsForDimension2", "Table", "InterpMethod",
                            "ExtrapMethod"}, (FIRST, D)),
    "Bias": (offset, 1, {"Bias"}, None),
    "Trigonometry": (trig, 1, {"Operator", "ApproximationMethod"}, None),
}
ACCUM = {"Sum": "AccumDataTypeStr", "Gain": "ParamDataTypeStr"}


# ---------------------------------------------------------------- blocks with memory
# STATES[type](block, name, period) -> object with step(x); a delaying one also has read() and write(x)

class Shift:
    causal = True

    def __init__(self, b, name, T):
        n = b.get("DelayLength", "2") if b["type"] == "Delay" else "1"
        need(n.isdigit() and 1 <= int(n) <= LONGEST, "DelayLength")
        self.line = deque([number(b.get("InitialCondition", "0"))] * int(n))

    def read(self):
        return self.line[0]

    def write(self, x):
        self.line.popleft()
        self.line.append(x)


class Integrator:
    """The Euler weight is K times T, the trapezoidal one K times half of T, each rounded once."""
    def __init__(self, b, name, T):
        method = b.get("IntegratorMethod", FE)
        need(method in (FE, BE, TR))
        self.causal = method == FE
        self.method = method
        k = number(b.get("gainval", "1.0"))
        self.w = k * (T / 2) if method == TR else k * T
        need(self.w > 0 and math.isfinite(self.w), "gainval")
        # (a half step taken last must give the same weight: no recording separates the two on ordinary numbers)
        need(method != TR or self.w == k * T / 2, "gainval")
        self.lo, self.hi = -math.inf, math.inf
        if b.get("LimitOutput", "off") == "on":
            self.lo, self.hi = number(b["LowerSaturationLimit"]), number(b["UpperSaturationLimit"])
            need(self.lo < self.hi)
        else:
            need(b.get("LimitOutput", "off") == "off")
            need(b.get("LowerSaturationLimit", "-inf") == "-inf" and b.get("UpperSaturationLimit", "inf") == "inf")
        self.s = number(b.get("InitialCondition", "0"))
        need(self.lo <= self.s <= self.hi)

    def limit(self, x):
        return self.lo if x < self.lo else self.hi if x > self.hi else x

    def read(self):
        return self.s

    def write(self, x):
        self.s = self.limit(self.s + self.w * x)

    def step(self, x):
        y = self.limit(self.s + self.w * x)
        self.s = y if self.method == BE else self.limit(y + self.w * x)
        return y


class Fir:
    causal = False

    def __init__(self, b, name, T):
        self.c = vector(b.get("Coefficients", "[0.5 0.5]"))
        need(2 <= len(self.c) <= TAPS)
        need(b.get("FilterStructure", "Direct form") == "Direct form" and number(b.get("InitialStates", "0")) == 0)
        self.x = deque([0.] * len(self.c), len(self.c))

    def step(self, x):
        self.x.appendleft(x)
        a = None
        for c, u in zip(self.c, self.x):
            a = c * u if a is None else a + c * u
        return a


class Derivative:
    """v = u * w with w = 1 / (T * (1 / K)), each operation rounded; the output is v less the previous v."""
    causal = False

    def __init__(self, b, name, T):
        k = number(b.get("gainval", "1.0"))
        need(k != 0 and math.isfinite(1. / k), "gainval")
        span = T * (1. / k)
        need(abs(span) >= 2.**-1022, "gainval")
        self.w = 1. / span
        need(2.**-1022 <= abs(self.w) < math.inf, "gainval")
        self.v = number(b.get("ICPrevScaledInput", "0.0"))

    def step(self, x):
        v = x * self.w
        need(math.isfinite(v), "a value that is not finite")
        y, self.v = v - self.v, v
        return y


class Kernel:
    """A recorded floating kernel of fxstate, one sample at a time."""
    causal = False
    rows = {DF: ("Numerator", "Denominator"), TF: ("Numerator", "Denominator"), RATE: (), BQ: ()}

    def __init__(self, b, name, T):
        k = b["type"]
        p = {**LIB[k], **{f: v for f, v in b.items() if f != "type"}}
        need(p.keys() <= LIB[k].keys() and p.get("ExternalReset", "None") == "None")
        for f in self.rows[k]:
            row = vector(p[f])
            need(len(row) <= 7)
            p[f] = written(row)
        if k == RATE:
            for f in ("RisingSlewLimit", "FallingSlewLimit", "InitialCondition"):
                p[f] = repr(number(p[f]))
        if k == BQ and p["InputProcessing"] != SAMPLE:
            # columns as channels: a scalar sample is one channel of one sample. Recorded with coefficients alone
            need(all(p[f].strip() == v for f, v in LIB[BQ].items() if f != "BiQuadCoeffs"))
            p["InputProcessing"] = SAMPLE
        if k == BQ and p["ScaleValues"].strip() == "1":
            p["ScaleValues"] = written([1.] * (p["BiQuadCoeffs"].count(";") + 2))   # no scaling at any section
        p["SampleTime"] = "-1"
        if "SampleTime" not in LIB[k]:
            del p["SampleTime"]
        run = fxstate.OPERATORS[k](fxstate.Dialog(k, name, p, D, T, False), 1)
        self.held = None
        self.out = run(fxstate.Arithmetic(float), {"x": self.feed()}, _Never())

    def feed(self):
        while True:
            yield self.held

    def step(self, x):
        self.held = x
        return next(self.out)


class _Never:
    """No reset at any tick."""
    def __iter__(self):
        while True:
            yield False


STATES = {
    "UnitDelay": (Shift, {"InitialCondition"}, None),
    "Delay": (Shift, {"InitialCondition", "DelayLength"}, None),
    DTI: (Integrator, {"IntegratorMethod", "gainval", "InitialCondition", "LimitOutput", "UpperSaturationLimit",
                       "LowerSaturationLimit"}, FLOATING),
    "DiscreteFir": (Fir, {"Coefficients", "InitialStates", "FilterStructure"}, (SAME,)),
    DF: (Kernel, {"Numerator", "Denominator", "FilterStructure"}, (AUTO,)),
    TF: (Kernel, {"Numerator", "Denominator"}, (AUTO,)),
    BQ: (Kernel, set(LIB[BQ]), None),
    RATE: (Kernel, {"RisingSlewLimit", "FallingSlewLimit", "InitialCondition"}, None),
    "DiscreteDerivative": (Derivative, {"gainval", "ICPrevScaledInput"}, FLOATING),
}


# ---------------------------------------------------------------- the graph

def dialog(name, b, free, outputs, T):
    """Every field is one the rule reads, a field without effect on finite doubles, or its library default."""
    from fxfloatsim import lib_defaults
    kind = b["type"]
    default = {**QUIET, **LIB.get(kind, {}), **lib_defaults(kind)}
    for k, v in b.items():
        need(isinstance(v, str) and v.isascii(), k)
        if k in ("type", *free):
            continue
        if k == "SampleTime":
            need(kind not in UNTIMED and (v == "-1" or period(v) == T), k)
        elif k == "OutDataTypeStr":
            need(outputs and v in outputs, k)
        elif k == "RndMeth":
            need(v in ROUNDING, k)
        elif k == "SaturateOnIntegerOverflow":
            need(v in ("on", "off"), k)
        elif k == ACCUM.get(kind):
            need(v in FLOATING, k)
        elif k == "ZeroCross":
            need(v in ("on", "off"), k)
        else:
            need(k in default and v == default[k], k)


def candidate(q):
    if not isinstance(q, dict) or not isinstance(q.get("design"), dict) or not isinstance(q.get("inputs"), dict):
        return False
    blocks = q["design"].get("blocks")
    if not isinstance(blocks, dict) or not 3 <= len(blocks) <= 400:
        return False
    if not any(isinstance(v, dict) and v.get("type") in (D, S) for v in q["inputs"].values()):
        return False
    return all(isinstance(b, dict) and isinstance(b.get("type"), str) and
               (b["type"] in KINDS or b["type"] in STATES or b["type"] in ("Inport", "Outport", "Constant"))
               for b in blocks.values())


def samples(v):
    need(isinstance(v, dict))
    t = v.get("type")
    if t == B:
        need(set(v) == {"type", "ints"} and all(type(x) is int and x in (0, 1) for x in v["ints"]))
        return B, v["ints"]
    need(t in (D, S))
    if "hex" in v:
        need(set(v) == {"type", "hex"} and all(isinstance(h, str) and re.fullmatch(
            "[0-9A-Fa-f]{%d}" % (16 if t == D else 8), h) for h in v["hex"]))
        xs = [F.from_hex(h, t) for h in v["hex"]]
    else:
        need(set(v) == {"type", "vals"} and all(type(x) in (int, float) for x in v["vals"]))
        xs = [float(x) if t == D else F.to_single(float(x)) for x in v["vals"]]
    need(all(map(math.isfinite, xs)), "samples")
    return t, xs


class Plan:
    def __init__(self, q, limit):
        need(set(q) <= {"design", "inputs", "hw", "nsteps", "engine", "detail", "outputs", "diagnostics", "cost"})
        need(q.get("engine", "auto") in ("auto", "python"))
        design = q["design"]
        need(set(design) <= {"blocks", "lines"} and isinstance(design.get("lines"), list))
        self.blocks = blocks = design["blocks"]
        need(all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", n) for n in blocks))
        hw = q.get("hw", {})
        need(isinstance(hw, dict) and set(hw) <= {"ProdHWDeviceType", "FixedStep"} and
             hw.get("ProdHWDeviceType", fxstate.HOST) == fxstate.HOST)
        self.ins = [n for n, b in blocks.items() if b["type"] == "Inport"]
        self.outs = [n for n, b in blocks.items() if b["type"] == "Outport"]
        need(self.ins and self.outs and set(q["inputs"]) == set(self.ins))
        clocks = {period(blocks[n].get("SampleTime", "1")) for n in self.ins if blocks[n].get("SampleTime") != "-1"}
        if hw.get("FixedStep", "auto") != "auto":
            clocks.add(period(hw["FixedStep"]))
        need(len(clocks) == 1 and all(blocks[n].get("SampleTime") != "-1" or 1. in clocks for n in self.ins), "clock")
        self.T, = clocks
        self.data = {n: samples(q["inputs"][n]) for n in self.ins}
        size = {len(v) for _, v in self.data.values()}
        need(len(size) == 1)
        self.n = q.get("nsteps", *size)
        need(type(self.n) is int and 1 <= self.n <= min(*size, TICKS))
        need(self.n * len(blocks) <= limit)
        self.wire(design["lines"])
        self.build()

    def wire(self, lines):
        blocks = self.blocks
        ports = {n: {} for n in blocks}
        for ln in lines:
            need(isinstance(ln, dict) and set(ln) <= {"src", "dst", "sport", "dport"})
            a, b, j = ln.get("src"), ln.get("dst"), ln.get("dport", 1)
            need(a in blocks and b in blocks and ln.get("sport", 1) == 1 and type(j) is int and j not in ports[b])
            need(blocks[a]["type"] != "Outport" and blocks[b]["type"] not in ("Inport", "Constant"))
            ports[b][j] = a
        self.src = {n: [p[j + 1] for j in range(len(p))] for n, p in ports.items() if sorted(p) == list(range(1, len(p) + 1))}
        need(len(self.src) == len(blocks), "ports")

    def build(self):
        blocks, src = self.blocks, self.src
        known, states = KINDS, STATES
        self.types, self.fn, self.state, self.fixed = {}, {}, {}, {}
        for n, b in blocks.items():
            k = b["type"]
            if k in ("Inport", "Outport"):
                need(set(b) <= {"type", "SampleTime", "Port", "PortDimensions", "OutDataTypeStr"})
                t = self.data[n][0] if k == "Inport" else None
                need(b.get("OutDataTypeStr", AUTO_PORT) in (AUTO_PORT, t or D) and b.get("PortDimensions", "-1") in ("-1", "1"))
                need(len(src[n]) == (k == "Outport"))
                need(k == "Inport" or b.get("SampleTime", "-1") == "-1" or period(b["SampleTime"]) == self.T)
            elif k == "Constant":
                dialog(n, b, {"Value"}, (CONST, D), self.T)
                need(not src[n] and b.get("SampleTime", "-1") == "-1")
                self.fixed[n] = number(b.get("Value", "1"))
            elif k in states:
                make, free, outputs = states[k]
                dialog(n, b, free, outputs, self.T)
                need(len(src[n]) == 1)
                self.state[n] = make(b, n, self.T)
            else:
                _, count, free, outputs = known[k]
                need(count in (None, len(src[n])), "ports")
                dialog(n, b, free, outputs, self.T)
        G.ordered_ports(blocks, "Inport")
        G.ordered_ports(blocks, "Outport")
        self.cuts = [n for n, s in self.state.items() if s.causal]
        self.typed_loops(known)
        self.looped = self.circles()
        for n in self.cuts:
            self.types[n] = self.held(n)
        try:
            order = list(TopologicalSorter({n: () if n in self.cuts else src[n] for n in blocks}).static_order())
        except CycleError:
            raise Decline("algebraic loop")
        for n in order:
            k = blocks[n]["type"]
            ts = [self.types[a] for a in src[n]] if n not in self.cuts else ()
            if k == "Inport":
                self.types[n] = self.data[n][0]
            elif n in self.cuts:
                pass
            elif k in ("Constant", *states):
                need(all(t == D for t in ts), "types")
                self.types[n] = D
            elif k == "Outport":
                need(blocks[n].get("OutDataTypeStr", AUTO_PORT) in (AUTO_PORT, ts[0]))
                self.types[n] = ts[0]
            else:
                allowed = {"Gain": (D, S), "DataTypeConversion": (D, S, B), "LogicalOperator": (B,)}.get(k, (D,))
                need(all(t in allowed or k == "Switch" and j == 1 and t == B for j, t in enumerate(ts)), "types")
                self.types[n], self.fn[n] = known[k][0](blocks[n], ts, self.T)
        for n in self.cuts:
            need(self.types[src[n][0]] == self.types[n], "types")
            if self.types[n] == B:
                need(blocks[n]["type"] == "UnitDelay" and self.state[n].read() in (0, 1), "types")
                self.state[n].write(int(self.state[n].read()))
        self.order = [n for n in order if n not in self.cuts and blocks[n]["type"] not in ("Inport", "Constant")]
        # an output that no input reaches has the constant sample time or a clock of its own
        reach, todo = set(), list(self.ins)
        to = {n: [] for n in blocks}
        for n, ss in src.items():
            for a in ss:
                to[a].append(n)
        while todo:
            a = todo.pop()
            if a not in reach:
                reach.add(a)
                todo += to[a]
        need(all(n in reach for n in self.outs), "constant output")

    @staticmethod
    def defaults(kind):
        from fxfloatsim import lib_defaults
        return lib_defaults(kind)

    def circles(self):
        """The delaying blocks that stand in a loop."""
        found = set()
        for n in self.cuts:
            seen, todo = set(), [self.src[n][0]]
            while todo:
                a = todo.pop()
                if a not in seen:
                    seen.add(a)
                    todo += self.src[a]
            if n in seen:
                found.add(n)
        return found

    def held(self, n):
        """A delay holds a decision when a decision or a Boolean Inport feeds it through nothing but delays."""
        seen = set()
        while self.blocks[n]["type"] in ("UnitDelay", "Delay"):
            need(n not in seen, "a loop of delays")
            seen.add(n)
            n, = self.src[n]
        k = self.blocks[n]["type"]
        return B if k in DECIDES or k == "Inport" and self.data[n][0] == B else D

    def typed_loops(self, known):
        """The type of a loop must be written at one of its blocks; a decision passes no numeric type on."""
        blocks = self.blocks

        def passes(n):
            b = blocks[n]
            if b.get("OutDataTypeStr") == D and b["type"] != "Outport":
                return ()
            if b["type"] in DECIDES:
                return ()
            return self.src[n][::2] if b["type"] == "Switch" else self.src[n]
        try:
            list(TopologicalSorter({n: passes(n) for n in blocks}).static_order())
        except CycleError:
            raise Decline("a loop without a written type")

    def run(self):
        v = dict(self.fixed)
        self.trace = trace = {n: [] for n in self.blocks}
        src, blocks = self.src, self.blocks
        steps = []
        for n in self.order:
            if blocks[n]["type"] == "Outport":
                continue
            steps.append((n, self.state[n].step if n in self.state else self.fn[n], src[n]))
        for tick in range(self.n):
            for n in self.ins:
                v[n] = self.data[n][1][tick]
            for n in self.cuts:
                v[n] = self.state[n].read()
            for n, fn, a in steps:
                v[n] = y = fn(*[v[x] for x in a])
                if not -math.inf < y < math.inf:
                    raise Decline("a value that is not finite")
            for n, xs in trace.items():
                xs.append(v[src[n][0]] if blocks[n]["type"] == "Outport" else v[n])
            for n in self.cuts:
                self.state[n].write(v[src[n][0]])
                need(math.isfinite(self.state[n].read()), "a value that is not finite")
        return trace


def spelled(text):
    """How a number is written."""
    text = text.strip()
    if re.fullmatch(r"[+-]?[0-9]*\.?[0-9]*", text):
        return "decimal"
    if re.fullmatch(r"[+-]?[0-9]*\.?[0-9]*[eE][+-]?[0-9]+", text):
        return "exponent"
    return "quotient" if re.fullmatch(r"[+-]?[0-9.]+/[0-9.]+", text) else "expression"


def layout(text):
    """How a row of coefficients is written."""
    text = text.strip()
    if text.startswith("ones"):
        return "ones"
    if not text.endswith("]") or not text.startswith("["):
        return "scalar" if "[" not in text else "scaled row"
    parts = [w for w in re.split(r"[\s,;]+", text[1:-1]) if w]
    return "row" if all(spelled(w) in ("decimal", "exponent") for w in parts) else "row of quotients"


def size(n, ends):
    return next(("up to %d" % e for e in ends if n <= e), "more")


NUMBERS = {"Gain": ("Gain",), "Bias": ("Bias",), "Constant": ("Value",), "DiscreteDerivative": ("gainval",), DTI: ("gainval",),
           "Saturation": ("UpperLimit", "LowerLimit"), "DeadZone": ("UpperValue", "LowerValue"),
           "CompareToConstant": ("const",), "Switch": ("Threshold",), RATE: ("RisingSlewLimit", "FallingSlewLimit"),
           "UnitDelay": ("InitialCondition",), "Delay": ("InitialCondition",)}
ROWS = {"DiscreteFir": ("Coefficients",), DF: ("Numerator", "Denominator"), TF: ("Numerator", "Denominator")}
MODES = {"Sqrt": ("Operator", "sqrt"), "Math": ("Operator", "exp"), "MinMax": ("Function", "min"),
         "RelationalOperator": ("Operator", "<="), "CompareToConstant": ("relop", "<="), "CompareToZero": ("relop", "<="),
         "LogicalOperator": ("Operator", "AND"), "Lookup1D": ("ExtrapMethod", "Linear"), "Lookup2D": ("ExtrapMethod", "Linear"),
         DF: ("FilterStructure", "Direct form II"), "Trigonometry": ("Operator", "sin")}


def tags(plan):
    """(mechanisms, other axes) of a graph. A mechanism is a block in a mode with arithmetic of its own; the other axes
    are notations, sizes, the period and written types, which act the same way on every mechanism."""
    mechanism, axis = set(), set()
    T = plan.T
    axis.add("period " + ("1" if T == 1 else "1e%d" % math.floor(math.log10(T) + 1e-9)))
    for n, b in plan.blocks.items():
        k, src = b["type"], plan.src[n]
        ts = [plan.types[a] for a in src]
        mode = ""
        if k in MODES:
            mode = b.get(*MODES[k])
        elif k in ("Inport", "Outport", "UnitDelay"):
            mode = plan.types[n]
        elif k in ("Gain", "DataTypeConversion"):
            mode = "from " + ts[0]
        elif k == "Sum":
            ops = signs(b, "++", len(src), "+-")
            mode = "+ first" if ops[0] == "+" else "+ later" if "+" in ops else "no +"
        elif k == "Product":
            mode = "/" if "/" in b.get("Inputs", "**") else "*"
        elif k == "Switch":
            mode = b.get("Criteria", "u2 > Threshold") + (" on boolean" if ts[1] == B else "")
        elif k == DTI:
            mode = b.get("IntegratorMethod", FE)[13:] + (", limited" if b.get("LimitOutput") == "on" else "")
        elif k == "DiscreteFir":
            mode = "over 7 taps" if len(vector(b.get("Coefficients", "[0.5 0.5]"))) > 7 else "2 to 7 taps"
        elif k == BQ:
            mode = b.get("InputProcessing", LIB[BQ]["InputProcessing"])
        elif k == "Bias":
            mode = "nonzero" if number(b.get("Bias", "0.0")) else "zero"
        elif k == "DiscreteDerivative":
            mode = "initial value" if number(b.get("ICPrevScaledInput", "0.0")) else "from zero"
        mechanism.add((k + " " + mode).strip())
        if n in plan.looped:
            mechanism.add("loop through " + k)
        if k in ("Sum", "Product", "MinMax", "LogicalOperator"):
            axis.add("%s of %d" % (k, len(src)))
        if k == "DiscreteFir":
            axis.add("taps " + size(len(vector(b.get("Coefficients", "[0.5 0.5]"))), (7, 16, 32, 64)))
        if k == "Delay":
            axis.add("delay " + size(int(b.get("DelayLength", "2")), (3, 8, 16, 33)))
        if k == BQ:
            axis.add("sections %d" % (b.get("BiQuadCoeffs", "").count(";") + 1))
        if k in (DF, TF):
            axis.add("order %d" % (len(vector(b.get("Denominator", "[1 0.5]"))) - 1))
        axis.update("number as " + spelled(b[f]) for f in NUMBERS.get(k, ()) if f in b)
        axis.update("coefficients as " + layout(b[f]) for f in ROWS.get(k, ()) if f in b)
        if k in ("Inport", "Outport"):
            text = b.get("SampleTime", "-1")
            axis.update(["period as " + spelled(text)] if text != "-1" else [])
        elif b.get("SampleTime", "-1") != "-1":
            axis.add("period written inside")
        default = {**QUIET, **LIB.get(k, {}), **plan.defaults(k)}
        rule = b.get("OutDataTypeStr", D)
        if "OutDataTypeStr" in b and k not in ("Inport", "Outport") and rule != default.get("OutDataTypeStr"):
            axis.add(("double written on " if rule == D else rule + " on ") + k)
        axis.update("double written as " + f for f in ACCUM.values() if b.get(f) == D)
        axis.update("%s=%s" % (f, b[f]) for f in ("RndMeth", "SaturateOnIntegerOverflow", "ZeroCross")
                    if f in b and b[f] != default.get(f))
    return mechanism, axis


def admitted(plan):
    global _domain
    if _domain is None:
        _domain = json.loads(DOMAIN.read_text(encoding="ascii"))
    mechanism, axis = tags(plan)
    return not [m for m in mechanism if m not in _domain["mechanisms"]] and not [a for a in axis if a not in _domain["axes"]]


_domain = None


def solve(q, limit):
    """(plan, reply), or None where the graph is not one of these."""
    try:
        if not candidate(q):
            return None
        plan = Plan(q, limit)
        if not admitted(plan):
            return None
        plan.run()
    except (Decline, ValueError, KeyError, TypeError, IndexError, OverflowError, G.GraphError):
        return None
    outputs = {}
    times = fxclock.stamps(plan.T, plan.n)
    for n in plan.outs:
        t, xs = plan.types[n], plan.trace[n]
        outputs[n] = dict(type=B, bool=xs, t=times) if t == B else dict(type=t, vals=xs, hex=[F.bits(x, t) for x in xs], t=times)
    device = {"ProdHWDeviceType": fxstate.HOST}
    return plan, dict(status="ok", compiled_types=dict(sorted(plan.types.items())), outputs=outputs, hw=device,
                      parameter_quantization={}, metrics=dict(engine="python-float", nsteps=plan.n, nblocks=len(plan.blocks)),
                      note="ideal double graph: values in vals, exact IEEE bit patterns in hex", export=dict(SCRIPT))


SCRIPT = dict(possible=True, next_step="Run fxexport with a valid name and a fresh out for a checked script")


def mended(q):
    """Blocks of the corrected rules. A script is offered for them also where an earlier route has the answer."""
    blocks = q["design"]["blocks"] if isinstance(q.get("design"), dict) else None
    return isinstance(blocks, dict) and any(isinstance(b, dict) and b.get("type") in MENDED for b in blocks.values())


def scripted(q, limit, reply):
    """The plan, when it gives exactly the outputs of an earlier route's reply."""
    own = solve(q, limit) if mended(q) else None
    if own and {n: (v["type"], v.get("hex", v.get("bool"))) for n, v in own[1]["outputs"].items()} == {
            n: (v.get("type"), v.get("hex", v.get("bool"))) for n, v in reply["outputs"].items()}:
        return own[0]
