"""One scalar or sample-based discrete integrator on a fresh synchronous graph."""
import math
import sys
from fractions import Fraction

from fxdtiwide import TRIGGER
from fxsteps import STATE, G, data_grid, fields, grid, number, require
from fxperiod_gain import coefficients, scaled_type, weight
from fxperiod_state import ARITH, METHODS, arithmetic, in_range
from fxperiod_transfer import row

INHERIT = "Inherit: Inherit via internal rule"
OPTIONS = ARITH | {"SampleTime","InitialCondition","InitialConditionSetting","InitialConditionSource",
                   "ExternalReset","gainval","IntegratorMethod","OutDataTypeStr","LimitOutput",
                   "LowerSaturationLimit","UpperSaturationLimit"}
DEFAULTS = dict(STATE, OutMin="[]", OutMax="[]", LockScale="off", IgnoreLimit="off",
                ShowStatePort="off", ShowSaturationPort="off")
fc = G.fc


def read_lanes(q, g, read_inputs):
    # A vector has exactly one homogeneous data port and no control ports.
    from types import SimpleNamespace
    require(len(g.blocks) == 3 and len(g.inports) == 1)
    x, = g.inports
    names = [x+"["+str(i+1)+"]" for i in range(len(q["inputs"]))]
    require(2 <= len(names) <= 5)
    types,xs,count = read_inputs(q,SimpleNamespace(inports=names,multirate=False))
    t = data_grid(types[names[0]])
    require(all(types[k] == t for k in names))
    g.lanes = len(names)
    g.rows = [xs[k] for k in names]
    return {x:t},{x:g.rows[0]},count


def standalone(g, n):
    source = g.src(n)
    add = None
    if g.blocks[source]["type"] == "Sum":
        add = g.take(source,"Sum")
        require(g.src(add,2)==n)
        source = g.src(add)
    x = g.take(source,"Inport")
    t = data_grid(g.types[x])
    if add:
        require(g.lanes == 1 and t[0] and t[1] <= 32)
        t = data_grid(grid(g.blocks[add].get("OutDataTypeStr","")))
        require(t[0] and t[1] <= 32)
    return simulate(g,n,x,t,add)


