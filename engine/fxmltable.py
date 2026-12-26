"""Constant tables in the code of a MATLAB Function block: fi([0.5 0.25],1,16,14), fi(atan(2.^-(0:11))/pi,1,18,17).

MATLAB computes the first argument in double and rounds each element on its own, so fi(V,s,w,f) of a constant row V is the row
[fi(V(1),s,w,f), fi(V(2),s,w,f), ...], which the block language knows. tables() rewrites the text that way and leaves everything else alone: whatever is
not a constant row of plain numbers here keeps the refusal it had. A value that went through a function is used only where one unit in the last places of
the double cannot change the rounded word (libraries differ there)."""
import math
import re

_CALL = re.compile(r"(?<![\w.])(fi|u?int(?:8|16|32))\(")
_NUM = re.compile(r"(?:\d+(?:\.(?![\^*/])\d*)?|\.\d+)(?:[eE][-+]?\d+)?")   # 2.^x is 2 .^ x
_NAME = re.compile(r"[A-Za-z]\w*")
_FN = {"atan": math.atan, "sin": math.sin, "cos": math.cos, "tan": math.tan, "sqrt": math.sqrt, "exp": math.exp, "log2": math.log2, "asin": math.asin,
       "acos": math.acos}
_REST = re.compile(r"\s*,\s*([01])\s*,\s*(\d+)\s*,\s*(-?\d+)\s*")
LIMIT = 1024


class _No(Exception):
    pass


