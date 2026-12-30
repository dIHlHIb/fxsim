"""Measured dialog tables in one synchronous host graph.

Use the existing dialog and clock parsers. Positions are lane-major pairs
of (address, stored fraction). A separate Prelookup makes those two words
visible and allows several interpolators to use exactly the same positions.
"""
from bisect import bisect_right
from fractions import Fraction
from graphlib import TopologicalSorter
from itertools import chain
import math
import os
import re

import fxclock
from fxtable_cells import CLEAN, CLOCKS
import fxdialog as D
import fxdialog_fixed as fixed
import fxdialog_float as floating
import fxfloatsim as FS
import fxgraph_lib as G
import fxlanes as L
from fxirule import cast, quotient, raised_floor
from fxperiods import accept, horizon

DIRECT = "DirectLookupND"
PRE = ("Prelookup",)
INTERP = ("InterpolationUsingPrelookup",)
TABLES = ("Lookup1D", "Lookup2D", DIRECT, *PRE, *INTERP)
PHASE = ("UnitDelay", "Sum", "CounterFreeRunning")
MAX_CELLS = 1024


def admit(block, t, search="-", method="index", extrap="-", last="off"):
    number = t if t in D.FLOATS else "signed" if t[0] else "unsigned"
    key = (block, search, method, extrap, number, int(last == "on"))
    accept(CLEAN.get(key, 0) >= 3)


def fields(b, keys, **defaults):
    accept(b.keys() <= set(keys.split()) | defaults.keys() | {"type"})
    accept(all(b.get(k, v) == v for k, v in defaults.items()))


def supported(t):
    return t in D.FLOATS or (isinstance(t, tuple) and t[1] in (8, 16, 32) and 0 <= t[2] <= t[1])


def vector(vs):
    return "[" + " ".join(map(str, vs)) + "]"


def sinusoid(b):
    # A bounded, ordinary MATLAB spelling. No evaluation of arbitrary text.
    s = b.get("Table", "").strip()
    if not s.startswith("sin"):
        return b
    m = re.fullmatch(r"sin *\( *2 *\* *pi *\* *\( *0 *: *([0-9]{1,4}) *\) */ *([0-9]{1,4}) *\)", s)
    accept(m and int(m[1])+1 == int(m[2]) and 2 <= int(m[2]) <= MAX_CELLS)
    n = int(m[2])
    t = D.dtype(b, "TableDataTypeStr", D.SAME, None)
    accept(t and t not in D.FLOATS and supported(t))
    # Restrict to fixed storage well clear of every half-code. The final
    # IEEE bit of a transcendental is not inferred from the decimal draw.
    import fxnum
    values = []
    for j in range(n):
        x = 2*math.pi*j/n
        v = fxnum.correctly_rounded("sin", [x])
        accept(abs((v * 2**t[2]) % 1 - .5) > math.ldexp(1., t[2]-44))
        values.append(v)
    return dict(b, Table=vector(values))


def store(x, t, path, notes):
    if t in D.FLOATS:
        y = D.fp.to_single(x) if t == "single" else x
        accept(math.isfinite(y))
        if x != y:
            notes[path] = dict(written=G._fmt_num(x), used=G._fmt_num(y), type=t,
                               why="rounded to the type's precision")
        return y
    s, w, f = t
    raw = x * (1 << f)
    accept(-(s << (w-1)) <= raw <= (1 << (w-s))-1)
    if raw.is_integer():
        return int(raw)
    G._param_note(x, t, path, notes)
    return G.fc._round_quot(*raw.as_integer_ratio(), "Nearest")


def cells(vs, shape, t, name, notes):
    accept(2 <= math.prod(shape) == len(vs) <= MAX_CELLS and supported(t))
    result = []
    for j, v in enumerate(vs):
        ix = []
        for n in shape:
            ix.append(str(j % n + 1))
            j //= n
        result.append(store(v, t, f"design.blocks.{name}.Table[{','.join(ix)}]", notes))
    return result


