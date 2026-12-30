"""One source block straight into a filter, no Inport in the model. The source alone is answered, and the filter behind an Inport is answered; together
they are the same: the filter runs on the source's samples, in double, at the source's period. Recorded in Simulink (R2026b, 60 designs, every word equal
to this rule's, which was fixed before): a Step, a sample-based pulse and a stair, each into each of FILTERS, at the periods 1, 0.1 and 0.001, with and
without an Outport of the source's own: three designs or more for every pair."""
from copy import deepcopy

import fxgraph_lib as G
import run_length

SOURCES = {"Step": "SampleTime", "DiscretePulseGenerator": "SampleTime", "PulseGenerator": "SampleTime", "RepeatingSequenceStair": "tsamp"}
FILTERS = ("DiscreteFilter", "DiscreteTransferFcn", "UnitDelay", "DiscreteFir")


def candidate(q):
    """the name of the source, or None"""
    blocks, lines = q["design"]["blocks"], q["design"]["lines"]
    found = [n for n, b in blocks.items() if b["type"] in SOURCES]
    if len(found) != 1 or q.get("inputs") or any(b["type"] == "Inport" for b in blocks.values()):
        return None
    n = found[0]
    into = [x for x in lines if x["src"] == n]
    fed = {x["dst"] for x in lines}
    if n in fed or any(b["type"] != "Outport" and m != n and m not in fed for m, b in blocks.items()):   # (a second beginning: a Constant, a Ground, a counter)
        return None
    kinds = [(blocks[x["dst"]]["type"], str(x.get("dport", 1)), str(x.get("sport", 1))) for x in into]
    if not all(p == "1" and s == "1" and (t in FILTERS or t == "Outport") for t, p, s in kinds) or not any(t in FILTERS for t, _, _ in kinds):
        return None
    b = blocks[n]
    if b["type"] in ("DiscretePulseGenerator", "PulseGenerator") and str(b.get("PulseType", "")).strip() != "Sample based":
        return None
    return n


def answer(q, established, resolve):
    """established(request): the first reading's answer; resolve(request, refusal): the later rules' answer"""
    n = candidate(q)
    if n is None:
        return None
    b = q["design"]["blocks"][n]
    period, step = run_length._number(b.get(SOURCES[b["type"]], "")), run_length.base(q)
    if not period or step != period:
        return None
    rest = {k: v for k, v in q.items() if k not in ("design", "inputs", "outputs", "nsteps", "stop_time", "diagnostics")}
    length = {k: q[k] for k in ("nsteps", "stop_time") if k in q}
    alone = established(dict(rest, **length, design={"blocks": {n: dict(b), "alone": {"type": "Outport"}}, "lines": [{"src": n, "dst": "alone"}]}))
    row = alone["outputs"]["alone"]
    if row["type"] != "double" or not row.get("hex"):
        return None
    if q.get("diagnostics"):
        raise G.GraphError("UNSUPPORTED", "diagnostics", "the rule that answers this design counts no overflows")
    blocks = {m: {"type": "Inport", "OutDataTypeStr": "double", "SampleTime": b[SOURCES[b["type"]]]} if m == n else dict(v) for m, v in q["design"]["blocks"].items()}
    whole = dict(rest, design={"blocks": blocks, "lines": deepcopy(q["design"]["lines"])}, inputs={n: {"type": "double", "hex": list(row["hex"])}}, nsteps=len(row["hex"]))
    if "outputs" in q:
        whole["outputs"] = q["outputs"]
    try:
        return established(deepcopy(whole))
    except G.GraphError as refusal:
        return resolve(whole, refusal)
