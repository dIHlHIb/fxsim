"""Use the installed, width-checked planners for a stateless table.

Batch lanes as consecutive samples. The surrounding graph has already
resolved the clock, ports, feedback, storage and lane order. Never use a
compiled plan whose output differs from the proposed arithmetic.
"""
from itertools import chain
import fxgraph_lib as G
import fxfloat_c
from fxtables import D, DIRECT, vector


def literal(values,shape):
    if len(shape)==1:
        return vector(values)
    if len(shape)==2:
        rows = [" ".join(map(str,values[i::shape[0]])) for i in range(shape[0])]
        return "["+";".join(rows)+"]"
    return "reshape("+vector(values)+","+ ",".join(map(str,shape))+")"


def native(kind,b,sources,t,words,shape,reference):
    types = {f"x{i}":p.t for i,p in enumerate(sources,1)}
    streams = {k:list(chain.from_iterable(p.lanes)) for k,p in zip(types,sources)}
    blocks = {k:dict(type="Inport") for k in types}
    lines = [dict(src=k,dst="op",dport=j) for j,k in enumerate(types,1)]
    lines.append(dict(src="op",dst="y"))
    blocks["y"] = dict(type="Outport")
    op = blocks["op"] = dict(b)
    design = dict(blocks=blocks,lines=lines)
    n = len(reference)
    if kind==DIRECT or t in D.FLOATS:
        if kind==DIRECT:
            # Every stored integer is <=32 bits, exactly representable as
            # double. Only clamping and a gather are performed by this op.
            op.update(Table=literal(words,shape),TableDataTypeStr="double")
            work = "double"
        else:
            if b["BreakpointsSpecification"]!="Explicit values":
                return None  # the core divides, even search uses a reciprocal
            op["type"] = f"Lookup{len(shape)}D"
            if len(shape)>1:
                op["Table"] = "reshape("+vector(words)+",["+" ".join(map(str,shape))+"])"
            work = t
        ins = {k:(types[k],v) for k,v in streams.items()}
        result = fxfloat_c.plan({},design,ins,n,types=dict(types,op=work,y=work))
        if result is None:
            return None
        out = result[0]["y"][1]
        if t in D.FLOATS:
            if all(D.fp.bits(x,t)==D.fp.bits(y,t) for x,y in zip(out,reference,strict=True)):
                return out
            return None
        return list(map(int,out)) if out==reference else None

    # The ordinary fixed compiler owns its complete plan and overflow proof.
    # Only materialize the subset it accepts. The reference handles the rest.
    op["type"] = f"Lookup{len(shape)}D"
    for key,value in D.CONSTANT.items():
        if op.get(key)==value:
            op.pop(key)
    for d in range(1,len(shape)+1):
        key=f"BreakpointsForDimension{d}"
        for suffix in ("Min","Max","Source"):
            op.pop(key+suffix,None)
    if op["BreakpointsSpecification"]=="Even spacing":
        for d,count in enumerate(shape,1):
            key=f"BreakpointsForDimension{d}"
            start=float(op.pop(key+"FirstPoint"))
            gap=float(op.pop(key+"Spacing"))
            op[key]=vector(start+i*gap for i in range(count))
        op["BreakpointsSpecification"]="Explicit values"
    op.update(IndexSearchMethod="Binary search",BeginIndexSearchUsingPreviousIndexResult="off")
    try:
        d = G.Design(design)
        d.compile(types)
        if not d.vm_ok or d.otype["op"]!=t:
            return None
        logs,_ = G.run_fast(d,streams,n,["y"])
    except (G.GraphError, ValueError, G.CoreFallback):
        return None
    if getattr(d,"c_fallback",False):
        return None
    result = list(logs["y"])
    return result if result==reference else None