def fixed_places(b, inputs, table, output):
    ft = D.dtype(b, "FractionDataTypeStr", D.RULE, None)
    last = b["UseLastTableValue"] == "on"
    if ft:
        accept(table[0] and ft in ((0,8,7), (0,16,15), (0,32,31)))
        return ft[2]
    if not table[0]:
        return fixed.speed_plan(inputs, inputs, table, table, False, last)[1]
    span = table[1] + output[2] - table[2]
    if all(not s and w <= 16 for s,w,f in inputs):
        span = max(span, raised_floor(max(w for s,w,f in inputs), output[1], output[2]-table[2]))
    return min(31+last, max(span, 0))


def locate(b, key, raw, count, source, places, name, notes, separate=False):
    """One search per axis. Keep exact integer gaps, including non-powers of two."""
    t = source.t
    z, h = raw
    prefix = f"design.blocks.{name}." + key
    method = b["IndexSearchMethod"]
    even = method == "Evenly spaced points"
    accept(even == (h is not None) and 2 <= count <= MAX_CELLS)
    if even:
        start = store(z[0], t, prefix+"FirstPoint", notes)
        if t in D.FLOATS:
            r = D.fp.to_single if t == "single" else float
            if t == "single" and h > 0 and r(h) != h:
                block = "PreLookup" if separate else "LookupNd"
                D.check(False, prefix+"Spacing", "Write a spacing exactly representable as single",
                        "Simulink:blocks:"+block+"BreakpointsSpacingDoesNotFitInDerivedDatatype")
            h = store(h, t, prefix+"Spacing", notes)
            accept(h > 0 and math.isfinite(r(1/h)))
            accept(start != 0 or math.copysign(1.,start) > 0)
            z = [start] + [r(start+r(i*h)) for i in range(1,count)]
        else:
            step = Fraction(h) * (1 << t[2])
            accept(step.denominator == 1 and 0 < step < 1 << t[1])
            z = [start+i*int(step) for i in range(count)]
            accept(z[-1] < 1 << (t[1]-t[0]))
    else:
        k = prefix + ("Data" if separate else "")
        z = [store(v,t,f"{k}[{i}]",notes) for i,v in enumerate(z,1)]
    accept(len(z) == count and all(x < y and math.isfinite(y-x) for x,y in zip(z,z[1:])))
    xs = chain.from_iterable(source.lanes)
    flat = b["InterpMethod"] == "Flat"
    if t in D.FLOATS:
        r = D.fp.to_single if t == "single" else float
        accept(all(math.isfinite(r(y-x)) for x,y in zip(z,z[1:])))
        params = dict(b, InterpMethod="Flat" if flat else D.POINT)
        return [(i, 0. if f is None else f) for i,f in
                (floating.search(params,(z,h),x,r,False) for x in xs)]
    last = b["UseLastTableValue"] == "on"
    rm = b["RndMeth"]
    unit = 1 << places
    result = []
    for x in xs:
        if x >= z[-1] and (last or flat):
            result.append((count-1,0))
            continue
        i = max(0,min(count-2,bisect_right(z,x)-1))
        gap = z[i+1]-z[i]
        offset = min(gap,max(0,x-z[i]))
        q = quotient(offset*unit, gap, rm)
        if last and (separate and places==32 or not separate and places in (8,16,32)):
            q = min(q,unit-1)
        result.append((i, RoundedUp(q) if q == unit and offset < gap else q))
    return result


class RoundedUp(int):
    """a fraction of one that the input has not reached: it was rounded up. With Flat a lookup block stays at the value before all the same (recorded, N2ONE); a separate interpolator does not"""


