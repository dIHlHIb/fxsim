"""A signal of several elements through a Discrete Filter, a Discrete Transfer Fcn, a Rate Limiter or a Relay: Simulink runs the block once for each
element, with the same settings, one clock and a state of its own for each. So the design is taken apart into one scalar design an element, each of them is answered
by the scalar rules, and the outputs are laid side by side. Taken only where that is the whole of it: every block between works element by element,
nothing goes round in a loop, and every wide signal has the same width."""
import re
from fxcopy import request as deepcopy

import fxgraph_lib as G
import fxnum
import fxwires
import run_length

KINDS = ("DiscreteFilter", "DiscreteTransferFcn", "RateLimiter", "Relay")
BESIDE = ("Gain", "Sum", "UnitDelay", "Abs", "DataTypeConversion", "Saturation")   # element by element with scalar settings
SWITCHES = ("OnSwitchValue", "OffSwitchValue", "OnOutputValue", "OffOutputValue")
MAX_WIDTH = 4


def _row(text):
    """the elements of "[a b c]", or None where the text is no such row of two or more"""
    text = str(text).strip()
    if not (text.startswith("[") and text.endswith("]")) or ";" in text:
        return None
    parts = text[1:-1].replace(",", " ").split()
    return parts if len(parts) > 1 else None


def plan(q):
    """(width, {block: width}, order of ports) of a design this rule takes, else None"""
    blocks, inputs = q["design"]["blocks"], q.get("inputs", {})
    if not any(b["type"] in KINDS for b in blocks.values()):
        return None
    into = {}
    for n, ins in fxwires.drivers(q["design"]).items():
        if n not in blocks or any(m not in blocks or port != 1 for m, port in ins.values()):
            return None
        into[n] = {k: m for k, (m, _) in ins.items()}
    wide, busy = {}, set()

    def width(n):
        if n in wide:
            return wide[n]
        if n in busy:
            raise LookupError("a loop")
        busy.add(n)
        b, src = blocks[n], [into.get(n, {})[k] for k in sorted(into.get(n, {}))]
        t = b["type"]
        if t == "Inport":
            elements = [k for k in inputs if re.fullmatch(re.escape(n) + r"\[[0-9, ]+\]", str(k))]   # (x[aux] is another Inport's name)
            w = 1 if n in inputs else len(elements)
            if n in inputs and elements:
                raise LookupError("two stimuli for one input")
            if not w or any("%s[%d]" % (n, k + 1) not in inputs for k in range(w if w > 1 else 0)) or fxnum.dims(b.get("PortDimensions", "-1")) not in (
                    "-1", str(w)):
                raise LookupError("an input")
        elif t == "Constant":
            w = 1
            if "[" in str(b.get("Value", "")):
                raise LookupError("a wide Constant")
        elif t == "Mux":
            if not src or any(width(s) != 1 for s in src) or fxnum.port_count(b.get("Inputs", "2")) != str(len(src)) or sorted(into[n]) != list(range(1, len(src) + 1)):
                raise LookupError("a Mux of anything but single signals")
            w = len(src)
        elif t in KINDS + BESIDE + ("Outport",):
            if not src or t != "Sum" and len(src) != 1 or t == "Sum" and len(src) < 2:   # (a Sum of one input adds up its elements)
                raise LookupError("ports")
            w = max(width(s) for s in src)
            if w > 1 and "InputProcessing" in b and G.resolve_enums(t, {"InputProcessing": b["InputProcessing"]}, "design.blocks." + n)[
                    "InputProcessing"] != "Elements as channels (sample based)":
                raise LookupError("a frame")   # (then the elements are samples of one signal, one after the other)
            if w > 1 and "Multiplication" in b and G.resolve_enums(t, {"Multiplication": b["Multiplication"]}, "design.blocks." + n)["Multiplication"] == "Matrix(K*u) (u vector)":
                raise LookupError("a matrix product")   # (it takes the elements together: Simulink stops at one gain on several of them)
            for k, v in b.items():
                if "[" in str(v) and k != "type" and not (t in ("DiscreteFilter", "DiscreteTransferFcn") and k in ("Numerator", "Denominator")) and not (
                        t == "Relay" and k in SWITCHES and _row(v) is not None):
                    raise LookupError("a setting of several elements")
        else:
            raise LookupError("a block that does not work element by element")
        busy.discard(n)
        wide[n] = w
        return w
    for n in blocks:
        width(n)
    many = {w for w in wide.values() if w > 1}
    if len(many) != 1:
        return None
    w = many.pop()
    if w > MAX_WIDTH or not any(wide[n] == w and b["type"] in KINDS for n, b in blocks.items()):
        return None
    for n, b in blocks.items():
        if b["type"] == "Relay" and any(_row(b.get(k, "")) is not None and len(_row(b[k])) != wide[n] for k in SWITCHES):
            return None
    return w, wide, into


