"""The door of fxgraph, fxexport, fxopt and fxcert: the type of every block and every parameter name of a design, at every level, are known before
anything reads or lowers the design. A name written in another case is refused with the right one, any other unknown name is a mistake in the
request, and so are the engine's own names, which begin with an underscore. The lowerings look names up exactly, with a default: without this
check a slip in a name ran the design with the default."""
import contextlib
import fcntl
import math
import os
import re
import secrets
import stat
import struct
import sys

from blockspec import _UNUSED_DIM
from parameter_names import NAMES

LINE = ("src", "dst", "sport", "dport")
INPUT = ("s", "wl", "fl", "ints", "type", "vals", "hex")
MADE = ("s", "wl", "fl", "ints", "type", "kind", "amplitude", "omega", "n", "phase", "offset")   # an input that names a kind (fxopt, fxcert)
# of every block: its picture and its notes. None of them changes a value; a name that may (Priority, SampleTime, the names of a stored state)
# is known only where the table of the type holds it
EVERY = frozenset("""Position ZOrder BackgroundColor ForegroundColor ShowName NamePlacement FontName FontSize FontWeight FontAngle Orientation DropShadow
    HideAutomaticName Description Tag AttributesFormatString BlockMirror BlockRotation""".split())
# their dialog has a sample time, but the signal passes through them at its own rate here
WIRES = ("Selector", "BusCreator", "BusSelector", "DataTypeDuplicate", "Mux", "Demux", "Ground")
NONE = frozenset("""Bias BiquadFilter BitClear BitConcat BitReduce BitRotate BitSet BitShift BitSlice BitwiseOperator BusAssignment CICDecimation
    CICInterpolation CompareToConstant CompareToZero Concatenate DataTypeDuplicate DecrementRealWorld DecrementStoredInteger Demux
    DetectChange DetectDecrease DetectFallNegative DetectFallNonpositive DetectIncrease DetectRiseNonnegative DetectRisePositive
    Downsample ExtractBits FIRDecimation FIRInterpolation Ground HDLCounter HDLFIFO HDLFIRDecimator HDLFIRFilter HDLNCO
    IncrementRealWorld IncrementStoredInteger Mux RateLimiter RateTransition Repeat Reshape ShiftArithmetic TappedDelay
    TappedDelayEnabledSynchronous Upsample WrapToZero""".split())
# names the tables of the engine hold for a type whose block has none such in Simulink (its recorded dialog)
ABSENT = {("CICInterpolation", "RateOptions"): "its rate option is framing",
          ("Inport", "VariableName"): "it belongs to a From Workspace block; the samples of an Inport stand in the request's inputs",
          **{("HDLNCO", x): "Simulink's block has it read-only" for x in ("AccumulatorDataType", "AccumulatorFL", "AccumulatorSigned", "OutputSigned",
                                                                         "OverflowAction", "RoundingMethod")}}
CALLER, WORD = "FXSIM_TRUSTED_CALLER", "FXSIM_TRUSTED_WORD"
_trusted = None


def judge(kind, name, value=None):
    """None for a known parameter name of a block type, or (code, message)"""
    known = NAMES[kind]
    if name == "type":
        return None
    if (kind, name) in ABSENT:
        return "BAD_PARAM", "unknown parameter %s for %s: %s" % (name, kind, ABSENT[kind, name])
    if name.startswith("_"):
        return "BAD_PARAM", "internal parameter; only the engine's own passes set it"
    if name == "SampleTime" and kind in ("CounterLimited", "CounterFreeRunning"):
        return "BAD_PARAM", "unknown parameter SampleTime for %s (Simulink rejects it); its sample time parameter is tsamp" % kind
    if name == "SampleTime" and kind in NONE:
        return "BAD_PARAM", "Simulink's block %s has no SampleTime; leave it out%s" % (kind, "" if kind == "Ground" else ", the block takes its rate from its input")
    if name == "SampleTime" and (name not in known or kind in WIRES):
        return None if str(value).strip() == "-1" else (
            "UNSUPPORTED", "SampleTime %s of %s is not read by this engine: the block runs at the rate of its input here; leave it out" % (value, kind))
    if name in known or name in EVERY or kind in ("Lookup1D", "Lookup2D", "LookupND") and _UNUSED_DIM.match(name) or \
            kind == "MATLABFunction" and re.fullmatch(r"OutDataTypeStr([2-9]|[1-9]\d+)", name):   # one for each output
        return None
    if name == "Priority":
        return "UNSUPPORTED", "Priority of %s is not read by this engine: in Simulink it can change the order in which blocks run; leave it out" % kind
    right = sorted(x for x in known | EVERY | {"type"} if x.lower() == name.lower())
    if right:
        return "UNSUPPORTED", "parameter %s of %s is written in another case; this engine reads parameter names exactly -- write %s" % (
            name, kind, right[0])
    return "BAD_PARAM", "unknown parameter %s for %s" % (name, kind)


def nothing(value):
    return value is None or isinstance(value, float) and not math.isfinite(value)


def number(value):
    """a JSON number: true and false are none"""
    return type(value) in (int, float) and math.isfinite(value)


def kind_of(value):
    return {type(None): "null", bool: "true / false", list: "a list", dict: "an object", str: "text"}.get(type(value), "the number %s" % value)


CLASSED = re.compile(r"\b(u?int(?:8|16|32|64)|single)\s*\(|\b0[xX][0-9A-Fa-f]+(?:[su](?:8|16|32|64))?\b|\b0[bB][01]+(?:[su](?:8|16|32|64))?\b|\bint(?:max|min)\b|\b(?:cast|typecast)\b")
FREE_TEXT = frozenset("Script AssertionFailFcn MaskDisplay OpenFcn InitFcn StartFcn StopFcn".split())


_HEX = r"(?:u?int(?:8|16|32|64)\s*\(\s*)?0[xXbB][0-9A-Fa-f]+(?:[su](?:8|16|32|64))?"
_SIGNED_HEX = re.compile(r"[-+*/\\^~!&|<>=:]\s*\(*\s*%s|%s\)*(?:\s*[*/\\^&|<>=:'.]|[-+]|\s+[-+]\s)" % (_HEX, _HEX))


def one_class(text):
    """MATLAB gives all of one bracket the class of its first integer, or single: [-2 uint8(2)] is [0 2]. True where no value of any bracket of the
    text can change by that; the readers of a parameter take a bracket value by value"""
    depth, start = 0, 0
    for i, c in enumerate(text):
        if c == "[":
            start = i if not depth else start
            depth += 1
        elif c == "]" and depth:
            depth -= 1
            if not depth and not _kept(text[start:i + 1]):
                return False
    return not depth or not CLASSED.search(text[start:])


