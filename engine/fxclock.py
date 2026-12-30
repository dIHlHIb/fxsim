"""Zero-offset synchronous sample clocks. Round each scalar operation to binary64."""
from fractions import Fraction
import math
import re

TOKEN = re.compile(r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?|[-+*/()]')
PRECEDENCE = {"+": 1, "-": 1, "*": 2, "/": 2}


def finite(x):
    if not math.isfinite(x):
        raise ValueError("Nonfinite sample clock")
    return x


def number(text):
    if type(text) in (int, float):
        return finite(float(text))
    if not isinstance(text, str) or not 0 < len(text) <= 200:
        raise ValueError("Expected a short scalar clock")
    tokens = []
    p = 0
    while p < len(text):
        if text[p] in " \t":
            p += 1
            continue
        token = TOKEN.match(text, p)
        if not token:
            raise ValueError("Invalid sample clock token")
        tokens.append(token[0])
        p = token.end()
    tokens.append(None)
    pos = 0

    def parse(level):
        nonlocal pos
        atom = tokens[pos]
        pos += 1
        if atom in ("+", "-"):
            x = parse(3)
            if atom == "-":
                x = -x
        elif atom == "(":
            x = parse(0)
            if tokens[pos] != ")":
                raise ValueError("Missing closing parenthesis")
            pos += 1
        elif atom in (None, ")", "*", "/"):
            raise ValueError("Expected a number")
        else:
            x = finite(float(atom))
        while PRECEDENCE.get(tokens[pos], 0) > level:
            op = tokens[pos]
            pos += 1
            y = parse(PRECEDENCE[op])
            if op == "/" and not y:
                raise ValueError("Zero clock divisor")
            x = finite(x + y if op == "+" else x - y if op == "-" else x * y if op == "*" else x / y)
        return x

    result = parse(0)
    if tokens[pos] is not None:
        raise ValueError("Unexpected sample clock suffix")
    return result


def ordinary(t):
    return 1e-6 <= t <= .25


def legacy(t):
    """Pre-existing scope for untested feedback and histories over 3,000 samples."""
    return t in (.001, .0005, .01, .1, 1/48000, 1/20000, 1.)


def count(period, stop, limit):
    """At most one extra hit within the bounded horizon. Equality excludes it."""
    if not (period > 0 and stop >= 0 and math.isfinite(period) and math.isfinite(stop)):
        raise ValueError("Invalid clock")
    k = 1 + Fraction(stop) // Fraction(period)
    if k > limit:
        raise ValueError("Too many samples")
    hit = k * period
    n = k + (hit - stop < hit * 2.**-45)
    if n > limit:
        raise ValueError("Too many samples")
    return n


def stamps(period, ticks):
    return [str(Fraction(j * period)) for j in range(ticks)]
