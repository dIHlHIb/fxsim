"""Checked script of an ideal double graph: library blocks, every known dialog field written and read back, every signal compared.

The runtime is the recorder that measured these graphs. With expected words it prints one PASS or FAIL line."""
import hashlib
from pathlib import Path
import re

import fxgraph_lib as G
import fxword
from fxfloatsim import lib_defaults
from fxstate_defaults import LIB, SAMPLE, AUTO
from fxstate_script import cell, linear

MATH, DISCRETE, LIMITS, LOGIC = (r"simulink/Math Operations/", "simulink/Discrete/", "simulink/Discontinuities/",
                                 "simulink/Logic and Bit Operations/")
PATHS = {
    "Gain": MATH+"Gain", "Sum": MATH+"Sum", "Product": MATH+"Product", "Abs": MATH+"Abs", "MinMax": MATH+"MinMax",
    "Math": MATH+"Math Function", "Sqrt": r"simulink/Math\nOperations/Sqrt", "Bias": r"simulink/Math\nOperations/Bias",
    "Trigonometry": r"simulink/Math\nOperations/Trigonometric\nFunction", "UnaryMinus": MATH+"Unary Minus", "Signum": MATH+"Sign",
    "UnitDelay": DISCRETE+"Unit Delay", "Delay": DISCRETE+"Delay", "DiscreteFir": DISCRETE+"Discrete FIR Filter",
    "DiscreteFilter": DISCRETE+"Discrete Filter", "DiscreteTransferFcn": DISCRETE+"Discrete Transfer Fcn",
    "DiscreteIntegrator": DISCRETE+"Discrete-Time Integrator", "DiscreteDerivative": DISCRETE+"Discrete Derivative",
    "Saturation": LIMITS+"Saturation", "DeadZone": LIMITS+"Dead Zone", "RateLimiter": LIMITS+"Rate Limiter",
    "Switch": "simulink/Signal Routing/Switch", "CompareToConstant": r"simulink/Logic and Bit\nOperations/Compare\nTo Constant",
    "CompareToZero": r"simulink/Logic and Bit\nOperations/Compare\nTo Zero", "RelationalOperator": LOGIC+"Relational Operator",
    "LogicalOperator": LOGIC+"Logical Operator", "DataTypeConversion": "simulink/Signal Attributes/Data Type Conversion",
    "Constant": "simulink/Sources/Constant", "Lookup1D": "simulink/Lookup Tables/1-D Lookup Table",
    "Lookup2D": "simulink/Lookup Tables/2-D Lookup Table", "BiquadFilter": "dsparch4/Biquad Filter"}
RANGE = dict(OutMin="[]", OutMax="[]", LockScale="off")
CLOCK, CROSS = dict(SampleTime="-1"), dict(ZeroCross="off")
MULTI = dict(InputSameDT="off")
OVER = dict(CollapseMode="All dimensions", CollapseDim="1")
MORE = {
    "Gain": {"Multiplication": "Element-wise(K.*u)", "ParamMin": "[]", "ParamMax": "[]", **RANGE, **CLOCK},
    "Sum": {"IconShape": "round", **MULTI, **OVER, **RANGE, **CLOCK},
    "Product": {"Multiplication": "Element-wise(.*)", **MULTI, **OVER, **RANGE, **CLOCK},
    "MinMax": {**MULTI, **OVER, **RANGE, **CLOCK, **CROSS}, "Abs": {**RANGE, **CLOCK, **CROSS}, "Signum": {**CLOCK, **CROSS},
    "Switch": {**MULTI, "AllowDiffInputSizes": "off", **RANGE, **CLOCK, **CROSS},
    "Saturation": {"LinearizeAsGain": "on", **RANGE, **CLOCK, **CROSS}, "DeadZone": {"LinearizeAsGain": "on", **CLOCK, **CROSS},
    "RelationalOperator": {"Operator": "<=", **MULTI, "OutDataTypeStr": "boolean", "RndMeth": "Simplest", **CLOCK, **CROSS},
    "LogicalOperator": {"Operator": "AND", "Inputs": "2", "OutDataTypeStr": "boolean", "AllPortsSameDT": "off",
                        "IconShape": "rectangular", **CLOCK},
    "CompareToConstant": {"OutDataTypeStr": "boolean", **CROSS}, "CompareToZero": {"OutDataTypeStr": "boolean", **CROSS},
    "DataTypeConversion": {**RANGE, **CLOCK}, "Constant": {"VectorParams1D": "on", "SampleTime": "inf", **RANGE},
    "Math": {"OutputSignalType": "auto", **RANGE, **CLOCK},
    "Sqrt": {"OutputSignalType": "auto", "AlgorithmType": "Exact", "Iterations": "3", **RANGE, **CLOCK},
    "UnaryMinus": CLOCK, "Trigonometry": {"OutputSignalType": "auto", **CLOCK},
    "UnitDelay": {"InputProcessing": SAMPLE, **CLOCK, "StateName": "", "StateMustResolveToSignalObject": "off"},
    "DiscreteDerivative": {"gainval": "1.0", "ICPrevScaledInput": "0.0", "OutDataTypeStr": AUTO, "RndMeth": "Floor", **RANGE},
    "Lookup1D": {"NumberOfTableDimensions": "1", **CLOCK}, "Lookup2D": {"NumberOfTableDimensions": "2", **CLOCK}}
