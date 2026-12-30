"""Measured sample-domain stages on the fxrates clock. No integration by time."""
import math
import re

import blockspec
import fxgraph_lib as G
import fxiir
import fxrates as R
from fxrates import require, number
from fxstate_defaults import SOS, IIT
from fxstate import Arithmetic
import fxfloat as F
from fxstate_filters import Section

SAT, SWITCH, COUNT, REL, BQ = "Saturation", "Switch", "CounterLimited", "RelationalOperator", "BiquadFilter"
ARITY = {COUNT: 0, SWITCH: 3, REL: 2}
FIELDS = {
    SAT: "LowerLimit UpperLimit RndMeth OutDataTypeStr",
    SWITCH: "Criteria Threshold OutDataTypeStr RndMeth SaturateOnIntegerOverflow InputSameDT AllowDiffInputSizes",
    COUNT: "tsamp uplimit",
    REL: "Operator OutDataTypeStr RndMeth",
    BQ: " ".join(SOS),
}
KINDS = set(FIELDS) | {R.FIR}


def candidate(q):
    return any(b["type"] in KINDS or b["type"] == "DiscreteIntegrator"
               for b in q["design"]["blocks"].values())


def params(b, loc):
    k = b["type"]
    require(k != "DiscreteIntegrator", loc,
            "Time-scaled integration is unmeasured for this multirate composition")
    if k not in FIELDS:
        return R.params(b, loc)
    for key, value in b.items():
        require(key == "type" or key in FIELDS[k].split() and isinstance(value, str),
                loc+"."+key, "Use a supported dialog field with a text value")
    defaults = SOS if k == BQ else blockspec.DEFAULTS[k]
    return {**defaults, **blockspec.JSON_LIBRARY_DEFAULTS.get(k, {}), **b}


def check_rates(rates, periods, src):
    # Compose adjacent measured transfers, including 10 -> 100 -> 1000 Hz.
    base = rates[0]
    require((base in R.STEPS or base*2 in R.STEPS) and len(rates) <= 3 and rates[-1] <= base*100
            and all(b % a == 0 and b <= 20*a for a,b in zip(rates,rates[1:])), "design",
            "Use up to three nested clocks with adjacent ratios at most 20 and total ratio at most 100")
    for n,pins in src.items():
        for a in pins:
            x,y = sorted([periods[n],periods[a]])
            require(y <= 20*x, "design.blocks."+n, "Use a rate change of at most 20 on each edge")


def check_inputs(p, pins, periods, types, loc):
    # Check the cut edges too, once feedback signatures are available.
    if len(pins) > 1:
        require(len({periods[a] for a in pins}) == 1, loc, "Match all input clocks")
        require(types[pins[0]] == types[pins[-1]], loc, "Match the two data types")
        if p["type"] == SWITCH:
            require(types[pins[1]] == G.BOOL, loc, "Use a Boolean switch control")


def coefficients(text, loc):
    require(len(text) <= 300 and text.startswith("[") and text.endswith("]"), loc,
            "Use a bracketed coefficient row")
    words = re.split(r"\s*,\s*|\s+", text[1:-1].strip())
    require(all("/" not in w for w in words), loc, "Use literal decimal coefficients")
    return [number(w,loc) for w in words]


def exact(v, t, loc):
    x = R.cast(float(v),t,loc)
    require(x == v,loc,"Use an exactly representable value")
    return x


def mean(p, t, loc):
    require(all(p.get(k,v) == v for k,v in R.FIR_SETTINGS.items())
            and p["RndMeth"] == "Floor" and p["SaturateOnIntegerOverflow"] == "off"
            and number(p["InitialStates"],loc) == 0 and p.get("OutMin","[]") == p.get("OutMax","[]") == "[]"
            and p.get("LockScale","off") == "off",loc,"Use a direct FIR with library arithmetic and zero IC")
    c = coefficients(p["Coefficients"],loc+".Coefficients")
    count = len(c)
    require(count in (2,4) and all(v*count == 1 for v in c),loc,"Use a two- or four-sample moving average")
    if t in R.FLOAT:
        ops = Arithmetic(F.to_single if t == "single" else float)
        taps = [float(v) for v in c]
        def value(xs):
            return ops.dot(taps,xs)
    else:
        require(t[0] and 8 <= t[1] <= 16 and t[2] < t[1],loc,"Use signed 8–16 bit samples with a sign bit")
        # Direct-form fxcore arithmetic. Products keep their own precision.
        # The native accumulator can wrap before the final output cast.
        fc = G.fc
        ct,pt,at,_,ot = fc._dfir_types(p,t,[float(v) for v in c],[8,16,32])
        fm = fc._blk_fm(p)
        code = fc._quant_param(float(c[0]),*ct)
        unit = 1 << t[2]
        def value(xs):
            total = 0
            for x in xs:
                prod = fc._cast(int(x*unit)*code,t[2]+ct[2],*pt,fm)
                term = fc._cast(prod,pt[2],*at,fm)
                total = fc._overflow(total+term,at[0],at[1],fm["om"])
            return fc._cast(total,at[2],*ot,fm)/unit

    def tick(x, old):
        taps = [x] + (old if old is not None else [0.]*(count-1))
        return value(taps), taps[:-1]
    return tick


