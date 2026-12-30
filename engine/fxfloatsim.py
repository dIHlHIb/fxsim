"""Simulation of designs with floating-point (double / single) signals -- the path of recordings,
The scalar interpreter and the recorded forced-C lookup plans share type checks. Every rule here is checked against recordings (702 models with IEEE bit patterns,
the regression check); the accept predicate (engine/fxgraph_lib) opens only the recorded shapes.

A signal value is a Python float for 'double' / 'single' (a single is a float that to_single leaves unchanged), an int
(the stored integer) for a fixed-point type (s, w, f), and 0 / 1 for boolean."""
import json
import math
import re
from fxpattern import Late
import struct
from fractions import Fraction

import fxfloat as F
from fxfloat import BACKPROP, CONST_VALUE_TYPE, DLUT_INHERIT, SINGLE_INPUT_BLOCKS, dlut_double, looks_float

DOUBLE, SINGLE, BOOL = "double", "single", "boolean"
FLOATS = (DOUBLE, SINGLE)
INT_NAMES = {"int8": (1, 8, 0), "uint8": (0, 8, 0), "int16": (1, 16, 0), "uint16": (0, 16, 0), "int32": (1, 32, 0),
             "uint32": (0, 32, 0)}
INHERIT_RULE = "Inherit: Inherit via internal rule"


class FloatError(Exception):
    def __init__(self, code, where, message):
        Exception.__init__(self, message)
        self.code, self.where, self.message = code, where, message


# the words are those of Simulink on Windows, on whatever machine fxsim runs: the branches for a Mac are held shut by this one name (FX116, F09)
MAC = False


def parse_type(text):
    """'double' / 'single' / 'boolean' / an integer name / fixdt(s,w,f) -> DOUBLE / SINGLE / BOOL / (s, w, f); an
    inherit rule -> the text itself (resolved by the block's rule)."""
    t = str(text).strip()
    if t in FLOATS or t == BOOL:
        return t
    if t in INT_NAMES:
        return INT_NAMES[t]
    m = re.match(r"^fixdt\(\s*([01])\s*,\s*(\d+)\s*,\s*(-?\d+)\s*\)$", t)
    if m:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if t.startswith("Inherit"):
        return t
    raise FloatError("UNSUPPORTED", None, "data type %r is not supported with floating-point signals" % t)


def tname(t):
    if t in FLOATS or t == BOOL:
        return t
    return "fixdt(%d,%d,%d)" % t


LONG_TO_SINGLE = ("%s into single: words of more than 53 bits were compared with Simulink only as 64-bit words with 0 or 4 fraction bits, alone or in vectors of 2 and 3, at a "
                  "Data Type Conversion of the real-world value, and this is none of them. A way through double is another operation: its last bit may be another")


def to_float(v, t, ft):
    """value v of type t as a float of type ft (double / single): fixed-point exactly then rounded once, boolean 0 / 1,
    double -> single rounded to nearest even, single -> double exact."""
    if t in FLOATS:
        if t == ft:
            return v
        if ft == SINGLE:
            return F.to_single(v)
        return F.quiet_nan(v) if math.isnan(v) else v
    if t == BOOL:
        return float(v)
    if ft == SINGLE and t[1] - t[0] > 53:
        # recorded elements of vectors were rounded twice, by way of double (FX84), others once: which it is hangs on the host and the width
        raise FloatError("UNSUPPORTED", None, LONG_TO_SINGLE % ("fixdt(%d,%d,%d)" % tuple(t)))
    return F.fixed_to_float(v, t[2], ft)


def float_to_fixed(x, t, rnd, sat, kind=None):
    """recordings (4,704 finite conversions equal): the exact value rounded by RndMeth
    ('Simplest' rounds toward zero for a float input), saturated or wrapped; NaN gives 0; +-Inf the type's limit with
    saturation on, 0 with it off."""
    s, w, f = t
    if math.isnan(x):
        return 0
    if math.isinf(x):
        if not sat:
            return 0
        lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
        return hi if x > 0 else lo
    if f < 0 and x and F.falls(x, f, kind):
        raise FloatError("UNSUPPORTED", "inputs", "the value %r into fixdt(%d,%d,%d): it, scaled by 2^%d, lies below the smallest normal number of its floating-point type, and "
                         "what Simulink rounds there is not recorded: write 0 or a value a signal can have" % (x, s, w, f, f))
    return F.float_to_fixed(x, s, w, f, "Zero" if rnd == "Simplest" else rnd, sat)


def convert(v, t, to, rnd="Floor", sat=False):
    """v of type t into type to."""
    if to in FLOATS:
        return to_float(v, t, to)
    if to == BOOL:
        if t in FLOATS:
            return 0 if (v == 0 or math.isnan(v)) and not math.isnan(v) or v == 0 else 1
        return 1 if v != 0 else 0
    if t in FLOATS:
        return float_to_fixed(v, to, rnd, sat, t)
    raise FloatError("UNSUPPORTED", None, "fixed-point to fixed-point conversion is not on the float path")


def bits(v, t):
    return F.bits(v, t)


def _const_value(text):
    import fxnum
    v = fxnum.canonical(str(text), "scalar")
    if isinstance(v, fxnum.NumError):
        raise FloatError(v.code, None, v.message)
    return float(str(v))


def out_type(bt, p, ts, where):
    """Output type of a block from its inputs -- recordings (every recorded compiled
    type): explicit double / single / fixdt / integer name; the internal rule (and an inherited Abs / Unary Minus /
    MinMax default) gives double if any input is double, else single if any is single; 'Same as first input' the
    first input's type (a Gain rejects it, UdtInvInherit)."""
    ot = str(p.get("OutDataTypeStr", INHERIT_RULE)).strip()
    if bt in ("Abs", "UnaryMinus"):
        ot = str(p.get("OutDataTypeStr", "Inherit: Same as input")).strip()
        if ot in ("Inherit: Same as input", INHERIT_RULE):
            return ts[0]
    t = parse_type(ot)
    if t == BOOL and (bt in ("Sum", "Product", "Gain", "MinMax") or (bt == "Switch" and len(ts) == 3 and not (
            ts[0] == BOOL and ts[2] == BOOL))):
        # (a Switch passing boolean data ports keeps its boolean output; other data types into a boolean Switch
        # output are not recorded on the float path)
        raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "%s output type boolean with floating-point "
                         "signals is not recorded%s" % (bt, " (data ports %s, %s)" % (tname(ts[0]), tname(ts[2]))
                                                         if bt == "Switch" else ""))
    if not isinstance(t, str) or t in FLOATS or t == BOOL:
        return t
    if t == "Inherit: Same as first input":
        if bt == "Gain":
            raise FloatError("BAD_TYPE", where + ".OutDataTypeStr", "Gain has no output rule 'Inherit: Same as first "
                             "input' (Simulink UdtInvInherit)")
        if ts[0] == BOOL and bt in ("Sum", "Product"):
            # a boolean first input gives a boolean Sum / Product output: not recorded on the float path (it ended
            # INTERNAL here before; separate case VSB009: a DTC back-propagating into such a Sum)
            raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "%s output 'Inherit: Same as first input' with "
                             "a boolean first input is not recorded" % bt)
        return ts[0]
    if t in (INHERIT_RULE, "Inherit: Same as input") or (bt == "Switch" and t.startswith("Inherit")):
        data = [ts[0], ts[2]] if bt == "Switch" else ts
        if DOUBLE in data:
            return DOUBLE
        if SINGLE in data:
            return SINGLE
        if bt == "Switch" and len(ts) == 3 and ts[1] == DOUBLE and isinstance(ts[0], tuple) and ts[0] == ts[2]:
            # recordings of a back-propagated double into a Switch control port: a double control, both data ports
            # of one fixed-point type -- the Switch keeps that type (admitted only on the recorded keys, BPSW_KEYS)
            return ts[0]
        raise FloatError("UNSUPPORTED", where, "%s with no floating-point input is not on the float path" % bt)
    raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "%s output rule %r with floating-point signals is "
                     "not recorded" % (bt, ot))


# The blocks whose inputs and output are not all one float type recorded with NaN operands of different values (x86-64):
# (sign / operator string, input types, output type). Each takes the last NaN; other such shapes are not recorded.
# The Sum / Product shapes recorded with NaN operands of different values (x86-64), outside the blocks whose inputs and
# output are all one float type with a leading '+' / '*': (sign / operator string as written, input types, output
# type). In each, the operands are taken in the block's order (a leading '-' moves the first '+' operand to the
# front) and, when the inputs and output are not all one type, an addition / multiplication takes the new operand
# first (the last NaN comes out); subtraction keeps its order.
NAN_ORDER_SHAPES = {
    ("**", (DOUBLE, DOUBLE), SINGLE), ("***", (SINGLE, DOUBLE, SINGLE), DOUBLE),
    ("**", (DOUBLE, SINGLE), SINGLE), ("**", (SINGLE, DOUBLE), DOUBLE), ("**", (SINGLE, DOUBLE), SINGLE),
    ("+++", (DOUBLE, DOUBLE, DOUBLE), SINGLE), ("+++", (SINGLE, SINGLE, SINGLE), DOUBLE),
    ("+++", (SINGLE, DOUBLE, SINGLE), DOUBLE), ("+++", (SINGLE, DOUBLE, DOUBLE), SINGLE),
    ("++", (DOUBLE, SINGLE), DOUBLE), ("++", (SINGLE, DOUBLE), DOUBLE), ("++", (SINGLE, DOUBLE), SINGLE),
    ("+-", (SINGLE, DOUBLE), DOUBLE), ("+-", (SINGLE, DOUBLE), SINGLE), ("+-", (SINGLE, SINGLE), DOUBLE),
    ("-+", (DOUBLE, DOUBLE), DOUBLE), ("-+", (SINGLE, SINGLE), DOUBLE),
    ("-+-", (DOUBLE, DOUBLE, DOUBLE), SINGLE), ("-+-", (DOUBLE, SINGLE, SINGLE), DOUBLE),
    ("-+-", (SINGLE, SINGLE, SINGLE), DOUBLE), ("-+-", (SINGLE, SINGLE, SINGLE), SINGLE)}
# The Product shapes recorded with a NaN operand and a zero divisor whose inputs and output are all one float type:
# the NaN propagates (IEEE; the first NaN operand). Mixed-type two-input '*/' gives the host's default NaN.
DIV0_PROPAGATE_SHAPES = {(ops_, (t_,) * len(ops_), t_) for ops_ in ("*/", "**/", "*/*") for t_ in (DOUBLE, SINGLE)}


_out_type_of = out_type   # (a name _evaluate_block's local out_type does not shadow)


def _arith(vals, ts, ops, to, op_fn, rnd, sat, guard=None, lead=True, accum=None, shape=None):
    """A Sum / Product into type to: in a float type every input is converted to it, then combined left to right in it;
    into a fixed-point type the inputs are combined in double and the result converted (rnd, sat). guard (the
    CONSTDBL_FIXED_KEYS tuples, _cdx_guard): the recorded span of the double result before its cast. lead: the block's
    sign / operator string starts with '+' / '*' (ops is then the block's order, else _block reordered it)."""
    # with any double input the arithmetic is in double and rounded once into a
    # single output (FS: an all-single chain rounds every step)
    if isinstance(accum, tuple):
        # a fixed-point accumulator (recordings: a Sum '++' of a fixed-point / integer / double input and a double
        # Constant, accumulators fixdt(1,8,2) / (1,16,4) / (1,32,16), fixed-point outputs, every RndMeth and both
        # saturation settings -- 217 designs equal): each operand is converted to the accumulator type with the
        # block's rounding and saturation, added there (wrapping or saturating), and the sum converted to the output
        s_, w_, f_ = accum
        lo_, hi_ = (-(1 << (w_ - 1)), (1 << (w_ - 1)) - 1) if s_ else (0, (1 << w_) - 1)
        a_ = 0
        for v, t in zip(vals, ts):
            a_ += float_to_fixed(to_float(v, t, DOUBLE), accum, rnd, sat)
            if sat:
                a_ = min(max(a_, lo_), hi_)
            else:
                a_ &= (1 << w_) - 1
                if s_ and a_ >= 1 << (w_ - 1):
                    a_ -= 1 << w_
        return float_to_fixed(math.ldexp(a_, -f_), to, rnd, sat)
    work = DOUBLE if (to not in FLOATS or DOUBLE in ts) else to
    if accum is not None:
        work = accum   # a floating-point accumulator type (AccumDataTypeStr): the operands are added in it
    xs = [to_float(v, t, work) for v, t in zip(vals, ts)]
    if to not in FLOATS:
        # with single and double operands mixed an addition / multiplication takes the new operand first
        acc = _combine(xs, ops, op_fn, work, SINGLE in ts and DOUBLE in ts)
        if guard is not None:
            _cdx_guard(acc, to, sat, guard)
        return float_to_fixed(acc, to, rnd, sat, work)
    # Which NaN comes out of two or more NaN operands (recordings, distinct NaN words, x86-64): when the inputs and
    # the output are all one float type the accumulator stays the first operand (the first NaN; Sum '++' .. '++++',
    # '++-', '+-', Product '**', '***', '**/', '*/*'); otherwise an addition / multiplication takes the NEW operand
    # first (x + acc), so the last NaN comes out (Sum '+++' single, double, single into double and three doubles into
    # single / three singles into double; Product '***' single, double, single into double and '**' two doubles into
    # single). Subtraction / division keep their order. Which NaN comes out is answered only on the recorded shapes
    # (NAN_ORDER_SHAPES); elsewhere a step whose NaN operands would give different outputs is refused.
    same = all(t == to for t in ts)
    if op_fn is _sum_op and "+" in ops and same and work == to and MAC:
        # arm64 Mac host (recordings: the Mac, Sum '+-', '-+', '++-', '-+-' all one type): a NaN entering through a
        # '-' port comes out with its sign bit flipped (payload, quiet bit kept); with a conversion it keeps it
        xs = [F._double_word(F._nan_word(x) ^ (1 << 63)) if o == "-" and math.isnan(x) else x for x, o in zip(xs, ops)]
    # arm64 Mac host (Mac recordings: mixed-type Sum / Product with NaN operands of different values): the earlier
    # NaN comes out, as for one-type blocks; other hosts keep the new-operand-first order (x86-64 recordings)
    acc = _combine(xs, ops, op_fn, work, not same and not MAC)
    res = F.to_single(acc) if to == SINGLE else acc
    if op_fn is _prod_op and lead and ops == "*/" and not same and xs[1] == 0 and (xs[0] == 0 or math.isnan(xs[0])):
        # a two-input '*/' whose inputs are not all of the output type, zero divisor with a zero or NaN dividend:
        # the negative default NaN of the output type on every host (recordings: x86-64 and the Mac, 11 designs,
        # double, single / double, single into double or single; the host's own NaN is positive on arm64)
        neg = F._double_word(0xfff8000000000000)
        return F.to_single(neg) if to == SINGLE else neg
    nans = [x for x in xs if math.isnan(x)]
    if not nans:
        return res
    prim = "+" if op_fn is _sum_op else "*"

    def outs(cands):
        # the output words the candidates would give (a NaN operand passes on quietened)
        return {F.bits(F.to_single(F.quiet_nan(x)) if to == SINGLE else F.quiet_nan(x), to) for x in cands}
    shape = shape or (ops, tuple(ts), to)
    if len(nans) > 1 and not ((lead and same) or shape in NAN_ORDER_SHAPES) and len(outs(nans)) > 1:
        raise FloatError("UNSUPPORTED", None, "NaN operands of different values into a %s %r with %s inputs and a "
                         "%s output: which NaN comes out is recorded for blocks whose inputs and output are all one "
                         "type with a leading '%s' and for %d other recorded shapes; not recorded for this shape"
                         % ("Sum" if prim == "+" else "Product", shape[0], ", ".join(tname(t) for t in shape[1]),
                            tname(to), prim, len(NAN_ORDER_SHAPES)))
    if prim == "*" and any(o == "/" and x == 0 for o, x in zip(ops, xs)):
        # a NaN with a zero divisor: Simulink's division-by-zero handling gives the host CPU's default NaN, not the
        # NaN operand (recordings: Product '*/' single / single into double, single / double into single, double /
        # single into double, with fxpDivisionByZero) -- recorded for the two-input '*/' whose inputs and output are
        # not all one type only
        dflt = F.to_single(F.HOST_NAN) if to == SINGLE else F.HOST_NAN
        if lead and ops == "*/" and not same:
            return dflt
        if shape in DIV0_PROPAGATE_SHAPES:
            return res
        if len(outs(nans + [dflt])) > 1:
            raise FloatError("UNSUPPORTED", None, "a NaN operand with a zero divisor in a Product %r with %s inputs "
                             "and a %s output: the result (the default NaN or the NaN operand) is recorded for a "
                             "two-input '*/' whose inputs and output are not all one type (the default NaN) and for "
                             "'*/', '**/', '*/*' all double or all single (the NaN operand); not recorded for this "
                             "shape" % (shape[0], ", ".join(tname(t) for t in shape[1]), tname(to)))
    return res


def _combine(xs, ops, op_fn, work, new_first):
    """The operands xs (already in the work type) combined left to right; new_first: an addition / multiplication
    takes the new operand first (x op acc)."""
    acc = 0.0 if op_fn is _sum_op and "+" not in ops else None
    for x, o in zip(xs, ops):
        if acc is None:
            acc = op_fn(None, x, o, work)
        elif new_first and o in "+*":
            acc = op_fn(x, acc, o, work)
        else:
            acc = op_fn(acc, x, o, work)
    return acc


def canon_nan(x):
    """Map any NaN to Python's quiet NaN (unused). Simulink's NaN sign bit is platform-dependent (see the
    nan_outputs hint below), so this is not a model of Simulink's output."""
    return math.nan if math.isnan(x) else x


def _sum_op(acc, x, o, t):
    if acc is None:
        return x if o == "+" else F.neg(x)
    return F.add(acc, x, t) if o == "+" else F.sub(acc, x, t)


def _prod_op(acc, x, o, t):
    if acc is None:
        return x if o == "*" else F.div(1.0, x, t)
    return F.mul(acc, x, t) if o == "*" else F.div(acc, x, t)


def _signalling_nan(x):
    """A NaN whose quiet bit is clear (a single carries its word in the double's high bits, F.from_hex)."""
    return math.isnan(x) and not (F._nan_word(x) >> 51) & 1


def _check_arithmetic_nan(bt, b, ts, xs, out, where):
    """NaN results are answered with the engine's NaN bit patterns (invalid operations give the default NaN, a NaN
    operand propagates). A signalling NaN operand is quietened by some blocks and not by others in Simulink: it is
    answered only on the recorded shapes (double Unary Minus quietens it; Gain, a two-input Sum adding it, a Product
    multiplying it or dividing by a nonzero number pass it on quietened) and refused elsewhere."""
    for i, value in enumerate(out):
        if not math.isnan(value):
            continue
        operands = [values[i] for values in xs]
        if not any(_signalling_nan(x) for x in operands):
            continue
        if bt == "UnaryMinus":
            if ts and ts[0] == DOUBLE:
                continue
        else:
            nan_ports = [port for port, x in enumerate(operands) if math.isnan(x)]
            if bt == "Gain":
                # The finite Gain parameter was validated when this block was evaluated.
                continue
            if len(nan_ports) == 1 and len(operands) == 2:
                ops = _norm(bt, "Inputs", b["Inputs"])
                if bt == "Sum" and ops[nan_ports[0]] == "+":
                    continue
                if bt == "Product" and (ops == "**" or (ops == "*/" and operands[1] != 0)):
                    continue
        raise FloatError("UNSUPPORTED", where, "%s at sample %d: a signalling NaN operand (quiet bit clear) is "
                         "quietened by some blocks and not by others in Simulink and is not recorded for this "
                         "block's shape; give a quiet NaN (quiet bit set) or a number" % (bt, i))


_NAN_LIVE = [False]


def _evaluate_block(name, *args, **kwargs):
    t, values = _evaluate_block_values(name, *args, **kwargs)
    if F.NAN_WATCH is not None and _NAN_LIVE[0] and t in FLOATS and any(isinstance(v, float) and math.isnan(v) for v in values or ()):
        F.NAN_WATCH.add(name)
    return t, values


def _evaluate_block_values(name, block, blocks, dests, ports, types, inputs, nsteps, check_values, overflow_mode,
                    dti_clock=None, lines=None, clocked=False):
    bt = block["type"]
    where = "design.blocks." + name
    params = dict(lib_defaults(bt), **block)
    if bt != "Outport" and any(xs and isinstance(xs[0], tuple) for xs in inputs):
        # a review: a double Column Direct Lookup Table's column (a vector) into a Gain / Abs / Data Type
        # Conversion reached scalar arithmetic (INTERNAL TypeError); the float path has no other vector signals and
        # answers the column only straight into untyped Outports (recordings E3)
        raise FloatError("UNSUPPORTED", where, "a vector signal (a double Column Direct Lookup Table's column) into "
                         "a %s is not recorded on the floating-point path; only straight into untyped Outports" % bt)
    if bt == "Sum" and "AccumDataTypeStr" in block and \
            str(block["AccumDataTypeStr"]).strip() != INHERIT_RULE:
        # recordings: a floating-point accumulator is honoured -- the operands are converted to it and added in it,
        # the result converted to the output type (a single accumulator on two doubles rounds every sum to single);
        # A fixed-point accumulator uses its recorded quantization and overflow at each addition.
        text = str(block["AccumDataTypeStr"]).strip()
        acc_t = types[0] if text == "Inherit: Same as first input" and types else parse_type(text)
        # a fixed-point accumulator: only on the recorded designs (admitted by the request-level recording match)
        fixed_ok_ = isinstance(acc_t, tuple) and where[len("design.blocks."):] in _HW.get("fxacc_ok", ())
        if acc_t not in FLOATS and not fixed_ok_:
            raise FloatError("UNSUPPORTED", where + ".AccumDataTypeStr", "Sum accumulator type %r (%s here): "
                             "Simulink adds in that type; the floating-point path answers a double / single "
                             "accumulator, the default %r, and a fixed-point accumulator only on one recorded shape "
                             "(an Inport and a double Constant into a Sum '++' and one untyped Outport, with a "
                             "recorded input type, Constant, accumulator, output, rounding and saturation); this "
                             "design is outside that shape"
                             % (text, tname(acc_t) if acc_t in FLOATS or isinstance(acc_t, tuple) else acc_t,
                                INHERIT_RULE))
        if acc_t == "single" and str(params["OutDataTypeStr"]).strip() == INHERIT_RULE and \
                DOUBLE in types and any(isinstance(t, tuple) for t in types) and _HW["asic"]:
            # answered with a double output; Simulink compiles single there
            raise FloatError("UNSUPPORTED", where + ".AccumDataTypeStr", "a Sum of fixed-point and double operands with a "
                             "single accumulator and the output type by the internal rule on ASIC / FPGA hardware "
                             "(Simulink's output type is single there): write OutDataTypeStr")
        params["_accum"] = acc_t
    matrix = bt == "Product" and "Multiplication" in block and \
        str(block["Multiplication"]).strip() == "Matrix(*)"
    if matrix:
        # recordings: a two-input '**' whose inputs and output are all double or all single is the scalar product
        # a * b in matrix mode too (equal to the element-wise answer); other matrix-mode shapes differ (three
        # doubles: not left to right) or stop Simulink (two singles divided into a double: MatMultDivOnlyDblAndSgl)
        ops_ = _norm(bt, "Inputs", block.get("Inputs", "**"))
        try:
            to_ = _out_type_of(bt, params, types, where) if len(types) == 2 else None
        except FloatError:
            to_ = None
        if ops_ == "**" and len(types) == 2 and to_ in FLOATS and all(t == to_ for t in types):
            matrix = "scalar"
    if bt == "Product" and "Multiplication" in block and \
            str(block["Multiplication"]).strip() != "Element-wise(.*)" and matrix != "scalar":
        # recordings: in matrix mode Simulink multiplies in matrix-product order (three doubles: not left to right)
        # and stops on type combinations it does not allow there (two singles divided into a double:
        # MatMultDivOnlyDblAndSgl); the floating-point path models only the element-wise product
        raise FloatError("UNSUPPORTED", where + ".Multiplication", "Product Multiplication %r: Simulink runs a matrix "
                         "product / inverse in that mode (its own operand order and type rules); the floating-point "
                         "path models only 'Element-wise(.*)' and does not ignore it"
                         % str(block["Multiplication"]).strip())
    if bt in ("Constant", "DataTypeConversion", "Abs", "Outport"):
        expected = [] if bt == "Constant" else [1]
        if ports != expected:
            raise FloatError("BAD_CONNECTION", where, "%s expects input ports %s" % (bt, expected))
    if bt in ("Sum", "Product", "MinMax", "Switch"):
        _check_float_ports(bt, params, ports, where)
    if bt == "DiscreteIntegrator" and types and types[0] in FLOATS:
        if dti_clock is None:
            raise FloatError("UNSUPPORTED_RATE", where, "multirate floating-point integration is not recorded")
        return _dti_float(block, types, inputs, where, dti_clock.resolve(blocks, where), blocks)
    bp = _backprop(name, params, blocks, dests, where, lines)
    if bp:
        params["OutDataTypeStr"] = bp
        if bt in ("Lookup1D", "Lookup2D") and lines is not None and _lut_bp_one_converter(dests, blocks, lines):
            params["_lkbp"] = True   # the one-converter shape (a 2-D matrix-literal table is read in column order)
    if bt in LOOKUPS:
        return _lookup(bt, params, types, inputs, nsteps, where, check_values)
    if bt == "DirectLookupND":
        return _direct_lookup(params, types, inputs, ports, where)
    out_type, values = _block(bt, params, types, inputs, nsteps, where, overflow_mode)
    if matrix == "scalar":
        for i, (a_, b_) in enumerate(zip(*inputs)):
            if math.isnan(a_) and math.isnan(b_) and F.bits(F.quiet_nan(a_), out_type) != F.bits(F.quiet_nan(b_),
                                                                                                  out_type):
                raise FloatError("UNSUPPORTED", where + ".Multiplication", "Product in matrix mode at step %d: "
                                 "two NaN operands of different values; which one Simulink's matrix product passes on "
                                 "is not recorded" % i)
        if any(math.isnan(v) for v in values):
            raise FloatError("UNSUPPORTED", where + ".Multiplication", "Product in matrix mode at step %d gives a NaN: the sign of a NaN here is not recorded" % next(
                i for i, v in enumerate(values) if math.isnan(v)))
        values = [v + 0.0 for v in values]   # (a matrix product starts its sum at +0, so no product is -0: the original on a Mac, 28 December 2026)
    if bt == "DiscreteFir" and values and isinstance(values[0], tuple):
        # a column of coefficients: one filter per row, a vector output (recorded straight into untyped Outports, in
        # single-rate designs)
        if clocked or not dests or any(blocks[d]["type"] != "Outport" or str(blocks[d].get(
                "OutDataTypeStr", "Inherit: auto")).strip() != "Inherit: auto" or "PortDimensions" in blocks[d]
                for d in dests):
            raise FloatError("UNSUPPORTED", where, "a floating-point Discrete FIR Filter with a column of "
                             "coefficients (one filter per row, a vector output) is recorded only straight into "
                             "untyped Outports in a single-rate design")
    if check_values and out_type in FLOATS and bt in ("Sum", "Product", "Gain", "UnaryMinus") and \
            name not in (_HW.get("nan_ok") or ()):
        _check_arithmetic_nan(bt, params, types, inputs, values, where)
    return out_type, values


def simulate(design, inputs, nsteps, clock=None, *, check_values=True, overflow_mode="error", dti_clock=None):
    """design: {blocks, lines}; inputs: {Inport: (type, [values])}. Returns {Outport: (type, [values])} and the
    compiled types {block: type}. clock (a multirate design, see _clocked): {"stop": the stop time}; each block then
    runs at its own hits and the outputs are (type, [values], (period, offset, [times]))."""
    design = _lower_pl(design)
    if clock is not None:
        return _simulate_clocked(design, inputs, clock["stop"], check_values, overflow_mode)
    blocks, lines = design["blocks"], design["lines"]
    if dti_clock is None:
        dti_clock = _IntegratorClock()
    src = {n: {} for n in blocks}
    for ln in lines:
        src[ln["dst"]][int(ln.get("dport", 1))] = ln["src"]
    dests = {n: [ln["dst"] for ln in lines if ln["src"] == n] for n in blocks}
    if _has_loop(blocks, src):
        return _simulate_loop(design, inputs, nsteps, src, dests, check_values, overflow_mode, dti_clock)
    types, vals, done = {}, {}, set()
    for n, (t, v) in inputs.items():
        types[n], vals[n] = t, v
        done.add(n)
    order = []
    pending = [n for n in blocks if n not in done]
    while pending:
        progress = False
        for n in list(pending):
            ins = [src[n][k] for k in sorted(src[n])]
            if all(i in done for i in ins):
                order.append(n)
                done.add(n)
                pending.remove(n)
                progress = True
                b = blocks[n]
                ts = [types[i] for i in ins]
                xs = [vals[i] for i in ins]
                types[n], vals[n] = _evaluate_block(n, b, blocks, dests[n], sorted(src[n]), ts, xs,
                                                    nsteps, check_values, overflow_mode, dti_clock, lines)
        if not progress:
            raise FloatError("UNSUPPORTED", "design", "a feedback loop with floating-point signals is not recorded")
    outs = {n: (types[n], vals[n]) for n in blocks if blocks[n]["type"] == "Outport"}
    return outs, types


def _has_loop(blocks, src):
    """True when the graph (src: {block: {port: source}}) has a cycle (iterative: no recursion limit)."""
    indeg = {n: 0 for n in blocks}
    outs = {n: [] for n in blocks}
    for n in blocks:
        for m in src.get(n, {}).values():
            if m in blocks:
                indeg[n] += 1
                outs[m].append(n)
    ready = [n for n in blocks if indeg[n] == 0]
    seen = 0
    while ready:
        m = ready.pop()
        seen += 1
        for n in outs[m]:
            indeg[n] -= 1
            if indeg[n] == 0:
                ready.append(n)
    return seen < len(blocks)


def _loop_members(d, src, dests):
    """The blocks on a cycle through block d."""
    def reach(start, nxt):
        got, todo = set(), [start]
        while todo:
            x = todo.pop()
            for y in nxt(x):
                if y not in got:
                    got.add(y)
                    todo.append(y)
        return got
    return reach(d, lambda x: dests.get(x, [])) & reach(d, lambda x: list(src.get(x, {}).values()))


LOOP_CUT = ("UnitDelay",)   # the loops recorded close through a Unit Delay


def _simulate_loop(design, inputs, nsteps, src, dests, check_values, overflow_mode, dti_clock):
    """A design with a feedback loop on floating-point signals -- recordings of a Sum '++' and a Unit Delay in a loop,
    double and single (every step equal): every loop must pass through a Unit Delay, whose output at step k is its
    input at step k - 1 (the initial condition first); the other blocks are simulated step by step in the order the
    cut graph gives. The Unit Delay's type is its input's: the loop's types are resolved as the narrowest float type
    (single before double) that reproduces itself around the loop; no other block with state is taken in a looped
    design (not recorded)."""
    import itertools
    blocks, lines = design["blocks"], design["lines"]
    cut = [n for n in blocks if blocks[n]["type"] in LOOP_CUT]
    src_c = {n: ({} if n in cut else src[n]) for n in blocks}
    if _has_loop(blocks, src_c):
        raise FloatError("UNSUPPORTED", "design", "a feedback loop with floating-point signals is recorded only "
                         "through a Unit Delay")
    for n, b in blocks.items():
        if b["type"] in ("Delay", "DiscreteIntegrator", "DiscreteFir", "DirectLookupND") or b["type"] in LOOKUPS + (
                "Prelookup", "PrelookupF", "InterpolationUsingPrelookup"):
            raise FloatError("UNSUPPORTED", "design.blocks." + n, "a %s in a design with a feedback loop on "
                             "floating-point signals is not recorded (the recorded loops: a Sum and a Unit Delay)"
                             % b["type"])
    order, done = [], set(inputs) | set(cut)
    pending = [n for n in blocks if n not in done]
    while pending:
        n = next(x for x in pending if all(i in done for i in src_c[x].values()))
        order.append(n)
        done.add(n)
        pending.remove(n)

    def run(dtypes, n_):
        types = {n: t for n, (t, _v) in inputs.items()}
        types.update(dtypes)
        vals = {n: list(v[:n_]) for n, (_t, v) in inputs.items()}
        state = {}
        for d in cut:
            b = dict(lib_defaults("UnitDelay"), **blocks[d])
            _t, v_ = _block("UnitDelay", b, [dtypes[d]], [[]], 1, "design.blocks." + d, overflow_mode)
            state[d] = v_[0]
            vals[d] = []
        for n in order:
            vals[n] = []
        for k in range(n_):
            for d in cut:
                vals[d].append(state[d])
            for n in order:
                ins = [src[n][p] for p in sorted(src[n])]
                t_, v_ = _evaluate_block(n, blocks[n], blocks, dests[n], sorted(src[n]), [types[i] for i in ins],
                                         [[vals[i][k]] for i in ins], 1, check_values, overflow_mode, dti_clock,
                                         lines)
                types[n] = t_
                vals[n].append(v_[0])
            for d in cut:
                (i,) = [src[d][p] for p in sorted(src[d])]
                if types[i] != dtypes[d]:
                    return None
                state[d] = vals[i][k]
        return types, vals
    found = None
    for combo in itertools.product((SINGLE, DOUBLE), repeat=len(cut)):
        if run(dict(zip(cut, combo)), 1) is not None:
            found = dict(zip(cut, combo))
            break
    if found is None:
        raise FloatError("UNSUPPORTED", "design", "a feedback loop whose Unit Delay is not of one floating-point type "
                         "around the loop is not on the float path")
    types, vals = run(found, nsteps)
    for d in cut:
        for n in sorted(_loop_members(d, src, dests)):
            ins_t = [types[i] for i in src[n].values()]
            if types[n] == found[d] == DOUBLE and blocks[n]["type"] == "Sum" and \
                    _fp3_sum_loop(design, n, types) is None:
                continue   # the recorded loop with a fixed-point operand (FP3)
            if types[n] != found[d] or any(t != found[d] for t in ins_t):
                # recorded: every signal into and around the loop of the Unit Delay's one float type (double,
                # single); a loop mixing types (a fixed-point or other float operand) is not
                raise FloatError("UNSUPPORTED", "design.blocks." + n, "a feedback loop on floating-point signals is "
                                 "recorded with every signal into and around it of one type (%s here); %s %s has %s%s"
                                 % (found[d], blocks[n]["type"], n, ", ".join(tname(t) for t in ins_t + [types[n]]),
                                    ("; the one recorded loop with a fixed-point operand is not this one: " +
                                     _fp3_sum_loop(design, n, types)) if blocks[n]["type"] == "Sum" and
                                    types[n] == found[d] == DOUBLE else ""))
    outs = {n: (types[n], vals[n]) for n in blocks if blocks[n]["type"] == "Outport"}
    return outs, types


def _st_parse(b, n, inport=False):
    """A block's SampleTime as (period, offset), None for inherited (-1) or constant (inf) -- the multirate engine's
    parser (engine/fxmultirate._sample_time: Simulink's rejections of malformed / out-of-range values)."""
    import fxgraph_lib as _G
    import fxmultirate as _MR
    v = str(b.get("SampleTime", "inf" if b.get("type") == "Constant" else "-1")).strip()
    if v in ("inf", "Inf"):
        if b.get("type") != "Constant":
            raise FloatError("BAD_PARAM", "design.blocks.%s.SampleTime" % n, "infinite sample time on %s: Simulink "
                             "accepts inf on constant blocks only (InvTsParamSetting_Constant)" % b.get("type"))
        return None
    try:
        t, o = _MR._sample_time(b, "design.blocks." + n, with_offset=True)
    except _G.GraphError as e:
        raise FloatError(e.code, e.where, e.message)
    if t is None:
        return None
    if o and not inport:
        raise FloatError("UNSUPPORTED_RATE", "design.blocks.%s.SampleTime" % n, "a sample-time offset on %s on the "
                         "floating-point path is not recorded (Inports only)" % b.get("type"))
    return t, o