def _kept(bracket):
    if not CLASSED.search(bracket):
        return True
    classes, inside, rest, i = set(), [], [], 0
    for m in CLASSED.finditer(bracket):
        if m.start() < i:
            continue
        rest.append(bracket[i:m.start()])
        i = m.end()
        word = m.group(0)
        if m.group(1):
            depth = 1
            while i < len(bracket) and depth:
                depth += {"(": 1, ")": -1}.get(bracket[i], 0)
                i += 1
            if depth:
                return False
            classes.add(m.group(1))
            inside.append(bracket[m.end():i - 1])
        elif word[0] == "0":
            base, digits, suffix = word[1] in "xX", *re.match(r"0.([0-9A-Fa-f]+?)((?:[su](?:8|16|32|64))?)$", word).groups()
            bits = int(suffix[1:]) if suffix else next(b for b in (8, 16, 32, 64, 1 << 20) if len(digits) * (4 if base else 1) <= b)
            classes.add(("" if suffix[:1] == "s" else "u") + "int%d" % bits)
            inside.append(str(int(digits, 16 if base else 2)))
        else:
            return False   # (intmax, cast ...: their class is not read here)
    rest.append(bracket[i:])
    plain = "#".join(rest)
    if re.sub(r"[#0-9.eE\[\]\s,;+-]|\btrue\b|\bfalse\b", "", plain):
        return False   # an operator, a name or a call beside a value of a class
    numbers = re.findall(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", plain)
    if len(classes) > 1:   # what a cast holds goes through the first class too
        numbers += [n for t in inside for n in ([t.strip()] if re.fullmatch(r"\s*\d+\s*", t) else ["-1"])]
    elif not numbers and not re.search(r"[+-]", plain):
        return True
    if re.search(r"[+-](?!\s*[0-9.])|[0-9.\])#]\s*[+-]\s+", plain):
        return False   # a sign before a cast, or a sum
    whole = [int(c.lstrip("uint")) - (c[0] == "i") for c in classes if c != "single"]
    for n in numbers:
        v = float(n)
        if whole:
            if v < 0 and any(c[0] == "u" for c in classes) or not v.is_integer() or abs(int(v)) >= 1 << min(whole):
                return False
        elif not (math.isfinite(v) and abs(v) < 3e38 and struct.unpack("f", struct.pack("f", v))[0] == v):
            return False
    return True


def unknown_type(kind):
    """(code, message) of a block type without a table"""
    import difflib
    import fxgraph_lib as G
    if kind in G.PENDING_TYPES:
        return "UNSUPPORTED", G.PENDING_TYPES[kind]
    if kind in G.INTERNAL_TYPES:
        return "UNKNOWN_BLOCK_TYPE", "%s is an internal block of the multirate lowering, not a model block" % kind
    public = [t for t in G.public_block_types() if t not in OUT]
    close = difflib.get_close_matches(kind, public, n=3, cutoff=0.5)
    return "UNKNOWN_BLOCK_TYPE", "unknown block type %r%s; accepted types: %s" % (
        kind, " (did you mean %s?)" % " / ".join(close) if close else "", ", ".join(public))


def check(design, where="design"):
    """the first unknown type or name of a design ends the request"""
    if not isinstance(design, dict) or trusted():
        return
    import plain   # what is not plain is refused before anything else is said of the design
    plain.check(design, where)
    from fxgraph_lib import GraphError
    blocks, lines = design.get("blocks"), design.get("lines")
    for n in sorted(blocks) if isinstance(blocks, dict) else ():
        if any(x == "" or x != x.strip() for x in n.split("/")) or re.search(r"[\x00-\x1f\x7f]", n):   # (S/b: the block b of the subsystem S)
            raise GraphError("BAD_PARAM", where + ".blocks" + (".%s" % n if n else ""), "a block without a name: give it one" if n == "" else
                             "block name %r: each part between '/' is a name of its own, without a blank at its ends; no newline or other control character" % n)
    for n, b in sorted(blocks.items()) if isinstance(blocks, dict) else ():   # (by name: the order of the JSON says nothing)
        if isinstance(b, dict) and b.get("type") in ("Inport", "Outport") and re.search(r"\[[0-9, ]*\]$", str(n)):
            raise GraphError("BAD_PARAM", "%s.blocks.%s" % (where, n), "a block name that ends like an element, %s, is not supported for an %s: name the "
                             "block without brackets (the elements of an input stand as x[1], x[2] in \"inputs\" only)" % (n, b["type"]))
        if isinstance(b, dict) and isinstance(b.get("type"), str):
            if b["type"] not in NAMES:
                raise GraphError(unknown_type(b["type"])[0], "%s.blocks.%s.type" % (where, n), unknown_type(b["type"])[1])
            for k in sorted(b, key=str):
                wrong = judge(b["type"], k, b[k])
                if not wrong and not (isinstance(b[k], str) or number(b[k])):
                    wrong = "BAD_PARAM", "the value of a parameter is text, or a number; got %s" % kind_of(b[k])
                if not wrong and isinstance(b[k], str) and "[" in b[k] and k not in EVERY and k not in FREE_TEXT and not one_class(b[k]):
                    wrong = "UNSUPPORTED", "%s %r: MATLAB gives every value of a bracket the class of the integer or single in it, which changes the others; " \
                        "write the values without a class, or the class around the whole bracket" % (k, b[k][:80])
                if not wrong and isinstance(b[k], str) and k not in EVERY and k not in FREE_TEXT and _SIGNED_HEX.search(b[k]):
                    wrong = "UNSUPPORTED", "%s %r: a sign or an operator beside a hexadecimal or binary literal is not supported: write the value in decimal" % (k, b[k][:80])
                if not wrong and k in ("InputSameDT", "AllPortsSameDT") and str(b[k]).strip().lower() not in ("on", "off"):
                    wrong = "BAD_PARAM", "%s %r: on or off" % (k, b[k])
                if wrong:
                    raise GraphError(wrong[0], "%s.blocks.%s.%s" % (where, n, k), wrong[1])
            if b["type"] in ("DetectFallNegative", "DetectFallNonpositive", "DetectRiseNonnegative", "DetectRisePositive") and \
                    str(b.get("InputProcessing", "")).strip().lower() == "inherited":
                raise GraphError("BAD_PARAM", "%s.blocks.%s.InputProcessing" % (where, n), "%s has no InputProcessing 'Inherited' (Simulink: "
                                 "BadSetParamValue)" % b["type"])
            if b["type"] == "Outport" and str(b.get("OutDataTypeStr", "")).strip().lower().startswith("inherit") and \
                    str(b["OutDataTypeStr"]).strip().lower() != "inherit: auto":
                raise GraphError("UNSUPPORTED", "%s.blocks.%s.OutDataTypeStr" % (where, n), "%r of an Outport is not supported: write 'Inherit: auto' "
                                 "or a type" % b["OutDataTypeStr"])
            if b["type"] in ("Lookup2D", "LookupND") and str(b.get("OutDataTypeStr", "")).strip() == "boolean":
                raise GraphError("UNSUPPORTED", "%s.blocks.%s.OutDataTypeStr" % (where, n), "a boolean lookup output is not supported (not recorded)")
            if b["type"] == "LookupND" and str(b.get("NumberOfTableDimensions", "3")).strip() == "4" and "BreakpointsForDimension4" not in b and \
                    str(b.get("BreakpointsSpecification", "Explicit values")).strip() == "Explicit values":
                raise GraphError("UNSUPPORTED", "%s.blocks.%s.BreakpointsForDimension4" % (where, n), "BreakpointsForDimension4 was left out; the "
                                 "library default breakpoints are not supported -- give them")
            for k in sorted(set(b) & set(LAYOUT)):
                if str(b[k]) != LAYOUT[k]:
                    raise GraphError("BAD_PARAM", "%s.blocks.%s.%s" % (where, n, k), "%s %r: the picture of a block is not read here%s" % (
                        k, str(b[k])[:60], ": leave it out" if LAYOUT[k] is None else ": leave it out, or write %s" % LAYOUT[k]))
            if not re.fullmatch(r"(?:[A-Za-z]\w*)?", str(b.get("StateName", "")), re.A):
                raise GraphError("BAD_PARAM", "%s.blocks.%s.StateName" % (where, n), "StateName %r is no name: a letter first, then letters, digits and _" % b["StateName"])
            if b["type"] in ("BusCreator", "Mux", "Concatenate", "MultiportSwitch") and "Inputs" in b and str(b["Inputs"]) != str(b["Inputs"]).strip():
                raise GraphError("BAD_PARAM", "%s.blocks.%s.Inputs" % (where, n), "Inputs %r: without a blank at its ends" % b["Inputs"])
            if "OutputSignals" in b and not all(x.strip() for x in str(b["OutputSignals"]).split(",")):
                raise GraphError("BAD_PARAM", "%s.blocks.%s.OutputSignals" % (where, n), "OutputSignals %r holds an empty name" % b["OutputSignals"])
            if b["type"] == "ExtractBits" and "bitIdxRange" in b and not re.fullmatch(r"\s*\d+\s*|\s*\[[^\[\]]*\]\s*", str(b["bitIdxRange"])):
                raise GraphError("BAD_PARAM", "%s.blocks.%s.bitIdxRange" % (where, n), "bitIdxRange %r: a list stands in one pair of square brackets, without them "
                                 "one whole number" % b["bitIdxRange"])
            for k in sorted(b):
                if k not in EVERY and k not in FREE_TEXT and not k.endswith("DataTypeStr") and isinstance(b[k], str) and _COMPLEX.search(b[k]):
                    raise GraphError("UNSUPPORTED", "%s.blocks.%s.%s" % (where, n, k), "%s %r: complex values are not supported" % (k, b[k][:60]))
                if k not in EVERY and k not in FREE_TEXT and isinstance(b[k], str) and _BARE_LIST.match(b[k]):
                    raise GraphError("BAD_PARAM", "%s.blocks.%s.%s" % (where, n, k), "%s %r: several values stand in square brackets" % (k, b[k][:60]))
            if "Inputs" in b and b["type"] in ("Sum", "Product", "MinMax", "LogicalOperator") and not re.fullmatch(
                    r"[1-9]\d*" + {"Sum": r"|[-+|]*[-+][-+|]*", "Product": r"|[*/]+"}.get(b["type"], ""), str(b["Inputs"])):
                raise GraphError("BAD_PARAM", "%s.blocks.%s.Inputs" % (where, n), "Inputs %r: a positive whole number%s, without a blank" % (
                    b["Inputs"], {"Sum": ", or signs + - |", "Product": ", or signs * /"}.get(b["type"], "")))
            if b["type"] in ("Goto", "From") and "GotoTag" in b and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", str(b["GotoTag"])):
                raise GraphError("BAD_PARAM", "%s.blocks.%s.GotoTag" % (where, n), "GotoTag %r: a letter first, then letters, digits and _" % b["GotoTag"])
            if b["type"] in ("Inport", "Outport") and str(b.get("Unit", "inherit")) != "inherit":
                raise GraphError("BAD_PARAM", "%s.blocks.%s.Unit" % (where, n), "Unit %r is not supported: leave it out, or write inherit" % b["Unit"])
            for k in b:
                if k not in EVERY and k not in FREE_TEXT and re.search(r"\[[^\]]*(?:\s:|:\s)[^\]]*\]", str(b[k])):
                    raise GraphError("UNSUPPORTED", "%s.blocks.%s.%s" % (where, n, k), "%s %r: a range with blanks around ':' is not read here: write 1:3" % (k, str(b[k])[:60]))
                if k.endswith("DataTypeStr") and re.fullmatch(r"\s*fixdt\([^,']*,[^,']*\)\s*", str(b[k])):
                    raise GraphError("UNSUPPORTED", "%s.blocks.%s.%s" % (where, n, k), "%s holds a word length only, and Simulink chooses the fraction length: write the "
                                     "fraction length" % b[k])
                if k.endswith("DataTypeStr") and _far(b[k]):
                    raise GraphError("BAD_TYPE", "%s.blocks.%s.%s" % (where, n, k), "%s: a fraction length outside -256 to 256 is not supported" % b[k])
                if k in ("bitIdxRange", "Indices", "DataPortIndices", "Elements") and re.search(r"\b(?:true|false)\b", str(b[k])):
                    raise GraphError("BAD_PARAM", "%s.blocks.%s.%s" % (where, n, k), "%s %r: an index is a whole number, not true or false" % (k, str(b[k])[:60]))
                if k == "BreakpointDataTypeStr" and re.fullmatch(r"\s*inherit:\s*inherit from 'breakpoint data'\s*", str(b[k]), re.I):
                    raise GraphError("UNSUPPORTED", "%s.blocks.%s.%s" % (where, n, k), "%r is not supported: write the type of the breakpoints" % b[k])
                if k.endswith("DataTypeStr") and not type_text(b[k]):
                    raise GraphError("BAD_TYPE", "%s.blocks.%s.%s" % (where, n, k), "%r is no type this engine reads: write fixdt(0 or 1, word of 1 to 128 bits (signed: 2 "
                                     "at least), fraction), int8 to int64, uint8 to uint64, boolean, single, double, or an 'Inherit: ...' rule" % (b[k],))
                if k.endswith("DataTypeStr") and isinstance(b[k], str):
                    if re.fullmatch(r"\s*fixdt\(\s*(?:1|true)\s*,\s*1\s*(?:,[^()]*)?\)\s*", b[k]):
                        raise GraphError("BAD_TYPE", "%s.blocks.%s.%s" % (where, n, k), "%s is a signed type of one bit, which Simulink does not allow" % b[k])
                    if re.match(r"\s+[Ii]nherit", b[k]):
                        raise GraphError("BAD_TYPE", "%s.blocks.%s.%s" % (where, n, k), "%r begins with a space: write the rule without it" % b[k])
                    if b["type"] in ("Lookup1D", "Lookup2D", "LookupND") and (k == "FractionDataTypeStr" and not b[k].lower().startswith(("inherit", "fixdt(0,16,", "fixdt(0,32,", "fixdt(0, 16,", "fixdt(0, 32,"))
                                                    and re.fullmatch(r"\s*(?:u?int\d+|fixdt\(.*,\s*-\d+\s*\))\s*", b[k]) or
                                                    (k == "TableDataTypeStr" or k.startswith("BreakpointsForDimension")) and b[k].strip() == "boolean"):
                        raise GraphError("UNSUPPORTED", "%s.blocks.%s.%s" % (where, n, k), "%s here: Simulink's block does not run with it" % b[k])
    import meeting
    defaults, _ = meeting._defaults()
    for n, b in sorted(blocks.items()) if isinstance(blocks, dict) else ():
        found = rare(b["type"], b, defaults.get(b["type"], {})) if isinstance(b, dict) and isinstance(b.get("type"), str) else None
        if found:
            k, v, good = found
            raise GraphError("UNSUPPORTED", "%s.blocks.%s" % (where, n) + ("." + k if k else ""), "this release has no Step, Ramp or Sine block: feed the samples through an Inport" if v in ("Step", "Ramp", "Sin", "Sine", "SineWave") else
                             "this release has no Bus Creator or Bus Selector: wire the signals singly, or join signals of one type with a Mux" if v in (
                                 "BusCreator", "BusSelector") else
                             "this release does not answer the block %s" % v if k is None else
                             "%s %r of %s is not answered in this release%s: write %s" % (
                                 k, v[:60], b["type"], "" if k in b else " (left out, it has this library value)", " or ".join(good)))
        if isinstance(b, dict) and b.get("type") == "Reshape" and "OutputDimensions" in b:
            raise GraphError("UNSUPPORTED", "%s.blocks.%s.OutputDimensions" % (where, n), "this release answers a Reshape into a 1-D array only: leave OutputDimensions out")
    _check_loops(blocks, lines, where)
    for i, ln in enumerate(lines if isinstance(lines, list) else ()):
        for k in ln if isinstance(ln, dict) else ():
            if k in LINE and not isinstance(ln[k], str) and (k in ("src", "dst") or not number(ln[k])):
                raise GraphError("BAD_CONNECTION", "%s.lines[%d].%s" % (where, i, k), "%s; got %s" % (
                    "the name of a block is text" if k in ("src", "dst") else "a port is a whole number", kind_of(ln[k])))
        for k in sorted(set(ln) - set(LINE)) if isinstance(ln, dict) else ():
            right = " -- write %s" % k.lower() if k.lower() in LINE else ""
            raise GraphError("BAD_PARAM", "%s.lines[%d].%s" % (where, i, k), "unknown line field %s (a line has src, dst and optional sport, "
                             "dport)%s" % (k, right))


# what these hold as a list is no signal: tables, coefficients, bit positions
_NO_SIGNAL = re.compile(r"Table|Breakpoints|Coef|Numerator|Denominator|SOS|Script|Inputs?$|Outputs?$|Ind|Elements|bit|Dimension|SampleTime|tsamp|DataTypeStr|Bit")


def _wide(b):
    """whether a block alone can make a signal of several elements"""
    kind = b["type"]
    if kind in ("Mux", "Concatenate", "TappedDelay", "BusCreator"):
        return True
    if kind == "Inport" and re.fullmatch(r"\[?\s*(?:[2-9]|[1-9]\d+)\s*\]?", str(b.get("PortDimensions", ""))):
        return True
    return any(isinstance(v, str) and re.search(r"\[[^\]]*[^\s\]][\s,;:]+[^\s\]]", v) and not _NO_SIGNAL.search(k) and k not in EVERY for k, v in b.items())


# the blocks whose written output type decides the type of a loop: recorded alone in a loop, three times or more each, and equal; and those that make a
# boolean. A Signal Specification or a port only states a type
_DECIDES = ("Sum", "Gain", "Product", "Switch", "MultiportSwitch", "MinMax", "DataTypeConversion", "Saturation", "Abs", "DiscreteIntegrator")
_BOOLEAN = ("RelationalOperator", "LogicalOperator", "CompareToConstant", "CompareToZero")


def _type_written(b, defaults):
    """whether the block decides its output type by a real type in its settings (no rule, no word without a fraction), or makes a boolean"""
    if b["type"] in _BOOLEAN:
        return str(b.get("OutDataTypeStr", defaults.get("OutDataTypeStr", "boolean"))).strip() == "boolean"
    if b["type"] not in _DECIDES:
        return False
    v = str(b.get("OutDataTypeStr", defaults.get("OutDataTypeStr", "Inherit: auto"))).strip()
    return bool(_TYPE.fullmatch(v)) and not re.fullmatch(r"fixdt\([^,']*,[^,']*\)", v)


def _check_loops(blocks, lines, where):
    """a feedback loop is answered only where its type is written at one block of every circle, and where it carries no vector: read from the design alone,
    so the order of its blocks and lines says nothing"""
    from fxgraph_lib import GraphError
    if not isinstance(blocks, dict) or not isinstance(lines, list):
        return
    good = {n: b for n, b in blocks.items() if isinstance(b, dict) and isinstance(b.get("type"), str)}
    after, before = {n: [] for n in good}, {n: [] for n in good}
    tags = {}
    for x in lines:
        if isinstance(x, dict) and isinstance(x.get("src"), str) and isinstance(x.get("dst"), str) and x["src"] in good and x["dst"] in good:
            after[x["src"]].append(x["dst"])
            before[x["dst"]].append(x["src"])
    for n, b in good.items():
        if b["type"] == "Goto":
            tags.setdefault(str(b.get("GotoTag", "A")), []).append(n)
    for n, b in good.items():
        for g in tags.get(str(b.get("GotoTag", "A")), ()) if b["type"] == "From" else ():
            after[g].append(n)
            before[n].append(g)

    def reach(starts, edges):
        seen, todo = set(), list(starts)
        while todo:
            for m in edges[todo.pop()]:
                if m not in seen:
                    seen.add(m)
                    todo.append(m)
        return seen
    # blocks with an input and an output line within a circle: those left after peeling off every block without a way in or out
    left = set(good)
    while True:
        out = {n for n in left if not any(m in left for m in after[n]) or not any(m in left for m in before[n])}
        if not out:
            break
        left -= out
    if not left:
        return
    inside = {n for n in left if n in reach([n], after)}
    closed = sorted(n for n in inside if good[n]["type"] == "From" and reach([n], before) <= inside)
    if closed:
        raise GraphError("UNSUPPORTED", "%s.blocks.%s" % (where, closed[0]), "a loop that no block outside it feeds is not supported")
    odd = sorted(n for n in inside if good[n]["type"] in ("Math", "BusCreator", "BusSelector", "BusAssignment"))
    if odd:
        raise GraphError("UNSUPPORTED", "%s.blocks.%s" % (where, odd[0]), "a feedback loop through a %s block is not supported" % good[odd[0]]["type"])
    import meeting
    defaults, _ = meeting._defaults()
    open_ = {n for n in inside if not _type_written(good[n], defaults.get(good[n]["type"], {}))}
    while True:   # what is left of the circles without the blocks whose output type is written
        out = {n for n in open_ if not any(m in open_ for m in after[n]) or not any(m in open_ for m in before[n])}
        if not out:
            break
        open_ -= out
    if open_:
        at = sorted(n for n in open_ if good[n]["type"] in _DECIDES)
        raise GraphError("UNSUPPORTED", "%s.blocks.%s" % (where, (at or sorted(open_))[0]) + (".OutDataTypeStr" if at else ""),
                         "this loop has no written type, and Simulink may take its type from any block around it: write OutDataTypeStr at %s" % (
                             at[0] if at else "a Sum, Gain, Product, Switch, Min/Max, Saturation, Abs, Data Type Conversion or Discrete-Time Integrator in the loop"))
    vectors = {n for n, b in good.items() if _wide(b)}
    vectors |= reach(vectors, after)
    found = sorted(inside & vectors)
    if found:
        raise GraphError("UNSUPPORTED", "%s.blocks.%s" % (where, found[0]), "a feedback loop that can carry a vector is not supported: a loop of scalars is")


# the picture of a block: only its default is taken (None: only left out); no recording holds another value
# the texts of a data type, all in one place: the grammar, and the spellings beside it that recordings show Simulink reads alike
_WORD = r"0*(?:[1-9]|[1-9]\d|1[01]\d|12[0-8])"
_NAMED = r"ufix(?:[1-9]|[1-9]\d|1[01]\d|12[0-8])(?:_E[n]?[1-9]\d*)?|sfix(?:[2-9]|[1-9]\d|1[01]\d|12[0-8])(?:_E[n]?[1-9]\d*)?"
_TYPE = re.compile(r"\s*(?:u?int(?:8|16|32|64)|boolean|single|double|%s|fixdt\('(?:%s)'\)|fixdt\(\s*(?:0\s*,\s*%s|(?:1|true)\s*,\s*(?!0*1\s*[,)])%s)\s*(?:,\s*(?:"
                   r"[-+]?\d{1,4}|2\^(?:-?\d{1,2}|\(-?\d{1,2}\))\s*,\s*0|\d+(?:\.\d+)?\s*,\s*0|\d+(?:\.\d+)?\s*,\s*-?\d{1,2}\s*,\s*0)\s*)?\))\s*" % (
                       _NAMED, _NAMED, _WORD, _WORD))


def _far(t):
    """whether a type text has a fraction length outside -256 to 256"""
    return any(abs(int(x)) > 256 for x in re.findall(r"fixdt\([^,()]*,[^,()]*,\s*([-+]?\d+)\s*\)", str(t))) or any(
        int(x) > 256 for x in re.findall(r"_En?(\d+)", str(t)))


def type_text(t):
    """whether t is a text of a data type, or of a rule of inheritance (which ones a block has, its table says)"""
    return isinstance(t, str) and (bool(_TYPE.fullmatch(t)) or t.startswith("Inherit:"))


# the block types this release does not answer: no answered design that holds one was compared with Simulink for it; and buses, where Simulink goes by
# the names of the signals and this engine by their places
OUT = frozenset("""ActionPort Assertion BandLimitedWhiteNoise BitReduce BusAssignment BusCreator BusSelector CICDecimation CICInterpolation ChirpSignal
    Clock ComplexToMagnitudeAngle ComplexToRealImag DataStoreMemory DataStoreRead DataStoreWrite DigitalClock DiscretePulseGenerator
    Downsample EnablePort EnabledOutport FIRDecimation FIRInterpolation ForEach FromWorkspace GotoTagVisibility Ground HDLFIFO
    HDLFIRDecimator HDLFIRFilter HDLNCO HDLRAM If InterpolationUsingPrelookup Interpolation_n-D LookupND MagnitudeAngleToComplex Merge
    PreLookup Prelookup PulseGenerator Ramp RandomNumber RateTransition RealImagToComplex Repeat RepeatingSequence
    RepeatingSequenceInterpolated RepeatingSequenceStair ResetPort Rounding SignalGenerator Sin Sine SineWave StateControl Step SwitchCase
    TappedDelay TappedDelayEnabledSynchronous TriggerPort Trigonometry UniformRandomNumber UnitDelayEnabledResettableSynchronous
    UnitDelayEnabledSynchronous UnitDelayResettableSynchronous Upsample ZeroOrderHold""".split())
# what this release does not answer, though the engine under it can: options of rare use whose arithmetic is a road of its own. One entry a line:
# (block types, parameter, the values that are answered); a parameter left out has its library value
RARE = (
    ("Lookup1D Lookup2D", "InterpMethod", ("Linear point-slope", "Flat", "Nearest")),
    ("Lookup1D Lookup2D", "BreakpointsSpecification", ("Explicit values",)),
    ("Lookup1D Lookup2D", "ExtrapMethod", ("Clip",)),
    ("Lookup1D Lookup2D", "FractionDataTypeStr", ("Inherit: Inherit via internal rule",)),
    ("Lookup1D Lookup2D", "InternalRulePriority", ("Speed",)),
    ("DiscreteFir", "FilterStructure", ("Direct form",)),
    ("BiquadFilter", "IIRFiltStruct", ("Direct form II transposed",)),
    ("BiquadFilter", "roundingMode", ("Floor",)),
    ("BiquadFilter", "overflowMode", ("off",)),
    ("DiscreteFilter DiscreteTransferFcn", "FilterStructure", ("Direct form II",)),
    ("DiscreteIntegrator", "IntegratorMethod", ("Integration: Forward Euler", "Integration: Backward Euler", "Integration: Trapezoidal")),
    ("Math", "Operator", ("square", "magnitude^2", "reciprocal")),
    ("Sqrt", "Operator", ("sqrt",)),
    ("ShiftArithmetic", "BitShiftNumberSource", ("Dialog",)),
    ("MultiportSwitch", "DataPortOrder", ("One-based contiguous", "Zero-based contiguous")),
)


def rare(kind, b, defaults):
    """(parameter or None, what stands there, the values that are answered) of the first rare option of a block, or None; no parameter: the type is out"""
    if kind in OUT:
        return None, kind, ()
    for kinds, k, good in RARE:
        if kind in kinds.split():
            v = str(b.get(k, defaults.get(k, good[0]))).strip()
            if v not in good:
                return k, v, good
    return None


LAYOUT = {"Position": None, "ZOrder": None, "BackgroundColor": "white", "ForegroundColor": "black", "ShowName": "on", "NamePlacement": "normal",
          "FontName": "auto", "FontSize": "-1", "FontWeight": "auto", "FontAngle": "auto", "Orientation": "right", "DropShadow": "off",
          "HideAutomaticName": "on", "BlockMirror": "off", "BlockRotation": "0"}
_COMPLEX = re.compile(r"(?<![A-Za-z_0-9.])(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?\s*\*?\s*[ij]\b|\bcomplex\s*\(|(?<![\w\x27])1[ij]\b")
_BARE_LIST = re.compile(r"\s*[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?(?:\s+|\s*,\s*)[-+]?(?:\d|\.\d)")


SINKS = ("Terminator", "Goto")
# output ports of the blocks that can have more than one; None: they depend on more than one parameter, or on a script
OUTPUTS = {"Prelookup": 2, "PreLookup": 2, "ComplexToRealImag": 2, "ComplexToMagnitudeAngle": 2, "HDLCounter": 2, "If": None, "SwitchCase": None,
           "MATLABFunction": None, "HDLFIFO": None, "HDLNCO": None, "HDLRAM": None, "HDLFIRFilter": None, "HDLFIRDecimator": None}


def output_ports(b):
    """how many output ports a block has at most, or None"""
    kind = b.get("type")
    if kind == "Demux":
        text = str(b.get("Outputs", "2")).strip()
        parts = re.split(r"[\s,]+", text.strip("[] "))
        if not all(re.fullmatch(r"-?\d+", x) for x in parts):
            return None
        return len(parts) if text.startswith("[") else int(parts[0])
    if kind == "BusSelector":
        return 1 if b.get("OutputAsBus") == "on" else len(str(b.get("OutputSignals", "signal1,signal2")).split(","))
    if kind == "Trigonometry":
        return 2 if b.get("Operator") == "sincos" else 1
    return OUTPUTS.get(kind, 1)


def check_sources(design):
    """a design with sinks: each line comes from an output port that is there. A line into a sink is left out before the engine sees it, and with it
    went a port that does not exist"""
    blocks, lines = design.get("blocks"), design.get("lines")
    if not isinstance(blocks, dict) or not isinstance(lines, list) or not any(isinstance(b, dict) and b.get("type") in SINKS for b in blocks.values()):
        return
    from fxgraph_lib import GraphError
    for i, ln in enumerate(lines):
        src = blocks.get(ln.get("src")) if isinstance(ln, dict) and isinstance(ln.get("src"), str) else None
        port = str(ln.get("sport", 1)).strip() if isinstance(src, dict) else ""
        if port.lower() == "state" and src.get("type") == "DiscreteIntegrator" or not port:
            continue
        have = output_ports(src)
        if not re.fullmatch(r"\d+(\.0*)?", port) or float(port) < 1 or have is not None and float(port) > have:
            raise GraphError("BAD_CONNECTION", "design.lines[%d].sport" % i, "%s has no output port %s" % (ln["src"], ln.get("sport")))


def check_inputs(inputs, blocks=None):
    """the fields of an input; what they hold is checked where it is read"""
    if not isinstance(inputs, dict) or trusted():
        return
    from fxgraph_lib import GraphError
    first = {}   # one signal has one type
    for n in sorted(inputs, key=lambda x: (len(str(x)), str(x))):
        m, v = re.fullmatch(r"(.*)\[[0-9, ]+\]", str(n), re.S), inputs[n]
        if m and isinstance(v, dict):
            t = v.get("type")
            t = v if t is None else t
            t = tuple(t.get(k) for k in ("s", "wl", "fl")) if isinstance(t, dict) else str(t)
            if first.setdefault(m[1], t) != t:
                raise GraphError("TYPE_MISMATCH", "inputs.%s" % n, "the elements of %s have different types: one signal has one type" % m[1])
    for n, v in inputs.items():
        if isinstance(blocks, dict) and not any(isinstance(blocks.get(x), dict) and blocks[x].get("type") == "Inport"
                                                for x in (n, re.sub(r"\[[0-9, ]+\]$", "", n))):
            raise GraphError("BAD_INPUT", "inputs.%s" % n, "no Inport named %s" % n)
        fields = MADE if isinstance(v, dict) and "kind" in v else INPUT
        for k in sorted(set(v) - set(fields), key=str) if isinstance(v, dict) else ():
            right = " -- write %s" % k.lower() if str(k).lower() in fields else ""
            raise GraphError("BAD_INPUT", "inputs.%s.%s" % (n, k), "unknown field %s; the fields of an input are %s%s" % (k, ", ".join(fields), right))
        if not isinstance(v, dict):
            continue
        t = v.get("type") if isinstance(v.get("type"), dict) else v
        if isinstance(t.get("fl"), int) and abs(t["fl"]) > 256 or isinstance(t.get("type"), str) and _far(t["type"]):
            raise GraphError("BAD_TYPE", "inputs.%s" % n, "a fraction length outside -256 to 256 is not supported")
        if isinstance(v.get("type"), str) and not (_TYPE.fullmatch(v["type"]) and v["type"] == v["type"].strip()):
            raise GraphError("BAD_TYPE", "inputs.%s.type" % n, "%r is no type this engine reads" % v["type"])
        real = v.get("type") in ("double", "single")
        made = "kind" in v
        for k in v:
            here = "inputs.%s.%s" % (n, k)
            if v[k] is None or k in ("s", "wl", "fl") and type(v[k]) is not int or k == "type" and not isinstance(v[k], (str, dict)):
                raise GraphError("BAD_INPUT", here, "%s of an input is %s; got %s" % (k, "a whole number" if k in ("s", "wl", "fl") else
                                 "text or {s, wl, fl}" if k == "type" else "a list of samples", kind_of(v[k])))
            if k == "type" and isinstance(v[k], dict):
                for a in v[k]:
                    if type(v[k][a]) is not int:
                        raise GraphError("BAD_INPUT", here + "." + str(a), "%s of a type is a whole number; got %s" % (a, kind_of(v[k][a])))
            if made and k in ("ints", "vals", "hex") or real and k not in ("type", "vals", "hex") or not real and k in ("vals", "hex") or \
                    k == "hex" and "vals" in v:
                raise GraphError("BAD_INPUT", here, "%s does not go with the other fields of this input: fixed-point data are {s, wl, fl, ints}, "
                                 "double and single {type, vals} or {type, hex}" % k)
            if k in ("ints", "vals", "hex"):
                fits = {"ints": lambda x: type(x) is int, "vals": lambda x: type(x) in (int, float) and math.isfinite(x), "hex": lambda x: type(x) is str}[k]
                if not isinstance(v[k], list):
                    raise GraphError("BAD_INPUT", here, "a list of samples is required")
                wrong = next((i for i, x in enumerate(v[k]) if not fits(x) or v.get("type") == "boolean" and x not in (0, 1)), None)
                if wrong is not None:
                    raise GraphError("BAD_INPUT", here, "sample %d, %r, is not %s" % (wrong, v[k][wrong], {
                        "ints": "a whole number", "vals": "a finite number (give NaN and Inf as hex)", "hex": "a text of hex digits"}[k]))


# blocks whose sample time has a library value of its own: left out it is that one, not the rate of the design
OWN_TIME = {"HDLCounter": ("CountSampTime", "1"), "DiscretePulseGenerator": ("SampleTime", "1"), "PulseGenerator": ("SampleTime", "1"), "DigitalClock": (
    "SampleTime", "1"), "Step": ("SampleTime", "0"), "Ramp": ("SampleTime", "0"), "Sin": ("SampleTime", "0"), "Sine": ("SampleTime", "0"), "SineWave": (
    "SampleTime", "0"), "FromWorkspace": ("SampleTime", "0"), "RandomNumber": ("SampleTime", "0.1"), "UniformRandomNumber": ("SampleTime", "0.1"),
    "BandLimitedWhiteNoise": ("Ts", "0.1"), "RepeatingSequenceInterpolated": ("tsamp", "0.01")}


def _check_own_times(design, hw, stop=None):
    """a design at another rate than 1 with such a block that leaves its sample time out: Simulink stops, or runs the block at a second rate"""
    import plain
    from fxgraph_lib import GraphError
    blocks = {n: b for n, b in design["blocks"].items() if isinstance(b, dict) and isinstance(b.get("type"), str)}
    rates = {plain._period(str(b[k]).strip().strip("[]").replace(",", " ").split()[0]) for b in blocks.values() for k in ("SampleTime", "tsamp", "samptime", "CountSampTime")
             if str(b.get(k, "")).strip().strip("[] ") not in ("", "-1", "inf", "Inf") and str(b[k]).strip().lower()[:4] != "[inf"}
    if not rates and isinstance(hw, dict) and str(hw.get("FixedStep", "")).strip():
        rates = {plain._period(str(hw["FixedStep"]).strip())}
    step = plain._period(str(hw["FixedStep"]).strip()) if isinstance(hw, dict) and str(hw.get("FixedStep", "")).strip() else None
    if step is not None and not isinstance(step, str):   # a step below or above a period of the design makes it a design of two rates
        for n, b in sorted(blocks.items()):
            for k in ("SampleTime", "tsamp", "samptime", "CountSampTime", "Ts"):
                own = OWN_TIME[b["type"]][1] if OWN_TIME.get(b["type"], (None,))[0] == k else ""
                text = str(b.get(k, own)).strip().strip("[] ").replace(",", " ").split()[:1]
                if text and text[0].lower() != "inf" and plain._period(text[0]) not in (-1, 0, step):
                    raise GraphError("UNSUPPORTED", "hw.FixedStep", "FixedStep %s, and %s of %s is %s: this release runs a design at one sample time: write the same "
                                     "at both" % (hw["FixedStep"], k, n, text[0]))
    timeless = sorted(n for n, b in blocks.items() if OWN_TIME.get(b["type"], ("", ""))[1] == "0" and plain._period(str(b.get(
        OWN_TIME[b["type"]][0]) or "0").strip().strip("[] ").replace(",", " ").split()[0]) in (0, -1))
    ports = sorted(n for n, b in blocks.items() if b["type"] == "Inport")
    if step not in (None, 1):   # an Inport without a time of its own would take it from the step, or from its neighbours
        if ports and isinstance(step, str):
            raise GraphError("UNSUPPORTED", "hw.FixedStep", "FixedStep %r is no step that this release reads: write the sample time of the design as a number, or "
                             "leave hw.FixedStep out" % (hw["FixedStep"],))
        for n in ports:
            text = str(blocks[n].get("SampleTime", "-1")).strip().strip("[] ").replace(",", " ").split()[:1]
            if not text or plain._period(text[0]) != step:
                raise GraphError("UNSUPPORTED", "design.blocks.%s.SampleTime" % n, "hw.FixedStep is %s and the Inport %s has no sample time: write the Inport's "
                                 "SampleTime, the same" % (hw["FixedStep"], n))
    if step is None and stop is not None and not rates - {0}:
        raise GraphError("UNSUPPORTED", "stop_time", "stop_time is given and no sample time is written anywhere: Simulink then chooses the step from the stop time: name "
                         "hw.FixedStep or the Inports' SampleTime")
    if step is None and timeless and ports and not rates - {0}:   # nothing in the design names its step: Simulink takes one from the stop time
        raise GraphError("UNSUPPORTED", "design.blocks.%s.SampleTime" % ports[0], "no sample time is written anywhere, and %s has none of its own: Simulink then chooses the "
                         "step from the stop time: write the Inports' SampleTime" % timeless[0])
    rate = next(iter(rates)) if len(rates) == 1 else 1
    for n, b in sorted(blocks.items()):
        k, own = OWN_TIME.get(b["type"], (None, None))
        if k and rate != 1 and str(b.get(k, "")).strip() in ("", "-1") and plain._period(own) != rate:
            raise GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, k), "%s left out is %s, the library value of a %s, and this design runs at %s: write %s as the "
                             "sample time of the design" % (k, own, b["type"], rate, k))


