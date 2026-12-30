"""Forced-C plan for single-rate floating-point graphs: Inport, Outport, Constant, Data Type Conversion, Gain, Sum,
Product, Abs, Unary Minus, MinMax, Switch, Relational and Logical Operator, Saturation, Unit Delay, Delay, Discrete FIR
Filter and Discrete-Time Integrator, with double / single signals and fixed-point / boolean signals of at most 53 bits
(an Inport into a conversion to double: 64). The block types are those of the Python path's answer, which decides every
refusal; the C core computes every value (engine/fxgraph_core.c --float-plan). A design outside the set returns None
(the registered refusal stands)."""
import math
import platform
import re
import struct
import subprocess
import sys
from fractions import Fraction

import fxfloat as FF
import fxfloatsim as F
import fxgraph_lib as G

RND = {"Floor": 0, "Ceiling": 1, "Zero": 2, "Nearest": 3, "Round": 4, "Convergent": 5, "Simplest": 2}
OPS = ("Inport", "Outport", "Constant", "DataTypeConversion", "Gain", "Sum", "Product", "Abs", "UnaryMinus",
       "UnitDelay")
# one elementwise block by fxfloatsim._elem_form: the blocks with their own lowering here (the others take the general one)
ELEM_OPS = ("Sum", "Product", "Gain", "Saturation", "MinMax", "Switch", "RelationalOperator")
REL = ("==", "~=", "<", "<=", ">", ">=")
# blocks of the general floating-point path beside OPS, taken when the Python answer's types are given
MORE_OPS = ("MinMax", "Switch", "RelationalOperator", "LogicalOperator", "Saturation", "Delay", "DiscreteFir",
            "DiscreteIntegrator")
MORE_OPS += F.LOOKUPS   # on floating-point inputs
MORE_OPS += ("DirectLookupND",)   # with a double table
# hardware / solver settings that choose no value in a design the Python path has run on one rate
SOLVER_HW = {"ProdHWDeviceType", "FixedStep", "SolverMode", "ProdEqTarget", "ParameterOverflowMsg"}
# the words are those of Simulink on Windows, on whatever machine fxsim runs: the branches for a Mac are held shut by this one name (FX116, F09)
MAC = False


class _NoPlan(Exception):
    pass


def _fixed_ok(t):
    return isinstance(t, tuple) and t[1] <= 53 and abs(t[2]) <= 512


def _wide_ok(t):
    """a fixed-point Inport of 54..64 bits: carried as two words (its only reader is a conversion into double)"""
    return isinstance(t, tuple) and 54 <= t[1] <= 64 and abs(t[2]) <= 512


def _words(vs):
    """the values of an output, those of a vector element by element"""
    return [w for v in vs for w in (v if isinstance(v, tuple) else (v,))]


def _zero(t):
    return 0.0 if t in F.FLOATS else 0


def plan(req, design, ins, n, execute=True, reference=None, dcsum=None, elem=None, types=None, period=None):
    """(outputs, types) computed by the C core, or None outside the plan; execute False: only whether the design
    lowers to the plan (True / None), without running the C core (the backend selector's static test); dcsum: the
    compiled types of a double-Constant Sum (fxreceipts.dcsum_recorded on ASIC, dcsum_host on the host), which has
    its own type pass (fxfloatsim._dcsum); types: the compiled types of the Python answer. They are given only for a
    design that ran on one rate, so sample times, the stop time (already in n) and the solver settings choose no
    value; period: the period its floating-point integrators run at"""
    ran = types is not None
    if set(design) - ({"blocks", "lines", "port_types"} if ran else {"blocks", "lines"}) or \
            req.get("outputs", "outports") != "outports" or \
            any(k in req for k in ("diagnostics", "cost") + (() if ran else ("stop_time",))):
        return None
    blocks, lines = design["blocks"], design["lines"]
    # elem: (what fxfloatsim._elem_form gave, the compiled types of its answer)
    if any(b.get("type") not in OPS + (MORE_OPS if ran else ()) + (ELEM_OPS if elem else ()) for b in blocks.values()):
        return None
    for name, b in blocks.items():
        if (not ran and str(b.get("SampleTime", "-1")).strip() not in ("-1", "1")) or \
                ("PortDimensions" in b and not (ran and str(b["PortDimensions"]).strip() in ("1", "-1"))):
            return None
    hw = req.get("hw") or {}
    if set(hw) - (SOLVER_HW if ran else {"ProdHWDeviceType"}):
        return None
    try:
        types = dcsum or (elem[1] if elem else None) or types or F.simulate(design, {k: (t, [_zero(t)]) for k, (t, _v) in ins.items()}, 1,
                                    check_values=False)[1]
    except (F.FloatError, G.GraphError, ValueError, TypeError):
        return None
    if any(not (t in F.FLOATS or t == F.BOOL or _fixed_ok(t) or
                (_wide_ok(t) and blocks.get(x, {}).get("type") == "Inport")) for x, t in types.items()):
        return None
    if not execute:
        try:
            return _run(design, ins, n, types, False, dcsum is not None, elem is not None, period)
        except _NoPlan:
            return None
    # the Python path ran first (reference): its refusals (data-dependent ones included: NaN order, signalling NaN, a
    # parameter outside its type) stand for the C engine too, and the C core's words must equal its answer
    py_outs = reference or {}
    try:
        c_outs, c_types = _run(design, ins, n, types, True, dcsum is not None, elem is not None, period)
    except _NoPlan:
        return None
    for o, (t, vs) in py_outs.items():
        ct, cv = c_outs.get(o, (None, None))
        vs, cv = _words(vs), cv and _words(cv)
        same = ct == t and cv is not None and len(cv) == len(vs) and all(
            F.bits(a, t) == F.bits(b, t) if t in F.FLOATS else a == b for a, b in zip(vs, cv))
        if not same and t in F.FLOATS and ct == t and len(cv or ()) == len(vs) and \
                any(b.get("type") in F.LOOKUPS for b in blocks.values()) and \
                all(F.bits(a, t) == F.bits(b, t) or a != a and b != b for a, b in zip(vs, cv)):
            return None   # only NaN words differ: which of two NaN operands a lookup passes on is not settled
        if not same:
            raise F.FloatError("CORE_FAILED", "engine", "the C core's floating-point trace differs from the "
                               "reference at output %s" % o)
    return c_outs, types


