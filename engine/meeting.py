"""The table of what recordings show: an answer goes out only where, for every block of the design, each of its settings (the text of an option, the
class of a number) was seen for that type of block in at least three designs whose recorded Simulink output equals this engine at every sample; and at a
block with several inputs also the classes of the types of inputs 1 and 2 together with the distance of the fractions. It only refuses; it changes no
answer. engine/meeting_table.json is written by a program from recordings; blocks that took fewer than three values there (two for a boolean) are not
counted."""
import functools
import json
import math
import os
import re
import once_each
from fxpattern import Late
from fractions import Fraction

OFF = False      # the program that writes the table looks at designs without asking it
PORTS = frozenset(("Terminator",))
BOOLEANS = "input 1 boolean, input 2 boolean, fractions apart 0"
QUIET = frozenset("""Position ZOrder BackgroundColor ForegroundColor ShowName NamePlacement NameLocation FontName FontSize FontWeight FontAngle Orientation
    DropShadow HideAutomaticName Description Tag AttributesFormatString BlockMirror BlockRotation Name ContentPreviewEnabled Port SampleTime type
    StateName Script""".split())
STATE = ("InitialCondition", "InitialConditions", "InitialStates", "InitialDenominatorStates", "vinit", "ic", "InitialOutput", "outputBufInitCond", "IC")
_NUMBER = Late(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_FIX = Late(r"fixdt\(\s*([01])\s*,\s*(\d+)\s*,\s*(-?\d+)\s*\)")




@once_each.by_text
def value_class(name, text, own=None, choice=False, table=False):
    """the class of a written value; own: (sign, word, fraction) of the block's output, for an initial value past its range; choice: the parameter
    is a list of options, whose text is the class; table: a list of a table in one dimension, whose length is told up to 1,024"""
    t = str(text).strip()
    if t == "":
        return "empty"
    if name in ("Inputs", "Outputs", "NumInputs", "NumOutputs", "NumDelays", "IconShape"):   # a count, or a list of signs
        if re.fullmatch(r"\+?\d+", t):
            return "a count of " + ("%d" % int(t) if int(t) < 3 else "3 to 8" if int(t) < 9 else "more than 8")
        signs = t.replace("|", "").replace(" ", "")
        if re.fullmatch(r"[-+*/]{3,}", signs):
            return "%s signs of %s" % ("3 to 8" if len(signs) < 9 else "more than 8", " and ".join(sorted(set(signs))))
        return signs if re.fullmatch(r"[-+*/]+", signs) else "a list of names"
    if name in ("GotoTag", "OutputSignals", "AssignedSignals"):
        return "a name"
    if choice and not _NUMBER.fullmatch(t):
        return t[:80]
    if re.fullmatch(r"(?:bin|hex)2dec\('[^']*'\)", t):
        return t[:7]
    if re.fullmatch(r"\{[^{}]*\}", t):
        return "a list in braces" + (", a negative one in it" if "-" in t else "")
    body = t[1:-1] if t.startswith("[") and t.endswith("]") else t
    parts = [x for x in re.split(r"[\s,;]+", body) if x]
    if not all(_NUMBER.fullmatch(x) for x in parts):
        made = set(m[0][0] == "u" and "unsigned" or m[0][0] == "i" and "signed" or m[0] for m in re.findall(r"\b((?:u?int(?:8|16|32|64)|single|double|logical))\s*\(()", t))
        if re.search(r"0[xXbB][0-9A-Fa-f]", t):
            made.add("hex or binary")
        if made:
            return "typed %s%s" % (" and ".join(sorted(made)), " in a bracket" if "[" in t else "")
        if "[" in t or ":" in t:
            return "expression in a bracket"
        return "expression" if re.fullmatch(r"[-+]?(?:\d|\.\d|sqrt|pi|exp|log)[^A-Z]*|\(.*", t) else t[:80]
    if not parts:
        return "empty bracket"
    v = [float(x) for x in parts]
    long_ = any(Fraction(x).denominator == 1 and Fraction(x) != Fraction(float(x)) or len(re.sub(r"[eE].*|\D", "", x).strip("0")) > 17 for x in parts)
    if long_:
        return ("a number" if len(v) == 1 else "a vector with a number") + " of more digits than a double holds"
    size = "" if len(v) == 1 else "2-4 values" if len(v) < 5 else "5-16 values" if len(v) < 17 else "more values" if not table else next(
        ("%s values" % t for n, t in ((64, "17-64"), (256, "65-256"), (1024, "257-1024")) if len(v) <= n), "more than 1024 values")
    if ";" in body:
        size += ", rows"
    if len(v) == 1:
        if own and name in STATE:
            s, w, f = own
            top = math.ldexp(1.0, w - s - f)
            if v[0] > top or v[0] < (-top if s else 0):
                return "past the type"
        return "0" if v[0] == 0 else ("negative " if v[0] < 0 else "") + ("whole" if v[0].is_integer() else "fraction") + (
            ", a power of 2" if abs(math.frexp(v[0])[0]) == 0.5 else "")
    if name.startswith("Breakpoints"):
        steps = {b - a for a, b in zip(v, v[1:])}
        size += ", even steps" + (" of a power of 2" if math.frexp(next(iter(steps)))[0] == 0.5 else "") if len(steps) == 1 else ", uneven steps"
    return size + (", all 0" if not any(v) else ", signs differ" if min(v) < 0 < max(v) else "")


TABLES = frozenset((("DirectLookupND", "Table"), ("Lookup1D", "Table"), ("Lookup1D", "BreakpointsForDimension1")))
_NUMBERS = Late(r"\[[-+\d.eE\s,;]*\]")


def plain_value(text):
    """the numbers a written expression gives ([1/64 0.5] is [0.015625 0.5]), as plain text for value_class; None where the text is plain already or is
    none this engine reads"""
    import fxnum
    t = str(text).strip()
    body = t[1:-1] if t.startswith("[") and t.endswith("]") else t
    if all(_NUMBER.fullmatch(x) for x in re.split(r"[\s,;]+", body) if x):
        return None
    c = fxnum.canonical(t, "vector" if ":" in t else "any")
    if isinstance(c, fxnum.NumError):
        c = fxnum.canonical(t, "typed")
    if isinstance(c, fxnum.NumError):
        return None

    def one(m):
        v = Fraction(m[0])
        f = float(v)
        return repr(f) if Fraction(f) == v or v.denominator != 1 else str(v.numerator)
    c = re.sub(r"[+-]?\d+/\d+", one, str(c))
    body = c[1:-1] if c.startswith("[") and c.endswith("]") else c
    return c if all(_NUMBER.fullmatch(x) for x in re.split(r"[\s,;]+", body) if x) else None


def is_choice(kind, name, default):
    """whether a parameter takes one of a list of texts: the engine's lists know it, or its default is a text and no number"""
    import fxgraph_lib as G
    if G.ENUM_OPTIONS.get((kind, name)) or G.ENUM_OPTIONS.get((None, name)) or name in G.ON_OFF_FLAGS:
        return True
    d = "" if default is None else str(default).strip()
    return name in ("Inputs", "Operator", "relop", "logicop", "Function", "mode") or bool(d) and not re.match(r"[\[+\-.\d{(]", d) and \
        name not in ("Table", "Value", "Script")


def _bits(t):
    """(signed, word, fraction) of a compiled type, None for a floating or unknown one"""
    t = str(t).strip()
    m = _FIX.fullmatch(t)
    if m:
        return tuple(map(int, m.groups()))
    n = re.fullmatch(r"(u?)int(8|16|32|64)", t)
    return (0, 1, 0) if t == "boolean" else (int(not n[1]), int(n[2]), 0) if n else None


def _same(a, b):
    a, b = str(a).strip(), str(b).strip()
    if a == b:
        return True
    try:
        return float(a) == float(b)
    except ValueError:
        return False


@functools.lru_cache(maxsize=1)
def _defaults():
    import fxgraph_lib as G
    import parameter_names
    known = {t: dict(v["defaults"]) for t, v in G.catalogue().items()}
    import fxiir
    import fxsources
    import block_lowering
    for t in ("DiscreteFilter", "DiscreteTransferFcn"):
        known[t] = dict(fxiir.DEFAULTS)
    known["BiquadFilter"] = dict(fxiir.BQ_DEFAULTS)
    for t, v in block_lowering.DEFAULTS.items():
        known.setdefault(t, {}).update(v)
    for t, v in fxsources.DEFAULTS.items():
        known[t] = dict(v)
    for t in ("Inport", "Outport"):   # the library values of the settings of a port that the engine does not read
        known[t] = dict({"Unit": "inherit", "IconDisplay": "Port number", "OutMin": "[]", "OutMax": "[]", "StorageClass": "Auto", "VarSizeSig": "Inherit",
                         "SignalType": "auto", "PortDimensions": "-1"}, **known.get(t, {}))
    known["Inport"].setdefault("OutputFunctionCall", "off")
    known["Outport"].setdefault("EnsureOutportIsVirtual", "off")
    for v in known.values():
        v.setdefault("StateStorageClass", "Auto")
    return known, parameter_names.NAMES


def _coarse(t):
    """the class of a type: signed or unsigned, its binary point inside the word (i), left of it (a) or right of it (n)"""
    b = _bits(t)
    if b is None or str(t).strip() == "boolean":
        return str(t).strip()
    s, w, f = b
    return ("s" if s else "u") + ("n" if f < 0 else "i" if f <= w else "a")


SAME_BLOCK = {"SineWave": "Sin", "Sine": "Sin", "PulseGenerator": "DiscretePulseGenerator"}   # (other names of one block of the library)


_SEEN = once_each.Kept()


def features(request, reply):
    """[(block, type, its settings, its inputs or None)] of an answered request"""
    design = request.get("design") or {}
    blocks = {n: b for n, b in (design.get("blocks") or {}).items() if isinstance(b, dict)}
    types = dict(reply.get("compiled_types") or {})
    ports = reply.get("compiled_port_types") or {}
    for n, v in (request.get("inputs") or {}).items():
        if isinstance(v, dict):
            t = v.get("type")
            t = t if isinstance(t, dict) else v if t is None else t
            types.setdefault(n, "fixdt(%s,%s,%s)" % tuple(t.get(k) for k in ("s", "wl", "fl")) if isinstance(t, dict) else t)
    fed = {}
    for x in design.get("lines") or []:
        if isinstance(x, dict) and x.get("src") in blocks and x.get("dst") in blocks:
            port = str(x.get("dport", 1))
            fed.setdefault(x["dst"], {})[int(float(port)) if port.replace(".", "", 1).isdigit() else port] = x

    def type_of(n, port=1):
        if str(port) not in ("1", "1.0"):
            p = ports.get(n)
            return str(p.get(str(port), "?")) if isinstance(p, dict) else "?"
        return str(types.get(n, types.get(n + "[1]", "?")))
    defaults, _ = _defaults()
    out = []
    for n, b in sorted(blocks.items()):   # (by name: the order of the JSON says nothing)
        kind = SAME_BLOCK.get(b.get("type"), b.get("type"))
        if kind in PORTS:
            continue
        own = _FIX.fullmatch(type_of(n))
        own = tuple(map(int, own.groups())) if own else _bits(type_of(n))
        base = defaults.get(kind, {})
        key = repr((kind, b, own))
        f = _SEEN.get(key)
        for k in sorted((set(base) | set(b)) - QUIET) if f is None else ():
            f = f if f is not None else []
            if k.endswith("DataTypeStr") and str(b.get(k, "")).strip().lower().startswith("inherit"):   # a rule the block may not offer
                f.append("%s = %s" % (k, str(b[k]).strip()))
            if not k.startswith("_") and not k.endswith("DataTypeStr"):
                v = b.get(k, base.get(k))
                f.append("%s = %s" % (k, "default" if k not in b or k in base and _same(v, base[k]) else value_class(k, v, own, is_choice(kind, k, base.get(k)), (kind, k) in TABLES)))
                if k in b and f[-1] != k + " = default" and not is_choice(kind, k, base.get(k)):
                    plain = plain_value(v)   # an expression is held to the class of its value too: [1/64 ...] of 1,024 entries is a list of 1,024
                    if plain is not None:
                        f.append("%s = %s" % (k, "default" if k in base and _same(plain, base[k]) else value_class(k, plain, own, False, (kind, k) in TABLES)))
                    elif "[" in str(v) and not _NUMBERS.fullmatch(str(v).strip()) and len(re.findall(r"[^\s,;\[\]]+", str(v))) > 16:
                        f.append("%s = a list of more than 16 entries that are not plain numbers" % k)   # (its size is seen, its values are not)
        if f is None:
            f = []
        _SEEN.put(key, f)   # (one list for equal blocks: it is read, never written into)
        meet = None
        into = {p: type_of(x["src"], x.get("sport", 1)) for p, x in fed.get(n, {}).items()}
        if 1 in into and 2 in into:
            known = [_bits(t) for t in into.values()]
            far = max(t[2] for t in known) - min(t[2] for t in known) if all(known) else None
            meet = "input 1 %s, input 2 %s, fractions apart %s" % (_coarse(into[1]), _coarse(into[2]), "no" if far is None else
                                                                 "0" if not far else "1-31" if far < 32 else "32 or more")
        out.append((n, kind, f, meet))
    return out


@functools.lru_cache(maxsize=1)
def table():
    """{"settings": {type: {setting: designs}}, "inputs": {type: {inputs: designs}}}; three stands for three or more"""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "meeting_table.json"), encoding="utf-8") as f:
        return json.load(f)