def prelookup(name, b, src, notes):
    fields(b, "BreakpointsData BreakpointsFirstPoint BreakpointsSpacing BreakpointsNumPoints "
           "BreakpointsSpecification IndexSearchMethod BeginIndexSearchUsingPreviousIndexResult "
           "FractionDataTypeStr IndexDataTypeStr RndMeth UseLastBreakpoint",
           ExtrapMethod="Clip", BreakpointDataTypeStr="Inherit: Same as input",
           OutputSelection="Index and fraction", BreakpointsDataSource="Dialog",
           DiagnosticForOutOfRangeInput="None", RemoveProtectionInput="off", LockScale="off")
    accept(b.get("ExtrapMethod") == "Clip")
    p = dict(G.DEFAULTS["Prelookup"], FractionDataTypeStr=D.RULE)   # (left out it is the library's value, the internal rule: 32 bits with UseLastBreakpoint)
    p.update(b)
    D.expect(p,"UseLastBreakpoint","on","off")
    D.expect(p,"BeginIndexSearchUsingPreviousIndexResult","on","off")
    D.expect(p,"IndexSearchMethod","Linear search","Binary search","Evenly spaced points")
    D.expect(p,"BreakpointsSpecification","Even spacing","Explicit values")
    D.expect(p,"RndMeth","Nearest","Floor")
    D.expect(p,"IndexDataTypeStr","uint32")
    it = D.dtype(p,"IndexDataTypeStr","",None)
    ft = D.dtype(p,"FractionDataTypeStr",D.RULE,(0,32,31+int(p["UseLastBreakpoint"]=="on")))
    if src.t in D.FLOATS:
        accept(ft == src.t)
        places = 0
    else:
        accept(ft in ((0,8,7),(0,16,15),(0,32,31)) or
               ft==(0,32,32) and p["FractionDataTypeStr"]==D.RULE)
        places = ft[2]
    if p["BreakpointsSpecification"] == "Even spacing":
        accept("BreakpointsData" not in b)
        first, = D.numbers(p,"BreakpointsFirstPoint")
        gap, = D.numbers(p,"BreakpointsSpacing")
        count = int(p["BreakpointsNumPoints"])
        accept(str(count) == p["BreakpointsNumPoints"])
        raw = ([first],gap)
    else:
        accept(not b.keys() & {"BreakpointsFirstPoint","BreakpointsSpacing","BreakpointsNumPoints"})
        values = D.numbers(p,"BreakpointsData")
        raw, count = (values,None), len(values)
    accept(count-1 < 1 << it[1])
    last = p["UseLastBreakpoint"]
    p.update(InterpMethod=D.POINT,UseLastTableValue=last)
    pos = locate(p,"Breakpoints",raw,count,src,places,name,notes,True)
    return pos, count, last, it, ft, p["IndexSearchMethod"]


def blend(b, t, words, shape, positions, places, storage):
    flat = b["InterpMethod"] == "Flat"
    if t in D.FLOATS:
        r = D.fp.to_single if t == "single" else float
        if b["InterpMethod"] == "Linear Lagrange":
            def step(a,c,f):
                return r(r(r(1.-f)*a) + r(f*c))
        else:
            def step(a,c,f):
                return r(a + r(f*r(c-a)))
        unit = 1.
    else:
        unit = 1 << places
        rm = "Floor" if b["RndMeth"] == "Simplest" else b["RndMeth"]
        def step(a,c,f):
            delta = c-a
            # With a 32-bit fraction the separate interpolator uses a
            # signed contribution on both passes for 8/16-bit tables.
            signed_step = b.get("type") in INTERP and places >= 31 and t[1] < 32
            if (not t[0] or t[1]==32) and delta < 0 and not signed_step:
                return a - quotient((-delta)*f, unit, rm)
            return a + G.fc._round_quot(delta*f,unit,rm)
    nr = shape[0]
    out = []
    saturating = b.get("SaturateOnIntegerOverflow")=="on"
    for pos in zip(*positions):
        (i,f) = pos[0]
        j,g = pos[1] if len(shape)==2 else (0,0)
        if saturating:
            # The exact difference remains in table counts until multiplication.
            # Equal signed grids keep a wide product until the sum. On the
            # narrower work grid the rounded product has its own rails.
            a = words[i]
            y = cast(a,storage[2],t,rm,True)
            if i < nr-1:
                prod = (words[i+1]-a)*f
                if t==storage:
                    inc = G.fc._round_quot(prod,unit,rm)
                else:
                    inc = cast(prod,storage[2]+places,t,rm,True)
                y = cast(y+inc,t[2],t,rm,True)
        elif flat:
            # A separate interpolator sees the stored fraction only: one is one, rounded up or reached.
            # Where its index may reach the last point, it takes the entry of the index whatever the fraction.
            seen = b.get("type") in INTERP
            stays = seen and b.get("ValidIndexMayReachLast", "off") == "on"
            i += int(i == nr-2 and f == unit and not stays and (seen or not isinstance(f, RoundedUp)))
            j += int(len(shape)==2 and j == shape[1]-2 and g == unit and not stays and (seen or not isinstance(g, RoundedUp)))
            y = words[j*nr+i]
        else:
            def column(k):
                ix = k*nr+i
                return words[ix] if i==nr-1 else step(words[ix],words[ix+1],f)
            y = column(j)
            if len(shape)==2 and j < shape[1]-1:
                y = step(y,column(j+1),g)
        accept(math.isfinite(y))
        out.append(y)
    return out


