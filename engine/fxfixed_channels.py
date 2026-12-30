"""Independent fixed-point channels, only after all earlier routes decline.

An entire scalar graph, including its cycle, is compiled for each channel.
No operation is evaluated here. The scalar scheduler performs the old-state
reads and delayed writes, and retains every parameter and arithmetic guard.
"""
from copy import deepcopy
from fractions import Fraction
import re

import fxgraph_lib as G

OPS = {"Inport", "Outport", "Gain", "Sum", "Saturation", "DataTypeConversion",
       "UnitDelay", "DiscreteFilter"}
TARGET = "Intel->x86-64 (Windows64)"
SAMPLE = "Elements as channels (sample based)"
CLOCKS = {1/2000, .001, .01, 1/48000}


def channels(q, limit):
    if not isinstance(q, dict) or q.keys() - {"design", "inputs", "hw", "nsteps", "engine", "outputs", "detail"}:
        return
    if q.get("engine", "auto") not in ("auto", "python"):
        return
    hw = q.get("hw", {})
    if (not isinstance(hw, dict) or hw.keys() - {"FixedStep", "ProdHWDeviceType"}
            or hw.get("ProdHWDeviceType", TARGET) != TARGET):
        return
    d, data = q.get("design"), q.get("inputs")
    if not isinstance(d, dict) or d.keys() != {"blocks", "lines"} or not isinstance(data, dict):
        return
    b = d["blocks"]
    if not isinstance(b, dict) or not 1 <= len(b) <= G.MAX_BLOCKS or not isinstance(d["lines"], list):
        return
    roots, kinds = [], set()
    for name, op in b.items():
        if (not re.fullmatch("[A-Za-z][A-Za-z0-9_]*", name) or not isinstance(op, dict)
                or not all(isinstance(v, str) for v in op.values()) or op.get("type") not in OPS):
            return
        k = op["type"]
        kinds.add(k)
        if op.get("InputProcessing", SAMPLE) != SAMPLE:
            return
        if k == "Inport":
            roots.append(name)
        if k == "Gain" and op.get("Multiplication", "Element-wise(K.*u)") != "Element-wise(K.*u)":
            return
        if k == "Sum" and op.get("Inputs", "++") not in ("++", "+-", "-+", "--", "2"):
            return
        if k == "DiscreteFilter" and (op.get("FilterStructure", "Direct form II") != "Direct form II"
                                      or op.get("ExternalReset", "None") != "None"):
            return
        # Scalar parameters only. A numerator or denominator is a polynomial.
        if any("[" in v for key,v in op.items() if key not in ("Numerator","Denominator") and v != "[]"):
            return
    if not roots or "Outport" not in kinds:
        return
    if "DiscreteFilter" not in kinds and not {"UnitDelay", "Sum", "Saturation"} <= kinds:
        return
    width, residual = divmod(len(data),len(roots))
    if residual or not 2 <= width <= 4:
        return
    if any(op.get("PortDimensions","-1") not in ("-1",str(width)) for op in b.values()):
        return
    periods = set()
    for stamp in [b[n].get("SampleTime","1") for n in roots] + ([hw["FixedStep"]] if "FixedStep" in hw else []):
        if not isinstance(stamp,str) or len(stamp)>48 or not re.fullmatch(
                r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,2}|/[1-9][0-9]*)?",stamp):
            return
        periods.add(float(Fraction(stamp)))
    if len(periods)!=1 or not periods <= CLOCKS:
        return
    size = None
    for root in roots:
        first = None
        for j in range(1,width+1):
            v = data.get(f"{root}[{j}]")
            if not isinstance(v,dict) or v.keys()!={"s","wl","fl","ints"} or not isinstance(v["ints"],list):
                return
            grid = (v["s"],v["wl"],v["fl"])
            if v["wl"] not in (8,16,32) or first is not None and grid != first:
                return
            first = grid
            if size is None:
                size = len(v["ints"])
            if len(v["ints"]) != size:
                return
    if not 1 <= size <= G.MAX_STEPS or size*width*len(b)>limit:
        return
    return roots,width


def answer(q, limit):
    layout = channels(q,limit)
    if not layout:
        return
    import fxregion_api as cli
    roots,width = layout
    blocks = q["design"]["blocks"]
    want = q.get("outputs","outports")
    if want not in ("outports","all") and not isinstance(want,list):
        return
    template = deepcopy(q["design"])
    for op in template["blocks"].values():
        if op["type"] in ("Inport","Outport"):
            op.pop("PortDimensions",None)
    outputs,compiled = {},{}
    first = None
    for j in range(1,width+1):
        lane = {n:q["inputs"][f"{n}[{j}]"] for n in roots}
        # handle() does not re-enter the extension dispatch. Scalar failure
        # (including an unmeasured filter grid) prevents any partial answer.
        try:
            res = cli.handle(dict(q, design=deepcopy(template), inputs=lane, engine="python", outputs="all"))
        except G.GraphError as error:
            if error.code=="UNSUPPORTED" and any(v["type"]=="DiscreteFilter" and
                    error.where in ("design.blocks."+k,"design.blocks."+k+".RndMeth") for k,v in blocks.items()):
                raise
            return
        if res.get("status")!="ok" or set(res.get("outputs",{}))!=set(blocks):
            return
        if first is None:
            first = res
        elif any(res.get(k)!=first.get(k) for k in ("compiled_types","parameter_quantization","accumulator_types")):
            return
        for name,v in res["outputs"].items():
            if "ints" not in v:
                return
            key = f"{name}[{j}]"
            outputs[key] = v
            compiled[key] = v["type"]
    if want=="outports":
        want=[f"{n}[{j}]" for n in G.ordered_ports(blocks,"Outport") for j in range(1,width+1)]
    elif want=="all":
        want=list(outputs)
    if not want or not all(isinstance(k,str) and k in outputs for k in want) or len(set(want))!=len(want):
        return
    return dict(status="ok", compiled_types=compiled, compiled_port_types={},
                parameter_quantization=first.get("parameter_quantization",{}),
                accumulator_types={f"{k}[{j}]":t for k,t in first.get("accumulator_types",{}).items()
                                   for j in range(1,width+1)},
                outputs={k:outputs[k] for k in want}, hw=first["hw"],hw_default=first["hw_default"],
                metrics=dict(engine="python",nsteps=first["metrics"]["nsteps"],nblocks=len(blocks)),
                export=dict(possible=False,code="UNSUPPORTED",where="design",
                            message="Independent fixed-point channel fallback supports simulation only"))