def simulate(g,n,x,t,add_block=None):
    b = g.blocks[n]
    fields(b,OPTIONS,DEFAULTS)
    fm = arithmetic(b)
    prefix,sep,label = b.get("IntegratorMethod",METHODS[0]).partition(": ")
    require(sep and prefix in ("Integration","Accumulation"))
    method = "Integration: "+label
    require(method in METHODS)
    fe,be,tr = (method == m for m in METHODS)
    ts = 1.0 if prefix == "Accumulation" else g.step
    gains = row(b.get("gainval","1"))
    require(len(gains) in (1,g.lanes))
    hs = [k*ts/(2 if tr else 1) for k in gains]
    require(all(math.isfinite(h) and h >= sys.float_info.min for h in hs))
    pin = b.get("OutDataTypeStr",INHERIT)
    inherited = pin == INHERIT
    if inherited:
        require(len(hs)==1 and g.lanes==1)
        scale = math.ldexp(hs[0],-t[2])
        out = scaled_type(g,t,scale)
        factors = [(1,0)]
    else:
        out = data_grid(grid(pin))
        require(t[0] == out[0])
        factors = coefficients([math.ldexp(h,out[2]-t[2]) for h in hs],t,n)
    if len(factors)==1:
        factors *= g.lanes
    mode = b.get("ExternalReset","none")
    require(mode == "none" or mode in TRIGGER)
    rst = g.input(n,2) if mode!="none" else None
    if rst: data_grid(g.types[rst])
    source = b.get("InitialConditionSource","internal")
    setting = b.get("InitialConditionSetting","Auto")
    require(source in ("internal","external") and setting in ("Auto","Output"))
    ext = g.input(n,3 if rst else 2) if source=="external" else None
    if ext:
        require(not inherited and g.types[ext]==out and number(b.get("InitialCondition","0"))==0)
    limited = b.get("LimitOutput","off")
    require(limited in ("on","off"))
    if limited == "on":
        require(not inherited and g.lanes==1 and not ext)
        lo = in_range(g,n,"LowerSaturationLimit",out,"-inf")
        hi = in_range(g,n,"UpperSaturationLimit",out,"inf")
        require(lo<hi)
    else:
        require(b.get("LowerSaturationLimit","-inf").lower()=="-inf" and
                b.get("UpperSaturationLimit","inf").lower()=="inf")
    if add_block:
        require(fe and out[1] <= 32 and not rst and not ext)
        # The nominal binary point of a sloped state is not its scale.
        # Use a written binary type for feedback until the port cast is known.
        require(g.slope is None)
        combine = feedback_sum(g,add_block,x,t,out)
    g.ready(g.blocks)
    if inherited:
        ic = number(b.get("InitialCondition","0"))
        a,v = (ic/scale).as_integer_ratio()
        initial = fc._round_quot(a,v,"Nearest")
        require(-out[0]*(1 << (out[1]-out[0])) <= initial < 1 << (out[1]-out[0]))
        if initial*Fraction(scale) != Fraction(ic):
            g.notes["design.blocks."+n+".InitialCondition"] = dict(
                written=str(ic), used=str(initial*Fraction(scale)), why="rounded to the state grid",
                type=fc.slope_type_name(out[0],out[1],Fraction(scale)))
    else:
        initial = in_range(g,n,"InitialCondition",out)
    if limited=="on": require(lo<=initial<=hi)

    def add(a,h):
        value = fc._overflow(a+h,*out[:2],fm["om"])
        return min(hi,max(lo,value)) if limited=="on" else value

    def lane(samples,factor):
        prev = saved = 0
        ys = []
        for i,code in enumerate(samples):
            r = g.xs[rst][i] if rst else 0
            load = i==0 or (rst and TRIGGER[mode](prev,r))
            prev = r
            if load: saved = g.xs[ext][i] if ext else initial
            if add_block:
                code = combine(code,saved)
            h = weight(code,factor,out,fm,b.get("RndMeth")=="Simplest")
            if not fe and not (load and setting=="Output"):
                saved = add(saved,h)
            ys.append(saved)
            if not be: saved = add(saved,h)
        return ys

    if g.lanes==1:
        return g.finish(n,out,lane(g.xs[x],factors[0]))
    samples = [a[:g.n] for a in g.rows]
    if len(set(hs))>1:   # (a gain for each element, one of them within one code below a power of two: one precision for all, and whether it carries there is not recorded)
        from fxdtiwide import on_the_carry, power_of_two
        for k in gains:
            p = dict(G.DEFAULTS["DiscreteIntegrator"], **dict(b, gainval="%.17g"%k, _DtiT="%.17g"%ts))
            require(power_of_two(Fraction(k*ts)) or not on_the_carry(p,tuple(t)))
    values = [lane(a,factor) for a,factor in zip(samples,factors)]
    return g.finish(n,out,values,vector={x:samples,n:values,g.y:values})


def feedback_sum(g, name, x, t, state):
    """Binary-point feedback only. Cast each port into the accumulator first."""
    b = g.blocks[name]
    fields(b,ARITH | {"Inputs","OutDataTypeStr","AccumDataTypeStr","SampleTime"},
           {"InputSameDT":"off","OutMin":"[]","OutMax":"[]","LockScale":"off"})
    signs = b.get("Inputs","++")
    require(signs in ("+-","++","-+"))
    params = dict(G.DEFAULTS["Sum"],**b)
    fm = arithmetic(params)
    spec = params["AccumDataTypeStr"]
    if spec not in (INHERIT,"Inherit: Same as first input"):
        require(data_grid(grid(spec))[1] <= 32)
    sources = [g.types[x],state]
    words = fc._hw_words({"hw":{}})
    _,acc = fc._sum_types(params,sources,signs,fm,words)
    require(1 <= acc[1] <= 32)
    if spec == INHERIT:
        require(not fc.sum_acc_unobserved(sources,signs,t,fm["om"]=="Saturate",words,fm["rm"]))
    left,right = (1 if s=="+" else -1 for s in signs)
    g.types[name] = t
    errors = g.xs[name] = []

    def combine(sample, previous):
        a = fc._cast(sample,sources[0][2],*acc,fm)
        b = fc._cast(previous,state[2],*acc,fm)
        total = fc._overflow(left*a+right*b,*acc[:2],fm["om"])
        result = fc._cast(total,acc[2],*t,fm)
        errors.append(result)
        return result
    return combine