def check_request(req):
    """the parts of a request around its blocks: what must be an object or a list is one"""
    if not isinstance(req, dict) or trusted():
        return
    from fxgraph_lib import GraphError
    for k in ("cost", "catalogue"):
        if k in req:
            raise GraphError("UNSUPPORTED", k, "%s is not in this release: leave it out" % k)
    if req.get("diagnostics") and isinstance(req.get("design"), dict) and isinstance(req["design"].get("blocks"), dict):
        import plain
        for n, b in sorted(req["design"]["blocks"].items()):
            if isinstance(b, dict) and b.get("type") == "Gain" and str(b.get("Multiplication", "")).strip().startswith("Matrix") and plain.size_of(
                    b.get("Gain", "1")) != (1, 1):
                raise GraphError("UNSUPPORTED", "diagnostics", "diagnostics beside the matrix Gain %s is not in this release: leave it out" % n)
    if "hw" in req and not isinstance(req["hw"], dict):
        raise GraphError("BAD_PARAM", "hw", "hardware settings object required")
    for k in req["hw"] if "hw" in req else ():
        if not (isinstance(req["hw"][k], str) or number(req["hw"][k])):
            raise GraphError("BAD_PARAM", "hw.%s" % k, "a hardware setting is text, or a number; got %s" % kind_of(req["hw"][k]))
        if k in ("ProdIntDivRoundTo", "ProdWordSize", "ProdShiftRightIntArith", "ProdEqTarget", "ProdBitPerChar", "ProdBitPerShort", "ProdBitPerInt",
                 "ProdBitPerLong", "ProdBitPerLongLong", "ProdLongLongMode"):
            raise GraphError("BAD_PARAM", "hw.%s" % k, "%s cannot be set for the hardware this release knows (in Simulink the device fixes it): leave it out" % k)
        if k == "ProdHWDeviceType" and req["hw"][k] not in ("Intel->x86-64 (Windows64)", "ASIC/FPGA", "ASIC/FPGA->ASIC/FPGA"):
            raise GraphError("UNSUPPORTED", "hw.%s" % k, "production hardware %r: only 'Intel->x86-64 (Windows64)' and 'ASIC/FPGA' are supported" % (req["hw"][k],))
        if k.startswith("ProdBitPer") and not re.fullmatch(r"\s*[0-9]+\s*", str(req["hw"][k])):
            raise GraphError("BAD_PARAM", "hw.%s" % k, "a number of bits is required; got %r" % (req["hw"][k],))
    if type(req.get("stop_time", "0")) not in (str, int, float):
        raise GraphError("BAD_PARAM", "stop_time", "a stop time is a number or its text; got %s" % kind_of(req["stop_time"]))
    for k in ("nsteps", "settings", "library_paths"):
        if k in req and req[k] is None:
            raise GraphError("BAD_PARAM", k, "null is no value of %s; leave it out" % k)
    design = req.get("design")
    for k, t in (("blocks", dict), ("lines", list)):
        if isinstance(design, dict) and k in design and not isinstance(design[k], t):
            raise GraphError("MISSING_FIELD", "design." + k, "%s is required; got %s" % ("an object" if t is dict else "a list", kind_of(design[k])))
    if isinstance(design, dict):
        check_sources(design)
    if isinstance(design, dict) and isinstance(design.get("blocks"), dict):
        _check_own_times(design, req.get("hw"), req.get("stop_time"))
    if isinstance(design, dict) and "port_types" in design:
        rows = design["port_types"]
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise GraphError("BAD_PARAM", "design.port_types", "a list of {block, type, where} is required, as fxslx writes it")
        for i, r in enumerate(rows):
            for k in r:
                if k not in ("block", "type", "where"):
                    raise GraphError("BAD_PARAM", "design.port_types[%d].%s" % (i, k), "unknown field %s (a port type has block, type and where)" % k)
                if not isinstance(r[k], str):
                    raise GraphError("BAD_PARAM", "design.port_types[%d].%s" % (i, k), "text is required; got %s" % kind_of(r[k]))
    check_inputs(req.get("inputs"), design.get("blocks") if isinstance(design, dict) else None)


