"""A Constant block's Value written as a scalar MATLAB expression with class casts: + - * / ^, unary minus, brackets,
int8 .. int32, uint8 .. uint32, double, single, logical, pi, true, false.

value(text) -> (number, class) or None when the expression is outside what the native records cover. MATLAB's own
arithmetic: double is IEEE; single only by its cast, single(1/3), not as an operand; an integer class with
a double or with its own class computes in double, then rounds to nearest (a half away from zero) and saturates into the
class; a cast rounds and saturates the same way, an infinity to the end of the class. Of a division by 0 only
a positive number by a zero of an integer class is recorded: the end of the class; the others are refused.
Where the last bit of the double decides that rounding (a sum one step below a half) the original follows no one rule that was found, 30 December 2026: refused."""
import ast
import math
import re
from fxpattern import Late
import struct
from fractions import Fraction

INT = {"%sint%d" % (u, w): (0, (1 << w) - 1) if u else (-(1 << (w - 1)), (1 << (w - 1)) - 1)
       for u in ("", "u") for w in (8, 16, 32)}
CASTS = tuple(INT) + ("double", "single", "logical")
_TOKENS = Late(r"\s*(?:(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?(?![\w.])|(?:%s)(?=\s*\()|(?:pi|true|false)\b|[-+*/^()])"
                     % "|".join(sorted(CASTS, key=len, reverse=True)))


class _Refuse(Exception):
    pass


def _single(x):
    if math.isfinite(x):
        try:
            return struct.unpack(">f", struct.pack(">f", x))[0]
        except OverflowError:
            pass
    raise _Refuse


def _clip(v, k):
    lo, hi = INT[k]
    if v != v:
        return 0
    if math.isinf(v):
        return hi if v > 0 else lo
    n = math.floor(abs(Fraction(v)) + Fraction(1, 2))
    return min(max(n if v > 0 else -n, lo), hi)


def _cast(v, k):
    if k in INT:
        return _clip(v, k), k
    if k == "logical":
        if v != v:
            raise _Refuse
        return float(v != 0), k
    return (_single(v) if k == "single" else v), k


def _op(a, o, b):
    (x, ka), (y, kb) = ((float(v), "double" if k == "logical" else k) for v, k in (a, b))
    ints = {k for k in (ka, kb) if k in INT}
    if len(ints) > 1 or ints and ("single" in (ka, kb) or "logical" in (a[1], b[1]) or o == "/" and y == 0 and (x <= 0 or kb not in INT)):
        raise _Refuse   # Simulink stops or was not recorded
    if "single" in (ka, kb):
        # whether MATLAB turns a double operand into single before the operation is not recorded, and the last bit differs
        raise _Refuse
    if o == "^":
        # whole numbers with an exact result only
        if ints or x != int(x) or y != int(y) or not 0 <= y <= 64 or abs(int(x) ** int(y)) > 1 << 53:
            raise _Refuse
        v = x if x == 0 and int(y) % 2 else float(int(x) ** int(y))   # ((-0)^1 and (-0)^3 are -0)
    elif o == "/" and y == 0:
        v = math.nan if x == 0 or x != x else math.copysign(math.inf, x) * math.copysign(1.0, y)
    else:
        v = x + y if o == "+" else x - y if o == "-" else x * y if o == "*" else x / y
    if ints:
        k = ints.pop()
        if math.isfinite(v):   # (so x, y are finite, and y is no 0 below a /)
            p, q = Fraction(x), Fraction(y)
            if _clip(p + q if o == "+" else p - q if o == "-" else p * q if o == "*" else p / q, k) != _clip(v, k):
                raise _Refuse
        return _clip(v, k), k
    return v, "double"


_OPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "^"}


def _eval(n):
    if isinstance(n, ast.Constant) and type(n.value) in (int, float) and math.isfinite(n.value):
        return float(n.value), "double"
    if isinstance(n, ast.Name):
        return (math.pi, "double") if n.id == "pi" else (float(n.id == "true"), "logical")
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in CASTS and len(n.args) == 1:
        return _cast(float(_eval(n.args[0])[0]), n.func.id)
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        v, k = _eval(n.operand)
        if k == "logical" and not v and isinstance(n.op, ast.USub):
            raise _Refuse   # (-false: 0 or -0 is not recorded)
        k = "double" if k == "logical" else k
        if isinstance(n.op, ast.UAdd):
            return v, k
        return (_clip(-float(v), k), k) if k in INT else (-v, k)
    if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
        if isinstance(n.op, ast.Pow) and any(isinstance(m, ast.BinOp) and isinstance(m.op, ast.Pow)
                                             for m in (n.left, n.right)):
            raise _Refuse   # a^b^c groups from the left in MATLAB
        return _op(_eval(n.left), _OPS[type(n.op)], _eval(n.right))
    raise _Refuse


def value(text):
    t = str(text).strip()
    if len(t) > 200 or "\n" in t or "\r" in t or not re.search(r"(?:%s)\s*\(" % "|".join(CASTS), t):
        return None
    at, ended = 0, False
    while at < len(t):
        m = _TOKENS.match(t, at)
        if not m:
            return None
        at, w = m.end(), m.group().strip()
        operand = w == "(" or w[0].isalnum() or w[0] == "."
        if operand and ended and not (w == "(" and w_ in CASTS):
            return None   # two numbers side by side ('1 2', '(3)4') are a MATLAB syntax error
        ended, w_ = w == ")" or (operand and w != "("), w
    s = re.sub(r"\s+", "", t)
    if "**" in s or "//" in s or "^-" in s or "^+" in s:
        return None
    s = re.sub(r"(?<![\w.])0+(?=\d)", "", s)   # MATLAB reads 007 as 7
    try:
        v, k = _eval(ast.parse(s.replace("^", "**"), mode="eval").body)
    except (_Refuse, SyntaxError, ValueError, OverflowError, RecursionError, MemoryError):
        return None
    return None if v != v or math.isinf(v) else (v, k)


def singles(design):
    """design with every inherited-type Constant whose Value is an expression of class single written as that number
    and type (the floating-point path reads plain numbers); any other design unchanged"""
    import fxgraph_lib
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict) or not fxgraph_lib.NEW_RULES[0]:
        return design
    new = {}
    for n, b in blocks.items():
        if isinstance(b, dict) and b.get("type") == "Constant" and isinstance(b.get("Value"), str) and \
                "single" in b["Value"] and str(b.get("OutDataTypeStr", "")).strip() in (
                    "", "Inherit: Inherit from 'Constant value'"):
            r = value(b["Value"])
            if r is not None and r[1] == "single":
                new[n] = dict(b, Value=repr(r[0]), OutDataTypeStr="single")
    return dict(design, blocks=dict(blocks, **new)) if new else design