def _simulate_clocked(design, inputs, stop, check_values, overflow_mode):
    """A design whose blocks run at different sample times, scheduled as
    Simulink compiles them in SingleTasking mode -- an Inport at its SampleTime (-1: period 1), its samples at
    offset + k * period up to the stop time; a block with an explicit period runs at its own hits and reads its inputs
    there; an inherited block (and every Outport) takes the rate of its inputs. Recorded in Simulink: two chains at
    periods 1 and 2; a block at period 2 reading a period-1 signal at its own hits. Refused as not recorded: an
    explicit-rate block whose input has no sample at each of its hits (a held slower signal, or off its grid), an
    inherited block fed at different rates, an explicit period on a Constant, an output with no period (constants
    only). All float blocks are stateless, so a block's value at a hit depends
    only on its inputs' values at that time."""
    from fractions import Fraction as _Fr
    blocks, lines = design["blocks"], design["lines"]
    src = {n: {} for n in blocks}
    for ln in lines:
        src[ln["dst"]][int(ln.get("dport", 1))] = ln["src"]
    dests = {n: [ln["dst"] for ln in lines if ln["src"] == n] for n in blocks}
    types, vals, clk, done = {}, {}, {}, set()

    def hits(P, o):
        import fxmultirate
        end = fxmultirate.grid_stop(stop, P, o)
        count = int((end - o) // P) + 1 if end >= o else 0
        if count > fxmultirate.MAX_BASE_STEPS:
            raise FloatError("LIMIT_EXCEEDED", "stop_time", "signal grid exceeds the supported sample count")
        return [o + i * P for i in range(count)]

    for n, (t, v) in inputs.items():
        P, o = _st_parse(blocks[n], n, inport=True) or (_Fr(1), _Fr(0))
        hs = hits(P, o)
        if len(v) < len(hs):
            raise FloatError("BAD_INPUT", "inputs." + n, "input %s has %d samples; its period %s up to stop_time %s "
                             "needs %d" % (n, len(v), P, stop, len(hs)))
        types[n], vals[n], clk[n] = t, v[:len(hs)], (P, o, hs)
        done.add(n)
    pending = [n for n in blocks if n not in done]
    while pending:
        progress = False
        for n in list(pending):
            ins = [src[n][k] for k in sorted(src[n])]
            if not all(i in done for i in ins):
                continue
            done.add(n)
            pending.remove(n)
            progress = True
            b = blocks[n]
            bt, where = b["type"], "design.blocks." + n
            own = None if any(ch in n for ch in "\x1d\x1e\x1f") else _st_parse(b, n)
            if own is not None and bt == "Constant":
                raise FloatError("UNSUPPORTED_RATE", where + ".SampleTime", "a Constant with its own sample time on "
                                 "the floating-point path is not recorded (inf / inherited only)")
            rin = sorted({clk[i][:2] for i in ins if clk[i] is not None})
            held_ = False
            if own is None and len(rin) > 1 and bt in HELD_MEET_CLASSES and tuple(rin) == HELD_MEET_RATES:
                # recorded (SingleTasking): the block and what inherits from it run at [1 0], each input held since
                # its last hit and 0 before its first
                own, held_ = (Fraction(1), Fraction(0)), True
            if own is None:
                if len(rin) > 1:
                    raise FloatError("UNSUPPORTED_RATE", where, "%s inherits its rate from inputs at different sample "
                                     "times (%s); on the floating-point path that is not recorded -- give the block "
                                     "its own SampleTime or bring the inputs to one rate" % (
                                         bt, ", ".join("[%s %s]" % r for r in rin)))
                own = rin[0] if rin else None
            elif not held_:
                for i in ins:
                    if clk[i] is None:
                        continue
                    Pi, oi, _h = clk[i]
                    if oi != own[1] or ((own[0] / Pi).denominator != 1):
                        raise FloatError("UNSUPPORTED_RATE", where, "%s at period %s reads %s at [%s %s]: the input has "
                                         "no sample at each of the block's hits (Simulink would hold it); that is "
                                         "not recorded on the floating-point path -- bring the input to the block's "
                                         "rate first" % (bt, own[0], i, Pi, oi))
                    if Pi != own[0]:
                        import rate_shapes
                        rate_shapes.floating(bt, own[0], Pi, where)
            hs = hits(*own) if own is not None else [None]
            xs = []
            for i in ins:
                if clk[i] is None:
                    xs.append([vals[i][0]] * len(hs))
                elif held_:
                    Pi, oi, _h = clk[i]
                    z_ = 0.0 if types[i] in FLOATS else 0
                    xs.append([vals[i][int((t_ - oi) // Pi)] if t_ >= oi else z_ for t_ in hs])
                else:
                    Pi, oi, _h = clk[i]
                    xs.append([vals[i][int((t_ - oi) / Pi)] for t_ in hs])
            ts = [types[i] for i in ins]
            if bt == "UnitDelay":
                # the float path's Unit Delay is recorded in single-rate designs only
                raise FloatError("UNSUPPORTED_RATE", where, "a Unit Delay on the floating-point path is recorded in "
                                 "single-rate designs only")
            types[n], vals[n] = _evaluate_block(n, b, blocks, dests[n], sorted(src[n]), ts, xs,
                                                len(hs), check_values, overflow_mode, lines=lines, clocked=True)
            clk[n] = (own[0], own[1], hs) if own is not None else None
        if not progress:
            raise FloatError("UNSUPPORTED", "design", "a feedback loop with floating-point signals is not recorded")
    outs = {}
    for n in blocks:
        if blocks[n]["type"] != "Outport":
            continue
        if clk[n] is None:
            raise FloatError("UNSUPPORTED_RATE", "design.blocks." + n, "an output fed by constants only in a multirate "
                             "design on the floating-point path is not recorded")
        outs[n] = (types[n], vals[n], clk[n])
    return outs, types


ELEMENTWISE_IO = ("Inport", "Outport", "DataTypeConversion", "Constant", "Abs")


def _bp_switch_ctl_chain(n, blocks, lines):
    """Recordings (40 designs run, host and ASIC): the recorded shape in which a source typed 'Inherit via back
    propagation' compiles to double -- a Constant (or a Data Type Conversion left at its default) into port 2 of a
    two-input internal-rule Sum or MinMax, whose output reaches the CONTROL port of a Switch either directly or through
    exactly one Unit Delay, Abs, Saturation or Unary Minus with an inherited type, each block with that one
    destination. Simulink then compiles the source, the Sum / MinMax and the block between as double (the Switch
    compares in double; its data ports keep their fixed-point type). Returns the chain [source, Sum / MinMax,
    (between,) Switch] or None. Only the shape: the block keys are locked to the recorded tuples by BPSW_KEYS
    (in_domain)."""
    b = blocks.get(n) or {}
    if b.get("type") == "Constant":
        if str(b.get("OutDataTypeStr", "")).strip() != BACKPROP:
            return None
    elif b.get("type") == "DataTypeConversion":
        if str(b.get("OutDataTypeStr", BACKPROP)).strip() != BACKPROP:
            return None
    else:
        return None

    def outs(x):
        return [(ln["dst"], int(ln.get("dport", 1))) for ln in lines if ln["src"] == x]

    def ins(x):
        return [ln for ln in lines if ln["dst"] == x]
    o = outs(n)
    if len(o) != 1 or o[0][1] != 2:
        return None
    m = o[0][0]
    bm = blocks.get(m) or {}
    if bm.get("type") not in ("Sum", "MinMax") or len(ins(m)) != 2 or \
            str(bm.get("OutDataTypeStr", INHERIT_RULE)).strip() != INHERIT_RULE:
        return None
    chain = [n, m]
    x = m
    for _hop in range(2):
        o = outs(x)
        if len(o) != 1:
            return None
        d, port = o[0]
        bd = blocks.get(d) or {}
        if bd.get("type") == "Switch":
            return chain + [d] if port == 2 else None
        if _hop == 1 or bd.get("type") not in ("UnitDelay", "Abs", "Saturation", "UnaryMinus") or \
                not str(bd.get("OutDataTypeStr", "Inherit: Same as input")).strip().startswith("Inherit"):
            return None
        chain.append(d)
        x = d
    return None


def _lut_bp_one_converter(dst, blocks, lines):
    """The recorded #28 / #35 shape of a back-propagated 1-D / 2-D Lookup Table (see _backprop): its one destination
    (one line) is a Gain or a Data Type Conversion whose OutDataTypeStr is an explicit fixdt / integer name, and that
    block has exactly one line, into an Outport that is untyped or typed with the very same type."""
    if len(dst) != 1:
        return False
    k = dst[0]
    bk = blocks.get(k) or {}
    if bk.get("type") not in ("Gain", "DataTypeConversion"):
        return False
    outs = [ln["dst"] for ln in lines if ln["src"] == k]
    if len(outs) != 1 or (blocks.get(outs[0]) or {}).get("type") != "Outport":
        return False
    yt = str(blocks[outs[0]].get("OutDataTypeStr", "Inherit: auto")).strip()
    kd = str(bk.get("OutDataTypeStr", "")).strip()
    if bk["type"] == "DataTypeConversion" and kd == BACKPROP:
        # the conversion itself back-propagated from a typed Outport: it takes that type (recorded, 50 designs)
        kd = yt
    try:
        kt = parse_type(kd)
    except FloatError:
        return False
    if not isinstance(kt, tuple):
        return False
    if yt == "Inherit: auto":
        return True
    try:
        return parse_type(yt) == kt
    except FloatError:
        return False


def _lut_bp_double_design(design):
    """Whether a block of the design is a back-propagated 1-D / 2-D Lookup Table in the recorded one-converter shape
    (_lut_bp_one_converter): it compiles to double, so the float path's refusal is the honest reason."""
    blocks, lines = design.get("blocks") or {}, design.get("lines") or []
    return any(isinstance(b, dict) and b.get("type") in ("Lookup1D", "Lookup2D") and
               str(b.get("OutDataTypeStr", "")).strip() == BACKPROP and
               _lut_bp_one_converter([ln["dst"] for ln in lines if ln.get("src") == n], blocks, lines)
               for n, b in blocks.items())


def _lut_bp_conv_blocks(design, keys, asic):
    """(blocks answered, {block: reason}) of the recorded one-converter shape (_lut_bp_one_converter): the Lookup, its
    Gain / Data Type Conversion and the Outport, each inside the span the native grids record (LKB_SPAN)."""
    blocks, lines = design["blocks"], design["lines"]
    kmap = {n: json.loads(k) for n, k in keys}
    ok, bad = set(), {}
    for n, b in blocks.items():
        if not (isinstance(b, dict) and b.get("type") in ("Lookup1D", "Lookup2D") and
                str(b.get("OutDataTypeStr", "")).strip() == BACKPROP):
            continue
        dst = [ln["dst"] for ln in lines if ln["src"] == n]
        if not _lut_bp_one_converter(dst, blocks, lines):
            continue
        k = dst[0]
        y = [ln["dst"] for ln in lines if ln["src"] == k][0]
        why = _lkb_outside(design, n, k, y, kmap, asic)
        if why:
            bad[n] = "a back-propagated %s into %s %s: %s" % (b["type"], blocks[k]["type"], k, why)
        else:
            ok |= {n, k, y}
    return ok, bad


def _lkb_outside(design, n, k, y, kmap, asic):
    """None when the Lookup n -> converter k -> Outport y is inside the recorded span, else the field outside.
    Recorded (native grids, 1-D and 2-D, host and ASIC/FPGA): inputs straight from Inports, one fixed-point type of 6
    to 16 bits (fraction 0 to the word length less the sign bit); table 'Inherit: Same as output' (double, values
    within +-1024) or fixdt of 6 to 24 bits (fraction 0 to w - s); 2 to 8 breakpoints (1-D) or 2 to 5 per dimension
    (2-D); Flat / Nearest / Linear point-slope, ExtrapMethod Clip, UseLastTableValue on / off, every RndMeth,
    saturation on / off. The Gain: a scalar k / 4 with 1 <= |k| <= 12, internal-rule parameter type; the Gain / Data
    Type Conversion output fixdt of 8 to 32 bits (fraction 0 to w - s) or int8 / int16 / int32 / uint8 / uint16, every
    RndMeth, saturation on / off, the conversion RWV or SI (or back-propagated from a typed Outport of such a fixdt).
    The Outport untyped or typed with the converter's type."""
    blocks, lines = design["blocks"], design["lines"]
    b, bk, by = blocks[n], blocks[k], blocks[y]
    hw = _HW.get("hw") or {}
    if any(x != "ProdHWDeviceType" for x in hw) or str(hw.get("ProdHWDeviceType", "ASIC/FPGA")).strip() not in (
            "ASIC/FPGA", "Intel->x86-64 (Windows64)"):
        return "hardware settings other than ProdHWDeviceType Intel->x86-64 (Windows64) or ASIC/FPGA (recorded: those two)"
    rnd7 = ("Floor", "Ceiling", "Convergent", "Nearest", "Round", "Simplest", "Zero")

    def fx_in(t, lo, hi):
        return isinstance(t, tuple) and lo <= t[1] <= hi and 0 <= t[2] <= t[1] - t[0]
    nd = 1 if b["type"] == "Lookup1D" else 2
    allowed = {"type", "ExtrapMethod", "InterpMethod", "OutDataTypeStr", "TableDataTypeStr", "RndMeth",
               "SaturateOnIntegerOverflow", "UseLastTableValue", "Table"} | \
        {"BreakpointsForDimension%d" % (d + 1) for d in range(nd)}
    for f_, v_ in b.items():
        if f_ in allowed or (f_ in LOOKUP_FIXED and str(v_).strip() == LOOKUP_FIXED[f_]) or (
                f_ in ("BreakpointsForDimension%dDataTypeStr" % (d + 1) for d in range(nd)) and
                str(v_).strip() == "Inherit: Same as corresponding input") or \
                (f_, str(v_).strip()) in (("InternalRulePriority", "Speed"),
                                          ("FractionDataTypeStr", "Inherit: Inherit via internal rule")) or (
                re.fullmatch(r"BreakpointsForDimension[12](FirstPoint|Spacing)", f_) and
                str(b.get("BreakpointsSpecification", "Explicit values")).strip() == "Explicit values"):
            continue
        return "Lookup parameter %s (recorded: the defaults)" % f_
    srcs = sorted((int(ln.get("dport", 1)), ln["src"]) for ln in lines if ln["dst"] == n)
    if [p_ for p_, _s in srcs] != list(range(1, nd + 1)) or any(
            blocks[s_]["type"] != "Inport" or set(blocks[s_]) != {"type"} for _p, s_ in srcs):
        return "the Lookup inputs are recorded straight from default Inports"
    tin = [parse_type(t_) if str(t_).startswith("fixdt(") else t_ for t_ in kmap[n][1]]
    if len(set(map(str, tin))) != 1 or not fx_in(tin[0], 6, 16):
        return "input types %s (recorded: one fixdt of 6 to 16 bits, fraction 0 to w - s)" % ", ".join(map(str, tin))
    if str(b.get("InterpMethod", "")).strip() not in ("Flat", "Nearest", "Linear point-slope") or \
            str(b.get("ExtrapMethod", "")).strip() != "Clip" or \
            str(b.get("UseLastTableValue", "off")).strip() not in ("on", "off") or \
            str(b.get("RndMeth", "Simplest")).strip() not in rnd7 or \
            str(b.get("SaturateOnIntegerOverflow", "off")).strip() not in ("on", "off"):
        return "InterpMethod / ExtrapMethod / UseLastTableValue / RndMeth / saturation (recorded: Flat, Nearest, " \
               "Linear point-slope; Clip)"
    for d in range(nd):
        try:
            m_ = len(_lookup_nums(b.get("BreakpointsForDimension%d" % (d + 1), ""), "bp"))
        except FloatError:
            return "breakpoints of dimension %d are recorded as a bracketed list of numbers" % (d + 1)
        if not 2 <= m_ <= (8 if nd == 1 else 5):
            return "%d breakpoints in dimension %d (recorded: 2 to %d)" % (m_, d + 1, 8 if nd == 1 else 5)
    tt_ = str(b.get("TableDataTypeStr", "Inherit: Same as output")).strip()
    if tt_ == "Inherit: Same as output":
        try:
            vals_, _sh = (terminal_values if nd == 2 else _lookup_table)(b.get("Table", ""), nd, "t")
        except FloatError:
            return "the table is recorded as a bracketed numeric literal"
        if any(not (abs(v_) <= 1024) for v_ in vals_):
            return "a double table value beyond +-1024 (recorded: within +-8)"
    else:
        try:
            tt = parse_type(tt_)
        except FloatError:
            tt = None
        if not fx_in(tt, 6, 24):
            return "table type %s (recorded: 'Inherit: Same as output' or fixdt of 6 to 24 bits, fraction 0 to w - s)" \
                % tt_
    if bk.get("SampleTime", "-1") not in ("-1", -1):
        return "the converter's SampleTime (recorded: inherited)"
    kd = str(bk.get("OutDataTypeStr", "")).strip()
    yd = str(by.get("OutDataTypeStr", "Inherit: auto")).strip()
    if any(f_ not in ("type", "OutDataTypeStr") for f_ in by):
        return "Outport parameters other than OutDataTypeStr (recorded: the defaults)"
    if bk["type"] == "Gain":
        if any(f_ not in ("type", "Gain", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow") and not (
                f_ == "ParamDataTypeStr" and str(bk[f_]).strip() == INHERIT_RULE) and not (
                f_ == "Multiplication" and str(bk[f_]).strip() == "Element-wise(K.*u)") for f_ in bk):
            return "Gain parameters other than Gain, OutDataTypeStr, RndMeth and saturation (recorded: the defaults)"
        g_ = str(bk.get("Gain", "1")).strip()
        try:
            q_ = Fraction(g_) * 4 if _NUM_LIT.match(g_) else None
        except (ValueError, ZeroDivisionError):
            q_ = None
        if q_ is None or q_.denominator != 1 or not 1 <= abs(q_) <= 12:
            return "Gain %r (recorded: a scalar k / 4 with 1 <= |k| <= 12)" % g_
    else:
        if any(f_ not in ("type", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "ConvertRealWorld")
               for f_ in bk):
            return "Data Type Conversion parameters other than the type, RndMeth, saturation and ConvertRealWorld"
        if str(bk.get("ConvertRealWorld", "Real World Value (RWV)")).strip() not in (
                "Real World Value (RWV)", "Stored Integer (SI)"):
            return "ConvertRealWorld %r" % bk.get("ConvertRealWorld")
        if kd == BACKPROP:
            kd = yd
            if not kd.startswith("fixdt("):
                return "a back-propagated conversion is recorded before an Outport typed fixdt only"
    if str(bk.get("RndMeth", "Floor")).strip() not in rnd7 or \
            str(bk.get("SaturateOnIntegerOverflow", "off")).strip() not in ("on", "off"):
        return "the converter's RndMeth / saturation"
    kt = parse_type(kd)
    if not (kd in ("int8", "int16", "int32", "uint8", "uint16") or (kd.startswith("fixdt(") and fx_in(kt, 8, 32))):
        return "converter output type %s (recorded: fixdt of 8 to 32 bits, fraction 0 to w - s; int8 / int16 / " \
               "int32 / uint8 / uint16)" % kd
    return None


def _backprop(n, b, blocks, dst, where, lines=None):
    """recordings (40 models): 'Inherit via back propagation' into Outports -- a typed Outport among
    the destinations gives its type; only untyped Outports: a Constant or a Data Type Conversion gives double (a Gain
    or Sum the input's type, the fixed-point path). Returns the resolved OutDataTypeStr, or None if not back
    propagated."""
    if str(b.get("OutDataTypeStr", "")).strip() != BACKPROP and not (
            b["type"] == "DataTypeConversion" and "OutDataTypeStr" not in b):
        return None
    if b["type"] == "Lookup2D" and dst and all(
            blocks[d]["type"] == "Outport" and blocks[d].get("OutDataTypeStr", "Inherit: auto") == "Inherit: auto"
            for d in dst):
        return DOUBLE
    if b["type"] == "Lookup1D" and dst and all(
            (blocks[d]["type"] == "Outport" and str(blocks[d].get("OutDataTypeStr", "Inherit: auto")).strip() in
             ("Inherit: auto", BACKPROP)) or
            (blocks[d]["type"] == "DataTypeConversion" and str(blocks[d].get("OutDataTypeStr", "")).strip().startswith(
                "fixdt(")) for d in dst):
        # backprop / recordings (45 designs run, host): a 1-D Lookup Table whose output
        # is back-propagated from untyped Outports or Data Type Conversions with an explicit type compiles to double
        # (neither passes a type back); the table and breakpoints keep their own types (see _lookup, form fixed_in)
        return "double"
    if b["type"] in ("Lookup1D", "Lookup2D") and lines is not None and _lut_bp_one_converter(dst, blocks, lines):
        # recordings (557 designs, host and ASIC/FPGA): a 1-D / 2-D Lookup Table whose one destination is
        # a Gain or a Data Type Conversion with an explicit fixed-point / integer output type, which drives one Outport
        # (untyped, or typed with that same type) -- the explicit type is not passed back: the lookup compiles to
        # double and the Gain / conversion converts double into its type. A typed Outport of another type stops
        # Simulink (MultipleErrors, 178 of 178 recorded); refused below as not recorded on this path.
        return "double"
    if b["type"] == "InterpolationUsingPrelookup" and dst and all(
            blocks[d]["type"] == "Outport" and str(blocks[d].get("OutDataTypeStr", "Inherit: auto")).strip() in
            ("Inherit: auto", BACKPROP) for d in dst):
        # recordings (96 designs run, host and ASIC): an Interpolation Using Prelookup whose output
        # is back-propagated from untyped Outports compiles to double (see _block, InterpolationUsingPrelookup)
        return "double"
    if lines is not None and _bp_switch_ctl_chain(n, blocks, lines):
        return "double"   # the recorded Switch-control shape (keys: BPSW_KEYS)
    if not dst or any(blocks[d]["type"] != "Outport" for d in dst):
        raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "back propagation on the float path is recorded "
                         "into Outports only")
    typed = sorted({str(blocks[d].get("OutDataTypeStr", "Inherit: auto")).strip() for d in dst} -
                   {"Inherit: auto", BACKPROP})
    if len(typed) > 1:
        raise FloatError("UNSUPPORTED", where, "back propagation into Outports of different types is not recorded")
    if typed:
        return typed[0]
    if b["type"] in ("Constant", "DataTypeConversion"):
        return "double"
    raise FloatError("UNSUPPORTED", where, "%s back-propagated into an untyped Outport takes its input's type "
                     "(fixed-point path)" % b["type"])


_HW = {"asic": False}   # the hardware of the request being simulated (set by in_domain / handle)
PL_F = "\x1df"   # the Prelookup's fraction port, an internal block (the fixed-point engine's lowering)


def _lower_pl(design):
    """A Prelookup's two outputs (k port 1, f port 2) as two blocks, as the fixed-point engine lowers it
    (fxgraph_lib._lower_prelookup: port 2 is the internal block 'P\x1df' of type PrelookupF)."""
    if not any(isinstance(b, dict) and b.get("type") == "Prelookup" for b in design.get("blocks", {}).values()):
        return design
    import fxgraph_lib as _G
    blocks, lines = _G._lower_prelookup(design["blocks"], design["lines"])
    return dict(design, blocks=blocks, lines=lines)


def _prelookup_kf(b, t, v):
    """(k, the fraction's stored integer, the fraction type) of a fixed-point Prelookup for one stored input value --
    the fixed-point engine's kernel (ref/fxcore._prelookup_kf, recordings:
    every k / f equal), so both paths give the same index and fraction."""
    import fxgraph_lib as _G
    s_, w_, f_ = t
    n = int(v) & ((1 << w_) - 1)
    case = {"params": b, "ins": [{"s": s_, "wl": w_, "fl": f_, "bin": format(n, "0%db" % w_)}],
            "hw": {"ProdHWDeviceType": "ASIC/FPGA->ASIC/FPGA"} if _HW["asic"] else None}
    return _G.fc._prelookup_kf(case)


def _check_float_ports(bt, b, ports, where):
    import blockspec
    import fxnum
    if bt == "Switch":
        count = 3
    else:
        raw = str(b["Inputs"]).strip()
        signs = blockspec.PORT_COUNTS[bt][1]
        if bt in ("Sum", "Product") and raw and set(raw) <= set("+-*/|") and set(raw) - set(signs):
            raise FloatError("BAD_PARAM", where + ".Inputs", "%s does not accept this combination of "
                             "port operators: %r" % (bt, raw))
        if bt == "Product" and "|" in raw:
            raise FloatError("UNSUPPORTED", where + ".Inputs", "Product port separators are not recorded")
        value = fxnum.port_count(raw, signs)
        if isinstance(value, fxnum.NumError):
            raise FloatError(value.code, where + ".Inputs", value.message)
        count = int(value) if value.isdigit() else len(value.replace("|", ""))
        if not count or (bt == "MinMax" and not value.isdigit()):
            raise FloatError("BAD_PARAM", where + ".Inputs", "Expected a positive input count")
        b["Inputs"] = value
    if len(ports) != count or any(port != i for i, port in enumerate(ports, 1)):
        raise FloatError("UNSUPPORTED", where, "%s requires connections to ports 1 through %d for this setting"
                         % (bt, count))


def _same_dt(bt, b, ts, where):
    """InputSameDT on a Sum / Product / MinMax / Switch / Relational Operator, as on the fixed-point path (fxgraph_lib
    INPUT_SAME_DT_DEFAULT: an sfix8_En4 and a double into a Sum with InputSameDT 'on' is InputPortDataTypeMismatch in
    Simulink): 'on' with data inputs of different types is rejected."""
    import fxgraph_lib as _G
    if bt not in ("Sum", "Product", "MinMax", "Switch", "RelationalOperator"):
        return
    data = [t for k, t in enumerate(ts) if not (bt == "Switch" and k == 1)]
    if len({tname(t) for t in data}) < 2:
        return
    if str(b.get("InputSameDT", _G.INPUT_SAME_DT_DEFAULT[bt])).strip() == "on":
        raise FloatError("PORT_TYPE_INVALID", where, "InputSameDT is on but the data inputs have different types %s "
                         "(Simulink rejects the model: InputPortDataTypeMismatch)" % ", ".join(tname(t) for t in data))


def _single_parameter(value, where, mode):
    rounded = F.to_single(value)
    if math.isinf(rounded) and mode == "error":
        raise FloatError("PORT_TYPE_INVALID", where, "Parameter exceeds the single range "
                         "(SimulinkFixedPoint:util:fxpParameterOverflow)")
    return rounded


def _single_block_parameter(value, where, what, mode):
    """A finite parameter of a block on a single signal (Unit Delay / Delay initial condition, Discrete FIR
    coefficient): beyond the single range (rounding to +-Inf) Simulink stops with fxpParameterOverflow under its default
    diagnostics (recorded, as for the Gain); under other ParameterOverflowMsg settings what Simulink does is not
    recorded."""
    if math.isfinite(value) and math.isinf(F.to_single(value)):
        if mode != "error":
            raise FloatError("UNSUPPORTED", where, "%s %s outside the single range is recorded only as Simulink's "
                             "fxpParameterOverflow stop (ParameterOverflowMsg 'error'); under %r it is not recorded"
                             % (what, _num(Fraction(value)), mode))
        _single_parameter(value, where, "error")
    return F.to_single(value)


def _switch_threshold(b, control, where, mode):
    import fxgraph_lib as G
    value = _const_value(b.get("Threshold", "0"))
    if not math.isfinite(value):
        raise FloatError("BAD_PARAM", where, "An active Switch Threshold must be finite "
                         "(Simulink:dialog:ParameterValiditySignFinitenessErrorMessage)")
    if control == SINGLE:
        return _single_parameter(value, where, mode)
    if isinstance(control, tuple):
        try:
            G._param_overflow(value, control, where, "Switch threshold", mode=mode)
        except G.GraphError as e:
            raise FloatError(e.code, e.where, e.message) from e
        # Compare the stored integer with the threshold in the same units.
        return G._quant_param(value, *control)
    if control == BOOL:
        raise FloatError("UNSUPPORTED", where, "Threshold quantization for a boolean control is outside the supported floating-point shapes")
    return value


def _block(bt, b, ts, xs, nsteps, where, overflow_mode):
    rnd = str(b.get("RndMeth", "Floor"))
    sat = str(b.get("SaturateOnIntegerOverflow", "off")) == "on"
    if bt in ("Prelookup", "PrelookupF"):
        t = ts[0]
        if not isinstance(t, tuple):
            raise FloatError("UNSUPPORTED", where, "a Prelookup on a %s signal is not on the float path" % tname(t))
        try:
            kfs = [_prelookup_kf(b, t, v) for v in xs[0]] or [_prelookup_kf(b, t, 0)]
        except ValueError as e:
            raise FloatError("UNSUPPORTED", where, str(e))
        if bt == "Prelookup":
            return (0, 32, 0), [k for k, _f, _t in kfs][:len(xs[0])]
        return tuple(kfs[0][2]), [f for _k, f, _t in kfs][:len(xs[0])]
    if bt == "InterpolationUsingPrelookup":
        return _interp_pl_double(b, ts, xs, where)
    if bt == "Outport":
        ot = str(b.get("OutDataTypeStr", "Inherit: auto")).strip()
        if ot not in ("Inherit: auto", "Inherit: Inherit via back propagation"):
            t = parse_type(ot)
            if t != ts[0]:
                raise FloatError("PORT_TYPE_INVALID", where, "Outport typed %s on a %s signal" % (tname(t), tname(ts[0])))
        return ts[0], xs[0]
    if bt == "Constant":
        try:
            v = _const_value(b.get("Value", "1"))
        except FloatError as e:
            raise FloatError(e.code, where + ".Value", e.message) from e
        ot = str(b.get("OutDataTypeStr", "Inherit: Inherit from 'Constant value'")).strip()
        t = DOUBLE if ot in ("Inherit: Inherit from 'Constant value'", "Inherit: Inherit via back propagation") \
            else parse_type(ot)
        if t == DOUBLE and math.isnan(v):
            raise FloatError("UNSUPPORTED", where + ".Value", "A double Constant with a NaN value has "
                             "no portable recorded NaN sign")
        if t in FLOATS:
            return t, [F.to_single(v) if t == SINGLE else v] * nsteps
        raise FloatError("UNSUPPORTED", where, "a fixed-point Constant is not on the float path")
    if bt == "DataTypeConversion":
        ot = str(b.get("OutDataTypeStr", "Inherit: Inherit via back propagation")).strip()
        t = DOUBLE if ot == "Inherit: Inherit via back propagation" else parse_type(ot)
        if isinstance(t, str) and t.startswith("Inherit"):
            raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "DTC output rule %r is not recorded" % ot)
        si = str(b.get("ConvertRealWorld", "Real World Value (RWV)")).startswith("Stored")
        if t == DOUBLE and isinstance(ts[0], tuple):
            if not _binary_to_double_ok(*ts[0]):
                raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr",
                                 "Fixed-to-double conversion of %s is outside the recorded binary-point range "
                                 "(up to 64 bits and fraction length -512..512); multiword conversion can "
                                 "round differently" % tname(ts[0]))
        out = []
        for v in xs[0]:
            if si:
                out.append(_convert_si(v, ts[0], t, rnd, sat))
            else:
                out.append(_convert(v, ts[0], t, rnd, sat))
        return t, out
    if bt == "Gain":
        to = out_type(bt, b, ts, where)
        K = _const_value(b.get("Gain", "1"))
        if not math.isfinite(K):
            raise FloatError("BAD_PARAM", where + ".Gain", "Gain must be finite "
                             "(Simulink:dialog:ParameterValiditySignFinitenessErrorMessage)")
        pt = str(b.get("ParamDataTypeStr", INHERIT_RULE)).strip()
        work = DOUBLE if (to not in FLOATS or ts[0] == DOUBLE) else to
        if isinstance(ts[0], tuple) and str(b.get("OutDataTypeStr", "")).strip() == DOUBLE and pt == INHERIT_RULE:
            # recordings of a fixed-point input with OutDataTypeStr 'double' (GDO, below): the gain is first quantised
            # into its internal-rule parameter type (gdo_param), then the product is one IEEE double multiplication
            # of the input's exact value and that quantised gain (0 times a negative gain is -0). The double literal
            # differs. Admitted only on the recorded span (_gdo_blocks)
            import fxgraph_lib as _G
            t_, n_ = gdo_param(K, ts[0], where)
            _G._param_note(K, t_, where + ".Gain", NOTES)
            Kp = float(Fraction(n_) / (Fraction(2) ** t_[2]))
            return to, [F.mul(to_float(v, ts[0], DOUBLE), Kp, DOUBLE) for v in xs[0]]
        if ts[0] == SINGLE and to != SINGLE and pt.startswith("Inherit") and F.to_single(K) != K:
            # natively the inherited parameter type follows the single input: the gain is quantised to single first
            # (u = single(3), K = 0.1 gave 3 * single(0.1) in double), and a gain beyond the single range stops with
            # fxpParameterOverflow. That rule is not implemented here; a gain single represents exactly is the same
            # under both rules and is answered
            raise FloatError("UNSUPPORTED", where + ".Gain", "a Gain with a single input, a non-single output and an "
                             "inherited parameter type: Simulink quantises the gain to single first (Gain %r is not "
                             "a single value) and fxsim does not implement that rule; a gain that single represents "
                             "exactly is answered" % K)
        pt = work if pt.startswith("Inherit") else parse_type(pt)
        Kq = None
        if pt not in FLOATS and ts[0] == DOUBLE and work == DOUBLE and isinstance(pt, tuple):
            # recordings of a fixed-point parameter type on a double signal: the gain quantised into it first
            # (nearest, as every parameter), then multiplied in double; the double literal fails 64 / 64 steps.
            # Admitted only on the recorded tuple (FAMILY3_KEYS)
            import fxgraph_lib as _G
            try:
                _G._param_overflow(K, pt, where + ".Gain", "Gain %s: Gain in ParamDataTypeStr" % where.split(".")[-1],
                                   mode=overflow_mode, notes=NOTES)
            except _G.GraphError as e:
                raise FloatError(e.code, e.where, e.message) from e
            Kq = float(Fraction(_G.fc._quant_param(K, pt[0], pt[1], pt[2])) / (Fraction(2) ** pt[2]))
            pt = DOUBLE
        if pt not in FLOATS:
            raise FloatError("UNSUPPORTED", where + ".ParamDataTypeStr", "a fixed-point gain parameter with "
                             "floating-point signals is not recorded")
        Kp = Kq if Kq is not None else _single_parameter(K, where + ".Gain", overflow_mode) if pt == SINGLE else K
        out = []
        for v in xs[0]:
            y = F.mul(to_float(v, ts[0], work), Kp, work)
            out.append((F.to_single(y) if to == SINGLE else y) if to in FLOATS else
                       float_to_fixed(y, to, rnd, sat, work))
        return to, out
    _same_dt(bt, b, ts, where)
    if bt in ("Sum", "Product"):
        to = out_type(bt, b, ts, where)
        ops = str(b.get("Inputs", "++" if bt == "Sum" else "**")).replace("|", "").strip()
        if ops.isdigit():
            ops = ("+" if bt == "Sum" else "*") * int(ops)
        if bt == "Product" and any(o == "/" and t not in FLOATS for o, t in zip(ops, ts)):
            # NaN divided by a fixed-point zero gave the negative NaN -- not the
            # IEEE propagation; one witness does not settle a rule
            raise FloatError("UNSUPPORTED", where, "Product dividing by a fixed-point input on the float path is not "
                             "settled by the recordings; convert the divisor to double first")
        if bt == "Product" and len(ts) > 2 and all(isinstance(t, tuple) for t in ts[:2]) and any(t in FLOATS for t in ts):
            raise FloatError("UNSUPPORTED", where, "Product with two leading fixed-point inputs can retain a "
                             "fixed-point accumulator and output; that precision is not modeled on the float path")
        if bt == "Product" and ops.count("/") > 1:
            raise FloatError("UNSUPPORTED", where, "Product with multiple divisors has a native rounding order "
                             "that is not modeled by sequential floating-point divisions")
        first_op = "+" if bt == "Sum" else "*"
        first = ops.find(first_op)
        lead = first == 0
        shape = (ops, tuple(ts), to)
        if first > 0:
            # Start with the first addend/numerator, then process the other ports in order.
            # A leading negation or reciprocal changes rounding and the sign of zero.
            order = [first] + [i for i in range(len(ops)) if i != first]
            xs, ts = [xs[i] for i in order], [ts[i] for i in order]
            ops = "".join(ops[i] for i in order)
        fn = _sum_op if bt == "Sum" else _prod_op
        g_ = (_HW.get("cdx_guard") or {}).get(where)
        out = []
        for k in range(nsteps):
            try:
                out.append(_arith([x[k] for x in xs], ts, ops, to, fn, rnd, sat, g_, lead, b.get("_accum"), shape))
            except FloatError as e:
                if e.where is not None:
                    raise
                raise FloatError(e.code, where, "at step %d: %s" % (k, e.message))
        return to, out
    if bt == "Abs" and b.get("OutDataTypeStr") == INHERIT_RULE and isinstance(ts[0], tuple):
        import fxgraph_lib as G
        return G.abs_internal_type(ts[0], where + ".OutDataTypeStr"), [abs(v) for v in xs[0]]
    if bt in ("Abs", "UnaryMinus"):
        to = out_type(bt, b, ts, where)
        out = []
        for v in xs[0]:
            x = to_float(v, ts[0], to) if to in FLOATS else None
            if x is None:
                raise FloatError("UNSUPPORTED", where, "%s into a fixed-point type on the float path" % bt)
            # Abs clears the sign bit of a NaN as well (fff8.. gives 7ff8.. in Simulink); a double Unary Minus
            # quietens a signalling NaN and leaves its sign and payload
            # On an arm64 Mac host (recordings: the Mac, 19 Unary Minus designs) a NaN gets its sign bit flipped
            # with payload and quiet bit kept; other hosts keep the rule above (x86-64 recordings)
            mac_ = MAC
            out.append(math.fabs(x) if bt == "Abs" else
                       F._double_word(F._nan_word(x) ^ (1 << 63)) if mac_ and math.isnan(x) else
                       F.quiet_nan(x) if to == DOUBLE and math.isnan(x) else F.neg(x))
        return to, out
    if bt == "MinMax":
        to = out_type(bt, b, ts, where)
        fn = str(b.get("Function", "min")).strip().lower()
        if fn not in ("min", "max"):
            raise FloatError("BAD_PARAM", where + ".Function", "MinMax Function must be min or max")
        same_type = all(t == to for t in ts)
        work = DOUBLE if DOUBLE in ts or to not in FLOATS else to   # into a fixed-point output: in double
        g_ = (_HW.get("cdx_guard") or {}).get(where) if to not in FLOATS else None
        out = []
        for k in range(nsteps):
            cand = [to_float(x[k], t, work) for x, t in zip(xs, ts)]
            best = cand[0]
            for c in cand[1:]:
                # Same-type kernels choose the later tie (including two NaNs); the
                # conversion kernel keeps the earlier one. A number wins over either NaN.
                if math.isnan(best):
                    if same_type or not math.isnan(c):
                        best = c
                elif (c < best if fn == "min" else c > best) or (same_type and c == best):
                    best = c
            if to not in FLOATS:
                # recordings of a double Constant beside a fixed-point input into an explicit fixed-point output: the
                # chosen exact double cast once into it (RndMeth, saturation)
                if g_ is not None:
                    try:
                        _cdx_guard(best, to, sat, g_)
                    except FloatError as e:
                        raise FloatError(e.code, where, "at step %d: %s" % (k, e.message))
                out.append(float_to_fixed(best, to, rnd, sat, work))
                continue
            out.append(to_float(best, work, to))
        return to, out
    if bt == "Switch":
        to = out_type(bt, b, ts, where)
        crit = str(b.get("Criteria", "u2 >= Threshold")).strip().lower()
        if crit not in ("u2 >= threshold", "u2 > threshold", "u2 ~= 0"):
            raise FloatError("BAD_PARAM", where + ".Criteria", "Unrecognized Switch criterion")
        th = None if crit == "u2 ~= 0" else _switch_threshold(b, ts[1], where + ".Threshold", overflow_mode)
        out = []
        for k in range(nsteps):
            c = xs[1][k]
            take1 = c != 0 if th is None else (c >= th if crit == "u2 >= threshold" else c > th)
            j = 0 if take1 else 2
            # a fixed-point data port into the same fixed-point output passes its stored integer unchanged; into
            # another fixed-point output it goes through its exact double, cast once (RndMeth, saturation)
            out.append(to_float(xs[j][k], ts[j], to) if to in FLOATS else xs[j][k] if to == ts[j] else
                       _convert(xs[j][k], ts[j], to, rnd, sat) if ts[j] in FLOATS or ts[j] == BOOL else
                       float_to_fixed(to_float(xs[j][k], ts[j], DOUBLE), to, rnd, sat))
        return to, out
    if bt == "Saturation" and ts and ts[0] in FLOATS:
        # recordings of a back-propagated double into a Switch control port through a Saturation (inherited output
        # type): the value clamped to [LowerLimit, UpperLimit] in double. Admitted only on the recorded keys.
        # Recordings on double and single (every step equal): the same, a NaN passes unchanged (a NaN given the lower
        # limit fails 2 steps each); on single the limits are the singles of their literals (Simulink warns
        # fxpParameterPrecisionLoss for 0.1)
        ot_ = str(b.get("OutDataTypeStr", "Inherit: Same as input")).strip()
        to_ = ts[0] if ot_ == "Inherit: Same as input" else parse_type(ot_) if ts[0] == DOUBLE else None
        if not isinstance(to_, tuple) and to_ != ts[0]:
            raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "Saturation on a %s signal is recorded with "
                             "the inherited output type%s only" % (ts[0], " or a fixed-point one" if ts[0] == DOUBLE
                                                                    else ""))
        _lock_params(bt, b, where, ("UpperLimit", "LowerLimit", "OutDataTypeStr") +
                     (("RndMeth",) if isinstance(to_, tuple) else ()))
        hi = _const_value(b.get("UpperLimit", "0.5"))
        lo = _const_value(b.get("LowerLimit", "-0.5"))
        if any(math.isnan(v) or math.isinf(v) for v in (lo, hi)) or lo > hi:
            raise FloatError("UNSUPPORTED", where, "Saturation on a %s signal: finite limits with LowerLimit <= "
                             "UpperLimit only" % ts[0])
        if ts[0] == SINGLE:
            # a limit beyond the single range stops natively with fxpParameterOverflow (UpperLimit 1e40 on a single
            # input, a recording), as for the Gain
            hi = _single_block_parameter(hi, where + ".UpperLimit", "UpperLimit", overflow_mode)
            lo = _single_block_parameter(lo, where + ".LowerLimit", "LowerLimit", overflow_mode)
        clamp = [x if math.isnan(x) else hi if x >= hi else lo if x <= lo else x for x in xs[0]]   # (the upper limit is asked first: seen where both are zeros of unlike sign, 30 December 2026)
        if isinstance(to_, tuple):
            # recordings of a Saturation after a Sum of a double Constant: clamped in double, then cast once into the
            # explicit output by RndMeth (limits inside the output's range only: the cast never overflows)
            s_, w_, f_ = to_
            rlo, rhi = (-(2.0 ** (w_ - 1 - f_)), 2.0 ** (w_ - 1 - f_)) if s_ else (0.0, 2.0 ** (w_ - f_))
            if not (rlo <= lo and hi < rhi):
                raise FloatError("UNSUPPORTED", where, "Saturation into %s: limits outside the output's range are not "
                                 "recorded" % tname(to_))
            if any(math.isnan(x) or math.isinf(x) for x in clamp):
                raise FloatError("UNSUPPORTED", where, "Saturation into %s of a non-finite double is not recorded"
                                 % tname(to_))
            return to_, [float_to_fixed(x, to_, str(b.get("RndMeth", "Floor")).strip(), True) for x in clamp]
        return ts[0], clamp
    if bt == "RelationalOperator" and ts and all(t in FLOATS for t in ts) and len(ts) == 2:
        # recordings (every step equal): IEEE comparison of the two values (a single exactly in double; casting the
        # double to single fails 2 steps), any NaN false except '~='
        ot = str(b.get("OutDataTypeStr", "boolean")).strip()
        if ot != "boolean":
            raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "Relational Operator on floating-point "
                             "signals is recorded with the boolean output only")
        _lock_params(bt, b, where, ("Operator", "OutDataTypeStr"))
        op = str(b.get("Operator", "<=")).strip()
        fn = REL_OPS.get(op)
        if fn is None:
            raise FloatError("BAD_PARAM", where + ".Operator", "unknown Operator %r" % op)
        return BOOL, [1 if fn(to_float(a, ts[0], DOUBLE), to_float(c, ts[1], DOUBLE)) else 0
                      for a, c in zip(xs[0], xs[1])]
    if bt == "LogicalOperator" and ts and all(t == BOOL for t in ts):
        # recordings: AND of two booleans from Relational Operators on double signals
        _lock_params(bt, b, where, ("Operator", "Inputs"))
        op = str(b.get("Operator", "AND")).strip()
        if op not in LOGIC_OPS or len(ts) != int(str(b.get("Inputs", "2")).strip() or 0):
            raise FloatError("UNSUPPORTED", where + ".Operator", "Logical Operator %r with %d inputs is not on the "
                             "float path" % (op, len(ts)))
        return BOOL, [LOGIC_OPS[op](row) for row in zip(*xs)]
    if bt == "DiscreteFir" and ts and ts[0] in FLOATS:
        return _fir_float(b, ts, xs, where, overflow_mode)
    if bt == "Delay" and str(b.get("DelayLengthSource", "Dialog")).strip() == "Input port" and len(ts) == 2 and \
            ts[1] in FLOATS:
        return _delay_float_length(b, ts, xs, where)
    if bt in ("UnitDelay", "Delay") and ts and ts[0] in FLOATS:
        # recordings of a double signal delayed by 1 / 3 steps, the initial condition the double of its literal (0.1
        # is 0x3fb999999999999a). Only these parameters. Delay(2), initial condition 0, of a default-type Constant
        # (host and ASIC) -- the same rule; DelayLength locked to the recorded 2 and 3. Single (every step equal: NaN
        # payloads and -0 delayed as they are): a single Unit Delay and Delay(3), the initial condition the single of
        # its literal (0.1: Simulink warns fxpParameterPrecisionLoss). Delay lengths: double 2 / 3, single 3 (as
        # recorded)
        extra = sorted(k for k in b if k not in ("type", "InitialCondition", "DelayLength") and
                       str(b[k]).strip() != str(lib_defaults(bt).get(k, "\x00")).strip())
        L = 1 if bt == "UnitDelay" else str(b.get("DelayLength", "2")).strip()
        lens = ("2", "3") if ts[0] == DOUBLE else ("3",)
        if extra or (bt == "Delay" and L not in lens):
            raise FloatError("UNSUPPORTED", where, "%s on a %s signal is recorded with InitialCondition%s only%s"
                             % (bt, ts[0], "" if bt == "UnitDelay" else " and DelayLength " + " or ".join(lens),
                                " (not %s)" % ", ".join(extra) if extra else ""))
        L = int(L)
        ic = _const_value(b.get("InitialCondition", "0"))
        if not isinstance(ic, float) or math.isnan(ic) or math.isinf(ic):
            raise FloatError("UNSUPPORTED", where + ".InitialCondition", "a scalar finite initial condition only")
        if ts[0] == SINGLE:
            ic = _single_block_parameter(ic, where + ".InitialCondition", "InitialCondition", overflow_mode)
        return ts[0], ([ic] * L + list(xs[0]))[:nsteps]
    if bt in ("RelationalOperator", "CompareToZero", "Saturation", "Signum"):
        raise FloatError("UNSUPPORTED", where, "Floating-point evaluation of %s is not implemented" % bt)
    raise FloatError("UNSUPPORTED", where, "%s with floating-point signals is not recorded" % bt)