MOST = {("Lookup2D", "Table"): 1024, ("DirectLookupND", "Table"): 1024, ("DiscreteFir", "Coefficients"): 1024}   # what the engine computes at most, whatever the kind of the list


def _entries(text):
    return [x for x in re.split(r"[\s,;]+", str(text).strip().strip("[]")) if x]


def _limit(kind, setting, b):
    """(parameter, words) for a list that is too long: how many entries it has, of which kind, and up to how many are answered"""
    name, _, cls = setting.partition(" = ")
    m = re.match(r"(\d+|more)[- ]\S* ?(?:than 1024 )?values", cls)
    if not m or name not in b:
        return None
    have, best, rest = len(_entries(plain_value(b[name]) or b[name])), 0, re.sub(r"^.*?values", "", cls)
    for t, n in table()["settings"].get(kind, {}).items():   # the same signs, steps and rows, in another length
        u = re.fullmatch(re.escape(name) + r" = (?:\d+-)?(\d+|more) values(.*)", t)
        if u and n >= 3 and u[2] == rest:
            best = max(best, MOST.get((kind, name), 0) if u[1] == "more" else int(u[1]))
    if not best or have <= best:
        return None
    kinds = [x for x in rest.split(", ") if x and x not in ("signs differ", "rows")] + ["both signs" if "signs differ" in rest else "one sign"] + ["several rows"] * ("rows" in rest)
    return name, "%s: %s has %d entries; a list of this kind (%s) is answered up to %d entries in this release" % (kind, name, have, ", ".join(kinds), best)


