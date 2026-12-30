"""Lookup tables with the fraction type inherited, by one rule for one to three dimensions ( a recording,
032fb1f21c1e; fitted on 3,013 public native records, none held back). Integers only. fxgraph_lib uses it only where its
own rules refuse, on the span of Design._narrow_form.

TYPES as (signed, word, fraction). x: the input type, one for all inputs, and the breakpoints' type. t: table. i: intermediate. o: output. c(w): container 8, 16, 32 or 64 of a word of w bits.

COVERED   host:  one dimension, i = o or written, Speed or Precision;  two and three dimensions, i = o, Speed
          ASIC:  one to three dimensions, i = o, Speed
          words of t and i at most 32 bits in the records of the fit; Design._narrow_form carries the same steps to
          x of 40 bits, t and i = o of 64 bits; breakpoint type = input type
          (i of 64 bits: c(i.word + 1) is 64 as well, so D has 64 bits, and a slope or a later difference may leave it)
          and, tested blind (Design._narrow_proven): a table reaching beyond its intermediate, i written or = o, one to three
          dimensions, Speed on both, Precision on ASIC and on the host in one;  i = o, Speed, inputs of 33 to 64 bits, two to four
NOT       a breakpoint type of its own, host with Precision in two dimensions and more, i by the internal rule, other methods

FRACTION BITS F
  B = max(0, t.word + i.fraction - t.fraction);  two or three dimensions: also at least i.word
  ASIC, Speed: F = B
  Precision, host and ASIC: F = 32 with 'use last table value', else 31
  host, Speed, x signed: F = B
  host, Speed, x unsigned: F = max(B, min(32 - c(x.word), 32 - c(i.word) + s)),  s = i.fraction - t.fraction in one dimension, min(0, i.fraction - t.fraction) in two and three
  host: never above 31, or 32 with 'use last table value'
  ONLY the line for x unsigned in ONE dimension is new. The one for two and three dimensions is that of the three-dimensional Same as output, separate-tested before.

STEPS  f = (u - b[k]) / (b[k+1] - b[k]) rounded to F bits, u clipped to the breakpoints; with 'use last table value' and u at or beyond the last breakpoint: the last index, f = 0.
  with 'use last table value', a fraction below one that rounds to one is one step below one: host only when F is 8 or 16, ASIC always
  dimension 1 first: y = start + slope, start = table value cast into the working type W, slope = f * difference; then the results of dimension 1 are interpolated in dimension 2, and so on
  every cast rounds with RndMeth and saturates or wraps as the block says
  HOST  W = (i.signed, c(i.word)), fraction i.fraction. D = (signed, c(i.word + 1)). same: t = i = o. um: i unsigned and t = (0, c(i.word), i.fraction) with t.word 8 or 16, and F + t.word at most 32
        (Precision keeps 31 or 32 bits: a falling slope is then the signed one, and where t = i = o only the sum saturates; a test)
        the difference of two table values is exact; later differences WRAP in D (um: unsigned, c(i.word)), saturation or not
        falling step taken from its size (y - f*|d|): dimension 1 when t.word = 32 or um; later when i.word = 32 or um; the slope is then cast into D when same, else W
        other steps: the slope is cast into D when same and not (d < 0 and i unsigned), else into W;  the sum into W
        result: i = o: cast from W into o. i written: the value in W cast into o, not through i.word first
  ASIC  W = i. All differences exact. The slope is only rounded when t = o, else cast into W; the sum into W, then into o"""
import fxcore as fc


def cont(w): return 8 if w<=8 else 16 if w<=16 else 32 if w<=32 else 64
def shift(n,k,rm):
    "n / 2^k rounded to an integer"
    return n<<-k if k<=0 else quot(n,1<<k,rm)
def quot(n,m,rm):
    f,r=divmod(n,m)
    if not r or rm in('Floor','Simplest'): return f
    if rm=='Ceiling': return f+1
    if rm=='Zero': return f if n>=0 else f+1
    if 2*r!=m: return f+(2*r>m)
    return f+1 if rm=='Nearest' else f+(n>=0) if rm=='Round' else f+(f&1)