SKIP = {"BiquadFilter": ("FilterObject",), "Trigonometry": ("NumberOfIterations",)}
WORDS = ("break case catch classdef continue else elseif end for function global if otherwise parfor persistent return "
         "spmd switch try while").split()


def fields(b):
    """(requested, library defaults) of one block; the recorder writes both in one call."""
    k = b["type"]
    asked = {f: v for f, v in b.items() if f != "type"}
    known = {**lib_defaults(k), **LIB.get(k, {}), **MORE.get(k, {})}
    return asked, {f: v for f, v in known.items() if f not in asked and f not in SKIP.get(k, ())}


def words(t, xs):
    return ["".join(map(str, xs))] if t == fxword.B else ["".join(fxword.word(float(x), t) for x in xs)]


def reached(plan):
    """Signals an Inport reaches; a branch of constants alone has no clock of the model."""
    to, seen, todo = {n: [] for n in plan.blocks}, set(), list(plan.ins)
    for n, src in plan.src.items():
        for a in src:
            to[a].append(n)
    while todo:
        n = todo.pop()
        if n not in seen:
            seen.add(n)
            todo += to[n]
    return [n for n, b in plan.blocks.items() if n in seen and b["type"] != "Outport"]


def call(model, label, plan, verbose, expected):
    """One design. expected: put the predicted words into the script and compare; else print the measured ones."""
    ids = {n: "s%d" % i for i, n in enumerate(plan.blocks, 1)}
    outs = G.ordered_ports(plan.blocks, "Outport")
    step = next(b["SampleTime"] for n, b in plan.blocks.items() if n in plan.ins and b.get("SampleTime", "-1") != "-1") \
        if any(plan.blocks[n].get("SampleTime", "-1") != "-1" for n in plan.ins) else "1"
    inputs = [[ids[n], n, plan.types[n], *words(*plan.data[n])] for n in G.ordered_ports(plan.blocks, "Inport")]
    blocks = [[ids[n], n, PATHS[b["type"]], *map(linear, fields(b))] for n, b in plan.blocks.items()
              if b["type"] not in ("Inport", "Outport")]
    wires = [[ids[a], ids[n], j] for n, src in plan.src.items() for j, a in enumerate(src, 1)]
    names = [*reached(plan), *outs]
    taps = [[ids[n], n, outs.index(n)+1 if n in outs else 0] for n in names]
    want = [[plan.types[n], *words(plan.types[n], plan.trace[n])] for n in names] if expected else []

    def group(rows):
        return "{"+", ...\n    ".join(map(cell, rows))+"}"
    head = [model, label, step.strip(), repr(plan.T), plan.n, int(verbose)]
    return "fxideal("+",".join(map(cell, head))+", ...\n  "+", ...\n  ".join(
        map(group, (inputs, blocks, wires, [[ids[n]] for n in outs], taps, want)))+");\n"


def runtime():
    return Path(__file__).with_name("fxideal_script.m.in").read_text(encoding="ascii")


def package(request, plan):
    G.check_request_fields(request, ("design", "inputs", "hw", "nsteps", "name", "out"))
    model = request.get("name")
    if not isinstance(model, str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,49}", model) or model in WORDS or model == "fxideal":
        raise G.GraphError("BAD_PARAM" if "name" in request else "MISSING_FIELD", "name",
                           "Use a non-keyword model name of 1 to 50 letters, digits or underscores")
    source = (call(model, model, plan, False, True)+"\n"+runtime()).encode("ascii")
    summary = dict(model=model, format="script", script="main.m", samples=plan.n,
                   outports=G.ordered_ports(plan.blocks, "Outport"), files={"main.m": hashlib.sha256(source).hexdigest()})
    if len(plan.outs) == 1:
        n, = plan.outs
        summary.update(outport=n, output_type=plan.types[n], width=1)
    return {"main.m": source}, summary
