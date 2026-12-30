"""Resolve anchored sampled vector cycles, cutting only causal state edges."""
from collections import deque
from graphlib import TopologicalSorter, CycleError
from fxsampled import (G, SAMPLE, Port, bounds, cast, choice, integer, parameter,
                     require, rounding, rows, unverified, vector, written)

DELAYS = {"UnitDelay", "Delay"}
WIDTHS = (2,3,4,5,8)
SAME = "Inherit: Same as first input"


def once(n, ins, out, signs):
    """This rule reckons a Sum exactly and rounds it once, into the output type. Simulink adds in an accumulator of 32 bits: where the sum needs more, it is rounded on its way in as
    well (13 designs, on a Mac, 29 December 2026); so is it where the output has 32 bits or more and does not hold both inputs. Answered where neither happens."""
    reach = lambda t: t[1]-t[0]-t[2]
    held = all(t[2] <= out[2] and reach(t) <= reach(out) and (out[0] or not t[0]) for t in ins)
    grid = max(t[2] for t in ins)
    need = max(map(reach, ins)) + 1 + grid + int(any(t[0] for t in ins) or -1 in signs)
    require(held or out[1] < 32 and need <= 32, "a Sum in a loop of vectors that is rounded twice",
            f"Convert the inputs of {n} so that their sum fits 32 bits, or write one loop for each element")


def alone(blocks, wires, inputs, result, ticks):
    """A vector loop goes out only where each element, asked as a design of its own, is answered with the same types and words: so it is asked whatever a single loop is asked, the table
    of recordings too (a Product of fractions 32 or more apart was answered as a vector and refused alone: 36 designs, 29 December 2026)"""
    import fxregion_api as api
    import fxroutes
    width = max(p.width for p in result.values())
    ends = [n for n,b in blocks.items() if b["type"]=="Outport"]
    for k in range(width):
        own, lines, given = {}, [], {}
        source = lambda u: wires[u][k+1][0] if blocks[u]["type"]=="Mux" else u
        for n,b in blocks.items():
            if b["type"]=="Mux":
                continue
            # (the types and the clock of the ends are settled here already, whatever their settings are written like)
            own[n] = {"type":b["type"]} if b["type"] in ("Inport","Outport") else {a:v for a,v in b.items()}
            if b["type"] in DELAYS:
                data = rows(b.get("InitialCondition","0"),"InitialCondition")
                row = data[k] if len(data)>1 else data[0]
                if len(data)==1:
                    row = row if len(row)==1 else row[k:k+1]
                text = ["%.17g"%v for v in row]
                own[n]["InitialCondition"] = text[0] if len(text)==1 else "["+" ".join(text)+"]"
            lines += [{"src":source(u),"dst":n,"dport":p} for p,(u,_) in wires[n].items()]
        used = {x["src"] for x in lines}
        for n,p in inputs.items():
            if n not in used:
                own.pop(n)
                continue
            s,w,f = p.t
            given[n] = {"s":s,"wl":w,"fl":f,"ints":list(p.lanes[min(k,p.width-1)][:ticks])}
        q = {"design":{"blocks":own,"lines":lines},"inputs":given}
        try:
            try:
                r = fxroutes._first(q)
            except G.GraphError as first:
                r = fxroutes.resolve(q, first, api._inputs, api.MAX_WORK, api.float_options)
            same = all([r["outputs"][n].get(a) for a in ("s","wl","fl")]==list(result[n].t) and r["outputs"][n]["ints"]==list(result[n].lanes[min(k,result[n].width-1)]) for n in ends)
        except G.GraphError:
            same = False
        require(same, "a loop of vectors whose elements are not answered so as designs of their own", "Write one loop for each element")


def simulate(blocks, wires, inputs, ticks, period):
    result = _simulate(blocks, wires, inputs, ticks, period)
    alone(blocks, wires, inputs, result, ticks)
    return result


