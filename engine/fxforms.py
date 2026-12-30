"""Scalar recursive and FIR structures with separate product and adder casts."""
from fractions import Fraction
from fxsampled import (MULTIPLE, RULE, SAMPLE, Port, bounds, cast, choice,
                     parameter, require, rounding, unverified, vector, written)

RECURSIVE = ("Direct form I", "Direct form I transposed", "Direct form II transposed")
FIR = ("Direct form transposed", "Direct form symmetric")
FIELDS = ("InputProcessing SampleTime FilterStructure InitialStates RndMeth "
          "SaturateOnIntegerOverflow OutDataTypeStr ")
IIR_FIELDS = "Numerator Denominator " + " ".join(p+k+"DataTypeStr" for p in ("Num","Den")
                                                   for k in ("Coef","Product","Accum"))
FIR_FIELDS = "Coefficients CoefDataTypeStr ProductDataTypeStr AccumDataTypeStr "


def fields(b):
    form = b.get("FilterStructure")
    if b["type"] == "DiscreteFir":
        return FIELDS + FIR_FIELDS + ("StateDataTypeStr" if form==FIR[0] else "TapSumDataTypeStr")
    extras = " InitialDenominatorStates" if form in RECURSIVE[:2] else ""
    if form == RECURSIVE[1]:
        extras += " MultiplicandDataTypeStr StateDataTypeStr"
    if form == RECURSIVE[2]:
        extras += " StateDataTypeStr"
    return FIELDS + IIR_FIELDS + extras


def shape(b, key, default, low, high, bottom, top, signed=True):
    if key not in b:
        return default
    t = written(b[key],high,top,low,bottom)
    require(not signed or t[0], f"{key} must be signed", f"Use a signed {low}..{high} bit type or omit {key}")
    return t


def polynomial(b, key, prefix, t):
    require(key in b, f"missing {key}", f"Write {key}=[1 0.5]")
    values = vector(b[key],key)
    require(2<=len(values)<=5 and any(values), f"{key} order or zero polynomial",
            f"Write {key} with 2..5 coefficients including a nonzero tap")
    w = t[1]
    peak = Fraction(max(map(abs,values)))
    f = w-1+peak.denominator.bit_length()-peak.numerator.bit_length()
    # Fit the full vector, including the asymmetric negative endpoint.
    limit = 1 << (w-1)
    while min(values) < -limit*Fraction(2)**-f or max(values) > (limit-1)*Fraction(2)**-f:
        field = prefix+"CoefDataTypeStr"
        # Only the last half-code of an inherited positive endpoint can
        # change the grid. Check the entire polynomial before reducing f.
        if (field not in b and min(values) >= -limit*Fraction(2)**-f
                and Fraction(max(values))*Fraction(2)**(f+1) < 2*limit-1):
            # Nearest keeps the top code until the half-code carry.
            if t[0] and 9 <= w <= 37 and 3 <= t[2] <= 12 and f in (w-2,w-1):
                break
            unverified(field, f"{key} lies within half a code above the inherited positive endpoint",
                       f"{field}=fixdt(1,16,13)")
        f -= 1
    coef = shape(b,prefix+"CoefDataTypeStr",(1,w,f),7,18,5,17)
    codes = [] if not prefix else [parameter(x,coef,key) for x in values]
    lo,hi = (-.75,1) if key=="Denominator" else (-1,2)
    require(lo<=min(values) and max(values)<=hi, f"{key} outside {lo}..{hi}", f"Write {key}=[1 0.5]")
    return coef,codes,values


