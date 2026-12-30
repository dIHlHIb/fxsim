"""Floating recurrences. Each multiply and add has a separate rounding point."""
from fxstate_defaults import (DIRECT, ANTI, LAT, SYM, TRANS, FIRS, I, II, IT, IIT, IIRS)


def fir(ctx, width):
    ctx.vary("FilterStructure Coefficients InitialStates ExternalReset")
    form = ctx.choice("FilterStructure", FIRS)
    ctx.choice("ExternalReset", ("None", "Rising", "Falling", "Either"))
    c = ctx.row("Coefficients")
    order = len(c) - (form != LAT)
    end = ctx.max_taps - 1 if form == DIRECT else 6
    ctx.check(1 <= order <= end, "Coefficients", f"Expected order 1 to {end}")
    if form in (SYM, ANTI):
        sign = -1 if form == ANTI else 1
        ctx.check(all(u == sign*v for u,v in zip(c,reversed(c))), "Coefficients", "Check tap symmetry")
    initial = ctx.states("InitialStates",order,width)

    def run(a,data,hits):
        s = initial
        for x,reset in zip(data["x"],hits,strict=True):
            if reset:
                s = initial
            if form == LAT:
                u = g = x
                nxt = []
                for k,h in zip(c,s,strict=True):
                    nxt.append(g)
                    g,u = a.mac(h,k,u), a.mac(u,k,h)
                s = nxt
                yield u
            elif form == TRANS:
                yield a.mac(s[0],c[0],x)
                s = [a.mac(z,k,x) for k,z in zip(c[1:],s[1:]+[None],strict=True)]
            else:
                taps = [x]+s
                s = taps[:-1]
                if form in (SYM,ANTI):
                    m = len(c)//2
                    pairs = [a.add(taps[j],taps[-1-j],form==ANTI) for j in range(m)]
                    if len(c)%2:
                        pairs.append(taps[m])
                    yield a.dot(c[:len(pairs)], pairs)
                else:
                    yield a.dot(c,taps)
    return run


class Section:
    """A lane-local pair of delay banks. The feedback IC has positive sign."""
    def __init__(self, a, form, b, den, s0, h0, offset=0, product_first=False):
        self.math = a
        self.form = form
        self.b, self.den = b,den
        self.s0,self.h0 = s0,h0
        self.offset = offset
        self.product_first = product_first
        # Discrete Filter and Discrete Transfer Fcn (product_first): Simulink leaves a zero coefficient of the current sample out, so 0*w makes neither a NaN of an
        # infinite state nor a +0 of a -0 (96 of 96 designs, on a Mac, 28 December 2026)
        self.no_through = product_first and form == II and offset == 0 and len(b) > 1 and b[0] == 0
        self.inv = a.cast(1./den[0]) if form in (IT,IIT) else None
        self.reset()

    def reset(self):
        self.s,self.h = self.s0,self.h0

    def normalize(self,x):
        if self.den[0] == 1:
            return x
        if self.inv is not None:
            return self.math.mul(x,self.inv)
        return self.math.cast(x/self.den[0])

    def tick(self,x):
        a,b,d,s,h = self.math,self.b,self.den,self.s,self.h
        if self.form == I:
            num = a.dot(b,[x]+s)
            y = self.normalize(a.dot(d[1:],h,num))
            self.s,self.h = [x]+s[:-1], [y]+h[:-1]
        elif self.form == II:
            w = self.normalize(a.dot(d[1:],s,x))
            taps = [w]+s
            # A missing tap performs no operation, including on NaNs and signed zero.
            y = a.dot(b[1:],taps[1:len(b)]) if self.no_through else a.dot(b,taps[self.offset:self.offset+len(b)])
            self.s = taps[:-1]
        elif self.form == IT:
            w = self.normalize(a.add(x,h[0],True))
            y = a.mac(s[0],b[0],w)
            self.s = [a.mac(z,k,w) for k,z in zip(b[1:],s[1:]+[None],strict=True)]
            self.h = [a.mac(z,k,w) for k,z in zip(d[1:],h[1:]+[None],strict=True)]
        else:
            num = a.add(a.mul(b[0],x),s[0]) if self.product_first else a.mac(s[0],b[0],x)
            y = self.normalize(num)
            self.s = [a.add(a.mac(z,k,x),a.mul(v,y),True)
                      for k,v,z in zip(b[1:],d[1:],s[1:]+[None],strict=True)]
        return y