def too_long(kind, b):
    """(parameter, words) where a list is longer than the engine computes at all; asked before the design is read further"""
    for (k, name), most in MOST.items():
        if k == kind and name in b and (kind != "DirectLookupND" or str(b.get("NumberOfTableDimensions", "2")).strip() == "1"):
            text = plain_value(b[name]) or str(b[name])
            if len(_entries(text)) > most:
                return _limit(kind, "%s = %s" % (name, value_class(name, text, None, False, (kind, name) in TABLES)), b) or (
                    name, "%s: %s has %d entries; up to %d are answered in this release" % (kind, name, len(_entries(text)), most))
    return None


def missing(kind, settings, inputs):
    """(what the table does not hold three times, how many times it holds it), None when it holds all"""
    seen = table()["settings"].get(kind)
    if seen is None:
        return ("the block itself", 0)
    for x in settings:
        if seen.get(x, 0) < 3:
            return x, seen.get(x, 0)
    n = 3 if inputs is None else table()["inputs"].get(kind, {}).get(inputs, 0)
    return (inputs, n) if n < 3 else None


# kinds of lists of a table in two dimensions that have recordings of their own, all on words of at most 24 bits
LATER_LISTS = {"more values, rows"} | {"%s, even steps%s" % x for x in (("2-4 values", ", signs differ"), ("5-16 values", ""), ("5-16 values", " of a power of 2, signs differ"))} | {
    "more values, %s%s" % (x, y) for x in ("even steps", "even steps of a power of 2", "uneven steps") for y in ("", ", signs differ")}


