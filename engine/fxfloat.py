"""IEEE binary32, binary64 and exact-rational helpers for supported floating-point signal paths."""
import math
import struct
from fractions import Fraction

# fxexport's hook into fxfloatsim: a set receives the name of every block whose output holds a NaN sample during the request's own
# simulation (None: off; type passes on synthetic zeros are not watched)
NAN_WATCH = None

DOUBLE = "double"
SINGLE = "single"
FLOAT_TYPES = (DOUBLE, SINGLE)


# Dispatch only needs these tests. Keep the scalar interpreter out of fixed runs.
BACKPROP = "Inherit: Inherit via back propagation"
CONST_VALUE_TYPE = "Inherit: Inherit from 'Constant value'"
SINGLE_INPUT_BLOCKS = ("UnitDelay", "Gain", "Abs", "UnaryMinus", "DataTypeConversion", "Saturation", "Outport",
                       "Sqrt", "Signum")
DLUT_INHERIT = "Inherit: Inherit from 'Table data'"


def dlut_double(b):
    """A Direct Lookup Table (n-D) whose table type is inherited from the Table parameter: a numeric Table is double,
    so the block's output is double (recordings dlut1_tab_inherit_*, dlut2_tab_inherit_*: compiled double)."""
    return isinstance(b, dict) and b.get("type") == "DirectLookupND" and \
        str(b.get("TableDataTypeStr", DLUT_INHERIT)).strip() == DLUT_INHERIT


def looks_float(req, design):
    """True when the request has a floating-point input or a block names double / single (or a Constant / a Data Type
    Conversion takes its library default, which can be double): only then is the float path tried."""
    for v in (req.get("inputs") or {}).values():
        if isinstance(v, dict) and v.get("type") in FLOAT_TYPES:
            return True
    for b in design.get("blocks", {}).values():
        if not isinstance(b, dict):
            continue
        for k in ("OutDataTypeStr", "ParamDataTypeStr"):
            if str(b.get(k, "")).strip() in FLOAT_TYPES:
                return True
        if b.get("type") == "Constant" and b.get("OutDataTypeStr") == CONST_VALUE_TYPE:
            return True
        if b.get("type") in ("Constant", "DataTypeConversion") and "OutDataTypeStr" not in b:
            return True
        if dlut_double(b):
            return True   # (a Direct Lookup Table with an inherited table type is double)
        if str(b.get("OutDataTypeStr", "")).strip() == BACKPROP:
            return True
    return False


def integrator_weight(gain, period, trapezoidal):
    """Halve the binary64 period before the product, then let the caller cast."""
    t = float(period)
    return gain * (t / 2 if trapezoidal else t)


def _nan_word(x):
    return int.from_bytes(struct.pack(">d", x), "big")


def _double_word(word):
    return struct.unpack(">d", word.to_bytes(8, "big"))[0]


def quiet_nan(x):
    """Set the quiet bit without changing sign or payload."""
    return _double_word(_nan_word(x) | (1 << 51))


def from_hex(text, t):
    raw = bytes.fromhex(text)
    if t == SINGLE and len(raw) == 4:
        word = int.from_bytes(raw, "big")
        if (word & 0x7fffffff) > 0x7f800000:
            # Transport the single word in a double without executing a hardware cast:
            # a cast may quiet a signaling NaN, even when the block only selects a wire.
            return _double_word(((word >> 31) << 63) | (0x7ff << 52) | ((word & 0x7fffff) << 29))
    return struct.unpack(">f" if t == SINGLE else ">d", raw)[0]


def to_single(x):
    """x rounded to IEEE binary32 (round to nearest, ties to even), returned as a Python float."""
    if math.isnan(x):
        # A real precision conversion quiets NaNs and drops the low 29 payload bits.
        return _double_word((_nan_word(x) | (1 << 51)) & ~((1 << 29) - 1))
    if math.isinf(x):
        return x
    try:
        return struct.unpack("<f", struct.pack("<f", x))[0]
    except OverflowError:   # beyond the largest single: +-Inf, as IEEE round-to-nearest gives
        return math.copysign(math.inf, x)


