"""The entrance: a design whose floating-point signals end at once. Every Inport of type double or single goes only into Data Type Conversions with a
written fixed-point, integer or boolean type. Each conversion is computed here from the exact value of every sample, by the rounding and overflow rules
recorded in Simulink for a floating-point input, and the rest of the design runs on the fixed-point road with the converted samples. The reply tells
the Inport's own type. Whatever does not fit this shape is left to the roads behind it.

Simulink scales a sample by 2^fraction in the sample's own floating-point type before it rounds. That is exact as long as the sample and the product are
normal numbers of the type; a sample where they are not (NaN, Inf, a denormal one, or one that scaling takes there) is refused by name."""
import math
import re
import struct
from fractions import Fraction

FLOATS = {"double": 16, "single": 8}
NORMAL = {"double": (2.0 ** -1022, (2.0 - 2.0 ** -52) * 2.0 ** 1023), "single": (2.0 ** -126, (2.0 - 2.0 ** -23) * 2.0 ** 127)}   # smallest, largest
ROUNDINGS = ("Ceiling", "Convergent", "Floor", "Nearest", "Round", "Simplest", "Zero")
# settings of a conversion that change nothing at their library value
IDLE = {"ConvertRealWorld": "Real World Value (RWV)", "OutMin": "[]", "OutMax": "[]", "LockScale": "off", "SampleTime": "-1"}
KEYS = ("design", "inputs", "nsteps", "stop_time", "hw", "name", "out", "mode", "outputs", "engine")   # what a request may hold beside such an input
PICTURE = ("Position", "ZOrder", "BackgroundColor", "ForegroundColor", "ShowName", "NamePlacement", "FontName", "FontSize", "FontWeight", "FontAngle",
           "Orientation", "DropShadow", "HideAutomaticName", "Description", "Tag", "AttributesFormatString", "BlockMirror", "BlockRotation")


def _base(n):
    return re.sub(r"\[[0-9]+\]$", "", n)


def _samples(v):
    """the samples of a floating input as Python floats, a single rounded to single first; None where another reader has to refuse the record"""
    if set(v) == {"type", "hex"} and isinstance(v["hex"], list):
        if any(not isinstance(h, str) or not re.fullmatch(r"[0-9a-fA-F]{%d}" % FLOATS[v["type"]], h) for h in v["hex"]):
            return None
        return [struct.unpack(">d" if v["type"] == "double" else ">f", bytes.fromhex(h))[0] for h in v["hex"]]
    if set(v) == {"type", "vals"} and isinstance(v["vals"], list) and all(type(x) in (int, float) for x in v["vals"]):
        try:
            x = [float(y) for y in v["vals"]]
            return x if v["type"] == "double" else [struct.unpack(">f", struct.pack(">f", y))[0] for y in x]
        except OverflowError:
            return None
    return None


