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
from fractions import Fraction

OFF = False      # the program that writes the table looks at designs without asking it
PORTS = frozenset(("Terminator",))
QUIET = frozenset("""Position ZOrder BackgroundColor ForegroundColor ShowName NamePlacement NameLocation FontName FontSize FontWeight FontAngle Orientation
    DropShadow HideAutomaticName Description Tag AttributesFormatString BlockMirror BlockRotation Name ContentPreviewEnabled Port SampleTime type
    StateName Script""".split())
STATE = ("InitialCondition", "InitialConditions", "InitialStates", "InitialDenominatorStates", "vinit", "ic", "InitialOutput", "outputBufInitCond", "IC")
_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_FIX = re.compile(r"fixdt\(\s*([01])\s*,\s*(\d+)\s*,\s*(-?\d+)\s*\)")




def value_class(name, text, own=None, choice=False):
    """the class of a written value; own: (sign, word, fraction) of the block's output, for an initial value past its range; choice: the parameter
    is a list of options, whose text is the class"""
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
    size = "" if len(v) == 1 else "2-4 values" if len(v) < 5 else "5-16 values" if len(v) < 17 else "more values"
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
        kind = b.get("type")
        if kind in PORTS:
            continue
        own = _FIX.fullmatch(type_of(n))
        own = tuple(map(int, own.groups())) if own else _bits(type_of(n))
        base = defaults.get(kind, {})
        f = []
        for k in sorted((set(base) | set(b)) - QUIET):
            if k.endswith("DataTypeStr") and str(b.get(k, "")).strip().lower().startswith("inherit"):   # a rule the block may not offer
                f.append("%s = %s" % (k, str(b[k]).strip()))
            if not k.startswith("_") and not k.endswith("DataTypeStr"):
                v = b.get(k, base.get(k))
                f.append("%s = %s" % (k, "default" if k not in b or k in base and _same(v, base[k]) else value_class(k, v, own, is_choice(kind, k, base.get(k)))))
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


def check(request, reply):
    """refuses an answered request that holds a setting or a meeting of input types no three recordings show"""
    if OFF or not isinstance(reply, dict) or reply.get("status") != "ok":
        return
    import fxgraph_lib as G
    import plain
    import fxrequest
    try:
        fxrequest.written_times(fxrequest.without_tags(request)[0].get("design"), reply.get("compiled_types"))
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
    for n, t in sorted((reply.get("compiled_types") or {}).items()):
        if n not in blocks and n[-3:] in (".re", ".im") and n[:-3] in blocks:
            raise G.GraphError("UNSUPPORTED", "design.blocks." + n[:-3], "a complex signal: this release answers designs of real signals")
        if re.search(r"_[SB]|fixdt\([^()]*,[^()]*,[^()]*,", str(t)):
            raise G.GraphError("UNSUPPORTED", "design.blocks." + re.sub(r"\[[0-9]+\]$", "", n), "its data type here is %s, one with a slope or a bias: this release answers "
                               "integer, binary-point, boolean, double and single types; write the output type" % t)
    for n, kind, settings, inputs in features(request, reply):
        gap = missing(kind, settings, inputs)
        if gap:
            e = G.GraphError("UNSUPPORTED", "design.blocks." + n, "%s: %s: fewer than three recordings of Simulink show this at a block of this type, so it is "
                             "not answered" % (kind, gap[0]))
            e.more = {"block_type": kind, "pair" if gap[0] == inputs else "feature": gap[0].split(", ") if gap[0] == inputs else gap[0], "records": gap[1]}
            raise e
    # the last question: Simulink logs an output that Constants alone drive once or at every step by rules of its own, so none is answered
    still = fxrequest.constant_outputs(fxrequest.without_tags(request)[0].get("design"), reply.get("compiled_types")) or sorted(reply.get("simulink_logs_once") or ())
    if still:
        raise G.GraphError("UNSUPPORTED", "design.blocks.%s" % still[0], "the output %s is driven by constants alone: drive it from an Inport" % still[0])
    import pair_walk   # (and nothing stands beside another block than Simulink was seen to run it)
    gap = pair_walk.missing(request.get("design") or {})
    if gap:
        raise G.GraphError("UNSUPPORTED", "design.blocks.%s" % gap[0] if gap[0] is not None else "design.lines", gap[1])
