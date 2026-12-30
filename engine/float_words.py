"""The words of a refusal where floating point stands in the middle of a design: which signals are double or single and why, and the one place where a
design of fixed-point blocks takes them. It changes the message only: status, code and place stay what they were."""
import json
import re

MARK = "this block's floating-point shape is not recorded: "
SAYS = re.compile(r"answered only on the recorded shapes|floating-point path|not on the float path|on the float path is recorded|DTC needs an explicit fixdt type|"
                  r"recorded accumulator design|conversion is not on the float path|^\w+: input \d (?:\w+, input \d )?(?:double|single)\b")
FLOATS = ("double", "single")
ONLY = "Beside fixed-point blocks it is taken from an Inport straight into one Data Type Conversion with a written type"


def _type(b):
    return str(b.get("OutDataTypeStr", "")).strip()


def causes(req):
    """(texts, whether the design has fixed-point signals of its own): where double or single comes from, in the order of the names"""
    design = req.get("design")
    blocks = {n: b for n, b in design["blocks"].items() if isinstance(b, dict) and isinstance(b.get("type"), str)}
    lines = [x for x in design.get("lines") or [] if isinstance(x, dict)]
    kind = {}
    for n, v in (req.get("inputs") or {}).items():
        t = v.get("type") if isinstance(v, dict) else None
        kind[n.split("[")[0] if n not in blocks else n] = t if t in FLOATS else "fixed"
    fixed = "fixed" in kind.values() or any(re.match(r"fixdt|u?int\d|boolean", _type(b)) for b in blocks.values())
    out = []
    for n, b in sorted(blocks.items()):
        t = _type(b)
        if b["type"] == "Inport" and kind.get(n) in FLOATS:
            for x in lines:
                d = blocks.get(x.get("dst"), {}) if x.get("src") == n else {}
                if d and not (d["type"] == "DataTypeConversion" and re.match(r"fixdt|u?int\d|boolean", _type(d))):
                    out.append("the %s input %s goes into %s (%s)" % (kind[n], n, x["dst"], d["type"]))
        elif b["type"] == "Constant" and (not t or t.startswith("Inherit")) and fixed and not re.search(r"\b(?:u?int\d+|single|fi)\s*\(", str(b.get("Value", ""))):
            out.append("the Constant %s has no written type and is therefore double" % n)
        elif b["type"] == "DirectLookupND" and fixed and str(b.get("TableDataTypeStr", "Inherit")).strip().startswith("Inherit") and not re.search(
                r"\b(?:u?int\d+|single|fi)\s*\(", str(b.get("Table", ""))):
            out.append("the table of %s (DirectLookupND) has no written type and is therefore double" % n)
        elif b["type"] != "Inport" and t in FLOATS:
            out.append("%s (%s) writes OutDataTypeStr %s" % (n, b["type"], t))
    return out, fixed


def _advice(req, why):
    """what to write instead, for the causes there are"""
    design, out = req["design"], []
    blocks, lines = design["blocks"], [x for x in design.get("lines") or [] if isinstance(x, dict)]
    ends = [n for n, b in sorted(blocks.items()) if isinstance(b, dict) and b.get("type") == "DataTypeConversion" and _type(b) in FLOATS and
            any(x.get("src") == n for x in lines) and all(blocks.get(x.get("dst"), {}).get("type") == "Outport" for x in lines if x.get("src") == n)]
    if ends:
        out.append("%s only turn%s the result into floating point at the end: leave it out; the reply's stored integers, divided by 2^fraction length, are the same "
                   "values." % (" and ".join(ends), "s" * (len(ends) == 1)))
    if any(w.startswith("the table of ") for w in why):
        out.append("Write TableDataTypeStr, such as fixdt(1,16,8), at the DirectLookupND.")
    if any(w.startswith("the Constant ") for w in why):
        out.append("Write OutDataTypeStr, such as fixdt(1,16,12), at the Constant.")
    if any(" goes into " in w for w in why):
        out.append("Put a Data Type Conversion with a written type behind that Inport, or give its samples as stored integers.")
    if any(" writes OutDataTypeStr " in w and w.split(" ", 1)[0] not in ends for w in why):
        out.append("Write a fixed-point type where double or single is written.")
    return out


def _shape(message):
    """what stands in the list behind the mark, in words"""
    try:
        x = json.JSONDecoder().raw_decode(message[len(MARK):])[0]
        inputs = ", ".join(map(str, x[1]))
        return "%s with input%s %s" % (x[0], "" if len(x[1]) == 1 else "s", inputs)
    except (ValueError, IndexError, TypeError, KeyError):
        return None


def _names_a_setting(message, blocks):
    """whether the engine's own words name a parameter of a block (its limits, its length): that says more than the general words"""
    import parameter_door
    known = set().union(*(parameter_door.NAMES.get(b["type"], ()) for b in blocks.values() if isinstance(b, dict) and isinstance(b.get("type"), str)))
    return bool(set(re.findall(r"\w+", message)) & (known - {"OutDataTypeStr", "Table", "Gain", "Value", "Bias", "SampleTime"}))


def reworded(req, e):
    """the refusal e with plain words, or e itself where it speaks of something else or the cause is not seen"""
    import re
    m = re.fullmatch(r"unknown parameter (\w+) for (\w+)", str(e.message))
    if m:
        import parameter_names
        if m[1] in parameter_names.NAMES.get(m[2], ()):   # (a true name; the rules that read it have not taken this design)
            return type(e)("UNSUPPORTED", e.where, "%s of %s is a setting of Simulink's block, and is read only where a rule answers the whole design; this design "
                           "is not answered as it stands: leave %s out to see what else is in the way" % (m[1], m[2], m[1]))
    try:
        old = e.message
        if not SAYS.search(old) or not isinstance(req, dict):
            return e
        why, fixed = causes(req)
        if not why:
            return e
        told = "; ".join(why[:4]) + ("; and %d more" % (len(why) - 4) if len(why) > 4 else "")
        if fixed:
            text = "double or single inside a fixed-point design is not answered here: %s. %s. %s" % (told, ONLY, " ".join(_advice(req, why)))
        elif not old.startswith(MARK) and _names_a_setting(old, req["design"]["blocks"]):
            return e
        else:
            shape = _shape(old) if old.startswith(MARK) else None
            text = "a design in double or single is answered only for the blocks and settings that were compared with Simulink, and here %s is not among them (%s)" % (
                shape or "this block, with this setting,", told)
        new = type(e)(e.code, e.where, text)
        new.more = getattr(e, "more", {})
        return new
    except Exception:   # (the words are no reason to lose the refusal)
        return e