# ---- Delay with its length from a double / single port (recordings: 4 models -- double / single length x int16 /
# sfix16_En8 data, DelayLengthUpperLimit 8, DiagnosticForDelayLength None, dialog initial condition 0, host; every
# step equal). Each step's length is truncated toward zero (floor gives the same answer: a value below 0 is clamped to
# 0 either way) and clamped into 0 .. the limit; y_k = u_{k - n_k}, the initial condition before the start. Simulink
# warns DelayLengthValueIsNotInteger once per block (first non-integer step), also under 'None'; out-of-range lengths
# give no warning under 'None'. Every other axis is locked to what was recorded (OPENINGS v2): the data sfix16 with a
# fraction of 0 .. 8 (int16 and sfix16_En8 recorded, crossed with both length types), the limit 8, 'None',
# InitialCondition 0, no enable / reset / PreventDirectFeedthrough / port initial condition, the host; the wiring
# (both ports straight from Inports, the output into untyped Outports) is checked by _delay_float_length_blocks.
DFL_PARAMS = {"DelayLengthSource": ("Input port",), "DelayLengthUpperLimit": ("8",),
              "DiagnosticForDelayLength": ("None",), "InitialCondition": ("0",), "InitialConditionSource": ("Dialog",),
              "ShowEnablePort": ("off",), "ExternalReset": ("None",), "PreventDirectFeedthrough": ("off",),
              "UseCircularBuffer": ("off",), "InputProcessing": ("Elements as channels (sample based)", "Inherited"),
              "SampleTime": ("-1",), "RemoveDelayLengthCheckInGeneratedCode": ("off",),
              # 'on' needs a signal object named StateName, which a design cannot define (Simulink stops,
              # UDDSigResolverErr9); the entry check refuses it first, this keeps the span honest
              "StateMustResolveToSignalObject": ("off",)}
DFL_IGNORED = ("type", "DelayLength", "StateName", "StateStorageClass",
               "CodeGenStateStorageTypeQualifier")


def _dfl_shape_why(b, ts):
    """None when the Delay with a float length port is inside the recorded span, else the reason."""
    t0 = ts[0]
    if not (isinstance(t0, tuple) and t0[0] == 1 and t0[1] == 16 and 0 <= t0[2] <= 8):
        return "data %s (recorded: int16 and sfix16_En8, signed 16 bits with a fraction of 0 .. 8)" % tname(t0)
    if _HW["asic"]:
        return "ASIC / FPGA hardware (recorded on the host only)"
    if str(b.get("DelayLengthUpperLimit", "100")).strip() != "8":
        return "DelayLengthUpperLimit %r (recorded: 8)" % b.get("DelayLengthUpperLimit", "100")
    for k, v in b.items():
        if k in DFL_IGNORED:
            continue
        ok = DFL_PARAMS.get(k)
        if ok is None or str(v).strip() not in ok:
            return "%s %r (recorded: %s)" % (k, v, " / ".join(ok) if ok else "the library value")
    return None


def _delay_float_length(b, ts, xs, where):
    why = _dfl_shape_why(b, ts)
    if why:
        raise FloatError("UNSUPPORTED", where, "Delay with a %s length port: %s; record a design of this shape to "
                         "open it" % (tname(ts[1]), why))
    lim = int(str(b.get("DelayLengthUpperLimit")).strip())
    u, ln = xs[0], xs[1]
    out, first = [], None
    for k, x in enumerate(ln):
        if math.isnan(x) or math.isinf(x):
            raise FloatError("UNSUPPORTED", where, "at step %d: Delay length %r from the %s port is not finite: not "
                             "recorded" % (k, x, tname(ts[1])))
        nk = int(math.trunc(x))
        if first is None and nk != x:
            first = (k, x)
        nk = min(max(nk, 0), lim)
        out.append(u[k - nk] if k - nk >= 0 else 0)
    if first is not None and _HW.get("warn") is not None:
        _HW["warn"].append({"block": where.split(".", 2)[2], "id": "SimulinkBlocks:Delay:DelayLengthValueIsNotInteger",
                            "when": "run", "first_step": first[0], "length_value": repr(first[1])})
    return ts[0], out


def _delay_float_length_blocks(design, inputs, asic):
    """The Delays with a double / single length port in the recorded wiring (both ports straight from Inports, the
    output only into untyped Outports) and those Outports; their parameters are checked by _delay_float_length."""
    blocks, lines = design["blocks"], design["lines"]
    acc = set()
    for n, b in blocks.items():
        if not isinstance(b, dict) or b.get("type") != "Delay" or \
                str(b.get("DelayLengthSource", "Dialog")).strip() != "Input port":
            continue
        srcs = {int(ln.get("dport", 1)): ln["src"] for ln in lines if ln["dst"] == n}
        if set(srcs) != {1, 2} or any((blocks.get(s_) or {}).get("type") != "Inport" for s_ in srcs.values()):
            continue
        if (inputs.get(srcs[2]) or (None,))[0] not in FLOATS or (inputs.get(srcs[1]) or (None,))[0] in FLOATS:
            continue
        outs = [ln for ln in lines if ln["src"] == n]
        if not outs or any((blocks.get(ln["dst"]) or {}).get("type") != "Outport" or
                           str(blocks[ln["dst"]].get("OutDataTypeStr", "Inherit: auto")).strip() != "Inherit: auto"
                           for ln in outs):
            continue
        acc |= {n} | {ln["dst"] for ln in outs}
    return acc


# ---- 1-D / 2-D / n-D Lookup Table on floating-point signals: recordings (425
# models, every output as IEEE hex; the regression check). The rules, each separated from its
# alternatives by recorded designs:
#  - the index search is the generated one: Linear extrapolation takes the edge interval (u <= bp[0]: the first,
#    u >= bp[-1]: the last) and f = (u - bp[i]) / (bp[i+1] - bp[i]); Clip gives f = 0 / 1 at the ends, and with
#    UseLastTableValue on the last table value at or above the last breakpoint (ignored under Linear extrapolation);
#    a NaN input falls to the last interval
#  - point-slope y = (y1 - y0) * f + y0; Lagrange y = (1 - f) * y0 + f * y1 (point-slope's form fails Lagrange designs);
#    n-D interpolates dimension 1 first, then 2, 3 (the other order fails; Lagrange as a sum of weight products fails)
#  - Flat takes the table value of the interval (at or above the last breakpoint the last value); Flat never
#    extrapolates
#  - single signals round every operation to single (computing in double and rounding once fails 17 / 17 designs)
#  - a fixed-point input (breakpoints quantised to the input's type) into a double table and output: the input and
#    breakpoints converted exactly to double, computed in double; double into a fixed-point output (Flat, Lagrange):
#    computed in double, converted once with RndMeth Simplest as toward zero
#  - Nearest: the upper value unless u - bp[i] < bp[i+1] - u in the working
#    precision (f >= 0.5 fails 11 designs, f > 0.5 27, the three midpoint forms 24, 2 (u - bp[i]) >= span 11, a strict
#    distance 27); like Flat it does not extrapolate
#  - point-slope into a fixed-point output with an explicit intermediate double / fixdt(1,32,20) / fixdt(1,40,30)
#    (64 designs, tables double / fixdt(1,16,8), inputs double / single): computed in
#    the input's float type, the table at its run-time values, cast once into the output by RndMeth, saturating or
#    wrapping (exact real arithmetic fails 3, a cast at each step 2, the product cast alone 2)
# Refused: point-slope into a fixed-point output with the intermediate 'Inherit: Same as output' (the default; no
# candidate reproduces it: recordings 28 designs, recordings), Cubic / Akima,
# non-default index search / diagnostics / types, tables given other than as a list or reshape([...],[...]).
def _clock_literal(value, *, allow_offset):
    """A scalar or bracketed scalar. A block SampleTime can also spell out its zero offset."""
    from fxmultirate import decimator_source_period
    text = str(value).strip()
    if text.startswith("["):
        m = re.fullmatch(r"\[\s*([^,\s\[\]]+)(?:(?:\s*,\s*|\s+)([^,\s\[\]]+))?\s*\]", text)
        if not m or (m[2] is not None and not (allow_offset and re.fullmatch(r"[+]?0(?:\.0*)?", m[2]))):
            return None
        text = m[1]
    if re.fullmatch(r"[+-]?0(?:\.0*)?", text):
        return Fraction(0)
    if text.startswith("-"):
        magnitude = decimator_source_period(text[1:])
        return -magnitude if magnitude is not None else None
    return decimator_source_period(text)


# Conservative envelope for a native floating-point grid boundary. Inside it, admit exact hits only.
# This is a support limit, not an estimate of the solver's acceptance tolerance.
_DTI_GRID_REL_MARGIN = Fraction(1, 10**9)


class _IntegratorClock:
    """One request's clock, resolved when the type pass encounters an actual floating-point integrator."""

    def __init__(self, fixed_step="auto"):
        self.fixed_step = fixed_step
        self.period = None

    def resolve(self, blocks, where):
        if self.period is not None:
            return self.period
        periods = set()
        const_periods = set()   # finite periods written on Constant blocks
        for name, block in blocks.items():
            kind = block.get("type")
            value = str(block.get("SampleTime", "inf" if kind == "Constant" else "-1")).strip()
            if kind == "Constant" and value in ("inf", "Inf"):
                continue
            period = _clock_literal(value, allow_offset=True)
            if period == -1:
                if kind == "Inport":
                    periods.add(Fraction(1))  # the root stimulus supplies this clock
            elif period is None or period <= 0:
                raise FloatError("UNSUPPORTED_RATE", "design.blocks." + name + ".SampleTime",
                                 "the floating-point integrator requires a positive zero-offset period, an inherited "
                                 "rate, or a Constant with infinite sample time")
            else:
                periods.add(period)
                if kind == "Constant":
                    const_periods.add(period)
        step = None
        if str(self.fixed_step).strip() != "auto":
            step = _clock_literal(self.fixed_step, allow_offset=False)
            if step is None:
                raise FloatError("UNSUPPORTED_RATE", "hw.FixedStep",
                                 "the floating-point integrator requires auto or a positive finite scalar step")
            if step <= 0:
                raise FloatError("BAD_PARAM", "hw.FixedStep", "fixed step must be positive "
                                 "(Simulink:ConfigSet:BdInvSimParam)")
            for period in sorted(periods):
                ratio = period / step
                if ratio.denominator != 1 and Fraction(float(round(ratio) * step)) != period:
                    # Near multiples can pass Simulink's floating tolerance. Claim only the exact-grid limitation there.
                    if abs(ratio - round(ratio)) <= ratio * _DTI_GRID_REL_MARGIN:
                        raise FloatError("UNSUPPORTED_RATE", "hw.FixedStep", "sample period %s is only approximately "
                                         "a multiple of fixed step %s" % (period, step))
                    raise FloatError("BAD_PARAM", "hw.FixedStep", "sample period %s is not an integer multiple of "
                                     "fixed step %s (Simulink:SampleTime:FixedStepNEFundStep)" % (period, step))
        others = periods - const_periods
        if others == {Fraction(1)} and const_periods <= {Fraction(1), Fraction(2)}:
            # a review (R2026b): a Constant with SampleTime 2 against the one other period 1 leaves the integrator on
            # period 1 (equal to the SampleTime 1 design); a Constant faster than it (0.1, 0.5) moves the integrator
            # onto the Constant's period. Only that pair is recorded: other multiples are refused below
            periods = set(others)
        if len(periods) > 1:
            raise FloatError("UNSUPPORTED", where, "different signal periods in the design (%s); the floating-point "
                             "integrator requires one period -- a Constant period other than the recorded multiple "
                             "(SampleTime 2 with the other signals at 1) is not recorded"
                             % ", ".join(str(p) for p in sorted(periods)))
        if not periods and step is None:
            raise FloatError("UNSUPPORTED_RATE", "hw.FixedStep", "the inherited integrator has no finite source clock; "
                             "set an explicit fixed step or signal period to resolve its clock")
        self.period = periods.pop() if periods else step
        return self.period


# Recordings (library defaults, R2026b): the parameters of a Discrete-Time Integrator on a float signal that do not
# select a computation; a design may leave them out or give these values (_lock_params)
REL_OPS = {"==": lambda a, c: a == c, "~=": lambda a, c: a != c, "<": lambda a, c: a < c,
           "<=": lambda a, c: a <= c, ">": lambda a, c: a > c, ">=": lambda a, c: a >= c}
LOGIC_OPS = {"AND": lambda r: 1 if all(r) else 0, "OR": lambda r: 1 if any(r) else 0,
             "NAND": lambda r: 0 if all(r) else 1, "NOR": lambda r: 0 if any(r) else 1,
             "XOR": lambda r: sum(1 for x in r if x) % 2}
PROTO_LIB = {
    "Saturation": {"OutputSaturationStatus": "off", "LinearizeAsGain": "on", "ZeroCross": "on", "SampleTime": "-1",
                   "OutMin": "[]", "OutMax": "[]", "LockScale": "off", "RndMeth": "Floor"},
    "RelationalOperator": {"InputSameDT": "off", "ZeroCross": "on", "SampleTime": "-1", "RndMeth": "Simplest",
                           "OutDataTypeStr": "boolean"},
    "LogicalOperator": {"SampleTime": "-1", "AllPortsSameDT": "on", "OutDataTypeStr": "boolean"},
    "DiscreteFir": {"CoefSource": "Dialog parameters", "FilterStructure": "Direct form",
                    "InputProcessing": "Elements as channels (sample based)", "ExternalReset": "None",
                    "ShowEnablePort": "off", "InitialStates": "0", "SampleTime": "-1", "CoefMin": "[]", "CoefMax": "[]",
                    "OutMin": "[]", "OutMax": "[]", "TapSumDataTypeStr": INHERIT_RULE,
                    "CoefDataTypeStr": "Inherit: Same word length as input", "ProductDataTypeStr": INHERIT_RULE,
                    "AccumDataTypeStr": INHERIT_RULE, "StateDataTypeStr": "Inherit: Same as accumulator",
                    "OutDataTypeStr": "Inherit: Same as input", "LockScale": "off", "RndMeth": "Floor",
                    "SaturateOnIntegerOverflow": "off", "StateName": "", "StateMustResolveToSignalObject": "off",
                    "StateStorageClass": "Auto", "RTWStateStorageTypeQualifier": ""},
    "DiscreteIntegrator": {"IntegratorMethod": "Integration: Forward Euler", "ExternalReset": "none",
                           "InitialConditionSource": "internal", "InitialConditionSetting": "Auto",
                           "OutMin": "[]", "OutMax": "[]", "OutDataTypeStr": INHERIT_RULE, "LockScale": "off",
                           "RndMeth": "Floor", "SaturateOnIntegerOverflow": "off", "ShowSaturationPort": "off",
                           "ShowStatePort": "off", "IgnoreLimit": "off", "StateName": "",
                           "StateMustResolveToSignalObject": "off", "StateStorageClass": "Auto",
                           "RTWStateStorageTypeQualifier": "", "LimitOutput": "off",
                           "UpperSaturationLimit": "inf", "LowerSaturationLimit": "-inf", "SampleTime": "-1"}}


def _lock_params(bt, b, where, free):
    """OPENINGS v2: every parameter other than the free ones (the values the rule takes as data) must be the recorded
    library default; else refused, naming it."""
    dflt = dict(lib_defaults(bt), **PROTO_LIB.get(bt, {}))
    for k in sorted(b):
        if k == "type" or k in free:
            continue
        v = str(b[k]).strip()
        if k in dflt and v == str(dflt[k]).strip():
            continue
        raise FloatError("UNSUPPORTED", where + "." + k, "%s on floating-point signals is recorded with %s %s only "
                         "(the library default); %r is not recorded" % (bt, k, dflt.get(k, "left out"), v))


FIR_TAPS = {DOUBLE: 3, SINGLE: 4}   # the recorded coefficient counts (locked)


def _fir_float_column(b, count, where):
    """True when the Discrete FIR coefficients are a column ('[a;b;c]', one value per line, or a transposed row
    '[a b c]\''), False for a row (a transposed column is a row). A column whose rows do not hold one value each is
    refused (not recorded)."""
    text = str(b.get("Coefficients", "[0.5 0.5]")).strip()
    if text.endswith("'") and not text.endswith(".'"):
        # the MATLAB transpose of a real vector: a row becomes the column of the same values (in order), a column
        # the row; the coefficient values themselves were read by fxnum.canonical
        return not _fir_float_column({"Coefficients": text[:-1]}, count, where)
    inner = text[1:-1] if text.startswith("[") and text.endswith("]") else text
    if not re.search(r"[;\n]", inner.strip()):
        return False
    rows = [r for r in re.split(r"[;\n]+", inner) if r.strip()]
    if len(rows) <= 1:
        return False
    if re.search(r"[\[\]()]", inner) or len(rows) != count:
        raise FloatError("UNSUPPORTED", where + ".Coefficients", "coefficients %r on a floating-point Discrete FIR "
                         "Filter: only a plain row or a plain column of numbers (one per row) is recorded" % text[:60])
    return True


def _fir_float(b, ts, xs, where, overflow_mode="error"):
    """Discrete FIR Filter, direct form, on a double / single signal -- recordings, every step equal: y(n) = c0*x(n) +
    c1*x(n-1) + ..., the newest tap first (oldest first fails 3 / 5 steps), each product rounded to the type and added
    as the FIRST operand (prod + acc: of two NaNs the older tap's comes out; acc + prod fails 2 / 3 steps); the
    coefficients the type's values of their literals (single: double coefficients fail 12 steps); initial states 0."""
    t = ts[0]
    _lock_params("DiscreteFir", b, where, ("Coefficients",))
    try:
        import fxnum
        cs = fxnum.canonical(str(b.get("Coefficients", "[0.5 0.5]")), "vector")
        if isinstance(cs, fxnum.NumError):
            raise ValueError(cs.message)
        cs = [float(x) for x in re.split(r"[\s,;]+", str(cs).strip().strip("[]")) if x]
    except (ValueError, TypeError):
        raise FloatError("UNSUPPORTED", where + ".Coefficients", "the coefficients must be a numeric vector")
    column = _fir_float_column(b, len(cs), where)
    if len(cs) != FIR_TAPS[t] or not all(math.isfinite(c) for c in cs):
        raise FloatError("UNSUPPORTED", where + ".Coefficients", "Discrete FIR Filter on a %s signal is recorded with "
                         "%d finite coefficients only (as a row, or as a column)" % (t, FIR_TAPS[t]))
    cs = [_single_block_parameter(c, where + ".Coefficients", "a coefficient", overflow_mode) if t == SINGLE else c
          for c in cs]
    u, out = list(xs[0]), []
    if column:
        # recordings (double [0.25;0.5;0.25], single [0.1;0.2;0.3;0.4], every step equal): a column of coefficients
        # is one 1-tap filter per row, element i of the output c_i * x(n) rounded to the type
        return t, [tuple(F.mul(c, x, t) for c in cs) for x in u]
    # arm64 Mac host (Mac recordings, double [0.25 0.5 0.25] and single [0.1 0.2 0.3 0.4]): of two NaNs the newer
    # tap's (the running sum's) comes out -- acc + prod; other hosts keep prod + acc (x86-64 recordings)
    mac_ = MAC
    for n in range(len(u)):
        acc = None
        for j, c in enumerate(cs):
            p = F.mul(c, u[n - j] if n - j >= 0 else 0.0, t)
            acc = p if acc is None else F.add(acc, p, t) if mac_ else F.add(p, acc, t)
        out.append(acc)
    return t, out


# Recordings (a recording, 30 designs, R2026b host and ASIC, every output step and state equal; with
# the 5 earlier designs): the crossed span (OPENINGS v2) -- signal double / single x IntegratorMethod Forward / Backward
# Euler / Trapezoidal x LimitOutput off / on x period 1 / 0.1, the integrator alone between an Inport and an Outport.
# Embedded host designs were recorded at period 1. a test adds isolated ASIC/FPGA Forward Euler at 0.1
# and a double Constant directly driving Forward Euler with limits off at the periods below, on both targets.
DTI_METHODS = {"Integration: Forward Euler": "FE", "Integration: Backward Euler": "BE", "Integration: Trapezoidal": "TR"}
DTI_PERIODS = (1, Fraction(0.1))
CONSTANT_DTI_PERIODS = (*DTI_PERIODS, Fraction(1, 2), Fraction(1, 4))
DTI_KEY_PARAMS = [INHERIT_RULE, "", "Floor", "off", "", "", "", ""]


def _dti_float_span(t, meth, lim, T, blocks):
    """None when (signal type, method, LimitOutput, period) on the request's hardware and design is recorded, else the
    reason it is refused."""
    kinds = sorted(b["type"] for b in blocks.values())
    if (t == DOUBLE and meth == "FE" and lim == "off" and T in CONSTANT_DTI_PERIODS
            and kinds == ["Constant", "DiscreteIntegrator", "Outport"]):
        return None
    if T not in DTI_PERIODS:
        return "period %s is outside the recorded range for this design" % T
    alone = all(k in ("DiscreteIntegrator", "Inport", "Outport") for k in kinds)
    if _HW.get("asic"):
        bare = kinds == ["DiscreteIntegrator", "Inport", "Outport"]
        if (meth, lim) == ("FE", "off") and (bare or (alone and T == 1)):
            return None
        return ("on ASIC/FPGA only Forward Euler with LimitOutput off at period 1 or 0.1, the integrator alone between an "
                "Inport and an Outport, is recorded")
    if alone or (meth, lim, T) == ("FE", "off", 1) or (t, meth, lim, T) == (DOUBLE, "FE", "on", 1):
        return None
    return ("with other blocks in the design only Forward Euler at period 1 (LimitOutput off; on for double) is "
            "recorded; every method, LimitOutput and period 1 / 0.1 is recorded for the integrator alone between an "
            "Inport and an Outport")


def _dti_weight(gain, period, method, t, where, limits):
    """Return the double coefficient and its signal value for both execution plans."""
    step = float(period)
    factor = F.integrator_weight(gain, step, method == "TR")
    weight = F.to_single(factor) if t == SINGLE else factor
    if method == "TR":
        # Rounding K*T at the binary64 subnormal boundary can change the half step.
        other = (gain * step) / 2
        if weight != (F.to_single(other) if t == SINGLE else other):
            from fxstate_time import scalar_half_covered
            if scalar_half_covered(t, limits):
                return factor, weight
            from fxroutes import HalfStepRefusal
            raise HalfStepRefusal("UNSUPPORTED", where + ".gainval",
                                  "Trapezoidal half-step rounding is unverified for this gain and period. "
                                  "Use a gain with a normal time-weighted coefficient.")
        return other, weight  # Preserve earlier quantization notes when the typed weights agree.
    return factor, weight


def _dti_float(b, ts, xs, where, T, blocks):
    """Discrete-Time Integrator on a double / single signal (recordings above, every output step and state equal).
    All arithmetic in the signal's type, one IEEE rounding per operation; g = K*T (Trapezoidal: K*(T/2)) formed in double
    and rounded once to the type; the increment g*u(k) the FIRST operand of each addition (of two NaNs the
    increment's comes out); clamp(v) = v limited to [lower, upper] with LimitOutput on (a NaN passes); x(0) the type's
    value of InitialCondition.
      Forward Euler:  y(k) = x(k);              x(k+1) = clamp(g*u(k) + x(k))
      Backward Euler: y(k) = clamp(g*u(k) + x(k)); x(k+1) = y(k)
      Trapezoidal:    y(k) = clamp(g*u(k) + x(k)); x(k+1) = clamp(g*u(k) + y(k))
    K and T rounded to single before their product, or (K*u)*T, each miss recorded single steps."""
    t = ts[0]
    if len(ts) != 1:
        raise FloatError("UNSUPPORTED", where, "Discrete-Time Integrator on floating-point signals: one input port "
                         "only (recorded)")
    _lock_params("DiscreteIntegrator", b, where, ("gainval", "InitialCondition", "LimitOutput", "UpperSaturationLimit",
                                                 "LowerSaturationLimit", "SampleTime", "IntegratorMethod"))
    meth_s = str(b.get("IntegratorMethod", "Integration: Forward Euler")).strip()
    meth = DTI_METHODS.get(meth_s)
    if meth is None:
        raise FloatError("UNSUPPORTED", where + ".IntegratorMethod", "Discrete-Time Integrator on floating-point "
                         "signals: %r is not recorded (recorded: %s)" % (meth_s, ", ".join(sorted(DTI_METHODS))))
    lim = str(b.get("LimitOutput", "off")).strip()
    why = _dti_float_span(t, meth, lim, T, blocks)
    if why:
        raise FloatError("UNSUPPORTED", where, "Discrete-Time Integrator on a %s signal (%s, LimitOutput %s, period "
                         "%s%s) is not recorded: %s" % (tname(t), meth_s, lim, T,
                                                        ", ASIC/FPGA" if _HW.get("asic") else "", why))
    K, ic = _const_value(b.get("gainval", "1.0")), _const_value(b.get("InitialCondition", "0"))
    if not K > 0:
        # a review (46 designs, double and single, every method: 0, -0, -2.5, 0.3-0.5, -1e-400): Simulink stops
        # with InvParamSetting / ParameterValiditySignFiniteness -- the gain value must be positive
        raise FloatError("BAD_PARAM", where + ".gainval", "Discrete-Time Integrator gain value %s: Simulink accepts "
                         "only positive values (Simulink:Parameters:InvParamSetting)" % str(b.get("gainval")).strip())
    hi, lo = _const_value(b.get("UpperSaturationLimit", "inf")), _const_value(b.get("LowerSaturationLimit", "-inf"))
    if not (math.isfinite(K) and math.isfinite(ic)) or (lim == "on" and not (math.isfinite(hi) and math.isfinite(lo)
                                                                            and lo < hi and lo <= ic <= hi)):
        raise FloatError("UNSUPPORTED", where, "Discrete-Time Integrator on floating-point signals: a finite gain and "
                         "initial condition (with LimitOutput: finite limits, the initial condition inside) only")

    def r(v):
        return F.to_single(v) if t == SINGLE else v
    if t == SINGLE:
        # a review (14 designs): an initial condition or (LimitOutput on) a limit that rounds to +-Inf in single
        # stops Simulink with fxpParameterOverflow; with other diagnostics settings, or a written limit unused
        # (LimitOutput off), Simulink's behaviour is not recorded
        names = ("InitialCondition",) + (("UpperSaturationLimit", "LowerSaturationLimit") if lim == "on" else ())
        for k, v in (("InitialCondition", ic), ("UpperSaturationLimit", hi), ("LowerSaturationLimit", lo)):
            if math.isfinite(v) and math.isinf(F.to_single(v)):
                if k not in names or _HW.get("overflow", "error") != "error":
                    raise FloatError("UNSUPPORTED", where + "." + k, "Discrete-Time Integrator on a single signal: "
                                     "%s %s outside the single range is recorded only as Simulink's "
                                     "fxpParameterOverflow stop (LimitOutput on for a limit, ParameterOverflowMsg "
                                     "'error')" % (k, str(b.get(k)).strip()))
                _single_parameter(v, where + "." + k, "error")
            if k in names and math.isfinite(v) and F.to_single(v) != v:
                # a review (69 recorded single designs warn): Simulink rounds the value to single with
                # fxpParameterPrecisionLoss
                NOTES[where + "." + k] = {"written": _num(Fraction(v)), "type": "single",
                                          "used": _num(Fraction(F.to_single(v))),
                                          "why": "rounded to the type's precision"}
    _, g = _dti_weight(K, T, meth, t, where, lim)
    hi, lo = r(hi), r(lo)

    def clamp(v):
        return v if lim != "on" or math.isnan(v) else lo if v < lo else hi if v > hi else v
    x, out = r(ic), []
    # arm64 Mac host: Forward Euler passes on the state's NaN of two (Mac recordings: 7600a891 in a loop, and the
    # integrator alone with two quiet NaNs, four designs double / single); other hosts keep increment + state (x86-64
    # recordings). Backward Euler / Trapezoidal on the Mac have no recording of two NaNs: where the order would change
    # the result (two NaNs whose sum differs by order) the request is refused before any output.
    mac_ = MAC

    def add_(a, b_):
        if mac_ and meth == "FE":
            return F.add(b_, a, t)
        r = F.add(a, b_, t)
        if mac_ and math.isnan(r) and F.bits(r, t) != F.bits(F.add(b_, a, t), t):
            raise FloatError("UNSUPPORTED", where, "Discrete-Time Integrator %s on this host: two different NaNs meet in "
                             "an addition and which one comes out is not recorded here" % meth_s)
        return r
    for u in xs[0]:
        inc = F.mul(g, u, t)
        if meth == "FE":
            out.append(x)
            x = clamp(add_(inc, x))
        else:
            y = clamp(add_(inc, x))
            out.append(y)
            x = y if meth == "BE" else clamp(add_(inc, y))
    return t, out


def _dti_key(k):
    """The key of a Discrete-Time Integrator _dti_float answers (its own span lock): one float input, the rule
    selectors at their defaults, every Outport it drives untyped."""
    kk = json.loads(k)
    return kk[0] == "DiscreteIntegrator" and len(kk) == 5 and len(kk[1]) == 1 and kk[1][0] in FLOATS and \
        kk[2] == DTI_KEY_PARAMS and all(d == "Inherit: auto" for d in kk[4])

DTI_SUM_KEYS = [["Sum", [c, c], [INHERIT_RULE, "++", "Floor", "off", "", "", "", ""], False, []]
                for c in ("double", "single")]


def _typed_const_key(k):
    """The key of a Constant whose OutDataTypeStr names double or single (no back propagation)."""
    kk = json.loads(k)
    return kk[0] == "Constant" and kk[1] == [] and kk[2] in (["double"] + [""] * 7, ["single"] + [""] * 7) and \
        kk[3] is False and kk[4] == []


LOOKUPS = ("Lookup1D", "Lookup2D", "LookupND")
LOOKUP_PS_IT = ("double", "fixdt(1,32,20)", "fixdt(1,40,30)")   # the explicit intermediates LS recorded
LOOKUP_KEY_PARAMS = ("InterpMethod", "ExtrapMethod", "UseLastTableValue", "TableDataTypeStr", "RndMeth",
                     "SaturateOnIntegerOverflow")
LOOKUP_FREE = {"Table", "NumberOfTableDimensions", "InterpMethod", "ExtrapMethod", "UseLastTableValue",
               "TableDataTypeStr", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "SampleTime", "type"} | \
    {"BreakpointsForDimension%d" % k for k in range(1, 31)}
