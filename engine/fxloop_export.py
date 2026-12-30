"""Standalone native check for one causal Sum and discrete integrator."""
import hashlib
import json
import re
import struct
from pathlib import Path

import fxclock
import fxsteps
from fxperiod_export import DIALOG
from fxsteps import G


def describe(graph, q, reply):
    """Shared preview and writer eligibility, after all simulation checks."""
    blocks = graph.blocks
    names = {b["type"]:n for n,b in blocks.items()}
    if (graph.slope is not None or len(blocks) != 4 or set(names) != {"Inport","Sum","DiscreteIntegrator","Outport"}
            or graph.n < 2 or graph.n > 3000
            or any(not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,49}",k) for k in blocks)
            or any(not re.fullmatch("[A-Za-z0-9 .+_,:/^*()\\[\\]-]*",v)
                   for b in blocks.values() for v in b.values())):
        return None
    x = names["Inport"]
    i = names["DiscreteIntegrator"]
    a = names["Sum"]
    y = graph.y
    if set(reply["outputs"]) != {y}:
        return None
    s,w,f = graph.types[x]
    out = reply["outputs"][y]
    slope = 2.**-out["fl"]
    stop = fxclock.number(q["stop_time"]) if "stop_time" in q else (graph.n-1)*graph.step

    def dialog(name, defaults):
        settings = dict(defaults)
        settings.update((k,v) for k,v in blocks[name].items() if k!="type")
        if "SampleTime" in settings and fxsteps.period(settings["SampleTime"]) != -1:
            settings["SampleTime"] = repr(graph.step)
        settings.pop("StateSignalObject", None)
        return settings

    def pack(values,width):
        mask = (1 << width)-1
        return "".join(format(v & mask, f"0{width}b") for v in values)

    acc = dict(G.DEFAULTS["Sum"],SampleTime="-1",InputSameDT="off",OutMin="[]",OutMax="[]",LockScale="off")
    return dict(x=x,i=i,a=a,y=y,n=graph.n,step=repr(graph.step),stop=repr(stop),
                input=dict(s=s,w=w,f=f,words=pack(graph.xs[x],w)),
                sum=dialog(a,acc),integrator=dialog(i,DIALOG["DiscreteIntegrator"]),
                expected=dict(s=out["s"],w=out["wl"],slope=struct.pack(">d",slope).hex(),
                              words=pack(out["ints"],out["wl"])),output_type=out["type"])


def script(model,payload):
    text = json.dumps(payload,ensure_ascii=True,separators=(",",":"))
    parts = ["'"+text[j:j+768].replace("'","''")+"'" for j in range(0,len(text),768)]
    call = "fxloop('"+model+"',[ ...\n    "+" ...\n    ".join(parts)+"]);\n"
    return call.encode("ascii")+Path(__file__).with_name("fxstep_check.m.in").read_bytes()


def package(req,payload):
    model = req.get("name")
    if not isinstance(model,str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,49}",model) or model in (
            "break case catch classdef continue else elseif end for function global if otherwise parfor "
            "persistent return spmd switch try while").split():
        raise G.GraphError("BAD_PARAM" if "name" in req else "MISSING_FIELD","name","Use a valid model name.")
    data = script(model,payload)
    return {"main.m":data},dict(model=model,format="script",script="main.m",samples=payload["n"],
            outport=payload["y"],output_type=payload["output_type"],lanes=1,
            files={"main.m":hashlib.sha256(data).hexdigest()})
