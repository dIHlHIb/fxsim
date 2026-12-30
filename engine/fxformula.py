"""A list or a number written as a formula, 0.9*cos(2*pi*(0:255)/256), reckoned into numbers: + - * / ^ and the element-wise ones, brackets, a:b and a:s:b, pi,
sin cos exp log sqrt abs round floor ceil. Asked when the first reading has refused the design as it is written.

Native: a recording, 80 designs whose model held the formula itself: 80 PASS, ten hurt twins 10 FAIL.

Every number carries a bound of its error. What IEEE arithmetic fixes (+ - * / sqrt, whole ranges) has none. Of a sine the last bit may differ from Simulink's own, so
such a number is taken only where it cannot matter: where every value within the bound becomes the same stored word of a written type; else it is refused, with the reason.
roundings are done on exact fractions; a step that leaves the range of double is refused; a range a:s:b is taken where b lies on a step exactly or clearly between two."""
from copy import deepcopy
from fractions import Fraction
import json
import math
import os
import re

import fxgraph_lib as G

# setting -> the setting that says its type
TYPE_OF = {"Table": "TableDataTypeStr", "Coefficients": "CoefDataTypeStr", "Gain": "ParamDataTypeStr", "Value": "OutDataTypeStr",
           "Numerator": "NumCoefDataTypeStr", "Denominator": "DenCoefDataTypeStr", **{"BreakpointsForDimension%d" % i: "BreakpointsForDimension%dDataTypeStr" % i for i in (1, 2, 3)}}
MOST = 4096
_shapes = None
WAYS = ("a formula is read only in the forms that were compared with Simulink, 0.9*cos(2*pi*(0:255)/256), (0:16)*0.25, 0:0.5:8, 0.5*((0:4)/4).^2, [sqrt(2)/2*((0:16)/16)], cos(pi/5) and the like; "
        "this is none of them: write the numbers themselves")
CLOSE = 4   # units in the last place by which two good libraries may differ in a sine, an exponential or a logarithm
_TOKEN = re.compile(r"[ \t]*(?:((?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?)|([A-Za-z][A-Za-z0-9_]*)|(\.\*|\./|\.\^|[-+*/^()\[\],;:]))")
FUNCTIONS = ("sin", "cos", "exp", "log", "sqrt", "abs", "round", "floor", "ceil")


class Not(Exception):
    """no formula of this kind: the first refusal stands"""


class Told(Exception):
    """a formula that is read and refused, with its reason"""


BEYOND = "a step of this formula leaves the range of double, or gives Inf or NaN: write the numbers"
APART = "between two elements of a list stands one comma, a blank or a semicolon"
NEAR = "the end of the range %s lies so near to a step, and not on it, that the number of its elements hangs on a rounding: write whole numbers and multiply, (0:10)*0.1"
WHOLE = 2 ** 53   # (up to here every whole number is a double)


def _ulp(x):
    return math.ulp(x) if math.isfinite(x) else math.inf


def _tokens(text):
    if not text.isascii() or re.search(r"[^ \t!-~]|%", text):   # (a line break in a bracket begins a new row, a % a remark: not read here)
        raise Not
    out, at, end = [], 0, len(text.rstrip())
    while at < end:
        m = _TOKEN.match(text, at)
        if not m or m[1] and re.match(r"\w|\.(?![*/^'])", text[m.end():m.end() + 2] or " "):
            raise Not
        out.append((m[1] and "n" or m[2] and "f" or "s", m[1] or m[2] or m[3], text[at:m.start(m.lastindex)] != "", text[m.end():m.end() + 1].isspace()))
        at = m.end()
    return out


def recorded(text):
    """whether a formula of this shape, its numbers aside, stood in a model that Simulink ran (engine/formula_shapes.json: the shape and one recording). A power is
    a square there and nothing else, and inside brackets no blank stands"""
    global _shapes
    if _shapes is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "formula_shapes.json"), encoding="utf-8") as f:
            _shapes = json.load(f)
    t = _tokens(text)
    if " ".join("n" if k == "n" else x for k, x, _, _ in t) not in _shapes:
        return False
    if any(x in ("^", ".^") and t[i + 1][1] != "2" for i, (_, x, _, _) in enumerate(t[:-1])):
        return False
    return "[" not in text or not re.search(r"[ \t]", text.strip())


