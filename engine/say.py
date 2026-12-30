"""What an answer says beside its values, and only where something happened on these inputs: a value that left its type, a decimal sample outside it, an index
outside a table, a setting that was left out or that another one switches off. The answer itself is made before and is not touched: what is needed is worked out
in runs of its own, for a design of at most WORK steps times blocks; beyond that the reply says that it was not looked for. Whatever goes wrong here, the
answer goes out without a word of it."""
import json
import math
import re
from fxpattern import Late
import sys
from fractions import Fraction

import left_out

WORK = 50000
_FIX = Late(r"fixdt\(([01]),(\d+),(-?\d+)\)")
# left out, these take a value of the library that changes what the block does; nobody would guess it from the block's name
SURPRISE = {"Delay": ("DelayLength",), "Saturation": ("UpperLimit", "LowerLimit"), "DeadZone": ("UpperValue", "LowerValue"),
            "RateLimiter": ("RisingSlewLimit", "FallingSlewLimit"), "CompareToConstant": ("const", "relop"), "RelationalOperator": ("Operator",),
            "ShiftArithmetic": ("BitShiftNumber",), "DiscreteFir": ("Coefficients",), "CounterLimited": ("uplimit",), "CounterFreeRunning": ("NumBits",)}


def _type(t):
    if t == "boolean":
        return 0, 1, 0
    m = _FIX.fullmatch(str(t).replace(" ", ""))
    return tuple(map(int, m.groups())) if m else None


def _text(b, k, default=""):
    return str(b.get(k, default)).strip()


def _number(v):
    try:
        return Fraction(str(v).strip())
    except (ValueError, ZeroDivisionError):
        return None


def _rounded(x, how):
    f = math.floor(x)
    r = x - f
    if not r or how == "Floor":
        return f
    if how == "Ceiling":
        return f + 1
    if how in ("Zero", "Simplest"):   # (a decimal sample under Simplest goes toward zero)
        return f if x > 0 else f + 1
    if r != Fraction(1, 2):
        return f + (r > Fraction(1, 2))
    return f + 1 if how == "Nearest" else f + (f % 2) if how == "Convergent" else f + (x > 0)


def _feeds(design):
    into = {}
    for x in design.get("lines") or ():
        into.setdefault(x["dst"], {})[int(float(x.get("dport", 1)))] = x
    return into


def _samples(y):
    for k in ("ints", "bool", "vals"):
        if y.get(k) is not None:
            return y[k]
    return []


def _bounds(low, high, f):
    """floats (a, b, c, d): from a to b a sample surely fits the type, at c and below or at d and above it surely does not, whatever the rounding: a * 2^f is at
    least low, b * 2^f at most high, c * 2^f at most low - 1, d * 2^f at least high + 1. An end that no double holds is moved to the safe side"""
    def ends(n, up):
        v = Fraction(n) / Fraction(2) ** f
        x = float(v)
        return math.nextafter(x, math.inf) if up and x < v else math.nextafter(x, -math.inf) if not up and x > v else x
    try:
        return ends(low, True), ends(high, False), ends(low - 1, False), ends(high + 1, True)
    except OverflowError:
        return math.inf, -math.inf, -math.inf, math.inf


def _decimals(req, types, into):
    """decimal samples that do not fit the type of the conversion they go into"""
    out = []
    for n, b in sorted(req["design"]["blocks"].items()):
        if b["type"] != "DataTypeConversion" or 1 not in into.get(n, {}):
            continue
        src, own = into[n][1]["src"], _type(types.get(n))
        v = req["inputs"].get(src)
        if not isinstance(v, dict) or v.get("type") not in ("double", "single") or not own or not v.get("vals") or \
                "Stored Integer" in _text(b, "ConvertRealWorld"):
            continue
        s, w, f = own
        low, high, count, first = -(1 << (w - 1)) if s else 0, (1 << (w - s)) - 1, 0, None
        a_, b_, c_, d_ = _bounds(low, high, f)
        most = sys.float_info.max
        for i, a in enumerate(v["vals"]):
            if a_ <= a <= b_:   # (exact fractions only for a sample beside an end of the type)
                continue
            if -most <= a <= c_ or d_ <= a <= most:
                count += 1
                first = i if first is None else first
                continue
            if isinstance(a, float) and not math.isfinite(a):
                continue
            if not low <= _rounded(Fraction(a) * Fraction(2) ** f, _text(b, "RndMeth", "Floor")) <= high:
                count += 1
                first = i if first is None else first
        if count:
            how = "is held at the end of the type" if _text(b, "SaturateOnIntegerOverflow", "off") == "on" else "wraps around"
            out.append(dict(code="SAMPLE_OUTSIDE_TYPE", block=n, first_step=first, count=count, message="the sample %r of %s does not fit %s and %s" % (
                v["vals"][first], src, types.get(n), how)))
    return out


