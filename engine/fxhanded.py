"""Types handed back through blocks with an inherited output.

A block typed by back propagation takes its type from the block it drives. When that block inherits its own output type, Simulink may carry a
type back from further on, or stop: it depends on every block on the way, on their numbers of inputs and on the port. This module holds the
arrangements that were recorded in Simulink and answered with the same words and types; any other arrangement is refused. No rule is guessed
from them. Configurations only: kinds of block, numbers of inputs, ports, whether the other inputs have the same type."""
import re
from fxpattern import Late

BACK = "Inherit: Inherit via back propagation"
RULE = "Inherit: Inherit via internal rule"
CONTROL = {"Switch": 1, "MultiportSwitch": 0}
# blocks whose output type never comes from the block behind them
ENDS = ("Outport", "DataTypeConversion", "RelationalOperator", "LogicalOperator", "CompareToConstant", "CompareToZero", "MATLABFunction")
BLOCK = Late(r"([A-Za-z0-9*]+?)(\d+)\.(\d+)((?:<[^>]*>)?=?!?~?\^?)(d?)")
_proven = None


def arrangements(design, asic, words=None):
    """{source: text} for the back-propagated sources with a block of inherited output behind them. The text of one block: kind, number of
    inputs, port; '=' its output type is written, '<..>' another rule than the internal one, '!' inputs of one type asked for, '~' another
    input reaches a back-propagated source too, '^' two of its inputs come from this source, 'd' the inputs' types differ. words: a dict
    that takes {source: signs and word lengths of the blocks the type is handed through and of what they read}"""
    was = getattr(design, "_bp_orig", {})
    kinds, src, types = design.btype, design.src, design.otype
    after = {}
    for d in design.names:
        for j, s in enumerate(src[d]):
            if s is not None:
                after.setdefault(s, []).append((d, j))

    def params(d):
        return was.get(d) or design.params[d]

    def written(d):
        return str(params(d).get("OutDataTypeStr", "Inherit")).strip()

    def own(d):
        t = written(d)
        return kinds[d] in ENDS or bool(t) and not t.startswith("Inherit")
    sources = [n for n in design.names if written(n) == BACK]
    reach = {}
    for n in sources:
        seen, todo = {n}, [n]
        while todo:
            for d, _j in after.get(todo.pop(), ()):
                if d not in seen and not own(d):
                    seen.add(d)
                    todo.append(d)
        reach[n] = seen

    def text(d, j, n, by):
        t, p = written(d), params(d)
        k = "%s%s%d.%d" % ("*" if d[:1] == "\x1d" else "", kinds[d], design.nin[d], j)
        if t and not t.startswith("Inherit"):
            k += "="
        elif t not in ("", "Inherit", RULE, "Inherit: auto"):
            k += "<" + t.split(": ", 1)[-1][:24] + ">"
        if str(p.get("InputSameDT", "off")).lower() in ("on", "true", "1"):
            k += "!"
        rest = [(i, s) for i, s in enumerate(src[d]) if i != j and s is not None]
        if any(s != by and s not in reach[n] and any(s in reach[m] for m in sources if m != n) for _i, s in rest):
            k += "~"
        if any(s != by and s in reach[n] for _i, s in rest):
            k += "^"
        data = [types.get(s) for i, s in rest if i != CONTROL.get(kinds[d])]
        if j != CONTROL.get(kinds[d]) and any(t_ != types.get(by) for t_ in data):
            k += "d"
        if kinds[d] == "Product" and "/" in str(p.get("Inputs", "")):
            k += "/"
        floating[0] = floating[0] or any(t_ in ("double", "single") for t_ in data + [types.get(d), types.get(by)])
        return k

    def walk(d, j, seen, n, by):
        k = text(d, j, n, by)
        if own(d):
            return k
        if d in seen:
            return k + "@"
        if len(seen) > 12:
            return k + "..."
        behind = sorted({walk(e, i, seen | {d}, n, d) for e, i in after.get(d, ())})
        return k + ">" + ("none" if not behind else behind[0] if len(behind) == 1 else "(" + "&".join(behind) + ")")
    out, floating = {}, [False]
    for n in sources:
        floating[0] = False
        first = sorted({walk(d, j, frozenset(), n, n) for d, j in after.get(n, ())})
        whole = "none" if not first else first[0] if len(first) == 1 else "(" + "&".join(first) + ")"
        if ">" in whole:
            out[n] = "%s %s%s>%s" % ("A" if asic else "H", "f " if floating[0] else "", kinds[n], whole)
            if words is not None:
                read = {s for d in reach[n] - {n} for i, s in enumerate(src[d]) if s is not None and i != CONTROL.get(kinds[d])}
                words[n] = " ".join(sorted({"%s:%s" % (kinds[d] if d in reach[n] else "in", word(types.get(d))) for d in reach[n] | read}))
    return out


def word(t):
    return "%s%d" % ("us"[t[0]], t[1]) if isinstance(t, tuple) else str(t)