def check_settings(settings, paths, blocks):
    """the model settings and the library paths of an export"""
    from fxgraph_lib import GraphError
    if not isinstance(settings, dict):
        raise GraphError("BAD_PARAM", "settings", "an object of model settings is required")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.append(root)
    try:
        from fxsim import _mbuild as M
    except ImportError:   # the engine by itself, without the script library
        raise GraphError("BAD_PARAM", "settings" if settings else "library_paths", "unknown request field: it belongs to the exports of the script library") from None
    known = set(M.CONFIG) | set(M.DEFAULT) | set(M._mquiet.SETTINGS) | {"StopTime", "StartTime", "FixedStep", "Solver", "SolverType", "SolverMode",
                                                                       "ExternalInput", "OutputSaveName", "TimeSaveName"}
    for k in settings:
        if k not in known:
            right = sorted(x for x in known if x.lower() == str(k).lower())
            raise GraphError("UNSUPPORTED" if right else "BAD_PARAM", "settings.%s" % k, "the model setting %s is written in another case; write %s" % (
                k, right[0]) if right else "unknown model setting %s" % k)
        if nothing(settings[k]):
            raise GraphError("BAD_PARAM", "settings.%s" % k, "%s is not a value of a setting" % ("null" if settings[k] is None else settings[k]))
    for k in settings:
        try:
            M.State("m").configure({k: settings[k]})
        except M.FxError as e:
            raise GraphError(e.code, "settings.%s" % k, e.message) from None
    if not isinstance(paths, dict):
        raise GraphError("BAD_PARAM", "library_paths", "an object {block: library path} is required")
    for n in paths:
        if n not in (blocks if isinstance(blocks, dict) else ()) or not isinstance(paths[n], str) or paths[n] not in M.api.CATALOG:
            raise GraphError("BAD_PARAM", "library_paths.%s" % n, "%r is no library path of a block of this design" % (paths[n],))