def _outside(req, seen, into):
    """indices outside a table or a switch whose setting lets the run go on"""
    out = []
    for n, b in sorted(req["design"]["blocks"].items()):
        kind = b["type"]
        if kind == "DirectLookupND" and _text(b, "DiagnosticForOutOfRangeInput", "Warning") in ("Warning", "None"):
            rows = [r.split() for r in re.sub(r"[\[\],]", " ", str(b.get("Table", ""))).split(";")]
            dims, how = _text(b, "NumberOfTableDimensions", "2"), _text(b, "InputsSelectThisObjectFromTable", "Element")
            size = {1: sum(map(len, rows))} if dims == "1" else {1: len(rows), 2: len(rows[0])} if how == "Element" else {1: len(rows[0])}
            base, what = 0, "outside the table"
        elif kind == "MultiportSwitch" and _text(b, "DiagnosticForDefault", "Error") in ("Warning", "None"):
            base = 0 if _text(b, "DataPortOrder").startswith("Zero") else 1
            size, what = {1: int(_text(b, "Inputs", "3"))}, "no data port"
        else:
            continue
        for port, count in size.items():
            x = into.get(n, {}).get(port)
            y = seen.get(x["src"]) if x and str(x.get("sport", 1)) in ("1", "1.0") else None
            if not y or not count:
                continue
            scale = Fraction(2) ** -y.get("fl", 0)
            bad = [i for i, a in enumerate(_samples(y)) if not base <= math.floor(a * scale) < base + count]
            if bad:
                out.append(dict(code="INDEX_OUTSIDE", block=n, first_step=bad[0], count=len(bad), message="the index %s is %s (%d to %d); %s" % (
                    float(_samples(y)[bad[0]] * scale), what, base, base + count - 1, "the nearest entry was taken" if kind == "DirectLookupND" else
                    "the default port was taken")))
    return out


def _defaults_used(req):
    import blockspec
    out = []
    for n, b in sorted(req["design"]["blocks"].items()):
        kind = b["type"]
        used = {**blockspec.DEFAULTS.get(kind, {}), **blockspec.JSON_LIBRARY_DEFAULTS.get(kind, {})}
        missing = [k for k in SURPRISE.get(kind, ()) if k not in b and used.get(k) is not None]
        if kind == "Delay" and _text(b, "DelayLengthSource", "Dialog") != "Dialog" or kind == "DiscreteFir" and _text(b, "CoefSource", "Dialog parameters") == "Input port" or \
                kind == "ShiftArithmetic" and _text(b, "BitShiftNumberSource", "Dialog") != "Dialog":
            missing = []
        if missing:
            out.append(dict(code="LIBRARY_VALUE_USED", block=n, message="left out, so the library's value was used: %s" % ", ".join("%s %s" % (k, used[k]) for k in missing)))
    return out


