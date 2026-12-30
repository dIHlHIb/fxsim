"""Periods measured for ordinary floating compositions."""
from fractions import Fraction
import re
import fxgraph_lib as G

TIMED_PERIODS = (1., .1, .01, .001, 1/8000, 1/48000)
PERIODS = TIMED_PERIODS + (1/2000,)
RATE_EXTRA = (1/2000, 1/44100)
NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
def require(condition, where, message):
    if not condition:
        raise G.GraphError("UNSUPPORTED", where, message)


def clock(literal, where, kind=None):
    try:
        x = float(Fraction(literal)) if isinstance(literal, str) and len(literal) <= 64 and re.fullmatch(
            NUMBER+r"(?:/[1-9][0-9]*)?", literal) else None
    except (ValueError, ZeroDivisionError, OverflowError):
        x = None
    if kind == "RateLimiter" and x in RATE_EXTRA:
        return x
    require(x in PERIODS, where, "Use period 1, 0.1, 0.01, 0.001, 1/8000 or 1/48000")
    return x