def biquad(p, t, loc):
    variable = {"BiQuadCoeffs","InputProcessing","ScaleValues"}
    require(all(p[k] == v for k,v in SOS.items() if k not in variable)
            and p["InputProcessing"] == R.SAMPLE,loc,
            "Use a sample-based transposed direct II section with zero IC and library arithmetic")
    scale = p["ScaleValues"].strip()
    require(scale == "1" or coefficients(scale,loc+".ScaleValues") == [1,1],loc,"Use unit scales")
    row = coefficients(p["BiQuadCoeffs"],loc+".BiQuadCoeffs")
    require(len(row) == 6 and row[3] == 1,loc,"Use one six-column SOS row with a0 = 1")
    if t in R.FLOAT:
        ops = Arithmetic(F.to_single if t == "single" else float)
        c = [exact(v,t,loc) for v in row]
        def tick(x, old):
            section = Section(ops,IIT,c[:3],c[3:],old or [0.,0.],[])
            y = section.tick(x)
            return y,section.s
    else:
        require(t[0] and 8 <= t[1] <= 32 and t[2] < t[1] and
                all(abs(v) <= 1.9 for v in row),loc,"Use a signed 8–32 bit input and in-range coefficients")
        # fxiir.bq_rewrite, direct II transposed, one section, no output conversion.
        # Round the feedback products before subtracting. Keep integer products exact.
        def bank(values):
            fl = fxiir.bq_coef_fl(values,t[1])
            require(0 <= fl <= 63 and all(fxiir._quant(v,(1,t[1],fl)) == v for v in values),
                    loc,"Use coefficients exactly represented at the input word length")
            return [(int(v*2**fl),fl) for v in values]
        b0,b1,b2 = bank(row[:3])
        a1,a2 = bank(row[4:])
        unit = 1 << t[2]
        def wrap(x):
            return G.fc._overflow(x,t[0],t[1],"Wrap")
        def mul(pair,x):
            return wrap((pair[0]*x) >> pair[1])
        def tick(x, old):
            x = int(x*unit)
            s1,s2 = old or (0,0)
            y = wrap(mul(b0,x)+s1)
            return y/unit,(wrap(mul(b1,x)+s2-mul(a1,y)),wrap(mul(b2,x)-mul(a2,y)))
    return tick


def compile_stage(p, pins, periods, types, width, loc):
    k = p["type"]
    if k == COUNT:
        h = number(p.get("tsamp","-1"),loc+".tsamp")
        top = number(p["uplimit"],loc+".uplimit")
        require(width == 1 and top.denominator == 1 and 1 <= top <= 255,loc,
                "Use a scalar Counter Limited with upper limit 1 through 255")
        p["_stage"] = lambda j,rows,old: ((j % (int(top)+1),),None)
        return h,(0,8,0)

    h,t = periods[pins[0]],types[pins[0]]
    require(t != G.BOOL,loc,"Use numeric data inputs")
    if k == REL:
        op = p["Operator"]
        require(op in G.fc._RELOPS and p.get("OutDataTypeStr","boolean") == "boolean"
                and p.get("RndMeth","Nearest") in ("Floor","Nearest"),loc,
                "Use a Boolean comparison on matching numeric inputs")
        def apply(j,rows,old):
            return tuple(int(G.fc._RELOPS[op](x,y)) for x,y in zip(*rows)),None
        p["_stage"] = apply
        return h,G.BOOL
    if k in (SAT,SWITCH):
        out = p.get("OutDataTypeStr",R.RULE)
        require((out == R.RULE or k == SAT and out == "Inherit: Same as input"
                 or R.dtype(out,loc) == t) and p["RndMeth"] == "Floor",
                loc,"Use the input type and Floor")
    if k == SWITCH:
        require(p["Criteria"] == "u2 ~= 0" and number(p["Threshold"],loc) == 0
                and p.get("AllowDiffInputSizes","off") == "off" and p.get("InputSameDT","off") in ("off","on")
                and p["SaturateOnIntegerOverflow"] in ("off","on"),loc,"Use a Boolean u2 ~= 0 switch")
        def apply(j,rows,old):
            return tuple(x if test else y for x,test,y in zip(*rows)),None
    elif k == SAT:
        lo,hi = [exact(number(p[key],loc+"."+key),t,loc+"."+key) for key in ("LowerLimit","UpperLimit")]
        require(lo < hi,loc,"Use ordered saturation limits")
        def apply(j,rows,old):
            return tuple(hi if x >= hi else lo if x <= lo else x for x in rows[0]),None   # (as on the other roads: a zero at a zero limit takes the limit's sign, 30 December 2026)
    else:
        if k == R.FIR:
            require(number(p.get("SampleTime","-1"),loc) in (-1,h),loc,"Match the input clock")
            tick = mean(p,t,loc)
        else:
            tick = biquad(p,t,loc)
        def apply(j,rows,old):
            results = [tick(x,s) for x,s in zip(rows[0],old or [None]*width)]
            out,state = zip(*results)
            require(all(math.isfinite(v) for v in out),loc,"Use finite filter outputs")
            return out,state
    p["_stage"] = apply
    return h,t