def _kind_of_list(name, text):
    return value_class(name, plain_value(text) or text, None, False, False)


def _options(b):
    """[(option, bits)]: the options of a block that were opened by recordings of their own, each with the widest word that stood in them (the signals into the
    block, its own type and the types written at it): beyond it nobody has compared the block with Simulink"""
    t = lambda k, v="": str(b.get(k, v)).strip()
    kind, out = b.get("type"), []
    if kind in ("Relay", "SaturationDynamic", "DeadZoneDynamic"):   # (recorded on inputs and outputs of 4 to 32 bits)
        out.append(("type", 32))
    if kind in ("Lookup1D", "Lookup2D"):
        if t("InternalRulePriority", "Speed") != "Speed":
            out.append(("InternalRulePriority", 32 if kind == "Lookup1D" else 24))   # (beyond 32 bits this engine is known to differ)
        if t("BreakpointsSpecification", "Explicit values") != "Explicit values":
            out.append(("BreakpointsSpecification", 32))
        if kind == "Lookup2D":
            out += [(k, 24) for k in ("Table", "BreakpointsForDimension1", "BreakpointsForDimension2") if k in b and _kind_of_list(k, b[k]) in LATER_LISTS]
            if not t("FractionDataTypeStr", "Inherit").startswith("Inherit"):
                out.append(("FractionDataTypeStr", 24))
    elif kind == "DiscreteFir":
        if t("FilterStructure", "Direct form") != "Direct form":
            out.append(("FilterStructure", 20 if t("FilterStructure") == "Lattice MA" else 32))
        if "Coefficients" in b and _kind_of_list("Coefficients", b["Coefficients"]) == "more values":
            out.append(("Coefficients", 24))
    elif kind == "BiquadFilter":
        out += [(k, 32) for k, v in (("IIRFiltStruct", "Direct form II transposed"), ("roundingMode", "Floor"), ("overflowMode", "off")) if t(k, v) != v]
    elif kind == "DiscreteFilter" and re.fullmatch(r"\[?\s*[0-9.]+\s*\]?", t("Denominator", "[1 0.5]")):
        out.append(("Denominator", 33))
    elif kind == "Math":
        if t("Operator") in ("conj", "transpose", "hermitian"):
            out.append(("Operator", 32))
        if t("OutDataTypeStr").startswith("Inherit"):
            out.append(("OutDataTypeStr", 64))   # (the square of 32 bits has 64)
    elif kind in ("Product", "Gain") and t("Multiplication", "Element") in ("Matrix(*)", "Matrix(u*K)"):
        out.append(("Multiplication", 64))
    elif kind == "DiscreteIntegrator" and t("IntegratorMethod").startswith("Accumulation"):
        out.append(("IntegratorMethod", 32))
    elif kind == "ShiftArithmetic" and t("BitShiftNumberSource", "Dialog") != "Dialog":
        out.append(("BitShiftNumberSource", 32))
    elif kind == "Selector" and t("IndexOptions", "Index vector (dialog)") != "Index vector (dialog)":
        out.append(("IndexOptions", 32))
    elif kind == "Reshape" and t("OutputDimensionality", "1-D array") != "1-D array":
        out.append(("OutputDimensionality", 32))
    elif kind == "Concatenate" and not t("Mode", "Vector").startswith("Vector"):
        out.append(("Mode", 32))
    elif kind == "RelationalOperator" and t("Operator") in ("isNaN", "isFinite"):
        out.append(("Operator", 32))
    elif kind == "Sqrt" and "IntermediateResultsDataTypeStr" in b:
        out.append(("IntermediateResultsDataTypeStr", 32))
    if kind in ("Delay", "DiscreteIntegrator"):
        import plain
        out += [(k, 32) for k, v in plain.OPEN[kind].items() if t(k).lower() in v]
    return out




