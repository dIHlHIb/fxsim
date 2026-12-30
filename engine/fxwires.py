"""Buses that only carry signals: a Bus Creator, a Bus Selector, a Unit Delay on the bus and a Bus Assignment of one signal change no value, so they are
taken out of the design and every signal is wired straight (recorded, five designs of each form: two signals of equal and of different types, fixed point
and double; the selector in order, crossed, one signal alone, out of a bus in a bus). The signals are named signal1, signal2 by their place in the creator,
for a line of a design has no name of its own; any other name stops Simulink. What else a bus runs into is not taken."""
import re
from copy import deepcopy

import fxgraph_lib as G
import fxnum

KINDS = ("BusCreator", "BusSelector", "BusAssignment")
# what may run into a bus: recorded there in ten designs and more each. A Bit Shift there stops Simulink (SigHierPropBusSelOutputDoesNotMatchInput: its output has a name
# of its own, so the bus has no signal1); of every other block nothing is known, so none is taken
SHOWN = ("Inport", "Gain")
FIELDS = {"BusCreator": ("Inputs",), "BusSelector": ("OutputSignals", "OutputAsBus"), "BusAssignment": ("AssignedSignals",)}


def whole(text, where, what):
    """a number of ports, or of one, by the reader of all such numbers"""
    n = fxnum.port_count(text)
    if isinstance(n, fxnum.NumError) or int(n) < 1:
        raise G.GraphError("BAD_PARAM", where, "%s %r: a whole number is wanted, 1 or more" % (what, str(text)[:40]))
    return int(n)


def drivers(design):
    """{block: {input: (source, its output)}}, each port read once as a number; two lines into one input are no design"""
    into = {}
    for i, x in enumerate(design["lines"]):
        at = "design.lines[%d]" % i
        k, port = whole(x.get("dport", 1), at + ".dport", "input port"), whole(x.get("sport", 1), at + ".sport", "output port")
        if k in into.setdefault(x["dst"], {}):
            raise G.GraphError("BAD_CONNECTION", at, "%s input %d is driven twice" % (x["dst"], k))
        into[x["dst"]][k] = (x["src"], port)
    return into


def tell(q, parts, result):
    """What the later rules leave unsaid of their parameters, said of the design as it was sent: a rule that hands on a rewritten design is asked for it as they are
    (the answers of the first reading and of the other rules name what they round themselves)"""
    import fxroutes
    import told_values
    if any(r.get("_region") in fxroutes.TOLD for r in parts):
        told_values.tell(q, result)