LOOKUP_FIXED = {"BreakpointsSpecification": "Explicit values", "IndexSearchMethod": "Binary search",
                "BeginIndexSearchUsingPreviousIndexResult": "off", "DiagnosticForOutOfRangeInput": "None",
                "RemoveProtectionInput": "off", "ApplyFullPrecisionForLinearInterpolation": "off",
                "IntermediateResultsDataTypeStr": "Inherit: Same as output", "TableSource": "Dialog",
                "DataSpecification": "Table and breakpoints", "UseOneInputPortForAllInputData": "off",
                "SupportTunableTableSize": "off", "TableMin": "[]", "TableMax": "[]", "OutMin": "[]", "OutMax": "[]",
                "LockScale": "off", "InputSameDT": "on"}


def _interp_pl_double(b, ts, xs, where):
    """In a sweep of 96 designs checked at every step: an Interpolation Using
    Prelookup (1-D, Clip) whose output is back-propagated to double takes the table quantised into its own type
    (nearest, ties toward +inf) and the fraction f = the fraction port's stored value / 2^fl; Linear point-slope gives
    y0 + f * (y1 - y0) in double (y0, y1 the table at k and k + 1, the last point repeated); Flat gives y1 at f = 1,
    else y0. Its span is checked in in_domain (_ipl_double_ok)."""
    if str(b.get("OutDataTypeStr", "")).strip() != "double":
        raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "Interpolation Using Prelookup on the float path is "
                         "recorded with a back-propagated (double) output only")
    if str(b.get("NumberOfTableDimensions", "1")).strip() != "1" or len(ts) != 2:
        raise FloatError("UNSUPPORTED", where, "Interpolation Using Prelookup on the float path: 1-D only")
    tk, tf = ts
    if tk != (0, 32, 0) or not isinstance(tf, tuple):
        raise FloatError("UNSUPPORTED", where, "Interpolation Using Prelookup on the float path: inputs from a Prelookup")
    tt = parse_type(str(b.get("TableDataTypeStr", "")))
    if not isinstance(tt, tuple):
        raise FloatError("UNSUPPORTED", where + ".TableDataTypeStr", "a fixed-point table type is required here")
    tv_ = _lookup_nums(b["Table"], where + ".Table")
    T = [Fraction(_q_param(v, tt, where + ".Table", tie_up=True, loc=_loc(where + ".Table", j, len(tv_)))) /
         Fraction(2) ** tt[2] for j, v in enumerate(tv_)]
    interp = str(b.get("InterpMethod", "Linear point-slope")).strip()
    out = []
    for k, fn in zip(xs[0], xs[1]):
        k = int(k)
        if not 0 <= k < len(T):
            raise FloatError("UNSUPPORTED", where, "index %d outside the table" % k)
        t0, t1 = float(T[k]), float(T[min(k + 1, len(T) - 1)])
        f = float(Fraction(int(fn)) / Fraction(2) ** tf[2])
        if interp == "Linear point-slope":
            out.append(t0 + f * (t1 - t0))
        elif interp == "Flat":
            out.append(t1 if f >= 1 else t0)
        else:
            raise FloatError("UNSUPPORTED", where + ".InterpMethod", "InterpMethod %s is not recorded here" % interp)
    return DOUBLE, out