def _simulate(blocks, wires, inputs, ticks, period):
    require(period==1, "feedback clock", "Use SampleTime=1")
    types = {n:p.t for n,p in inputs.items()}
    for t in types.values():
        bounds(t,f=60,bottom=-2)
    deps,queues,gains,modes = {},{},{},{}
    sums = {}
    sizes = {n:p.width for n,p in inputs.items()}
    kinds = {n:b["type"] for n,b in blocks.items()}
    delays = [n for n,k in kinds.items() if k in DELAYS]
    require(1<=len(delays)<=2 and (len(delays)==1 or "UnitDelay" in kinds.values()),
            "unverified state chain", "Use one Delay and at most one further UnitDelay")
    require(list(kinds.values()).count("Sum")==1, "unanchored feedback", "Use a single Sum with a typed vector on port 1")
    for n,b in blocks.items():
        k = kinds[n]
        ins = wires[n]
        require(all(p==1 for _,p in ins.values()) and set(ins)==set(range(1,len(ins)+1)),
                f"invalid ports at {n}", "Wire consecutive inputs from sport 1")
        deps[n] = [ins[j+1][0] for j in range(len(ins))]
        if k=="Inport":
            continue
        if k=="Mux":
            count = choice(integer(b.get("Inputs","2"),"Inputs"),WIDTHS,"Mux Inputs")
            require(all(u in inputs and sizes[u]==1 for u in deps[n]), "feedback Mux inputs",
                    "Collect scalar Inports of the same type")
        else:
            count = 2 if k in ("Sum","Product") else 1
        require(len(ins)==count, f"{n} has {len(ins)} inputs", f"Wire {count} ports")
        if k in DELAYS:
            choice(b.get("SampleTime","-1"),("-1","1","1.0"),"SampleTime")
            choice(b.get("InputProcessing",SAMPLE),(SAMPLE,),"InputProcessing")
        elif k not in ("Mux","Outport"):
            choice(k,("Sum","Gain","Product","DataTypeConversion"),"feedback block")
            spec = b.get("OutDataTypeStr")
            if k!="Sum" or spec!=SAME:
                types[n] = written(spec,f=60,bottom=-2)
            modes[n] = rounding(b)
            if k=="Sum":
                sums[n] = choice(b.get("Inputs", G.DEFAULTS[k]["Inputs"]),("++","+-","-+"),"Inputs")
                require("AccumDataTypeStr" not in b,"feedback accumulator","Omit AccumDataTypeStr")
            if k in ("Sum","Product"):
                choice(b.get("InputSameDT","off"),("off",),"InputSameDT")
            if k=="Product":
                choice(b.get("Inputs", G.DEFAULTS[k]["Inputs"]),("2","**"),"Inputs")
                choice(b.get("Multiplication","Element-wise(.*)"),("Element-wise(.*)",),"Multiplication")
            if k=="Gain":
                choice(b.get("Multiplication","Element-wise(K.*u)"),("Element-wise(K.*u)",),"Multiplication")
                choice(b.get("ParamDataTypeStr"),("fixdt(1,16,14)",),"ParamDataTypeStr")
                g = vector(b.get("Gain","1"),"Gain",-.5,1.5)
                require(len(g)==1,"vector gain inside feedback","Use Gain=0.5")
                gains[n] = parameter(g[0],(1,16,14),"Gain")
            if k=="DataTypeConversion":
                choice(b.get("ConvertRealWorld","Real World Value (RWV)"),("Real World Value (RWV)",),"ConvertRealWorld")
    try:
        order = list(TopologicalSorter({n:[] if n in delays else u for n,u in deps.items()}).static_order())
    except CycleError:
        require(False,"algebraic cycle","Cut every loop with a UnitDelay")
    for _ in blocks:
        before = len(sizes)+len(types)
        for n,u in deps.items():
            if not u:
                continue
            if u[0] in types:
                types.setdefault(n,types[u[0]])
            if kinds[n]=="Mux":
                sizes[n] = len(u)
            elif u[0] in sizes:
                sizes.setdefault(n,sizes[u[0]])
        if before==len(sizes)+len(types):
            break
    require(len(types)==len(sizes)==len(blocks),"unresolved feedback width or type",
            "Anchor Sum port 1 with an Inport vector and write its output type")
    for n,u in deps.items():
        if not u:
            continue
        k = kinds[n]
        choice(sizes[n],WIDTHS,"feedback width")
        if k=="Mux":
            require(all(types[v]==types[n] for v in u),"heterogeneous Mux","Use identical input types")
        if k in ("Sum","Product"):
            require(sizes[u[1]]==(1 if k=="Product" else sizes[n]), f"{k} port 2 width",
                    "Use equal vector Sum inputs and a scalar Product port 2")
    for n in sorted(delays,key=lambda n:kinds[n]):
        b = blocks[n]
        depth = 1 if kinds[n]=="UnitDelay" else choice(integer(b.get("DelayLength",G.JSON_LIBRARY_DEFAULTS["Delay"]["DelayLength"]),"DelayLength"),(2,3,4),"DelayLength")
        data = rows(b.get("InitialCondition","0"),"InitialCondition")
        ic = data[0]
        field = f"design.blocks.{n}.InitialCondition"
        if depth>1 and (len(data)!=1 or len(ic)!=1):
            width = sizes[n]
            if len(data)==1 and len(ic)!=depth and len(ic) in (width,width+1):
                e = G.GraphError("SIMULINK_ERROR", field,
                    f"InitialCondition last dimension must equal DelayLength={depth}. Use InitialCondition=0")
                e.more = {"error_id":"SimulinkBlocks:Delay:ICDimensionAndDelayLengthMismatch"}
                raise e
            if len(data)!=width or any(len(row)!=depth for row in data):
                unverified(field, f"Delay InitialCondition needs {width} rows and {depth} columns",
                           "InitialCondition=0")
            s,w,f = types[n]
            if not (s and 14<=w<=26 and 3<=f<=8 and kinds[deps[n][0]]=="Sum"
                    and set(kinds.values()) <= {"Inport","Sum","Delay","Outport"}
                    and all(p.t==types[n] for p in inputs.values())
                    and all(0<=v<=6 for row in data for v in row)):
                unverified(field, "Matrix InitialCondition needs a same-grid signed Sum loop, width 14..26, fraction 3..8 and values 0..6",
                           "InitialCondition=0")
            # One row per channel. Each column initializes a complete tick.
            queues[n] = deque(tuple(parameter(v,types[n],"InitialCondition") for v in step)
                              for step in zip(*data,strict=True))
            continue
        if depth==1 and (len(data)!=1 or len(ic) not in (1,sizes[n])):
            unverified(field, f"UnitDelay InitialCondition must be scalar or a row of width {sizes[n]}",
                       "InitialCondition=0")
        require(min(ic)>=0 and max(ic)<=6, "initial state outside 0..6", "Write InitialCondition=0")
        init = tuple(parameter(v,types[n],"InitialCondition") for v in ic)
        queues[n] = deque([init*sizes[n] if len(init)==1 else init]*depth)

    signs = {n: tuple(1 if op=="+" else -1 for op in text) for n,text in sums.items()}
    for n in signs:
        once(n, [types[u] for u in deps[n]], types[n], signs[n])

    def evaluate(n,frame):
        k = kinds[n]
        a,*rest = deps[n]
        x = frame[a]
        if k=="Outport":
            return x
        if k=="Mux":
            return tuple(frame[v][0] for v in deps[n])
        out = types[n]
        rnd,sat = modes[n]
        def convert(v,f):
            return cast(v,f,out,rnd,sat)
        f = types[a][2]
        if k=="Gain":
            return tuple(convert(v*gains[n],f+14) for v in x)
        if k=="DataTypeConversion":
            return tuple(convert(v,f) for v in x)
        b, = rest
        y,g = frame[b],types[b][2]
        if k=="Product":
            return tuple(convert(v*y[0],f+g) for v in x)
        sx,sy = signs[n]
        if out[1]>=32:
            return tuple(convert(sx*convert(v,f)+sy*convert(w,g),out[2]) for v,w in zip(x,y))
        h = max(f,g)
        return tuple(convert((sx*v << (h-f))+(sy*w << (h-g)),h) for v,w in zip(x,y))

    result = {n:Port(types[n],[[] for _ in range(sizes[n])]) for n in blocks}
    ops = [n for n in order if n not in inputs and n not in queues]
    # Input lanes are already complete. Consume one row per tick in
    # their existing order and keep writing every internal trace as before.
    streams = [(n, zip(*p.lanes)) for n,p in inputs.items()]
    frame = {}
    for tick in range(ticks):
        for n,stream in streams:
            frame[n] = next(stream)
        for n,q in queues.items():
            frame[n] = q[0]
        for n in ops:
            frame[n] = evaluate(n,frame)
        for n,q in queues.items():
            q.popleft()
            q.append(frame[deps[n][0]])
        for n,row in frame.items():
            for lane,v in zip(result[n].lanes,row,strict=True):
                lane.append(v)
    return result
