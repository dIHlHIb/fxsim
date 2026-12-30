"""The exponent of a number, exactly. math.log2 gives 3.0 for 7.999999999999999, the double before 8, and a fraction length taken from it is one too small: a Biquad coefficient of that
value was stored as 8 where Simulink stores the largest code of one bit more (the original, 28 December 2026)."""
from fractions import Fraction


def floor(v):
    """the largest k with 2**k <= v, v > 0"""
    v = Fraction(v)
    k = v.numerator.bit_length() - v.denominator.bit_length()
    return k if Fraction(2) ** k <= v else k - 1


def whole(v):
    """whether v is a power of two"""
    return v > 0 and Fraction(v) == Fraction(2) ** floor(v)


def ceil(v):
    return floor(v) + (not whole(v))