def bits(x, t):
    """Serialize an already-typed value, preserving zero sign and NaN sign, quiet bit and payload."""
    if t == DOUBLE:
        return "%016x" % struct.unpack("<Q", struct.pack("<d", x))[0]
    if math.isnan(x):
        word = _nan_word(x)
        return "%08x" % (((word >> 63) << 31) | 0x7f800000 | ((word >> 29) & 0x7fffff))
    return "%08x" % struct.unpack("<I", struct.pack("<f", to_single(x)))[0]


def fixed_to_float(n, f, t):
    """The stored integer n with fraction length f as a float of type t: n * 2^-f rounded once (to nearest even) into
    the float format -- exact while the value has at most 53 (double) / 24 (single) significant bits."""
    if -100 <= f <= 100 and (-0x1000000 <= n <= 0x1000000 or t != SINGLE and -(1 << 200) < n < 1 << 200):
        # float(n) is the one rounding (nearest, ties to even; none at all up to 24 bits), and the power of two keeps the number normal: exact
        return float(n) * 2.0 ** -f
    q = Fraction(n) / (Fraction(2) ** f) if f >= 0 else Fraction(n) * (Fraction(2) ** -f)
    if t == SINGLE:
        return _fraction_to_single(q)
    return float(q)   # Python's float(Fraction) is correctly rounded (nearest, ties to even)


def _fraction_to_single(q):
    """q rounded once (nearest, ties to even) to binary32 -- not via double, which would round twice."""
    if q == 0:
        return 0.0
    sign = -1 if q < 0 else 1
    a = abs(q)
    e = a.numerator.bit_length() - a.denominator.bit_length()
    if Fraction(2) ** e > a:
        e -= 1
    e = max(e, -126)                                  # subnormals keep the minimum exponent
    scale = Fraction(2) ** (23 - e)
    m = a * scale
    mi = _round(m, "Convergent")
    if mi >= (1 << 24):                               # rounding carried into the next binade
        mi //= 2
        e += 1
    if e > 127:
        return sign * math.inf
    return sign * math.ldexp(float(mi), e - 23)


ROUNDINGS = ("Floor", "Ceiling", "Zero", "Nearest", "Convergent", "Round", "Simplest")


def _round(q, rnd):
    """q (a Fraction) rounded to an integer by the Simulink rounding mode rnd (Simplest: not defined here -- its
    meaning depends on the block, so it is refused by the caller until recorded)."""
    fl = q.numerator // q.denominator
    if q == fl:
        return fl
    if rnd == "Floor":
        return fl
    if rnd == "Ceiling":
        return fl + 1
    if rnd == "Zero":
        return fl if q > 0 else fl + 1
    half = Fraction(1, 2)
    d = q - fl
    if rnd == "Nearest":            # ties toward +inf
        return fl + 1 if d >= half else fl
    if rnd == "Round":              # ties away from zero
        if d == half:
            return fl + 1 if q > 0 else fl
        return fl + 1 if d > half else fl
    if rnd == "Convergent":         # ties to even
        if d == half:
            return fl if fl % 2 == 0 else fl + 1
        return fl + 1 if d > half else fl
    raise ValueError("rounding %r is not defined for a float input" % rnd)


def _nearest(y):
    n = round(y)            # (Python rounds a half to the even integer; the difference to it is exact)
    return n + 1 if y - n == 0.5 else n


# _round for a float: every one exact
_EXACT = {"Floor": math.floor, "Ceiling": math.ceil, "Zero": math.trunc, "Convergent": round, "Nearest": _nearest,
          "Round": lambda y: _nearest(y) if y > 0 else -_nearest(-y)}


LOW = 2.0 ** -126


def falls(x, f, kind=None):
    """Whether a finite x that is not zero lies under the smallest normal number once it is scaled by 2^f, f < 0, on its way into a fixed-point type: what Simulink rounds
    then is not recorded. (With f >= 0 a subnormal x is, single and double, in both signs: plain_zero04 and plain_zero09.) kind: "double" or "single", the type of x; where
    the caller does not know it, a value that a single holds is taken for a single."""
    if f >= 0:
        return False
    y = abs(math.ldexp(x, f))
    if kind is not None:
        return y < (LOW if kind == "single" else 2.0 ** -1022)
    return y < LOW and (y < 2.0 ** -1022 or abs(x) < 2.0 ** 128 and struct.unpack("<f", struct.pack("<f", x))[0] == x)


