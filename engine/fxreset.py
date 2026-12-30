"""A reset port on Discrete Filter and Discrete Transfer Fcn, by the recorded rules of the same filter without one.

A reset writes InitialStates into every state before the hit is computed. The filter then runs as
one that starts at that hit. So the samples between two resets are one request without the reset
port. No recurrence is written here. A floating filter keeps its own reset route, which was
recorded with an int8 control. Only the sign of a control enters the edge rule, so any integer
or boolean control becomes its sign. A vector Transfer Fcn asks for each channel with the scalar control.
"""
from fxcopy import request as deepcopy

import fxclock
import fxcore
import fxgraph_lib as G
from fxindexed import CASTS, KEYS, Outside, chain, spelling, layout, need, period

MODES = {"DiscreteFilter": ("Rising", "Falling", "Either"), "DiscreteTransferFcn": ("Rising", "Falling", "Either", "Level", "Level hold")}
SEGMENTS = 256


def signs(row):
    """The control as -1, 0 or 1."""
    need(isinstance(row, dict) and isinstance(row.get("ints"), list) and all(type(x) is int for x in row["ints"]))
    return [(x > 0) - (x < 0) for x in row["ints"]]


def hits(mode, control):
    """Ticks of a reset. The two samples before the first tick are zero."""
    p = c = 0
    found = []
    for i, x in enumerate(control):
        if fxcore.delay_reset(mode, x, c, p):
            found.append(i)
        p, c = c, x
    return found


def joined(parts, n):
    """One reply from the replies of consecutive pieces with equal types."""
    first = deepcopy(parts[0])
    for part in parts:
        need(part["compiled_types"] == first["compiled_types"] and part["outputs"].keys() == first["outputs"].keys())
    for key, row in first["outputs"].items():
        for field in ("ints", "bool"):
            if field in row:
                row[field] = [x for part in parts for x in part["outputs"][key][field]]
        need(len(row.get("ints", row.get("bool", ()))) == n)
    first["metrics"] = dict(first.get("metrics", {}), engine="python", nsteps=n)
    return first


def solve(q, read, limit):
    need(isinstance(q, dict) and q.keys() <= KEYS - {"detail", "stop_time"} and q.get("engine", "auto") in ("auto", "python"))
    need(q.get("outputs", "outports") == "outports")
    d, data = q["design"], q["inputs"]
    need(isinstance(d, dict) and d.keys() == {"blocks", "lines"} and isinstance(data, dict))
    blocks, lines = d["blocks"], d["lines"]
    need(all(isinstance(b, dict) and all(isinstance(v, str) for v in b.values()) for b in blocks.values()))
    name, = (n for n, b in blocks.items() if b.get("ExternalReset", "None") != "None")
    b = blocks[name]
    need(b["type"] in MODES and b["ExternalReset"] in MODES[b["type"]])
    need(all(x["type"] in CASTS | {"Inport", "Outport"} for n, x in blocks.items() if n != name))
    wire, = (x for x in lines if x["dst"] == name and x.get("dport", 1) == 2)
    gate = wire["src"]
    need(blocks[gate]["type"] == "Inport" and sum(x["src"] == gate for x in lines) == 1 and gate in data)
    t, _ = period(blocks, q.get("hw", {}))
    floating = [v.get("type") in ("double", "single") for k, v in data.items() if k != gate]
    control = signs(data[gate])
    if any(floating):
        need(all(floating) and (data[gate].get("type"), data[gate].get("s"), data[gate].get("wl")) != (None, 1, 8))
        ask = dict(q, inputs=dict(data, **{gate: dict(s=1, wl=8, fl=0, ints=control)}))
        result = chain(ask, read, limit, stop=route)
        result["compiled_types"][gate] = "boolean" if data[gate].get("type") == "boolean" else G._tstr(tuple(data[gate][k] for k in ("s", "wl", "fl")))
    else:
        n = len(control)
        need({len(v["ints"]) for v in data.values()} == {n} and q.get("nsteps", n) == n)
        rest = {k: v for k, v in blocks.items() if k != gate}
        if b["type"] == "DiscreteTransferFcn":
            names, width = layout({k: v if k != name else {**v, "ExternalReset": "None"} for k, v in rest.items()}, {k: v for k, v in data.items() if k != gate})
            need(width == 1)   # (no recording has a fixed-point vector in a Transfer Fcn with a reset: SM1 03)
            parts = [chain(dict(q, inputs={gate: data[gate], **{k: data[lanes[j]] for k, lanes in names.items()}}), read, limit, stop=route) for j in range(width)]
            result = deepcopy(parts[0])
            need(all(x["compiled_types"] == result["compiled_types"] for x in parts))
            result["outputs"] = {"%s[%d]" % (k, j + 1): row for k in parts[0]["outputs"] for j, x in enumerate(parts) for row in (x["outputs"][k],)}
            types = result["compiled_types"]
            result["compiled_types"] = {**{"%s[%d]" % (k, j + 1): v for k, v in types.items() if k != gate for j in range(width)}, gate: types[gate]}
        else:
            starts = sorted({0, *hits(b["ExternalReset"], control)})
            need(len(starts) <= SEGMENTS)
            clear = dict(d, blocks={**rest, name: {k: v for k, v in b.items() if k != "ExternalReset"}}, lines=[x for x in lines if x is not wire])
            parts = []
            for a, z in zip(starts, starts[1:] + [n]):
                piece = {k: dict(v, ints=v["ints"][a:z]) for k, v in data.items() if k != gate}
                parts.append(chain(dict(q, design=clear, inputs=piece, nsteps=z - a), read, limit, stop=route))
            result = joined(parts, n)
            result["compiled_types"][gate] = "boolean" if data[gate].get("type") == "boolean" else G._tstr(tuple(data[gate][k] for k in ("s", "wl", "fl")))
        if fxclock.ordinary(t):
            for row in result["outputs"].values():
                row["t"] = fxclock.stamps(t, n)
    result.pop("input_sha256", None)
    result["export"] = dict(possible=False, code="UNSUPPORTED", where="design", message="A filter with a reset port by this rule has simulation only")
    return result


def route(q, read, limit, writer=None):
    if writer is not None or read is None:
        return None
    try:
        spelling(q)
        return solve(deepcopy(q), read, limit)
    except (Outside, G.GraphError, ArithmeticError, ValueError, TypeError, AttributeError, LookupError):
        return None   # the established diagnosis stands