class _Row:
    """one constant expression; a value is a list of doubles (a row), a scalar has one element"""

    def __init__(self, text):
        self.t, self.i, self.used, self.square = text, 0, False, 0

    def gap(self):
        j = self.i
        while self.t[self.i:self.i + 1] in (" ", "\t") and self.t[self.i:self.i + 1]:
            self.i += 1
        return self.i > j

    def at(self, *texts):
        """the next operator, blanks before it skipped; inside [ ] a blank before a sign with none after it ends the element"""
        j = self.i
        blank = self.gap()
        for s in texts:
            if self.t.startswith(s, self.i):
                if self.square and blank and s in ("+", "-") and self.t[self.i + 1:self.i + 2] not in (" ", "\t"):
                    break
                self.i += len(s)
                return s
        self.i = j
        return None

    def each(self, f, a, b):
        if len(a) != 1 and len(b) != 1 and len(a) != len(b):
            raise _No
        n = max(len(a), len(b))
        try:
            out = [f(a[k % len(a)], b[k % len(b)]) for k in range(n)]
        except (ZeroDivisionError, OverflowError, ValueError):
            raise _No
        if any(isinstance(v, complex) or not math.isfinite(v) for v in out):
            raise _No
        return out

    def range(self):
        a = self.sum()
        if self.at(":"):
            b = self.sum()
            step, last = ([1.0], b) if not self.at(":") else (b, self.sum())
            if any(len(x) != 1 or x[0] != int(x[0]) for x in (a, step, last)) or not step[0]:
                raise _No   # whole numbers only: the length of any other range is a matter of rounding
            count = int((last[0] - a[0]) // step[0]) + 1
            if not 1 <= count <= LIMIT:
                raise _No
            return [a[0] + k * step[0] for k in range(count)]
        return a

    def sum(self):
        a = self.product()
        while True:
            s = self.at("+", "-")
            if not s:
                return a
            a = self.each((lambda x, y: x + y) if s == "+" else (lambda x, y: x - y), a, self.product())

    def product(self):
        a = self.sign()
        while True:
            s = self.at(".*", "./", "*", "/")
            if not s:
                return a
            b = self.sign()
            if s == "*" and len(a) != 1 and len(b) != 1 or s == "/" and len(b) != 1:
                raise _No
            a = self.each((lambda x, y: x * y) if s.endswith("*") else (lambda x, y: x / y), a, b)

    def sign(self):
        s = self.at("+", "-")
        if s:
            a = self.sign()
            return [-x for x in a] if s == "-" else a
        return self.power()

    def power(self):
        a = self.atom()
        while True:
            s = self.at(".^", "^")
            if not s:
                return a
            minus = self.at("-")
            b = self.atom()
            b = [-x for x in b] if minus else b
            if s == "^" and (len(a) != 1 or len(b) != 1):
                raise _No
            if any(x not in (2.0, -2.0, 10.0) or y != int(y) or abs(y) > 60 for x in a for y in b):
                self.used = True
            a = self.each(lambda x, y: x ** y, a, b)

    def atom(self):
        self.gap()
        m = _NUM.match(self.t, self.i)
        if m:
            self.i = m.end()
            v = float(m[0])
            if not math.isfinite(v):
                raise _No
            return [v]
        if self.t.startswith("(", self.i):
            self.i += 1
            held, self.square = self.square, 0
            a = self.range()
            self.square = held
            if not self.at(")"):
                raise _No
            return a
        if self.t.startswith("[", self.i):
            return self.row()
        m = _NAME.match(self.t, self.i)
        if not m:
            raise _No
        self.i = m.end()
        if m[0] == "pi":
            return [math.pi]
        if m[0] not in _FN or not self.t.startswith("(", self.i):
            raise _No
        self.i += 1
        held, self.square = self.square, 0
        a = self.range()
        self.square = held
        if not self.at(")"):
            raise _No
        self.used = True
        try:
            return [_FN[m[0]](x) for x in a]
        except (ValueError, OverflowError):
            raise _No

    def row(self):
        self.i += 1
        held, self.square = self.square, 1
        out = []
        while True:
            self.gap()
            if self.t.startswith("]", self.i):
                self.i += 1
                break
            out += self.range()
            blank = self.gap()
            if self.t.startswith(",", self.i):
                self.i += 1
            elif not blank and not self.t.startswith("]", self.i):
                raise _No   # (a new row ';' and anything else is not read here)
        self.square = held
        if not out:
            raise _No
        return out


def _word(v, f):
    """the stored integer fi gives before its range is looked at: nearest, a tie upwards"""
    return math.floor(math.ldexp(v, f) + 0.5)


def _code(text):
    """the text with strings and comments blanked, position for position"""
    out, i, before = list(text), 0, ""
    while i < len(text):
        c = text[i]
        if c == "%" or c == "'" and not (before.isalnum() or before in "_)]}'."):
            j = text.find("\n", i) if c == "%" else i + 1
            if c == "'":
                while j < len(text) and text[j] != "\n" and (text[j] != "'" or text[j + 1:j + 2] == "'"):
                    j += 2 if text[j] == "'" else 1
                j += 1
            j = len(text) if j < 0 else j
            out[i:j] = [x if x == "\n" else " " for x in text[i:j]]
            i, before = j, "'" if c == "'" else ""
            continue
        before = c if c not in " \t" else before if before and i and text[i - 1] in " \t" else ""
        i += 1
    return "".join(out)[:len(text)]


def tables(text):
    """The code with every fi of a constant row written as a row of fi"""
    if not isinstance(text, str) or not _CALL.search(text):
        return text
    plain, out, last = _code(text), [], 0
    # a variable or argument named like a function takes its place
    named = set(re.findall(r"([A-Za-z]\w*)\s*(?:\([^()=]*\)\s*)?=(?!=)", plain)) | set(_NAME.findall(" ".join(re.findall(r"function[^\n]*", plain)))) | \
        set(_NAME.findall(" ".join(re.findall(r"persistent[^\n]*", plain))))
    for m in _CALL.finditer(plain):
        if m.start() < last or m[1] in named:
            continue
        reader = _Row(plain[m.end():].split("\n", 1)[0])
        try:
            if set(_NAME.findall(reader.t)) & named & (set(_FN) | {"pi"}):
                continue
            row = reader.range()
        except _No:
            continue
        if m[1] != "fi":   # int32([2 11 42]): whole numbers inside the class only
            bits, low = int(m[1].lstrip("uint")), not m[1].startswith("u")
            lo, hi = (-(1 << bits - 1), (1 << bits - 1) - 1) if low else (0, (1 << bits) - 1)
            reader.gap()
            if len(row) < 2 or reader.used or not reader.t.startswith(")", reader.i) or any(v != int(v) or not lo <= v <= hi for v in row):
                continue
            out += [text[last:m.start()], "[" + ", ".join("%s(%d)" % (m[1], v) for v in row) + "]"]
            last = m.end() + reader.i + 1
            continue
        rest = _REST.match(reader.t, reader.i)
        if len(row) < 2 or len(row) > LIMIT or not rest or not reader.t.startswith(")", rest.end()):
            continue
        f = int(rest[3])
        if reader.used and any(_word(v * (1 + d), f) != _word(v, f) for v in row for d in (-2.0 ** -49, 2.0 ** -49)):
            continue
        end = m.end() + rest.end() + 1
        out += [text[last:m.start()], "[" + ", ".join("fi(%s,%s,%s,%s)" % (repr(v), rest[1], rest[2], rest[3]) for v in row) + "]"]
        last = end
    return "".join(out) + text[last:]


def _walk(e):
    if isinstance(e, dict):
        yield e
        for v in e.values():
            yield from _walk(v)
    elif isinstance(e, (list, tuple)):
        for v in e:
            yield from _walk(v)


def _is(e, name):
    return isinstance(e, dict) and e.get("op") == "var" and e.get("name") == name and not e.get("colon")


def _with(e, name, value):
    """a copy of an expression or statement with a loop variable replaced by its value, sums of whole numbers done"""
    if isinstance(e, dict):
        if _is(e, name):
            return _whole(value)
        out = {k: _with(v, name, value) for k, v in e.items()}
        if out.get("op") in ("+", "-", "*") and all(_int(x) is not None for x in out["args"]):
            a, b = (_int(x) for x in out["args"])
            return _whole(a + b if out["op"] == "+" else a - b if out["op"] == "-" else a * b)
        return out
    if isinstance(e, (list, tuple)):
        return type(e)(_with(v, name, value) for v in e)
    return e


def _whole(n):
    return {"op": "num", "text": str(n)} if n >= 0 else {"op": "neg", "args": [{"op": "num", "text": str(-n)}]}


def _int(e):
    if e.get("op") == "num" and re.fullmatch(r"\d+", e["text"]):
        return int(e["text"])
    if e.get("op") == "neg" and e["args"][0].get("op") == "num" and re.fullmatch(r"\d+", e["args"][0]["text"]):
        return -int(e["args"][0]["text"])
    return None


def loops(function, steps=64, total=4000):
    """A for loop with constant whole bounds that computes with its variable (buf(k-1), bitsra(x,k-1), bitsra(x,k)) is written out, one copy of the
    body for each step: the same statements in the same order. The language has no break, continue or return. Other loops, and loops whose variable is
    read or written anywhere outside or assigned inside, stay as they are."""
    def computes(st):
        for e in _walk(st["body"]):
            if e.get("op") in ("+", "-", "*", ".*", "neg", "/") and any(_is(x, st["var"]) for x in e.get("args", ())) or \
                    e.get("op") == "call" and e.get("name") in ("bitshift", "bitsll", "bitsrl", "bitsra") and any(_is(x, st["var"]) for x in e["args"][1:]):
                return True
        return False

    def outside(e, name):
        """mentions of the variable not inside a loop of its own"""
        if isinstance(e, dict):
            if e.get("op") == "for" and e.get("var") == name:
                return 0
            return (_is(e, name) or e.get("target") == name or e.get("op") == "call" and e.get("name") == name) + sum(outside(v, name) for v in e.values())
        return sum(outside(v, name) for v in e) if isinstance(e, (list, tuple)) else 0

    def rewrite(stmts):
        out = []
        for st in stmts:
            if st["op"] == "if":
                st = dict(st, arms=[(c, rewrite(b)) for c, b in st["arms"]], **{"else": rewrite(st["else"]) if st["else"] else st["else"]})
            elif st["op"] == "for":
                st = dict(st, body=rewrite(st["body"]))
                if st["lo"] is not None and computes(st):
                    values = list(range(st["lo"], st["hi"] + (1 if st["step"] > 0 else -1), st["step"]))
                    assigned = any(x.get("target") == st["var"] or x.get("op") == "for" and x.get("var") == st["var"] for x in _walk(st["body"]))
                    if 1 <= len(values) <= steps and len(values) * sum(1 for _ in _walk(st["body"])) <= total * 8 and not assigned and \
                            not outside(function["body"], st["var"]) and st["var"] not in function["outputs"] + function["inputs"]:
                        for v in values:
                            out += _with(st["body"], st["var"], v)
                        continue
            out.append(st)
        return out
    function["body"] = rewrite(function["body"])