def _target(b):
    """(type, rounding, saturate) of a conversion this module computes, or None"""
    import fxfloatsim
    import parameter_door
    if b.get("type") != "DataTypeConversion" or not parameter_door._TYPE.fullmatch(str(b.get("OutDataTypeStr", ""))):
        return None
    for k, v in b.items():
        if k in ("type", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow") or k in PICTURE:
            continue
        if k not in IDLE or str(v).strip() != IDLE[k]:
            return None
    try:
        t = fxfloatsim.parse_type(b["OutDataTypeStr"])
    except fxfloatsim.FloatError:
        return None
    how, sat = str(b.get("RndMeth", "Floor")).strip(), str(b.get("SaturateOnIntegerOverflow", "off")).strip()
    if t in FLOATS or isinstance(t, str) and t != "boolean" or how not in ROUNDINGS or sat not in ("on", "off"):
        return None
    return t, how, sat == "on"


TWIN = "_line_"   # x_line_2: the second line of the floating Inport x


def split(req):
    """(the request with every floating Inport given in the type of its conversion, the inputs as they were given, whether a sample overflowed), or None.
    Blocks and lines stay exactly as they are written, so the engine checks the design itself"""
    design = req.get("design") if isinstance(req, dict) else None
    blocks, lines = (design.get("blocks"), design.get("lines")) if isinstance(design, dict) else (None, None)
    inputs = req.get("inputs") if isinstance(req, dict) else None
    if not isinstance(blocks, dict) or not isinstance(lines, list) or not isinstance(inputs, dict):
        return None
    ports = {}
    for k, v in inputs.items():
        if isinstance(v, dict) and isinstance(v.get("type"), str) and v["type"] in FLOATS:
            ports.setdefault(k if k in blocks else _base(k), []).append(k)
    if not ports or not all(isinstance(x, dict) for x in lines) or not all(isinstance(b, dict) for b in blocks.values()):
        return None
    found = []
    for p, keys in sorted(ports.items()):
        b = blocks.get(p, {})
        kind = inputs[keys[0]]["type"]
        if b.get("type") != "Inport" or any(inputs[k]["type"] != kind for k in keys) or str(b.get("OutDataTypeStr", "Inherit: auto")).strip() not in (
                "Inherit: auto", kind):
            return None
        out = [x for x in lines if x.get("src") == p]
        if not out or any(str(x.get("dport", 1)) not in ("1", "1.0") or str(x.get("sport", 1)) not in ("1", "1.0") for x in out):
            return None
        goals = [_target(blocks.get(x.get("dst"), {})) for x in out]
        values = {k: _samples(inputs[k]) for k in keys}
        if None in goals or None in values.values():
            return None
        found.append((p, keys, kind, goals, values))
    from fxgraph_lib import GraphError
    # from here on the design has the shape of the entrance
    odd = sorted((set(req) - set(KEYS)) | {"design." + k for k in set(design) - {"blocks", "lines"}}) or [
        "outputs"] * (req.get("outputs", "outports") != "outports")
    if odd:
        raise GraphError("UNSUPPORTED", odd[0], "%s is not supported beside a floating-point input" % odd[0])
    count = req.get("nsteps")
    count = count if type(count) is int and count > 0 else None
    many = []
    new, data, over = dict(blocks), dict(inputs), False
    for p, keys, kind, goals, values in found:
        new[p] = {y: z for y, z in blocks[p].items() if y != "OutDataTypeStr"}
        for k in keys:
            data[k], left = _record(values[k][:count], goals[0], k, kind)
            over = over or left
        # a second line of the same Inport: a conversion of its own, so an Inport of its own with the same samples (Native: DRAW_ENTRANCE_1 and _2)
        for j, goal in enumerate(goals[1:], 2):
            twin = "%s%s%d" % (p, TWIN, j)
            if twin in blocks:
                return None
            new[twin] = {y: z for y, z in new[p].items() if y != "Port"}
            for k in keys:
                data[twin + k[len(p):]], left = _record(values[k][:count], goal, k, kind)
                over = over or left
            at = [i for i, x in enumerate(lines) if x.get("src") == p][1]
            lines = lines[:at] + [dict(lines[at], src=twin)] + lines[at + 1:]
            many.append(at)
    kept = {k: inputs[k] if count is None else {y: z[:count] if isinstance(z, list) else z for y, z in inputs[k].items()} for ks in ports.values() for k in ks}
    return dict(req, design=dict(design, blocks=new, lines=lines) if many else dict(design, blocks=new), inputs=data), kept, over


def _record_plain(values, goal, kind):
    """What _record gives, without a fraction for every sample, where every sample is zero or a normal number before and after scaling; else None, and
    _record goes through the samples one by one. Scaling by a power of two is exact between normal numbers, and only the smallest and the largest magnitude
    have to be looked at. Every step on the scaled samples is exact: floor, ceil, trunc and round give integers, a sample lies at most 1/2 from the
    integer that round gives, so their difference is exact, and Python compares a float with an integer exactly"""
    t, how, sat = goal
    if not all(map(math.isfinite, values)):
        return None
    sizes = [abs(x) for x in values if x]
    small, large = NORMAL[kind]
    if sizes and min(sizes) < small:
        return None
    if t == "boolean":
        return {"type": "boolean", "ints": [1 if x else 0 for x in values]}, False
    s, w, f = t
    if not -256 <= f <= 256:
        return None
    if sizes and not (small <= Fraction(min(sizes)) * Fraction(2) ** f and Fraction(max(sizes)) * Fraction(2) ** f <= large):
        return None
    if sizes and f < 0 and min(sizes) < 2.0 ** (-149 - f):   # (fxfloatsim.float_to_fixed looks at these more closely)
        return None
    scale = 2.0 ** f
    y = [x * scale for x in values]
    if how == "Floor":
        ints = list(map(math.floor, y))
    elif how == "Ceiling":
        ints = list(map(math.ceil, y))
    elif how in ("Zero", "Simplest"):
        ints = list(map(math.trunc, y))
    elif how == "Convergent":
        ints = list(map(round, y))
    elif how == "Nearest":   # a half goes up: round has taken it down to the even integer below, or up already
        ints = [n + (x - n == 0.5) for x, n in zip(y, map(round, y))]
    elif how == "Round":   # a half goes away from zero
        ints = [n + (x - n == 0.5 and x > 0) - (n - x == 0.5 and x < 0) for x, n in zip(y, map(round, y))]
    else:
        return None
    low, high = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    left = False
    if ints and (min(ints) < low or max(ints) > high):
        if sat:
            left = any(x >= high + 1 or x <= low - 1 for x in y)
            ints = [low if n < low else high if n > high else n for n in ints]
        else:   # (a wrapped sample is a multiple of 2^w away from the rounded one)
            left, over, half = True, (1 << w) - 1, 1 << (w - 1)
            ints = [n if low <= n <= high else ((n + half) & over) - half if s else n & over for n in ints]
    return {"s": s, "wl": w, "fl": f, "ints": ints}, left


def _record(values, goal, key, kind="double"):
    """(the samples of one signal of the floating type kind after its conversion, whether one of them saturated or wrapped)"""
    quick = _record_plain(values, goal, kind)
    if quick is not None:
        return quick
    import fxfloatsim
    from fxgraph_lib import GraphError
    t, how, sat = goal
    small, large = NORMAL[kind]
    ints, left = [], False
    for i, x in enumerate(values):
        if math.isnan(x) or math.isinf(x):
            why = "NaN" if x != x else "infinite"
        elif x and abs(x) < small:
            why = "so small that %s holds it as a denormal number only" % kind
        elif x and t != "boolean" and not small <= abs(Fraction(x)) * Fraction(2) ** t[2] <= large:
            why = "a value that leaves the range of %s when it is scaled by 2^%d for the conversion" % (kind, t[2])
        else:
            ints.append(int(fxfloatsim.convert(x, "double", t, how, sat)))
            left = left or t != "boolean" and abs(Fraction(ints[-1]) - Fraction(x) * Fraction(2) ** t[2]) >= 1
            continue
        raise GraphError("UNSUPPORTED", "inputs.%s" % key, "sample %d, %r, is %s: write a value a signal can have" % (i, x, why))
    return {"type": "boolean", "ints": ints} if t == "boolean" else {"s": t[0], "wl": t[1], "fl": t[2], "ints": ints}, left


def run(req, handle):
    """the reply of a design of this shape, with the types its Inports have, or None"""
    made = split(req)
    if made is None:
        return None
    new, inputs, over = made
    twins = {n: n[:n.rindex(TWIN)] for n in new["design"]["blocks"] if n not in req["design"]["blocks"]}
    try:
        res = handle(new)
    except Exception as e:
        for n, p in twins.items():   # (named as the request names it)
            if str(getattr(e, "where", "")).startswith(("design.blocks." + n, "inputs." + n)):
                e.where = e.where.replace(n, p, 1)
                e.message = str(e.message).replace(n, p)
        raise
    for k in ("compiled_types", "compiled_port_types", "sample_times", "defaults_used"):
        if isinstance(res.get(k), dict):
            res[k] = {n: v for n, v in res[k].items() if n not in twins and _base(n) not in twins}
    types = res.get("compiled_types")
    for k, v in inputs.items() if isinstance(types, dict) else ():
        for n in (k, _base(k)):
            if n in types:
                types[n] = v["type"]
    warn = res.get("simulink_warnings")
    if over and isinstance(warn, dict) and isinstance(warn.get("unchecked"), list):
        warn["unchecked"].append({"block": "design", "why": "a sample of a floating-point input saturates or wraps in its conversion; Simulink's warning of it is not "
                                                            "evaluated"})
    return res