_NUM_LIT = Late(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")
_NONFINITE_LIT = Late(r"^[+-]?(Inf|inf|NaN|nan)$")



_DLUT_RESHAPE = Late(r"^reshape\(\s*(\[[^\[\]]*\]|[+-]?\d+\s*:\s*[+-]?\d+)\s*,\s*(\[[^\[\]]*\]|[^\[\]()]*)\s*\)$")
DLUT_OOR_CHECKED = "_OorChecked"   # set by fxhdl.dlut_entry when every index value of the run was checked in range


def _dlut_words(s, t):
    """The elements of one row of a bracketed list: separated by one comma and / or blanks. An empty element (a
    doubled comma) is a MATLAB syntax error -- Simulink stops with InvParamSetting /
    m_unbalanced_parens (a review; the Constant's rule)."""
    s = s.strip()
    if not s:
        return []
    words = re.split(r"\s*,\s*|\s+", s)
    if not (words[0] and words[-1]):
        raise ValueError(("UNSUPPORTED", "%r: a leading or trailing comma in a Direct Lookup table is not recorded"
                          % t[:60]))
    if any(not w for w in words):
        raise ValueError(("BAD_PARAM", "an empty list element (a doubled comma) in %r is a MATLAB syntax error "
                          "(Simulink stops with InvParamSetting)" % t[:60]))
    return words


def dlut_rows(t):
    """The rows of a bracketed Direct Lookup table text '[...]' as lists of element words, by MATLAB's matrix-literal
    rule as recorded: empty rows are dropped wherever they are ('[;1 2]', '[1;;2]', '[1 2 3;;4 5 6]', '[1 2;]',
    '[1 2 3;4 5 6;]' are the texts without them), and in a one-row table one leading or one trailing comma adds
    nothing ('[,1 2]', '[1 2,]', '[1,2,]'). Simulink answers all of these like the text without them. A text with no
    element ('[;]', '[,]'), a doubled comma, or a leading / trailing comma in a table of several rows keeps its
    refusal (the last is not recorded)."""
    rows = t[1:-1].split(";")
    kept = [r for r in rows if r.strip()]
    if kept:
        rows = kept
    if len(rows) == 1:
        r = rows[0].strip()
        if r.endswith(",") and r[:-1].strip() and not r[:-1].rstrip().endswith(","):
            r = r[:-1]
        elif r.startswith(",") and r[1:].strip() and not r[1:].lstrip().startswith(","):
            r = r[1:]
        rows = [r]
    return [_dlut_words(r, t) for r in rows]


def dlut_table(text, nd):
    """A Direct Lookup table as (shape, values in MATLAB column order); ValueError(code, message) when not taken.
    1-D: '[a b c]' or '[a;b;c]'; 2-D: '[a b;c d]'; 3-D: reshape(SRC, d1, d2, d3) or reshape(SRC, [d1 d2 d3]) with SRC
    '[a b ...]' or an integer range 'a:b' (recordings directlookup_nd_native E2). Each element is a finite MATLAB
    numeric literal (an expression, Inf or NaN is not taken); every dimension has at least 2 elements."""
    t = str(text).strip()
    if nd == 3:
        m = _DLUT_RESHAPE.match(t)
        if not m:
            raise ValueError(("UNSUPPORTED", "%r: a 3-D Direct Lookup table is answered as reshape([values], d1, d2, d3) "
                              "or reshape(a:b, d1, d2, d3) (recorded forms)" % t[:60]))
        src, dims = m.group(1), m.group(2).strip()
        if dims.startswith("["):
            if not dims.endswith("]"):
                raise ValueError(("UNSUPPORTED", "%r: the reshape sizes must be integer literals" % t[:60]))
            ds = _dlut_words(dims[1:-1], t)
        else:
            # reshape(A, d1, d2, d3): the sizes are separate arguments; 'reshape(1:8, 2 2 2)' is a MATLAB syntax
            # error (m_missing_operator, a review)
            ds = [x.strip() for x in dims.split(",")]
            if any(not x or re.search(r"\s", x) for x in ds):
                raise ValueError(("BAD_PARAM", "%r: the reshape sizes are arguments separated by commas (or one "
                                  "bracketed vector); MATLAB cannot evaluate this text (Simulink stops with "
                                  "InvParamSetting)" % t[:60]))
        if src.startswith("["):
            words = _dlut_words(src[1:-1], t)
        else:
            a, b_ = (int(x) for x in src.split(":"))
            words = [str(v) for v in range(a, b_ + 1)]
        if not all(re.match(r"^\d+$", x) for x in ds):
            raise ValueError(("UNSUPPORTED", "%r: the reshape sizes must be integer literals" % t[:60]))
        shape = [int(x) for x in ds]
        if len(shape) != 3:
            raise ValueError(("UNSUPPORTED", "%r: a 3-D table needs three reshape sizes" % t[:60]))
        rows = [words]
    else:
        if not (t.startswith("[") and t.endswith("]")) or "[" in t[1:-1] or "]" in t[1:-1]:
            raise ValueError(("UNSUPPORTED", "%r: a %d-D Direct Lookup table is answered as a bracketed numeric matrix "
                              "literal" % (t[:60], nd)))
        rows = dlut_rows(t)
        if any(not r for r in rows):
            # an empty row ('[1 2;]', '[1;;2]') is not recorded
            raise ValueError(("UNSUPPORTED", "%r: an empty row in a Direct Lookup table is not recorded" % t[:60]))
        shape = None
    for r in rows:
        for v in r:
            if not _NUM_LIT.match(v):
                raise ValueError(("UNSUPPORTED", "%r: only finite numeric literals are taken in a Direct Lookup table "
                                  "(%r is not one)" % (t[:60], v)))
    if nd == 3:
        vals = [float(v) for v in rows[0]]
        if shape[0] * shape[1] * shape[2] != len(vals):
            raise ValueError(("BAD_PARAM", "%r: reshape source and sizes have different numbers of elements" % t[:60]))
    elif any(len(r) != len(rows[0]) for r in rows):
        raise ValueError(("BAD_PARAM", "rows of different lengths"))
    elif nd == 1:
        if len(rows) != 1 and not all(len(r) == 1 for r in rows):
            raise ValueError(("BAD_PARAM", "a 1-D table must be a vector"))
        vals = [float(v) for r in rows for v in r]
        shape = [len(vals)]
    else:
        shape = [len(rows), len(rows[0])]
        vals = [float(rows[i][j]) for j in range(shape[1]) for i in range(shape[0])]
    if any(d < 2 for d in shape):
        raise ValueError(("UNSUPPORTED", "a table dimension with fewer than 2 elements is not recorded"))
    return shape, vals


def dlut_mode(b):
    """(number of dimensions, 'Element' | 'Column', number of index ports) of a Direct Lookup Table, or
    ValueError(code, message) for a shape that is not answered. Recorded: Element 1-D / 2-D / 3-D (one index per
    dimension), Column on a 2-D table (one index, the column; the output is the column, a vector)."""
    nd_text = str(b.get("NumberOfTableDimensions", "2")).strip()
    sel = str(b.get("InputsSelectThisObjectFromTable", "Element")).strip()
    if nd_text not in ("1", "2", "3"):
        raise ValueError(("UNSUPPORTED", "a %s-D Direct Lookup Table is not recorded (1-D, 2-D and 3-D tables were)"
                          % nd_text))
    nd = int(nd_text)
    if sel == "Element":
        return nd, sel, nd
    if sel == "Column" and nd == 2:
        return nd, sel, 1
    raise ValueError(("UNSUPPORTED", "%r with a %d-D table: a Direct Lookup Table is answered for Element (1-D / 2-D / "
                      "3-D) and Column (2-D) only" % (sel, nd)))


def dlut_diag(b):
    """The out-of-range rule: None / Warning clamp the index into the table; Error stops Simulink on an out-of-range
    index, answered only once fxhdl.dlut_entry checked every index value of the run (DLUT_OOR_CHECKED)."""
    diag = str(b.get("DiagnosticForOutOfRangeInput", "Warning")).strip()
    if diag in ("None", "Warning") or (diag == "Error" and str(b.get(DLUT_OOR_CHECKED, "")) == "on"):
        return diag
    if diag == "Error":
        raise ValueError(("UNSUPPORTED", "'Error' (it stops the run on an out-of-range index) is answered only when "
                          "every index port comes straight from a root Inport whose integer data is checked in range "
                          "(recorded); otherwise use Warning / None"))
    raise ValueError(("BAD_PARAM", "DiagnosticForOutOfRangeInput %r: None, Warning or Error" % diag))


def _dlut_call(fn, args, where):
    try:
        return fn(*args)
    except ValueError as e:
        raise FloatError(e.args[0][0], where, e.args[0][1])


def _direct_lookup(b, ts, xs, ports, where):
    """Direct Lookup Table (n-D) with an inherited (double) table (recordings dlut1_tab_inherit_*,
    dlut2_tab_inherit_*; directlookup_nd_native E1-E4): the output is the double table element at the zero-based
    indices (1-D; 2-D port 1 the row, port 2 the column; 3-D a reshape table, MATLAB column order); Column (2-D, one
    index) outputs the selected column as a vector; with Warning / None an index past the end takes the last element
    and a negative one the first; a boolean index is 0 / 1; Error only as dlut_diag says; a fixed-point index with
    fraction bits stops Simulink (DirectLookupNdInvIndexPortType). Refused as not recorded: other selection modes,
    4-D and more, floating-point / wider than 32-bit index ports, an explicit sample time."""
    nd, sel, nports = _dlut_call(dlut_mode, (b,), where + ".NumberOfTableDimensions")
    _dlut_call(dlut_diag, (b,), where + ".DiagnosticForOutOfRangeInput")
    shape, vals = _dlut_call(dlut_table, (b.get("Table", ""), nd), where + ".Table")
    if str(b.get("RemoveProtectionInput", "off")).strip() != "off":
        raise FloatError("UNSUPPORTED", where + ".RemoveProtectionInput", "only off (clamping) is recorded")
    if str(b.get("SampleTime", "-1")).strip() != "-1":
        raise FloatError("UNSUPPORTED", where + ".SampleTime", "a double Direct Lookup Table is recorded with an "
                         "inherited sample time (-1) only")
    if list(ports) != list(range(1, nports + 1)):
        raise FloatError("BAD_CONNECTION", where, "this %d-D %s Direct Lookup Table takes %d index port(s); ports %s "
                         "are connected" % (nd, sel, nports, list(ports)))
    for k, t in enumerate(ts):
        if t == BOOL:
            continue
        if t in FLOATS or not isinstance(t, tuple):
            raise FloatError("UNSUPPORTED", where, "index port %d is %s: a double Direct Lookup Table is answered for "
                             "integer or boolean index ports only" % (k + 1, tname(t)))
        if t[2] != 0:
            raise FloatError("PORT_TYPE_INVALID", where, "Direct Lookup index port %d has type %s; it must be an "
                             "integer type (Simulink:blocks:DirectLookupNdInvIndexPortType)" % (k + 1, tname(t)))
        if t[1] > 32:
            raise FloatError("UNSUPPORTED", where, "index port %d of %d bits: wider than 32 bits is not answered here"
                             % (k + 1, t[1]))

    def at(v, size):
        return 0 if v < 0 else size - 1 if v > size - 1 else int(v)
    n = min(len(x) for x in xs)
    if sel == "Column":
        R, C = shape
        return DOUBLE, [tuple(vals[r + R * at(xs[0][i], C)] for r in range(R)) for i in range(n)]
    out = []
    for i in range(n):
        lin, stride = 0, 1
        for k, size in enumerate(shape):
            lin += at(xs[k][i], size) * stride
            stride *= size
        out.append(vals[lin])
    return DOUBLE, out


def _lookup_nums(text, where):
    """A bracketed list of MATLAB numeric literals. Python's
    float() took '1_0' as 10 where MATLAB stops (m_illegal_character); each element must be a MATLAB literal: digits
    with an optional point and exponent, or Inf / NaN as MATLAB spells them. A number with '_' in it, or a character
    outside printable ASCII anywhere, is Simulink's parameter evaluation error (BAD_PARAM); any other text is not
    taken (an expression the float path does not evaluate)."""
    t = str(text).strip()
    bad = [ch for ch in t if ord(ch) > 126 or (ord(ch) < 32 and ch not in "\t\n\r")]
    if bad:
        raise FloatError("BAD_PARAM", where, "%r has the character U+%04X outside printable ASCII: Simulink cannot "
                         "evaluate the parameter" % (t[:60], ord(bad[0])))
    if not (t.startswith("[") and t.endswith("]")) or "[" in t[1:-1] or ";" in t or "\n" in t or "\r" in t:
        raise FloatError("UNSUPPORTED", where, "%r: on the float path only a bracketed list of numbers is recorded" % t[:60])
    out = []
    for v in (x for x in re.split(r"[ \t,]+", t[1:-1].strip()) if x):
        if _NUM_LIT.match(v) or _NONFINITE_LIT.match(v):
            out.append(float(v))
        elif "_" in v and re.match(r"^[+-]?[\d.]", v):
            raise FloatError("BAD_PARAM", where, "%r: '_' in the number %r is an illegal character in MATLAB "
                             "(Simulink cannot evaluate the parameter: MATLAB:m_illegal_character)" % (t[:60], v))
        else:
            raise FloatError("UNSUPPORTED", where, "%r: only numeric literals are taken on the float path (%r is "
                             "not one)" % (t[:60], v))
    return out


def fixed_lookup_vector(text, where):
    """Finite dialog values for conversion to breakpoint or table storage."""
    values = _lookup_nums(text, where)
    try:
        _dlut_words(str(text).strip()[1:-1], text)
    except ValueError as error:
        code, reason = error.args[0]
        raise FloatError(code, where, reason) from error
    if not all(math.isfinite(v) for v in values):
        raise FloatError("PORT_TYPE_INVALID", where, "nonfinite lookup parameters cannot be stored in a fixed-point type")
    return values


def terminal_values(text, nd, where):
    if nd == 1 and str(text).strip().startswith("["):
        values = fixed_lookup_vector(text, where)
        return values, [len(values)]
    if nd == 2 and str(text).strip().startswith("["):
        try:
            shape, values = dlut_table(text, nd)
        except ValueError as error:
            code, reason = error.args[0]
            raise FloatError(code, where, reason) from error
        return values, shape
    return _lookup_table(text, nd, where)


def _lookup_table(text, nd, where):
    t = str(text).strip()
    if t.startswith("reshape"):
        import fxcore
        try:
            words, shape = fxcore.lutnd_reshape(t)
        except ValueError as e:
            raise FloatError("UNSUPPORTED" if "written as" in str(e) else "BAD_PARAM", where, str(e))
        vals = [float(word) for word in words]
    elif nd == 1:
        vals = _lookup_nums(text, where)
        shape = [len(vals)]
    else:
        raise FloatError("UNSUPPORTED", where, "an n-D table on the float path is recorded as reshape([...],[...]) only")
    n = 1
    for d in shape:
        n *= d
    if len(shape) != nd or n != len(vals) or any(d < 2 for d in shape):
        raise FloatError("BAD_PARAM", where, "the table's shape %s does not fit %d dimensions" % (shape, nd))
    return vals, shape


# parameter_quantization of the float path (a fixed-point table or breakpoint rounded into its type was
# not reported -- the float path's result had no parameter_quantization at all): {location: note}, per run (handle)
NOTES = {}


def _q_param(v, t, where, tie_up=False, loc=None):
    """A breakpoint or table value into a fixed-point type: nearest with ties toward +inf, an overflowing value refused
    (table -0.482421875 into sfix16_En8 is stored -123;
    breakpoints -122.5 / -384.5 LSB stored -122 / -384, +378.5 stored 379 -- the
    fixed-point path's rule, ref/fxcore._quant_param). tie_up is kept for the callers; both give the same rule.
    loc: the parameter element's location -- a value used other than as written is noted there (NOTES)."""
    s, w, f = t
    q = Fraction(v) * (Fraction(2) ** f) if f >= 0 else Fraction(v) / (Fraction(2) ** -f)
    fl = q.numerator // q.denominator
    d = q - fl
    n = fl + 1 if d >= Fraction(1, 2) else fl
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    if lo <= n <= hi:
        if loc is not None and Fraction(n) != q:
            NOTES[loc] = {"written": _num(Fraction(v)), "type": "fixdt(%d,%d,%d)" % t,
                          "used": _num(Fraction(n) * Fraction(2) ** -f), "why": "rounded to the type's precision"}
        return n
    # Table 128 into sfix16_En8 runs in Simulink with the upper limit 127.99609375 (a precision-loss warning) -- the
    # line every fixed-point parameter follows (fxgraph_lib._param_overflow): one LSB or more below the minimum, or
    # more than one LSB above the maximum, stops Simulink under its default diagnostics; in between it saturates
    what = "table value" if where.endswith(".Table") else "breakpoint"
    if q <= lo - 1 or q > hi + 1:
        if _HW.get("overflow", "error") != "error":
            raise FloatError("UNSUPPORTED", where, "%s %r is outside %s: with ParameterOverflowMsg %r Simulink "
                             "saturates it, which the float path does not take (recorded with the default 'error')"
                             % (what, v, tname(t), _HW.get("overflow")))
        raise FloatError("BAD_PARAM", where, "%s %r overflows %s by one LSB or more below its minimum or more than one "
                         "LSB above its maximum (Simulink stops with fxpParameterOverflow under its default "
                         "diagnostics)" % (what, v, tname(t)))
    n = max(lo, min(hi, n))
    if loc is not None:
        NOTES[loc] = {"written": _num(Fraction(v)), "type": "fixdt(%d,%d,%d)" % t,
                      "used": _num(Fraction(n) * Fraction(2) ** -f), "why": "saturated to the type's bound"}
    return n


def _num(v):
    return str(v.numerator) if v.denominator == 1 else repr(float(v))


def _loc(where, j, n):
    return where if n == 1 else "%s[%d]" % (where, j + 1)


def _lk_pre(u, bp, extrap, ultv, r):
    n = len(bp)
    if extrap == "Linear":
        if u <= bp[0]:
            i = 0
        elif u < bp[-1]:
            i = _lk_bs(u, bp)
        else:
            i = n - 2
        return i, r(r(u - bp[i]) / r(bp[i + 1] - bp[i])), False
    if u <= bp[0]:
        return 0, 0.0, False
    if u < bp[-1]:
        i = _lk_bs(u, bp)
        return i, r(r(u - bp[i]) / r(bp[i + 1] - bp[i])), False
    if ultv == "on":
        return n - 1, 0.0, True
    return n - 2, 1.0, False


def _lk_bs(u, bp):
    lo, hi = 0, len(bp) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if u < bp[mid]:
            hi = mid
        else:
            lo = mid
    return lo


# The recorded span of the 'ps_same_out' rule (recordings
# LS, recordings: all 194 designs reproduced; 3-D only in its recorded settings)
PS_SAME_TABLES = ("double", (1, 16, 2), (1, 16, 8))
PS_SAME_RND = ("Floor", "Ceiling", "Nearest", "Zero", "Convergent", "Simplest", "Round")   # Round: LS3a (18 designs)
# ASIC / FPGA (16 designs, every step equal): the same
# rule, recorded with Floor / Nearest / Simplest and outputs whose word is 8, 16 or 32 bits
PS_SAME_ASIC_RND = ("Floor", "Nearest", "Simplest")


def _ps_same_out_outside(bt, ti, tt, to, rnd, extrap, ultv, b, nd):
    """None inside the recorded span of the point-slope 'Same as output' rule; else the first field outside, as text."""
    sat_ = str(b.get("SaturateOnIntegerOverflow", "off")).strip()
    nd3_old = nd == 3 and ti == DOUBLE and tt == DOUBLE and to == (1, 16, 6) and rnd == "Simplest" and \
        extrap == "Clip" and sat_ == "off"
    # 3-D, LS3e (36 designs): single input, fixdt(1,16,8) table, fixdt(1,32,20) / fixdt(0,8,4), Floor / Nearest /
    # Convergent, saturation on and off, 3 .. 5 breakpoints per dimension, UseLastTableValue off, host
    nd3_new = nd == 3 and ti == SINGLE and tt == (1, 16, 8) and to in ((1, 32, 20), (0, 8, 4)) and \
        rnd in ("Floor", "Nearest", "Convergent") and extrap == "Clip" and ultv == "off"
    if bt not in ("Lookup1D", "Lookup2D") and not (nd3_old or nd3_new):
        # 3-D: recorded with double input and table into fixdt(1,16,6), Simplest, saturation off, Clip
        # (4 designs) and the LS3e set above
        return "a table of %d dimensions with these types (recorded: 1-D and 2-D; 3-D only double into fixdt(1,16,6) " \
               "with Simplest and saturation off, or single with a fixdt(1,16,8) table into fixdt(1,32,20) / " \
               "fixdt(0,8,4) with Floor / Nearest / Convergent)" % nd
    if tt not in PS_SAME_TABLES:
        return "table type %s (recorded: double, fixdt(1,16,2), fixdt(1,16,8))" % tname(tt)
    s, w, f = to
    if not ((s, w) == (1, 16) and 2 <= f <= 12 or to in ((0, 8, 4), (0, 12, 4), (1, 32, 20))):
        return "output type %s (recorded: fixdt(1,16,2..12), fixdt(0,8,4), fixdt(0,12,4), fixdt(1,32,20))" % tname(to)
    if rnd not in PS_SAME_RND or (nd == 3 and rnd == "Round"):
        return "RndMeth %s" % rnd
    if extrap != "Clip":
        return "ExtrapMethod %s" % extrap
    # UseLastTableValue on: recorded with every input / table type in 1-D and 2-D (LS3a / b / c), 3-D as above
    for d in range(nd):
        n = len(_lookup_nums(b.get("BreakpointsForDimension%d" % (d + 1), ""), "design"))
        if not (2 <= n <= 9 if nd == 1 else 2 <= n <= 9 if nd == 2 else (n in (3, 5) if nd3_old else 3 <= n <= 5)):
            return "%d breakpoints in dimension %d (recorded: %s)" % (n, d + 1, "2..9" if nd < 3 else "3 or 5" if
                                                                       nd3_old else "3..5")
    return None


def _fit(n, t, sat):
    s, w, _f = t
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    if lo <= n <= hi:
        return n
    if sat:
        return min(max(n, lo), hi)
    n &= (1 << w) - 1
    return n - (1 << w) if s and n >= 1 << (w - 1) else n


def _lk_ps_same_out(us, bps, tb, shape, ultv, r, wk, to, rnd, sat, same, tfix=False):
    """Linear point-slope from floating-point inputs into a fixed-point output with the intermediate type 'Inherit:
    Same as output' (recordings 150, recordings 28,
    recordings). Each interpolation, dimension 1 first:
    y = fit_T(y0_T + p_T), y0_T = y0 cast into the output type T by RndMeth (saturating or wrapping), p = (y1 - y0) * f
    in floating point -- the table's type when the table is double, the input's when it is fixed point -- cast into T
    the same way, except that when the table's type is T itself p is only rounded onto T's grid (no range limit before
    the sum). f comes from the input's type; Clip: f = 0 / 1 at the ends (at or above the last breakpoint, and NaN, the
    last value directly with UseLastTableValue on); a later dimension interpolates the earlier results as values of
    T."""
    nd = len(bps)
    pre = [_lk_pre(u, bp, "Clip", ultv, r) for u, bp in zip(us, bps)]
    strides = [1]
    for d in range(1, nd):
        strides.append(strides[-1] * shape[d - 1])
    sc = 2.0 ** to[2]
    wide = (1, 256, to[2])
    # with saturation off the stages wrap in T's container word (8 / 16 / 32 / 64 bits) and only the result is wrapped
    # into T's own word length: a 12-bit output carries a 16-bit value from one dimension to the next
    # (a double table above fixdt(0,12,4)'s
    # range); the outputs recorded so far with a word of their own container width see no difference
    tc = to if sat else (to[0], next(c for c in (8, 16, 32, 64, 128) if c >= to[1]), to[2])

    def rec(d, idx):
        if d < 0:
            v = tb[sum(i * s_ for i, s_ in zip(idx, strides))]
            # a fixed-point table value into T is a fixed-to-fixed cast: Simplest is Floor there (LS2 recordings); from a
            # double table it is Zero
            return v, float_to_fixed(v, tc, "Floor" if (tfix and rnd == "Simplest") else rnd, sat)
        i, f, end = pre[d]
        i0 = list(idx)
        i0[d] = i
        if end:
            # the last value taken directly (UseLastTableValue): a later dimension still interpolates it as a value of
            # T (recordings 3-D recordings)
            v_, vT_ = rec(d - 1, i0)
            return vT_ / sc, vT_
        i1 = list(idx)
        i1[d] = i + 1
        (a, aT), (b_, _bT) = rec(d - 1, i0), rec(d - 1, i1)
        # the operands go into the working type first (a 32-bit T value is not exact in single: LS2 recordings)
        pf = wk(wk(wk(b_) - wk(a)) * f)
        pT = float_to_fixed(pf, wide, rnd, False) if same else float_to_fixed(pf, tc, rnd, sat)
        yT = _fit(aT + pT, tc, sat)
        return yT / sc, yT
    return _fit(rec(nd - 1, [0] * nd)[1], to, sat)


def _lk_eval(us, bps, tb, shape, interp, extrap, ultv, r, where, sample):
    nd = len(bps)
    pre = [_lk_pre(u, bp, extrap if interp not in ("Flat", "Nearest") else "Clip", ultv, r) for u, bp in zip(us, bps)]
    strides = [1]
    for d in range(1, nd):
        strides.append(strides[-1] * shape[d - 1])

    def at(idx):
        return tb[sum(i * s for i, s in zip(idx, strides))]

    if interp == "Flat":
        # the cell of the search; the last value from the last breakpoint on and for a NaN. Never read from the fraction: below an
        # inner breakpoint it rounds to 1 (native: a test)
        return at([i if u < bp[-1] else len(bp) - 1 for (i, _f, _end), bp, u in zip(pre, bps, us)])
    if interp == "Nearest":
        # recordings (36 designs: midpoints, +-1 ulp, breakpoints; dyadic and non-dyadic, double /
        # single, 1-D / 2-D / 3-D): the upper value unless u - bp[i] < bp[i+1] - u, both in the working precision --
        # a tie goes up, a NaN goes up (103 more designs, NaN at step 12)
        return at([len(bp) - 1 if end else (i if r(u - bp[i]) < r(bp[i + 1] - u) else i + 1)
                   for (i, f, end), bp, u in zip(pre, bps, us)])
    base = [len(bp) - 1 if end else i for (i, f, end), bp in zip(pre, bps)]

    def rec(d, idx):
        if d < 0:
            return at(idx)
        i, f, end = pre[d]
        i0 = list(idx)
        i0[d] = base[d]
        if end:
            return rec(d - 1, i0)
        i1 = list(idx)
        i1[d] = base[d] + 1
        a, b_ = rec(d - 1, i0), rec(d - 1, i1)
        if interp == "Linear point-slope":
            return r(r(r(b_ - a) * f) + a)
        if not (where is not None and extrap == "Linear"):
            left = r(r(1.0 - f) * a)
            right = r(f * b_)
            return r(left + right)
        # Linear extrapolation can create a NaN from non-NaN operands (inf * 0, inf - inf); its sign is the host
        # CPU's default NaN. The recordings (x86-64 Windows, words included) give the x86 default NaN -- negative --
        # and carry a NaN operand through, the first operand's when both are NaN: modelled here on x86-64 hosts. On
        # any other host (arm64: a positive default NaN) no recording says what Simulink gives, so a created NaN
        # stays refused there.
        bp = bps[d]
        created = []
        f2 = f
        if math.isnan(f) and not any(math.isnan(v) for v in (us[d], bp[i], bp[i + 1])):
            created.append("fraction")
            f2 = -math.nan
        one_minus = _x86_nan(r(1.0 - f2), 1.0, f2, created)
        left = _x86_nan(r(one_minus * a), one_minus, a, created)
        right = _x86_nan(r(f2 * b_), f2, b_, created)
        value = _x86_nan(r(left + right), left, right, created)
        if created and not _host_x86():
            raise FloatError("UNSUPPORTED", where, "Linear Lagrange at sample %d: extrapolation generated "
                             "a NaN whose sign is platform-dependent (recorded on x86-64 hosts only)" % sample)
        return value
    return rec(nd - 1, [0] * nd)


def _host_x86():
    """The recorded rule for a NaN that is made, that of x86-64, on every machine."""
    return True


def _x86_nan(value, x, y, created=None):
    """The x86 result of a binary operation whose exact result rounded to value: a NaN operand is carried (the first
    one if both are NaN); a NaN from non-NaN operands is the negative default NaN (noted in created)."""
    if math.isnan(x):
        return x
    if math.isnan(y):
        return y
    if math.isnan(value):
        if created is not None:
            created.append("operation")
        return -math.nan
    return value


def _lookup(bt, b, ts, xs, nsteps, where, check_values):
    nd = 1 if bt == "Lookup1D" else 2 if bt == "Lookup2D" else int(str(b.get("NumberOfTableDimensions", "3")).strip())
    if len(ts) != nd:
        raise FloatError("BAD_CONNECTION", where, "%s with %d table dimensions needs %d inputs" % (bt, nd, nd))
    for k, v in b.items():
        if k in LOOKUP_FREE or k.startswith("_") or (k.startswith("BreakpointsForDimension") and
                                                       (k.endswith("DataTypeStr") and str(v).strip() ==
                                                        "Inherit: Same as corresponding input" or
                                                        k.endswith(("FirstPoint", "Spacing", "Source", "Min", "Max"))
                                                        and (not k.endswith("Source") or str(v).strip() == "Dialog"))):
            continue
        if k in LOOKUP_FIXED and str(v).strip() == LOOKUP_FIXED[k]:
            continue
        if k == "IntermediateResultsDataTypeStr" and str(v).strip() in LOOKUP_PS_IT:
            continue   # point-slope into a fixed-point output (below); the support domain keys it
        if k in ("InternalRulePriority", "FractionDataTypeStr"):
            continue   # used by fixed-point intermediate rules only; the float rules below do not read them
        raise FloatError("UNSUPPORTED", where + "." + k, "%s %s = %r on the float path is not recorded" % (bt, k, v))
    if str(b.get("IntermediateResultsDataTypeStr", "Inherit")).strip() not in FLOATS and any(t in FLOATS for t in ts) and \
            not str(b.get("IntermediateResultsDataTypeStr", "Inherit")).strip().startswith("Inherit"):
        raise FloatError("UNSUPPORTED", where + ".IntermediateResultsDataTypeStr", "%s with a floating-point input and a written fixed-point "
                         "intermediate type: Simulink casts to it at every step, which this engine does not follow; leave it at 'Inherit: "
                         "Same as output', or convert the input to fixed point first" % bt)
    interp = str(b.get("InterpMethod", "Linear point-slope")).strip()
    extrap = str(b.get("ExtrapMethod", "Linear")).strip()
    ultv = str(b.get("UseLastTableValue", "off")).strip()
    rnd = str(b.get("RndMeth", "Simplest")).strip()
    sat = str(b.get("SaturateOnIntegerOverflow", "off")).strip()
    if interp not in ("Linear point-slope", "Linear Lagrange", "Flat", "Nearest"):
        raise FloatError("UNSUPPORTED", where + ".InterpMethod", "%s InterpMethod %r on the float path is not "
                         "recorded" % (bt, interp))
    if extrap not in ("Linear", "Clip") or ultv not in ("on", "off"):
        raise FloatError("UNSUPPORTED", where + ".ExtrapMethod", "%s ExtrapMethod %r is not recorded" % (bt, extrap))
    ot = str(b.get("OutDataTypeStr", "Inherit: Same as first input")).strip()
    to = ts[0] if ot == "Inherit: Same as first input" else parse_type(ot)
    if isinstance(to, str) and to not in FLOATS:
        raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "%s output rule %r on the float path is not "
                         "recorded" % (bt, ot))
    tt_ = str(b.get("TableDataTypeStr", "Inherit: Same as output")).strip()
    tt = to if tt_ == "Inherit: Same as output" else parse_type(tt_)
    if any(t not in FLOATS for t in ts) and not (all(t == ts[0] for t in ts)):
        raise FloatError("UNSUPPORTED", where, "%s with inputs of different types is not recorded" % bt)
    linear = interp not in ("Flat", "Nearest")
    if linear and extrap == "Linear" and not (all(t in FLOATS for t in ts) and tt in FLOATS and to in FLOATS):
        raise FloatError("PORT_TYPE_INVALID", where + ".ExtrapMethod", "Simulink rejects linear extrapolation unless "
                         "the input, table and output are all floating point (Simulink:blocks:OnlyExtrapFloatAndHalf); "
                         "set ExtrapMethod to Clip")
    ti = ts[0]
    if ti in FLOATS and tt == ti and to == ti:
        form, work = "float", ti
    elif ti not in FLOATS and ti != BOOL and tt == DOUBLE and to == DOUBLE:
        form, work = "fixed_in", DOUBLE
    elif bt in ("Lookup1D", "Lookup2D") and ti not in FLOATS and ti != BOOL and to == DOUBLE and tt not in FLOATS and tt != BOOL:
        # backprop (the output back-propagated to double): the table quantised into its
        # own fixed-point type, the breakpoints into the input's, then the double rule (all 45 recorded designs at
        # every step; a double table / unquantised breakpoints / (1-f)*a + f*b each fail some)
        why = _fixed_table_double_outside(ti, tt, interp, extrap, ultv, wide="direct" if _HW.get("lut_direct") and
                                          bt == "Lookup1D" else bool(b.get("_lkbp")))
        if why:
            raise FloatError("UNSUPPORTED", where, "Lookup1D from %s with table %s into double: %s is not recorded"
                             % (tname(ti), tname(tt), why))
        form, work = "fixed_in", DOUBLE
    elif ti == DOUBLE and tt == DOUBLE and to not in FLOATS and to != BOOL and interp != "Linear point-slope" and \
            rnd == "Simplest" and sat == "off":
        form, work = "fixed_out", DOUBLE
    elif ti in FLOATS and to not in FLOATS and to != BOOL and interp == "Linear point-slope" and \
            str(b.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip() in LOOKUP_PS_IT and \
            (tt == DOUBLE or (tt not in FLOATS and tt != BOOL)):
        form, work = "ps_fixed_out", ti
    elif ti in FLOATS and to not in FLOATS and to != BOOL and interp == "Linear point-slope" and \
            str(b.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip() == "Inherit: Same as output" \
            and (tt == DOUBLE or (tt not in FLOATS and tt != BOOL)) and all(t == ti for t in ts):
        form, work = "ps_same_out", ti
    else:
        raise FloatError("UNSUPPORTED", where, "%s with input %s, table %s, output %s and InterpMethod %s is not "
                         "recorded on the float path" % (bt, tname(ti), tname(tt), tname(to), interp))
    if form == "ps_same_out":
        why = _ps_same_out_outside(bt, ti, tt, to, rnd, extrap, ultv, b, nd)
        if why:
            raise FloatError("UNSUPPORTED", where, "%s Linear point-slope from %s into %s with the intermediate type "
                             "'Inherit: Same as output': %s is not recorded" % (bt, tname(ti), tname(to), why))
    r = (lambda v: v) if work == DOUBLE else F.to_single
    bps = []
    for d in range(nd):
        field = "BreakpointsForDimension%d" % (d + 1)
        parse_axis = fixed_lookup_vector if form == "fixed_in" else _lookup_nums
        raw = parse_axis(b.get(field, ""), where + "." + field)
        if form == "fixed_in":
            s_, w_, f_ = ti
            bpw_ = where + ".BreakpointsForDimension%d" % (d + 1)
            vs = [_q_param(v, ti, where, loc=_loc(bpw_, j, len(raw))) for j, v in enumerate(raw)]
            raw = [float(Fraction(n) / (Fraction(2) ** f_)) if f_ >= 0 else float(n * 2 ** -f_) for n in vs]
        else:
            raw = [r(v) for v in raw] if work == DOUBLE else [
                _single_block_parameter(v, "%s.%s[%d]" % (where, field, j + 1), "breakpoint", _HW.get("overflow", "error"))
                for j, v in enumerate(raw)]
        if len(raw) < 2 or any(not raw[i] < raw[i + 1] for i in range(len(raw) - 1)) or \
                not all(map(math.isfinite, raw)):   # (a NaN is in no order; Simulink stops on Inf: REVIEW_CORNERS_1 v10)
            raise FloatError("BAD_PARAM", where + ".BreakpointsForDimension%d" % (d + 1), "breakpoints must be "
                             "strictly increasing (after quantisation)")
        bps.append(raw)
    reader = terminal_values if form == "fixed_in" and bt in ("Lookup1D", "Lookup2D") and (
        tt != DOUBLE or (nd == 2 and b.get("_lkbp") and str(b.get("Table", "")).strip().startswith("["))) \
        else _lookup_table
    vals, shape = reader(b.get("Table", ""), nd, where + ".Table")
    if shape != [len(bp) for bp in bps]:
        raise FloatError("BAD_PARAM", where + ".Table", "the table's shape %s does not match the breakpoints %s"
                         % (shape, [len(bp) for bp in bps]))
    if form in ("ps_fixed_out", "ps_same_out") or (form == "fixed_in" and tt != DOUBLE):
        # the table at its run-time value: a fixed-point table type quantises it (nearest), a double one keeps it
        tb = [float(Fraction(_q_param(v, tt, where + ".Table", tie_up=True, loc=_loc(where + ".Table", j, len(vals))))
                    / (Fraction(2) ** tt[2])) if tt != DOUBLE else v for j, v in enumerate(vals)]
    else:
        tb = [r(v) for v in vals] if work == DOUBLE else [
            _single_block_parameter(v, "%s.Table[%d]" % (where, j + 1), "table value", _HW.get("overflow", "error"))
            for j, v in enumerate(vals)]
    if bt == "Lookup1D" and ti in FLOATS and to in FLOATS and interp not in ("Flat", "Nearest") and bps[0][0] == 0 and \
            tb[0] == 0 and math.copysign(1.0, tb[0]) < 0:   # (an input -0 meets it: the zero then has the other sign in Simulink)
        raise FloatError("UNSUPPORTED", where + ".Table", "the first Table entry is a zero with a minus sign (-0) at a first breakpoint 0: InterpMethod "
                         "Linear point-slope may give a zero of the other sign there; write 0 for it, which gives equal values")
    out = []
    for k in range(nsteps):
        us = [to_float(x[k], t, DOUBLE) if form == "fixed_in" else x[k] for x, t in zip(xs, ts)]
        if form == "ps_same_out":
            out.append(_lk_ps_same_out(us, bps, tb, shape, ultv, r, F.to_single if (tt != DOUBLE and ti == SINGLE)
                                       else (lambda v: v), to, rnd, sat == "on", tt == to, tt != DOUBLE))
            continue
        y = _lk_eval(us, bps, tb, shape, interp, extrap, ultv, r, where if check_values else None, k)
        if form == "fixed_out":
            y = float_to_fixed(y, to, "Zero", False)
        elif form == "ps_fixed_out":
            y = float_to_fixed(y, to, rnd, sat == "on")
        out.append(y)
    return to, out


def _convert(v, t, to, rnd, sat):
    if to in FLOATS:
        return to_float(v, t, to)
    if to == BOOL:
        return 0 if (t not in FLOATS and v == 0) or (t in FLOATS and v == 0) else 1
    if t in FLOATS:
        return float_to_fixed(v, to, rnd, sat, t)
    raise FloatError("UNSUPPORTED", None, "fixed-point to fixed-point conversion is not on the float path")


def _convert_si(v, t, to, rnd, sat):
    """ConvertRealWorld 'Stored Integer (SI)': the stored integer carried over -- a fixed-point input's stored integer
    as a float, a float input rounded into the output's stored integer."""
    if t in FLOATS and to not in FLOATS and to != BOOL:
        return float_to_fixed(v, (to[0], to[1], 0), rnd, sat)
    if t not in FLOATS and t != BOOL and to in FLOATS:
        return to_float(v, (t[0], t[1], 0), to)
    return _convert(v, t, to, rnd, sat)


# ---------------------------------------------------------------- the support domain
KEY_PARAMS = ("OutDataTypeStr", "Inputs", "RndMeth", "SaturateOnIntegerOverflow", "ParamDataTypeStr",
              "ConvertRealWorld", "Criteria", "Function")


KEY_DEFAULTS = {   # the library defaults of the rule-selecting parameters, so a parameter left out keys as its default
    "Sum": {"OutDataTypeStr": INHERIT_RULE, "Inputs": "++", "RndMeth": "Floor", "SaturateOnIntegerOverflow": "off"},
    "Product": {"OutDataTypeStr": INHERIT_RULE, "Inputs": "**", "RndMeth": "Zero", "SaturateOnIntegerOverflow": "off"},
    "Gain": {"OutDataTypeStr": INHERIT_RULE, "RndMeth": "Floor", "SaturateOnIntegerOverflow": "off",
             "ParamDataTypeStr": INHERIT_RULE},
    "Abs": {"OutDataTypeStr": "Inherit: Same as input", "RndMeth": "Floor", "SaturateOnIntegerOverflow": "on"},
    "UnaryMinus": {"SaturateOnIntegerOverflow": "on"},
    "MinMax": {"OutDataTypeStr": "Inherit: Same as first input", "Inputs": "1", "RndMeth": "Floor",
               "SaturateOnIntegerOverflow": "off", "Function": "min"},
    "Switch": {"OutDataTypeStr": "Inherit: Inherit via internal rule", "RndMeth": "Floor",
               "SaturateOnIntegerOverflow": "off", "Criteria": "u2 >= Threshold"},
    "Constant": {"OutDataTypeStr": "Inherit: Inherit from 'Constant value'"},
    "DataTypeConversion": {"OutDataTypeStr": BACKPROP, "RndMeth": "Zero", "SaturateOnIntegerOverflow": "off",
                           "ConvertRealWorld": "Real World Value (RWV)"},
    "Outport": {"OutDataTypeStr": "Inherit: auto"}}


def lib_defaults(bt):
    """The block's library defaults from the engine's registry (blockspec DEFAULTS + JSON_LIBRARY_DEFAULTS, recorded in
    recordings), then KEY_DEFAULTS for what the registry does not list."""
    import blockspec as _bs
    d = dict(KEY_DEFAULTS.get(bt, {}))
    d.update(_bs.DEFAULTS.get(bt, {}))
    d.update(_bs.JSON_LIBRARY_DEFAULTS.get(bt, {}))
    return d


def _norm(bt, k, v):
    v = str(v).strip()
    if k == "Inputs":
        v = v.replace("|", "")
        if v.isdigit():
            v = ("+" if bt == "Sum" else "*") * int(v) if bt in ("Sum", "Product") else v
    return v


# the rule selectors of the blocks the float path opened from the prototype recordings (kept apart so the other
# blocks' keys stay as recorded)
PROTO_EXTRA = {"RelationalOperator": ("Operator",), "LogicalOperator": ("Operator", "Inputs"),
               "DiscreteFir": ("FilterStructure",)}


def block_key(bt, b, ts, asic, dst_types):
    """The tuple a block is opened by: its type, its input types, the parameters that select a rule (with the library
    default where left out; values such as Gain / Constant / Threshold are free), the hardware and -- for back
    propagation -- its destinations' types."""
    dflt = lib_defaults(bt)
    if bt in PROTO_EXTRA:   # the recorded library defaults of the blocks only the prototype recordings key
        dflt = dict(dflt, **PROTO_LIB.get(bt, {}))
    key = [bt, [tname(t) for t in ts], [_norm(bt, k, b.get(k, dflt.get(k, ""))) for k in KEY_PARAMS], bool(asic),
           dst_types]
    if bt in LOOKUPS:   # the Lookup rule selectors (kept apart so the other blocks' keys stay as recorded)
        # (off is the default of UseLastTableValue: a file written by the export states it, a request may leave it out)
        key.append(["" if k == "UseLastTableValue" and str(b.get(k, "")).strip() == "off" and k not in dflt else
                    _norm(bt, k, b.get(k, dflt.get(k, ""))) for k in LOOKUP_KEY_PARAMS] +
                   [str(b.get("NumberOfTableDimensions", dflt.get("NumberOfTableDimensions", ""))).strip()
                    if bt == "LookupND" else ""])
        it_ = str(b.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip()
        if it_ != "Inherit: Same as output":   # only then, so every earlier Lookup key stays as recorded
            key.append(["IntermediateResultsDataTypeStr", it_])
    elif bt in PROTO_EXTRA:
        key.append(["%s %s" % (k, _norm(bt, k, b.get(k, dflt.get(k, "")))) for k in PROTO_EXTRA[bt]])
    return key


def design_keys(design, inputs, asic, overflow_mode="error", dti_clock=None):
    """[(block, key)] of every block of a design, from one type pass (one step of zeros)."""
    _HW["asic"] = bool(asic)
    design = _lower_pl(design)
    blocks = design["blocks"]
    zeros = {n: (t, [0.0 if t in FLOATS else 0]) for n, (t, _v) in inputs.items()}
    _outs, types = simulate(design, zeros, 1, check_values=False, overflow_mode=overflow_mode, dti_clock=dti_clock)
    _HW["key_types"] = types   # the compiled types of the type pass (in_domain: chain_ok, _cdy_shape)
    src = {n: {} for n in blocks}
    for ln in design["lines"]:
        src[ln["dst"]][int(ln.get("dport", 1))] = ln["src"]
    keys = []
    for n, b in blocks.items():
        if b["type"] in ("Inport",):
            continue
        ins = [src[n][k] for k in sorted(src[n])]
        dst = sorted(str(blocks[ln["dst"]].get("OutDataTypeStr", "Inherit: auto"))
                     for ln in design["lines"] if ln["src"] == n and blocks[ln["dst"]]["type"] == "Outport")
        keys.append((n, json.dumps(block_key(b["type"], b, [types[i] for i in ins], asic, dst))))
    return keys


_DOMAIN = None


def domain():
    """engine/float_domain.json (the regression check): the block keys of every recordings design
    the simulator reproduced bit for bit."""
    global _DOMAIN
    if _DOMAIN is None:
        import os
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "float_domain.json")
        _DOMAIN = {json.dumps(k) for k in json.load(open(p, encoding="utf-8"))} if os.path.exists(p) else set()
    return _DOMAIN


# recordings of a back-propagated double into a Switch control port (40 designs run, host and ASIC, 8 steps): the
# exact block keys of the recorded shape (_bp_switch_ctl_chain) -- the other Sum / MinMax input sfix17, a Data Type
# Conversion source from sfix16_En4, both Switch data ports int8, Criteria 'u2 > Threshold'. Admitted only for the
# blocks of a matched chain (in_domain)
_BPSW_R = [INHERIT_RULE, "", "Floor", "off", "", "", "", ""]
BPSW_KEYS = {json.dumps(k_) for a_ in (False, True) for k_ in (
    ["Constant", [], [BACKPROP, "", "", "", "", "", "", ""], a_, []],
    ["DataTypeConversion", ["fixdt(1,16,4)"], [BACKPROP, "", "Floor", "off", "", "Real World Value (RWV)", "", ""], a_,
     []],
    ["Sum", ["fixdt(1,17,0)", "double"], [INHERIT_RULE, "++", "Floor", "off", "", "", "", ""], a_, []],
    ["MinMax", ["fixdt(1,17,0)", "double"], [INHERIT_RULE, "2", "Floor", "off", "", "", "", "max"], a_, []],
    ["UnitDelay", ["double"], ["", "", "", "", "", "", "", ""], a_, []],
    ["Abs", ["double"], ["Inherit: Same as input", "", "Floor", "off", "", "", "", ""], a_, []],
    ["Saturation", ["double"], ["", "", "Floor", "", "", "", "", ""], a_, []],
    ["UnaryMinus", ["double"], ["", "", "", "off", "", "", "", ""], a_, []],
    ["Switch", ["fixdt(1,8,0)", "double", "fixdt(1,8,0)"], _BPSW_R[:6] + ["u2 > Threshold", ""], a_,
     ["Inherit: auto"]],
    ["Outport", ["fixdt(1,8,0)"], ["Inherit: auto", "", "", "", "", "", "", ""], a_, []])}


def _bp_switch_blocks(design):
    """The blocks of every recorded Switch-control back-propagation chain (_bp_switch_ctl_chain) and the Outports
    its Switch drives."""
    blocks, lines = design["blocks"], design["lines"]
    out = set()
    for n in blocks:
        ch = _bp_switch_ctl_chain(n, blocks, lines)
        if ch:
            out |= set(ch)
            out |= {ln["dst"] for ln in lines if ln["src"] == ch[-1] and blocks[ln["dst"]]["type"] == "Outport"}
    return out


# ---- the prototype recordings (R2026b, host, 39 models at library defaults, every step of every Outport equal).
# OPENINGS v2: an axis is opened past its recorded
# values only where it was recorded as a 2 x 2 cross with another axis:
#   Sum: signal class (all double / all single) x input count (2 .. 4) x sign string (a leading '+', '+' / '-');
#        RndMeth / saturation stay at the recorded library defaults Floor / off (a float output uses neither, but the
#        other tuples are opened only where the basic float recordings hold them: the float checks keep
#        Nearest / on refused);
#   Product: class x count (2 / 3) x one '/' at most after a leading '*';
#   MinMax: class x count (2 .. 4) x Function (min / max);
#   Switch: class x Criteria ('u2 >= Threshold' / 'u2 > Threshold'); 'u2 ~= 0' single only;
#   the destination axis: a block straight before an untyped Outport (recorded) and before another float block
#        (cd1 / cs1 / cd3 / cd4, Gain / Sum / Product / Relational / DTI / Unit Delay on both sides) -- _chain_key.
# Everything else is locked to the recorded key (PROTO_KEYS): the mixed single / double blocks (sm1, pm1, mm1, rm1,
# cs1), the Relational operators per class, Saturation / Unit Delay / Delay / DTI / FIR per class, Logical AND.
_PK_R = [INHERIT_RULE, "", "Floor", "off", "", "", "", ""]
_SAT_R = ["", "", "Floor", "", "", "", "", ""]
_SAT_R2 = ["Inherit: Same as input", "", "Floor", "", "", "", "", ""]   # the same, the output rule written out
_REL_R = ["boolean", "", "Simplest", "", "", "", "", ""]
_O = ["Inherit: auto"]
PROTO_KEYS = {json.dumps(k_) for k_ in (
    ["Sum", ["single", "double", "single"], [INHERIT_RULE, "+++"] + _PK_R[2:], False, _O],          # sm1
    ["Product", ["single", "double", "single"], [INHERIT_RULE, "***"] + _PK_R[2:], False, _O],      # pm1
    ["MinMax", ["double", "single", "double"], [INHERIT_RULE, "3"] + _PK_R[2:7] + ["max"], False, _O],   # mm1
    ["Sum", ["single", "double"], [INHERIT_RULE, "++"] + _PK_R[2:], False, _O],                     # cs1 S
    ["Saturation", ["double"], _SAT_R, False, _O], ["Saturation", ["single"], _SAT_R, False, _O],   # ad1 / as1
    ["Saturation", ["double"], _SAT_R2, False, _O], ["Saturation", ["single"], _SAT_R2, False, _O],
    ["Switch", ["double", "boolean", "double"], _PK_R[:6] + ["u2 ~= 0", ""], False, _O],            # cd4 W
    ["UnitDelay", ["single"], [""] * 8, False, _O], ["Delay", ["single"], [""] * 8, False, _O],     # zs1 / zs2
    # the double Unit Delay / Delay (FAMILY3_KEYS), here for the chain axis (the double loop)
    ["UnitDelay", ["double"], [""] * 8, False, _O], ["Delay", ["double"], [""] * 8, False, _O],
    ["Outport", ["boolean"], ["Inherit: auto"] + [""] * 7, False, []],                            # rd1 / rs1 / rm1
    ["LogicalOperator", ["boolean", "boolean"], ["boolean", "2"] + [""] * 6, False, _O,
     ["Operator AND", "Inputs 2"]],                                                                # cd4 L
    ["DiscreteFir", ["double"], ["Inherit: Same as input", "", "Floor", "off", "", "", "", ""], False, _O,
     ["FilterStructure Direct form"]],                                                             # fd1
    ["DiscreteFir", ["single"], ["Inherit: Same as input", "", "Floor", "off", "", "", "", ""], False, _O,
     ["FilterStructure Direct form"]]) +                                                           # fs1
    tuple(["RelationalOperator", ts_, _REL_R, False, _O, ["Operator " + op_]] for ts_, op_ in (
        (["double", "double"], "<="), (["double", "double"], ">"), (["double", "double"], "<"),   # rd1, cd4 R1 / R2
        (["single", "single"], ">"), (["single", "double"], "==")))}                               # rs1, rm1


def _proto_key(k):
    """True when key k is inside the float_proto_native opening (see above)."""
    kk = json.loads(k)
    if json.dumps(kk) in PROTO_KEYS:
        return True
    bt, ts, ps, asic, dst = kk[:5]
    if asic or dst != _O or len(kk) != 5 or len(set(ts)) != 1 or ts[0] not in FLOATS:
        return False
    out, inp, rnd, sat, _pt, _crw, crit, fn = ps
    if out != INHERIT_RULE or (rnd, sat) != ("Floor", "off"):
        return False
    if bt == "Sum":
        return bool(re.match(r"^\+[+-]{1,3}$", inp)) and len(inp) == len(ts)
    if bt == "Product":
        return bool(re.match(r"^\*[*/]{1,2}$", inp)) and inp.count("/") <= 1 and len(inp) == len(ts)
    if bt == "MinMax":
        return inp in ("2", "3", "4") and int(inp) == len(ts) and fn in ("min", "max")
    if bt == "Switch":
        return len(ts) == 3 and (crit in ("u2 >= Threshold", "u2 > Threshold") or (crit == "u2 ~= 0" and
                                                                                  ts[0] == SINGLE))
    return False


CHAIN_DEFAULT_PARAMS = ("OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "ParamDataTypeStr", "ConvertRealWorld")


def _chain_key(k, accepted):
    """The prototype recordings' chains (the destination axis): a block whose output feeds
    other blocks (and possibly untyped Outports) computes what it computes before an untyped Outport -- its key with
    the destination ["Inherit: auto"] answers it, when its output is double / single / boolean by its own rule (not
    back-propagated) and accepted(key) holds for that key."""
    kk = json.loads(k)
    if kk[0] in ("Outport", "Inport") or any(d != "Inherit: auto" for d in kk[4]) or kk[4] == _O:
        return False
    if kk[2][0] == BACKPROP or (kk[0] == "DataTypeConversion" and kk[2][0] in ("", BACKPROP)):
        return False
    # the chains were recorded with every block at its library defaults: the output rule, RndMeth, saturation and
    # parameter type stay there (a non-default tuple keeps its recorded destination, e.g. the double-Constant recordings
    # cdx09's Gain into a Sum only with RndMeth Floor)
    dflt = lib_defaults(kk[0])
    if kk[0] in PROTO_EXTRA:
        dflt = dict(dflt, **PROTO_LIB.get(kk[0], {}))
    for i, name in enumerate(KEY_PARAMS):
        if name in CHAIN_DEFAULT_PARAMS and kk[2][i] != _norm(kk[0], name, dflt.get(name, "")):
            return False
    k2 = json.dumps(kk[:4] + [_O] + kk[5:])
    return accepted(k2)


# recordings of a third double-Constant family (8 witnesses, host): the
# exact recorded block keys, each answered by the rule that fits every step (Switch: threshold cast to single; Sum:
# fixed point to double, added in double, one cast into the output -- _arith; Gain: parameter quantised first;
# Unit Delay / Delay(3): the literal double initial condition)
FAMILY3_KEYS = {json.dumps(k_) for k_ in (
    ["Switch", ["single", "single", "single"], [INHERIT_RULE, "", "Floor", "off", "", "", "u2 >= Threshold", ""], False,
     ["Inherit: auto"]],
    ["Sum", ["single", "fixdt(1,32,30)", "double"], [INHERIT_RULE, "+++", "Floor", "off", "", "", "", ""], False,
     ["Inherit: auto"]],
    ["Sum", ["fixdt(1,8,4)", "double"], ["fixdt(1,16,2)", "++", "Floor", "off", "", "", "", ""], False, ["Inherit: auto"]],
    ["Sum", ["fixdt(1,8,4)", "double"], ["fixdt(1,16,2)", "++", "Nearest", "off", "", "", "", ""], False,
     ["Inherit: auto"]],
    ["Sum", ["fixdt(1,32,30)", "double"], ["fixdt(1,32,3)", "++", "Floor", "off", "", "", "", ""], False,
     ["Inherit: auto"]],
    ["Gain", ["double"], [INHERIT_RULE, "", "Floor", "off", "fixdt(1,16,14)", "", "", ""], False, ["Inherit: auto"]],
    ["Sum", ["double", "double"], [INHERIT_RULE, "++", "Floor", "off", "", "", "", ""], False, []],
    ["UnitDelay", ["double"], ["", "", "", "", "", "", "", ""], False, ["Inherit: auto"]],
    ["Delay", ["double"], ["", "", "", "", "", "", "", ""], False, ["Inherit: auto"]])}


# ---- FP3: three refusal classes whose recordings the
# float path's existing arithmetic reproduces bit for bit, opened on the recorded tuples only (no axis was recorded
# as a cross, so none is widened):
#   1. key-path recordings of dtc_double_out / dtc_double_gain_back (12 designs): a Data Type Conversion from a
#      fixed-point Inport (FP3_TYPES) to double, host and ASIC -- straight into one untyped Outport, or into a default
#      double Gain and a conversion back to the input's type (Nearest, saturation off) before the untyped Outport;
#   2. the same lane's sum_double (6 designs): a Sum '++' typed double of that Inport and a default Unit Delay of its
#      own output, host and ASIC;
#   3. lookup back-propagation recordings (5 designs): the back-propagated double 1-D Lookup on
#      ASIC / FPGA, per recorded (input type, table type, UseLastTableValue) and destination block.
FP3_TYPES = ("fixdt(1,16,8)", "fixdt(1,12,4)", "fixdt(0,8,4)")
_FP3_DTC_R = ["", "Floor", "off", "", "Real World Value (RWV)", "", ""]
_FP3_GAIN = ["Gain", ["double"], [INHERIT_RULE, "", "Floor", "off", INHERIT_RULE, "", "", ""]]
_FP3_UD = ["UnitDelay", ["double"], [""] * 8]
FP3_LUT_GAIN = ["Gain", ["double"], [INHERIT_RULE, "", "Floor", "off", "fixdt(1,16,14)", "", "", ""], True, ["Inherit: auto"]]
# (input type, table type, UseLastTableValue) -> the destination block's key (all Linear point-slope, Clip, ASIC)
FP3_LUT_ASIC = {
    ("fixdt(1,11,7)", "fixdt(1,10,0)", "off"): ["DataTypeConversion", ["double"], ["fixdt(0,16,8)", "", "Nearest", "off", "",
                                                "Real World Value (RWV)", "", ""], True, ["Inherit: auto"]],   # lb_22
    ("fixdt(1,9,0)", "fixdt(1,17,11)", "off"): ["DataTypeConversion", ["double"], ["fixdt(0,16,8)", "", "Zero", "off", "",
                                                "Real World Value (RWV)", "", ""], True, ["Inherit: auto"]],   # lb_24
    ("fixdt(1,14,6)", "fixdt(1,26,0)", "off"): FP3_LUT_GAIN,     # lb_33
    ("fixdt(1,18,14)", "fixdt(1,10,1)", "on"): FP3_LUT_GAIN,     # lb_34
    ("fixdt(1,13,11)", "fixdt(1,31,1)", "on"): FP3_LUT_GAIN}     # lb_35
FP3_PARAMS = {"DataTypeConversion": ("OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "ConvertRealWorld"),
              "Gain": ("Gain", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "ParamDataTypeStr"),
              "Sum": ("Inputs", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow"), "UnitDelay": (),
              "Lookup1D": ("OutDataTypeStr", "TableDataTypeStr", "InterpMethod", "ExtrapMethod", "UseLastTableValue",
                           "Table", "BreakpointsForDimension1", "RndMeth", "SaturateOnIntegerOverflow"),
              "Outport": ("OutDataTypeStr",), "Inport": ("OutDataTypeStr", "SampleTime")}


def _fp3_params(design, n):
    """None when block n carries only the parameters its key holds (or the value parameters), the rest left out or
    at the library default; else the reason."""
    b = design["blocks"][n]
    dflt = dict(CDY_NOOP_ALL, **lib_defaults(b["type"]))
    for k in sorted(b):
        if k == "type" or k in FP3_PARAMS.get(b["type"], ()):
            continue
        if k in dflt and str(b[k]).strip() == str(dflt[k]).strip():
            continue
        return "%s %s: parameter %s %r is not recorded for this shape" % (b["type"], n, k, str(b[k]).strip())
    return None


def _fp3_wires(design):
    blocks, lines = design["blocks"], design["lines"]
    src = {n: {} for n in blocks}
    for ln in lines:
        src[ln["dst"]][int(ln.get("dport", 1))] = ln["src"]
    return src, {n: [ln["dst"] for ln in lines if ln["src"] == n] for n in blocks}


def _fp3_untyped_out(design, n):
    b = design["blocks"].get(n) or {}
    return b.get("type") == "Outport" and str(b.get("OutDataTypeStr", "Inherit: auto")).strip() == "Inherit: auto"


def _fp3_dtc(design, n, kmap, asic):
    """Class 1. (blocks answered, None) when the fixed-point -> double conversion n is one of the two recorded shapes,
    (None, reason) when it is not, None when n is no such conversion (its key is not the recorded one)."""
    kk = kmap[n]
    if kk[:3] not in (["DataTypeConversion", [t_], ["double"] + _FP3_DTC_R] for t_ in FP3_TYPES):
        return None
    blocks = design["blocks"]
    src, dests = _fp3_wires(design)
    rec = "recorded: straight from an Inport into one untyped Outport, or into a " \
          "default Gain and a conversion back to the input's type (Nearest, saturation off) before one untyped Outport"
    if blocks[src[n].get(1)]["type"] != "Inport":
        return None, "a fixed-point to double conversion fed by a %s; %s" % (blocks[src[n][1]]["type"], rec)
    ds = dests[n]
    if len(ds) == 1 and _fp3_untyped_out(design, ds[0]):
        got = [n, ds[0]]
    else:
        if len(ds) != 1 or blocks[ds[0]]["type"] != "Gain":
            return None, "a fixed-point to double conversion driving %s; %s" % (
                ", ".join(sorted(blocks[d]["type"] + " " + d for d in ds)) or "nothing", rec)
        g = ds[0]
        if kmap[g] != _FP3_GAIN + [bool(asic), []]:
            return None, "the Gain %s after the conversion is not at its defaults with a double output; %s" % (g, rec)
        cs = dests[g]
        if len(cs) != 1 or kmap[cs[0]] != ["DataTypeConversion", ["double"], [kk[1][0], "", "Nearest", "off", "",
                                           "Real World Value (RWV)", "", ""], bool(asic), ["Inherit: auto"]]:
            return None, "the Gain %s after the conversion does not drive one conversion back to %s (Nearest, " \
                         "saturation off); %s" % (g, kk[1][0], rec)
        ys = dests[cs[0]]
        if len(ys) != 1 or not _fp3_untyped_out(design, ys[0]):
            return None, "the conversion back %s does not drive one untyped Outport; %s" % (cs[0], rec)
        got = [n, g, cs[0], ys[0]]
    for m in got:
        why = _fp3_params(design, m)
        if why:
            return None, why
    return got, None


def _fp3_sum_loop(design, n, types):
    """Class 2. None when the Sum n is the recorded loop (key-path recordings, sum_double): typed double,
    '++', port 1 a fixed-point Inport of FP3_TYPES, port 2 a default Unit Delay of the Sum's own output, the Sum
    driving that Unit Delay and one untyped Outport; else the reason."""
    blocks = design["blocks"]
    src, dests = _fp3_wires(design)
    b = blocks[n]
    if str(b.get("OutDataTypeStr", "")).strip() != "double" or _norm("Sum", "Inputs", b.get("Inputs", "++")) != "++":
        return "the Sum is recorded typed double with Inputs '++'"
    if str(b.get("RndMeth", "Floor")).strip() != "Floor" or str(b.get("SaturateOnIntegerOverflow", "off")).strip() != "off":
        return "the Sum is recorded with RndMeth Floor and saturation off"
    x, d = src[n].get(1), src[n].get(2)
    if blocks[x]["type"] != "Inport" or not isinstance(types.get(x), tuple) or tname(types[x]) not in FP3_TYPES:
        return "port 1 is recorded as an Inport of %s (here %s %s)" % (
            " / ".join(FP3_TYPES), blocks[x]["type"], tname(types[x]) if x in types else "")
    if blocks[d]["type"] != "UnitDelay" or src[d].get(1) != n or dests[d] != [n]:
        return "port 2 is recorded as a Unit Delay of the Sum's own output, feeding only the Sum"
    outs = [y for y in dests[n] if y != d]
    if len(outs) != 1 or not _fp3_untyped_out(design, outs[0]):
        return "the Sum is recorded driving the Unit Delay and one untyped Outport"
    for m in (n, d, outs[0]):
        why = _fp3_params(design, m)
        if why:
            return why
    return None


def _fp3_lut_asic(design, n, kmap):
    """Class 3. (blocks answered, None) / (None, reason) for a back-propagated double 1-D Lookup n on ASIC / FPGA
    with a fixed-point input and table; None when n is not that form."""
    kk = kmap[n]
    if not (kk[0] == "Lookup1D" and kk[3] is True and len(kk) == 6 and kk[2][0] == BACKPROP and
            str(kk[1][0]).startswith("fixdt(") and str(kk[5][3]).startswith("fixdt(")):
        return None
    rec = "on ASIC / FPGA the back-propagated double 1-D Lookup is recorded on five tuples only (input " \
          "type, table type, UseLastTableValue, destination)"
    want = FP3_LUT_ASIC.get((kk[1][0], kk[5][3], str(kk[5][2] or "off")))
    std = ["Lookup1D", kk[1], [BACKPROP, "", "Simplest", "off", "", "", "", ""], True, [],
           ["Linear point-slope", "Clip", kk[5][2], kk[5][3], "Simplest", "off", ""]]
    if want is None or kk != std:
        return None, "input %s, table %s, UseLastTableValue %s, %s / %s; %s" % (
            kk[1][0], kk[5][3], kk[5][2] or "off", kk[5][0], kk[5][1], rec)
    src, dests = _fp3_wires(design)
    if design["blocks"][src[n].get(1)]["type"] != "Inport":
        return None, "the Lookup is recorded fed by an Inport; " + rec
    ds = dests[n]
    if len(ds) != 1 or kmap.get(ds[0]) != want:
        return None, "this Lookup tuple is recorded driving one %s (%s); %s" % (
            want[0], "parameter type fixdt(1,16,14), internal-rule output" if want[0] == "Gain" else
            "to %s, RndMeth %s, saturation off" % (want[2][0], want[2][2]), rec)
    ys = dests[ds[0]]
    if len(ys) != 1 or not _fp3_untyped_out(design, ys[0]):
        return None, "the %s after the Lookup is recorded driving one untyped Outport; %s" % (want[0], rec)
    got = [n, ds[0], ys[0]]
    for m in got:
        why = _fp3_params(design, m)
        if why:
            return None, why
    return got, None


def _fp3_blocks(design, keys, asic, types):
    """(the blocks FP3 answers, {block: reason} for the FP3 forms outside their recorded tuples)."""
    kmap = {n: json.loads(k) for n, k in keys}
    ok, bad = set(), {}
    for n, kk in kmap.items():
        r = _fp3_dtc(design, n, kmap, asic)
        if r is None and asic:
            r = _fp3_lut_asic(design, n, kmap)
        if r is None and kk[0] == "Sum" and kk[2][0] == "double" and len(kk[1]) == 2 and kk[1][1] == "double" and \
                str(kk[1][0]).startswith("fixdt(") and design["blocks"].get(
                    {int(l_.get("dport", 1)): l_["src"] for l_ in design["lines"] if l_["dst"] == n}.get(2), {}).get(
                        "type") == "UnitDelay":
            why = _fp3_sum_loop(design, n, types)
            d_ = [l_["src"] for l_ in design["lines"] if l_["dst"] == n and int(l_.get("dport", 1)) == 2]
            r = (None, why) if why else ([n] + d_ + [l_["dst"] for l_ in design["lines"] if l_["src"] == n and
                                                    _fp3_untyped_out(design, l_["dst"])], None)
        if r is None:
            continue
        if r[0] is None:
            bad[n] = "%s %s: %s" % (design["blocks"][n]["type"], n, r[1]) if not r[1].startswith(
                design["blocks"][n]["type"] + " ") else r[1]
        else:
            ok |= set(r[0])
    return ok, bad


# ---- GDO: a Gain with a fixed-point input and OutDataTypeStr 'double' (recordings: R2026b, 24 models with IEEE bit
# patterns, and 6 key-path models). All 30 recorded parameter types and stored
# bits (dut_rtp) are the fixed-point path's internal-rule parameter type of the INPUT's word length and signedness
# (ref/fxcore.gain_param_fl: best precision -- a positive gain takes the largest fraction whose nearest-rounded value
# fits, a negative gain must fit before rounding; ref/fxcore._quant_param: nearest, ties toward +inf); the output is
# double(u) * double(Kq), one IEEE multiplication (28 running models, every step bit for bit; the 32-bit input's
# products are inexact on 234 .. 244 of 256 steps). A negative gain on an unsigned input has no such type: Simulink
# stops (fxpParameterOverflow, gd11 / gd23).
# Span: the wiring is the recorded one (Inport -> Gain -> one untyped Outport, everything else at the library
# default). Hardware was recorded as a 2 x 2 cross with the input type (four types at K = 1.7) and with the gain
# (sfix16_En8: -1.7 / 3 / 1.7), equal throughout, so it is open. The gain is free inside a recorded class -- its sign
# and its binade (word - sign bit - 1 - parameter fraction: 0 for a gain in [1, 2), 1 for [2, 4), -10 for 0.001, 16
# for 100001) -- per input type, as recorded for that type; other (type, class) pairs are refused.
GDO_SPAN = {"fixdt(1,16,8)": {(1, 0), (1, 1), (1, -10), (1, 16), (-1, 0)},   # gd01..gd10, gd21 / gd22, kpE s16En8
            "fixdt(0,8,4)": {(1, 0), (1, 1), (1, -10)},                      # gd12..gd15, kpE u8En4
            "fixdt(1,32,16)": {(1, 0), (1, -10), (-1, 0)},                   # gd16..gd18, gd24
            "fixdt(1,8,0)": {(1, 0), (1, 1)},                                # gd19 / gd20 (int8)
            "fixdt(1,12,4)": {(1, 0)}}                                       # kpE s12En4
GDO_OVERFLOW_TYPES = ("fixdt(0,8,4)",)   # gd11 / gd23: where Simulink's stop is recorded
_GDO_REC = "recorded: an Inport of %s straight into " \
           "the Gain (OutDataTypeStr double, the internal-rule parameter type, everything else at the library " \
           "default) and one untyped Outport" % " / ".join(sorted(GDO_SPAN))


class _GdoNoType(FloatError):
    """The internal rule has no parameter type for this gain (0, or negative on an unsigned input)."""


def gdo_param(K, t, where="design"):
    """((s, w, f), stored integer): the run-time parameter of a Gain with input type t and a double output."""
    import fxgraph_lib as _G
    s, w = t[0], t[1]
    if K != K or K in (float("inf"), float("-inf")):
        raise FloatError("BAD_PARAM", where + ".Gain", "the gain must be finite")
    try:
        _G.fc.gain_off_the_carry(K, s, w)   # (1.99999 on fixdt(1,16,8) too, though one recording has it, fp_0128 of a test one is no rule for the others)
    except _G.fc.ParamUnrecorded as e:
        raise FloatError("UNSUPPORTED", where + ".Gain", str(e)) from None
    f = _G.fc.gain_param_fl(K, s, w, _HW["asic"])
    if f == _G.fc._BEST_PREC_FL_UNREPRESENTABLE:
        raise _GdoNoType("UNSUPPORTED", where + ".Gain", "a Gain of 0 with a fixed-point input and a double output is "
                         "not recorded" if K == 0 else "a negative Gain on an unsigned input with a double output is "
                         "recorded only where Simulink stops (fxpParameterOverflow: input %s, ParameterOverflowMsg "
                         "'error', the recorded wiring); %s" % (" / ".join(GDO_OVERFLOW_TYPES), _GDO_REC))
    return (s, w, f), _G.fc._quant_param(K, s, w, f)


def _gdo_shape(design, n, types):
    """None when the Gain n is wired and parametrised as recorded (the input type and the gain aside); else why not."""
    blocks = design["blocks"]
    src, dests = _fp3_wires(design)
    b = blocks[n]
    x = src[n].get(1)
    if x is None or blocks[x]["type"] != "Inport":
        return "the Gain is fed by %s; %s" % ("a " + blocks[x]["type"] if x is not None else "nothing", _GDO_REC)
    if len(dests[x]) != 1:
        return "the Inport %s also feeds other blocks; %s" % (x, _GDO_REC)
    if str(blocks[x].get("SampleTime", "-1")).strip() not in ("-1", "1"):
        return "the Inport %s has sample time %s (recorded: 1); %s" % (x, str(blocks[x]["SampleTime"]).strip(), _GDO_REC)
    if len(dests[n]) != 1 or not _fp3_untyped_out(design, dests[n][0]):
        return "the Gain drives %s; %s" % (", ".join(sorted(blocks[d]["type"] + " " + d for d in dests[n])) or
                                           "nothing", _GDO_REC)
    if str(b.get("RndMeth", "Floor")).strip() != "Floor" or str(b.get("SaturateOnIntegerOverflow", "off")).strip() != "off":
        return "RndMeth %s, saturation %s; recorded with RndMeth Floor and saturation off" % (
            str(b.get("RndMeth", "Floor")).strip(), str(b.get("SaturateOnIntegerOverflow", "off")).strip())
    if str(b.get("Multiplication", "Element-wise(K.*u)")).strip() != "Element-wise(K.*u)":
        return "Multiplication %s is not recorded for this shape" % str(b["Multiplication"]).strip()
    for m in (n, dests[n][0]):
        why = _fp3_params(design, m)
        if why:
            return why
    for k in sorted(blocks[x]):
        if k not in ("type", "SampleTime", "OutDataTypeStr"):
            return "Inport %s: parameter %s is not recorded for this shape" % (x, k)
    return None


def _gdo_form(b, t):
    return b.get("type") == "Gain" and isinstance(t, tuple) and str(b.get("OutDataTypeStr", "")).strip() == DOUBLE and \
        str(b.get("ParamDataTypeStr", INHERIT_RULE)).strip() == INHERIT_RULE


def _gdo_blocks(design, keys, types):
    """(the blocks GDO answers, {block: reason} for the form outside its recorded span)."""
    blocks = design["blocks"]
    ok, bad = set(), {}
    src, dests = _fp3_wires(design)
    for n, _k in keys:
        if n not in blocks:
            continue   # a block of the lowered design (design_keys: the Prelookup's fraction output)
        b = blocks[n]
        x = src[n].get(1)
        if not _gdo_form(b, types.get(x)):
            continue
        t = types[x]
        why = None
        if tname(t) not in GDO_SPAN:
            why = "input type %s; %s" % (tname(t), _GDO_REC)
        why = why or _gdo_shape(design, n, types)
        if why is None:
            K = _const_value(b.get("Gain", "1"))
            pt, _n = gdo_param(K, t, "design.blocks." + n)
            cls = (1 if K > 0 else -1, t[1] - t[0] - 1 - pt[2])
            if cls not in GDO_SPAN[tname(t)]:
                why = "a %s gain of binade %d (parameter type %s) is not recorded for the input type %s; recorded " \
                      "there: %s (the binade is 0 for a gain in [1, 2), 1 for [2, 4), -10 for 0.001, 16 for 100001; " \
                      "as recorded)" % (
                          "positive" if K > 0 else "negative", cls[1], tname(pt), tname(t), ", ".join(
                              "%s binade %d" % ("positive" if s_ > 0 else "negative", e_)
                              for s_, e_ in sorted(GDO_SPAN[tname(t)], key=lambda c_: (-c_[0], c_[1]))))
        if why is None:
            ok |= {n, dests[n][0]}
        else:
            bad[n] = why if why.startswith("Gain ") else "Gain %s: a fixed-point input with a double output: %s" % (n, why)
    return ok, bad


def _gdo_stop(design, inputs, e):
    """A gain the internal rule has no parameter type for (_GdoNoType e, from the type pass). On the recorded shape --
    a negative gain, an unsigned Inport of GDO_OVERFLOW_TYPES, the recorded wiring, ParameterOverflowMsg 'error' --
    Simulink stops with fxpParameterOverflow (recorded): raised as a compile error.
    Otherwise the refusal (where, reason)."""
    blocks = design["blocks"]
    n = next((m for m in blocks if e.where == "design.blocks.%s.Gain" % m), None)
    if n is None:
        return (e.where, e.message, "UNSUPPORTED")
    b = blocks[n]
    src, _dests = _fp3_wires(design)
    x = src[n].get(1)
    types = {k: t for k, (t, _v) in inputs.items()}
    K = _const_value(b.get("Gain", "1"))
    if K < 0 and x in types and isinstance(types[x], tuple) and tname(types[x]) in GDO_OVERFLOW_TYPES and \
            _gdo_form(b, types[x]) and _gdo_shape(design, n, types) is None:
        if _HW.get("overflow", "error") != "error":
            return (e.where, "Gain %s: a negative gain on the unsigned input %s with a double output is recorded only "
                    "under ParameterOverflowMsg 'error' (Simulink stops there, fxpParameterOverflow); what it "
                    "computes under %r is not recorded" % (n, tname(types[x]), _HW.get("overflow", "error")), "UNSUPPORTED")
        import fxgraph_lib as _G
        raise FloatError("PORT_TYPE_INVALID", e.where, "Gain %s: Gain %s does not fit the parameter type of the "
                           "internal rule, which is unsigned like the input %s (Simulink stops with "
                           "fxpParameterOverflow under its default diagnostics: the value would saturate to 0); "
                           "write a non-negative gain or use a signed input"
                           % (n, _G._fmt_num(K), tname(types[x])))
    return (e.where, "Gain %s: %s" % (n, e.message), "UNSUPPORTED")


# recordings of double Constants beside trigonometry blocks and key-path recordings
# kpE_{s12En4,u8En4,s16En8}_const_default_sum_asic (ASIC/FPGA, every step equal): a Constant left at its library type
# (its literal's double, as on the host) and the untyped Outport of a double signal; the blocks between them are the
# mixed-double rule (_mixed_double_key, host and ASIC) or the double Delay. Only these exact keys on ASIC
CONSTDBL_ASIC_KEYS = {json.dumps(k_) for k_ in (
    ["Constant", [], ["Inherit: Inherit from 'Constant value'", "", "", "", "", "", "", ""], True, []],
    ["Outport", ["double"], ["Inherit: auto", "", "", "", "", "", "", ""], True, []],
    ["Delay", ["double"], ["", "", "", "", "", "", "", ""], True, ["Inherit: auto"]])}


# recordings of a library-default Constant into fixed-point blocks (R2026b, 15 models, 64 steps): a Constant left at its library type (double) into common fixed-point blocks. Every recorded step is
# the float path's existing rule -- the fixed-point operand enters as its exact double, the block computes in double,
# one cast (RndMeth, saturation) into the explicit output type (_arith); a Switch compares its double control with
# the threshold in double and passes the fixed-point data port unchanged; Saturation clamps in double; the double
# Lookup is the float_basic_native point-slope rule. No axis was recorded as a 2 x 2 cross (OPENINGS v2), so each key
# is locked to its tuple: {exact key: (wiring, guard)}. wiring: how the double operand reaches the block, as recorded
# ("const": straight from a library-default Constant of sample time inf; "sum_const": from a Sum of one fixed-point
# Inport and such a Constant). guard: the span of the double result before its cast (_cdx_guard): "wrap1" wrapping
# recorded (sat off, results up to 77 LSB past the range) -- answered within one period of the type; "nowrap" no
# overflow recorded (refused when the cast would wrap); "sat" saturation on (saturating recorded); None no cast.
_CDX_O = ["Inherit: auto"]
CONSTDBL_FIXED_KEYS = {json.dumps(k_): v_ for k_, v_ in (
    (["Sum", ["fixdt(1,16,8)", "double"], ["fixdt(1,16,8)", "++", "Floor", "off", "", "", "", ""], False, _CDX_O],
     ("const", "wrap1")),   # cdx01
    (["Sum", ["fixdt(1,16,8)", "double"], ["fixdt(1,16,8)", "+-", "Floor", "off", "", "", "", ""], False, _CDX_O],
     ("const", "wrap1")),   # cdx02
    (["Sum", ["fixdt(1,16,8)", "double"], ["fixdt(1,16,8)", "++", "Floor", "on", "", "", "", ""], False, _CDX_O],
     ("const", "sat")),     # cdx03
    (["Sum", ["fixdt(1,16,8)", "double"], ["fixdt(1,16,8)", "++", "Nearest", "off", "", "", "", ""], False, _CDX_O],
     ("const", "wrap1")),   # cdx04 (a tie at every step: Nearest rounds it up)
    (["Sum", ["fixdt(1,16,0)", "double"], ["fixdt(1,16,0)", "++", "Floor", "on", "", "", "", ""], True, _CDX_O],
     ("const", "sat")),     # cdx05 (ASIC / FPGA)
    (["Outport", ["fixdt(1,16,0)"], ["Inherit: auto", "", "", "", "", "", "", ""], True, []],
     ("outport", None)),    # cdx05's Outport
    (["Product", ["fixdt(1,16,8)", "double"], ["fixdt(1,16,8)", "**", "Floor", "off", "", "", "", ""], False, _CDX_O],
     ("const", "nowrap")),  # cdx06
    (["Product", ["fixdt(1,16,8)", "double"], ["fixdt(1,16,8)", "**", "Nearest", "on", "", "", "", ""], False, _CDX_O],
     ("const", "sat")),     # cdx07
    (["Gain", ["double"], [INHERIT_RULE, "", "Floor", "off", INHERIT_RULE, "", "", ""], False, []],
     ("const", None)),      # cdx09 (into a Sum with a fixed-point Inport)
    (["Switch", ["fixdt(1,16,8)", "double", "fixdt(1,16,8)"], [INHERIT_RULE, "", "Floor", "off", "", "", "u2 >= Threshold",
                                                              ""], False, _CDX_O], ("sum_const", None)),   # cdx10
    (["Switch", ["fixdt(1,16,8)", "double", "fixdt(1,16,8)"], [INHERIT_RULE, "", "Floor", "off", "", "", "u2 > Threshold",
                                                              ""], True, _CDX_O], ("sum_const", None)),    # cdx11
    (["Saturation", ["double"], ["Inherit: Same as input", "", "Floor", "", "", "", "", ""], False, _CDX_O],
     ("sum_const", None)),  # cdx12
    (["Lookup1D", ["double"], ["Inherit: Same as first input", "", "Simplest", "off", "", "", "", ""], False, [],
      ["Linear point-slope", "Linear", "off", "Inherit: Same as output", "Simplest", "off", ""]],
     ("sum_const", None)))}   # cdx13 (into a Sum with a fixed-point Inport)
CONST_DEFAULT_TYPES = ("Inherit: Inherit from 'Constant value'",)


def _is_default_double_const(b):
    """A Constant left at its library type whose value is one numeric literal: it compiles to double."""
    if not isinstance(b, dict) or b.get("type") != "Constant" or \
            str(b.get("OutDataTypeStr", CONST_DEFAULT_TYPES[0])).strip() not in CONST_DEFAULT_TYPES:
        return False
    try:
        _const_value(b.get("Value", "1"))
    except FloatError:
        return False
    return True



# recordings: a library-default Constant (double) whose only destination is a Data Type
# Conversion to fixdt(1,16,8) (RWV, host), the conversion feeding fixed-point blocks. Every step equals the double
# literal converted once by the conversion's RndMeth / saturation (1.3 Floor: 332; 200 Nearest saturated: 32767) and
# the fixed-point blocks after it simulated as usual. RndMeth x saturation was recorded as two tuples, not a cross
# (OPENINGS v2): {(RndMeth, SaturateOnIntegerOverflow)}; with saturation off only a value inside the type (no wrapping
# recorded). Answered by folding: the pair becomes a Constant of the conversion's type holding the converted value
# exactly (the conversion then an identity), simulated by the fixed-point engine; the answer reports the Constant as
# double with its double value (fxgraph _fold_patch).
CDX_DTC = {"types": ("fixdt(1,16,8)",), "tuples": (("Floor", "off"), ("Nearest", "on")),
           "ConvertRealWorld": ("Real World Value (RWV)",)}


def _exact_decimal(q, f):
    """The exact decimal text of q * 2^-f (f >= 0)."""
    neg, q = q < 0, abs(q)
    if f <= 0:
        return ("-" if neg and q else "") + str(q << -f)
    d = str(q * 5 ** f).rjust(f + 1, "0")
    t = (d[:-f] + "." + d[-f:]).rstrip("0").rstrip(".")
    return ("-" if neg and q else "") + t


def fold_const_dtc(req, design, asic):
    """(lowered design, {Constant: double value}) when every library-default double Constant of the design feeds only
    Data Type Conversions on the recorded tuples (CDX_DTC) and nothing else in the design is floating point; (None,
    reason) when such a Constant feeds a conversion outside them; (None, None) when the shape does not apply."""
    blocks, lines = design.get("blocks") or {}, design.get("lines") or []
    dcs = [n for n, b in blocks.items() if _is_default_double_const(b)]
    if not dcs or not all(isinstance(ln, dict) for ln in lines):
        return None, None
    new_b, vals = dict(blocks), {}
    for n in dcs:
        dsts = [ln.get("dst") for ln in lines if ln.get("src") == n]
        if not dsts or any((blocks.get(d) or {}).get("type") != "DataTypeConversion" for d in dsts):
            return None, None
        b = blocks[n]
        v = _const_value(b.get("Value", "1"))
        for d in dsts:
            c = dict(lib_defaults("DataTypeConversion"), **blocks[d])
            ot, rnd = str(c.get("OutDataTypeStr", "")).strip(), str(c.get("RndMeth", "")).strip()
            sat = str(c.get("SaturateOnIntegerOverflow", "")).strip()
            why = None
            if ot not in CDX_DTC["types"]:
                why = "OutDataTypeStr %s (recorded: %s)" % (ot, ", ".join(CDX_DTC["types"]))
            elif (rnd, sat) not in CDX_DTC["tuples"]:
                why = "RndMeth %s with saturation %s (recorded: %s)" % (rnd, sat, ", ".join(
                    "%s / %s" % t_ for t_ in CDX_DTC["tuples"]))
            elif str(c.get("ConvertRealWorld", "")).strip() not in CDX_DTC["ConvertRealWorld"]:
                why = "ConvertRealWorld %s (recorded: Real World Value (RWV))" % c.get("ConvertRealWorld")
            elif asic:
                why = "ASIC / FPGA hardware (recorded on the host only)"
            elif str(b.get("SampleTime", "inf")).strip() != "inf":
                why = "the Constant's sample time %s (recorded: inf)" % b.get("SampleTime")
            elif not math.isfinite(v):
                why = "a non-finite value %r" % v
            if why is None:
                t_ = parse_type(ot)
                q = float_to_fixed(v, t_, rnd, sat == "on")
                if sat != "on" and float_to_fixed(v, t_, rnd, True) != q:
                    why = "a value that wraps in %s with saturation off (not recorded)" % tname(t_)
            if why:
                return None, ("the Data Type Conversion %s of the double Constant %s is answered only on the recorded "
                              "conversions; here %s" % (d, n, why))
            qs = {_exact_decimal(q, t_[2])}
        if len({blocks[d]["OutDataTypeStr"].strip() + "|" + str(blocks[d].get("RndMeth")) + "|" +
                str(blocks[d].get("SaturateOnIntegerOverflow")) for d in dsts}) != 1:
            return None, ("the double Constant %s feeds conversions with different settings: not recorded" % n)
        new_b[n] = dict(b, OutDataTypeStr=str(blocks[dsts[0]]["OutDataTypeStr"]).strip(), Value=qs.pop())
        vals[n] = v
    low = dict(design, blocks=new_b)
    if looks_float(req, low):
        return None, None   # other floating-point parts: the float path's own domain decides
    return low, vals


def _cdx_wiring(n, design, wire):
    """None when the double operand of block n reaches it as recorded (wire, see
    CONSTDBL_FIXED_KEYS); else the reason it does not."""
    if wire == "outport":
        return None
    blocks, lines = design["blocks"], design["lines"]
    src = {int(ln.get("dport", 1)): ln["src"] for ln in lines if ln["dst"] == n}
    port = 2 if blocks[n]["type"] == "Switch" else None
    dbl = [src[p] for p in sorted(src) if (port is None or p == port) and
           (_is_default_double_const(blocks[src[p]]) or blocks[src[p]]["type"] == "Sum")]
    what = "%s %s: its double operand is recorded only " % (blocks[n]["type"], n)

    def const_ok(c):
        return _is_default_double_const(blocks[c]) and str(blocks[c].get("SampleTime", "inf")).strip() == "inf" and \
            math.isfinite(_const_value(blocks[c].get("Value", "1")))
    if wire == "const":
        if len(dbl) == 1 and const_ok(dbl[0]):
            return None
        return what + "straight from a Constant left at its library type (sample time inf, a finite value)"
    if len(dbl) == 1 and blocks[dbl[0]]["type"] == "Sum":
        ss = [ln["src"] for ln in lines if ln["dst"] == dbl[0]]
        if len(ss) == 2 and sum(blocks[x]["type"] == "Inport" for x in ss) == 1 and sum(const_ok(x) for x in ss) == 1:
            return None
    return what + "from a Sum of one fixed-point Inport and a Constant left at its library type (sample time inf)"


def _cdx_guard(acc, to, sat, guard):
    """The recorded span of a CONSTDBL_FIXED_KEYS Sum / Product result before its cast into to (see there)."""
    s_, w_, f_ = to
    if not math.isfinite(acc):
        raise FloatError("UNSUPPORTED", None, "a non-finite double result (%r) into %s is not recorded for this shape"
                         % (acc, tname(to)))
    if sat or guard == "sat":
        return
    lo, hi = (-(2.0 ** (w_ - 1 - f_)), 2.0 ** (w_ - 1 - f_)) if s_ else (0.0, 2.0 ** (w_ - f_))
    period = 2.0 ** (w_ - f_)
    if guard == "nowrap" and not lo <= acc < hi:
        raise FloatError("UNSUPPORTED", None, "the double result %r overflows %s with saturation off: wrapping is not "
                         "recorded for this shape (turn saturation on, or keep the result in range)" % (acc, tname(to)))
    if guard == "wrap1" and not lo - period <= acc < hi + period:
        raise FloatError("UNSUPPORTED", None, "the double result %r is more than one period outside %s: wrapping "
                         "is recorded only just past the range" % (acc, tname(to)))


# recordings of controlled crosses (R2026b, 37 models, 64 steps, every step equal): a Constant left at its library type (double) straight into a fixed-point Sum / Product /
# MinMax / Switch data port with an explicit fixed-point output, and into a Saturation after a Sum of such a Constant --
# recorded as controlled 2 x 2 crosses with the fixed-point blocks' corners above.
# Rule (every step): the fixed-point operand as its exact double, the block in double, one cast (RndMeth, saturation)
# into the explicit output; Switch / Saturation in double. OPENINGS v2: a design is answered here only when
# every pair of its axis values occurs together in a design of a recorded controlled cross (engine/constdbl_cross.json:
# four designs differing only in two axes, saturation never the second one). The axes:
CDY_AXES = {"G4": ("B", "T", "O", "R", "S", "P", "K", "H"), "SAT": ("T", "O", "R", "P", "K", "H")}
# (the Relational Operator recordings cdw32..37 are the fixed-point engine's: it answered all six equal before this
# batch and still does, so the float path does not take that block)
# the structure every recorded block shares unless the cross varies it (the request's common default): 'std' in the
# P axis, so that the block axis B crosses the others; another structure keys as itself (and is refused unrecorded)
CDY_STD = {"Sum": "++", "Product": "**", "MinMax": "max|2", "Switch": "u2 >= Threshold|0|control fixdt(1,16,0)"}
CDY_TEXT = {"B": "block", "T": "fixed-point operand type", "O": "output type", "R": "RndMeth", "S": "saturation",
            "P": "structure", "K": "constant value class", "H": "hardware"}
# the parameters that select nothing, at the values recorded (a design may leave them out)
CDY_NOOP = {"Sum": {"AccumDataTypeStr": INHERIT_RULE}, "Product": {"Multiplication": "Element-wise(.*)"},
            "MinMax": {}, "Switch": {"InputSameDT": "off", "ZeroCross": "on"},
            "Saturation": {"ZeroCross": "on"}}
CDY_NOOP_ALL = {"SampleTime": "-1", "OutMin": "[]", "OutMax": "[]", "LockScale": "off"}
_CDY = None


def _cdy_table():
    global _CDY
    if _CDY is None:
        import os
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "constdbl_cross.json")
        _CDY = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {"regions": {}}
    return _CDY


def cdy_const_class(text):
    """(class, value, fraction bits) of a Constant's literal: 'integer', 'exact fraction' (a binary fraction, exact in
    double) or 'non-representable' (the double only approximates the literal)."""
    import fxnum
    from fractions import Fraction
    c = fxnum.canonical(str(text), "scalar")
    if isinstance(c, fxnum.NumError):
        raise FloatError(c.code, None, c.message)
    v = float(str(c))
    exact = Fraction(str(c)) == Fraction(v) if math.isfinite(v) else False
    fb = 0
    if exact:
        q = Fraction(v)
        while q.denominator > 1:
            q, fb = q * 2, fb + 1
    return ("integer" if exact and fb == 0 else "exact fraction" if exact else "non-representable"), v, fb


def _cdy_params(bt, b, axis_params):
    """None when every parameter of b outside axis_params is a recorded no-op value; else the reason."""
    ok = dict(CDY_NOOP_ALL, **CDY_NOOP.get(bt, {}))
    for k in sorted(b):
        if k in ("type",) or k in axis_params:
            continue
        v = str(b[k]).strip()
        if k in ok and v == ok[k]:
            continue
        return "parameter %s %r is not recorded for this shape%s" % (k, v, (" (recorded: %s)" % ok[k]) if k in ok else "")
    return None


def _cdy_shape(n, design, asic):
    """(region, axes, None) when block n has a constdbl_cross_native shape, (region, None, reason) when it is that
    shape but its wiring / parameters differ from every recording, None when the shape does not apply. axes["K"] is
    the constant's class; axes["_k"] = (literal, value, fraction bits)."""
    blocks, lines = design["blocks"], design["lines"]
    types = _HW.get("key_types") or {}
    b0 = blocks.get(n)
    if not isinstance(b0, dict):
        return None   # a block made by lowering (e.g. a Prelookup's hidden fraction output): not this shape
    bt = b0.get("type")
    if bt not in ("Sum", "Product", "MinMax", "Switch", "Saturation"):
        return None
    b = dict(lib_defaults(bt), **b0)
    src = {int(ln.get("dport", 1)): ln["src"] for ln in lines if ln["dst"] == n}
    outs = [ln["dst"] for ln in lines if ln["src"] == n]

    def dconst(c):
        return c in blocks and _is_default_double_const(blocks[c])

    def fixed_in(c):
        return c in blocks and blocks[c].get("type") == "Inport" and isinstance(types.get(c), tuple)

    def out_why(blk):
        if len(outs) == 1 and blocks[outs[0]].get("type") == "Outport" and \
                str(blocks[outs[0]].get("OutDataTypeStr", "Inherit: auto")).strip() == "Inherit: auto":
            return None
        return "%s %s feeds %s; recorded: only an untyped Outport" % (blocks[blk]["type"], blk, ", ".join(
            "%s %s" % (blocks[d].get("type"), d) for d in outs) or "nothing")

    def const_axes(c):
        kb = blocks[c]
        if str(kb.get("SampleTime", "inf")).strip() != "inf":
            return None, "the Constant %s has sample time %s (recorded: sample time inf)" % (c, kb.get("SampleTime"))
        cls, v, fb = cdy_const_class(kb.get("Value", "1"))
        if not math.isfinite(v):
            return None, "the Constant %s is not finite" % c
        return (cls, (str(kb.get("Value", "1")).strip(), v, fb)), None
    H = "ASIC" if asic else "host"
    if bt in ("Sum", "Product", "MinMax", "Switch"):
        to = parse_type(str(b.get("OutDataTypeStr", INHERIT_RULE)).strip())
        if not isinstance(to, tuple):
            return None
        ports = sorted(src)
        if bt == "Switch":
            if ports != [1, 2, 3] or not any(dconst(src[p]) for p in (1, 3)):
                return None
            k_, c_, x_ = src[1], src[2], src[3]
            if not (dconst(k_) and fixed_in(x_) and fixed_in(c_)):
                return "G4", None, ("Switch %s: recorded only with the double Constant on data port 1, a fixed-point "
                                    "Inport on the control port 2 and one on data port 3" % n)
            P = "%s|%s|control %s" % (str(b.get("Criteria")).strip(), str(b.get("Threshold")).strip(),
                                      tname(types[c_]))
            axp = ("OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "Criteria", "Threshold")
        else:
            if ports != [1, 2] or not any(dconst(src[p]) for p in ports):
                return None
            x_, k_ = src[1], src[2]
            if not (fixed_in(x_) and dconst(k_)):
                return "G4", None, ("%s %s: recorded only with a fixed-point Inport on port 1 and the double Constant "
                                    "on port 2" % (bt, n))
            ops = str(b.get("Inputs")).replace("|", "").strip()
            if bt in ("Sum", "Product") and ops.isdigit():
                ops = ("+" if bt == "Sum" else "*") * int(ops)
            P = ops if bt != "MinMax" else "%s|%s" % (str(b.get("Function")).strip(), ops)
            axp = ("OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "Inputs", "Function")
        why = _cdy_params(bt, b, axp) or out_why(n)
        ka, kw = const_axes(k_)
        why = why or kw
        if why:
            return "G4", None, "%s %s: %s" % (bt, n, why) if not why.startswith(bt) else why
        return "G4", {"B": bt, "T": tname(types[x_]), "O": tname(to), "R": str(b.get("RndMeth")).strip(),
                      "S": str(b.get("SaturateOnIntegerOverflow")).strip(), "P": "std" if CDY_STD[bt] == P else P, "K": ka[0], "H": H,
                      "_k": ka[1]}, None
    if bt == "Saturation":
        s_ = src.get(1)
        if sorted(src) != [1] or s_ not in blocks or blocks[s_].get("type") != "Sum" or types.get(s_) != DOUBLE:
            return None
        ot = str(b.get("OutDataTypeStr", "Inherit: Same as input")).strip()
        to = parse_type(ot) if ot != "Inherit: Same as input" else ot
        if not (isinstance(to, tuple) or to == "Inherit: Same as input"):
            return None
        sb = dict(lib_defaults("Sum"), **blocks[s_])
        ss = {int(ln.get("dport", 1)): ln["src"] for ln in lines if ln["dst"] == s_}
        if sorted(ss) != [1, 2] or not (fixed_in(ss[1]) and dconst(ss[2])):
            return "SAT", None, ("Saturation %s: recorded only after a Sum of a fixed-point Inport (port 1) and a "
                                 "double Constant (port 2)" % n)
        so = [ln["dst"] for ln in lines if ln["src"] == s_]
        why = _cdy_params("Sum", sb, ("OutDataTypeStr", "Inputs", "RndMeth", "SaturateOnIntegerOverflow"))
        why = ("the Sum %s: %s" % (s_, why)) if why else None
        if not why and so != [n]:
            why = "the Sum %s also feeds other blocks (not recorded)" % s_
        why = why or _cdy_params(bt, b, ("OutDataTypeStr", "RndMeth", "UpperLimit", "LowerLimit")) or out_why(n)
        ka, kw = const_axes(ss[2])
        why = why or kw
        if why:
            return "SAT", None, "Saturation %s: %s" % (n, why)
        P = "Sum %s|%s|%s|%s" % (str(sb.get("Inputs")).strip(), str(sb.get("OutDataTypeStr")).strip(),
                                 str(sb.get("RndMeth")).strip(), str(sb.get("SaturateOnIntegerOverflow")).strip())
        return "SAT", {"T": tname(types[ss[1]]), "O": to if isinstance(to, str) else tname(to),
                       "R": str(b.get("RndMeth")).strip(), "P": P, "K": ka[0], "H": H, "_k": ka[1]}, None
    return None


def cdy_pairs(region, designs):
    """The axis-value pairs of the designs (each a dict of the region's axes) as JSON [X, a, Y, b] texts."""
    ax = CDY_AXES[region]
    out = set()
    for d in designs:
        for i, X in enumerate(ax):
            for Y in ax[i + 1:]:
                out.add(json.dumps([X, d[X], Y, d[Y]]))
    return out


def _cdy_covered(region, axes):
    """None when the design's axes are inside the recorded crosses (engine/constdbl_cross.json), else the reason."""
    reg = _cdy_table()["regions"].get(region)
    if not reg:
        return "this shape has no recorded controlled cross"
    lit, v, fb = axes["_k"]
    kb = reg["k"].get(axes["K"])
    if kb is None:
        return "a constant of class '%s' (%s) is not in a recorded cross (recorded: %s)" % (
            axes["K"], lit, ", ".join("%s up to %s" % (c, x[0]) for c, x in sorted(reg["k"].items())))
    if not 0 < v <= kb[0] or fb > kb[1]:
        return "the constant %s is outside its class '%s' as recorded (positive, at most %r, at most %d fraction " \
               "bits)" % (lit, axes["K"], kb[0], kb[1])
    pairs = {tuple(json.loads(p)) for p in reg["pairs"]}
    ax = CDY_AXES[region]
    for i, X in enumerate(ax):
        for Y in ax[i + 1:]:
            if (X, axes[X], Y, axes[Y]) in pairs:
                continue
            seen = sorted({p[3] for p in pairs if p[:3] == (X, axes[X], Y)})
            return "%s %s with %s %s is not recorded together in a controlled cross (recorded with %s %s: %s)" % (
                CDY_TEXT[X], axes[X], CDY_TEXT[Y], axes[Y], CDY_TEXT[X], axes[X], ", ".join(seen) or "nothing")
    return None


def dcsum_form(design, types):
    """The Sum of a recorded ASIC double-Constant design (fxreceipts.dcsum_recorded): (name, accumulator, output,
    rounding, saturation, terms), terms the (source, sign) pairs in the order they are added: the first '+' port
    first, from zero when there is none."""
    blocks = design["blocks"]
    name, = [x for x, b in blocks.items() if b["type"] == "Sum"]
    b = dict(lib_defaults("Sum"), **blocks[name])
    srcs = [ln["src"] for ln in sorted((ln for ln in design["lines"] if ln["dst"] == name),
                                       key=lambda ln: ln.get("dport", 1))]
    first = types[srcs[0]]

    def resolve(text, rule):
        text = str(text).strip()
        return rule if text == INHERIT_RULE else first if text == "Inherit: Same as first input" else parse_type(text)
    acc = resolve(b["AccumDataTypeStr"], DOUBLE)
    out = resolve(b["OutDataTypeStr"], acc)
    terms = list(zip(srcs, str(b["Inputs"]).replace("|", "").strip()))
    k = next((i for i, (_x, g) in enumerate(terms) if g == "+"), 0)
    terms = [terms[k]] + terms[:k] + terms[k + 1:]
    return name, acc, out, b["RndMeth"], str(b["SaturateOnIntegerOverflow"]) == "on", terms


def _dcsum(design, ins, n):
    """(outputs, types) of a recorded ASIC double-Constant Sum. A fixed-point accumulator
    takes every operand in its own type and wraps or saturates after each addition. 'Simplest' rounds the double
    Constant (and a double sum) toward zero, a fixed-point value toward minus infinity. The Sum's overflows (a value
    rounded beyond the accumulator or the output) are left for dcsum_report."""
    blocks = design["blocks"]
    types = {x: ins[x][0] if b["type"] == "Inport" else DOUBLE for x, b in blocks.items()}
    name, acc, out, rnd, sat, terms = dcsum_form(design, types)
    outport, = [x for x, b in blocks.items() if b["type"] == "Outport"]
    types[name] = types[outport] = out
    const = {x: _const_value(b["Value"]) for x, b in blocks.items() if b["type"] == "Constant"}
    fixed_rnd = "Floor" if rnd == "Simplest" else rnd
    hits = []

    def cast(v, t, how):
        r = float_to_fixed(v, t, how, sat)
        if r != float_to_fixed(v, (1, 128, t[2]), how, False):
            hits.append(k)
        return r
    values = []
    for k in range(n):
        total = 0.0 if acc == DOUBLE else 0
        for x, sign in terms:
            v = const[x] if x in const else to_float(ins[x][1][k], ins[x][0], DOUBLE)
            if acc != DOUBLE:
                v = cast(v, acc, rnd if x in const else fixed_rnd)
            total = total + v if sign == "+" else total - v
            if acc != DOUBLE:   # (at most 34 bits: exact in a double)
                total = cast(math.ldexp(total, -acc[2]), acc, "Floor")
        if acc != DOUBLE:
            total = math.ldexp(total, -acc[2])
        values.append(total if out == DOUBLE else cast(total, out, rnd if acc == DOUBLE else fixed_rnd))
    _HW["dcsum"] = (name, sat, hits)
    return {outport: (out, values)}, types


def dcsum_answered_before(req, design, asic=True):
    """Whether the earlier floating-point path answers this ASIC double-Constant Sum by itself (its recorded tuples).
    Its export then stays under the export's own closed domain: no package of these has been checked natively."""
    hw = req.get("hw") if isinstance(req.get("hw"), dict) else {}
    try:
        folded = elementwise_design(req, design)
        return in_domain(folded, _float_inputs(req, folded), asic, str(hw.get("ParameterOverflowMsg", "error")).strip(),
                         _IntegratorClock(hw.get("FixedStep", "auto")))[0]
    except (FloatError, KeyError, TypeError, ValueError):
        return False


def dcsum_refused_before(req, design, asic):
    """Whether the earlier floating-point path refuses this double-Constant Sum, and as UNSUPPORTED: another code is a
    statement about the design itself and stays."""
    hw = req.get("hw") if isinstance(req.get("hw"), dict) else {}
    try:
        folded = elementwise_design(req, design)
        ok, why = in_domain(folded, _float_inputs(req, folded), asic, str(hw.get("ParameterOverflowMsg", "error")).strip(),
                            _IntegratorClock(hw.get("FixedStep", "auto")))
    except (FloatError, KeyError, TypeError, ValueError):
        return False
    return not ok and (len(why) < 3 or why[2] in ("UNSUPPORTED", None))


DCSUM_RULE_MARK = "a Sum with a double Constant and an internal-rule accumulator: "


def dcsum_by_rule(design, types, asic):
    """Whether a Sum answered by _dcsum is of the class of fxreceipts.dcsum_internal, not of the older ASIC one: the
    accumulator by the internal rule, and the host, or signs '--+', or a fraction length outside 0 .. the word."""
    name, = [x for x, b in design["blocks"].items() if b["type"] == "Sum"]
    b = dict(lib_defaults("Sum"), **design["blocks"][name])
    return str(b["AccumDataTypeStr"]).strip() == INHERIT_RULE and (
        not asic or str(b["Inputs"]).replace("|", "").strip() == "--+" or
        any(isinstance(t, tuple) and not 0 <= t[2] <= t[1] for t in types.values()))


def dcsum_report(req, fr):
    """Adds the overflow warning Simulink gives on the Sum just answered by _dcsum: one kind per design, present when
    a value left the accumulator or the output, and the
    overflow counts when the request asks for diagnostics."""
    if "dcsum" not in _HW:
        return   # answered by the earlier path
    name, sat, hits = _HW.pop("dcsum")
    import fxgraph_lib
    if dcsum_by_rule(req["design"], {x: parse_type(t) for x, t in fr["compiled_types"].items()},
                     fxgraph_lib.fc._asic(req.get("hw"))):   # the rule of this class says nothing on warnings
        fr["simulink_warnings"] = {"expected": [], "unchecked": [
            {"block": name, "why": DCSUM_RULE_MARK + "whether Simulink warns is not evaluated"}]}
        return
    if not fxgraph_lib.fc._asic(req.get("hw")):   # the host: its warnings have no record
        fr["simulink_warnings"] = {"expected": [], "unchecked": [
            {"block": name, "why": "a Sum with a double Constant and a given accumulator on the host: whether Simulink warns is not evaluated"}]}
        return
    kind = "saturation" if sat else "wrap"
    fr["simulink_warnings"] = {"expected": [{
        "block": name, "id": "SimulinkFixedPoint:util:" + ("Saturationoccurred" if sat else "Overflowoccurred"),
        "when": "run", "first_step": hits[0]}] if hits else [], "unchecked": [], "overflow_evaluated": True}
    if req.get("diagnostics") is True:
        count = {"wraps": 0 if sat else len(hits), "saturations": len(hits) if sat else 0, "divisions_by_zero": 0}
        fr["diagnostics"] = {
            "summary": {"blocks_wrapped": [] if sat or not hits else [name], "blocks_saturated": [name] if sat and hits
                        else [], "total_wraps": count["wraps"], "total_saturations": count["saturations"],
                        "blocks_divided_by_zero": [], "first_event": [hits[0], name, kind] if hits else None},
            "definition": "an event = a value leaving the accumulator or output type of the Sum at that step; the Sum "
                          "can count several per step",
            "blocks": {name: dict(count, first_wrap_step=None if sat or not hits else hits[0],
                                  first_saturation_step=hits[0] if sat and hits else None)}}


_DCSUM_RND = ("Floor", "Ceiling", "Convergent", "Nearest", "Round", "Simplest", "Zero")


def _dcsum_blocks(design, keys):
    """The Sums of the DCSUM grid span and the typed-double Constants that feed only them."""
    kd = dict(keys)
    out = set()
    for n, k in keys:
        b = design["blocks"].get(n, {})
        if b.get("type") != "Sum":
            continue
        try:
            key = json.loads(k)
        except (TypeError, ValueError):
            continue
        if not (isinstance(key, list) and len(key) >= 3 and key[0] == "Sum"):
            continue
        ops, prm = key[1], key[2]
        srcs = sorted(((ln.get("dport", 1), ln["src"]) for ln in design["lines"] if ln["dst"] == n))
        if not 2 <= len(ops) <= 3 or len(srcs) != len(ops) or sum(t == "double" for t in ops) != 1:
            continue
        ok = True
        for (port, src), t in zip(srcs, ops):
            sb = design["blocks"].get(src, {})
            if t == "double":
                ok &= sb.get("type") == "Constant" and str(sb.get("OutDataTypeStr", "")).strip() == "double"
            else:
                m = re.fullmatch(r"fixdt\(([01]),(\d+),(-?\d+)\)", str(t))
                ok &= bool(m) and sb.get("type") == "Inport" and 4 <= int(m.group(2)) <= 32 and \
                    0 <= int(m.group(3)) <= int(m.group(2))
        if not ok or len(prm) < 4:
            continue
        o, signs, rnd, sat = prm[0], str(prm[1]), prm[2], prm[3]
        mo = re.fullmatch(r"fixdt\(([01]),(\d+),(-?\d+)\)", str(o))
        if not (o in ("double", "Inherit: Same as first input", "Inherit: Inherit via internal rule")
                or (mo and 2 <= int(mo.group(2)) <= 32)):
            continue
        if not re.fullmatch(r"\|?[+-]{%d}" % len(ops), signs) or rnd not in _DCSUM_RND or sat not in ("on", "off"):
            continue
        if any(x not in ("", None) for x in prm[4:]):   # an explicit / Same-as-first accumulator: outside
            continue
        if str(b.get("AccumDataTypeStr", "Inherit: Inherit via internal rule")).strip() != "Inherit: Inherit via internal rule":
            continue
        out.add(n)
        for _p, src in srcs:
            if design["blocks"].get(src, {}).get("type") == "Constant" and \
                    all(ln["dst"] == n for ln in design["lines"] if ln["src"] == src):
                out.add(src)
    return out


def _lut_direct(design, inputs):
    """ Whether the design is one 1-D table straight into automatic Outports (terminal_layout)."""
    if not any(b.get("type") == "Lookup1D" and b.get("OutDataTypeStr") == BACKPROP for b in design["blocks"].values()):
        return False
    import fxlookup_double_c
    try:
        return fxlookup_double_c.terminal_layout(design, inputs) is not None
    except (FloatError, KeyError, TypeError, ValueError):
        return False


def in_domain(design, inputs, asic, overflow_mode="error", dti_clock=None, receipt=None):
    """(True, None) when every block of the design is a recorded tuple; else (False, the first block that is not)."""
    _HW["cdx_guard"] = {}
    _HW["nan_ok"] = set()
    _HW["fxacc_ok"] = set(design["blocks"]) if receipt == "accumulator" else set()
    _HW["lut_direct"] = _lut_direct(design, inputs)   # read by _lookup, in the type pass below already
    try:
        keys = design_keys(design, inputs, asic, overflow_mode, dti_clock)
    except _GdoNoType as e:
        return False, _gdo_stop(design, inputs, e)
    except FloatError as e:
        return False, (e.where, e.message, e.code)
    if any(b["type"] in ("Lookup1D", "Lookup2D") and b.get("OutDataTypeStr") == BACKPROP
           for b in design["blocks"].values()):
        import fxlookup_double_c
        if fxlookup_double_c.terminal_layout(design, inputs):
            return True, None
    ps = {n for n, k in keys if k not in domain() and _ps_same_out_key(k) and (not asic or _ps_same_asic_ok(k))}
    # native grid DCSUM_1..3: a Sum of fixed-point operands and one Constant typed double, with
    # the internal-rule accumulator, computes in double (the accumulator starts at +0, each operand added with its
    # sign in port order) and casts once into its output (Simplest rounds toward zero there) -- 272 / 272 equal
    dcs_ = _dcsum_blocks(design, keys)
    ps |= dcs_
    ps |= _ipl_double_blocks(design, inputs, asic)
    ps |= {n for n, k in keys if k not in domain() and _mixed_double_key(k)}
    dti_ = {n for n, k in keys if k not in domain() and _dti_key(k)}
    ps |= dti_
    # recordings: Sum '++' of two operands of one float
    # class, internal rule, straight into such an integrator
    ps |= {n for n, k in keys if k not in domain() and not asic and json.loads(k) in DTI_SUM_KEYS and all(
        ln["dst"] in dti_ for ln in design["lines"] if ln["src"] == n)}
    # recordings: a Constant typed double / single by name
    # into a Sum (host); the Sum's own key keeps its operands of one class
    ps |= {n for n, k in keys if k not in domain() and not asic and _typed_const_key(k) and all(
        design["blocks"][ln["dst"]]["type"] == "Sum" for ln in design["lines"] if ln["src"] == n)}
    # a double Direct Lookup Table (its own checks in _direct_lookup, run by design_keys): single rate only
    dl = {n for n, _k in keys if dlut_double(design["blocks"].get(n))}   # (keys include port outputs: P\x1df)
    if dl and _multirate(design):
        return False, ("design.blocks." + sorted(dl)[0], "a double Direct Lookup Table in a design with more than one "
                       "rate is not recorded", "UNSUPPORTED")
    for n in sorted(dl):
        if str(design["blocks"][n].get("InputsSelectThisObjectFromTable", "Element")).strip() != "Column":
            continue
        dst = [ln["dst"] for ln in design["lines"] if ln["src"] == n]
        if not dst or any(design["blocks"][x]["type"] != "Outport" or str(design["blocks"][x].get(
                "OutDataTypeStr", "Inherit: auto")).strip() != "Inherit: auto" or "PortDimensions" in design["blocks"][x]
                for x in dst):
            # recordings E3: the column (a vector) straight into an untyped Outport; the float path has no other
            # vector signals
            return False, ("design.blocks." + n, "a double Column Direct Lookup Table (a vector) is answered only "
                           "straight into untyped Outports (recorded)", "UNSUPPORTED")
    ps |= dl
    dtcd_ = {n for n, k in keys if k not in domain() and _dtc_double_key(k)}
    ps |= dtcd_
    tconst_ = set()   # double Constants admitted by the general Constant rule below
    for name, key in keys:
        bt, ins, params, _, dests = json.loads(key)[:5]
        if bt == "Constant" and params[0] in (DOUBLE, CONST_VALUE_TYPE, BACKPROP):
            # With back propagation only a compiled double destination (or all automatic Outports)
            # selects double; _backprop and the Outports check conflicts independently.
            if params[0] != BACKPROP or (dests and all(d in (DOUBLE, "Inherit: auto") for d in dests)):
                ps.add(name)
                tconst_.add(name)
        elif bt == "Outport" and ins == [DOUBLE] and params[0] == DOUBLE:
            ps.add(name)
        elif bt == "Abs" and params[0] == INHERIT_RULE and ins and ins[0].startswith("fixdt("):
            if params[2] in DTC_DBL_RND and params[3] in ("on", "off"):
                ps.add(name)
    ps |= {n for n, k in keys if k not in domain() and _abs_double_key(k)}
    # recordings: a default internal-rule
    # double Gain whose destinations are all such double -> fixed conversions (it keys with no Outport destination;
    # the same Gain into an untyped Outport is recorded) -- its output is double whatever it drives
    kd_ = dict(keys)
    ps |= {n for n, k in keys if k not in domain() and json.loads(k)[:3] == DTC_DBL_GAIN and not json.loads(k)[4] and
           all((ln["dst"] in dtcd_ or (kd_.get(ln["dst"]) in domain() and design["blocks"][ln["dst"]]["type"] ==
                                       "DataTypeConversion")) and json.loads(kd_[ln["dst"]])[1] == ["double"]
               for ln in design["lines"] if ln["src"] == n) and any(ln["src"] == n for ln in design["lines"])}
    lkbp_ok, lkbp_bad = _lut_bp_conv_blocks(design, keys, asic)   # the reason is given below if nothing else answers
    ps |= lkbp_ok
    ftd = {n for n, k in keys if k not in domain() and not asic and _fixed_table_double_key(k)}
    ps |= ftd
    src = {ln["dst"]: ln["src"] for ln in design["lines"]}
    # recordings (17 designs): the Data Type Conversion after such a Lookup, as recorded
    dtc_ = {n for n, k in keys if k not in domain() and src.get(n) in ftd and k in FTD_DTC_KEYS}
    ps |= dtc_
    # and the untyped Outport after that conversion (it takes the conversion's type)
    ps |= {n for n, k in keys if k not in domain() and src.get(n) in dtc_ and
           (design["blocks"].get(n) or {}).get("type") == "Outport"
           and str(design["blocks"][n].get("OutDataTypeStr", "Inherit: auto")).strip() == "Inherit: auto"}
    ps |= _delay_float_length_blocks(design, inputs, asic)   # a Delay with a double / single length port
    ps |= {n for n, k in keys if not asic and json.dumps(json.loads(k)) in FAMILY3_KEYS}
    ps |= {n for n, k in keys if asic and json.dumps(json.loads(k)) in CONSTDBL_ASIC_KEYS}
    types_ = _HW.get("key_types") or {}

    def float_ok(k_):   # a key answered by the float path's general openings (the recorded domain, PROTO)
        return k_ in domain() or _proto_key(k_)

    def chain_ok(n_, k_):
        return types_.get(n_) in FLOATS + (BOOL,) and _chain_key(k_, float_ok)
    cdy_ok, cdy_bad, cdy_struct = set(), {}, set()   # the double-Constant crosses (_cdy_shape / _cdy_covered)
    for n, k in keys:
        if k in domain():
            continue
        sh_ = _cdy_shape(n, design, asic)
        if sh_ is None:
            continue
        if sh_[2]:
            cdy_struct.add(n)
        why_ = sh_[2] or _cdy_covered(sh_[0], sh_[1])
        if why_:
            cdy_bad[n] = why_ if why_.startswith(design["blocks"][n]["type"]) else "%s %s: %s" % (
                design["blocks"][n]["type"], n, why_)
        else:
            cdy_ok.add(n)
    ps |= cdy_ok
    cdx_, cdx_bad = {}, {}
    for n, k in keys:
        kk = json.dumps(json.loads(k))
        if n in cdy_struct:
            continue   # the shape's wiring / parameters differ from every recording (the lock does not take it)
        if kk in CONSTDBL_FIXED_KEYS and k not in domain() and n not in cdy_ok:
            wire_, guard_ = CONSTDBL_FIXED_KEYS[kk]
            bad_ = _cdx_wiring(n, design, wire_)
            if bad_:
                # the reason holds only when the general openings do not answer the block either (checked below)
                cdx_bad[n] = bad_
                continue
            cdx_["design.blocks." + n] = guard_
            ps.add(n)
    _HW["cdx_guard"] = cdx_
    bpsw_ = _bp_switch_blocks(design)
    for n, k in keys:
        if n in bpsw_ and json.dumps(json.loads(k)) not in BPSW_KEYS:
            # the whole chain must be a recorded tuple (a general float rule admitting one of its blocks does not
            # make the back-propagated double recorded)
            return False, ("design.blocks." + n, "back propagation into a Switch control port: this block's shape is "
                           "outside the recorded span: " + k[:160])
    ps |= bpsw_
    fp3_ok, fp3_bad = _fp3_blocks(design, keys, asic, types_)
    ps |= fp3_ok
    ps |= _HW["fxacc_ok"]
    gdo_ok, gdo_bad = _gdo_blocks(design, keys, types_)
    ps |= gdo_ok
    # a single Constant straight into untyped Outports, its value a single already (fxconst.singles writes it so)
    import fxgraph_lib
    for n, b in design["blocks"].items():
        if b["type"] == "Constant" and str(b.get("OutDataTypeStr", "")).strip() == SINGLE and fxgraph_lib.NEW_RULES[0]:
            to_ = [design["blocks"][ln["dst"]] for ln in design["lines"] if ln["src"] == n]
            v_ = _const_value(b.get("Value", "1"))
            if to_ and all(o_["type"] == "Outport" and str(o_.get("OutDataTypeStr", "Inherit: auto")).strip() ==
                           "Inherit: auto" for o_ in to_) and math.isfinite(v_) and F.to_single(v_) == v_:
                ps.add(n)
    # the blocks of the prototype openings: their NaN results are the recorded ones (x86-64 bit patterns, the operand
    # order of _arith), signalling NaN operands included (no _check_arithmetic_nan)
    _HW["nan_ok"] = {n for n, k in keys if not asic and (_proto_key(k) or chain_ok(n, k))}
    # A block answered only by the prototype / chain recordings was recorded with operands from those recordings; a
    # double Constant admitted only by the general Constant rule above is not among them (the combination -- e.g. a
    # typed double Constant into a Sum '+-' before an integrator -- was never run): refused at the Constant
    kd2_ = dict(keys)
    lone_ = {n for n in tconst_ if kd2_[n] not in domain() and n not in cdy_ok and "design.blocks." + n not in cdx_
             and n not in fp3_ok and n not in gdo_ok and n not in bpsw_}
    if lone_:
        for ln in design["lines"]:
            d_, s_ = ln["dst"], ln["src"]
            if s_ in lone_ and d_ in kd2_ and kd2_[d_] not in domain() and d_ not in ps and not asic and \
                    (_proto_key(kd2_[d_]) or chain_ok(d_, kd2_[d_])):
                return False, ("design.blocks." + s_, "this double Constant into %s %s is a combination that is not "
                               "recorded: %s %s is answered only on its recorded floating-point shapes, which have no "
                               "typed double Constant operand" % (design["blocks"][d_]["type"], d_, design["blocks"][d_]["type"], d_))
    for n, k in keys:
        if n in gdo_bad:   # the form's arithmetic is the GDO rule whatever else admits the key: outside its span
            return False, ("design.blocks." + n, gdo_bad[n])
        if k in domain() or n in ps or (not asic and (_proto_key(k) or chain_ok(n, k))):
            continue
        if n in lkbp_bad:
            return False, ("design.blocks." + n, lkbp_bad[n])
        if n in fp3_bad:   # an FP3 form outside its recorded tuples that nothing else answers: the true reason
            return False, ("design.blocks." + n, fp3_bad[n])
        if n in cdy_bad:
            return False, ("design.blocks." + n, cdy_bad[n])
        if n in cdx_bad:
            return False, ("design.blocks." + n, cdx_bad[n])
        b = design["blocks"][n]
        if b["type"] == "Outport" and src.get(n) in ps and str(b.get("OutDataTypeStr", "Inherit: auto")).strip() == \
                "Inherit: auto":
            continue   # the Outport of a point-slope 'Same as output' Lookup takes its output type unchanged
        return False, ("design.blocks." + n, ELEM_MARK + k[:160])
    return True, None


_IPL_DOMAIN = None


def _ipl_domain():
    """engine/ipl_double_domain.json (the regression check): the recorded (InterpMethod, input type,
    hardware, number of breakpoints, table type) tuples."""
    global _IPL_DOMAIN
    if _IPL_DOMAIN is None:
        import os
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ipl_double_domain.json")
        _IPL_DOMAIN = {json.dumps(k) for k in json.load(open(p, encoding="utf-8"))} if os.path.exists(p) else set()
    return _IPL_DOMAIN


IPL_OWN = {"NumberOfTableDimensions", "Table", "TableDataTypeStr", "OutDataTypeStr", "InterpMethod", "ExtrapMethod"}
PL_OWN = {"BreakpointsData", "ExtrapMethod"}


def _ipl_double_blocks(design, inputs, asic):
    """The blocks of a back-propagated (double) Interpolation Using Prelookup fed by a fixed-point Prelookup inside the
    recorded span (exact recorded tuples): the Interpolation (1-D, Clip, table
    and InterpMethod as recorded, every other parameter at its library default), its Prelookup (dialog breakpoints,
    Clip, every other parameter at its default; fed straight by an Inport of a recorded type), the hardware and the
    number of breakpoints of a recorded tuple, and every destination an untyped Outport. Returns those block names and
    the Outports they feed; empty when anything is outside."""
    blocks, lines = design["blocks"], design["lines"]
    acc = set()
    for n, b in blocks.items():
        if not isinstance(b, dict) or b.get("type") != "InterpolationUsingPrelookup" or \
                str(b.get("OutDataTypeStr", "")).strip() != BACKPROP:
            continue
        srcs = {int(ln.get("dport", 1)): (ln["src"], str(ln.get("sport", 1)).strip()) for ln in lines if ln["dst"] == n}
        if set(srcs) != {1, 2} or srcs[1][0] != srcs[2][0] or srcs[1][1] not in ("1", "") or srcs[2][1] != "2":
            continue
        pn = srcs[1][0]
        pb = blocks.get(pn) or {}
        if pb.get("type") != "Prelookup":
            continue
        dl = lib_defaults("InterpolationUsingPrelookup")
        if any(k not in IPL_OWN and k != "type" and str(v).strip() != str(dl.get(k, v)).strip() for k, v in b.items()):
            continue
        dp = lib_defaults("Prelookup")
        if any(k not in PL_OWN and k != "type" and str(v).strip() != str(dp.get(k, v)).strip() for k, v in pb.items()):
            continue
        if str(b.get("NumberOfTableDimensions", "")).strip() != "1" or str(b.get("ExtrapMethod", "Linear")) != "Clip" \
                or str(pb.get("ExtrapMethod", "Linear")) != "Clip":
            continue
        pin = [ln["src"] for ln in lines if ln["dst"] == pn]
        if len(pin) != 1 or (blocks.get(pin[0]) or {}).get("type") != "Inport" or pin[0] not in inputs:
            continue
        t = inputs[pin[0]][0]
        if not isinstance(t, tuple):
            continue
        try:
            npts = len(_lookup_nums(pb["BreakpointsData"], "bp"))
            ntab = len(_lookup_nums(b["Table"], "table"))
        except (FloatError, KeyError):
            continue
        key = json.dumps([str(b.get("InterpMethod", "Linear point-slope")).strip(), list(t), bool(asic), npts,
                          str(b.get("TableDataTypeStr", "")).strip()])
        if npts != ntab or key not in _ipl_domain():
            continue
        outs = [ln["dst"] for ln in lines if ln["src"] in (n, pn) and ln["dst"] != n]
        if not outs or any((blocks.get(d) or {}).get("type") != "Outport" or str(
                blocks[d].get("OutDataTypeStr", "Inherit: auto")).strip() not in ("Inherit: auto", BACKPROP) for d in outs):
            continue
        acc |= {n, pn, pn + PL_F} | set(outs)
    return acc


def _fixed_table_double_outside(ti, tt, interp, extrap, ultv, wide=False):
    """The recorded span of the 1-D fixed-input, fixed-table, double-output form (recordings backprop,
    45 designs, host): input fixdt 8..18 bits with a fraction of 0 up to the word length, table fixdt 10..32 bits with a
    fraction of 0 up to the word length, Flat / Nearest / Linear point-slope, ExtrapMethod Clip (Linear only with Flat
    / Nearest, where it has no effect), UseLastTableValue off. None inside, else the field outside."""
    # wide: the one-converter shape (_lut_bp_one_converter; native grids of 1-D and 2-D designs) adds inputs of
    # 6 to 16 bits and tables of 6 to 24 bits, fraction 0 up to the word length
    # wide "direct": the 1-D table straight into automatic Outports, native BPEXIT_1
    lo_i, lo_t = (6, 7) if wide == "direct" else (6, 6) if wide else (8, 10)
    if not (lo_i <= ti[1] <= 18 and 0 <= ti[2] <= ti[1]):
        return "input %s (recorded: %d to 18 bits, fraction 0 to the word length)" % (tname(ti), lo_i)
    if not (lo_t <= tt[1] <= 32 and 0 <= tt[2] <= tt[1]):
        return "table %s (recorded: %d to 32 bits, fraction 0 to the word length)" % (tname(tt), lo_t)
    if interp not in ("Flat", "Nearest", "Linear point-slope"):
        return "InterpMethod %s" % interp
    if extrap != "Clip" and interp == "Linear point-slope":
        return "ExtrapMethod %s" % extrap
    if ultv not in ("off", "on"):
        # UseLastTableValue on recorded too
        return "UseLastTableValue %s" % ultv
    return None


FTD_DTC_KEYS = {json.dumps(["DataTypeConversion", ["double"], [t_, "", "Floor", "off", "", "Real World Value (RWV)", "",
                                                               ""], False, ["Inherit: auto"]])
                for t_ in ("fixdt(1,24,12)", "fixdt(1,16,14)")}   # the two recorded (Floor, saturation off)
# DTC fixdt(0,16,8) / fixdt(1,32,16) after the double Lookup,
# Floor / Nearest / Zero, saturation off / on -- every one recorded
FTD_DTC_KEYS |= {json.dumps(["DataTypeConversion", ["double"], [t_, "", r_, s_, "", "Real World Value (RWV)", "", ""], False,
                             ["Inherit: auto"]])
                 for t_ in ("fixdt(0,16,8)", "fixdt(1,32,16)") for r_ in ("Floor", "Nearest", "Zero") for s_ in ("off", "on")}


def _mixed_double_key(k):
    """recordings (24 designs, host and ASIC): a Sum / Product / MinMax / Switch with a double
    operand (a Constant left at its library default) and fixed-point operands of 8 to 16 bits compiles to double; each
    fixed-point operand enters as its exact double value and the block computes in double (the float path's rule)."""
    kk = json.loads(k)
    if kk[0] not in ("Sum", "Product", "MinMax", "Switch") or "double" not in kk[1] or "single" in kk[1] or \
            all(t == "double" for t in kk[1]):
        return False   # only a mix: an all-double block keeps the recorded keys
    if kk[0] == "Switch" and (len(kk[1]) != 3 or "double" not in (kk[1][0], kk[1][2]) or
                              all(t == "double" for t in (kk[1][0], kk[1][2]))):
        return False   # recorded: one double and one fixed-point data port (the control port fixed point)
    if str(kk[2][0]) != INHERIT_RULE:
        return False
    for t in kk[1]:
        if t == "double":
            continue
        m = re.match(r"^fixdt\(([01]),(\d+),(-?\d+)\)$", str(t))
        if not m or not (6 <= int(m.group(2)) <= 32 and 0 <= int(m.group(3)) <= int(m.group(2))):
            # recorded: 8..16 bits and fixdt(1,6,2) / fixdt(1,24,12) / fixdt(0,32,0)
            #
            return False
    return True


# R2026b: for binary-point words up to 64 bits, fixed-to-double rounds the exact scaled
# integer once. Stored Integer uses the same conversion with a fraction length of zero.
# Wider multiword inputs can disagree at rounding boundaries. The reverse cast has its
# own width, rounding and target coverage from a recording
DTC_FROM_DOUBLE_WORDS = {1: (8, 12, 16, 24, 32, 64), 0: (8, 16, 32, 64)}
DTC_DBL_RND = ("Ceiling", "Convergent", "Floor", "Nearest", "Round", "Simplest", "Zero")
DTC_DBL_GAIN = ["Gain", ["double"], [INHERIT_RULE, "", "Floor", "off", INHERIT_RULE, "", "", ""]]


def _binary_to_double_ok(signed, width, fraction):
    return 1 + signed <= width <= 64 and -512 <= fraction <= 512


def _dtc_fixed_ok(t, to_fixed):
    m = re.match(r"^fixdt\(([01]),(\d+),(-?\d+)\)$", str(t))
    b_ = re.match(r"^(u?)int(8|16|32)$", str(t))
    if m:
        s_, w_, f_ = int(m.group(1)), int(m.group(2)), int(m.group(3))
    elif b_:
        s_, w_, f_ = int(not b_.group(1)), int(b_.group(2)), 0   # the builtin integer = fixdt(s, w, 0)
    else:
        return False
    if not to_fixed:
        return _binary_to_double_ok(s_, w_, f_)
    if w_ not in DTC_FROM_DOUBLE_WORDS[s_]:
        return False
    return -2 <= f_ <= 20 or (w_ == 64 and 0 <= f_ <= 32)


def _dtc_double_key(k):
    """Whether key k is a fixed-point <-> double Data Type Conversion inside the recorded crosses above."""
    kk = json.loads(k)
    if kk[0] != "DataTypeConversion" or len(kk) != 5 or len(kk[1]) != 1:
        return False
    p_ = kk[2]
    if p_[1] != "" or p_[4] != "" or p_[6] != "" or p_[7] != "" or p_[2] not in DTC_DBL_RND or \
            p_[3] not in ("on", "off"):
        return False
    if p_[5] not in ("Real World Value (RWV)", "Stored Integer (SI)"):
        return False
    if p_[0] in (DOUBLE, BACKPROP) and _dtc_fixed_ok(kk[1][0], False):
        return all(d in ("Inherit: auto", DOUBLE) for d in kk[4]) and (p_[0] == DOUBLE or bool(kk[4]))
    return (kk[1][0] == DOUBLE and all(d == "Inherit: auto" for d in kk[4])
            and (not kk[3] or p_[5] != "Stored Integer (SI)") and _dtc_fixed_ok(p_[0], True))


def _abs_double_key(k):
    """recordings: an Abs on a fixed-point input (sfix16_En5 /
    ufix16_En5, most-negative to maximum) with OutDataTypeStr 'double', saturation off / on, into an untyped Outport
    -- the output is |u| as a double, exact for every stored integer of up to 32 bits. Opened for binary-point fixdt /
    built-in integer inputs of 8..32 bits, fraction length 0..32, on the host, into untyped Outports only."""
    kk = json.loads(k)
    if kk[0] != "Abs" or len(kk) != 5 or len(kk[1]) != 1 or kk[3] or not kk[4] or \
            any(d != "Inherit: auto" for d in kk[4]):
        return False
    p_ = kk[2]
    if p_[0] != "double" or p_[3] not in ("on", "off") or any(x != "" for x in p_[4:]):
        return False
    m = re.match(r"^fixdt\(([01]),(\d+),(-?\d+)\)$", str(kk[1][0]))
    b_ = re.match(r"^(u?)int(8|16|32)$", str(kk[1][0]))
    if b_:
        return True
    return bool(m) and 8 <= int(m.group(2)) <= 32 and 0 <= int(m.group(3)) <= 32


def _fixed_table_double_key(k):
    """A Lookup1D key of the fixed-input, fixed-table, double-output form (span checked when simulated)."""
    kk = json.loads(k)
    if not (kk[0] == "Lookup1D" and len(kk) == 6 and len(kk[1]) == 1 and str(kk[1][0]).startswith("fixdt(") and
            kk[2][0] in (BACKPROP, "double") and (str(kk[5][3]).startswith("fixdt(") or kk[5][3] in (
                "Inherit: Same as output", "double"))):
        return False
    ti = parse_type(kk[1][0])
    tt = parse_type(kk[5][3]) if str(kk[5][3]).startswith("fixdt(") else (1, 16, 8)   # double table: span of the input
    # linear extrapolation is left to the block, which rejects it as Simulink does (OnlyExtrapFloatAndHalf)
    return _fixed_table_double_outside(ti, tt, kk[5][0], "Clip", str(kk[5][2] or "off")) is None


def _ps_same_asic_ok(k):
    """ASIC / FPGA for the point-slope 'Same as output' form: the recorded RndMeth and outputs of 8 / 16 / 32 bits, 1-D
    and 2-D (LS3b)."""
    kk = json.loads(k)
    m = re.match(r"^fixdt\(([01]),(\d+),(-?\d+)\)$", str(kk[2][0]).replace(" ", ""))
    return kk[0] in ("Lookup1D", "Lookup2D") and m is not None and int(m.group(2)) in (8, 16, 32) and \
        str(kk[5][4]) in PS_SAME_ASIC_RND


def _ps_same_out_key(k):
    """A Lookup key of the point-slope 'Same as output' form (its span is checked by _ps_same_out_outside when the
    block is simulated): float inputs, a fixed-point output, Linear point-slope, the default intermediate type."""
    kk = json.loads(k)
    if kk[0] not in ("Lookup1D", "Lookup2D", "LookupND") or len(kk) != 6:
        return False
    return all(t in FLOATS for t in kk[1]) and str(kk[2][0]).startswith("fixdt(") and kk[5][0] == "Linear point-slope"


def _double_source(blocks, lines):
    """Whether a Constant or conversion supplies a double even when its type is implicit."""
    for name, block in blocks.items():
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        if kind not in ("Constant", "DataTypeConversion"):
            continue
        rule = str(block.get("OutDataTypeStr", CONST_VALUE_TYPE if kind == "Constant" else BACKPROP)).strip()
        if rule == DOUBLE:
            return True
        if kind == "Constant" and rule == CONST_VALUE_TYPE and not str(block.get("Value", "1")).strip().startswith("fi("):
            return True
        if rule == BACKPROP:
            sinks = [blocks.get(line.get("dst"), {}) for line in lines if isinstance(line, dict) and line.get("src") == name]
            if sinks and all(b.get("type") == "Outport" and b.get("OutDataTypeStr", "Inherit: auto")
                             in ("Inherit: auto", DOUBLE) for b in sinks):
                return True
    return False


def elementwise_design(req, design):
    """Use the fixed graph's vector widths and component ordering for the measured elementwise blocks."""
    import fxvector
    blocks = design["blocks"]
    if not all(isinstance(b, dict) and b.get("type") in ELEMENTWISE_IO for b in blocks.values()):
        return design
    if not _double_source(blocks, design.get("lines") or []):
        return design
    fxvector.check_ports(design)
    for i, line in enumerate(design.get("lines") or []):
        if not isinstance(line, dict) or line.get("src") not in blocks or line.get("dst") not in blocks:
            raise FloatError("BAD_CONNECTION", "design.lines[%d]" % i, "Expected a connection between named blocks")
        if str(line.get("sport", 1)) != "1" or blocks[line["src"]]["type"] == "Outport" or blocks[line["dst"]]["type"] == "Inport":
            raise FloatError("BAD_CONNECTION", "design.lines[%d]" % i, "Invalid source or destination port")
    data = req.get("inputs") or {}
    if not fxvector.has_vectors(design):
        ports = {n for n, b in blocks.items() if b["type"] == "Inport"}
        if isinstance(data, dict) and set(data) - ports:
            raise FloatError("BAD_INPUT", "inputs", "Unexpected stimulus for a scalar Inport design")
        return design
    for name, b in blocks.items():
        if b["type"] == "Inport" and fxvector._dims2(b, name)[1] is not None:
            raise FloatError("UNSUPPORTED", "design.blocks." + name + ".PortDimensions",
                             "A matrix Inport is outside the recorded floating-point vector domain")
        if b["type"] != "Constant":
            continue
        value = str(b.get("Value", "1")).strip()
        if value.startswith("["):
            import fxnum
            parsed = fxnum.canonical(value, "vector")
            if isinstance(parsed, fxnum.NumError):
                if "matrix" in parsed.message:
                    raise FloatError("UNSUPPORTED", "design.blocks." + name + ".Value",
                                     "A matrix-valued Constant is outside the recorded floating-point vector domain")
                raise FloatError(parsed.code, "design.blocks." + name + ".Value", parsed.message)
            if str(b.get("VectorParams1D", "on")) != "on" and parsed.startswith("["):
                raise FloatError("UNSUPPORTED", "design.blocks." + name + ".VectorParams1D",
                                 "Two-dimensional Constant parameters are outside the recorded vector domain")
    flat, info = fxvector.scalarise(design)
    kinds = {}
    ports = {n for n, b in flat["blocks"].items() if b.get("type") == "Inport"}
    if set(data) != ports:
        raise FloatError("BAD_INPUT", "inputs", "Supply one record per scalar element of every Inport")
    for name in sorted(ports):
        source, _ = info["element"][name]
        record = data[name]
        if not isinstance(record, dict):
            raise FloatError("BAD_INPUT", "inputs." + name, "Expected a typed input record")
        kind = record.get("type", record)
        if isinstance(kind, dict):
            kind = tuple(kind.get(k) for k in ("s", "wl", "fl"))
        if source in kinds and kinds[source] != kind:
            raise FloatError("TYPE_MISMATCH", "inputs." + source, "Vector elements must have the same data type")
        kinds[source] = kind
    return flat


def _float_inputs(req, design):
    """The request's inputs as {Inport: (type, values)}: a float input {"type": "double" | "single", "vals": [...] or
    "hex": [...]}, a fixed-point one {s, wl, fl, ints} (or {"type": {s, wl, fl}, "ints"}), a boolean
    {"type": "boolean", "ints": [0 / 1 ...]}."""
    out = {}
    for n, b in design["blocks"].items():
        if b.get("type") != "Inport":
            continue
        v = (req.get("inputs") or {}).get(n)
        if not isinstance(v, dict):
            raise FloatError("BAD_INPUT", "inputs." + n, "input %s is required" % n)
        t = v.get("type")
        if t in FLOATS:
            if "hex" in v:
                xs = [F.from_hex(str(h), t) for h in v["hex"]]
            else:
                xs = [F.to_single(float(x)) if t == SINGLE else float(x) for x in v.get("vals", [])]
            out[n] = (t, xs)
        elif t == BOOL:
            out[n] = (BOOL, [1 if x else 0 for x in v.get("ints", [])])
        else:
            tt = t if isinstance(t, dict) else v
            import fxgraph_lib as G
            where = "inputs." + n
            fields = {"s", "wl", "fl"}
            extra = (set(v) - ({"type", "ints"} if isinstance(t, dict) else fields | {"ints"}))
            if isinstance(t, dict):
                extra |= set(t) - fields
            if extra:
                field = sorted(extra)[0]
                raise FloatError("BAD_INPUT", where + "." + field,
                                   "Unknown fixed-point stimulus field %s; only binary-point scaling "
                                   "(s, wl, fl) is supported" % field)
            if not all(type(tt.get(k)) is int for k in fields):
                raise FloatError("BAD_INPUT", where, "Expected integer s, wl and fl")
            s, w, f = tt["s"], tt["wl"], tt["fl"]
            if s not in (0, 1) or not 1 + s <= w <= G.MAX_WL or abs(f) > 4096:
                raise FloatError("BAD_TYPE", where, "Invalid binary-point input type")
            vals = v.get("ints")
            lo, hi = -(s << (w - 1)), (1 << (w - s)) - 1
            if not isinstance(vals, list) or any(type(x) is not int or not lo <= x <= hi for x in vals):
                raise FloatError("BAD_INPUT", where + ".ints", "Expected in-range stored integers")
            out[n] = ((s, w, f), vals)
    return out


ELEM_MARK = "this block's floating-point shape is not recorded: "
_ELEM_ROUND = {"RndMeth": ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest"),
               "SaturateOnIntegerOverflow": ("on", "off")}
_ELEM_FLOAT_OUT = (INHERIT_RULE, DOUBLE, SINGLE)


def _elem_number(b, key):
    try:
        v = float(str(b[key]).strip())
    except (KeyError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _elem_type(text, *more):
    """The type a written name gives: a float class, a fixed-point type of at most 32 bits, or one of more; else None."""
    text = str(text).strip()
    if text in FLOATS or text in more:
        return text
    m = re.fullmatch(r"fixdt\(([01]),(\d+),(-?\d+)\)", text.replace(" ", ""))
    t = tuple(int(x) for x in m.groups()) if m else None
    return t if t and 2 <= t[1] <= 32 and 0 <= t[2] <= t[1] else None


def _elem_form(design, ins, asic, hw):
    """(block, input names in port order) of a design that is Inports into ONE elementwise block into one untyped
    Outport, single rate, in the span of types and settings of the recordings EXPLORE_FLOAT_1 / a recording; else
    None. Only types, rounding, saturation, operators and widths decide, never a value or a name."""
    blocks, lines = design["blocks"], design["lines"]
    if any(k != "ProdHWDeviceType" for k in hw):
        return None
    mid = [n for n in blocks if blocks[n]["type"] not in ("Inport", "Outport")]
    outs = [n for n in blocks if blocks[n]["type"] == "Outport"]
    if len(mid) != 1 or len(outs) != 1:
        return None
    n, y = mid[0], outs[0]
    if any(set(blocks[x]) - {"type", "Port"} for x in blocks if x != n):
        return None
    b, bt = blocks[n], blocks[n]["type"]
    to_n = {int(ln.get("dport", 1)): ln["src"] for ln in lines if ln["dst"] == n}
    names = [to_n[k] for k in sorted(to_n)]
    if len(lines) != len(blocks) - 1 or [ln["src"] for ln in lines if ln["dst"] == y] != [n] or \
            sorted(to_n) != list(range(1, len(names) + 1)) or sorted(names) != sorted(ins) or len(set(names)) != len(names):
        return None
    ts = [ins[x][0] for x in names]
    fl = [t for t in ts if t in FLOATS]
    fx = [t for t in ts if isinstance(t, tuple)]
    allowed = {"type"} | set(_ELEM_ROUND)
    # an operand wider than 24 bits would be rounded on its way to single: not recorded
    if any(not 2 <= t[1] <= 24 or not 0 <= t[2] <= t[1] for t in fx) or \
            any(k in b and str(b[k]).strip() not in v for k, v in _ELEM_ROUND.items()):
        return None
    ot = _elem_type(b.get("OutDataTypeStr", INHERIT_RULE), INHERIT_RULE)
    if bt == "Sum":
        allowed |= {"Inputs", "OutDataTypeStr", "AccumDataTypeStr"}
        acc = str(b.get("AccumDataTypeStr", INHERIT_RULE)).strip()
        signs = str(b.get("Inputs", ""))
        good = fl and len(fl) + len(fx) == len(ts) and re.fullmatch(r"[+-]{2,4}", signs) and len(signs) == len(ts) and \
            ot and acc in _ELEM_FLOAT_OUT and not (asic and acc in FLOATS and ot == INHERIT_RULE)
        # (ASIC, a written float accumulator, inherited output: the rule was wrong there on the held recordings)
    elif bt == "Product":
        allowed |= {"Inputs", "OutDataTypeStr"}
        # refused: any division port, three or more operands, and a
        # single output with Convergent; a double or single class written or inherited alike
        single = ot == SINGLE or ot == INHERIT_RULE and DOUBLE not in ts
        good = fl and len(fl) + len(fx) == len(ts) == 2 and b.get("Inputs") == "**" and ot and \
            not (single and str(b.get("RndMeth", "Floor")).strip() == "Convergent")
    elif bt == "Gain":
        allowed |= {"Gain", "OutDataTypeStr", "ParamDataTypeStr"}
        pt = _elem_type(b.get("ParamDataTypeStr", INHERIT_RULE), INHERIT_RULE)
        k = _elem_number(b, "Gain")
        good = len(ts) == 1 and len(fl) + len(fx) == 1 and ot and pt and k is not None and (fl or (pt in FLOATS and not isinstance(ot, tuple)))
        if good and isinstance(pt, tuple):
            # the parameter's type holds the value (an overflowing parameter is Simulink's diagnostic, not recorded)
            q = Fraction(k) * 2 ** pt[2]
            lo, hi = (-(1 << (pt[1] - 1)), (1 << (pt[1] - 1)) - 1) if pt[0] else (0, (1 << pt[1]) - 1)
            good = pt[1] <= 24 and lo <= q <= hi
    elif bt == "MinMax":
        allowed |= {"Function", "Inputs", "OutDataTypeStr"}
        good = fl and len(fl) + len(fx) == len(ts) and 2 <= len(ts) <= 4 and str(b.get("Inputs")) == str(len(ts)) and \
            b.get("Function") in ("min", "max") and ot and (not fx or ot == INHERIT_RULE)
    elif bt == "Switch":
        allowed |= {"Criteria", "Threshold", "OutDataTypeStr"}
        crit = b.get("Criteria")
        good = len(ts) == 3 and ts[0] in FLOATS and ts[2] in FLOATS and ot in _ELEM_FLOAT_OUT and \
            _elem_number(b, "Threshold") is not None and \
            (crit == "u2 ~= 0" if ts[1] == BOOL else crit in ("u2 >= Threshold", "u2 > Threshold") if ts[1] in fx
             else crit in ("u2 >= Threshold", "u2 > Threshold", "u2 ~= 0"))
    elif bt == "DataTypeConversion":
        allowed |= {"OutDataTypeStr"}
        good = len(ts) == 1 and fl and ot and ot != INHERIT_RULE
    elif bt == "Abs":
        allowed |= {"OutDataTypeStr"}
        good = len(ts) == 1 and fl and ("OutDataTypeStr" not in b or ot in _ELEM_FLOAT_OUT)
    elif bt == "RelationalOperator":
        allowed = {"type", "Operator"}
        good = len(ts) == 2 == len(fl) and b.get("Operator") in ("==", "~=", "<", "<=", ">", ">=")
    elif bt == "Saturation":
        allowed |= {"UpperLimit", "LowerLimit", "OutDataTypeStr"}
        lim = [_elem_number(b, k) for k in ("LowerLimit", "UpperLimit")]
        good = len(ts) == 1 and fl and isinstance(ot, tuple) and None not in lim and lim[0] <= lim[1]
        if good:
            lo, hi = (-(1 << (ot[1] - 1)), (1 << (ot[1] - 1)) - 1) if ot[0] else (0, (1 << ot[1]) - 1)
            good = all(lo <= Fraction(v) * 2 ** ot[2] <= hi for v in lim)
    elif bt == "UnaryMinus":
        allowed = {"type", "SaturateOnIntegerOverflow"}
        good = len(ts) == 1 == len(fl)
    elif bt == "UnitDelay":
        allowed = {"type", "InitialCondition"}
        good = len(ts) == 1 == len(fl) and _elem_number(b, "InitialCondition") is not None
    else:
        return None
    return (n, names) if good and not set(b) - allowed else None


def _elem_wider(*ts):
    return DOUBLE if DOUBLE in ts else SINGLE


def _elem_rule(b, ts):
    """(output type, inherited float type, working type, the gain in the working type or None) of a Sum, Product or
    Gain _elem_form takes; the Python path and the C plan (fxfloat_c) both read it here."""
    bt, wide = b["type"], _elem_wider(*ts)
    ot = _elem_type(b.get("OutDataTypeStr", INHERIT_RULE), INHERIT_RULE)
    pt = _elem_type(b.get("ParamDataTypeStr", INHERIT_RULE), INHERIT_RULE)
    inherited = wide
    if bt == "Product" and len(ts) > 2 and any(t in FLOATS for t in ts[:2]):
        inherited = _elem_wider(*ts[:2])
    if bt == "Gain" and pt == DOUBLE:
        inherited = DOUBLE
    out = inherited if ot == INHERIT_RULE else ot
    work = _elem_wider(inherited if bt == "Gain" else wide, out if out in FLOATS else None)
    if bt == "Sum" and str(b.get("AccumDataTypeStr", INHERIT_RULE)).strip() in FLOATS:
        work = str(b["AccumDataTypeStr"]).strip()
    if bt != "Gain":
        return out, inherited, work, None
    k = _elem_number(b, "Gain")
    if isinstance(pt, tuple):
        k = to_float(float_to_fixed(k, pt, "Nearest", True), pt, DOUBLE)
    elif pt == SINGLE or (pt != DOUBLE and ts[0] == SINGLE):
        k = F.to_single(k)
    return out, inherited, work, to_float(k, DOUBLE, work)


def elem_answered(req, design):
    """_elem_form's (block, input names) when handle answers this request by that rule, else None: the earlier path
    refuses the design for its shape alone. Used by the export."""
    hw = req.get("hw") if isinstance(req.get("hw"), dict) else {}
    if "stop_time" in req:
        return None
    import fxgraph_lib as G
    try:
        folded = elementwise_design(req, design)
        ins, asic = _float_inputs(req, folded), G.fc._asic(req.get("hw"))
        ok, why = in_domain(folded, ins, asic, str(hw.get("ParameterOverflowMsg", G.PARAM_OVERFLOW_DEFAULT)).strip(),
                            _IntegratorClock(hw.get("FixedStep", "auto")))
        return _elem_form(folded, ins, asic, hw) if not ok and len(why) == 2 and why[1].startswith(ELEM_MARK) else None
    except (FloatError, KeyError, TypeError, ValueError):
        return None


def _elem_run(design, ins, n, form, asic, overflow_mode, dti_clock):
    """The outputs and compiled types of a design _elem_form takes. The rule (EXPLORE_FLOAT_1, open part 499 of 499):
    Sum, Product and Gain compute in the wider of the operands' float type and a float output, a Sum with a written
    float accumulator in that; a Sum starts at its first '+' port, from zero without one; a Product of three operands
    goes pairwise, each step in the wider type of the two, the value between stored in the output's float type; an
    inherited output takes the widest float operand (three factors: of the first two; a double gain parameter: double).
    The other blocks: this module's own arithmetic."""
    name, names = form
    b, bt = design["blocks"][name], design["blocks"][name]["type"]
    ts = [ins[x][0] for x in names]
    xs = [ins[x][1] for x in names]
    ot = _elem_type(b.get("OutDataTypeStr", INHERIT_RULE), INHERIT_RULE)
    if bt not in ("Sum", "Product", "Gain", "Saturation"):
        return simulate(design, ins, n, overflow_mode=overflow_mode, dti_clock=dti_clock)
    rnd = str(b.get("RndMeth", "Floor")).strip()
    sat = str(b.get("SaturateOnIntegerOverflow", "off")).strip() == "on"
    vals = []
    if bt == "Saturation":
        out = ot
        lo, hi = (float_to_fixed(_elem_number(b, k), out, "Nearest", True) for k in ("LowerLimit", "UpperLimit"))
        vals = [min(hi, max(lo, float_to_fixed(x, out, rnd, True))) for x in xs[0][:n]]
    else:
        out, inherited, work, k = _elem_rule(b, ts)
        fo = out if out in FLOATS else None
        ops = str(b.get("Inputs", ""))
        first = ops.find("+")
        for step, row in enumerate(zip(*(x[:n] for x in xs))):
            nans = {F.bits(F.quiet_nan(to_float(x, t, DOUBLE)), DOUBLE) for x, t in zip(row, ts)
                    if t in FLOATS and math.isnan(x)}
            if len(nans) > 1:
                raise FloatError("UNSUPPORTED", "design.blocks." + name, "NaN operands of different values at step %d: "
                                 "which NaN comes out is not recorded for this shape" % step)
            if bt == "Gain":
                a = F.mul(to_float(row[0], ts[0], work), k, work)
            elif bt == "Sum":
                v = [to_float(x, t, work) for x, t in zip(row, ts)]
                a = v[first] if first >= 0 else 0.0
                for j, x in enumerate(v):
                    if j != first:
                        a = F.add(a, x, work) if ops[j] == "+" else F.sub(a, x, work)
            elif len(ts) == 2:
                v = [to_float(x, t, work) for x, t in zip(row, ts)]
                a = v[0] if ops[0] == "*" else F.div(1.0, v[0], work)
                a = F.mul(a, v[1], work) if ops[1] == "*" else F.div(a, v[1], work)
            else:
                between = fo or inherited
                at = [t if t in FLOATS else between for t in ts]
                v = [to_float(x, t, w) if t not in FLOATS else x for x, t, w in zip(row, ts, at)]
                a, ta = v[0], at[0]
                for j in (1, 2):
                    w = _elem_wider(ta, at[j])
                    a, x = to_float(a, ta, w), to_float(v[j], at[j], w)
                    a = to_float(F.mul(a, x, w) if ops[j] == "*" else F.div(a, x, w), w, between)
                    ta = between
            vals.append(to_float(a, between if bt == "Product" and len(ts) > 2 else work, out) if fo
                        else float_to_fixed(a, out, rnd, sat))
    y = next(x for x in design["blocks"] if design["blocks"][x]["type"] == "Outport")
    types = {x: ins[x][0] for x in names}
    types[name] = types[y] = out
    return {y: (out, vals)}, types


def handle(req, design, asic, fallback=None, *, receipt=None):
    """The float path of fxgraph: None when the design is not inside the recorded domain (the fixed-point engine then
    answers or refuses it as before), else the result."""
    needs_double = _double_source(design["blocks"], design.get("lines") or [])
    try:
        ins = _float_inputs(req, design)
    except FloatError as error:
        if needs_double and error.where and error.where.startswith("inputs."):
            # Leave structural / complex designs to their own input parser.
            if all(b.get("type") in ELEMENTWISE_IO for b in design["blocks"].values()):
                raise
        return None
    except (KeyError, TypeError, ValueError):
        return None
    # The JSON design carries no Simulink.Signal workspace. Enforce the
    # resolution requirement before any floating-length Delay implementation.
    for name, block in design["blocks"].items():
        if (block.get("type") == "Delay" and str(block.get("DelayLengthSource", "")).strip().lower() == "input port"
                and str(block.get("StateMustResolveToSignalObject", "")).strip().lower() == "on"):
            raise FloatError("UNSUPPORTED", "design.blocks." + name + ".StateMustResolveToSignalObject",
                             "Cannot resolve Delay state %r to a Simulink.Signal in this design "
                             "(Simulink:Data:UDDSigResolverErr9)." % block.get("StateName", ""))
    import fxgraph_lib as G
    hw = req.get("hw") if isinstance(req.get("hw"), dict) else {}
    overflow_mode = str(hw.get("ParameterOverflowMsg", G.PARAM_OVERFLOW_DEFAULT)).strip()
    if overflow_mode not in ("error", "warning", "none"):
        raise FloatError("BAD_PARAM", "hw.ParameterOverflowMsg", "Expected error, warning or none")
    _HW["overflow"] = overflow_mode
    _HW["hw"] = hw
    _entry_checks(design, ins)
    dti_clock = _IntegratorClock(hw.get("FixedStep", "auto"))
    ok, why = in_domain(design, ins, asic, overflow_mode, dti_clock, None if receipt == "dcsum" else receipt)
    elem = None
    if not ok and receipt is None and "stop_time" not in req and len(why) == 2 and why[1].startswith(ELEM_MARK):
        elem = _elem_form(design, ins, asic, hw)   # one elementwise block between Inports and an Outport
        ok = elem is not None
    _HW.pop("dcsum", None)
    if receipt == "dcsum":
        receipt = None if ok else receipt   # (a design the earlier path answers keeps that answer)
        ok = True
    if not ok and any(b.get("type") in ("Lookup2D", "LookupND") for b in design["blocks"].values()):
        import fxlookup_double_c
        exit_ = fxlookup_double_c.terminal_exit(design, {k: t for k, (t, _v) in ins.items()}, hw)
        if exit_:
            return _terminal_exit(req, design, ins, exit_)
    if not ok and len(why) > 2 and why[2] not in ("UNSUPPORTED", None) and str(why[0] or "").startswith(
            "design.blocks.") and (design.get("blocks", {}).get(str(why[0]).split(".")[2]) or {}).get("type") == \
            "Lookup1D" and str(design["blocks"][str(why[0]).split(".")[2]].get("OutDataTypeStr", "")).strip() == BACKPROP:
        # a back-propagated 1-D Lookup (it compiles to double, see _backprop): Simulink's own rejection there
        # (OnlyExtrapFloatAndHalf, recordings backprop) keeps its code
        raise FloatError(why[2], why[0], why[1])
    if not ok:
        if fallback is not None:
            fallback[:] = why
        named = any(str(b.get(k, "")).strip() in FLOATS for b in design.get("blocks", {}).values()
                    if isinstance(b, dict) for k in ("OutDataTypeStr", "ParamDataTypeStr")) or \
            any(dlut_double(b) for b in design.get("blocks", {}).values()) or _lut_bp_double_design(design)
        if named or any(t in FLOATS for t, _v in ins.values()):
            # also a block that names double / single (the native replay in the recorded configuration: a DTC to double outside the
            # domain was refused with "DTC needs an explicit fixdt type")
            # a double / single input: the fixed-point engine cannot take it either, so the honest reason is the
            # Report the block and signal shape that limit floating-point support.
            if len(why) > 2 and why[2] not in ("UNSUPPORTED", None):
                # a recorded Simulink rejection (linear extrapolation with a
                # fixed-point input, table or output is OnlyExtrapFloatAndHalf) keeps its own code and reason
                raise FloatError(why[2], why[0] or "design", why[1])
            raise FloatError("UNSUPPORTED", why[0] or "design", "%s; floating-point signals are answered only on "
                             "the recorded shapes" % why[1])
        return None
    float_in = any(t in FLOATS for t, _v in ins.values())
    NOTES.clear()
    try:
        clocked, stop, n, period = _run_plan(req, design, ins, dti_clock.period, receipt)
    except FloatError as e_:
        # a request-level diagnostic (stop_time, nsteps, the solver step) and a held-constant design past its
        # recorded grid keep their own location and reason; other refusals of a design without float inputs leave
        # the decision to the fixed-point engine
        if not float_in and not needs_double and receipt != "held" and \
                str(e_.where or "") not in ("stop_time", "nsteps", "hw.FixedStep", "hw.SolverMode"):
            return None   # (a design with no float input: the fixed-point engine decides)
        raise
    if req.get("engine", "auto") not in ("auto", "python", "c"):
        raise FloatError("BAD_PARAM", "engine", "auto, c or python")
    if not clocked:
        if type(n) is not int or n < 1 or n > G.MAX_STEPS:
            raise FloatError("LIMIT_EXCEEDED", "nsteps", "Expected 1..%d steps" % G.MAX_STEPS)
        if any(len(values) < n for _, values in ins.values()):
            raise FloatError("BAD_INPUT", "nsteps", "nsteps exceeds the supplied input length")
        ins = {name: (kind, values[:n]) for name, (kind, values) in ins.items()}
    c_lookup = None
    if req.get("engine") == "c" and not clocked and elem is None:
        import fxlookup_double_c
        c_lookup = fxlookup_double_c.run(req, design, ins, n)
    _HW["warn"] = []
    try:
        if c_lookup is not None:
            outs, types = c_lookup
        elif elem is not None:
            outs, types = _elem_run(design, ins, n, elem, asic, overflow_mode, dti_clock)
        elif receipt == "dcsum":
            outs, types = _dcsum(design, ins, n)
        else:
            _NAN_LIVE[0] = True
            try:
                outs, types = simulate(design, ins, n, clock={"stop": stop} if clocked else None,
                                       overflow_mode=overflow_mode, dti_clock=dti_clock)
            finally:
                _NAN_LIVE[0] = False
    except FloatError:
        if not float_in and not needs_double:
            return None
        raise
    finally:
        _HW["cdx_guard"] = {}
    warns, _HW["warn"] = _HW["warn"], None
    _HW["nan_ok"] = set()
    if not any(t in FLOATS for t in types.values()):
        # no double / single signal anywhere (the native FO back-propagation slice, item 1: a fixed-point Gain
        # back-propagated into Outports was answered here, past the fixed-point engine's parameter-overflow check):
        # a fixed-point design is the fixed-point engine's, whatever made it look float
        return None
    for n_, b_ in design["blocks"].items():
        # a fixed-point Sum gets its type back from an Outport: beside a floating-point signal this path gave
        # other words than the fixed-point engine gives without it
        if b_.get("type") == "Sum" and str(b_.get("OutDataTypeStr", "")).strip() == BACKPROP and types.get(n_) not in FLOATS and \
                not any(types.get(l_["src"]) in FLOATS for l_ in design["lines"] if l_["dst"] == n_):
            raise FloatError("UNSUPPORTED", "design.blocks.%s.OutDataTypeStr" % n_, "a fixed-point Sum with an inherited type (back "
                             "propagation) in a design with floating-point signals: not recorded; write its output type")
    if req.get("engine") == "c" and c_lookup is None and not clocked:
        # the C floating-point plan: the Python path above decided admission, refusals and diagnostics; the C core
        # computes the values, which must equal that reference word for word
        import fxfloat_c
        c_float = fxfloat_c.plan(req, design, ins, n, reference=outs, dcsum=types if receipt == "dcsum" else None,
                           elem=(elem, types) if elem is not None else None, types=types,
                           period=dti_clock.period)
        if c_float is not None:
            outs, c_lookup = c_float[0], c_float
    if req.get("engine") == "c" and c_lookup is None:
        raise FloatError("UNSUPPORTED_WIDTH", "engine", "this floating-point design has no recorded C-core form; "
                         "use engine auto or python")
    res = {}
    for o_, (t_, vs_, *ck_) in sorted(outs.items()):
        if vs_ and isinstance(vs_[0], tuple):
            # a double Column Direct Lookup Table's vector into its Outport: element k is o[k] (the fixed-point
            # engine's vector naming)
            del outs[o_]
            for k in range(len(vs_[0])):
                outs["%s[%d]" % (o_, k + 1)] = (t_, [v[k] for v in vs_], *ck_)
                types["%s[%d]" % (o_, k + 1)] = t_
            types.pop(o_, None)
    for o, (t, vs, *ck) in sorted(outs.items()):
        if t in FLOATS:
            res[o] = {"type": t, "vals": [None if (math.isnan(x) or math.isinf(x)) else x for x in vs],
                      "hex": [bits(x, t) for x in vs]}
        elif t == BOOL:
            res[o] = {"type": "boolean", "bool": vs}
        else:
            res[o] = {"type": tname(t), "s": t[0], "wl": t[1], "fl": t[2], "ints": vs}
        if ck:
            # the output's compiled clock, as the multirate path reports it (times, period, offset as exact strings)
            P, off, hs = ck[0]
            res[o].update(t=[str(x) for x in hs], period=str(P))
            if off:
                res[o]["offset"] = str(off)
        elif period is not None and period != 1:
            # A time-limited, same-rate trace can also have a non-unit grid.
            res[o].update(period=str(period), t=[str(i * period) for i in range(len(vs))])
    extra_ = {}
    nan_out = {o: [k for k, x in enumerate(vs) if math.isnan(x)] for o, (t, vs, *_ck) in outs.items()
               if t in FLOATS and any(math.isnan(x) for x in vs)}
    if nan_out:
        # NaN results carry the engine's NaN bit patterns: an invalid operation (0/0) gives the default NaN of the host
        # CPU fxsim runs on (x86-64 negative, arm64 positive; review a recording saw the positive one on a Mac),
        # as Simulink's follow the machine it runs on; the sign of x - NaN, -NaN or Abs of a negative NaN also differs
        # between platforms
        extra_["nan_outputs"] = {"steps": nan_out, "message": "these output samples are NaN; their bit patterns depend "
                                 "on the host CPU (an invalid operation such as 0/0 gives this machine's default NaN: "
                                 "negative on x86-64, positive on arm64; the sign of x - NaN, -NaN or Abs of a negative "
                                 "NaN also differs between platforms) -- compare NaN samples by value (isnan)"}
    assumed = {}
    for name, block in design["blocks"].items():
        kind = block["type"]
        if kind == "Outport":
            keys = ("OutDataTypeStr",)
        elif kind == "DiscreteIntegrator":
            keys = ("IntegratorMethod", "gainval", "InitialCondition", "LimitOutput")
            if str(block.get("LimitOutput", "off")).strip() == "on":
                keys += ("LowerSaturationLimit", "UpperSaturationLimit")
        else:
            continue
        defaults = lib_defaults(kind)
        missing = {key: defaults[key] for key in keys if key not in block}
        if missing:
            assumed[name] = missing
    if clocked:
        return {**extra_, "status": "ok", "compiled_types": {b: tname(t) for b, t in sorted(types.items()) if PL_F not in b},
                "outputs": res, "parameter_quantization": dict(sorted(NOTES.items())),
                "assumed_defaults": assumed,
                "metrics": {"stop_time": str(stop), "nblocks": len(design["blocks"]), "engine": "python-float"},
                "simulink_warnings": {"expected": [], "unchecked": [{"block": "design", "why": "the floating-point path does not evaluate Simulink warnings"}]}, 
                "note": "floating-point signals: values in vals (null for NaN / Inf), exact IEEE bit patterns in hex; "
                        "each output at its own sample times (t, period, offset)"}
    # the warnings Simulink gives are known only for the shapes whose warnings are recorded (a Delay with a float
    # length port)
    dfl_ = any(design["blocks"][x].get("type") == "Delay" and
               str(design["blocks"][x].get("DelayLengthSource", "Dialog")).strip() == "Input port"
               for x in design["blocks"])
    free_ = False
    if _HW.get("lut_direct"):
        import fxlookup_double_c
        free_ = fxlookup_double_c.warning_free(design, ins)   # evaluated: no warning
    return {**extra_, "status": "ok", "compiled_types": {b: tname(t) for b, t in sorted(types.items()) if PL_F not in b},
            "outputs": res, "parameter_quantization": dict(sorted(NOTES.items())),
            "assumed_defaults": assumed,
            "simulink_warnings": {"expected": [], "unchecked": [], "overflow_evaluated": True} if free_ else
            {"expected": sorted(warns, key=lambda e: (e["block"], e["id"])), "unchecked": []}
            if dfl_ else {"expected": [], "unchecked": [{"block": "design", "why": "the floating-point path does not evaluate Simulink warnings"}]}, 
            "metrics": {"nsteps": n, "nblocks": len(design["blocks"]), "engine": "c" if c_lookup is not None else "python-float"},
            "note": "floating-point signals: values in vals (null for NaN / Inf), exact IEEE bit patterns in hex"}


def _terminal_exit(req, design, ins, parts):
    """The reply for a 2-D / 3-D table straight into automatic Outports (fxlookup_double_c.terminal_exit)."""
    import fxgraph_lib as G
    import fxlookup_double_c
    if req.get("engine", "auto") not in ("auto", "python", "c"):
        raise FloatError("BAD_PARAM", "engine", "auto, c or python")
    _clocked, _stop, n, period = _run_plan(req, design, ins)
    if type(n) is not int or n < 1 or n > G.MAX_STEPS:
        raise FloatError("LIMIT_EXCEEDED", "nsteps", "Expected 1..%d steps" % G.MAX_STEPS)
    if any(len(values) < n for _, values in ins.values()):
        raise FloatError("BAD_INPUT", "nsteps", "nsteps exceeds the supplied input length")
    NOTES.clear()
    core = req.get("engine") == "c"
    outs, types, exact = fxlookup_double_c.exit_run(parts, design, ins, n, core)
    res = {}
    for name, (t, values) in sorted(outs.items()):
        res[name] = {"type": t, "vals": values, "hex": [bits(v, t) for v in values]}
        if period is not None and period != 1:
            res[name].update(period=str(period), t=[str(i * period) for i in range(n)])
    # a double result cannot overflow; native warns of nothing where every parameter is exact in its type
    return {"status": "ok", "compiled_types": {b: tname(t) for b, t in sorted(types.items())}, "outputs": res,
            "parameter_quantization": dict(sorted(NOTES.items())),
            "assumed_defaults": {o: {"OutDataTypeStr": lib_defaults("Outport")["OutDataTypeStr"]} for o in sorted(outs)
                                 if "OutDataTypeStr" not in design["blocks"][o]},
            "simulink_warnings": {"expected": [], "unchecked": [] if exact else [
                {"block": parts[0], "why": "a table value or breakpoint is rounded into its type; whether Simulink warns of "
                                           "that parameter precision loss is not evaluated"}], "overflow_evaluated": True},
            "metrics": {"nsteps": n, "nblocks": len(design["blocks"]), "engine": "c" if core else "python-float"},
            "note": "floating-point signals: values in vals (null for NaN / Inf), exact IEEE bit patterns in hex"}


def _run_plan(req, design, ins, dti_period=None, receipt=None):
    """Resolve the scheduling mode, horizon, sample count and common output period."""
    clocked = receipt != "held" and dti_period is None and _multirate(design)
    stop = None
    period = None
    if "stop_time" in req:
        import fxmultirate
        stop = fxmultirate.stop_value(req["stop_time"])
    if clocked:
        # blocks at different sample times run at their own hits (_simulate_clocked)
        mode = str((req.get("hw") or {}).get("SolverMode", "SingleTasking")).strip() \
            if isinstance(req.get("hw"), dict) else "SingleTasking"
        meet = _rate_meet(design)
        if meet is not None and mode == "Auto":
            # recordings R2026b (SolverMode Auto, Inports at 2 and [2 1] into one Sum / Product / Switch / MinMax /
            # Relational Operator): Simulink stops at compile -- the block runs at the base rate, a direct line from
            # an Inport at another rate needs a Rate Transition (Simulink:DataTransfer:IllegalIPortRateTrans)
            b_, rin_ = meet
            k_, s_, (P_, o_) = rin_[0]
            raise FloatError("UNSUPPORTED_RATE", "design.blocks." + b_, "SolverMode Auto (multitasking): %s reads "
                             "inputs at different sample times (%s), so Simulink compiles it at the base rate; its "
                             "input port %d is driven directly by %s ([%s %s]) and Simulink rejects this without a "
                             "Rate Transition (Simulink:DataTransfer:IllegalIPortRateTrans)"
                             % (b_, ", ".join("%s [%s %s]" % (x, r[0], r[1]) for _k, x, r in rin_), k_, s_, P_, o_))
        if "nsteps" in req:
            if meet is not None:
                b_, rin_ = meet
                raise FloatError("BAD_PARAM", "nsteps", "multirate designs take stop_time (seconds), not nsteps: %s "
                                 "reads inputs at one period and different offsets (%s), so Simulink runs it at a "
                                 "base rate of its own with more steps than input samples; give stop_time"
                                 % (b_, ", ".join("%s [%s %s]" % (x, r[0], r[1]) for _k, x, r in rin_)))
            raise FloatError("BAD_PARAM", "nsteps", "multirate designs take stop_time (seconds), not nsteps")
        if mode != "SingleTasking":
            raise FloatError("UNSUPPORTED", "hw.SolverMode", "SolverMode %r in a multirate floating-point design is "
                             "not recorded (SingleTasking is)" % mode)
        if stop is None:
            if not ins:
                raise FloatError("MISSING_FIELD", "stop_time", "stop_time is required")
            stop = min(o + (len(v) - 1) * P for (P, o), (_t, v) in
                       (((_st_parse(design["blocks"][x], x, inport=True) or (1, 0)), ins[x]) for x in ins))
            if stop < 0:
                raise FloatError("BAD_INPUT", "inputs", "an input has no samples")
        n = None
    else:
        timed = None
        if dti_period is None:
            blocks_ = design["blocks"]
            parsed = {x: _st_parse(b, x, inport=x in ins) for x, b in blocks_.items()
                      if not any(ch in x for ch in "\x1d\x1e\x1f")}
            # A confirmed held design runs on the source grid. Its only off-grid signal is constant.
            timed = {x: rate for x, rate in parsed.items() if rate is not None and
                     (receipt != "held" or x in ins)}
            rates = set(timed.values())
            loose = [x for x in blocks_ if blocks_[x].get("type") == "Inport" and
                     str(blocks_[x].get("SampleTime", "-1")).strip() in ("-1", "")]
            if len(rates) == 1 and loose:
                (P, _o), = rates
                if P != 1:
                    x = sorted(timed)[0]
                    raise FloatError("UNSUPPORTED", "design.blocks.%s.SampleTime" % x,
                                     "block %s has its own sample time %g while Inport %s inherits its sample time "
                                     "(base step 1): Simulink resolves the inheriting blocks' rates from the design "
                                     "(recorded: a block at %g holds its output over base steps, or an Outport "
                                     "follows it at %g), which the floating-point path does not model; give every "
                                     "Inport SampleTime %g to run the whole design at that period"
                                     % (x, P, loose[0], P, P, P))
        lens = {len(v) for _t, v in ins.values()}
        n = req.get("nsteps")
        if stop is not None:
            # a single-rate design runs at its one period up to stop_time (the shortest input does not decide)
            if n is not None:
                raise FloatError("BAD_PARAM", "stop_time", "give nsteps or stop_time, not both")
            if dti_period is not None:
                P, o = dti_period, 0
                next_hit = (stop // P + 1) * P
                # R2026b includes the nominal decimal tenth at the recorded 0.1-s
                # integrator boundary (e.g. stop 0.3). Its update still uses binary64 T.
                if P == Fraction(0.1) and stop == Fraction(float(Fraction(stop // P + 1, 10))):
                    stop = next_hit
                stop = fxmultirate.grid_stop(stop, P)
                if stop < next_hit and stop % P and next_hit - stop <= next_hit * _DTI_GRID_REL_MARGIN:
                    raise FloatError("UNSUPPORTED_RATE", "stop_time", "stop_time is just below a signal hit; its "
                                     "inclusion under the native solver tolerance is not resolved")
            else:
                # the timed blocks of the period check above: a constant-derived block at its own period does not
                # set the design's step (its value is held; the design runs at the base step)
                per = list(timed.values()) if timed is not None else \
                    [_st_parse(design["blocks"][x], x, inport=x in ins) for x in design["blocks"]
                     if not any(ch in x for ch in "\x1d\x1e\x1f")]
                P, o = next((r for r in per if r is not None), (1, 0))
                if any(r is not None and r[1] for r in per):
                    raise FloatError("UNSUPPORTED_RATE", "stop_time", "an Inport sample-time offset with stop_time on "
                                     "the floating-point path is not recorded")
            period = P
            stop = fxmultirate.grid_stop(stop, P, o)
            n = int((stop - o) // P) + 1 if stop >= o else 0
            short = sorted(x for x, (_t, v) in ins.items() if len(v) < n)
            if short:
                raise FloatError("BAD_INPUT", "inputs." + short[0], "input %s has %d samples; period %s up to "
                                 "stop_time %s needs %d" % (short[0], len(ins[short[0]][1]), P, stop, n))
        elif n is None:
            n = min(lens) if lens else None
        if n == 0 and ins and 0 in lens:
            raise FloatError("BAD_INPUT", "inputs." + min(x for x in ins if not ins[x][1]), "an input has no samples")
        if n is None and req.get("nsteps") is None:
            raise FloatError("MISSING_FIELD", "nsteps", "nsteps is required when the design has no Inport")
        if not isinstance(n, int) or n < 1:
            raise FloatError("BAD_PARAM", "nsteps", "nsteps %r: a whole number of steps from 1 is required" % (n,))
    return clocked, stop, n, period


def _multirate(design):
    """Blocks at different sample times (the fixed-point engine's test, fxgraph_lib._block_rates_differ: explicit
    periods that differ, or an offset on a block other than an Inport)."""
    import fxgraph_lib as _G
    bl = {n: b for n, b in design["blocks"].items() if isinstance(b, dict)}
    return _G._block_rates_differ({n: b.get("type") for n, b in bl.items()}, bl, list(bl)) or \
        _rate_meet(design) is not None


# the recorded shape in which Inports of one period and different offsets meet at a block (recordings R2026b,
# SingleTasking: Inports at 2 and [2 1] into a Sum, Product, Switch, MinMax or Relational Operator; the block and
# its Outport compile to [1 0] and read each input as held since its last hit, 0 before the first)
HELD_MEET_CLASSES = ("Sum", "Product", "Switch", "MinMax", "RelationalOperator")
HELD_MEET_RATES = ((Fraction(2), Fraction(0)), (Fraction(2), Fraction(1)))


def _rate_meet(design):
    """The first block whose inputs carry one period at different offsets (Inports at 2 and [2 1] into one block),
    as (block, [(port, source, (period, offset)) ...]); None when no such block. Simulink compiles that block at a
    base rate of its own (the fixed-point engine's multirate test counts Inport offsets the same way)."""
    blocks, lines = design.get("blocks") or {}, design.get("lines") or []
    src = {}
    for ln in lines:
        if not isinstance(ln, dict) or ln.get("dst") not in blocks or ln.get("src") not in blocks:
            return None
        try:
            src.setdefault(ln["dst"], {})[int(ln.get("dport", 1))] = ln["src"]
        except (TypeError, ValueError):
            return None
    rate, todo = {}, [n for n in blocks if isinstance(blocks[n], dict)]
    try:
        for n in list(todo):
            if blocks[n].get("type") == "Inport":
                rate[n] = _st_parse(blocks[n], n, inport=True) or (Fraction(1), Fraction(0))
                todo.remove(n)
            elif blocks[n].get("type") == "Constant":
                rate[n] = None
                todo.remove(n)
        while todo:
            progress = False
            for n in list(todo):
                ins = [(k, src[n][k]) for k in sorted(src.get(n, {}))]
                if not all(s_ in rate for _k, s_ in ins):
                    continue
                todo.remove(n)
                progress = True
                own = None if any(ch in n for ch in "\x1d\x1e\x1f") else _st_parse(blocks[n], n)
                rin = [(k, s_, rate[s_]) for k, s_ in ins if rate[s_] is not None]
                if own is None and len({r for _k, _s, r in rin}) > 1:
                    if len({r[0] for _k, _s, r in rin}) == 1:
                        return n, rin
                    return None   # (periods that differ: the multirate path's own checks)
                rate[n] = own if own is not None else (rin[0][2] if rin else None)
            if not progress:
                return None
    except FloatError:
        return None   # (the run's own checks report a malformed sample time)
    return None


HELD_STATELESS = ("Gain", "Sum", "Product", "Abs", "UnaryMinus", "DataTypeConversion", "MinMax")
# blocks with exactly one input port (a line into port 2 of these does not exist in Simulink)
FLOAT_BLOCKS = ("Inport", "Outport", "Constant", "DataTypeConversion", "Gain", "Sum", "Product", "Abs", "UnaryMinus",
                "MinMax", "Switch", "Prelookup", "InterpolationUsingPrelookup", "DirectLookupND") + LOOKUPS


def _entry_checks(design, ins):
    """What Simulink stops on before it runs, checked at the float path's entry as on the fixed-point path -- an
    unknown block parameter (PortDimensions on an Interpolation Using Prelookup, Simulink:Commands:ParamUnknown),
    and an Inport whose declared data type is not the type of the data given for it (double data into a single
    Inport, Simulink:DataType:InputPortDataTypeMismatch; the port does not convert)."""
    import fxgraph_lib as _G
    for i, ln in enumerate(design.get("lines") or []):
        # the source port must exist on the source block: one output, a Prelookup's two (index, fraction), a state
        # port on the blocks that have one
        src_b = design["blocks"].get(ln.get("src")) if isinstance(ln, dict) else None
        if not isinstance(src_b, dict):
            continue
        sp = str(ln.get("sport", 1)).strip()
        kind = src_b.get("type")
        try:
            spn = int(sp)
        except ValueError:
            spn = None
        # a state port exists only where the block shows it (a Discrete-Time Integrator with ShowStatePort on)
        ok = spn == 1 or (spn == 2 and kind in ("Prelookup", "Demux", "If")) or (spn is not None and spn >= 2 and kind
                                                                                in ("Demux", "If")) or \
            (sp.lower() == "state" and kind == "DiscreteIntegrator" and
             str(src_b.get("ShowStatePort", "off")).strip() == "on")
        if not ok and spn == 2 and (kind == "HDLNCO" or (kind == "ComplexToRealImag" and str(
                src_b.get("Output", "Real and imag")).strip() == "Real and imag")):
            # independent review / NCO check set (native runs: 14 of 16 such designs run): a legal multi-output block
            # reaching the floating-point path (e.g. a back-propagated or double neighbour) is not a malformed request;
            # the floating-point path has no complex signals or HDL NCO outputs
            raise FloatError("UNSUPPORTED", "design.blocks.%s" % ln.get("src"), "output port 2 of %s %s on the "
                             "floating-point path (e.g. after a back-propagated or double neighbour type) is not "
                             "supported; give the neighbouring blocks explicit fixed-point output types"
                             % (kind, ln.get("src")))
        if not ok:
            raise FloatError("BAD_CONNECTION", "design.lines[%d]" % i, "%s %s has no output port %s"
                             % (kind, ln.get("src"), sp))
        dst_b = design["blocks"].get(ln.get("dst"))
        if isinstance(dst_b, dict) and dst_b.get("type") in SINGLE_INPUT_BLOCKS:
            try:
                dpn = int(str(ln.get("dport", 1)).strip())
            except ValueError:
                dpn = None
            if dpn != 1:
                raise FloatError("BAD_CONNECTION", "design.lines[%d]" % i, "%s %s has no input port %s"
                                 % (dst_b.get("type"), ln.get("dst"), ln.get("dport")))
    for n, b in design["blocks"].items():
        if not isinstance(b, dict) or any(ch in n for ch in _G.RESERVED_CHARS):
            continue
        bt, where = b.get("type"), "design.blocks." + n
        for k, v in b.items():
            if bt not in FLOAT_BLOCKS or k == "type" or k.startswith("_"):
                # (only the blocks the float path runs, whose parameter names are the fixed-point engine's registry;
                # another block type is refused by in_domain, or answered by the fixed-point engine and its checks)
                continue
            try:
                _G._check_params(bt, {k: v}, where)
            except _G.GraphError as e:
                if bt in ("Constant", "DataTypeConversion", "Abs"):
                    raise FloatError(e.code, e.where, e.message) from e
                if e.code == "BAD_PARAM" and (e.message.startswith("unknown parameter") or
                                              " is not a parameter of " in e.message):
                    raise FloatError(e.code, e.where, e.message + " (Simulink:Commands:ParamUnknown)")
        if bt == "Inport" and n in ins and "PortDimensions" in b:
            import fxvector
            if fxvector._dims2(b, n)[0] != 1:
                raise FloatError("UNSUPPORTED", where + ".PortDimensions",
                                 "This vector Inport cannot be simulated as a scalar on the floating-point path")
        if bt == "Inport" and n in ins and "OutDataTypeStr" in b:
            dt = str(b["OutDataTypeStr"]).strip()
            if dt.startswith("Inherit"):
                continue
            try:
                want = parse_type(dt)
            except FloatError:
                continue   # (a type the float path does not read: the path that answers checks it)
            got = ins[n][0]
            if want != got:
                raise FloatError("TYPE_MISMATCH", where + ".OutDataTypeStr", "Inport %s declares %s but its input "
                                 "data is %s (a port does not convert: Simulink reports a data type mismatch, "
                                 "InputPortDataTypeMismatch); give the input as %s or leave OutDataTypeStr out"
                                 % (n, tname(want), tname(got), tname(want)))