class Reader:
    """a value is (rows of (number, bound of its error)); a scalar is one row of one"""
    def __init__(self, text):
        self.t, self.i, self.list = _tokens(text), 0, 0

    def look(self, *signs):
        return self.i < len(self.t) and self.t[self.i][0] == "s" and self.t[self.i][1] in signs

    def take(self):
        self.i += 1
        return self.t[self.i - 1][1]

    def whole(self):
        v = self.range()
        if self.i != len(self.t):
            raise Not
        return v

    def range(self):
        parts = [self.sum()]
        while self.look(":") and len(parts) < 3:
            self.take()
            parts.append(self.sum())
        if len(parts) == 1:
            return parts[0]
        if any(len(p) != 1 or len(p[0]) != 1 or p[0][0][1] for p in parts):
            raise Not
        a, b = parts[0][0][0][0], parts[-1][0][0][0]
        s = parts[1][0][0][0] if len(parts) == 3 else 1.
        if not s or not all(map(math.isfinite, (a, b, s))):
            raise Not
        steps = (Fraction(b) - Fraction(a)) / Fraction(s)   # (of the doubles that stand there)
        if abs(steps) > 2 * MOST:
            raise Not
        if steps.denominator != 1 and abs(steps - round(steps)) <= Fraction(1, 10 ** 6):
            raise Told(NEAR % ":".join("%.17g" % x for x in ((a, s, b) if len(parts) == 3 else (a, b))))
        n = math.floor(steps)
        if n < 0 or n >= MOST:
            raise Not
        exact = a.is_integer() and s.is_integer() and max(abs(a), abs(b)) <= WHOLE
        return [[(a + k * s, 0. if exact else 2 * max(_ulp(a + k * s), _ulp(a), _ulp(b))) for k in range(n + 1)]]

    def ends(self):
        """inside a bracket a blank before a sign that stands close to its number begins the next element"""
        if not self.list or self.i >= len(self.t):
            return False
        k, x, before, after = self.t[self.i]
        return k == "s" and x in "+-" and before and not after

    def sum(self):
        v = self.product()
        while self.look("+", "-") and not self.ends():
            s = self.take()
            v = _each(v, self.product(), (lambda a, b: a + b) if s == "+" else (lambda a, b: a - b), lambda a, e, b, f: e + f)
        return v

    def product(self):
        v = self.sign()
        while self.look("*", "/", ".*", "./"):
            s = self.take()
            w = self.sign()
            one = lambda x: len(x) == 1 and len(x[0]) == 1
            if s == "*" and not (one(v) or one(w)) or s == "/" and not one(w):
                raise Not   # (a product of matrices)
            if s[-1] == "*":
                v = _each(v, w, lambda a, b: a * b, lambda a, e, b, f: abs(a) * f + abs(b) * e + e * f)
            else:
                if any(not b and not f for r in w for b, f in r):
                    raise Told(BEYOND)
                if any(abs(b) <= 2 * f for r in w for b, f in r):
                    raise Not
                v = _each(v, w, lambda a, b: a / b, lambda a, e, b, f: (e + abs(a / b) * f) / (abs(b) - f))
        return v

    def sign(self):
        if self.look("-", "+"):
            s = self.take()
            v = self.sign()
            return [[(-a, e) for a, e in r] for r in v] if s == "-" else v
        return self.power()

    def power(self):
        v = self.atom()
        while self.look("^", ".^"):
            s = self.take()
            minus = self.look("-", "+") and self.take() == "-"   # (2^+2^3 is (2^2)^3: a sign belongs to the number behind it alone)
            w = self.atom()
            if minus:
                w = [[(-b, f) for b, f in r] for r in w]
            if s == "^" and not (len(v) == len(w) == len(v[0]) == len(w[0]) == 1) or any(f or not b.is_integer() or not 0 <= b <= 64 for r in w for b, f in r):
                raise Not
            v = _each(v, w, lambda a, b: a ** int(b), lambda a, e, b, f: (0. if not e and a.is_integer() and abs(a ** int(b)) <= WHOLE else
                                                                         b * max(abs(a) + e, 1e-300) ** (int(b) - 1 if b >= 1 else 0) * e + CLOSE * _ulp(a ** int(b))))
        return v

    def atom(self):
        if self.i >= len(self.t):
            raise Not
        k, x, _, _ = self.t[self.i]
        self.i += 1
        if k == "n":
            if not math.isfinite(float(x)):
                raise Told(BEYOND)
            return [[(float(x), 0.)]]
        if k == "f":
            if x == "pi":
                return [[(math.pi, 0.)]]
            if x not in FUNCTIONS or not self.look("(") or self.list and self.t[self.i][2]:   # (in a list a blank before the bracket parts them)
                raise Not
            self.take()
            held, self.list = self.list, 0
            v = self.range()
            self.list = held
            if not self.look(")"):
                raise Not
            self.take()
            return [[_function(x, a, e) for a, e in r] for r in v]
        if x == "(":
            held, self.list = self.list, 0
            v = self.range()
            self.list = held
            if not self.look(")"):
                raise Not
            self.take()
            return v
        if x == "[":
            held, self.list = self.list, 1
            rows, row, parted = [], [], True
            while not self.look("]"):
                if self.i >= len(self.t):
                    raise Not
                if self.look(";", ","):
                    if not row or parted:   # (nothing stands before it)
                        raise Told(APART)
                    if self.take() == ";":
                        rows.append(row)
                        row = []
                    parted = True
                    continue
                if not parted and not self.t[self.i][2]:
                    raise Told(APART)
                parted = False
                v = self.range()
                if len(v) != 1:
                    raise Not
                row += v[0]
            self.take()
            if parted and rows + row:   # (a separator with nothing behind it)
                raise Told(APART)
            rows.append(row)
            self.list = held
            if not row or len({len(r) for r in rows}) != 1:
                raise Not
            return rows
        raise Not