def host(w):
    return 8 if w<=8 else 16 if w<=16 else 32*((w+31)//32)


class Branch:
    """All values held between operations are integer codes at a known scale."""
    def __init__(self,b,prefix,x,c,other=None):
        self.mode,self.sat = rounding(b)
        self.frac = x[2]+c[2]
        prod = (x[0] | c[0], x[1]+c[1], self.frac)
        if b["FilterStructure"]=="Direct form symmetric":
            prod = prod[0],max(32,prod[1]),prod[2]
        key = prefix+"ProductDataTypeStr"
        self.product = shape(b,key,prod,12,32,8,26)
        s,w,f = self.product
        # An inherited product above 32 bits keeps its ideal word (fxiir.dfiit_types).
        span = w if key in b or w > 32 else host(w)
        self.span = s,span,f
        w = max(32,host(span))
        if other:
            # The finest fraction and the most integer bits of all, cut to the word.
            w = max(w,*(host(z[1]) for z in other))
            f = min(max(f,*(z[2] for z in other)),w-max(span-f,*(z[1]-z[2] for z in other)))
        self.acc = shape(b,prefix+"AccumDataTypeStr",(s,w,f),12,40,6,26)

    def into(self,v,src,dst):
        return cast(v,src[2],dst,self.mode,self.sat)

    def mul(self,k,x):
        p = cast(k*x,self.frac,self.product,self.mode,self.sat)
        return self.into(p,self.product,self.acc)

    def add(self,u,v):
        return self.into(u+v,self.acc,self.acc)

    def subtract(self,u,v):
        # One subtraction, saturated once: the smallest word has no negative of its own (recorded: a test).
        return self.into(u-v,self.acc,self.acc)


def initial(b,t,key="InitialStates"):
    values = vector(b.get(key,"0"),key)
    require(len(values)==1, f"non-scalar {key}", f"Use {key}=0")
    word = parameter(values[0],t,key)
    require((-.15625 if key=="InitialDenominatorStates" else 0)<=values[0]<=.25,
            f"{key} outside measured interval", f"Use {key}=0")
    return word


def recursive(b,t,xs,form):
    if "Denominator" in b:
        require(vector(b["Denominator"],"Denominator")[0] != 0, "zero leading denominator",
                "Start Denominator with 1", "Simulink:blocks:a0MustBeNonZero")
    require(t[0],"unsigned recursive filter input","Use fixdt(1,16,8)",MULTIPLE+"SimulinkBlock:Foundation:SignedOnlyPortDType")
    one_t = form == RECURSIVE[1]
    two_t = form == RECURSIVE[2]
    require(not two_t or b.get("StateDataTypeStr","Inherit: Same as input")=="Inherit: Same as input",
            "written Direct form II transposed state", "Omit StateDataTypeStr")
    automatic = b.get("OutDataTypeStr",RULE)==RULE
    require(one_t or not automatic or "DenProductDataTypeStr" in b,
            "circular denominator product and output", "Write OutDataTypeStr=fixdt(1,16,10)",
            (MULTIPLE if two_t else "")+"Simulink:blocks:IIRFilterCirularFixedPointSpecNotAllowed")
    cn,num,_ = polynomial(b,"Numerator","Num",t)
    cd,den,raw = polynomial(b,"Denominator","Den",t)
    require(den[0]!=0, "zero leading denominator", "Start Denominator with 1", "Simulink:blocks:a0MustBeNonZero")
    require(raw[0]==1 and den[0]==1<<cd[2], "nonunit denominator", "Use Denominator=[1 -0.5]")
    if two_t and automatic and "DenAccumDataTypeStr" in b:
        unverified("OutDataTypeStr", "Direct form II transposed inherits output with written DenAccumDataTypeStr",
                   "OutDataTypeStr=fixdt(1,16,10)")
    if two_t and len(num)>len(den) and not (7 <= t[1] <= 64 and -3 <= t[2] <= 32):
        unverified("Numerator", "Longer Numerator in Direct form II transposed needs a signed 7..64-bit input with fraction -3..32",
                   "Numerator=[0.5 0.25]")
    state = shape(b,"StateDataTypeStr",t,12,24,5,16) if one_t else t
    mult = shape(b,"MultiplicandDataTypeStr",t,16,16,11,11) if one_t else t
    up = Branch(b,"Num",mult,cn)
    out = up.acc if automatic else shape(b,"OutDataTypeStr",None,8,32,5,24)
    if two_t:
        # An inherited accumulator, of either branch, is inferred from the
        # products of both. The state and a written accumulator play no part.
        meet = up.span
        up = Branch(b,"Num",t,cn,[Branch(b,"Den",out,cd).span])
        if automatic:
            out = up.acc
    down = Branch(b,"Den",mult if one_t else out,cd,[t if one_t else meet if two_t else up.acc])
    cast_to = up.into
    m,n = len(num)-1,len(den)-1
    p = [initial(b,state)]*m
    ys = []
    if not two_t:
        q = [initial(b,state if one_t else out,"InitialDenominatorStates")]*n
    if form == RECURSIVE[0]:
        for x in xs:
            z = 0
            for k,v in zip(num,[x]+p):
                z = up.add(z,up.mul(k,v))
            z = cast_to(z,up.acc,down.acc)
            for k,v in zip(den[1:],q):
                z = down.subtract(z,down.mul(k,v))
            y = cast_to(z,down.acc,out)
            p,q = [x]+p[:-1],[y]+q[:-1]
            ys.append(y)
    elif one_t:
        def chain(branch,poly,history,v):
            return [cast_to(branch.add(branch.mul(k,v),cast_to(u,state,branch.acc)),branch.acc,state)
                    for k,u in zip(poly[1:], history[1:]+[0])]
        for x in xs:
            z = down.subtract(cast_to(x,t,down.acc),cast_to(q[0],state,down.acc))
            v = cast_to(z,down.acc,mult)
            y = up.add(up.mul(num[0],v),cast_to(p[0],state,up.acc))
            ys.append(cast_to(y,up.acc,out))
            p,q = chain(up,num,p,v),chain(down,den,q,v)
    else:
        p = [p[0]]*max(m,n)
        num += [0]*max(0,n-m)
        for x in xs:
            y = cast_to(up.add(up.mul(num[0],x),cast_to(p[0],state,up.acc)),up.acc,out)
            next_state = []
            for i,(k,v) in enumerate(zip(num[1:],p[1:]+[0],strict=True),1):
                if i > m:
                    # Past the numerator there is no numerator adder.
                    u = cast_to(v,state,down.acc)
                else:
                    u = up.add(up.mul(k,x),cast_to(v,state,up.acc))
                if i > n:
                    next_state.append(cast_to(u,up.acc,state))
                else:
                    # A written zero still instantiates the denominator adder.
                    z = down.subtract(u if i > m else cast_to(u,up.acc,down.acc),down.mul(den[i],y))
                    next_state.append(cast_to(z,down.acc,state))
            p = next_state
            ys.append(y)
    return Port(out,[ys])


def fir(b,t,xs,form):
    coef,poly,values = polynomial(b,"Coefficients","",t)
    trans = form == FIR[0]
    spec = b.get("OutDataTypeStr","Inherit: Same as input")
    out = t if spec=="Inherit: Same as input" else written(spec,64,58,2,-2)
    tap = t
    if trans:
        shape(b,"StateDataTypeStr",t,12,24,8,16)
    else:
        if t[1]==64 and "TapSumDataTypeStr" not in b and not (
                t[0] and 6 <= t[2] <= 42 and 7 <= coef[1] <= 17 and coef[2]==coef[1]-2
                and "ProductDataTypeStr" not in b and "AccumDataTypeStr" not in b
                and out in (t,(1,64,t[2]-1))):
            unverified("TapSumDataTypeStr", "Unverified 64-bit symmetric FIR tap sum",
                       "TapSumDataTypeStr=fixdt(1,23,12)")
        tap = shape(b,"TapSumDataTypeStr",(t[0],t[1]+(t[1] not in (32,64)),t[2]),7,23,3,20,False)
        require(len(values)%2==0 or "ProductDataTypeStr" in b or tap[1]+coef[1]>=17,
                "narrow inherited centre product", "Write ProductDataTypeStr=fixdt(1,20,12)")
    unsigned = not t[0] and "CoefDataTypeStr" not in b
    if unsigned:
        coef = (0,coef[1],coef[2]+1)
    require(tap[1]+coef[1]<=128, "product exceeds 128 bits", "Use 32-bit input and coefficients",
            "SimulinkFixedPoint:util:IllegalFixedPointDataType_too_many_bits")
    # A pair of 32-bit inputs is added in 32 bits, but the inherited product
    # is inferred from the ideal 33-bit pair.
    pair_type = (tap[0],33,tap[2]) if not trans and t[1]==32 and "TapSumDataTypeStr" not in b else tap
    branch = Branch(b,"",pair_type,coef)
    acc = branch.acc
    signed = t[0] | coef[0]
    require(all(z[0]==signed for z in (branch.product,acc,out)), "FIR product, accumulator or output sign conflicts",
            "Match output, product and accumulator to the union of input and coefficient signs",
            "Simulink:blocks:DiscreteFirAllDataTypeMustBe"+("Signed" if signed else "Unsigned"))
    require(trans or tap[0], "unsigned tap sum", "Write TapSumDataTypeStr=fixdt(1,16,10)",
            "Simulink:blocks:DiscreteFirTapSumDataTypeMustBeSigned")
    poly = [parameter(v,coef,"Coefficients") for v in values]
    n = len(poly)-1
    mem = [initial(b,acc if trans else t)]*n
    ys = []
    for x in xs:
        if trans:
            y = branch.add(branch.mul(poly[0],x),mem[0])
            mem = [branch.add(branch.mul(k,x),v) for k,v in zip(poly[1:],mem[1:]+[0])]
        else:
            samples = [x]+mem
            y = 0
            for j in range(n//2+1):
                if j == n-j:
                    # Centre bypasses the tap cast but still enters the product.
                    u = cast(poly[j]*samples[j],coef[2]+t[2],branch.product,branch.mode,branch.sat)
                    term = branch.into(u,branch.product,acc)
                else:
                    pair = branch.into(samples[j],t,tap)+branch.into(samples[n-j],t,tap)
                    term = branch.mul(poly[j],branch.into(pair,tap,tap))
                y = branch.add(y,term)
            mem = samples[:-1]
        ys.append(branch.into(y,acc,out))
    return Port(out,[ys])


def evaluate(b,ports,period):
    require(len(ports)==1 and ports[0].width==1 and period==1, "filter axes or clock",
            "Use one scalar fixed input at SampleTime=1")
    choice(b.get("InputProcessing",SAMPLE), (SAMPLE,), "InputProcessing")
    choice(b.get("SampleTime","-1"), ("-1","1","1.0"), "SampleTime")
    is_fir = b["type"]=="DiscreteFir"
    form = choice(b.get("FilterStructure"), FIR if is_fir else RECURSIVE, "FilterStructure")
    x, = ports
    bounds(x.t, f=65, bottom=-3)
    return (fir if is_fir else recursive)(b,x.t,x.lanes[0],form)