def _word(t):
    m = _FIX.fullmatch(str(t).replace(" ", ""))
    return int(m[2]) if m else {"int8": 8, "uint8": 8, "int16": 16, "uint16": 16, "int32": 32, "uint32": 32, "int64": 64, "uint64": 64}.get(str(t).strip(), 0)


# the blocks that recorded designs have between Constants and an output that they alone drive, and one recording of each
BEHIND_CONSTANTS = {
    "Constant": "EQUAL defaultc01c01", "SignalSpecification": "EQUAL2 AT2/b20/ss125_c", "Gain": "EQUAL plain_shape01c04", "CompareToConstant": "DRAW_TRIAL_2 67",
    "Sum": "EQUAL2 AT2/b13/gc6", "DataTypeConversion": "DRAW_WIDE_1 133", "Selector": "EQUAL2 AT2/b20/sl160_c", "RelationalOperator": "AT2/e5/cst_relc_16.4_0",
    "Mux": "EQUAL2 AT2/b20/mx1_c", "Math": "DRAW_TRIAL_2 324", "CompareToZero": "DRAW_WIDE_1 150", "Reshape": "EQUAL2 AT2/b20/rslib_c", "Demux": "EQUAL2 AT2/b20/dm1_c",
    "ShiftArithmetic": "DRAW_TRIAL_1 146", "Switch": "DRAW_TRIAL_2 280", "IncrementRealWorld": "DRAW_TRIAL_2 346", "IncrementStoredInteger": "DRAW_ENTRANCE_1 675",
    "Lookup1D": "DRAW_WIDE_1 103", "BitClear": "DRAW_RARE_1 163", "BitSlice": "DRAW_RARE_1 353", "Bias": "DRAW_RARE_1 353", "BitSet": "DRAW_RARE_1 367"}


def _behind_constants(output, request, reply):
    """refuses an output of Constants alone with a block on its way that no recording has there, or a Bias whose value is rounded"""
    import fxgraph_lib as G
    import fxrequest
    design = fxrequest.without_tags(request)[0]["design"]
    blocks, seen, todo = design["blocks"], set(), [output]
    while todo:
        n = todo.pop()
        for x in design.get("lines") or ():
            if x.get("dst") == n and x.get("src") not in seen:
                seen.add(x.get("src"))
                todo.append(x.get("src"))
    import parameter_door
    for n in seen:   # (a literal such as 0x3 there was recorded beside a written fixed-point or integer type only)
        b = blocks.get(n) or {}
        kind = str(b.get("OutDataTypeStr", "")).strip()
        if b.get("type") == "Constant" and parameter_door._ANY_HEX.search(str(b.get("Value", ""))) and (kind in ("", "boolean") or kind.startswith("Inherit")):
            seen = [None]
            break
    rounded = reply.get("parameter_quantization") or {}
    for n in sorted(seen):
        kind = (blocks.get(n) or {}).get("type")
        # (a Bias that is no whole code of its type was not recorded there either)
        if kind in BEHIND_CONSTANTS and not (kind == "Bias" and "design.blocks.%s.Bias" % n in rounded):
            continue
        raise G.GraphError("UNSUPPORTED", "design.blocks.%s" % output, "the output %s is driven by constants alone: drive it from an Inport" % output)