def fit(n,s,w,sat):
    lo,hi=(-(1<<w-1),(1<<w-1)-1) if s else (0,(1<<w)-1)
    if lo<=n<=hi: return n
    return fc._overflow(n,s,w,'Saturate' if sat else 'Wrap')   # the engine's own cast: diagnostics count it
def fraction_bits(dims,x,t,i,asic,precision,last):
    B=max(0,t[1]+i[2]-t[2],0 if dims==1 else i[1]); top=32 if last else 31
    if precision: return top
    if asic: return B
    if not x[0]: d=i[2]-t[2]; B=max(B,min(32-cont(x[1]),32-cont(i[1])+(d if dims==1 else min(0,d))))
    return min(B,top)
def table(x,t,i,o,inputs,breaks,values,rm,sat,last,asic=False,precision=False,F=None):
    "stored integers in, stored integers out. inputs, breaks: one list per dimension; values: dimension 1 runs fastest"
    dims=len(breaks); F=fraction_bits(dims,x,t,i,asic,precision,last) if F is None else F; one=1<<F; same=t==i==o; c=cont(i[1]); full=not asic and not i[0] and t==(0,c,i[2]) and t[1] in(8,16); um=full and F+t[1]<=32; W=(i[0],i[1] if asic else c); D=(1,cont(i[1]+1)); stride=[1]; out=[]
    for b in breaks[:-1]: stride.append(stride[-1]*len(b))
    def step(y,d,f,k,first):
        "y + f*d; d has k fraction bits fewer than the working type"
        if asic: p=shift(f*d,F-k,rm); return fit(y+(p if same else fit(p,*W,sat)),*W,sat)
        if d<0 and (um or (t[1] if first else i[1])==32): return fit(y-fit(shift(f*-d,F-k,rm),*(D if same else W),sat),*W,sat)
        if d<0 and same and full: return fit(y+shift(f*d,F-k,rm),*W,sat)
        if not first: d=fit(d,*((0,c) if um else D),False)
        return fit(y+fit(shift(f*d,F-k,rm),*(D if same and not(d<0 and not i[0]) else W),sat),*W,sat)
    for j in range(len(inputs[0])):
        P=[]
        for u,b in zip((v[j] for v in inputs),breaks):
            if last and u>=b[-1]: P.append((len(b)-1,0)); continue
            u=min(max(u,b[0]),b[-1]); k=0
            while k<len(b)-2 and u>=b[k+1]: k+=1
            n,m=u-b[k],b[k+1]-b[k]; f=quot(n<<F,m,rm)
            if last and n<m and f>=one and (asic or F in(8,16)): f=one-1
            P.append((k,f))
        def at(a,p):
            k,f=P[a]; q=p+min(k+1,len(breaks[a])-1)*stride[a]; p+=k*stride[a]
            if a==0: return step(fit(shift(values[p],t[2]-i[2],rm),*W,sat),values[q]-values[p],f,i[2]-t[2],True)
            y=at(a-1,p); return step(y,at(a-1,q)-y,f,0,False)
        v=at(dims-1,0); out.append(fit(v if i==o else shift(v,i[2]-o[2],rm),o[0],o[1],sat))
    return out


MARK = "a table wider than its intermediate type, with the fraction type inherited: "
# the same rule outside its first span: an input above 24 bits, a table above 32, an intermediate (= output) above
# 20, or a table word that is not above the intermediate word (Design._narrow_form)
MARK_WIDER = "a lookup table with the fraction type inherited, of long words or no wider than its intermediate type: "


def kernel(x, t, i, o, breaks, values, rm, sat, last, asic, precision):
    """The block's step function: stored inputs in, the stored output word out."""
    F = fraction_bits(len(breaks), x, t, i, asic, precision, last)
    step = lambda v: table(x, t, i, o, [[int(v[d])] for d in range(len(breaks))], breaks, values, rm, sat, last,
                           asic, precision, F)[0]
    step.narrow_core = (x, t, i, o, breaks, values, rm, sat, last, bool(asic), F)   # for Design._vm_narrow
    return step
