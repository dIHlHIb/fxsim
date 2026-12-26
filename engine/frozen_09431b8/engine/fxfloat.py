""
import math
import struct
from fractions import Fraction

DOUBLE = "double"
SINGLE = "single"
FLOAT_TYPES = (DOUBLE, SINGLE)


def _nan_word(x):
    return int.from_bytes(struct.pack(">d", x), "big")


def _double_word(word):
    return struct.unpack(">d", word.to_bytes(8, "big"))[0]


def quiet_nan(x):
    ""
    return _double_word(_nan_word(x) | (1 << 51))


def from_hex(text, t):
    raw = bytes.fromhex(text)
    if t == SINGLE and len(raw) == 4:
        word = int.from_bytes(raw, "big")
        if (word & 0x7fffffff) > 0x7f800000:


            return _double_word(((word >> 31) << 63) | (0x7ff << 52) | ((word & 0x7fffff) << 29))
    return struct.unpack(">f" if t == SINGLE else ">d", raw)[0]


def to_single(x):
    ""
    if math.isnan(x):

        return _double_word((_nan_word(x) | (1 << 51)) & ~((1 << 29) - 1))
    if math.isinf(x):
        return x
    try:
        return struct.unpack("<f", struct.pack("<f", x))[0]
    except OverflowError:
        return math.copysign(math.inf, x)


def bits(x, t):
    ""
    if t == DOUBLE:
        return "%016x" % struct.unpack("<Q", struct.pack("<d", x))[0]
    if math.isnan(x):
        word = _nan_word(x)
        return "%08x" % (((word >> 63) << 31) | 0x7f800000 | ((word >> 29) & 0x7fffff))
    return "%08x" % struct.unpack("<I", struct.pack("<f", to_single(x)))[0]


def fixed_to_float(n, f, t):
    ""
    q = Fraction(n) / (Fraction(2) ** f) if f >= 0 else Fraction(n) * (Fraction(2) ** -f)
    if t == SINGLE:
        return _fraction_to_single(q)
    return float(q)


def _fraction_to_single(q):
    ""
    if q == 0:
        return 0.0
    sign = -1 if q < 0 else 1
    a = abs(q)
    e = a.numerator.bit_length() - a.denominator.bit_length()
    if Fraction(2) ** e > a:
        e -= 1
    e = max(e, -126)
    scale = Fraction(2) ** (23 - e)
    m = a * scale
    mi = _round(m, "Convergent")
    if mi >= (1 << 24):
        mi //= 2
        e += 1
    if e > 127:
        return sign * math.inf
    return sign * math.ldexp(float(mi), e - 23)


ROUNDINGS = ("Floor", "Ceiling", "Zero", "Nearest", "Convergent", "Round", "Simplest")


def _round(q, rnd):
    ""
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
    if rnd == "Nearest":
        return fl + 1 if d >= half else fl
    if rnd == "Round":
        if d == half:
            return fl + 1 if q > 0 else fl
        return fl + 1 if d > half else fl
    if rnd == "Convergent":
        if d == half:
            return fl if fl % 2 == 0 else fl + 1
        return fl + 1 if d > half else fl
    raise ValueError("rounding %r is not defined for a float input" % rnd)


def float_to_fixed(x, s, w, f, rnd, saturate):
    ""
    if math.isnan(x) or math.isinf(x):
        raise ValueError("a non-finite value (%r) into a fixed-point type: not recorded" % x)
    q = Fraction(x) * (Fraction(2) ** f) if f >= 0 else Fraction(x) / (Fraction(2) ** -f)
    n = _round(q, rnd)
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    if lo <= n <= hi:
        return n
    if saturate:
        return min(max(n, lo), hi)
    n &= (1 << w) - 1
    return n - (1 << w) if s and n >= 1 << (w - 1) else n


POS_NAN = struct.unpack("<d", struct.pack("<Q", 0x7FF8000000000000))[0]


def nan_in(*xs):
    ""
    for x in xs:
        if math.isnan(x):
            return quiet_nan(x)
    return None


def neg(x):
    ""
    return x if math.isnan(x) else -x


def sub(a, b, t):
    ""
    n = nan_in(a, b)
    r = n if n is not None else a - b
    return to_single(r) if t == SINGLE else r


def add(a, b, t):
    ""
    n = nan_in(a, b)
    r = n if n is not None else a + b
    return to_single(r) if t == SINGLE else r


def mul(a, b, t):
    ""
    n = nan_in(a, b)
    r = n if n is not None else a * b
    return to_single(r) if t == SINGLE else r


def div(a, b, t):
    ""
    n = nan_in(a, b)
    if n is not None:
        r = n
    elif b == 0:
        r = -POS_NAN if a == 0 else math.copysign(math.inf, a) * math.copysign(1.0, b)
    else:
        r = a / b
    return to_single(r) if t == SINGLE else r