def _sloped(request, blocks):
    """the integrators whose output keeps the library's rule, a type with a slope (input slope * gain * period), and the Outports they go to: recorded with
    Forward Euler, without limits, and with Outports only behind the block"""
    out, lines = set(), (request.get("design") or {}).get("lines") or ()
    for n, b in blocks.items():
        if isinstance(b, dict) and b.get("type") == "DiscreteIntegrator" and str(b.get("OutDataTypeStr", "Inherit: Inherit via internal rule")).strip() == \
                "Inherit: Inherit via internal rule" and str(b.get("IntegratorMethod", "Integration: Forward Euler")).strip() == "Integration: Forward Euler" and \
                str(b.get("LimitOutput", "off")).strip() == "off":
            to = {x.get("dst") for x in lines if isinstance(x, dict) and x.get("src") == n}
            if to and all((blocks.get(y) or {}).get("type") == "Outport" and str(blocks[y].get("OutDataTypeStr", "Inherit: auto")).strip() == "Inherit: auto" for y in to):
                out |= {n} | to
    return out


def wired_ports(request):
    """Refuses a line into an input that its block does not have, and an input left out before a connected one. The rules for vectors take the inputs of a
    block in the order of their numbers, so that a line into port 8 of two passed for one into port 1."""
    import defaults_used
    import fxgraph_lib as G
    import fxwires
    design = request.get("design") or {}
    blocks = design.get("blocks") or {}
    try:
        into = fxwires.drivers(design)
    except (G.GraphError, KeyError, TypeError, ValueError):
        return   # (ports with names, which the rules that know them have read)
    for n in sorted(into):
        b = blocks.get(n)
        if not isinstance(b, dict) or b.get("type") == "SubSystem":
            continue
        ports = sorted(into[n])
        try:
            most = G._ninputs(b["type"], dict(defaults_used._library(b["type"]) or {}, **b), "design.blocks." + n) if b["type"] in COUNTED else None
        except (G.GraphError, KeyError, TypeError, ValueError):
            most = None
        if most is not None and ports[-1] > most:
            raise G.GraphError("BAD_CONNECTION", "design.blocks." + n, "%s has no input port %d: it has %d" % (n, ports[-1], most))
        if ports == [2] and most == 2 and b["type"] == "Sum":
            continue   # (recorded: Simulink takes 0 at input 1 and runs, as here. AT2/b13, gs8 and 16 more; on vectors the first reading refuses it)
        if ports != list(range(1, len(ports) + 1)):
            gap = next(k for k in range(1, ports[-1]) if k not in into[n])
            raise G.GraphError("BAD_CONNECTION", "design.blocks." + n, "input port %d of %s is not connected, and a line goes into its port %d: connect every input" % (
                gap, n, ports[-1]))


COUNTED = ("Abs", "Bias", "BitwiseOperator", "BitConcat", "BitRotate", "BitSet", "BitClear", "BitSlice", "CompareToConstant", "CompareToZero", "DataTypeConversion",
           "DeadZone", "Gain", "LogicalOperator", "Lookup1D", "Lookup2D", "ManualSwitch", "Math", "MinMax", "MultiportSwitch", "Product", "Quantizer", "RateLimiter",
           "Relay", "RelationalOperator", "Rounding", "Saturation", "ShiftArithmetic", "Signum", "Sqrt", "Sum", "Switch", "UnaryMinus", "UnitDelay")


