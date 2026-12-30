"""Scalar direct form II in descending powers of z, with optional reset."""
import re
from fractions import Fraction

import fxiir
from fxsteps import EDGES, G, ROUND, STATE, edge, fields, grid, listed, number, require, stop
from fxperiod_scalar import Dialog

fc = G.fc
PINS = ("State", "NumCoef", "DenCoef", "NumProduct", "DenProduct", "NumAccum", "DenAccum", "Out")
VARIABLE = {"Numerator", "Denominator", "InitialStates", "ExternalReset", "SampleTime",
            "RndMeth", "SaturateOnIntegerOverflow"} | {k+"DataTypeStr" for k in PINS}


def row(text):
    if not (text.startswith("[") and text.endswith("]")):
        return [number(text)]
    body = text[1:-1].strip(" \t")
    require(not re.search(r"[;\r\n]|^,|,$|,\s*,", body))
    return [number(x) for x in re.split(r"[,\s]+", body)]


def pins_for(b, t):
    pins = {}
    for name in PINS:
        key = name + "DataTypeStr"
        if key not in b or b[key] == fxiir.DEFAULTS[key]:
            continue
        s,w,f = pins[name] = grid(b[key])
        require(s and 2 <= w <= 64)
        if name.endswith("Coef"):
            require((w >= 3 and w-f in (1,2,3)) or (name == "DenCoef" and -4 <= f <= -1))
    st = pins.get("State", t)
    for name, ref in (("State",t), ("NumProduct",st), ("DenProduct",st), ("Out",st),
                      ("NumAccum",pins.get("NumProduct",st)), ("DenAccum",pins.get("DenProduct",st))):
        if name in pins:
            _, w, f = pins[name]
            require(min(abs(f-ref[2]), abs(w-f-ref[1]+ref[2])) <= (3 if name == "DenProduct" else 2))
    return pins


def host(width):
    return 32*((width+31)//32)


def transfer(g, n, t, xs):
    d = Dialog(g,n)
    fields(d.block, VARIABLE, {**fxiir.DEFAULTS, **STATE})
    b = {**fxiir.DEFAULTS, **d.block}
    require(b["RndMeth"] in ROUND and b["SaturateOnIntegerOverflow"] in ("off","on"))
    mode = b["ExternalReset"]
    require(mode in EDGES)
    reset = None
    if mode != "None":
        r = g.input(n,2)
        require(listed(g.types[r]))
        reset = g.xs[r]
    g.ready(g.blocks)
    a, num = row(b["Denominator"]), row(b["Numerator"])
    require(2 <= len(a) <= 5 and len(num) <= len(a))
    require(.75 <= a[0] <= 128 and all(abs(x) <= 16 for x in a[1:]))
    require(any(num) and all(not x or .0625 <= abs(x) <= 2.125 for x in num))
    pins = pins_for(b,t)
    is_filter = b["type"] == "DiscreteFilter"
    if is_filter:
        # The recorded reset filter is monic and pinned throughout.
        require(t[0] and reset is not None and a[0] == 1 and len(a) <= 4)
        require(all(pins.get(k) == ((1,16,14) if k.endswith("Coef") else t) for k in PINS))
    st = pins.get("State",t)
    ic = number(b["InitialStates"])
    if not t[0]:
        stop(n, ["MATLAB:MException:MultipleErrors", "SimulinkBlock:Foundation:SignedOnlyPortDType"],
             "Use a signed data input.")
    bound = 1 << (st[1]-1)
    require(-bound <= Fraction(ic)*Fraction(2)**st[2] <= bound-1)
    initial = [d.convert("InitialStates",ic,st)]*(len(a)-1)

    def terms(name, key, coeffs):
        c = pins.get(name+"Coef") or (1,t[1],fxiir.coef_fl(coeffs,t[1]))
        codes = [d.convert(key,x,c,i,len(coeffs)) for i,x in enumerate(coeffs)]
        width = fc._native_container(st[1]+c[1], (8,16,32))
        return c[2], codes, pins.get(name+"Product",(1,width,st[2]+c[2]))

    af,a,dp = terms("Den","Denominator",a)
    bf,num,np = terms("Num","Numerator",num)
    d.finish()
    require(a[0] > 0)
    pad = [0]*(len(a)-len(num))
    num = num+pad if is_filter else pad+num
    if "DenAccum" not in pins:
        # The inherited alignment past the input container is unresolved.
        require(max(t[2],st[2])-dp[2] <= fc._native_container(t[1], (8,16,32)))
    width = host(max(t[1],dp[1]))
    span = max(t[1]-t[2],dp[1]-dp[2])
    da = pins.get("DenAccum",(1,width,min(max(t[2],dp[2]),width-span)))
    na = pins.get("NumAccum",(1,host(np[1]),np[2]))
    out = pins.get("Out",na)
    fm = fc._blk_fm(b)
    div = "Zero" if b["RndMeth"] == "Simplest" else b["RndMeth"]

    def accumulate(total, samples, coeffs, frac, product, acc, sign):
        for v,c in zip(samples,coeffs):
            p = fc._cast(v*c, st[2]+frac, *product, fm)
            operand = fc._cast(p, product[2], *acc, fm)
            total = fc._overflow(total + sign*operand, 1, acc[1], fm["om"])
        return total

    history = initial
    prev = before = 0
    ys = []
    for i,x in enumerate(xs):
        if reset is not None:
            if edge(mode, reset[i], prev, before):
                history = initial
            before,prev = prev,reset[i]
        total = accumulate(fc._cast(x,t[2],*da,fm), history,a[1:],af,dp,da,-1)
        q = fc._round_quot(total << max(af,0), a[0] << max(-af,0), div)
        w = fc._cast(fc._overflow(q,1,da[1],fm["om"]),da[2],*st,fm)
        taps = [w]+history
        y = accumulate(0,taps,num,bf,np,na,1)
        ys.append(fc._cast(y,na[2],*out,fm))
        history = taps[:-1]
    return out,ys