def seen_from(q):
    """The request with every line out of a From or a Bus Selector drawn from the block that makes the signal. Those two hand a signal on and have no type of
    their own in a reply, so a rule that asks for the type of a source by its name asks this form. For reading only: the blocks stay as they are."""
    import fxrequest
    design = q.get("design") if isinstance(q, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    hands = {n for n, b in blocks.items() if isinstance(b, dict) and b.get("type") in ("From", "BusSelector")} if isinstance(blocks, dict) else ()
    if not hands or not isinstance(design.get("lines"), list):
        return q
    try:
        true = fxrequest.without_tags(q)[0]
        if candidate(true):
            true = wired(true)[0]
        into = drivers(true["design"])
        lines = []
        for x in design["lines"]:
            source = into.get(x["dst"], {}).get(int(float(x.get("dport", 1)))) if x["src"] in hands else None
            lines.append(dict(x, src=source[0], sport=source[1]) if source and source[0] in blocks and source[0] not in hands else x)
    except (G.GraphError, KeyError, TypeError, ValueError):
        return q
    return dict(q, design=dict(design, lines=lines))


def candidate(q):
    return any(b["type"] in KINDS for b in q["design"]["blocks"].values())


def wired(q):
    """(the request without its buses, the blocks put in, {Bus Assignment: (the signal it replaces, the one it puts there)})"""
    design = deepcopy(q["design"])
    blocks, put, seen, swaps = design["blocks"], {}, {}, {}
    into = drivers(design)

    def no(n, why):
        raise G.GraphError("UNSUPPORTED", "design.blocks." + n, why)
    for n, b in blocks.items():
        for k in b if b["type"] in KINDS else ():
            if k != "type" and k not in FIELDS[b["type"]]:
                no(n + "." + k, "%s of %s was not compared with Simulink: leave it out" % (k, b["type"]))
        if b["type"] in KINDS:   # (every setting is read, also at a block that nothing reads)
            blocks[n] = b = dict(b, **G.resolve_enums(b["type"], {k: v for k, v in b.items() if k != "type"}, "design.blocks." + n))
            if b["type"] == "BusCreator":
                text = b.get("Inputs", 2)
                b["Inputs"] = whole(text, "design.blocks.%s.Inputs" % n, "Inputs")
                G.bus_inputs(text, n)

    def pick(tree, path, n):
        """the signal of a path such as signal1.signal2"""
        for step in path.split("."):
            if not isinstance(tree, list) or step not in ["signal%d" % (i + 1) for i in range(len(tree))]:
                no(n, "the bus has no signal %s: its signals are named signal1, signal2 and so on by the inputs of the Bus Creator, and Simulink stops at another "
                      "name" % path[:60])
            tree = tree[int(step[6:]) - 1]
        return tree

    def enters(source, bus):
        """a signal, or a bus, on its way into a bus"""
        leaf = of(source)
        if not isinstance(leaf, list) and blocks[leaf[0]]["type"] not in SHOWN:
            no(bus, "%s (%s) runs into the bus: only signals straight out of an Inport or a Gain were compared with Simulink there, and behind some blocks it "
                    "stops, for their signal has a name of its own: wire this signal past the bus" % (leaf[0], blocks[leaf[0]]["type"]))
        return leaf

    def selector(n):
        """(the names, the bus) of a Bus Selector. All of its names are looked at, wired or not: a name that is not there stops Simulink"""
        b, ins = blocks[n], into.get(n, {})
        if str(b.get("OutputAsBus", "off")).strip().lower() != "off":   # (on and off are read in any letters)
            no(n + ".OutputAsBus", "OutputAsBus %s was not compared with Simulink: write off, and each signal has an output of its own" % b["OutputAsBus"])
        tree = of(ins[1]) if sorted(ins) == [1] else None
        if not isinstance(tree, list):
            no(n, "a Bus Selector picks signals out of a bus: lead the line of a Bus Creator straight into its one input")
        names = [x.strip() for x in str(b.get("OutputSignals", "signal1,signal2")).split(",")]
        for name in names:
            pick(tree, name, n)
        return names, tree

    path = []

    def of(source):
        """what a line carries: (block, port), or a list for a bus"""
        if source[0] in path and any(blocks[n]["type"] in KINDS for n in path[path.index(source[0]):]):   # (a ring of Unit Delays alone carries no bus)
            no(source[0], "the bus runs in a loop, %s: that was not compared with Simulink: take what runs into %s from a block outside the loop" % (
                " from ".join(path[path.index(source[0]):] + [source[0]]), source[0]))
        path.append(source[0])
        try:
            return carried(source)
        finally:
            path.pop()

    def carried(source):
        n, port = source
        b = blocks[n]
        t, ins = b["type"], into.get(n, {})
        if t == "BusCreator":
            if sorted(ins) != list(range(1, b["Inputs"] + 1)) or b["Inputs"] < 2:
                no(n, "a Bus Creator with Inputs %d needs a line into each of its inputs, two at least" % b["Inputs"])
            if any(blocks[ins[k][0]]["type"] == "BusSelector" for k in ins):
                no(n, "a signal out of a Bus Selector carries its name with it into the next bus: not compared with Simulink")
            return [enters(ins[k], n) for k in sorted(ins)]
        if t == "BusSelector":
            names, tree = selector(n)
            if not 1 <= port <= len(names):
                raise G.GraphError("BAD_CONNECTION", "design.blocks." + n, "this Bus Selector has %d outputs" % len(names))
            one = pick(tree, names[port - 1], n)
            if isinstance(one, list):
                no(n, "%s is a bus itself: pick its signals one by one, %s.signal1 and so on" % (names[port - 1], names[port - 1]))
            return one
        if t == "BusAssignment":
            names = [x.strip() for x in str(b.get("AssignedSignals", "signal1")).split(",")]
            if len(names) != 1 or sorted(ins) != [1, 2]:
                no(n, "a Bus Assignment of one signal was compared with Simulink, of several not")
            tree, value = of(ins[1]), enters(ins[2], n)
            if not isinstance(tree, list) or isinstance(value, list) or "." in names[0] or isinstance(pick(tree, names[0], n), list):
                no(n, "a Bus Assignment replaces one signal of the bus itself")
            k = int(names[0][6:]) - 1
            swaps[n] = tree[k][0], value[0]
            return tree[:k] + [value] + tree[k + 1:]
        if t == "UnitDelay" and sorted(ins) == [1]:
            if n in seen:
                return seen[n]
            seen[n] = source   # (a loop through it carries what its first turn carries: a single signal)
            tree = of(ins[1])
            if isinstance(tree, list):
                if any(k not in ("type",) for k in b):
                    no(n, "a Unit Delay on a bus was compared with Simulink with nothing written on it")
                if any(isinstance(x, list) for x in tree):
                    no(n, "a Unit Delay on a bus in a bus was not compared with Simulink")
                made = []
                for i, leaf in enumerate(tree):
                    m = "%s_%d" % (n, i + 1)
                    while m in blocks or m in put:
                        m += "_"
                    put[m] = leaf
                    made.append((m, 1))
                seen[n] = made
        return seen.get(n, source)

    buses = {n for n, b in blocks.items() if b["type"] in KINDS}
    # every block that names a signal of a bus is held against its bus before any of them is taken out, whether something reads it or not
    for n in sorted(buses):
        if blocks[n]["type"] == "BusSelector":
            selector(n)
        elif blocks[n]["type"] == "BusAssignment":
            of((n, 1))
        else:   # (what runs into a bus that nothing reads names no signal; but it must be there, and no bus holds itself)
            if max(into.get(n, {}), default=0) > blocks[n]["Inputs"]:
                raise G.GraphError("BAD_CONNECTION", "design.blocks." + n, "a line runs into input %d of this Bus Creator, which has %d" % (max(into[n]), blocks[n]["Inputs"]))
            within, todo = set(), [m for m, _ in into.get(n, {}).values()]
            while todo:
                m = todo.pop()
                if m in buses and m not in within:
                    within.add(m)
                    todo += [k for k, _ in into.get(m, {}).values()]
            if n in within:
                no(n, "a bus in a loop was not compared with Simulink")
    lines, gone = [], set(buses)
    if isinstance(q.get("outputs"), list) and set(q["outputs"]) & buses:
        no(sorted(set(q["outputs"]) & buses)[0], "a bus is no signal that a reply can hold: ask for its signals")
    for n in blocks:
        if blocks[n]["type"] == "UnitDelay" and isinstance(of((n, 1)), list):
            gone.add(n)
    for x in design["lines"]:
        if x["dst"] in gone:
            continue
        s = of((x["src"], whole(x.get("sport", 1), "design.lines", "output port")))
        if isinstance(s, list):
            no(x["dst"], "a bus runs into %s (%s): only a Bus Selector, a Bus Assignment, a Unit Delay and another Bus Creator take one here" % (
                x["dst"], blocks[x["dst"]]["type"]))
        lines.append(dict(x, src=s[0], sport=s[1]))
    for m, leaf in put.items():
        lines.append({"src": leaf[0], "sport": leaf[1], "dst": m, "dport": 1})
    new = {n: b for n, b in blocks.items() if n not in gone}
    new.update({m: {"type": "UnitDelay"} for m in put})
    # a block that only the bus read, and no one of its signals is picked, ends in a Terminator, as a line into nothing would
    read = {(x["src"], x["sport"]) for x in lines if "sport" in x}
    for n in list(new):
        if new[n]["type"] != "Outport" and any(x["src"] == n for x in design["lines"]) and not any(s == n for s, _ in read):
            m = n + "_end"
            while m in new or m in blocks:
                m += "_"
            new[m] = {"type": "Terminator"}
            put[m] = None
            lines.append({"src": n, "sport": 1, "dst": m, "dport": 1})
    return dict(q, design={"blocks": new, "lines": lines}), set(put), swaps


def _type(q, types, n):
    """the type of a signal as the answer gives it; one that nothing reads any more, as its Inport or its block has it written; None where neither says it"""
    text = types.get(n) or types.get(n + "[1]")
    if text is None:
        given, b = q.get("inputs") or {}, q["design"]["blocks"].get(n) or {}
        v = given.get(n) or given.get(n + "[1]")
        if b.get("type") == "Inport" and isinstance(v, dict):
            v = v.get("type", v)
            text = "fixdt(%s,%s,%s)" % (v.get("s"), v.get("wl"), v.get("fl")) if isinstance(v, dict) else v
        elif not str(b.get("OutDataTypeStr", "Inherit")).strip().startswith("Inherit"):
            text = b["OutDataTypeStr"]
    if text is None:
        return None
    text = "".join(str(text).split())
    return G.fc._named_type(text) or text


def _width(q, types, n):
    """the number of elements of a signal, by the same two"""
    own = re.compile(re.escape(n) + r"(\[[0-9]+\])?")   # (x[aux] is the name of another block)
    return max(sum(bool(own.fullmatch(k)) for k in some) for some in (types, q.get("inputs") or {}))


def answer(q, established, resolve):
    if not candidate(q):
        return None
    try:
        whole, put, swaps = wired(q)
    except RecursionError:
        raise G.GraphError("UNSUPPORTED", "design", "a bus in a loop was not compared with Simulink") from None
    if q.get("diagnostics"):
        raise G.GraphError("UNSUPPORTED", "diagnostics", "the rule that answers this design counts no overflows")
    import fxrequest
    whole, _ = fxrequest.without_terminators(whole)
    try:
        result = established(whole)
    except G.GraphError as refusal:
        try:
            result = resolve(whole, refusal)
        except G.GraphError as last:
            at = str(last.where).split(".")
            if len(at) > 2 and at[2] in put:   # (a name that the request does not hold)
                raise G.GraphError(last.code, "design", last.message) from None
            raise
    for n, (old, new) in sorted(swaps.items()):   # (Simulink stops at unlike types, BusComp_DataTypeError: 7 of 7 designs, on a Mac, 28 December 2026)
        kinds = [_type(q, result.get("compiled_types") or {}, m) for m in (old, new)]
        if None in kinds or kinds[0] != kinds[1]:
            raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "this Bus Assignment puts %s in the place of %s, and %s: Simulink takes only a signal of the type that stands there: "
                               "lead it through a Data Type Conversion to that type first" % (new, old, "their types are not alike" if None not in kinds else
                                                                                              "their types cannot both be told here"))
        wide = [_width(q, result.get("compiled_types") or {}, m) for m in (old, new)]
        if wide[0] != wide[1] or not all(wide):
            raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "this Bus Assignment puts %s (%d elements) in the place of %s (%d elements): a signal of another width was not "
                               "compared with Simulink there: replace it by one of the same width" % (new, wide[1], old, wide[0]))
    for field in ("compiled_types", "compiled_port_types", "parameter_quantization"):
        if isinstance(result.get(field), dict):
            result[field] = {n: t for n, t in result[field].items() if n.split(".")[0] not in put}
    tell(q, [result], result)
    return result
