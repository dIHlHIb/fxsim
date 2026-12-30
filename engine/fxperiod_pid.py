"""Discrete PID Controller on a common explicit grid. All state is in codes."""
import math

from fxdtiwide import TRIGGER
from fxperiod_gain import coefficients, scaled_type, weight as apply_step
from fxsteps import G, edge, fields, grid, number, require, stop
from fxperiod_state import arithmetic, in_range

fc = G.fc
FE, BE, TR = ("Forward Euler", "Backward Euler", "Trapezoidal")
CONFLICT = ["MATLAB:MException:MultipleErrors", "Simulink:DataType:InputPortDataTypeMismatch"]
FIXED = dict(TimeDomain="Discrete-time", ControllerParametersSource="internal",
             UseExternalTs="off", UseExternalDerivative="off", UseExternalDerivativeSource="off",
             InitialConditionSetting="Auto", SatLimitsSource="internal", TrackingMode="off", Kt="1",
             LimitIntegrator="off", LimitIntegratorOutput="off", LowerIntegratorSaturationLimit="-Inf",
             UpperIntegratorSaturationLimit="Inf", IgnoreLimit="off", LinearizeAsGain="off", LockScale="off")
for _state in ("Integrator","Filter"):
    for _field in ("ContinuousStateAttributes","StateIdentifier","StateMustResolveToSignalObject"):
        FIXED[_state+_field] = "off" if _field.endswith("Object") else ""
VARIABLE = set("""SampleTime Precision Controller Form IntegratorMethod FilterMethod P I D N UseKiTs
UseFilter InitialConditionSource InitialConditionForIntegrator InitialConditionForFilter
DifferentiatorICPrevScaledInput ExternalReset LimitOutput LowerSaturationLimit UpperSaturationLimit
AntiWindupMode Kb ZeroCross RndMeth SaturateOnIntegerOverflow""".split())
# The public selectors must all agree. No independent mixed-grid overrides.
SLOTS = set("""
ClampingZeroOutDataTypeStr
DGainOutDataTypeStr
DParamDataTypeStr
DProdOutDataTypeStr
DifferentiatorOutDataTypeStr
DivideOutDataTypeStr
FilterDenConstantOutDataTypeStr
FilterDiffDenAccumDataTypeStr
FilterDiffDenProductOutputDataTypeStr
FilterDiffNumAccumDataTypeStr
FilterDiffNumProductOutputDataTypeStr
FilterDiffOutCoefDataTypeStr
FilterOutDataTypeStr
IGainOutDataTypeStr
IParamDataTypeStr
IProdOutDataTypeStr
IntegratorOutDataTypeStr
KbOutDataTypeStr
KbParamDataTypeStr
KtOutDataTypeStr
KtParamDataTypeStr
NCopyOutDataTypeStr
NGainOutDataTypeStr
NParamDataTypeStr
NProdOutDataTypeStr
NTsProdOutDataTypeStr
PCopyOutDataTypeStr
PGainOutDataTypeStr
PParamDataTypeStr
PProdOutDataTypeStr
ReciprocalOutDataTypeStr
SaturationOutDataTypeStr
SumAccumDataTypeStr
SumDAccumDataTypeStr
SumDOutDataTypeStr
SumDenAccumDataTypeStr
SumDenOutDataTypeStr
SumI1AccumDataTypeStr
SumI1OutDataTypeStr
SumI2AccumDataTypeStr
SumI2OutDataTypeStr
SumI3AccumDataTypeStr
SumI3OutDataTypeStr
SumI4AccumDataTypeStr
SumI4OutDataTypeStr
SumNumAccumDataTypeStr
SumNumOutDataTypeStr
SumOutDataTypeStr
UdiffTsProdOutDataTypeStr
UintegralTsProdOutDataTypeStr
UngainTsProdOutDataTypeStr
""".split())


def reciprocal(step, t):
    """Quantize the binary64 reciprocal once on the promoted product word."""
    v = 1.0/step
    if t[1] > 32:
        # Keep the full stored reciprocal. The following integer product
        # is exact until its cast, unlike an oversized integral gain.
        a,b = v.as_integer_ratio()
        return a,b.bit_length()-1
    bits = (16 if t[1] <= 16 else 32)-t[0]
    p = bits-math.frexp(v)[1]
    a,b = v.as_integer_ratio()
    while True:
        c = fc._round_quot(a << max(p,0), b << max(-p,0), "Nearest")
        if c < 1 << bits:
            return c,p
        p -= 1