def proven(key, words=None):
    """recorded as it stands, or recorded with inputs of different types where these are of one type. A loop that stands in LOOPS is
    answered at its own recorded signs and word lengths only"""
    global _proven
    if _proven is None:
        _proven = {k: None for k in PROVEN.split("\n")}
        for line in LOOPS.split("\n"):
            k, w = line.split(" | ")
            _proven[k] = (_proven[k] or set()) | {w}

    def on_record(k):
        return k in _proven and (words is None or _proven[k] is None or words in _proven[k])
    if on_record(key):
        return True
    like = [m.end() for m in BLOCK.finditer(key) if int(m[2]) > 1 and not m[5]][:6]
    for bits in range(1, 1 << len(like)):
        k = key
        for i in reversed(range(len(like))):
            if bits >> i & 1:
                k = k[:like[i]] + "d" + k[like[i]:]
        if on_record(k):
            return True
    return False


def check(design, asic, refuse):
    words = {}
    for n, key in sorted(arrangements(design, asic, words).items()):
        if not proven(key, words[n]):
            way = [m[1] + (" of %s" % m[2] if m[2] != "1" else "") for m in BLOCK.finditer(key.split(">", 1)[1]) if m[1][0] != "*"]
            refuse(n, way + ([] if not proven(key) else ["signs or word lengths not on record"]))


