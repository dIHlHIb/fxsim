"""Publish a validated composition and check every typed trace in memory."""
import hashlib
from pathlib import Path
import re

import fxgraph_lib as G
import fxfloat_network as fxmixed
import fxreal
from fxstate_script import cell, linear, MASK
from fxstate_defaults import BQ
from fxword import FLOAT, B, word, grid

PATHS = {"MultiportSwitch": "built-in/MultiPortSwitch", "Saturation": "built-in/Saturate",
         "LogicalOperator": "built-in/Logic", "RoundingFunction": "built-in/Rounding",
         "CompareToConstant": r"simulink/Logic and Bit\nOperations/Compare\nTo Constant", BQ: MASK}


def source(port):
    t, lanes = port
    if t in FLOAT:
        return [t, *["".join(word(v, t) for v in lane) for lane in lanes]]
    if t == B:
        return [t, *["".join(map(str, lane)) for lane in lanes]]
    sign, w, frac = grid(t)
    return [sign, w, frac, *["".join(format(x % (1 << w), f"0{w}b") for x in lane) for lane in lanes]]


def expected(port):
    t, lanes = port
    fmt = (lambda x: word(x, t)) if t in FLOAT else str
    return [t, [" ".join(map(fmt, lane)) for lane in lanes]]


def describe(plan):
    """Internal native names keep recorder variables separate from graph labels."""
    ids = {k: f"b{i}" for i, k in enumerate(plan.blocks, 1)}
    feeds = [[ids[k], source(plan.sources[k])] for k in G.ordered_ports(plan.blocks, "Inport")]
    blocks, wires, taps = [], [], []
    outputs = G.ordered_ports(plan.blocks, "Outport")
    for k, b in plan.blocks.items():
        op = b["type"]
        if op in ("Inport", "Outport"):
            continue
        if k in plan.dialogs:
            params, other = plan.dialogs[k], []
        else:
            defaults = fxreal.OPERATORS[op][0]
            params = {name: b.get(name, value) for name, value in defaults.items()}
            other = linear(fxreal.construction_fields(op))
        blocks.append([ids[k], PATHS.get(op, "built-in/"+op), linear(params), other])
    for k, ports in plan.wires.items():
        for i, (src, j) in enumerate(ports, 1):
            wires.append([ids[src], j, ids[k], i])
    for (k, j), port in plan.traces.items():
        output = outputs.index(k)+1 if k in outputs else 0
        label = k if j == 1 else f"{k}__port{j}"
        taps.append([ids[k], j, label, output, int(plan.blocks[k]["type"] == "Constant"), expected(port)])
    return feeds, blocks, wires, [ids[k] for k in outputs], taps


def render(model, plan, verbose=False):
    def group(rows):
        return "{"+", ...\n    ".join(map(cell, rows))+"}"
    head = ",".join(map(cell, [model, repr(plan.step), plan.n, int(verbose)]))
    return "fx84mix("+head+", ...\n    "+", ...\n    ".join(map(group, describe(plan)))+");\n"


def runtime():
    return Path(__file__).with_name("fxmixed_script.m.in").read_text(encoding="ascii")


def package(request):
    import fxregion_api as cli
    G.check_request_fields(request, ("design", "inputs", "hw", "nsteps", "name", "out"))
    model = request.get("name")
    if not isinstance(model, str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,49}", model) or model in (
            "break case catch classdef continue else elseif end for function global if otherwise parfor "
            "persistent return spmd switch try while").split():
        raise G.GraphError("BAD_PARAM" if "name" in request else "MISSING_FIELD", "name",
                           "Use a non-keyword model name of 1 to 50 letters, digits or underscores")
    q = {k: v for k, v in request.items() if k not in ("name", "out")}
    plan, result = fxmixed.solve(q, cli.MAX_WORK)
    source = (render(model, plan) + runtime()).encode("ascii")
    summary = dict(model=model, format="script", script="main.m", samples=plan.n,
                   outports=G.ordered_ports(plan.blocks, "Outport"),
                   files={"main.m": hashlib.sha256(source).hexdigest()})
    if len(plan.outputs) == 1:
        name, = plan.outputs
        summary.update(outport=name, output_type=next(iter(result["outputs"].values()))["type"],
                       width=len(plan.traces[name, 1].lanes))
    return {"main.m": source}, summary
