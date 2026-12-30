"""Terminal slope/bias conversions and sampled integration in stored codes."""
from fractions import Fraction as F
from math import frexp
import re

from fxsampled import (G, RULE, BOOL, Port, affine, bounds, cast, choice, expand, lift, parameter,
                     require, rounding, unverified, vector, written)
from fxclip import INVALID

CROSS = "Simulink:dialog:ParameterCrossValidationFailure Simulink:dialog:ParameterCrossValidationTripleError"
METHODS = ("Integration: Forward Euler", "Integration: Backward Euler", "Integration: Trapezoidal")


def describe(t):
    if t == "double":
        return t
    if len(t) == 5:
        return f"fixdt({t[0]},{t[1]},{float(t[3])!r},{float(t[4])!r})"
    return G._tstr(t)


def scaled(s,w,slope,bias=0):
    return (s,w,1-frexp(float(slope))[1],slope,bias)


def rounded(x, mode):
    return G.fc._round_quot(*x.as_integer_ratio(), "Floor" if mode=="Simplest" else mode)


def convert(b, ports):
    require(len(ports)==1 and ports[0].width==1 and ports[0].t != BOOL,
            "conversion dimensions", "Wire a single scalar binary-point Inport")
    choice(b.get("ConvertRealWorld","Real World Value (RWV)"), ("Real World Value (RWV)",), "ConvertRealWorld")
    t = ports[0].t
    if affine(b):
        bounds(t,f=61,bottom=-3)
        m = re.fullmatch(r"fixdt\(\s*([01])\s*,\s*(\d+)\s*,([^,]+),([^,]+)\)", b["OutDataTypeStr"])
        require(m, "invalid scale declaration", "Write fixdt(1,16,0.5,0)")
        s,w,sl,off = m.groups()
        scale,bias = F(float(sl)),F(float(off))
        require(scale>0, "nonpositive output slope", "Write fixdt(1,16,0.5,0)",
                "Simulink:Parameters:InvParamSetting Simulink:Parameters:BlkParamUndefined")
        require(2<=int(w)<=64 and 2.**-53<=scale<=8 and -24<=bias<=16,
                "scale, bias or width outside conversion bounds", "Write fixdt(1,16,0.5,0)")
        out = scaled(int(s),int(w),scale,bias)
        source,offset = F(2)**-t[2],0
    else:
        out = written(b.get("OutDataTypeStr"),f=61,bottom=-3)
        source,offset = t[3:]
        scale,bias = F(2)**-out[2],0
    mode,sat = rounding(b)
    ratio = F(float(source/scale))
    translation = (offset-bias)/scale
    s,w = out[:2]
    if not -(s << (w-1)) <= translation <= (1 << (w-s))-1:
        grid = out if affine(b) else t
        unverified("OutDataTypeStr", "Translated bias exceeds the destination code range",
                   f"OutDataTypeStr=fixdt({grid[0]},{grid[1]},{float(grid[3])!r},0) on the forward conversion")
    shift = F(float(translation))
    # A dyadic multiplier may discard only trailing zero bits.
    n = ratio.numerator
    require((n//(n & -n)).bit_length() <= t[1]-t[0], "lossy affine multiplier",
            "Use a power-of-two slope ratio such as 0.5")
    def limit(v):
        return cast(v,out[2],out,mode,sat)
    def step(x):
        prod = x*ratio
        direct = limit(rounded(prod+shift,mode))
        word = rounded(prod,mode)
        if sat and out[1]>=32:
            word = limit(word)
        split = limit(word+rounded(shift,"Nearest"))
        require(direct == split, "bias alignment changes the stored result",
                "Use zero bias or an exact integral offset without intermediate clipping")
        return direct
    return Port(out, [list(map(step,ports[0].lanes[0]))])


def coefficients(t, gains, spec):
    peak = max(gains)
    if spec == RULE:
        require(peak.numerator.bit_count() == peak.denominator.bit_count() == 1,
                "non-binary maximum effective gain", "Use a maximum gain of 1 or write OutDataTypeStr=fixdt(1,16,8)")
        out = (*t[:2],t[2]+peak.denominator.bit_length()-peak.numerator.bit_length())
    else:
        out = written(spec, f=62)
    factors = [g*F(2)**(out[2]-t[2]) for g in gains]
    top = max(factors)
    frac = max(t[1]-t[0], top.denominator.bit_length()-top.numerator.bit_length())
    words = [rounded(g*(1<<frac),"Nearest") for g in factors]
    trailing = min((w & -w).bit_length()-1 for w in words if w)
    # The entire array takes the same path, including exactly dyadic lanes.
    if max(words).bit_length()-trailing > 32:
        return out, list(map(float,factors)), None
    return out, words, frac


def integrate(b, ports, period, *, checked_clock=False):
    require(len(ports)==1, "state or reset port", "Use only the data input and internal InitialCondition")
    setting = choice(b.get("InitialConditionSetting","Auto"), ("Auto","Output"), "InitialConditionSetting")
    return _integrate(b, ports, period, setting, checked_clock=checked_clock)


def _integrate(b, ports, period, setting, *, checked_clock=False):
    """One recurrence for the admitted cases and offline recording predictions."""
    x, = ports
    t, width = x.t, x.width
    single = width == 1
    bounds(t, f=64 if single else 62, bottom=-3 if single else -1)
    require(single or checked_clock or period != .25, "quarter-second vector clock", "Use SampleTime=0.5")
    method = choice(b.get("IntegratorMethod",METHODS[0]), METHODS, "IntegratorMethod")
    mode,sat = rounding(b)
    limited = choice(b.get("LimitOutput","off"), ("off","on"), "LimitOutput")=="on"
    spec = b.get("OutDataTypeStr",RULE)
    g = expand(vector(b.get("gainval","1"),"gainval"), width, "gainval")
    require(min(g)>0, "nonpositive gainval", "Write gainval=1", INVALID if single else None)
    require((.01 if single else 2.**-53)<=min(g) and max(g)<=(5 if single else 16),
            "gainval exceeds tested interval", "Use gainval=1")
    gains = [F(a*period/(2 if method==METHODS[2] else 1)) for a in g]
    if single and spec==RULE:
        scale = F(2)**-t[2]*gains[0]
        out = scaled(*t[:2],scale)
        if scale.numerator.bit_count()==1:
            out = out[:3]
        coef,frac = [1],0
    elif single:
        out = written(spec, w=32, f=12, minimum=8, bottom=4)
        require(out[0], "unsigned written scalar Output grid",
                "Use OutDataTypeStr=fixdt(1,16,9) or inherit the output type")
        scale = F(2)**-out[2]
        factor = gains[0]*F(2)**(out[2]-t[2])
        if factor.numerator.bit_count()==1:
            coef,frac = [factor.numerator],factor.denominator.bit_length()-1
        else:
            params = dict(b, gainval=str(g[0]), _DtiT=str(period))
            n,frac,w = G.fc.dti_word_gain(params,t)
            require(2<=w<=32, "scalar runtime gain outside 2..32 bits",
                    "Use a power-of-two gain or inherit OutDataTypeStr")
            coef = [n]
    else:
        out,coef,frac = coefficients(t,gains,spec)
    local = dict(coef=coef, InitialCondition=vector(b.get("InitialCondition","0"),"InitialCondition"))
    for key in ("LowerSaturationLimit","UpperSaturationLimit"):
        require(limited == (key in b), "limit declarations disagree", "Use LimitOutput=on and write both limits, or omit all three")
        if limited:
            local[key] = vector(b[key],key)
    def lane(args,p):
        def param(key):
            v = p[key]
            if single:
                u = F(v)/scale
                return parameter(float(u) if key=="InitialCondition" else u, (*out[:2],0), key)
            return parameter(v,out,key)
        if limited:
            require(p["LowerSaturationLimit"]<=p["InitialCondition"]<=p["UpperSaturationLimit"],
                    "limits reversed or exclude initial value", "Use lower <= InitialCondition <= upper", CROSS if single else None)
            low,high = param("LowerSaturationLimit"),param("UpperSaturationLimit")
        def update(v):
            u = cast(v,out[2],out,mode,sat)
            return min(high,max(low,u)) if limited else u
        state = update(param("InitialCondition"))
        require((-.5 if single else 0)<=p["InitialCondition"]<=(20 if single else 5),
                "InitialCondition outside sampled interval", "Use InitialCondition=0 within the limits")
        if limited:
            require((-17.5 if single else -10)<=p["LowerSaturationLimit"]<=(2 if single else 0)
                    and 0<p["UpperSaturationLimit"]<=(22.5 if single else 16),
                    "saturation parameters outside sampled range", "Use 0 and 1 if representable, or omit limits")
        values = []
        for i,raw in enumerate(args[0]):
            if frac is None:
                update_word = rounded(raw*p["coef"],"Zero" if mode=="Simplest" else mode)
                inc = cast(update_word,out[2],out,mode,sat)
            else:
                inc = cast(raw*p["coef"],out[2]+frac,out,mode,sat)
            # Output skips just the first pre-output add. The second
            # trapezoidal contribution still advances the retained state.
            if method!=METHODS[0] and (i or setting=="Auto"):
                state = update(state+inc)
            values.append(state)
            if method!=METHODS[1]:
                state = update(state+inc)
        return out,values
    result = lift(ports,lane,local)
    if not single and spec!=RULE:
        _held_against_singles(b, x, period, g, result)
    elif not single:   # (with the inherited type one scale serves the whole vector, its largest gain a power of two, and the elements are not the single designs;
        #                 no recording has another gain of it within one code below a power of two)
        import fxdtiwide
        for a in g:
            p = dict(G.DEFAULTS["DiscreteIntegrator"], **dict(b, gainval="%.17g"%a, _DtiT=str(period), OutDataTypeStr=G._tstr(tuple(out[:3]))))
            require(fxdtiwide.power_of_two(F(fxdtiwide.sampled_value(p,t))) or not fxdtiwide.on_the_carry(p,t),
                    "one gainval of this vector within one code below a power of two", "Use the power of two itself, or write one Discrete-Time Integrator for each element")
    return result


def _held_against_singles(b, x, period, gains, result):
    """A vector with a written output type goes out only where each element, asked as a design of its own, has the same type and words: a bar set for safety, not what
    Simulink does. It reckons a vector by one precision for all, and the words need not be those of single values. But within one code below a power of two that rule
    lacks a carry: there the original gave other words than this vector (on the Mac, 28 December 2026), and the single value's rule is the recorded one (PO1, PO100).
    The bar shuts some right vectors too"""
    import fxregion_api as api
    import fxroutes
    for k,row in enumerate(x.lanes):
        own = {"type":"DiscreteIntegrator", **{n:v for n,v in b.items() if n!="type"}, "gainval":"%.17g"%gains[k]}
        for n in ("InitialCondition","LowerSaturationLimit","UpperSaturationLimit"):
            if n in own:
                own[n] = "%.17g"%expand(vector(own[n],n),x.width,n)[k]
        t = x.t
        q = {"design":{"blocks":{"x":{"type":"Inport","SampleTime":"%.17g"%period},"b":own,"y":{"type":"Outport"}},
                       "lines":[{"src":"x","dst":"b"},{"src":"b","dst":"y"}]},
             "inputs":{"x":{"s":t[0],"wl":t[1],"fl":t[2],"ints":list(row)}}}
        try:
            try:
                r = fxroutes._first(q)
            except G.GraphError as first:
                r = fxroutes.resolve(q, first, api._inputs, api.MAX_WORK, api.float_options)
            y = r["outputs"]["y"]
            same = [y["s"],y["wl"],y["fl"]]==list(result.t) and y["ints"]==list(result.lanes[k])
        except G.GraphError:
            same = None
        require(same, "element %d of this vector %s"%(k+1, "is not answered as a design of its own" if same is None else "has other words as a design of its own"),
                "Write one Discrete-Time Integrator for each element, each fed from an Inport of its own")
