"""Shared precision for a positive sampled gain, in source and output codes."""
import math
import sys
from fractions import Fraction

from fxsteps import G, require

fc = G.fc


def coefficients(values, t, name):
    """An integer pair (n, f) denotes n * 2**-f. A float uses a binary64 product."""
    require(all(math.isfinite(v) and v >= sys.float_info.min for v in values))
    top = max(values)
    exponent = math.frexp(top)[1]
    f = max(t[1]-t[0], 1-exponent)
    limit = 1 << (f+exponent)
    scaled = Fraction(top) * (1 << f)
    # Equal resolved lanes behave like one scalar, including the one-bit case.
    finer = 2*scaled == 2*limit-1 and all(v == top for v in values)
    if finer:
        f += 1
        limit *= 2
        scaled *= 2
    codes = []
    for v in values:
        a,b = v.as_integer_ratio()
        codes.append(fc._round_quot(a << f,b,"Nearest"))
    peak = max(codes)
    common = min(c & -c for c in codes if c)
    if peak == limit:
        # A carry near the half-code still consumes the full leading bit.
        # At exactly one quarter below the boundary, reduction is allowed.
        capacity = peak if 4*scaled < 4*peak-1 else peak//common
    else:
        # Test the unrounded maximum against the reduced unsigned rail.
        # Even a small excess above 2**32-1 matters before rounding.
        capacity = scaled/common
    if capacity > 0xffffffff:
        return list(values)
    return [(n,f) for n in codes]


def weight(code, factor, out, fm, simplest):
    if isinstance(factor,float):
        product = code*factor
        require(math.isfinite(product))
        a,b = product.as_integer_ratio()
        n = fc._round_quot(a,b,"Zero" if simplest else fm["rm"])
        return fc._overflow(n,*out[:2],fm["om"])
    n,f = factor
    return fc._cast(code*n,f,*out[:2],0,fm)


def scaled_type(g, t, scale):
    """Represent a nonbinary output slope in the existing fxgraph format."""
    require(math.isfinite(scale) and scale >= sys.float_info.min)
    mantissa,e = math.frexp(scale)
    if mantissa != .5:
        g.slope = scale
    return t[0], t[1], 1-e
