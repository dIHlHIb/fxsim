"""Self-checking host table scripts from the same validated ports as fxgraph."""
from pathlib import Path
import hashlib
import json
import re

import fxdialog as D
import fxgraph_lib as G

LIB = {
    "FromWorkspace": "Sources/From Workspace", "Outport": "Sinks/Out1",
    "CounterFreeRunning": "Sources/Counter\nFree-Running", "UnitDelay": "Discrete/Unit Delay",
    "Sum": "Math Operations/Sum", "DirectLookupND": "Lookup Tables/Direct Lookup Table (n-D)",
    "Lookup1D": "Lookup Tables/1-D Lookup Table", "Lookup2D": "Lookup Tables/2-D Lookup Table",
    "Prelookup": "Lookup Tables/Prelookup",
    "InterpolationUsingPrelookup": "Lookup Tables/Interpolation Using Prelookup",
}
TEMPLATE = Path(__file__).with_name("fxtable_check.m.in")


def stream(port):
    t = port.t
    xs = (x for row in port.lanes for x in row)
    if t in D.FLOATS:
        s, w, f = 1, 32 if t=="single" else 64, 0
        raw = "".join(D.fp.bits(x,t) for x in xs)
    else:
        s, w, f = t
        raw = "".join(format(x % (1<<w), f"0{w}b") for x in xs)
    return dict(t=D.text(t), sg=s, bits=w, frac=f, width=port.width, raw=raw)


def describe(blocks, incoming, signals, period, n, pack):
    if n < 2 or sum(p.width for p in signals.values())*n > 250000:
        return None
    outs = G.ordered_ports(blocks, "Outport")
    nodes, edges = [], []
    for name in [b for b in blocks if b not in outs]+outs:
        b = blocks[name]
        if len(name)>50 or any(not v.isascii() or re.search(r"[%!@{}\r\n]",v) for v in b.values()):
            return None
        if not pack:
            continue
        k = b["type"]
        p = {key:v for key,v in b.items() if key!="type"}
        stimulus = []
        if k=="Inport":
            k = "FromWorkspace"
            p = dict(VariableName="src_"+name, SampleTime=str(period), Interpolate="off",
                     OutputAfterFinalValue="Holding final value", ZeroCross="off", OutDataTypeStr="Inherit: auto")
            stimulus = stream(signals[name,1])
        elif k=="Outport":
            p = dict(Port=str(outs.index(name)+1))
        elif k=="CounterFreeRunning":
            p["tsamp"] = str(period)
        elif k=="UnitDelay":
            p.update(InitialCondition="0", InputProcessing="Elements as channels (sample based)", SampleTime="-1")
        elif k in ("Lookup1D","Lookup2D"):
            # The evaluator resolved omitted fields using the short dialog defaults.
            p = {**D.DEFAULT, **p}
            p.pop("SampleTime")
            p["NumberOfTableDimensions"] = str(len(incoming[name]))
        elif k=="Prelookup":
            p = {**G.DEFAULTS[k], **p}
        elif k=="DirectLookupND":
            p.setdefault("InputsSelectThisObjectFromTable","Element")
            p.setdefault("RemoveProtectionInput","off")
        nodes.append(dict(name=name,kind=k,library="simulink/"+LIB[k],fields=p,signal=stimulus))
        edges.extend(dict(src=x,dst=name,sport=sp,dport=j) for j,(x,sp) in enumerate(incoming[name],1))
    if not pack:
        return True
    expected = [dict(port=name, expected=stream(signals[name,1])) for name in outs]
    return dict(step=str(period), T=str(period), n=n, blocks=nodes, lines=edges, outputs=expected)


def prepare(req, prior=None):
    """Build the same checked plan as the table simulation route."""
    import fxregion_api
    import fxtables
    q = {k:v for k,v in req.items() if k not in ("mode","name","out")}
    if prior is not None:
        # Only an explicit script request can add a checker to an older answer.
        answer = fxtables.retry(q, fxregion_api.MAX_WORK)
        if not answer or prior.get("status") != "ok" or set(prior["outputs"]) != set(answer["outputs"]):
            return None
        for key, old in prior["outputs"].items():
            new = answer["outputs"][key]
            words = "ints" if "ints" in new else "hex"
            if old["type"] != new["type"] or old.get(words) != new[words]:
                return None
            if "t" in old and old["t"] != new["t"]:
                return None
    return fxtables.run(q, fxregion_api.MAX_WORK, package=True)


def call(name, payload):
    text = json.dumps(payload,ensure_ascii=True,separators=(",",":"))
    chunks = ["'"+text[i:i+768].replace("'","''")+"'" for i in range(0,len(text),768)]
    return "fxtable('"+name+"',[ ...\n    "+" ...\n    ".join(chunks)+"]);\n"


def package(req, payload):
    name = req.get("name")
    reserved = "break case catch classdef continue else elseif end for function global if otherwise parfor persistent return spmd switch try while"
    if not isinstance(name,str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,49}",name) or name in reserved.split():
        raise G.GraphError("BAD_PARAM" if "name" in req else "MISSING_FIELD","name","Use a valid model name.")
    script = call(name,payload).encode("ascii") + TEMPLATE.read_bytes()
    outputs = [dict(outport=p["port"],output_type=p["expected"]["t"],lanes=p["expected"]["width"])
               for p in payload["outputs"]]
    return {"main.m":script},dict(model=name,format="script",script="main.m",samples=payload["n"],
        files={"main.m":hashlib.sha256(script).hexdigest()},**(outputs[0] if len(outputs)==1 else dict(outputs=outputs)))