def table(name, b, sources, incoming, pre, notes, engine):
    b = sinusoid(b)
    k = b["type"]
    w = sources[0].width
    accept(all(x.width == w for x in sources))
    ts = [x.t for x in sources]
    if k == DIRECT:
        fields(b,"Table NumberOfTableDimensions TableDataTypeStr DiagnosticForOutOfRangeInput",
               InputsSelectThisObjectFromTable="Element",RemoveProtectionInput="off")
        accept(b.get("DiagnosticForOutOfRangeInput","Warning") in ("Warning","None"))
        accept(all(t not in D.FLOATS and t[2]==0 for t in ts))
        accept(b.get("NumberOfTableDimensions","2")==str(len(ts)) and len(ts)<=3)
        spec = "Inherit: Inherit from 'Table data'"
        t = D.dtype(dict({"TableDataTypeStr":spec},**b),"TableDataTypeStr",spec,"double")
        accept(len(ts)!=3 or ":" not in b["Table"])
        shape, vs = FS.dlut_table(b["Table"],len(ts))
        admit("D",t)
        words = cells(vs,shape,t,name,notes)
        def direct(args):
            ix = 0
            for x,n in reversed(list(zip(args,shape))):
                ix = ix*n + min(n-1,max(0,x))
            return words[ix]
        ys = [direct(xs) for xs in zip(*(chain.from_iterable(p.lanes) for p in sources))]
    elif k in INTERP:
        fields(b,"NumberOfTableDimensions Table TableDataTypeStr OutDataTypeStr InterpMethod "
               "ValidIndexMayReachLast RndMeth", IntermediateResultsDataTypeStr=D.SAME,
               InternalRulePriority="Speed",SaturateOnIntegerOverflow="off",ExtrapMethod="Clip",
               TableSource="Dialog",RequireIndexFractionAsBus="off",RemoveProtectionIndex="off",
               NumSelectionDims="0",DiagnosticForOutOfRangeInput="None")
        accept(b.get("ExtrapMethod")=="Clip" and b.get("IntermediateResultsDataTypeStr")==D.SAME)
        accept(len(ts) in (2,4) and b.get("NumberOfTableDimensions","2")==str(len(ts)//2))
        t = D.dtype(b,"OutDataTypeStr","",None)
        accept(D.dtype(dict({"TableDataTypeStr":D.SAME},**b),"TableDataTypeStr",D.SAME,t)==t)
        shape,vs = FS.dlut_table(b["Table"],len(ts)//2)
        positions = []
        for d,n in enumerate(shape):
            (src,one),(other,two) = incoming[2*d:2*d+2]
            accept(src==other and (one,two)==(1,2))
            pos,count,last,it,ft,method = pre[src]
            if d:
                accept(method==search)
            search = method
            accept(n==count and b.get("ValidIndexMayReachLast","off")==last and ft==ts[1])
            positions.append(pos)
        accept(supported(t) and (ft==t if t in D.FLOATS else ft not in D.FLOATS))
        admit("P"+str(len(shape)), t, search, b["InterpMethod"], b["ExtrapMethod"], last)
        places = 0 if t in D.FLOATS else ft[2]
        words = cells(vs,shape,t,name,notes)
        tt = t
    else:
        # Validate the full dialog, including inactive controls, before using
        # the two-weight form in the matching floating path.
        lagrange = b.get("InterpMethod")=="Linear Lagrange"
        b,t,tt,grids,mat,raw = D.dialog(dict(b,InterpMethod=D.POINT) if lagrange else b,ts)
        accept(supported(t) and supported(tt) and grids==ts and len(set(ts))==1)
        if b["SaturateOnIntegerOverflow"]=="on":
            accept(len(ts)==1 and b["InterpMethod"]==D.POINT and not lagrange and ts[0]==(1,16,8))
            accept(t in ((1,8,6),(1,16,14)) and tt in (t,(1,16,12)))
        else:
            accept(t==tt)
        accept(b["IntermediateResultsDataTypeStr"]==D.SAME and b["InternalRulePriority"]=="Speed")
        accept((ts[0]==t if t in D.FLOATS else ts[0] not in D.FLOATS))
        accept(b["ExtrapMethod"]=="Clip" or t in D.FLOATS and b["InterpMethod"]==D.POINT)
        if lagrange:
            accept(t in D.FLOATS)
            b["InterpMethod"]="Linear Lagrange"
        if t in D.FLOATS:
            accept(b["FractionDataTypeStr"]==D.RULE and b["RndMeth"]=="Simplest")
        places = 0 if t in D.FLOATS else fixed_places(b,ts,tt,t)
        shape = [len(mat),len(mat[0])][:len(ts)]
        words = cells(list(chain.from_iterable(zip(*mat))),shape,tt,name,notes)
        positions = [locate(b,f"BreakpointsForDimension{i}",r,n,p,places,name,notes)
                     for i,(r,n,p) in enumerate(zip(raw,shape,sources),1)]
        admit("L"+str(len(shape)), t, b["IndexSearchMethod"], b["InterpMethod"],
              b["ExtrapMethod"], b["UseLastTableValue"])
    if k != DIRECT:
        D.expect(b,"InterpMethod",D.POINT,"Flat","Linear Lagrange")
        if k in INTERP:
            accept(b["InterpMethod"]!="Linear Lagrange")
        D.expect(b,"RndMeth","Floor","Nearest","Simplest","Convergent")
        if b["RndMeth"]=="Convergent":
            accept(k not in INTERP and len(ts)==1 and t not in D.FLOATS and t[0]
                   and b["InterpMethod"]==D.POINT)
        ys = blend(b,t,words,shape,positions,places,tt)
    used = False
    if engine!="python" and k not in INTERP and os.path.isfile(G.CORE):
        from fxtables_native import native
        result = native(k,b,sources,t,words,shape,ys)
        if result is not None:
            ys,used = result,True
    return t,ys,used


def delays(b):
    fields(b, "", InitialCondition="0", InputProcessing=L.SAMPLE)


def run(q, limit, package=False):
    accept(q.keys() <= {"design","hw","inputs","engine","outputs","detail","nsteps","stop_time",
                         "diagnostics","cost"})
    engine = q.get("engine","auto")
    accept(engine in ("auto","python","c") and q.get("detail","full") in ("full","summary"))
    accept(q.get("diagnostics",False) is False and q.get("cost",False) is False)
    hw = q.get("hw",{})
    accept(isinstance(hw,dict) and hw.keys() <= {"ProdHWDeviceType","FixedStep","ParameterOverflowMsg"}
           and hw.get("ProdHWDeviceType",L.HOST)==L.HOST and hw.get("ParameterOverflowMsg","error")=="error")
    d = q["design"]
    accept(set(d)=={"blocks","lines"} and isinstance(d["lines"],list))
    blocks = d["blocks"]
    accept(isinstance(blocks,dict) and 1<=len(blocks)<=G.MAX_BLOCKS)
    kinds = {v["type"] for v in blocks.values()}
    accept(kinds.intersection(TABLES) and kinds <= L.STRUCTURAL | set(TABLES) | set(PHASE))
    L.V.check_ports(d)
    outputs = G.ordered_ports(blocks,"Outport")
    accept(outputs)
    clocks = {fxclock.number(hw["FixedStep"])} if "FixedStep" in hw else set()
    params = {}
    wires = {}
    for name,block in blocks.items():
        accept(re.fullmatch("[A-Za-z][A-Za-z0-9_]*",name) and isinstance(block,dict))
        accept(all(isinstance(v,str) for v in block.values()))
        b = params[name] = dict(block)
        clock = "tsamp" if b["type"]=="CounterFreeRunning" else "SampleTime"
        t = fxclock.number(b.pop(clock,"-1"))
        if t!=-1:
            clocks.add(t)
        else:
            accept(b["type"]!="CounterFreeRunning")
            if b["type"]=="Inport" and "SampleTime" not in block:
                clocks.add(1.)
        wires[name] = {}
    accept(len(clocks)<=1)
    period = next(iter(clocks),1.)
    # The ten FX97 periods and the previously measured unit period. Resolve
    # equivalent decimal, exponent and arithmetic spellings before testing.
    accept(period in CLOCKS)
    for edge in d["lines"]:
        accept(edge.keys() <= {"src","dst","dport","sport"})
        a,y = edge["src"],edge["dst"]
        i,j = edge.get("sport",1),edge.get("dport",1)
        accept(type(i) is int and type(j) is int and 1<=j<=4 and j not in wires[y])
        accept(a not in outputs and (i==1 or i==2 and blocks[a]["type"] in PRE))
        wires[y][j] = a,i
    incoming = {n:[r[i+1] for i in range(len(r))] for n,r in wires.items()}
    # Only the observed positions. Every Prelookup must feed a paired
    # interpolator. Root inputs, unit delays and counters can supply axes.
    paired = set()
    for name,links in incoming.items():
        target = params[name]["type"]
        if target in INTERP:
            paired.update(a for a,_ in links)
        for a,_ in links:
            source = params[a]["type"]
            if target in INTERP:
                accept(source in PRE)
            elif target in TABLES:
                accept(source in ("Inport","UnitDelay","CounterFreeRunning"))
            elif target=="UnitDelay":
                accept(source in ("Inport","Sum"))
    accept(paired == {name for name,b in params.items() if b["type"] in PRE})
    accept(any(params[a]["type"] in TABLES and params[a]["type"] not in PRE
               for name in outputs for a,_ in incoming[name]))
    inputs = q.get("inputs",{})
    accept(isinstance(inputs,dict))
    signals, notes, pre, ports = {}, {}, {}, {}
    consumed = set()
    length = None
    for name in G.ordered_ports(blocks,"Inport"):
        b = params[name]
        fields(b,"Port PortDimensions OutDataTypeStr")
        accept(not incoming[name])
        width = 1 if name in inputs else sum(k.startswith(name+"[") for k in inputs)
        accept(1<=width<=4)
        keys = L.names(name,width)
        consumed.update(keys)
        lanes = []
        signals_type = None
        for key in keys:
            t,xs = D.source(inputs[key],key)
            accept(supported(t) and (not lanes or t==signals_type))
            if t in D.FLOATS:
                accept(all(math.isfinite(v) for v in xs))
            signals_type = t
            if length is None:
                length = len(xs)
            accept(len(xs)==length)
            lanes.append(xs)
        signals[name,1] = L.Port(t,lanes)
    accept(consumed==inputs.keys())
    n = horizon(q,length,period)
    work = n*sum(4 if b["type"] not in PRE else 8 for b in params.values())
    accept(work <= limit)
    for tag,p in signals.items():
        signals[tag] = L.Port(p.t,[row[:n] for row in p.lanes])

    # Resolve only the explicit x + z^-1 feedback pair. A Sum with another
    # topology or another accumulator type cannot enter as a phase source.
    for name,b in params.items():
        if b["type"]!="Sum":
            continue
        x,(state,sp) = incoming[name]
        p = signals[x]
        accept(p.t not in D.FLOATS and sp==1 and params[state]["type"]=="UnitDelay"
               and incoming[state]==[(name,1)])
        delays(params[state])
        fields(b,"",Inputs="++",InputSameDT="on",AccumDataTypeStr=D.text(p.t),
               OutDataTypeStr=D.text(p.t),RndMeth="Floor",SaturateOnIntegerOverflow="off")
        accept({"Inputs","AccumDataTypeStr","OutDataTypeStr"} <= b.keys())
        def accumulate(xs):
            y = 0
            for value in xs:
                y = G.fc._overflow(y+value,p.t[0],p.t[1],"Wrap")
                yield y
        signals[name,1] = L.Port(p.t,[list(accumulate(row)) for row in p.lanes])

    order = TopologicalSorter({k:[] if (k,1) in signals else [x for x,_ in r]
                               for k,r in incoming.items()}).static_order()
    native = attempts = 0
    def unpack(t,words):
        return L.Port(t,[words[j:j+n] for j in range(0,len(words),n)])
    for name in order:
        b = params[name]
        k = b["type"]
        if (name,1) in signals:
            continue
        ins = [signals[edge] for edge in incoming[name]]
        if k=="CounterFreeRunning":
            from fxchannels import timer
            fields(b,"NumBits")
            accept(not ins and b["NumBits"] in ("8","16","32"))
            port = timer(b,n)
        elif k=="UnitDelay":
            delays(b)
            x, = ins
            start = 0. if x.t in D.FLOATS else 0
            port = L.Port(x.t,[[start]+xs[:-1] for xs in x.lanes])
        elif k=="Outport":
            fields(b,"Port PortDimensions OutDataTypeStr")
            port, = ins
        elif k in PRE:
            x, = ins
            pre[name] = prelookup(name,b,x,notes)
            pos,_,_,it,ft,_ = pre[name]
            port = unpack(it,[i for i,f in pos])
            signals[name,2] = unpack(ft,[f for i,f in pos])
            ports[name] = {"2":D.text(ft)}
        else:
            t,ys,used = table(name,b,ins,incoming[name],pre,notes,engine)
            port = unpack(t,ys)
            native += used
            attempts += 1
        signals[name,1] = port
    accept(engine!="c" or not pre and 0<native==attempts)

    logged = {}
    for name,b in params.items():
        p = signals[name,1]
        if b["type"] in L.STRUCTURAL:
            accept(b.get("OutDataTypeStr","Inherit: auto") in ("Inherit: auto",D.text(p.t)))
            accept(b.get("PortDimensions","-1") in (str(p.width),"-1"))
        for key,xs in zip(L.names(name,p.width),p.lanes):
            logged[key] = p.t,xs
    out = [key for name in outputs for key in L.names(name,signals[name,1].width)]
    want = q.get("outputs","outports")
    want = out if want=="outports" else list(logged) if want=="all" else want
    accept(isinstance(want,list) and want and all(k in logged for k in want))
    import fxtable_export
    prepared = fxtable_export.describe(params,incoming,signals,period,n,package)
    if package:
        return prepared
    stamps = fxclock.stamps(period,n)
    result = dict(status="ok",compiled_types={k:D.text(t) for k,(t,_) in logged.items()},
                  compiled_port_types=ports,hw={"ProdHWDeviceType":L.HOST},hw_default="ProdHWDeviceType" not in hw,
                  metrics=dict(nsteps=n,nblocks=len(params),engine="c" if native else "python"),
                  outputs={k:dict(D.pack(*logged[k]),t=stamps) for k in want},
                  export=(dict(possible=True,format="script",
                               next_step="Run fxexport with mode=script, a model name and a fresh output directory")
                          if prepared else dict(possible=False,code="UNSUPPORTED",where="design",
                                                 message="Outside the checked table script limits.")))
    result["parameter_quantization"] = notes
    return result


def retry(q, limit):
    try:
        return run(q,limit)
    except G.GraphError as error:
        if error.code=="SIMULINK_ERROR" and getattr(error,"more",{}).get("error_id","").endswith(
                "BreakpointsSpacingDoesNotFitInDerivedDatatype"):
            raise
        return None
    except (FS.FloatError,ArithmeticError,ValueError,TypeError,LookupError,AttributeError):
        # Keep the reason from the established routes.
        return None