def _switched_off(req, types, into):
    """settings that are written and that another setting of the same block switches off"""
    out = []
    for n, b in sorted(req["design"]["blocks"].items()):
        kind, off = b["type"], None
        if kind == "DiscreteIntegrator" and _text(b, "LimitOutput", "off") != "on":
            off = [k for k in ("UpperSaturationLimit", "LowerSaturationLimit") if k in b and _text(b, k).lstrip("+-").lower() != "inf"], "LimitOutput is off"
        elif kind == "ExtractBits":
            what = _text(b, "bitsToExtract", "Upper half")
            off = [k for k, needs in (("numBits", "Range starting with|Range ending with|most significant|least significant"), ("bitIdxRange", "Range of bits")) if k in b and
                   not re.search(needs, what)], "bitsToExtract is %s" % what
        elif kind == "BitwiseOperator" and _text(b, "UseBitMask", "on") == "off":
            off = [k for k in ("BitMask",) if k in b], "UseBitMask is off"
        elif kind == "HDLCounter" and _text(b, "CountType", "Count limited") == "Free running":
            off = [k for k in ("CountMax",) if k in b], "CountType is Free running"
        elif kind == "Switch" and "Threshold" in b and _number(b["Threshold"]) not in (0, Fraction(1, 2)):
            x = into.get(n, {}).get(2)
            if _text(b, "Criteria", "u2 > Threshold") == "u2 ~= 0":
                off = ["Threshold"], "Criteria is u2 ~= 0"
            elif x and types.get(x["src"]) == "boolean" and str(x.get("sport", 1)) in ("1", "1.0"):
                off = ["Threshold"], "the control signal is boolean"
        if off and off[0]:
            out.append(dict(code="NO_EFFECT", block=n, message="%s has no effect: %s" % (" and ".join(off[0]), off[1])))
    return out


def _by_the_host(req, types, into):
    """recorded on Windows: one rounding; the pairs of a vector on Apple silicon: two, by way of double"""
    out = []
    for n, b in sorted(req["design"]["blocks"].items()):
        if b["type"] == "DataTypeConversion" and "single" in (types.get(n), types.get(n + "[1]")):
            x = str(into.get(n, {}).get(1, {}).get("src"))
            t = types.get(x) or types.get(x + "[1]")
            if t != "boolean" and _type(t) and _type(t)[1] - _type(t)[0] > 53:
                out.append(dict(code="HOST", block=n, message="%s into single is rounded once, as Simulink does on Windows: Simulink on Apple silicon may differ in the last bit here" % t))
    return out


def _open_ends(req, into):
    out, blocks = [], req["design"]["blocks"]
    used = {x["src"] for x in req["design"].get("lines") or ()}
    for n, b in sorted(blocks.items()):
        if b["type"] == "Inport" and n not in used:
            out.append(dict(code="NOT_CONNECTED", block=n, message="the Inport drives nothing: its samples are not used"))
        if b["type"] == "Sum":
            text = _text(b, "Inputs", "++").replace("|", "")
            for p in range(1, (int(text) if text.isdigit() else len(text)) + 1):
                if p not in into.get(n, {}):
                    out.append(dict(code="NOT_CONNECTED", block=n, message="input %d has no line and counts as 0" % p))
    return out


def _gone_to_zero(req, whole, types, into, period):
    out = []
    for n, b in sorted(req["design"]["blocks"].items()):
        t = _type(types.get(into.get(n, {}).get(1, {}).get("src"))) if b["type"] == "RateLimiter" else None
        if t and period:
            lost = [k for k in ("RisingSlewLimit", "FallingSlewLimit") if k in b and _number(b[k]) and abs(_number(b[k])) * Fraction(period) * Fraction(2) ** t[2] < Fraction(1, 2)]
            if lost:
                out.append(dict(code="ROUNDED_TO_ZERO", block=n, message="%s times the sample time rounds to 0 in %s: the output cannot move that way" % (
                    " and ".join("%s %s" % (k, b[k]) for k in lost), types.get(into[n][1]["src"]))))
    for where, p in sorted((whole.get("parameter_quantization") or {}).items()):
        m = re.fullmatch(r"design\.blocks\.(.+)\.(\w+)", where)
        if m and isinstance(p, dict) and _number(p.get("used")) == 0 and _number(p.get("written")):
            out.append(dict(code="ROUNDED_TO_ZERO", block=m[1], message="%s %s rounds to 0 in %s" % (m[2], p["written"], p.get("type"))))
    return out