def float_to_fixed(x, s, w, f, rnd, saturate):
    """A float x into the fixed-point type (s, w, f): the exact value of x rounded to the 2^-f grid by rnd, then
    saturated (saturate) or wrapped into w bits. Returns the stored integer. NaN / Inf raise ValueError: what Simulink
    gives for them is decided by the recordings, not here."""
    if math.isnan(x) or math.isinf(x):
        raise ValueError("a non-finite value (%r) into a fixed-point type: not recorded" % x)
    if x == 0:
        n = 0
    elif type(x) is float and -256 <= f <= 256 and 1e-200 < abs(x) < 1e200 and rnd in _EXACT:   # the scaled number is normal, so scaling is exact, and so are these
        n = _EXACT[rnd](x * 2.0 ** f)
    else:
        n = _round(Fraction(x) * (Fraction(2) ** f) if f >= 0 else Fraction(x) / (Fraction(2) ** -f), rnd)
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    if lo <= n <= hi:
        return n
    if saturate:
        return min(max(n, lo), hi)
    n &= (1 << w) - 1
    return n - (1 << w) if s and n >= 1 << (w - 1) else n


POS_NAN = struct.unpack("<d", struct.pack("<Q", 0x7FF8000000000000))[0]
# The host CPU's default NaN (x86-64: sign set; arm64: sign clear), as Simulink gives for an invalid operation on
# the machine it runs on; here always the one of Windows on x86-64.
HOST_NAN = struct.unpack("<d", struct.pack("<Q", 0xFFF8000000000000))[0]
# the words are those of Simulink on Windows, on whatever machine fxsim runs: the branches for a Mac are held shut by this one name (FX116, F09)
MAC = False


def nan_in(*xs):
    """recordings: NaN follows x86-64 -- a NaN operand propagates with its own sign (the first NaN
    operand), an invalid operation on non-NaN operands (Inf - Inf, 0 * Inf, 0 / 0) gives the host CPU's default NaN
    (x86-64 negative, arm64 positive); a NaN constant is negative on every host.
    Returns the first NaN operand, else None. On an arm64 Mac host (Mac recordings, Product '*/', '**/', '*/*') a
    signalling NaN takes precedence over a quiet one and of two signalling NaNs the second operand's comes out."""
    for x in xs:
        if x != x:
            break
    else:                   # no NaN among them: the platform makes no difference
        return None
    if MAC:
        sig = [x for x in xs if math.isnan(x) and not (_nan_word(x) >> 51) & 1]
        if sig:
            return quiet_nan(sig[-1])
    for x in xs:
        if math.isnan(x):
            return quiet_nan(x)
    return None


def neg(x):
    """Negation (Unary Minus, a leading '-' in a Sum): the sign flips, -0 included, but a NaN is left as it is
    (-(+NaN) is +NaN, -(+0) is -0)."""
    return x if math.isnan(x) else -x


def sub(a, b, t):
    """a - b in type t (a subtraction, not a + (-b): a NaN operand keeps its sign)."""
    n = nan_in(a, b)
    r = n if n is not None else a - b
    return to_single(r) if t == SINGLE else r


def add(a, b, t):
    """a + b in type t (one IEEE rounding; single: the double sum rounded to single -- exact for single operands since
    the double sum of two singles rounds the same as a direct single addition)."""
    n = nan_in(a, b)
    r = n if n is not None else a + b
    return to_single(r) if t == SINGLE else r


def mul(a, b, t):
    """a * b in type t (as add: the double product of two singles is exact, rounding it to single is the single
    product)."""
    n = nan_in(a, b)
    r = n if n is not None else a * b
    return to_single(r) if t == SINGLE else r


def div(a, b, t):
    """a / b in type t, IEEE (x / 0 = +-Inf, 0 / 0 = NaN); single: the double quotient rounded to single (correct
    rounding: double has more than 2 * 24 + 2 bits)."""
    n = nan_in(a, b)
    if n is not None:
        r = n
    elif b == 0:
        r = HOST_NAN if a == 0 else math.copysign(math.inf, a) * math.copysign(1.0, b)
    else:
        r = a / b
    return to_single(r) if t == SINGLE else r