def lane(q, taken, k):
    """the scalar design of element k (from 0)"""
    _, wide, into = taken
    blocks, inputs, lines, gone = {}, {}, [], {n for n, b in q["design"]["blocks"].items() if b["type"] == "Mux"}
    for n, b in q["design"]["blocks"].items():
        if n in gone:
            continue
        b = {a: v for a, v in b.items() if a != "PortDimensions"}
        if b["type"] == "Relay":
            b.update({a: _row(b[a])[k] for a in SWITCHES if a in b and _row(b[a]) is not None})
        blocks[n] = b
        if b["type"] == "Inport":
            inputs[n] = deepcopy(q["inputs"][n if wide[n] == 1 else "%s[%d]" % (n, k + 1)])
    for x in q["design"]["lines"]:
        if x["dst"] not in gone:
            lines.append(dict(x, src=into[x["src"]][k + 1] if x["src"] in gone else x["src"]))
    # (what reaches no Outport in this element alone, an input of the other elements say, is left out of it)
    need, more = {n for n, b in blocks.items() if b["type"] == "Outport"}, True
    while more:
        new = {x["src"] for x in lines if x["dst"] in need} - need
        need |= new
        more = bool(new)
    rest = {a: v for a, v in q.items() if a not in ("design", "inputs", "outputs", "diagnostics")}
    return dict(rest, design={"blocks": {n: b for n, b in blocks.items() if n in need}, "lines": [x for x in lines if x["src"] in need and x["dst"] in need]},
                inputs={n: v for n, v in inputs.items() if n in need})


def answer(q, established, resolve):
    try:
        taken = plan(q)
    except LookupError:
        return None
    if taken is None:
        return None
    if q.get("outputs", "outports") != "outports":
        raise G.GraphError("UNSUPPORTED", "outputs", "a design of several elements is answered at its Outports: leave outputs out")
    if q.get("diagnostics"):
        raise G.GraphError("UNSUPPORTED", "diagnostics", "the rule that answers this design counts no overflows")
    w, wide, into = taken
    # (the block has one clock, whatever its elements come from: it is settled on the whole design, before an element stands alone and forgets the others)
    whole = run_length.one_clock(q)
    lanes, parts = [lane(whole, taken, k) for k in range(w)], []
    # (an element whose blocks write no period runs at 1 s; one_clock has refused what would run at another)
    if len({frozenset().union(*run_length.written(x["design"]).values()) or frozenset({1}) for x in lanes}) != 1:
        raise G.GraphError("UNSUPPORTED", "design", "the elements of one signal come at different sample times: not answered")
    for scalar in lanes:
        try:
            parts.append(established(deepcopy(scalar)))
        except G.GraphError as refusal:
            try:
                parts.append(resolve(deepcopy(scalar), refusal))
            except G.GraphError as e:
                import fxroutes
                e.final = bool(fxroutes.SIMULINK_STOPS.search(str(e)))   # (one element with such a setting stops the whole design, whoever reads it)
                raise
    blocks, outputs, types = q["design"]["blocks"], {}, {}
    for n, b in blocks.items():
        for k, r in enumerate(parts if wide[n] > 1 else parts[:1]):
            key = "%s[%d]" % (n, k + 1) if wide[n] > 1 else n
            if b["type"] == "Outport":
                outputs[key] = r["outputs"][n]
            source = n if b["type"] != "Mux" else into[n][k + 1]
            t = r["compiled_types"].get(source) or next((p["compiled_types"][source] for p in parts if source in p["compiled_types"]), None)
            if t is not None:
                types[key] = t
        if wide[n] > 1 and len({types.get("%s[%d]" % (n, k + 1)) for k in range(w)}) != 1:
            raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "the elements of one signal came out in different types: not answered")
        if wide[n] > 1 and b["type"] == "Outport" and len({len(v) for r in parts for k, v in r["outputs"][n].items() if k in ("ints", "vals", "hex") and isinstance(v, list)}) > 1:
            raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "the elements of one signal came out in different lengths: not answered")
    notes, holds = {}, {}   # (a block in front of the Mux stands in the design of one element only: its note is one)
    for scalar, r in zip(lanes, parts):
        for a, v in (r.get("parameter_quantization") or {}).items():
            notes.setdefault(a, []).append(v)
            owner = max((n for n in blocks if a.startswith("design.blocks.%s." % n)), key=len, default=None)   # (g.a.Gain is of g.a, not of g)
            holds[a] = sum(owner in x["design"]["blocks"] for x in lanes)
    result = {"status": "ok", "compiled_types": types, "outputs": outputs,
              "parameter_quantization": {a: v[0] for a, v in notes.items() if len(v) == holds[a] and all(x == v[0] for x in v)}}
    for a in ("hw", "hw_default", "metrics"):
        if a in parts[0]:
            result[a] = parts[0][a]
    fxwires.tell(q, parts, result)
    said = [x for r in parts for x in r.get("warnings") or ()]
    if said:
        result["warnings"] = [x for i, x in enumerate(said) if x not in said[:i]]
    return result
