"""The one reader of what is written in a request: every setting of every block, every port number. Asked at the entrance, before any path is asked.

setting_kinds.json says of each block type and setting what stands there: a number (one, or a list), a word out of a few, on or off, a type, or free text.
The kinds come from the library's own values and from the requests that were compared with Simulink. A list of words refuses only where it is known to be whole,
as Simulink tells it; every other word goes on to the door. What the reader does not take is refused here, with the name of the setting. A setting that the file does not know goes on to the door.
"""
import json
import os
import re

NAMES = frozenset("""pi inf nan eps true false reshape zeros ones linspace repmat double single logical int8 int16 int32 int64 uint8 uint16 uint32 uint64
    sqrt round floor ceil fix abs max min sum prod mod rem sin cos tan asin acos atan atan2 sinh cosh tanh exp log log2 log10 power hex2dec bin2dec intmax intmin realmax realmin fi
    bitshift bitcmp bitand bitor bitxor pow2     fir1 designMultirateFIR numel length transpose fliplr flipud""".lower().split())
_TOKEN = re.compile(r"""\s*(?:(0[xX][0-9A-Fa-f]+(?:[su](?:8|16|32|64))?|0[bB][01]+(?:[su](?:8|16|32|64))?|(?:\d+\.?\d*|\.\d+)(?:[eEdD][-+]?\d+)?[ij]?)(?![\w.]*[A-Za-z_0-9])
    |([A-Za-z][A-Za-z0-9_]*)|(\.\^|\.\*|\./|\.'|\.\.\.|[-+*/\\^()\[\],;:']))""", re.X)
_kinds = None
_LONG = re.compile(r"(?<![\w.])(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eEdD][-+]?[0-9]+)?")


def endless(value):
    """a number that no double holds, 1e400 or a row of 400 digits, in a text or as it stands; else None"""
    if isinstance(value, str) and (len(value) > 300 or re.search(r"[eEdD][-+]?[0-9]{3}", value)):
        return next((x for x in _LONG.findall(value) if float(re.sub("[dD]", "e", x)) == float("inf")), None)
    if type(value) in (int, float):
        try:
            finite = abs(float(value)) != float("inf")
        except OverflowError:   # (a whole number that rounds to beyond the largest double)
            finite = False
        if not finite:
            return "%.6s and so on" % value if type(value) is int else str(value)
    return None


def kinds():
    global _kinds
    if _kinds is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "setting_kinds.json"), encoding="utf-8") as f:
            _kinds = json.load(f)
    return _kinds


def arithmetic(text):
    """None, or what in a number text is no part of a number: plain numbers, + - * / ^, brackets, ranges and the functions of NAMES"""
    if re.fullmatch(r"[-+]?\d{1,15}(?:\.\d{1,15})?", text):
        return None
    if re.search(r"[\x00-\x08\x0b-\x1f\x7f]|\s*\n\s*$|^\s*\n", text):
        return "a line break or control character"
    text = re.sub(r"(?i)\b(?:hex2dec|bin2dec)\(\s*'[0-9a-f ]*'\s*\)", "1", text)   # (digits of another base, written as text)
    at, end, last = 0, len(text.rstrip()), None
    open_ = []
    while at < end:
        m = _TOKEN.match(text, at)
        if not m:
            return repr(text[at:at + 20].strip())
        number, name, sign = m.groups()
        if name and name.lower() not in NAMES:
            return repr(name)
        if sign in ("(", "["):
            open_.append(sign)
        elif sign in (")", "]") and (not open_ or open_.pop() != {")": "(", "]": "["}[sign]):
            return "a bracket that does not close"
        if (number or name) and last in ("number", ")") and not (open_ and open_[-1] == "["):
            return "two values side by side"
        last = "number" if number or name else sign
        at = m.end()
    if open_:
        return "a bracket that does not close"
    return "an operator without a second value" if last in ("+", "-", "*", "/", "^", ".*", "./", ".^", ":") else None