def recursive(ctx,width,transfer=False, *, split=False):
    ctx.vary("FilterStructure Numerator Denominator InitialStates InitialDenominatorStates ExternalReset")
    form = ctx.choice("FilterStructure",(II,) if transfer else IIRS)
    ctx.choice("ExternalReset",("None","Rising","Falling","Either"))
    b,d = ctx.row("Numerator"),ctx.row("Denominator")
    n = len(d)-1
    ctx.check(1 <= n <= 6 and d[0]>0, "Denominator", "Use order 1 to 6 with positive leading coefficient")
    ctx.check(len(b)==len(d) or form==II and len(b)<len(d), "Numerator",
              "Short numerators were confirmed only in direct form II")
    if form in (IT,IIT):
        ctx.check(0 < ctx.round(1./d[0]) < float("inf"), "Denominator", "Unrepresentable reciprocal")
    s = ctx.states("InitialStates",n,width)
    if form in (I,IT):
        h = ctx.states("InitialDenominatorStates",n,width)
    else:
        ctx.check(ctx.p["InitialDenominatorStates"]=="0","InitialDenominatorStates","No second state bank")
        h = []
    offset = len(d)-len(b) if transfer else 0
    # A short transfer numerator starts at a positive lag. Only an explicit
    # zero at lag zero has the unresolved direct-feedthrough behaviour.
    if form == II and d[0] != 1 and offset == 0 and b[0] == 0:
        ctx.check(False, "Denominator",
                  "Direct form II with nonunit a0 and a zero current numerator tap is unverified. "
                  "Use coefficients written with a0 = 1 (divide both polynomials by a0). "
                  "Rounding may then differ.")
    if split:
        ctx.check(offset>0, "Numerator", "Feedback requires a strictly proper transfer function")
        def create(a):
            section = Section(a,form,b,d,s,h,offset,product_first=True)
            def read():
                return a.dot(b,section.s[offset-1:offset-1+len(b)])
            return read, section.tick
        return create

    def run(a,data,hits):
        section = Section(a,form,b,d,s,h,offset,product_first=True)
        for x,reset in zip(data["x"],hits,strict=True):
            if reset:
                section.reset()
            y = section.tick(x)
            ctx.check(not section.no_through or y == y, "Numerator", "The first coefficient is zero and a sample is a NaN: the sign of a NaN here is not recorded")
            yield y
    return run


def biquad(ctx,width):
    from fxstate_defaults import SAMPLE
    ctx.vary("IIRFiltStruct BiQuadCoeffs ScaleValues IC ICnum ICden InputProcessing")
    ctx.choice("InputProcessing",(SAMPLE,))
    form = ctx.choice("IIRFiltStruct",IIRS)
    text = ctx.p["BiQuadCoeffs"].strip()
    ctx.check(text.startswith("[") and text.endswith("]") and "[" not in text[1:] and "]" not in text[:-1],
              "BiQuadCoeffs","Use a bracketed real SOS matrix")
    rows = text[1:-1].split(";")
    ctx.check(1<=len(rows)<=3,"BiQuadCoeffs","Expected one to three sections")
    sos = [ctx.row("BiQuadCoeffs",r,str(i)+",") for i,r in enumerate(rows,1)]
    ctx.check(all(len(r)==6 and r[3]==1 for r in sos),"BiQuadCoeffs","Expected six columns and unit a0")
    gains = ctx.row("ScaleValues")
    ctx.check(len(gains)==len(rows)+1,"ScaleValues","Give one scale per section and the final scale")
    first = form in (I,IT)
    for key in (("IC",) if first else ("ICnum","ICden")):
        ctx.check(ctx.p[key]=="0",key,"Omit unused IC")
    s = [ctx.number("ICnum" if first else "IC")]*2
    h = [ctx.number("ICden")]*2 if first else []

    def run(a,data,hits):
        chain = [Section(a,form,r[:3],r[3:],s,h) for r in sos]
        for x in data["x"]:
            for scale,section in zip(gains[:-1],chain,strict=True):
                x = section.tick(a.mul(scale,x) if scale!=1 else x)
            yield a.mul(gains[-1],x) if gains[-1]!=1 else x
    return run