# one arrangement a line: A (ASIC / FPGA) or H (host), the source, the blocks behind it
PROVEN = """A Constant>BitwiseOperator2.0>Outport1.0
A Constant>BitwiseOperator2.1>Outport1.0
A Constant>MinMax2.0>Outport1.0
A Constant>MinMax2.1>(Product2.0d>Outport1.0&RelationalOperator2.0d)
A Constant>MinMax2.1>DataTypeConversion1.0<Inherit via back propaga>
A Constant>MinMax2.1>DataTypeConversion1.0=
A Constant>MinMax2.1>Delay1.0>Outport1.0
A Constant>MinMax2.1>MinMax2.0d>Outport1.0
A Constant>MinMax2.1>Outport1.0
A Constant>MinMax2.1>Product2.0d>Outport1.0
A Constant>MinMax2.1>RelationalOperator2.0d
A Constant>MinMax2.1>Sum2.0=d
A Constant>MinMax2.1>Sum2.0d>Outport1.0
A Constant>Sum2.0<Inherit via back propaga>>Outport1.0=
A Constant>Sum2.0<Inherit via back propaga>d>Outport1.0=
A Constant>Sum2.0>Gain1.0<Same as input>>Outport1.0
A Constant>Sum2.0>Gain1.0=
A Constant>Sum2.0>MinMax2.0=d
A Constant>Sum2.0>MinMax2.0d>Outport1.0
A Constant>Sum2.0>MinMax2.1=d
A Constant>Sum2.0>MinMax2.1d>Outport1.0
A Constant>Sum2.0>Outport1.0
A Constant>Sum2.0>Product2.0=d
A Constant>Sum2.0>Product2.0d>Outport1.0
A Constant>Sum2.0>Product2.1=d
A Constant>Sum2.0>Product2.1d>Outport1.0
A Constant>Sum2.0>Sum2.0=d
A Constant>Sum2.0>Sum2.0d>Outport1.0
A Constant>Sum2.0>Sum2.1=d
A Constant>Sum2.0>Sum2.1d>Outport1.0
A Constant>Sum2.0d>Delay1.0>Outport1.0
A Constant>Sum2.1<Inherit via back propaga>>Outport1.0=
A Constant>Sum2.1<Inherit via back propaga>d>Outport1.0=
A Constant>Sum2.1>(Product2.0d>Outport1.0&RelationalOperator2.0d)
A Constant>Sum2.1>DataTypeConversion1.0<Inherit via back propaga>
A Constant>Sum2.1>DataTypeConversion1.0=
A Constant>Sum2.1>Delay1.0>Outport1.0
A Constant>Sum2.1>Gain1.0<Same as input>>Outport1.0
A Constant>Sum2.1>Gain1.0=
A Constant>Sum2.1>MinMax2.0=d
A Constant>Sum2.1>MinMax2.0d>Outport1.0
A Constant>Sum2.1>MinMax2.1=d
A Constant>Sum2.1>MinMax2.1d>Outport1.0
A Constant>Sum2.1>Outport1.0
A Constant>Sum2.1>Product2.0=d
A Constant>Sum2.1>Product2.0d>Outport1.0
A Constant>Sum2.1>Product2.1=d
A Constant>Sum2.1>Product2.1d>Outport1.0
A Constant>Sum2.1>RelationalOperator2.0=d
A Constant>Sum2.1>RelationalOperator2.0d
A Constant>Sum2.1>Sum2.0=d
A Constant>Sum2.1>Sum2.0d>Outport1.0
A Constant>Sum2.1>Sum2.1=d
A Constant>Sum2.1>Sum2.1d>Outport1.0
A Constant>Sum2.1>UnitDelay1.0>DataTypeConversion1.0<Inherit via back propaga>
A Constant>Sum3.0d>Outport1.0
A Constant>Sum3.1d>Outport1.0
A Constant>Sum3.2>MinMax2.0d>Outport1.0
A Constant>Sum3.2>Product2.0d>Outport1.0
A Constant>Sum3.2>RelationalOperator2.0d
A Constant>Sum3.2>Sum2.0d>Outport1.0
A Constant>Switch3.0>Outport1.0
A Constant>Switch3.0>Switch3.0d>Outport1.0
A Constant>Switch3.0>Switch3.1>Outport1.0
A Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@)
A Constant>Switch3.0^d>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^d@)
A Constant>Switch3.2>(MultiportSwitch3.1d>Outport1.0&Outport1.0)
A Constant>Switch3.2>(MultiportSwitch3.1d>Outport1.0&Product2.0d>Outport1.0)
A Constant>Switch3.2>(Product2.0d>Outport1.0&RelationalOperator2.0d)
A Constant>Switch3.2>(Sum2.0d>Outport1.0&Switch3.0d>Outport1.0)
A Constant>Switch3.2>DataTypeConversion1.0=
A Constant>Switch3.2>Delay1.0>Outport1.0
A Constant>Switch3.2>MinMax2.0d>Outport1.0
A Constant>Switch3.2>MinMax3.0d>Outport1.0
A Constant>Switch3.2>MinMax3.2d>Outport1.0
A Constant>Switch3.2>MultiportSwitch3.1d>Outport1.0
A Constant>Switch3.2>MultiportSwitch3.2d>Outport1.0
A Constant>Switch3.2>Outport1.0
A Constant>Switch3.2>Product2.0d>Outport1.0
A Constant>Switch3.2>Product3.0d>Outport1.0
A Constant>Switch3.2>Product3.2d>Outport1.0
A Constant>Switch3.2>RelationalOperator2.0d
A Constant>Switch3.2>Sum2.0d>Outport1.0
A Constant>Switch3.2>Sum3.0d>Outport1.0
A Constant>Switch3.2>Sum3.2d>Outport1.0
A Constant>Switch3.2>Switch3.0d>Outport1.0
A Constant>Switch3.2^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^d@)
A DataTypeConversion>MinMax2.0>Outport1.0
A DataTypeConversion>MinMax2.1>(Product2.0d>Outport1.0&RelationalOperator2.0d)
A DataTypeConversion>MinMax2.1>DataTypeConversion1.0<Inherit via back propaga>
A DataTypeConversion>MinMax2.1>DataTypeConversion1.0=
A DataTypeConversion>MinMax2.1>Delay1.0>Outport1.0
A DataTypeConversion>MinMax2.1>MinMax2.0d>Outport1.0
A DataTypeConversion>MinMax2.1>Outport1.0
A DataTypeConversion>MinMax2.1>Product2.0d>Outport1.0
A DataTypeConversion>MinMax2.1>RelationalOperator2.0d
A DataTypeConversion>MinMax2.1>Sum2.0=d
A DataTypeConversion>MinMax2.1>Sum2.0d>Outport1.0
A DataTypeConversion>MultiportSwitch3.1>Outport1.0
A DataTypeConversion>Sum2.0d>Delay1.0>Outport1.0
A DataTypeConversion>Sum2.1>(Product2.0d>Outport1.0&RelationalOperator2.0d)
A DataTypeConversion>Sum2.1>DataTypeConversion1.0<Inherit via back propaga>
A DataTypeConversion>Sum2.1>DataTypeConversion1.0=
A DataTypeConversion>Sum2.1>Delay1.0>Outport1.0
A DataTypeConversion>Sum2.1>MinMax2.0d>Outport1.0
A DataTypeConversion>Sum2.1>Outport1.0
A DataTypeConversion>Sum2.1>Product2.0d>Outport1.0
A DataTypeConversion>Sum2.1>RelationalOperator2.0d
A DataTypeConversion>Sum2.1>Sum2.0=d
A DataTypeConversion>Sum2.1>Sum2.0d>Outport1.0
A DataTypeConversion>Sum2.1>UnitDelay1.0>DataTypeConversion1.0<Inherit via back propaga>
A DataTypeConversion>Sum3.0d>Outport1.0
A DataTypeConversion>Switch3.0>Outport1.0
A DataTypeConversion>Switch3.1>Outport1.0
A DataTypeConversion>Switch3.2>(MultiportSwitch3.1d>Outport1.0&Outport1.0)
A DataTypeConversion>Switch3.2>(MultiportSwitch3.1d>Outport1.0&Product2.0d>Outport1.0)
A DataTypeConversion>Switch3.2>(Product2.0d>Outport1.0&RelationalOperator2.0d)
A DataTypeConversion>Switch3.2>(Sum2.0d>Outport1.0&Switch3.0d>Outport1.0)
A DataTypeConversion>Switch3.2>DataTypeConversion1.0=
A DataTypeConversion>Switch3.2>Delay1.0>Outport1.0
A DataTypeConversion>Switch3.2>LogicalOperator3.0d
A DataTypeConversion>Switch3.2>MinMax2.0d>Outport1.0
A DataTypeConversion>Switch3.2>MinMax3.0d>Outport1.0
A DataTypeConversion>Switch3.2>MinMax3.2d>Outport1.0
A DataTypeConversion>Switch3.2>MultiportSwitch3.1d>Outport1.0
A DataTypeConversion>Switch3.2>MultiportSwitch3.2d>Outport1.0
A DataTypeConversion>Switch3.2>Outport1.0
A DataTypeConversion>Switch3.2>Product2.0d>Outport1.0
A DataTypeConversion>Switch3.2>Product3.0d>Outport1.0
A DataTypeConversion>Switch3.2>Product3.2d>Outport1.0
A DataTypeConversion>Switch3.2>RelationalOperator2.0d
A DataTypeConversion>Switch3.2>Sum2.0d>Outport1.0
A DataTypeConversion>Switch3.2>Sum3.0d>Outport1.0
A DataTypeConversion>Switch3.2>Sum3.2d>Outport1.0
A DataTypeConversion>Switch3.2>Switch3.0d>Outport1.0
A DataTypeConversion>UnitDelay1.0>Outport1.0=
A Gain>UnitDelay1.0>Outport1.0=
A Sum>(DataTypeConversion1.0=&Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(DataTypeConversion1.0=&Outport1.0=&UnitDelay1.0@))
A Sum>(DataTypeConversion1.0=&Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>d>(DataTypeConversion1.0=&Outport1.0=&UnitDelay1.0@))
A Sum>(DataTypeConversion1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(DataTypeConversion1.0=&UnitDelay1.0@))
A Sum>(Gain1.0>Outport1.0&Outport1.0&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(Gain1.0>Outport1.0&Outport1.0&UnitDelay1.0@))
A Sum>(Gain1.0>Outport1.0&Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(Gain1.0>Outport1.0&Outport1.0=&UnitDelay1.0@))
A Sum>(Gain1.0>Outport1.0&Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>d>(Gain1.0>Outport1.0&Outport1.0=&UnitDelay1.0@))
A Sum>(Outport1.0&UnitDelay1.0>Outport1.0&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(Outport1.0&UnitDelay1.0>Outport1.0&UnitDelay1.0@))
A Sum>(Outport1.0&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(Outport1.0&UnitDelay1.0@))
A Sum>(Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(Outport1.0=&UnitDelay1.0@))
A Sum>(Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>d>(Outport1.0=&UnitDelay1.0@))
A Sum>UnitDelay1.0>(Gain1.0=&Outport1.0=&Sum2.1<Inherit via back propaga>>UnitDelay1.0@)
A Sum>UnitDelay1.0>(Gain1.0=&Outport1.0=&Sum2.1<Inherit via back propaga>d>UnitDelay1.0@)
A Sum>UnitDelay1.0>(Outport1.0=&Sum2.1<Inherit via back propaga>d>UnitDelay1.0@)
A Sum>UnitDelay1.0>Outport1.0=
H Constant>BitwiseOperator2.0>Outport1.0
H Constant>BitwiseOperator2.1>Outport1.0
H Constant>MinMax2.1>(Product2.0d>Outport1.0&RelationalOperator2.0d)
H Constant>MinMax2.1>DataTypeConversion1.0<Inherit via back propaga>
H Constant>MinMax2.1>DataTypeConversion1.0=
H Constant>MinMax2.1>Delay1.0>Outport1.0
H Constant>MinMax2.1>MinMax2.0d>Outport1.0
H Constant>MinMax2.1>Outport1.0
H Constant>MinMax2.1>Product2.0d>Outport1.0
H Constant>MinMax2.1>RelationalOperator2.0=d
H Constant>MinMax2.1>RelationalOperator2.0d
H Constant>MinMax2.1>Sum2.0=d
H Constant>MinMax2.1>Sum2.0d>Outport1.0
H Constant>Sum2.0<Inherit via back propaga>>Outport1.0=
H Constant>Sum2.0<Inherit via back propaga>d>Outport1.0=
H Constant>Sum2.0>Gain1.0<Same as input>>Outport1.0
H Constant>Sum2.0>Gain1.0=
H Constant>Sum2.0>MinMax2.0=d
H Constant>Sum2.0>MinMax2.0d>Outport1.0
H Constant>Sum2.0>Outport1.0
H Constant>Sum2.0>Outport1.0=
H Constant>Sum2.0>Product2.0=d
H Constant>Sum2.0>Product2.0d>Outport1.0
H Constant>Sum2.0>Sum2.0=d
H Constant>Sum2.0>Sum2.0d>Outport1.0
H Constant>Sum2.0>Sum2.1=
H Constant>Sum2.0>Sum3.2=d
H Constant>Sum2.0d>Delay1.0>Outport1.0
H Constant>Sum2.0d>Sum3.0=d
H Constant>Sum2.0d>Sum3.1=d
H Constant>Sum2.1<Inherit via back propaga>>Outport1.0=
H Constant>Sum2.1<Inherit via back propaga>d>Outport1.0=
H Constant>Sum2.1>(Product2.0d>Outport1.0&RelationalOperator2.0d)
H Constant>Sum2.1>Abs1.0>Switch3.0>Outport1.0
H Constant>Sum2.1>Abs1.0>Switch3.2>Outport1.0
H Constant>Sum2.1>DataTypeConversion1.0<Inherit via back propaga>
H Constant>Sum2.1>DataTypeConversion1.0=
H Constant>Sum2.1>Delay1.0>Outport1.0
H Constant>Sum2.1>Gain1.0=
H Constant>Sum2.1>MinMax2.0=d
H Constant>Sum2.1>MinMax2.0d>Outport1.0
H Constant>Sum2.1>MinMax2.1=d
H Constant>Sum2.1>MinMax2.1d>Outport1.0
H Constant>Sum2.1>Outport1.0
H Constant>Sum2.1>Outport1.0=
H Constant>Sum2.1>Product2.0=d
H Constant>Sum2.1>Product2.0d>Outport1.0
H Constant>Sum2.1>Product2.1=
H Constant>Sum2.1>Product2.1=d
H Constant>Sum2.1>Product2.1d>Outport1.0
H Constant>Sum2.1>RelationalOperator2.0=d
H Constant>Sum2.1>RelationalOperator2.0d
H Constant>Sum2.1>Saturation1.0>Switch3.0>Outport1.0
H Constant>Sum2.1>Sum2.0=d
H Constant>Sum2.1>Sum2.0>Switch3.2>Outport1.0
H Constant>Sum2.1>Sum2.0d>Outport1.0
H Constant>Sum2.1>Sum2.0d>Switch3.0>Outport1.0
H Constant>Sum2.1>Sum2.0d>Switch3.2>Outport1.0
H Constant>Sum2.1>Sum2.0d>UnitDelay1.0>Switch3.0>Outport1.0
H Constant>Sum2.1>Sum2.0d>UnitDelay1.0>Switch3.2>Outport1.0
H Constant>Sum2.1>Sum2.1=
H Constant>Sum2.1>Sum2.1=d
H Constant>Sum2.1>Sum2.1d>Outport1.0
H Constant>Sum2.1>Sum3.1=d
H Constant>Sum2.1>Sum3.2=d
H Constant>Sum2.1>Switch3.0>Outport1.0
H Constant>Sum2.1>Switch3.2>Outport1.0
H Constant>Sum2.1>UnaryMinus1.0>Switch3.0>Outport1.0
H Constant>Sum2.1>UnitDelay1.0>Abs1.0>Switch3.0>Outport1.0
H Constant>Sum2.1>UnitDelay1.0>Abs1.0>Switch3.2>Outport1.0
H Constant>Sum2.1>UnitDelay1.0>DataTypeConversion1.0<Inherit via back propaga>
H Constant>Sum2.1>UnitDelay1.0>Switch3.0>Outport1.0
H Constant>Sum2.1>none
H Constant>Sum2.1d>Sum3.0=d
H Constant>Sum2.1d>Sum3.0>Outport1.0
H Constant>Sum2.1d>Sum3.0d>Outport1.0
H Constant>Sum2.1d>Sum3.2=d
H Constant>Sum2.1d>Sum3.2>Outport1.0
H Constant>Sum2.1d>Sum3.2d>Outport1.0
H Constant>Sum3.0d>Outport1.0
H Constant>Sum3.1d>Outport1.0
H Constant>Sum3.2>MinMax2.0d>Outport1.0
H Constant>Sum3.2>Product2.0d>Outport1.0
H Constant>Sum3.2>RelationalOperator2.0d
H Constant>Sum3.2>Sum2.0d>Outport1.0
H Constant>Sum3.2>UnitDelay1.0>Sum3.0d>Outport1.0
H Constant>Sum3.2d>Outport1.0
H Constant>Switch3.0>Switch3.0>Outport1.0
H Constant>Switch3.0>Switch3.0d>Outport1.0
H Constant>Switch3.0>Switch3.1>Outport1.0
H Constant>Switch3.0>UnitDelay1.0>Switch3.0d>Outport1.0
H Constant>Switch3.0^>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^@)
H Constant>Switch3.0^>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^@)
H Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@)
H Constant>Switch3.0^d>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^d@)
H Constant>Switch3.2>(MultiportSwitch3.1d>Outport1.0&Outport1.0)
H Constant>Switch3.2>(MultiportSwitch3.1d>Outport1.0&Product2.0d>Outport1.0)
H Constant>Switch3.2>(Product2.0d>Outport1.0&RelationalOperator2.0d)
H Constant>Switch3.2>(Sum2.0d>Outport1.0&Switch3.0d>Outport1.0)
H Constant>Switch3.2>*Hold2.0d>UnitDelay1.0>Outport1.0
H Constant>Switch3.2>DataTypeConversion1.0=
H Constant>Switch3.2>Delay1.0>(*Hold2.0d>*Switch3.0<Same as first input>^>*Hold2.0d>UnitDelay1.0>Downsample1.0>Outport1.0&*RelationalOperator2.0&*RelationalOperator2.1&*Switch3.2<Same as first input>^>*Hold2.0d>UnitDelay1.0>Downsample1.0>Outport1.0)
H Constant>Switch3.2>Delay1.0>Outport1.0
H Constant>Switch3.2>Gain1.0=
H Constant>Switch3.2>MinMax2.0d>Outport1.0
H Constant>Switch3.2>MinMax3.0d>Outport1.0
H Constant>Switch3.2>MinMax3.2d>Outport1.0
H Constant>Switch3.2>MultiportSwitch3.1d>Outport1.0
H Constant>Switch3.2>MultiportSwitch3.2d>Outport1.0
H Constant>Switch3.2>Outport1.0
H Constant>Switch3.2>Product2.0d>Outport1.0
H Constant>Switch3.2>Product3.0d>Outport1.0
H Constant>Switch3.2>Product3.2d>Outport1.0
H Constant>Switch3.2>RelationalOperator2.0=d
H Constant>Switch3.2>RelationalOperator2.0d
H Constant>Switch3.2>Sum2.0d>Outport1.0
H Constant>Switch3.2>Sum3.0=
H Constant>Switch3.2>Sum3.0d>Outport1.0
H Constant>Switch3.2>Sum3.2d>Outport1.0
H Constant>Switch3.2>Switch3.0d>Outport1.0
H Constant>Switch3.2>UnitDelay1.0>Switch3.0d>Outport1.0
H Constant>Switch3.2^>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^@)
H Constant>Switch3.2^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^d@)
H Constant>UnitDelay1.0>Outport1.0=
H DataTypeConversion>MinMax2.1>(Product2.0d>Outport1.0&RelationalOperator2.0d)
H DataTypeConversion>MinMax2.1>DataTypeConversion1.0<Inherit via back propaga>
H DataTypeConversion>MinMax2.1>DataTypeConversion1.0=
H DataTypeConversion>MinMax2.1>Delay1.0>Outport1.0
H DataTypeConversion>MinMax2.1>MinMax2.0d>Outport1.0
H DataTypeConversion>MinMax2.1>Outport1.0
H DataTypeConversion>MinMax2.1>Product2.0d>Outport1.0
H DataTypeConversion>MinMax2.1>RelationalOperator2.0d
H DataTypeConversion>MinMax2.1>Sum2.0=d
H DataTypeConversion>MinMax2.1>Sum2.0d>Outport1.0
H DataTypeConversion>MultiportSwitch3.1>Outport1.0
H DataTypeConversion>Sum2.0>Outport1.0
H DataTypeConversion>Sum2.0d>Delay1.0>Outport1.0
H DataTypeConversion>Sum2.1>(Product2.0d>Outport1.0&RelationalOperator2.0d)
H DataTypeConversion>Sum2.1>Abs1.0>Switch3.0>Outport1.0
H DataTypeConversion>Sum2.1>DataTypeConversion1.0<Inherit via back propaga>
H DataTypeConversion>Sum2.1>DataTypeConversion1.0=
H DataTypeConversion>Sum2.1>Delay1.0>Outport1.0
H DataTypeConversion>Sum2.1>MinMax2.0d>Outport1.0
H DataTypeConversion>Sum2.1>Outport1.0
H DataTypeConversion>Sum2.1>Product2.0d>Outport1.0
H DataTypeConversion>Sum2.1>RelationalOperator2.0d
H DataTypeConversion>Sum2.1>Saturation1.0>Switch3.0>Outport1.0
H DataTypeConversion>Sum2.1>Saturation1.0>Switch3.2>Outport1.0
H DataTypeConversion>Sum2.1>Sum2.0=d
H DataTypeConversion>Sum2.1>Sum2.0d>Outport1.0
H DataTypeConversion>Sum2.1>Sum2.0d>Switch3.0>Outport1.0
H DataTypeConversion>Sum2.1>Sum2.0d>Switch3.2>Outport1.0
H DataTypeConversion>Sum2.1>Sum2.0d>UnitDelay1.0>Switch3.0>Outport1.0
H DataTypeConversion>Sum2.1>Sum2.0d>UnitDelay1.0>Switch3.2>Outport1.0
H DataTypeConversion>Sum2.1>Switch3.0>Outport1.0
H DataTypeConversion>Sum2.1>Switch3.2>Outport1.0
H DataTypeConversion>Sum2.1>UnaryMinus1.0>Switch3.0>Outport1.0
H DataTypeConversion>Sum2.1>UnitDelay1.0>Abs1.0>Switch3.0>Outport1.0
H DataTypeConversion>Sum2.1>UnitDelay1.0>Abs1.0>Switch3.2>Outport1.0
H DataTypeConversion>Sum2.1>UnitDelay1.0>DataTypeConversion1.0<Inherit via back propaga>
H DataTypeConversion>Sum2.1>UnitDelay1.0>Switch3.0>Outport1.0
H DataTypeConversion>Sum2.1>UnitDelay1.0>Switch3.2>Outport1.0
H DataTypeConversion>Sum2.1d>Sum3.0>Outport1.0
H DataTypeConversion>Sum3.0d>Outport1.0
H DataTypeConversion>Sum3.1d>Outport1.0
H DataTypeConversion>Sum3.2d>Outport1.0
H DataTypeConversion>Switch3.0>Outport1.0
H DataTypeConversion>Switch3.0>Switch3.0d>Outport1.0
H DataTypeConversion>Switch3.1>Outport1.0
H DataTypeConversion>Switch3.2>(MultiportSwitch3.1d>Outport1.0&Outport1.0)
H DataTypeConversion>Switch3.2>(MultiportSwitch3.1d>Outport1.0&Product2.0d>Outport1.0)
H DataTypeConversion>Switch3.2>(Product2.0d>Outport1.0&RelationalOperator2.0d)
H DataTypeConversion>Switch3.2>(Sum2.0d>Outport1.0&Switch3.0d>Outport1.0)
H DataTypeConversion>Switch3.2>DataTypeConversion1.0=
H DataTypeConversion>Switch3.2>Delay1.0>Outport1.0
H DataTypeConversion>Switch3.2>LogicalOperator3.0d
H DataTypeConversion>Switch3.2>MinMax2.0d>Outport1.0
H DataTypeConversion>Switch3.2>MinMax3.0d>Outport1.0
H DataTypeConversion>Switch3.2>MinMax3.2d>Outport1.0
H DataTypeConversion>Switch3.2>MultiportSwitch3.1d>Outport1.0
H DataTypeConversion>Switch3.2>MultiportSwitch3.2d>Outport1.0
H DataTypeConversion>Switch3.2>Outport1.0
H DataTypeConversion>Switch3.2>Product2.0d>Outport1.0
H DataTypeConversion>Switch3.2>Product3.0d>Outport1.0
H DataTypeConversion>Switch3.2>Product3.2d>Outport1.0
H DataTypeConversion>Switch3.2>RelationalOperator2.0d
H DataTypeConversion>Switch3.2>Sum2.0d>Outport1.0
H DataTypeConversion>Switch3.2>Sum3.0=
H DataTypeConversion>Switch3.2>Sum3.0d>Outport1.0
H DataTypeConversion>Switch3.2>Sum3.2d>Outport1.0
H DataTypeConversion>Switch3.2>Switch3.0d>Outport1.0
H DataTypeConversion>UnitDelay1.0>Outport1.0=
H Gain>UnitDelay1.0>Outport1.0=
H Lookup1D>(Gain1.0>Outport1.0&Outport1.0=)
H Product>UnitDelay1.0>Outport1.0=
H Sum>(DataTypeConversion1.0=&Outport1.0&Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>d>(DataTypeConversion1.0=&Outport1.0&Outport1.0=&UnitDelay1.0@))
H Sum>(DataTypeConversion1.0=&Outport1.0&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(DataTypeConversion1.0=&Outport1.0&UnitDelay1.0@))
H Sum>(DataTypeConversion1.0=&Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(DataTypeConversion1.0=&Outport1.0=&UnitDelay1.0@))
H Sum>(DataTypeConversion1.0=&Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>d>(DataTypeConversion1.0=&Outport1.0=&UnitDelay1.0@))
H Sum>(DataTypeConversion1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(DataTypeConversion1.0=&UnitDelay1.0@))
H Sum>(Gain1.0>Outport1.0&Outport1.0&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(Gain1.0>Outport1.0&Outport1.0&UnitDelay1.0@))
H Sum>(Gain1.0>Outport1.0&Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(Gain1.0>Outport1.0&Outport1.0=&UnitDelay1.0@))
H Sum>(Gain1.0>Outport1.0&Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>d>(Gain1.0>Outport1.0&Outport1.0=&UnitDelay1.0@))
H Sum>(Outport1.0&Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>d>(Outport1.0&Outport1.0=&UnitDelay1.0@))
H Sum>(Outport1.0&UnitDelay1.0>Outport1.0&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(Outport1.0&UnitDelay1.0>Outport1.0&UnitDelay1.0@))
H Sum>(Outport1.0&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(Outport1.0&UnitDelay1.0@))
H Sum>(Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>>(Outport1.0=&UnitDelay1.0@))
H Sum>(Outport1.0=&UnitDelay1.0>Sum2.1<Inherit via back propaga>d>(Outport1.0=&UnitDelay1.0@))
H Sum>Gain1.0>Outport1.0
H Sum>Product2.0d>Outport1.0
H Sum>UnitDelay1.0>(Gain1.0=&Outport1.0=&Sum2.1<Inherit via back propaga>>UnitDelay1.0@)
H Sum>UnitDelay1.0>(Gain1.0=&Outport1.0=&Sum2.1<Inherit via back propaga>d>UnitDelay1.0@)
H Sum>UnitDelay1.0>(Outport1.0=&Sum2.1<Inherit via back propaga>d>UnitDelay1.0@)
H Sum>UnitDelay1.0>Outport1.0="""
# counter loops with a Switch and a Sum by the internal rule: the signs and word lengths each was recorded at
LOOPS = """A Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:s12 Sum:s13 Switch:s12 UnitDelay:s12 in:s12
A Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:s16 Sum:s17 Switch:s16 UnitDelay:s16 in:s16
A Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:s17 Sum:s18 Switch:s17 UnitDelay:s17 in:s17
A Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:s2 Sum:s3 Switch:s2 UnitDelay:s2 in:s2
A Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:s24 Sum:s25 Switch:s24 UnitDelay:s24 in:s24
A Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:s31 Sum:s32 Switch:s31 UnitDelay:s31 in:s31
A Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:s32 Sum:s33 Switch:s32 UnitDelay:s32 in:s32
A Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:s8 Sum:s9 Switch:s8 UnitDelay:s8 in:s8
A Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:u16 Sum:u17 Switch:u16 UnitDelay:u16 in:u16
A Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:u2 Sum:u3 Switch:u2 UnitDelay:u2 in:u2
A Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:u24 Sum:u25 Switch:u24 UnitDelay:u24 in:u24
A Constant>Switch3.0^d>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^d@) | Constant:s12 Sum:s13 Switch:s12 UnitDelay:s12 in:s12
A Constant>Switch3.0^d>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^d@) | Constant:s8 Sum:s9 Switch:s8 UnitDelay:s8 in:s8
A Constant>Switch3.0^d>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^d@) | Constant:u12 Sum:u13 Switch:u12 UnitDelay:u12 in:u12
A Constant>Switch3.0^d>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^d@) | Constant:u16 Sum:u17 Switch:u16 UnitDelay:u16 in:u16
A Constant>Switch3.0^d>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^d@) | Constant:u8 Sum:u9 Switch:u8 UnitDelay:u8 in:u8
A Constant>Switch3.2^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^d@) | Constant:s17 Sum:s18 Switch:s17 UnitDelay:s17 in:s17
A Constant>Switch3.2^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^d@) | Constant:s2 Sum:s3 Switch:s2 UnitDelay:s2 in:s2
A Constant>Switch3.2^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^d@) | Constant:s4 Sum:s5 Switch:s4 UnitDelay:s4 in:s4
A Constant>Switch3.2^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^d@) | Constant:s8 Sum:s9 Switch:s8 UnitDelay:s8 in:s8
H Constant>Switch3.0^>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^@) | Constant:s16 Sum:s16 Switch:s16 UnitDelay:s16 in:s16
H Constant>Switch3.0^>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^@) | Constant:s8 Sum:s8 Switch:s8 UnitDelay:s8 in:s8
H Constant>Switch3.0^>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^@) | Constant:u16 Sum:u16 Switch:u16 UnitDelay:u16 in:u16
H Constant>Switch3.0^>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^@) | Constant:s16 Sum:s16 Switch:s16 UnitDelay:s16 in:s16
H Constant>Switch3.0^>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^@) | Constant:s8 Sum:s8 Switch:s8 UnitDelay:s8 in:s8
H Constant>Switch3.0^>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^@) | Constant:u16 Sum:u16 Switch:u16 UnitDelay:u16 in:u16
H Constant>Switch3.0^>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^@) | Constant:u8 Sum:u8 Switch:u8 UnitDelay:u8 in:u8
H Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:s12 Sum:s16 Switch:s12 UnitDelay:s12 in:s12
H Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:s2 Sum:s8 Switch:s2 UnitDelay:s2 in:s2
H Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:s31 Sum:s32 Switch:s31 UnitDelay:s31 in:s31
H Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:u24 Sum:u32 Switch:u24 UnitDelay:u24 in:u24
H Constant>Switch3.0^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.2^d@) | Constant:u31 Sum:u32 Switch:u31 UnitDelay:u31 in:u31
H Constant>Switch3.0^d>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^d@) | Constant:s12 Sum:s16 Switch:s12 UnitDelay:s12 in:s12
H Constant>Switch3.0^d>UnitDelay1.0>(RelationalOperator2.0d&Sum2.0>Switch3.2^d@) | Constant:u12 Sum:u16 Switch:u12 UnitDelay:u12 in:u12
H Constant>Switch3.2^>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^@) | Constant:s16 Sum:s16 Switch:s16 UnitDelay:s16 in:s16
H Constant>Switch3.2^>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^@) | Constant:s32 Sum:s32 Switch:s32 UnitDelay:s32 in:s32
H Constant>Switch3.2^>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^@) | Constant:s8 Sum:s8 Switch:s8 UnitDelay:s8 in:s8
H Constant>Switch3.2^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^d@) | Constant:s12 Sum:s16 Switch:s12 UnitDelay:s12 in:s12
H Constant>Switch3.2^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^d@) | Constant:s2 Sum:s8 Switch:s2 UnitDelay:s2 in:s2
H Constant>Switch3.2^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^d@) | Constant:s4 Sum:s8 Switch:s4 UnitDelay:s4 in:s4
H Constant>Switch3.2^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^d@) | Constant:u12 Sum:u16 Switch:u12 UnitDelay:u12 in:u12
H Constant>Switch3.2^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^d@) | Constant:u24 Sum:u32 Switch:u24 UnitDelay:u24 in:u24
H Constant>Switch3.2^d>UnitDelay1.0>(Outport1.0&Sum2.0>Switch3.0^d@) | Constant:u31 Sum:u32 Switch:u31 UnitDelay:u31 in:u31"""