def _run(design, ins, n, types, execute=True, dcsum=False, elem=False, period=None):
    blocks, lines = design["blocks"], design["lines"]
    src = {k: {} for k in blocks}
    for ln in lines:
        if int(ln.get("sport", 1)) != 1:
            raise _NoPlan()
        src[ln["dst"]][int(ln.get("dport", 1))] = ln["src"]
    slots = {}
    ops = []
    states = []
    vectors = {}   # {block: the slots of its elements}

    def slot(x):
        if x not in slots:
            slots[x] = len(slots)
        return slots[x]

    def tmp():
        k = "\x00t%d" % len(slots)
        return slot(k)

    def op(code, dst, *a):
        a = list(a) + [0] * (10 - len(a))
        ops.append([code, dst] + a)

    def to_work(s_, t, work):
        """slot s_ of type t as the float type work"""
        if t == work:
            return s_
        d = tmp()
        if t in F.FLOATS:
            op(2, d, s_, 0, 0, int(work == F.SINGLE), int(t == F.SINGLE))
        elif t == F.BOOL:
            op(2, d, s_, 2, 0, int(work == F.SINGLE))
        else:
            op(2, d, s_, 1, t[2], int(work == F.SINGLE))
        return d

    def finish(d_val, work, to, b, dst):
        """the value in work into the block's output type to"""
        if to in F.FLOATS:
            if work == F.DOUBLE and to == F.SINGLE:
                op(2, dst, d_val, 0, 0, 1)
            elif work == to or to == F.DOUBLE:   # (a single value is held as its exact double)
                op(11, dst, d_val)
            else:
                raise _NoPlan()
        elif isinstance(to, tuple):
            rnd = RND.get(str(b.get("RndMeth", "Floor")).strip())
            if rnd is None:
                raise _NoPlan()
            op(3, dst, d_val, to[0], to[1], to[2], rnd, int(str(b.get("SaturateOnIntegerOverflow", "off")) == "on"))
        else:
            raise _NoPlan()

    def dcsum_ops(dst):
        """a double-Constant Sum (ASIC, or the host with a given accumulator) with the steps of fxfloatsim._dcsum:
        words of at most 32 bits, sums of at most 34, scaled by a power of two -- every step is exact in a double"""
        _name, acc, out, rnd, sat, terms = F.dcsum_form(design, types)
        double_rnd, fixed_rnd = RND[rnd], RND["Floor" if rnd == "Simplest" else rnd]
        xs = []
        for x, _g in terms:
            v = to_work(slot(x), types[x], F.DOUBLE)
            if acc != F.DOUBLE:
                q = tmp()
                op(3, q, v, *acc, double_rnd if types[x] == F.DOUBLE else fixed_rnd, int(sat))
                v = to_work(q, acc, F.DOUBLE)
            xs.append(v)
        minus = [int(g == "-") for _x, g in terms]
        if acc == F.DOUBLE:
            total = tmp()
            op(5, total, len(xs), 0, 1, *(xs + [0] * (4 - len(xs))), sum(m << i for i, m in enumerate(minus)), 0, 0)
        else:
            total = None if minus[0] else xs[0]
            for v, m in list(zip(xs, minus))[0 if minus[0] else 1:]:
                d, q = tmp(), tmp()
                args = [v] if total is None else [total, v]
                op(5, d, len(args), 0, int(total is None), *(args + [0] * (4 - len(args))), m << (len(args) - 1), 0, 0)
                op(3, q, d, *acc, 0, int(sat))
                total = to_work(q, acc, F.DOUBLE)
        if out == F.DOUBLE:
            op(11, dst, total)
        else:
            op(3, dst, total, *out, double_rnd if acc == F.DOUBLE else fixed_rnd, int(sat))

    def const(v):
        d = tmp()
        op(1, d, v)
        return d

    def table(vs):
        """(first slot, count) of the numbers vs, held in consecutive slots"""
        if not 1 <= len(vs) <= 4096 or len(ops) + len(vs) > 50000 or any(math.isnan(v) for v in vs):
            raise _NoPlan()   # (a constant of the plan is no NaN; the C core takes 100000 instructions)
        return [const(float(v)) for v in vs][0], len(vs)

    def pick(at, base, count):
        d = tmp()
        op(15, d, at, base, count)
        return d

    def index(a, c=None, stride=1):
        """the slot of a * stride + c, whole numbers"""
        if stride != 1:
            a, old = tmp(), a
            op(4, a, old, float(stride), 0)
        if c is not None:
            a, old = tmp(), a
            op(5, a, 2, 0, 0, old, c, 0, 0, 0, 0, 0)
        return a

    def compare(a, c, rel):
        d = tmp()
        op(12, d, a, c, REL.index(rel))
        return d

    def select(cond, a, c):
        d = tmp()
        op(13, d, cond, a, c)
        return d

    def clamp(s_, lo, hi, closed=False):
        """slot s_ limited to [lo, hi]; a NaN passes as it is. closed: a value equal to a limit gives the limit (the
        Saturation block: -0 at a limit +0 gives +0, fxfloatsim._block)"""
        low, high = const(lo), const(hi)
        if closed:
            return select(compare(s_, high, ">="), high, select(compare(s_, low, "<="), low, s_))   # (the upper limit is asked first: seen where both are zeros of unlike sign, 30 December 2026)
        return select(compare(s_, low, "<"), low, select(compare(s_, high, ">"), high, s_))

    def elem_ops(x, ss, ts, to, dst):
        """the block x of an _elem_form design with the steps of fxfloatsim._elem_run (Sum, Product, Gain, Saturation)
        or _block (the others)"""
        b = blocks[x]
        bt = b["type"]
        if not elem:   # the general path reads a setting left out as its library default
            b = dict(F.lib_defaults(bt), **b)
            b = dict(b, Function=str(b.get("Function", "min")).strip().lower(),
                     Criteria=b.get("Criteria", "u2 >= Threshold"), Operator=str(b.get("Operator", "<=")).strip())
        rnd = RND[str(b.get("RndMeth", "Floor")).strip()]
        sat = int(str(b.get("SaturateOnIntegerOverflow", "off")).strip() == "on")

        def store(v, work):
            if to in F.FLOATS:
                op(11, dst, to_work(v, work, to))
            elif isinstance(to, tuple):
                op(3, dst, v, *to, rnd, sat)
            else:
                raise _NoPlan()
        if bt in ("Sum", "Product", "Gain"):
            out, _inherited, work, k = F._elem_rule(b, ts)
            if out != to:
                raise _NoPlan()
            xs = [to_work(s_, t, work) for s_, t in zip(ss, ts)]
            single, d = int(work == F.SINGLE), tmp()
            if bt == "Gain":
                if not math.isfinite(k):
                    raise _NoPlan()
                op(4, d, xs[0], k, single)
            elif bt == "Sum":
                signs = str(b["Inputs"])
                first = signs.find("+")   # its first '+' port starts the sum; without one it starts from zero
                order = [j for j in [first] if j >= 0] + [j for j in range(len(xs)) if j != first]
                mask = sum(1 << i for i, j in enumerate(order) if signs[j] == "-")
                op(5, d, len(xs), single, int(first < 0), *([xs[j] for j in order] + [0] * (4 - len(xs))), mask, 0, 0)
            else:
                if len(xs) != 2 or b["Inputs"] != "**":
                    raise _NoPlan()
                op(6, d, 2, single, 0, xs[0], xs[1], 0, 0, 0, 0, 0)
            store(d, work)
        elif bt == "Saturation":
            # the cast first, saturating, then the clamp on stored integers (exact in a double)
            lo, hi = (const(F.float_to_fixed(F._elem_number(b, k), to, "Nearest", True))
                      for k in ("LowerLimit", "UpperLimit"))
            q = tmp()
            op(3, q, ss[0], *to, rnd, 1)
            q = select(compare(q, lo, "<"), lo, q)
            op(11, dst, select(compare(q, hi, ">"), hi, q))
        elif bt == "MinMax":
            same = all(t == to for t in ts)
            work = F.DOUBLE if F.DOUBLE in ts or to not in F.FLOATS else to
            rel = ("<" if b["Function"] == "min" else ">") + ("=" if same else "")   # of one type the later tie stays
            xs = [to_work(s_, t, work) for s_, t in zip(ss, ts)]
            best = xs[0]
            for c in xs[1:]:
                after_nan = c if same else select(compare(c, c, "=="), c, best)
                best = select(compare(best, best, "~="), after_nan, select(compare(c, best, rel), c, best))
            store(best, work)
        elif bt == "Switch":
            crit = str(b["Criteria"]).strip().lower()
            if crit == "u2 ~= 0":
                cond = compare(ss[1], const(0.0), "~=")
            else:
                # a fixed-point control: stored integers on both sides
                th = float(F._switch_threshold(b, ts[1], "design.blocks." + x + ".Threshold",
                                               F._HW.get("overflow", G.PARAM_OVERFLOW_DEFAULT)))
                if crit not in ("u2 >= threshold", "u2 > threshold") or not math.isfinite(th):
                    raise _NoPlan()
                cond = compare(ss[1], const(th), ">=" if crit == "u2 >= threshold" else ">")
            def data(j):
                """data port j in the output type: a word of that type as it is, else cast once from its double"""
                if ts[j] == to:
                    return ss[j]
                if to in F.FLOATS:
                    return to_work(ss[j], ts[j], to)
                if not isinstance(to, tuple) or ts[j] == F.BOOL:
                    raise _NoPlan()
                d = tmp()
                op(3, d, to_work(ss[j], ts[j], F.DOUBLE), *to, rnd, sat)
                return d
            op(11, dst, select(cond, data(0), data(2)))
        else:   # Relational Operator: both sides exactly in double
            if to != F.BOOL:
                raise _NoPlan()
            op(12, dst, to_work(ss[0], ts[0], F.DOUBLE), to_work(ss[1], ts[1], F.DOUBLE), REL.index(b["Operator"]))

    def lookup_ops(b, ss, ts, to, dst):
        """a Lookup Table whose inputs are double / single, with the steps of fxfloatsim._lookup: _lk_pre (cell and
        fraction), _lk_eval, and _lk_ps_same_out (intermediate results in a fixed-point output type). Dimension 1 is
        the innermost; every operation is rounded once, in the type of the first input"""
        def text(k, default):
            return str(b.get(k, default)).strip()
        nd, ti = len(ts), ts[0]
        interp, extrap = text("InterpMethod", "Linear point-slope"), text("ExtrapMethod", "Linear")
        last = text("UseLastTableValue", "off") == "on"
        rnd, sat = text("RndMeth", "Simplest"), text("SaturateOnIntegerOverflow", "off")
        between = text("IntermediateResultsDataTypeStr", "Inherit: Same as output")
        slope, linear = interp == "Linear point-slope", interp.startswith("Linear ")
        if any(t not in F.FLOATS for t in ts) or not 1 <= nd <= 5 or rnd not in RND or sat not in ("on", "off") or \
                interp not in ("Linear point-slope", "Linear Lagrange", "Flat", "Nearest") or \
                extrap not in ("Clip", "Linear"):
            raise _NoPlan()
        where = "design.blocks"
        try:
            tt = text("TableDataTypeStr", "Inherit: Same as output")
            tt = to if tt == "Inherit: Same as output" else F.parse_type(tt)
            axes = [F._lookup_nums(b.get("BreakpointsForDimension%d" % (d + 1), ""), where) for d in range(nd)]
            cells, shape = F._lookup_table(b.get("Table", ""), nd, where)
            if isinstance(tt, tuple):   # at its run-time value: rounded into the table's type
                cells = [float(Fraction(F._q_param(v, tt, where + ".Table", tie_up=True)) / Fraction(2) ** tt[2])
                         for v in cells]
        except (F.FloatError, ValueError, OverflowError):
            raise _NoPlan() from None
        if shape != [len(axis) for axis in axes] or any(len(axis) < 2 for axis in axes):
            raise _NoPlan()
        # which of fxfloatsim._lookup's forms: all of one float type; a double one cast once into a fixed-point type
        # (toward zero); point-slope into a fixed-point type, cast once or at every interpolation (staged)
        staged = False
        if tt == ti and to == ti:
            if ti == F.SINGLE:
                cells = [FF.to_single(v) for v in cells]
        elif not isinstance(to, tuple) or extrap == "Linear" and linear:
            raise _NoPlan()
        elif slope and (tt == F.DOUBLE or isinstance(tt, tuple)):
            staged = between == "Inherit: Same as output"
            if not staged and between not in F.LOOKUP_PS_IT or staged and (to[1] > 32 or any(t != ti for t in ts)):
                raise _NoPlan()
        elif slope or ti != F.DOUBLE or tt != F.DOUBLE or rnd != "Simplest" or sat != "off":
            raise _NoPlan()
        single, sat = int(ti == F.SINGLE), int(sat == "on")

        def two(code, a, c, mask=0, single=single):
            """a + c, a - c (mask 2), a * c (code 6), a / c (code 6, mask 2); of two NaNs the one of a"""
            d = tmp()
            op(code, d, 2, single, 0, a, c, 0, 0, mask, 0, 0)
            return d
        zero, unit = const(0.0), const(1.0)
        wide = linear and extrap == "Linear"
        starts, fractions, ends = [], [], []   # per dimension: lower index, fraction, whether the last value is taken as it is
        for u, axis in zip(ss, axes):
            base, count = table([FF.to_single(v) for v in axis] if single else axis)
            i = tmp()
            op(14, i, u, base, count)
            low, high = pick(i, base, count - 1), pick(i, base + 1, count - 1)
            below, inside = compare(u, base, "<="), compare(u, base + count - 1, "<")
            f = None
            if linear:
                f = two(6, two(5, u, low, 2), two(5, high, low, 2), 2)
                if not wide:   # 0 up to the first breakpoint, 1 from the last one on and for a NaN
                    f = select(below, zero, select(inside, f, unit))
            if interp == "Flat":
                i = index(i, compare(inside, zero, "=="))   # the last value from the last breakpoint on and for a NaN
            elif interp == "Nearest":
                i = index(i, compare(compare(two(5, u, low, 2), two(5, high, u, 2), "<"), zero, "=="))
            end = select(below, zero, select(inside, zero, unit)) if last and not wide else None
            if end is not None:
                i = select(end, const(float(count - 1)), i)
            starts.append(i)
            fractions.append(f)
            ends.append(end)
        base, count = table(cells)
        strides = [1]
        for size in shape:
            strides.append(strides[-1] * size)

        def cell(at):
            """the table value at the index of every dimension"""
            total = None
            for i, stride in zip(at, strides):
                total = index(i, total, stride)
            return pick(total, base, count)
        if not linear:
            y = cell(starts)
        elif not staged:
            def value(d, at):
                if d < 0:
                    return cell(at)
                # (where the last value is taken the upper corner is not used: any index inside the table)
                upper = index(starts[d] if ends[d] is None else select(ends[d], zero, starts[d]), unit)
                a, c = value(d - 1, [starts[d]] + at), value(d - 1, [upper] + at)
                if slope:
                    y = two(5, two(6, two(5, c, a, 2), fractions[d]), a)
                else:
                    y = two(5, two(6, two(5, unit, fractions[d], 2), a), two(6, fractions[d], c))
                return y if ends[d] is None else select(ends[d], a, y)
            y = value(nd - 1, [])
        else:
            # every corner and every product (upper - lower) * fraction cast into the output type (without saturation
            # into its container word), the sums taken there; a later dimension reads the earlier results as values of it
            box = to[1] if sat else 8 if to[1] <= 8 else 16 if to[1] <= 16 else 32
            narrow = int(single and tt != F.DOUBLE)   # the working type: single only with a fixed-point table
            first_rnd = RND["Floor" if tt != F.DOUBLE and rnd == "Simplest" else rnd]

            def cast(v, wl, fl, how, limit):
                d = tmp()
                op(3, d, v, to[0], wl, fl, how, limit)
                return d

            def value(d, at):
                """(the value, the value as a stored integer of the output type)"""
                if d < 0:
                    v = cell(at)
                    return v, cast(v, box, to[2], first_rnd, sat)
                upper = index(starts[d] if ends[d] is None else select(ends[d], zero, starts[d]), unit)
                (a, aq), (c, _cq) = value(d - 1, [starts[d]] + at), value(d - 1, [upper] + at)
                if narrow:
                    a, c = to_work(a, F.DOUBLE, F.SINGLE), to_work(c, F.DOUBLE, F.SINGLE)
                part = two(6, two(5, c, a, 2, narrow), fractions[d], 0, narrow)
                if tt == to:   # rounded only: far inside 53 bits (a table of at most 32 bits, a fraction of at most 1)
                    q = tmp()
                    op(3, q, part, 1, 53, to[2], RND[rnd], 0)
                else:
                    q = cast(part, box, to[2], RND[rnd], sat)
                q = cast(index(aq, q), box, 0, 0, sat)
                if ends[d] is not None:
                    q = select(ends[d], aq, q)
                return to_work(q, to, F.DOUBLE), q
            op(3, dst, value(nd - 1, [])[1], to[0], to[1], 0, 0, sat)
            return
        if to in F.FLOATS:
            op(11, dst, y)
        else:
            op(3, dst, y, *to, RND[rnd] if slope else RND["Zero"], sat if slope else 0)

    inputs = sorted(ins)
    traces, wide = [], {}   # wide: {Inport: (slot of the high part, slot of the low 32 bits)}

    def feed(d, vs):
        op(0, d, len(traces))
        traces.append(vs)

    for name in inputs:
        t, vs = ins[name]
        vs = vs[:n]
        if _wide_ok(t):
            wide[name] = (tmp(), tmp())
            feed(wide[name][0], [v >> 32 for v in vs])
            feed(wide[name][1], [v & 0xffffffff for v in vs])
        elif isinstance(t, tuple) and not _fixed_ok(t):
            raise _NoPlan()
        else:
            feed(slot(name), vs)
    updates = []   # (state, slot of its next value): written after every other instruction of the step

    def state(v):
        """(number, slot) of a new state that starts at v; the slot holds its value at the start of the step"""
        if not isinstance(v, float) or not math.isfinite(v):
            raise _NoPlan()
        states.append(v)
        d = tmp()
        op(9, d, len(states) - 1, v)
        return len(states) - 1, d

    def float_length(x):
        return blocks[x]["type"] == "Delay" and \
            str(blocks[x].get("DelayLengthSource", "Dialog")).strip() == "Input port"

    # a delay of L steps is a line of L states; its output is known before its input, so it may close a loop
    delays = {x: None for x, b in blocks.items() if b["type"] in ("UnitDelay", "Delay") and not float_length(x)}
    for x in delays:
        t, b = types[x], dict(F.lib_defaults(blocks[x]["type"]), **blocks[x])
        if t not in F.FLOATS:
            raise _NoPlan()
        size = "1" if b["type"] == "UnitDelay" else str(b.get("DelayLength", "2")).strip()
        if not size.isdigit() or not 1 <= int(size) <= 1000:
            raise _NoPlan()
        ic = F._const_value(b.get("InitialCondition", "0"))
        if t == F.SINGLE:
            ic = FF.to_single(ic)
        delays[x] = [state(ic) for _ in range(int(size))]
        op(11, slot(x), delays[x][0][1])
    done = set(inputs) | set(delays)
    pending = [x for x in blocks if x not in done]
    while pending:
        progress = False
        for x in list(pending):
            ports = [src[x][p] for p in sorted(src[x])]
            if not all(p in done for p in ports):
                continue
            pending.remove(x)
            done.add(x)
            progress = True
            b = dict(F.lib_defaults(blocks[x]["type"]), **blocks[x])
            bt, to, ts = b["type"], types[x], [types[p] for p in ports]
            if any(p in wide for p in ports):
                # n = high * 2^32 + low, both parts exact doubles: the one addition rounds n to nearest even, and the
                # scaling by a power of two is exact (|n| < 2^64, a fraction of at most 512 bits)
                if bt != "DataTypeConversion" or to != F.DOUBLE:
                    raise _NoPlan()
                (hi_, lo_), a_, s_ = wide[ports[0]], tmp(), tmp()
                op(4, a_, hi_, 4294967296.0, 0)
                op(5, s_, 2, 0, 0, a_, lo_, 0, 0, 0, 0, 0)
                stored = str(b.get("ConvertRealWorld", "Real World Value (RWV)")).startswith("Stored")
                op(2, slot(x), s_, 1, 0 if stored else ts[0][2], 0)
                continue
            if any(p in vectors for p in ports):
                if bt != "Outport":
                    raise _NoPlan()
                vectors[x] = vectors[ports[0]]
                continue
            ss = [slot(p) for p in ports]
            dst = slot(x)
            if bt == "Outport":
                op(11, dst, ss[0])
            elif bt == "Constant":
                v = F._const_value(b.get("Value", "1"))
                if to not in F.FLOATS or not isinstance(v, float) or math.isnan(v):
                    raise _NoPlan()
                op(1, dst, FF.to_single(v) if to == F.SINGLE else v)
            elif bt in ELEM_OPS if elem else bt in ("MinMax", "Switch", "RelationalOperator"):
                elem_ops(x, ss, ts, to, dst)
            elif bt == "LogicalOperator":
                rule = str(b.get("Operator", "AND")).strip()
                if to != F.BOOL or any(t != F.BOOL for t in ts) or \
                        rule not in ("AND", "OR", "NAND", "NOR", "XOR"):
                    raise _NoPlan()
                a_ = ss[0]
                for c_ in ss[1:]:
                    a_ = compare(a_, c_, "~=") if rule == "XOR" else \
                        select(a_, c_, a_) if rule in ("AND", "NAND") else select(a_, a_, c_)
                op(11, dst, compare(a_, const(0.0), "==") if rule in ("NAND", "NOR") else a_)
            elif bt == "Saturation":
                # the value clamped in its float type (a NaN passes), then cast once into a fixed-point output
                lo_, hi_ = (F._const_value(b.get(k_, v_)) for k_, v_ in (("LowerLimit", "-0.5"), ("UpperLimit", "0.5")))
                if ts[0] == F.SINGLE:
                    lo_, hi_ = FF.to_single(lo_), FF.to_single(hi_)
                if ts[0] not in F.FLOATS or not (math.isfinite(lo_) and math.isfinite(hi_)):
                    raise _NoPlan()
                a_ = clamp(ss[0], lo_, hi_, closed=True)
                if to == ts[0]:
                    op(11, dst, a_)
                elif isinstance(to, tuple):
                    op(3, dst, a_, *to, RND[str(b.get("RndMeth", "Floor")).strip()], 1)
                else:
                    raise _NoPlan()
            elif bt == "Abs" and isinstance(to, tuple) and isinstance(ts[0], tuple) and \
                    b.get("OutDataTypeStr") == F.INHERIT_RULE:
                op(7, dst, ss[0])   # the stored integer's magnitude; the type pass gave a type that holds it
            elif bt == "DataTypeConversion":
                # 'Stored Integer (SI)': the fixed-point side counts with a fraction of 0 bits
                stored = str(b.get("ConvertRealWorld", "Real World Value (RWV)")).startswith("Stored")
                if to in F.FLOATS:
                    ti = (ts[0][0], ts[0][1], 0) if stored and isinstance(ts[0], tuple) else ts[0]
                    op(11, dst, to_work(ss[0], ti, to))
                elif to == F.BOOL:
                    op(12, dst, ss[0], const(0.0), REL.index("~="))   # (a NaN is not zero: true)
                elif isinstance(to, tuple) and ts[0] in F.FLOATS:
                    finish(ss[0], ts[0], (to[0], to[1], 0) if stored else to, b, dst)
                else:
                    raise _NoPlan()
            elif bt == "Gain":
                # the parameter with the steps of fxfloatsim._block, which has checked it (its span, its overflow, and
                # that single holds the gain of a single input into another output type)
                work = F.DOUBLE if (to not in F.FLOATS or ts[0] == F.DOUBLE) else to
                K = F._const_value(b.get("Gain", "1"))
                if not isinstance(K, float) or not math.isfinite(K):
                    raise _NoPlan()
                ot, pt = (str(b.get(k_, F.INHERIT_RULE)).strip() for k_ in ("OutDataTypeStr", "ParamDataTypeStr"))
                if ot == F.BACKPROP and to in F.FLOATS:
                    ot = to
                if isinstance(ts[0], tuple) and ot == F.DOUBLE and pt == F.INHERIT_RULE:
                    q_, k_ = F.gdo_param(K, ts[0], "design.blocks." + x)
                    K = float(Fraction(k_) / Fraction(2) ** q_[2])
                elif pt == F.SINGLE or (pt.startswith("Inherit") and work == F.SINGLE):
                    K = FF.to_single(K)
                elif pt != F.DOUBLE and not pt.startswith("Inherit"):
                    q_ = F.parse_type(pt)
                    if not isinstance(q_, tuple) or ts[0] != F.DOUBLE or work != F.DOUBLE:
                        raise _NoPlan()
                    K = float(Fraction(G.fc._quant_param(K, *q_)) / Fraction(2) ** q_[2])
                if not math.isfinite(K):
                    raise _NoPlan()
                d = tmp()
                op(4, d, to_work(ss[0], ts[0], work), K, int(work == F.SINGLE))
                finish(d, work, to, b, dst)
            elif bt == "Sum" and dcsum:
                dcsum_ops(dst)
            elif bt in ("Sum", "Product"):
                acc = str(blocks[x].get("AccumDataTypeStr", F.INHERIT_RULE)).strip() if bt == "Sum" else F.INHERIT_RULE
                acc = None if acc == F.INHERIT_RULE else ts[0] if acc == "Inherit: Same as first input" else \
                    F.parse_type(acc)
                ops_ = str(b.get("Inputs", "++" if bt == "Sum" else "**")).replace("|", "").strip()
                if ops_.isdigit():
                    ops_ = ("+" if bt == "Sum" else "*") * int(ops_)
                if len(ops_) != len(ss) or not 1 <= len(ss) <= 1000:
                    raise _NoPlan()
                if bt == "Product" and (ops_.count("/") > 1 or any(o == "/" and t not in F.FLOATS
                                                                     for o, t in zip(ops_, ts))):
                    raise _NoPlan()
                if bt == "Product" and str(b.get("Multiplication", "Element-wise(.*)")).strip() != "Element-wise(.*)":
                    raise _NoPlan()   # (a matrix product of two scalars is a * b, but +0 where that is -0: the Python path)
                if isinstance(acc, tuple):
                    # a fixed-point accumulator: every operand cast into it (rounding, saturation), each sum wrapped or
                    # saturated there; words of at most 50 bits add exactly in a double
                    if set(ops_) != {"+"} or acc[1] > 50 or not isinstance(to, tuple):
                        raise _NoPlan()
                    total, sat = None, int(str(b.get("SaturateOnIntegerOverflow", "off")) == "on")
                    for s_, t in zip(ss, ts):
                        q_ = tmp()
                        finish(to_work(s_, t, F.DOUBLE), F.DOUBLE, acc, b, q_)
                        if total is not None:
                            a_, sum_ = q_, tmp()
                            q_ = tmp()
                            op(5, sum_, 2, 0, 0, total, a_, 0, 0, 0, 0, 0)
                            op(3, q_, sum_, acc[0], acc[1], 0, 0, sat)
                        total = q_
                    finish(to_work(total, acc, F.DOUBLE), F.DOUBLE, to, b, dst)
                    continue
                if acc not in (None,) + F.FLOATS:
                    raise _NoPlan()
                first = ops_.find("+" if bt == "Sum" else "*")
                order = list(range(len(ops_)))
                if first > 0:
                    order = [first] + [i for i in order if i != first]
                ops_o = "".join(ops_[i] for i in order)
                ts_o = [ts[i] for i in order]
                ss_o = [ss[i] for i in order]
                work = acc or (F.DOUBLE if (to not in F.FLOATS or F.DOUBLE in ts_o) else to)
                # which operand an addition / multiplication takes first (only a NaN operand shows it):
                # fxfloatsim._arith -- into a float type the new operand when the ports are not all of that type,
                # into a fixed-point type when single and double ports are mixed
                newfirst = int(not all(t == to for t in ts_o) and not MAC) if to in F.FLOATS else \
                    int(F.SINGLE in ts_o and F.DOUBLE in ts_o)
                xs = [to_work(s_, t, work) for s_, t in zip(ss_o, ts_o)]
                mask = sum(1 << i for i, o in enumerate(ops_o) if o in "-/")
                startzero = int(bt == "Sum" and "+" not in ops_o)
                # arm64 Mac host only: a NaN on a '-' port flips its sign when inputs, accumulator and output are one
                # float type (fxfloatsim._arith)
                flipneg = int(bt == "Sum" and "+" in ops_o and to in F.FLOATS and work == to and
                              all(t == to for t in ts_o) and MAC)
                # two-input '*/' whose inputs are not all of the output type: 0 / 0 gives the negative default NaN on
                # every host (fxfloatsim._arith, G2)
                div0neg = int(bt == "Product" and ops_ == "*/" and first == 0 and to in F.FLOATS and
                              not all(t == to for t in ts_o))
                d = None
                while xs:
                    # one instruction takes four operands; the next one starts from its result
                    if d is not None:
                        xs, mask, startzero = [d] + xs, mask << 1, 0
                    now, xs, d = xs[:4], xs[4:], tmp()
                    op(5 if bt == "Sum" else 6, d, len(now), int(work == F.SINGLE), startzero,
                       *(now + [0] * (4 - len(now))), mask & 15, newfirst, flipneg if bt == "Sum" else div0neg)
                    mask >>= 4
                finish(d, work, to, b, dst)
            elif bt == "Delay":
                # a floating-point length port (fxfloatsim._delay_float_length): u(k - n), n the length truncated
                # toward zero into 0 .. the limit, 0 before the first sample
                limit = str(b.get("DelayLengthUpperLimit", "")).strip()
                if len(ss) != 2 or ts[1] not in F.FLOATS or to != ts[0] or not isinstance(to, tuple) or \
                        not limit.isdigit() or not 1 <= int(limit) <= 1000:
                    raise _NoPlan()
                size = tmp()
                op(3, size, ss[1], 1, 32, 0, RND["Zero"], 1)
                past = [state(0.0) for _ in range(int(limit))]   # past[i]: u(k - 1 - i)
                a_ = past[-1][1]
                for i in range(int(limit) - 1, 0, -1):
                    a_ = select(compare(size, const(float(i)), "<="), past[i - 1][1], a_)
                op(11, dst, select(compare(size, const(0.0), "<="), ss[0], a_))
                updates.append((past[0][0], ss[0]))
                updates.extend((k_, before) for (_k, before), (k_, _now) in zip(past, past[1:]))
            elif bt in F.LOOKUPS:
                lookup_ops(b, ss, ts, to, dst)
            elif bt == "DiscreteFir":
                # fxfloatsim._fir_float: the newest tap first, each product rounded and added as the first operand
                text = str(b.get("Coefficients", "[0.5 0.5]"))
                import fxnum
                cs = fxnum.canonical(text, "vector")
                if isinstance(cs, fxnum.NumError) or to not in F.FLOATS or ts != [to]:
                    raise _NoPlan()
                cs = [float(c_) for c_ in re.split(r"[\s,;]+", str(cs).strip().strip("[]")) if c_]
                if to == F.SINGLE:
                    cs = [FF.to_single(c_) for c_ in cs]
                if not cs or not all(math.isfinite(c_) for c_ in cs):
                    raise _NoPlan()
                if F._fir_float_column(b, len(cs), "design.blocks." + x):
                    # a column: one filter of one tap per row, element i is c_i * x(n) rounded once (no state)
                    vectors[x] = [tmp() for _ in cs]
                    for d_, c_ in zip(vectors[x], cs):
                        op(4, d_, ss[0], c_, int(to == F.SINGLE))
                    continue
                past = [state(0.0) for _ in cs[1:]]
                single, a_ = int(to == F.SINGLE), None
                for c_, s_ in zip(cs, [ss[0]] + [now for _k, now in past]):
                    p_ = tmp()
                    op(4, p_, s_, c_, single)
                    if a_ is not None:
                        old, a_ = a_, tmp()
                        op(5, a_, 2, single, 0, old, p_, 0, 0, 0, int(not MAC), 0)
                    else:
                        a_ = p_
                op(11, dst, a_)
                if past:
                    updates.append((past[0][0], ss[0]))
                    updates.extend((k_, before) for (_k, before), (k_, _now) in zip(past, past[1:]))
            elif bt == "DirectLookupND":
                # fxfloatsim._direct_lookup: whole-number indices limited to the table, port 1 the fastest; Column: one
                # index, the elements of that column
                try:
                    nd, sel, nports = F.dlut_mode(b)
                    shape, cells = F.dlut_table(b.get("Table", ""), nd)
                except ValueError:
                    raise _NoPlan() from None
                if to != F.DOUBLE or len(ss) != nports or \
                        any(t != F.BOOL and not (isinstance(t, tuple) and t[2] == 0) for t in ts):
                    raise _NoPlan()
                rows = shape[0] if sel == "Column" else 1
                base, count = table(cells)
                total, stride = None, rows
                for s_, size in zip(ss, shape[1:] if sel == "Column" else shape):
                    total = index(clamp(s_, 0.0, float(size - 1)), total, stride)
                    stride *= size
                found = [pick(total, base + r_, count - r_) for r_ in range(rows)]
                if sel == "Column":
                    vectors[x] = found
                else:
                    op(11, dst, found[0])
            elif bt == "DiscreteIntegrator":
                # fxfloatsim._dti_float: every operation in the signal's type, the increment the first operand
                pars = blocks[x]
                meth = F.DTI_METHODS.get(str(pars.get("IntegratorMethod", "Integration: Forward Euler")).strip())
                if period is None or meth is None or to not in F.FLOATS or ts != [to]:
                    raise _NoPlan()
                single = int(to == F.SINGLE)

                def typed(v):
                    return FF.to_single(v) if single else v
                _, gain = F._dti_weight(F._const_value(pars.get("gainval", "1.0")), period, meth, to,
                                        "design.blocks." + x, str(pars.get("LimitOutput", "off")).strip())
                hi_, lo_ = (typed(F._const_value(pars.get(k_, v_))) for k_, v_ in (
                    ("UpperSaturationLimit", "inf"), ("LowerSaturationLimit", "-inf")))
                limited = str(pars.get("LimitOutput", "off")).strip() == "on"
                if not math.isfinite(gain) or (limited and not (math.isfinite(hi_) and math.isfinite(lo_))):
                    raise _NoPlan()
                inc = tmp()
                op(4, inc, ss[0], gain, single)

                def step(a_):
                    d = tmp()
                    pair = (a_, inc) if MAC and meth == "FE" else (inc, a_)
                    op(5, d, 2, single, 0, *pair, 0, 0, 0, 0, 0)
                    return clamp(d, lo_, hi_) if limited else d
                k_, now = state(typed(F._const_value(pars.get("InitialCondition", "0"))))
                if meth == "FE":
                    op(11, dst, now)
                    after = step(now)
                else:
                    y_ = step(now)
                    op(11, dst, y_)
                    after = y_ if meth == "BE" else step(y_)
                updates.append((k_, after))
            elif bt in ("Abs", "UnaryMinus"):
                if to not in F.FLOATS or ts[0] not in F.FLOATS:
                    raise _NoPlan()
                d = to_work(ss[0], ts[0], to)
                op(7 if bt == "Abs" else 8, dst, d, int(to == F.SINGLE))
            else:
                raise _NoPlan()
        if not progress:
            raise _NoPlan()
    for x, line in delays.items():
        p_ = src[x].get(1)
        if p_ is None or types[p_] != types[x]:
            raise _NoPlan()
        updates += [(k, after) for (k, _now), (_k, after) in zip(line, line[1:])]
        updates.append((line[-1][0], slot(p_)))
    for k, s_ in updates:
        op(10, 0, k, s_)
    outs = sorted(x for x, b in blocks.items() if b["type"] == "Outport")
    if not execute:
        return True
    exits = [s_ for o in outs for s_ in (vectors[o] if o in vectors else [slots[o]])]
    if any(type(v) is int and int(float(v)) != v for o in ops for v in o):
        raise _NoPlan()   # (an integer no double holds: the Python path)
    payload = bytearray(struct.pack("=6i", n, len(slots), len(ops), len(traces), len(exits), len(states)))
    for o in ops:
        payload.extend(struct.pack("=12d", *[float(v) for v in o]))
    for vs in traces:
        payload.extend(struct.pack("=%dd" % n, *[float(v) for v in vs]))
    payload.extend(struct.pack("=%di" % len(exits), *exits))
    try:
        p = subprocess.run([G.CORE, "--float-plan"], input=bytes(payload), capture_output=True)
    except OSError as e:
        raise F.FloatError("CORE_UNAVAILABLE", "engine", "cannot start the C core: %s" % e) from e
    if p.returncode == 3:
        raise _NoPlan()
    if p.returncode or len(p.stdout) != 8 * n * len(exits):
        raise F.FloatError("CORE_UNAVAILABLE", "engine", "the C core did not return the floating-point trace")
    vals = struct.unpack("=%dd" % (n * len(exits)), p.stdout)
    columns = iter([vals[j * n:(j + 1) * n] for j in range(len(exits))])
    res = {}
    for o in outs:
        t = types[o]
        vs = list(zip(*[next(columns) for _s in vectors[o]])) if o in vectors else list(next(columns))
        if t in F.FLOATS:
            res[o] = (t, vs)
        elif t == F.BOOL:
            res[o] = (t, [int(v) for v in vs])
        else:
            res[o] = (t, [int(v) for v in vs])
    return res, types