def controller(g, n, t, xs):
    b = g.blocks[n]
    fields(b, VARIABLE | SLOTS, FIXED)
    s,w,f = t
    require(8 <= w <= 40)
    inherit = b.get("Precision","Inherit") == "Inherit" and not SLOTS.intersection(b)
    if not inherit:
        require("Precision" in b or SLOTS <= b.keys())
        require(all(grid(b[k]) == t for k in b.keys() & (SLOTS | {"Precision"})))
    ctl = b.get("Controller","PID")
    form = b.get("Form","Parallel")
    require(ctl in ("P","I","PI","PD","PID") and form in ("Parallel","Ideal"))
    ideal = form == "Ideal"
    require(not ideal or ctl in ("PI","PID"))
    for key,default in (("UseFilter","on"),("LimitOutput","off"),("UseKiTs","off"),("ZeroCross","on")):
        require(b.get(key,default) in ("on","off"))
    im = b.get("IntegratorMethod",FE)
    fm = b.get("FilterMethod",FE)
    require(im in (FE,BE,TR) and fm in (FE,BE,TR))
    filtered = "D" in ctl and b.get("UseFilter","on") == "on"
    pre = b.get("UseKiTs","off") == "on"
    limited = b.get("LimitOutput","off") == "on"
    aw = b.get("AntiWindupMode","none")
    require(not pre or "I" in ctl)
    require(aw == "none" or (aw in ("clamping","back-calculation") and limited and ctl in ("PI","PID")))
    require(s or not (filtered or limited))
    if ctl == "P":
        require(4 <= f <= w-3 if limited else -2 <= f <= w+2)
    else:
        require(2 <= f <= w-3)
    ar = arithmetic(b)
    mode = b.get("ExternalReset","none")
    require(mode in ("none","rising","falling","either","level"))
    external = b.get("InitialConditionSource","internal")
    require(external in ("internal","external"))
    require(ctl != "P" or (mode == "none" and external == "internal"))
    port = 2
    rst = None
    if mode != "none":
        rst = g.input(n,port)
        port += 1
        widths = (8,16,32) if "D" in ctl and (not filtered or fm != FE) else (8,16,24,32,33,40,64)
        require(g.types[rst] in [(1,width,0) for width in widths])
    initial = {}
    if external == "external":
        for branch in "ID":
            if branch in ctl:
                key = g.input(n,port)
                port += 1
                require(g.types[key] == t)
                bound = 1 << (f-1)
                if branch == "I" and ctl == "PI" and im != FE and aw != "none":
                    bound = min(bound+1,(5 << f)//8)
                require(all(abs(x) <= bound for x in g.xs[key]))
                initial[branch] = g.xs[key]
    g.ready(g.blocks)

    def param(k, default, low, high):
        v = number(b.get(k,default))
        require(low <= v <= high)
        return in_range(g,n,k,t,default)

    # Inactive literals are parsed too. Only active parameters are cast.
    for k in ("P","I","D","N","Kb","InitialConditionForIntegrator","InitialConditionForFilter",
              "DifferentiatorICPrevScaledInput"):
        if k in b:
            number(b[k])
    if inherit:
        require(ctl in ("P","I") and w <= 32 and not limited and not pre and external=="internal")
        require(number(b.get("InitialConditionForIntegrator","0"))==0)
        require(b.get("LowerSaturationLimit","-Inf")=="-Inf" and b.get("UpperSaturationLimit","Inf")=="Inf")
        if rst: require(g.types[rst][1] in (8,16,32))
        return inherited(g,n,t,xs,ctl,im,mode,rst,ar)
    g.port_type(g.y,t)
    kp = ki = kd = kf = kb = 0
    if "P" in ctl:
        bounds = ((.1,1.5) if limited else (-1,4)) if ctl == "P" else (-1.7,1.7)
        kp = param("P","1",*bounds)
    if "I" in ctl:
        ki = param("I","1",-1.7,1.7)
    if "D" in ctl:
        kd = param("D","0",-1.7,1.7)
        if filtered:
            kf = param("N","100",2.**(-1-f),2)
    if aw == "back-calculation":
        kb = param("Kb","1",.1,1.7)
    lo,hi = -s*(1 << (w-s)),(1 << (w-s))-1
    if limited:
        pl = ctl == "P"
        lo = param("LowerSaturationLimit","-Inf",*((-.75,-.7) if pl else (-1.5,-.625)))
        hi = param("UpperSaturationLimit","Inf",*((1.3,1.5) if pl else (.875,1.5)))
    else:
        require(b.get("LowerSaturationLimit","-Inf") == "-Inf" and b.get("UpperSaturationLimit","Inf") == "Inf")
    start_i = start_d = 0
    if external == "internal":
        if "I" in ctl:
            start_i = param("InitialConditionForIntegrator","0",-.625,.625)
        if "D" in ctl:
            start_d = param("InitialConditionForFilter" if filtered else "DifferentiatorICPrevScaledInput",
                            "0",-.625,.625)
    if filtered and fm in (BE,TR):
        stop(n,CONFLICT,"The implicit filter has incompatible internal types at this sample period.")
    if "I" in ctl:
        istep, = coefficients([(1.0 if pre else g.step)/(2 if im == TR else 1)],t,n)
    if "D" in ctl:
        dstep = coefficients([g.step],t,n)[0] if filtered else reciprocal(g.step,t)

    def fit(x):
        return fc._overflow(x,s,w,ar["om"])

    def product(x,y):
        return fc._cast(x*y,2*f,*t,ar)

    def weight(x,factor):
        return apply_step(x,factor,t,ar,b.get("RndMeth")=="Simplest")

    def output(x,j,d):
        z = x if ideal else product(kp,x) if "P" in ctl else 0
        if "I" in ctl:
            z = fit(z+j)
        if "D" in ctl:
            z = fit(z+d)
        return product(kp,z) if ideal else z

    def clip(y):
        return min(hi,max(lo,y))

    ys = []
    a = prev = j = state = derivative = pub = 0
    for i,x in enumerate(xs):
        r = g.xs[rst][i] if rst else 0
        reset = mode != "none" and TRIGGER[mode](a,r)
        if "D" in ctl:
            if i == 0 or (reset if filtered else edge(mode.capitalize(),r,a,prev)):
                state = initial["D"][i] if "D" in initial else start_d
            z = product(kd,x)
            if filtered:
                derivative = product(kf,fit(z-state))
                state = fit(state+weight(derivative,dstep))
            else:
                scaled = weight(z,dstep)
                derivative,state = fit(scaled-state),scaled
        if "I" in ctl:
            # BE/TR feedback sees the incoming state even on a reset.
            # At startup an external IC has not yet been sampled on this path.
            old = start_i if i == 0 else j
            if i == 0 or reset:
                j = initial["I"][i] if "I" in initial else start_i
            drive = product(ki,x)
            if aw != "none":
                raw = output(x,j if im == FE else old,derivative)
                gap = clip(raw)-raw
                if aw == "clamping" and gap*drive*(kp if ideal else 1) < 0:
                    drive = 0
                elif aw == "back-calculation":
                    drive = fit(drive+product(kb,fit(gap)))
            h = weight(drive,istep)
            pub = j if im == FE else fit(j+h)
            j = pub if im == BE else fit(pub+h)
        ys.append(clip(output(x,pub,derivative)))
        prev,a = a,r
    return t,ys

def inherited(g,n,t,xs,ctl,method,mode,rst,ar):
    """Single positive gain with an inherited full product, P or I only."""
    s,w,f = t
    value = number(g.blocks[n].get(ctl,"1"))
    require(.1 <= value <= 1.7)
    p = fc.gain_param_fl(value,s,w,False)
    k = in_range(g,n,ctl,(s,w,p),"1")
    width = fc._native_container(2*w,(8,16,32))
    out = (s,width,p+f)
    if ctl=="I":
        out = scaled_type(g,out,math.ldexp(g.step,-(p+f)-int(method==TR)))
    def fit(x):
        return fc._overflow(x,s,width,ar["om"])
    j = prev = 0
    ys = []
    for i,x in enumerate(xs):
        if rst:
            r = g.xs[rst][i]
            if TRIGGER[mode](prev,r): j = 0
            prev = r
        h = fit(k*x)
        if ctl=="P":
            ys.append(h)
            continue
        if method!=FE: j = fit(j+h)
        ys.append(j)
        if method!=BE: j = fit(j+h)
    return out,ys