def launch(env):
    """(environment, pipe) for the one fxgraph that fxopt starts on a design it has lowered itself: a word made for this start stands in the
    environment and in the pipe. The environment alone opens nothing."""
    read, write = os.pipe()
    word = secrets.token_hex(16)
    os.write(write, word.encode())
    os.close(write)
    return dict(env, **{CALLER: "fxopt-verify", WORD: "%d:%s" % (read, word)}), read


@contextlib.contextmanager
def own_design():
    """for the length of one run inside this process: the design is one the engine made itself; no request can ask for it"""
    global _trusted
    was, _trusted = _trusted, True
    try:
        yield
    finally:
        _trusted = was


def trusted():
    """whether this process was started by launch()"""
    global _trusted
    if _trusted is None:
        _trusted = False
        m = re.fullmatch(r"(\d{1,6}):([0-9a-f]{32})", os.environ.get(WORD, ""))
        if m and int(m[1]) > 2 and os.environ.get(CALLER) == "fxopt-verify":
            fd = int(m[1])
            try:
                if stat.S_ISFIFO(os.fstat(fd).st_mode):
                    fcntl.fcntl(fd, fcntl.F_SETFL, fcntl.fcntl(fd, fcntl.F_GETFL) | os.O_NONBLOCK)
                    _trusted = secrets.compare_digest(os.read(fd, 64), m[2].encode())
            except OSError:
                pass
    return _trusted