def check(request, reply):
    """refuses an answered request that holds a setting or a meeting of input types no three recordings show"""
    if OFF or not isinstance(reply, dict) or reply.get("status") != "ok":
        return
    import fxgraph_lib as G
    import plain
    import fxrequest
    import told_values
    wired_ports(request)
    told_values.from_behind(request, reply)
    told_values.three_of_unlike(request, reply)
    import fxwires
    request = fxwires.seen_from(request)   # (from here on the source of a line is the block that makes the signal)
    told_values.off_the_grid(request, reply)
    told_values.tables_apart(request, reply)
    try:
        fxrequest.written_times(fxrequest.without_tags(request)[0].get("design"), reply.get("compiled_types"), request.get("hw"))
    except G.GraphError as e:
        if str(e.where).endswith(".SampleTime"):
            raise
    blocks = (request.get("design") or {}).get("blocks") or {}
    width = {}
    for n in list(reply.get("compiled_types") or ()) + list(request.get("inputs") or ()):
        m = re.fullmatch(r"(.*)\[([0-9]+)\]", n)
        if m:
            width[m[1]] = max(width.get(m[1], 0), int(m[2]))
    for x in sorted(((request.get("design") or {}).get("lines") or ()), key=lambda x: (str(x.get("dst")), str(x.get("dport", 1)))):
        b = blocks.get(x.get("dst")) if isinstance(x, dict) else None
        if isinstance(b, dict) and b.get("type") == "Gain" and str(b.get("Multiplication", "")).strip().startswith("Matrix") and not plain.gain_fits(
                b, width.get(x.get("src"), 1)):
            raise G.GraphError("UNSUPPORTED", "design.blocks.%s.Multiplication" % x["dst"], "the size of the gain %s does not fit a signal of %d values, or gives no "
                               "plain vector: this release answers designs whose signals are scalars or plain vectors" % (
                                   str(b.get("Gain"))[:60], width.get(x.get("src"), 1)))
        if isinstance(b, dict) and b.get("type") in ("BitRotate", "BitShift") and re.fullmatch(r"fixdt\(0, *1, *-?\d+\)|boolean", str((reply.get(
                "compiled_types") or {}).get(x.get("src"), ""))):
            raise G.GraphError("UNSUPPORTED", "design.blocks." + x["dst"], "%s of a signal of one bit: Simulink's block does not run with it" % b["type"])
    import parameter_door
    for group in ("compiled_types", "compiled_port_types", "accumulator_types", "internal_types"):
        for n, t in sorted((reply.get(group) or {}).items()):
            if parameter_door._far(json.dumps(t)):
                raise G.GraphError("UNSUPPORTED", "design.blocks." + re.sub(r"\[[0-9]+\]$", "", n), "a data type here has a fraction length outside -256 to 256 (%s), which is "
                                   "not supported" % json.dumps(t)[:80])
    for n, b in sorted(blocks.items()):   # one departure at a time, and the counts that were recorded
        if isinstance(b, dict) and b.get("type") == "BiquadFilter":
            far = [k for k, v in (("IIRFiltStruct", "Direct form II transposed"), ("roundingMode", "Floor"), ("overflowMode", "off")) if str(b.get(k, v)).strip() != v]
            if len(far) > 1:
                raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, far[1]), "%s and %s of a Biquad Filter away from their library values were not compared with "
                                   "Simulink together: change one of them only" % (far[0], far[1]))
        for kind, k in (("BitConcat", "numInputs"), ("DataTypeDuplicate", "NumInputPorts")):
            if isinstance(b, dict) and b.get("type") == kind and re.fullmatch(r"\d+", str(b.get(k, "2")).strip()) and int(b.get(k, "2")) > 3 and int(b[k]) & (int(b[k]) - 1):
                raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, k), "%s with %s inputs was not compared with Simulink" % (kind, b[k]))
    for n, b in sorted(blocks.items()):   # (recorded with Outports behind and in front an Inport, a gain that is a power of 2, and no limits)
        if isinstance(b, dict) and b.get("type") == "DiscreteIntegrator" and str(b.get("IntegratorMethod", "")).strip().startswith("Accumulation"):
            gain = value_class("gainval", b.get("gainval", "1"))
            import fxloopdelay   # (recorded in loops with other gains too)
            if (str(b.get("LimitOutput", "off")).strip() != "off" or not re.fullmatch(r"(?:whole|fraction), a power of 2", gain) or
                    n in fxloopdelay.loops(request["design"]["lines"])) and not fxloopdelay.accumulates(
                    request["design"], n, b):
                raise G.GraphError("UNSUPPORTED", "design.blocks.%s.IntegratorMethod" % n, "%s was compared with Simulink for a gainval that is a power of 2 and without limits "
                                   "only; in a loop, as its only integrator, for other gains too and with limits or a reset, not both" % str(b["IntegratorMethod"])[:40])
    for x in sorted(((request.get("design") or {}).get("lines") or ()), key=lambda x: (str(x.get("dst")), str(x.get("dport", 1)))):
        b = blocks.get(x.get("dst"))
        if isinstance(b, dict) and plain.scalars_only(b) and width.get(x.get("src"), 1) > 1:
            raise G.GraphError("UNSUPPORTED", "design.blocks.%s" % x["dst"], "%s with %s was compared with Simulink on scalars only, and this signal has %d values" % (
                b["type"], b.get("Multiplication") or b.get("Operator"), width[x["src"]]))
        if isinstance(b, dict) and b.get("type") == "HDLCounter" and str(x.get("dport", 1)) in ("1", "1.0") and str((reply.get("compiled_types") or {}).get(
                x.get("src"), "?")) not in ("boolean", "?") and str(x.get("sport", 1)) in ("1", "1.0"):
            raise G.GraphError("UNSUPPORTED", "design.blocks." + x["dst"], "the control signal of the HDL Counter is %s: only a boolean one was compared with Simulink" % (
                reply["compiled_types"][x["src"]]))
        if isinstance(b, dict) and b.get("type") in ("Delay", "DiscreteIntegrator") and str(x.get("dport", 1)) in ("2", "2.0") and (
                str(b.get("ShowEnablePort", "off")).strip().lower() == "on" or str(b.get("ExternalReset", "none")).strip().lower() not in ("none", "")):
            t = str((reply.get("compiled_types") or {}).get(x.get("src"), "?"))
            if t not in ("boolean", "?") and str(x.get("sport", 1)) in ("1", "1.0"):
                raise G.GraphError("UNSUPPORTED", "design.blocks." + x["dst"], "the reset or enable signal is %s: only a boolean one was compared with Simulink; put a "
                                   "CompareToZero with relop ~= in front" % t)
    seen_, lines_ = reply.get("compiled_types") or {}, (request.get("design") or {}).get("lines") or ()
    for n, b in sorted(blocks.items()):
        for k, most in _options(b) if isinstance(b, dict) else ():
            types = [seen_.get(n), seen_.get(n + "[1]")] + [seen_.get(x.get("src"), seen_.get(str(x.get("src")) + "[1]")) for x in lines_ if x.get("dst") == n] + [
                v for q, v in b.items() if q in ("OutDataTypeStr", "TableDataTypeStr", "IntermediateResultsDataTypeStr", "BreakpointsForDimension1DataTypeStr", "BreakpointsForDimension2DataTypeStr")]
            far = max([_word(t) for t in types if t] or [0])
            if far > most:
                raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, k), "%s: %s was compared with Simulink on words of at most %d bits only, and here stands one of %d" % (
                    b["type"], "a %s of this kind" % ("table" if k == "Table" else "list %s" % k) if k in ("Table", "Coefficients") or k.startswith("BreakpointsForDimension") else "%s = %s" % (k, str(b.get(k))[:60]), most, far))
    sloped = _sloped(request, blocks)
    for n, t in sorted((reply.get("compiled_types") or {}).items()):
        if n in sloped:
            continue
        if n not in blocks and n[-3:] in (".re", ".im") and n[:-3] in blocks:
            raise G.GraphError("UNSUPPORTED", "design.blocks." + n[:-3], "a complex signal: this release answers designs of real signals")
        if re.search(r"_[SB]|fixdt\([^()]*,[^()]*,[^()]*,", str(t)):
            raise G.GraphError("UNSUPPORTED", "design.blocks." + re.sub(r"\[[0-9]+\]$", "", n), "its data type here is %s, one with a slope or a bias: this release answers "
                               "integer, binary-point, boolean, double and single types; write the output type" % t)
    for n, kind, settings, inputs in features(request, reply):
        gap = missing(kind, settings, inputs)
        if not gap and kind == "RelationalOperator" and inputs == BOOLEANS and str(blocks.get(n, {}).get("Operator", "")).strip() not in ("==", "~="):
            gap = inputs, 0   # nine recorded designs compare two booleans, with these two operators only
        if gap:
            limit = _limit(kind, gap[0], blocks.get(n) or {})
            e = G.GraphError("UNSUPPORTED", "design.blocks." + n + (".%s" % limit[0] if limit else ""), limit[1] if limit else "%s: %s: fewer than three recordings of "
                             "Simulink show this at a block of this type, so it is not answered" % (kind, gap[0]))
            e.more = {"block_type": kind, "pair" if gap[0] == inputs else "feature": gap[0].split(", ") if gap[0] == inputs else gap[0], "records": gap[1]}
            raise e
    # the last question: Simulink logs an output that Constants alone drive once or at every step by rules of its own, so none is answered
    still = fxrequest.constant_outputs(fxrequest.without_tags(request)[0].get("design"), reply.get("compiled_types")) or sorted(reply.get("simulink_logs_once") or ())
    # (where it is decided that Simulink logs it once, the reply says so beside the words. Native: 484 recorded designs)
    once = [n for n in still if n in (reply.get("simulink_logs_once") or {})]
    still = [n for n in still if n not in once]
    for n in once:
        _behind_constants(n, request, reply)
    if still:
        raise G.GraphError("UNSUPPORTED", "design.blocks.%s" % still[0], "the output %s is driven by constants alone: drive it from an Inport" % still[0])
    import pair_walk   # (and nothing stands beside another block than Simulink was seen to run it)
    gap = pair_walk.missing(request.get("design") or {})
    if gap:
        raise G.GraphError("UNSUPPORTED", "design.blocks.%s" % gap[0] if gap[0] is not None else "design.lines", gap[1])