def _in_double(req, types, into):
    out = []
    blocks = req["design"]["blocks"]
    for n, b in sorted(blocks.items()):
        if b["type"] in ("Sum", "Product", "Gain", "MinMax", "Switch") and _type(types.get(n)):
            c = sorted({x["src"] for x in into.get(n, {}).values() if blocks.get(x["src"], {}).get("type") == "Constant" and types.get(x["src"]) in ("double", "single")})
            if c:
                out.append(dict(code="COMPUTED_IN_DOUBLE", block=n, message="%s has no written type and is %s, so %s works in %s here: write its OutDataTypeStr" % (
                    " and ".join(c), types[c[0]], n, types[c[0]])))
    return out


NOT_COUNTED = "not counted on this route: this answer does not say whether a block wrapped or saturated on these inputs"


def beside(req, whole, run):
    """run None: an answer of a later rule, which counts nothing, and the reply says so. {"warnings": [...], "overflow": [...] or a text, "sample_time": ...}: the parts there are. whole: the engine's full answer; run: a request to its full answer"""
    out, notes = {}, []
    try:
        blocks, types, into = req["design"]["blocks"], whole.get("compiled_types") or {}, _feeds(req["design"])
        steps = max([len(_samples(v)) for v in (req.get("inputs") or {}).values() if isinstance(v, dict)] + [len(_samples(y)) for y in whole["outputs"].values()] + [1])
        written = [b.get(k) for b in blocks.values() for k in ("SampleTime", "tsamp", "CountSampTime") if str(b.get(k, "-1")).strip() not in ("-1", "", "inf")]
        step = str((req.get("hw") or {}).get("FixedStep", "")).strip()
        if not written and not step and any(b["type"] == "RateLimiter" or b["type"] == "DiscreteIntegrator" and not _text(b, "IntegratorMethod").startswith("Accumulation") for b in blocks.values()):
            out["sample_time"] = "1 (assumed: none is written; times and rates count by it)"
        small, seen = steps * len(blocks) <= WORK, {}
        for part in (lambda: _decimals(req, types, into), lambda: _defaults_used(req), lambda: _switched_off(req, types, into),
                     lambda: _gone_to_zero(req, whole, types, into, _number(step or (written or ["1"])[0])), lambda: _in_double(req, types, into), lambda: _by_the_host(req, types, into), lambda: _open_ends(req, into)):
            try:
                notes += part()
            except Exception:
                pass
        base = {k: v for k, v in req.items() if k in ("design", "inputs", "hw", "nsteps", "stop_time")}
        fixed = any(t != "boolean" and _type(t) for t in types.values())
        if run is None:
            seen = dict(req.get("inputs") or {})
            if fixed:
                out["overflow"] = NOT_COUNTED
            notes += left_out.other_answer(req, whole, None)
        elif small:
            need = sorted({x["src"] for n, b in blocks.items() if b["type"] in ("DirectLookupND", "MultiportSwitch") for p, x in into.get(n, {}).items() if p in (1, 2)})
            try:
                more = run(dict(base, diagnostics="optional", **({"outputs": sorted(set(whole["outputs"]) | set(need))} if need and not any("[" in x for x in whole["outputs"]) else {})))
            except Exception:
                more = {}
            seen = more.get("outputs") or {}
            for n, v in (req.get("inputs") or {}).items():
                seen.setdefault(n, v)
            counted = (more.get("diagnostics") or {}).get("blocks") or {}
            events = [dict({"block": n, "first_step": min(x for x in (r.get("first_wrap_step"), r.get("first_saturation_step")) if x is not None)},
                           **{k: r[k] for k in ("wraps", "saturations") if r.get(k)}) for n, r in sorted(counted.items()) if r.get("wraps") or r.get("saturations")]
            if events:
                out["overflow"] = events
            elif fixed and "blocks" not in (more.get("diagnostics") or {}):
                out["overflow"] = NOT_COUNTED
            try:   # (no count where the reply says that a block is not counted)
                counted = {} if (more.get("diagnostics") or {}).get("not_counted") else counted
                notes += left_out.other_answer(req, whole, lambda q: run(dict(base, design=q)), counted)
            except Exception:
                pass
        else:
            out["overflow"] = "not checked: a long run; ask with \"diagnostics\": true"
        try:
            notes += _outside(req, seen, into)
        except Exception:
            pass
    except Exception:
        return {}
    if notes:
        out["warnings"] = notes
    return out
