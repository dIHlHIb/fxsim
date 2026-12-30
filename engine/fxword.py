"""Scalar real words for the feed-forward floating path. Fixed values are stored codes."""
import math
import platform
import re
import struct
from fractions import Fraction

import fxfloat

D, S, B = "double", "single", "boolean"
FLOAT = (D, S)
ROUND = ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest")
# the words are those of Simulink on Windows, on whatever machine fxsim runs: the branches for a Mac are held shut by this one name (FX116, F09)
ARM = False


class Outside(ValueError):
    """No recorded rule. Keep the earlier refusal."""


def require(test):
    if not test:
        raise Outside()


def grid(t):
    m = re.fullmatch(r"fixdt\(([01]),([1-9][0-9]?),(-?[0-9]{1,2})\)", t)
    require(m)
    sign, width, frac = map(int, m.groups())
    require(width in (8, 12, 16, 24, 32, 56, 63, 64) and -2 <= frac <= 10)
    return sign, width, frac


def rails(t):
    s, w, _ = grid(t)
    return -(s << (w-1)), (1 << (w-s))-1


def word(x, t):
    return struct.pack(">d" if t == D else ">f", x).hex()


def from_word(h, t):
    require(isinstance(h, str) and re.fullmatch("[a-fA-F0-9]{%d}" % (16 if t == D else 8), h))
    x = struct.unpack(">d" if t == D else ">f", bytes.fromhex(h))[0]
    require(word(x, t) == h.lower())  # no silently quieted payloads
    if math.isnan(x):
        require(int(h, 16) & (1 << (51 if t == D else 22)))
    return x


def floating(x, t):
    """Single nearest-even rounding, including subnormals and signed underflow."""
    require(t in FLOAT)
    if isinstance(x, float):
        if t == D:
            return x
        try:
            return struct.unpack(">f", struct.pack(">f", x))[0]
        except OverflowError:
            return math.copysign(math.inf, x)
    if not x:
        return 0.0
    if x < 0:
        return -floating(-x, t)
    p, emin, emax = (53, -1022, 1023) if t == D else (24, -126, 127)
    a, b = x.numerator, x.denominator
    e = a.bit_length() - b.bit_length()
    e -= int((a << max(-e, 0)) < (b << max(e, 0)))
    k = max(e, emin) - p + 1
    q, r = divmod(a << max(-k, 0), b << max(k, 0))
    denominator = b << max(k, 0)
    q += int(2*r > denominator or (2*r == denominator and q & 1))
    return math.inf if q.bit_length()-1+k > emax else math.ldexp(q, k)


def integer(q, mode):
    if mode == "Floor":
        return math.floor(q)
    if mode == "Ceiling":
        return math.ceil(q)
    if mode in ("Zero", "Simplest"):
        return int(q)
    if mode == "Convergent":
        return round(q)
    if mode == "Nearest":
        return math.floor(q + Fraction(1, 2))
    require(mode == "Round")
    return (1 if q >= 0 else -1) * math.floor(abs(q) + Fraction(1, 2))


def real(x, t, stored=False):
    if t in FLOAT:
        return x
    if stored or t in (B, "uint8"):
        return Fraction(x)
    return x * Fraction(2) ** -grid(t)[2]


def cast(x, to, p, stored=False, kind=None):
    if to in FLOAT:
        return floating(x, to)
    s, w, f = grid(to)
    require(w in (8, 12, 16))
    lo, hi = rails(to)
    sat = p["SaturateOnIntegerOverflow"] == "on"
    if math.isnan(x):
        return 0
    if math.isinf(x):
        return (lo if x < 0 else hi) if sat else 0
    if f < 0 and x and isinstance(x, float) and not stored and fxfloat.falls(x, f, kind):
        raise Outside("scaled under the smallest normal number of its type on its way into %s" % (to,))
    z = integer(Fraction(x) * Fraction(2) ** (0 if stored else f), p["RndMeth"])
    return min(hi, max(lo, z)) if sat else (z-lo) % (1 << w) + lo


def wide(types):
    return D if D in types else S


def binary(a, b, op, t):
    if math.isnan(a):
        return a
    if math.isnan(b):
        return b
    if op == "+":
        v = a+b
    elif op == "-":
        v = a-b
    elif op == "*":
        v = a*b
    else:
        require(op == "/")
        if b == 0:
            v = math.copysign(math.inf, a * math.copysign(1, b)) if a else math.nan
        elif t == S and a and math.isfinite(a) and math.isfinite(b):
            return floating(Fraction(a)/Fraction(b), t)
        else:
            v = a/b
    if math.isnan(v):
        # Invalid arithmetic is host-specific. Only this execution host was recorded.
        require(ARM)
        return math.copysign(math.nan, 1)
    return floating(v, t)