def setting(kind, name, value):
    """None if the reader takes the value at this setting, else (code, message)"""
    entry = kinds().get(kind, {}).get(name)
    from parameter_door import EVERY, _SIGNED_HEX   # (Tag, Description and the like are text)
    if kind != "MATLABFunction" and name not in EVERY and endless(value):
        return "BAD_PARAM", "%s %s: this number is beyond the range of double: write a finite one" % (name, repr(value)[:60])
    # Validate a complete scalar or single row with trailing line endings as one line.
    # Leave the request intact for the script writer. Do not flatten matrix rows.
    if isinstance(value, str) and ("\r" in value or "\n" in value) and name in {
            "DiscreteDerivative": ("gainval", "ICPrevScaledInput"), "DiscreteIntegrator": ("gainval",),
            "RateLimiter": ("RisingSlewLimit", "FallingSlewLimit"), "DiscreteTransferFcn": ("Numerator", "Denominator"),
            "BiquadFilter": ("BiQuadCoeffs", "ScaleValues"), "Inport": ("SampleTime",),
            "Delay": ("InitialCondition", "DelayLength"), "HDLCounter": ("CountMax",)}.get(kind, ()):
        number = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
        field = value.rstrip(" \t\r\n").lstrip(" \t")
        if re.fullmatch(number, field) or (field.startswith("[") and field.endswith("]") and
                all(re.fullmatch(number, x) for x in re.split(r"[ \t]+", field[1:-1].strip(" \t")))):
            value = field
    if isinstance(value, str) and "..." in value and kind != "MATLABFunction":
        value = re.sub(r"\.\.\.[^\r\n]*\r?\n", " ", value)   # (a line that goes on: the rest of the line is a remark)
    if isinstance(value, str) and kind != "MATLABFunction" and re.search(r"[\x00-\x08\x0b-\x1f\x7f]|^\s*\n|\n\s*$", value):
        return "BAD_PARAM", "%s %r: a line break or control character at its end or in it: write the value on one line" % (name, value[:60])
    if entry is None or entry[0] == "free" or not isinstance(value, str):
        return None
    what, text = entry[0], value.strip()
    if what == "number":
        if not text:
            return None if "empty" in entry else ("BAD_PARAM", "%s %r: a number stands here" % (name, value))
        if re.match(r"Inherit\b", text):   # (an inheriting rule is no slip of a number: the block's own rules reviewer it)
            return None
        wrong = arithmetic(value)
        if wrong and _SIGNED_HEX.search(value):   # (~0x3 is an expression of MATLAB: no slip, and not read here)
            return "UNSUPPORTED", "%s %r: a sign or an operator beside a hexadecimal or binary literal is not supported: write the value in decimal" % (name, value[:80])
        if wrong:
            return "BAD_PARAM", "%s %r is not read as a number: %s. Write numbers, + - * / ^ and brackets" % (name, value[:60], wrong)
        if entry[1] == "one" and text[0] == "[" and re.search(r"[^\s,;\[\]][\s,;]+[^\s,;\[\]]", text) and not re.search(r"[-+*/^]", text[1:]):
            return "UNSUPPORTED", "%s %r: one number stands here in every design that was compared with Simulink, not a list" % (name, value[:60])
    elif what == "yes/no":
        if text.lower() not in ("on", "off"):
            return "BAD_PARAM", "%s %r: on or off" % (name, value[:60])
    elif what == "type":
        if not text:
            return "BAD_TYPE", "%s %r: a type stands here, or an 'Inherit: ...' rule" % (name, value)
    elif what == "word" and entry[2:3] == ["whole"]:   # (a list refuses only where Simulink itself has told it whole; every other word is the door's to reviewer)
        if text.lower() not in {x.lower() for x in entry[1]}:
            return "BAD_PARAM", "%s %r: Simulink has here %s" % (name, value[:60], ", ".join(repr(x) for x in entry[1]))
    return None


def port(value):
    """a port number: a whole number from 1, or the digits of one; None if it is neither (1.0 too)"""
    if type(value) is int and value > 0:
        return value
    return int(value) if isinstance(value, str) and re.fullmatch(r"[1-9]\d{0,5}", value, re.A) else None


def canonical_word(kind, name, value):
    """a word or on / off in the library's own spelling ('OFF' is off): Simulink takes either (Native: PSLIP, 213 slips), the exporter's tables hold one"""
    entry = kinds().get(kind, {}).get(name)
    if not isinstance(value, str) or entry is None or entry[0] not in ("yes/no", "word"):
        return value
    if entry[0] == "yes/no":
        return value.strip().lower()
    same = [x for x in entry[1] if x.lower() == value.strip().lower()]
    return value if value in same or len(same) != 1 else same[0]


def read(req, canonical=False):
    """the request with its port numbers as numbers; raises for what it does not take. The paths are asked after it"""
    from fxgraph_lib import GraphError
    design = req.get("design") if isinstance(req, dict) else None
    if not isinstance(design, dict):
        return req
    blocks, lines = design.get("blocks"), design.get("lines")
    hw = req.get("hw") if isinstance(req.get("hw"), dict) else {}
    for at, value in [("stop_time", req.get("stop_time"))] + [("hw.%s" % k, v) for k, v in hw.items()]:
        if endless(value):
            raise GraphError("BAD_PARAM", at, "%s: this number is beyond the range of double: write a finite one" % repr(value)[:60])
    if isinstance(blocks, dict):
        for n in sorted(blocks, key=str):
            b = blocks[n]
            if isinstance(b, dict) and isinstance(b.get("type"), str):
                for k in sorted(b, key=str):
                    wrong = setting(b["type"], k, b[k])
                    if wrong:
                        raise GraphError(wrong[0], "design.blocks.%s.%s" % (n, k), wrong[1])
    if canonical and isinstance(blocks, dict):
        blocks = {n: {k: canonical_word(b["type"], k, v) for k, v in b.items()} if isinstance(b, dict) and isinstance(b.get("type"), str) else b for n, b in blocks.items()}
        design = dict(design, blocks=blocks)
        req = dict(req, design=design)
    if isinstance(lines, list) and any(isinstance(x, dict) and (type(x.get("dport", 1)) is not int or type(x.get("sport", 1)) is not int) for x in lines):
        out = []
        for i, x in enumerate(lines):
            if isinstance(x, dict):
                x = dict(x)
                for k in ("sport", "dport"):
                    if isinstance(x.get(k), (str, float, bool)):
                        p = port(x[k])
                        if p is None and not (isinstance(x[k], str) and re.fullmatch(r"[A-Za-z]+", x[k])):   # (the name of a control port is the door's)
                            raise GraphError("BAD_CONNECTION", "design.lines[%d].%s" % (i, k), "%r is no port number: a whole number from 1" % (x[k],))
                        x[k] = x[k] if p is None else p
            out.append(x)
        req = dict(req, design=dict(design, lines=out))
    return req