def _function(name, a, e):
    try:
        if name in ("sin", "cos"):
            v = getattr(math, name)(a)
            return v, 0. if name == "cos" and a == 0 or name == "sin" and a == 0 and not e else e + CLOSE * _ulp(v) + 1e-17 * abs(a)
        if name == "exp":
            v = math.exp(a)
            return v, 0. if a == 0 and not e else v * math.expm1(e) + CLOSE * _ulp(v)
        if name == "log":
            if a == 0 and not e:
                raise Told(BEYOND)
            if a <= e:
                raise Not
            v = math.log(a)
            return v, 0. if a == 1 and not e else e / (a - e) + CLOSE * _ulp(v)
        if name == "sqrt":
            v = math.sqrt(a)
            return v, 0. if not e else e / v + _ulp(v)
        if name == "abs":
            return abs(a), e
        f = {"round": _nearest, "floor": math.floor, "ceil": math.ceil}[name]
        low, high = f(Fraction(a) - Fraction(e)), f(Fraction(a) + Fraction(e))
        if low != high:
            raise Not
        return math.copysign(float(low), a) if not low else float(low), 0.   # (a whole number between two doubles does not come out: a is one)
    except OverflowError:
        raise Told(BEYOND) from None
    except (ValueError, ZeroDivisionError):
        raise Not from None


def _nearest(x):
    """the whole number nearest to an exact fraction, a half away from zero"""
    n = math.floor(abs(x) + Fraction(1, 2))
    return -n if x < 0 else n


def _each(v, w, f, err):
    if len(v) == len(v[0]) == 1:
        v = [[v[0][0]] * len(w[0]) for _ in w]
    if len(w) == len(w[0]) == 1:
        w = [[w[0][0]] * len(v[0]) for _ in v]
    if len(v) != len(w) or len(v[0]) != len(w[0]):
        raise Not
    out = []
    for r, s in zip(v, w):
        row = []
        for (a, e), (b, g) in zip(r, s):
            try:
                x = f(a, b)
                z = err(a, e, b, g)
            except OverflowError:
                raise Told(BEYOND) from None
            if not math.isfinite(x) or not math.isfinite(z):
                raise Told(BEYOND)
            row.append((x, z + _ulp(x) if e or g else z))
        out.append(row)
    return out


def _is(text):
    return isinstance(text, str) and len(text) <= 400 and bool(re.search(r"[A-Za-z]{2,}|\d\s*:|\)\s*\.?[-+*/^]|\]\s*\.?[-+*/^]|[*/^]", text))


def numbers(q, where=""):
    """(the design with its formulas as numbers, [(block, setting, the numbers, the text of the request)]), or None where there is none"""
    out, told = None, []
    for n, b in q["design"]["blocks"].items():
        for k, of in TYPE_OF.items():
            if not _is(b.get(k)):
                continue
            try:
                rows = Reader(b[k]).whole()
            except (Not, RecursionError):
                continue
            except Told as error:
                raise G.GraphError("BAD_PARAM" if str(error) == APART else "UNSUPPORTED", "design.blocks.%s.%s" % (n, k), "%s %r: %s" % (k, b[k][:60], error)) from None
            if not recorded(b[k]):
                if where.startswith("design.blocks.%s.%s" % (n, k)):   # (the first refusal is about this setting)
                    raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, k), "%s %r: %s" % (k, b[k][:60], WAYS))
                continue
            t = _type(b, k, of)
            for r in rows:
                for x, e in r:
                    if e and not (t and _word(Fraction(x) - Fraction(e), t) == _word(Fraction(x) + Fraction(e), t)):
                        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, k), "%s %r is reckoned here, and the last bit of its value %r may differ from Simulink's own; %s" % (
                            k, b[k][:60], x, "with the type %s that bit would change the stored word: write this value as a number" % G._tstr(t) if t else
                            "with a written fixed-point type in %s it cannot matter: write one, or write the numbers" % of))
            out = out or deepcopy(q)
            out["design"]["blocks"][n][k] = repr(rows[0][0][0]) if len(rows) == len(rows[0]) == 1 else "[" + ";".join(" ".join(repr(x) for x, _ in r) for r in rows) + "]"
            told.append((n, k, out["design"]["blocks"][n][k], b[k]))
    return (out, told) if out else None


def _type(b, k, of):
    """the written fixed-point type of a setting, also through 'Same as output'"""
    text = str(b.get(of, "")).strip()
    if text in ("Inherit: Same as output", "") and k == "Table" and b.get("type") != "DirectLookupND":
        text = str(b.get("OutDataTypeStr", "")).strip()
    t = G.fc._named_type(text) if text else None
    return tuple(t) if isinstance(t, tuple) and len(t) == 3 and t != G.BOOL else None


def _word(x, t):
    return math.floor(x * Fraction(2) ** t[2] + Fraction(1, 2))
