"""The S-R Flip-Flop of Simulink's Extras, drawn with blocks that are answered: Q = not R and (S or Q before), which is 0 when both are set; the second output
is not Q, and 0 as well when both are set. Its inputs are boolean; Simulink stops at any other type (recorded)."""
from copy import deepcopy

import fxgraph_lib as G

KIND = "SRFlipFlop"


def candidate(q):
    return any(b["type"] == KIND for b in q["design"]["blocks"].values())


def drawn(q):
    """(the request with every flip-flop drawn out, {flip-flop: [(source, port) of S, of R]}, the names put in)"""
    design = deepcopy(q["design"])
    blocks, lines, ports, put = design["blocks"], design["lines"], {}, set()
    for n in [n for n, b in blocks.items() if b["type"] == KIND]:
        where, b = "design.blocks." + n, blocks[n]
        for k in b:
            if k not in ("type", "initial_condition"):
                raise G.GraphError("BAD_PARAM", where + "." + k, "unknown parameter %s for %s; it has initial_condition only" % (k, KIND))
        start = str(b.get("initial_condition", "0")).strip()
        if start not in ("0", "1"):
            raise G.GraphError("UNSUPPORTED", where + ".initial_condition", "initial_condition %s of a flip-flop: 0 and 1 were compared with Simulink" % start[:40])
        into = {str(x.get("dport", 1)): x for x in lines if x["dst"] == n}
        if set(into) != {"1", "2"} or sum(x["dst"] == n for x in lines) != 2:
            raise G.GraphError("BAD_CONNECTION", where, "a flip-flop takes S at its input 1 and R at its input 2")
        if any(str(x.get("sport", 1)) not in ("1", "2") for x in lines if x["src"] == n):
            raise G.GraphError("BAD_CONNECTION", where, "a flip-flop has the outputs 1, Q, and 2, not Q")

        def name(tail):
            m = "%s_%s" % (n, tail)
            while m in blocks:
                m += "_"
            put.add(m)
            return m
        before, either, clear, both, other = (name(t) for t in ("before", "set", "clear", "both", "not"))
        s, r = ((into[k]["src"], into[k].get("sport", 1)) for k in "12")
        ports[n] = [s, r]
        lines[:] = [x for x in lines if x["dst"] != n]
        blocks.update({before: {"type": "UnitDelay", "InitialCondition": start}, either: {"type": "LogicalOperator", "Operator": "OR", "Inputs": "2"},
                       clear: {"type": "LogicalOperator", "Operator": "NOT"}, both: {"type": "LogicalOperator", "Operator": "AND", "Inputs": "2"},
                       other: {"type": "LogicalOperator", "Operator": "NOR", "Inputs": "2"}})
        blocks[n] = {"type": "LogicalOperator", "Operator": "AND", "Inputs": "2"}
        for x in lines:
            if x["src"] == n and str(x.get("sport", 1)) == "2":
                x["src"], x["sport"] = other, 1

        def line(a, b_, port, out=1):
            lines.append({"src": a, "sport": out, "dst": b_, "dport": port})
        line(s[0], either, 1, s[1])
        line(before, either, 2)
        line(r[0], clear, 1, r[1])
        line(clear, n, 1)
        line(either, n, 2)
        line(n, before, 1)
        line(s[0], both, 1, s[1])
        line(r[0], both, 2, r[1])
        line(n, other, 1)
        line(both, other, 2)
        # (a source that is a flip-flop itself was renamed at its second output)
    # what is read by nobody is left out: a design may take one output only
    asked = set(q["outputs"]) if isinstance(q.get("outputs"), list) else set()
    more = True
    while more:
        dead = {m for m in put if m not in asked and not any(x["src"] == m for x in lines)}
        put -= dead
        for m in dead:
            del blocks[m]
        lines[:] = [x for x in lines if x["dst"] not in dead]
        more = bool(dead)
    return dict(q, design=design), ports, put


def stops(n, letter, found):
    return G.GraphError("PORT_TYPE_INVALID", "design.blocks." + n, "the input %s of a flip-flop is %s, and Simulink stops there (OutputPortDataTypeMismatch): it takes boolean "
                        "signals only; put a Compare To Zero with relop ~= in front" % (letter, found))


def answer(q, established, resolve):
    if not candidate(q):
        return None
    whole, ports, put = drawn(q)
    if q.get("diagnostics"):
        raise G.GraphError("UNSUPPORTED", "diagnostics", "the rule that answers this design counts no overflows")
    try:
        result = established(whole)
    except G.GraphError as refusal:
        try:
            result = resolve(whole, refusal)
        except G.GraphError as last:
            at, types = str(last.where).split("."), {}
            for x in q["design"]["lines"]:   # (is it an input that is not boolean? asked of the inputs that the request gives itself)
                v = (q.get("inputs") or {}).get(x["src"])
                if x["dst"] in ports and isinstance(v, dict) and v.get("type") != "boolean":
                    raise stops(x["dst"], "S" if str(x.get("dport", 1)) == "1" else "R", "given as %s" % (v.get("type") or "fixdt(%s,%s,%s)" % (
                        v.get("s"), v.get("wl"), v.get("fl")))) from None
            if len(at) > 2 and at[2] in put:   # (a name that the request does not hold)
                raise G.GraphError(last.code, "design", "with its flip-flops drawn out: " + last.message) from None
            raise
    types, beside = result["compiled_types"], result.get("compiled_port_types") or {}
    import fxwires
    true = {(x["dst"], str(x.get("dport", 1))): (x["src"], str(x.get("sport", 1))) for x in fxwires.seen_from(q)["design"]["lines"]}
    for n in ports:
        for port, letter in zip("12", "SR"):
            source, out = true[n, port]
            if q["design"]["blocks"][source]["type"] == KIND:
                continue
            found = types.get(source) if out == "1" else (beside.get(source) or {}).get(out)
            if found is None:
                raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "the type of the input %s of this flip-flop is not known here, and Simulink takes boolean signals "
                                   "only: put a Compare To Zero with relop ~= in front" % letter)
            if found != "boolean":
                raise stops(n, letter, found)
    result["compiled_types"] = {n: t for n, t in types.items() if n not in put}
    for field in ("compiled_port_types", "parameter_quantization"):
        if isinstance(result.get(field), dict):
            result[field] = {n: t for n, t in result[field].items() if n.split(".")[0] not in put}
    return result
