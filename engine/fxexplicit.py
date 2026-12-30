"""Stored-integer recurrences for explicit, sample-based IIRs.

Each Section has one set of grids and quantized taps. Histories are local
to a call, never shared by channels. No floating-point sample arithmetic.
"""
from dataclasses import dataclass

import fxgraph_lib as G
from fxstate_defaults import I, II, IT

MODES = ('Floor','Nearest','Zero','Convergent','Ceiling','Round','Simplest')


@dataclass(frozen=True)
class Grids:
    coef: tuple
    prod: tuple
    acc: tuple
    mem: tuple


def rails(t):
    s,w,_ = t
    return -(s << (w-1)), (1 << (w-s))-1


class Arithmetic:
    def __init__(self, mode, saturate):
        self.mode = mode
        self.sat = saturate

    def convert(self, value, frac, dest, site, divisor=1):
        shift = dest[2] - frac
        if shift >= 0:
            value <<= shift
        else:
            divisor <<= -shift
        mode = self.mode
        if mode == 'Simplest':
            mode = 'Zero' if site == 'division' else 'Floor'
        word = value if divisor == 1 else G.fc._round_quot(value,divisor,mode)
        return self.bound(word,dest,site)

    def bound(self, word, dest, site):
        lo,hi = rails(dest)
        if lo <= word <= hi:
            return word
        if self.sat:
            return min(max(word,lo),hi)
        return lo + (word-lo) % (hi-lo+1)

    def coefficient(self, value, grid):
        return G.fc._quant_param(value,*grid)

    def product(self, k, x, source, branch):
        p = self.convert(k*x, source[2]+branch.coef[2],branch.prod,'product')
        return self.convert(p,branch.prod[2],branch.acc,'operand')

    def accumulate(self, seed, terms, dest, sign=1):
        for term in terms:
            seed = self.bound(seed+sign*term,dest,'addition')
        return seed

    def divide(self, word, grid, a0, frac, dest, site):
        # a0 is a positive code on the denominator coefficient grid.
        if a0 != 1 << frac:
            word = self.convert(word,grid[2]-frac,grid,'division',a0)
        return self.convert(word,grid[2],dest,site)


@dataclass(frozen=True)
class Section:
    form: str
    num: Grids
    den: Grids
    mult: tuple
    out: tuple
    b: tuple
    a: tuple
    ar: Arithmetic

    def run(self, xgrid, xs):
        if self.form == II:
            return self.canonical(xgrid,xs)
        if self.form == I:
            return self.direct(xgrid,xs)
        if self.form == IT:
            return self.transposed_i(xgrid,xs)
        return self.transposed_ii(xgrid,xs)

    def norm(self, word, src, dst, site):
        return self.ar.divide(word,src,self.a[0],self.den.coef[2],dst,site)

    def dot(self, taps, grid):
        r,u = self.ar,self.num
        terms = (r.product(k,v,grid,u) for k,v in zip(self.b,taps))
        return r.accumulate(0,terms,u.acc)

    def poles(self, seed, history, grid):
        r,d = self.ar,self.den
        terms = (r.product(k,v,grid,d) for k,v in zip(self.a[1:],history))
        # FX102 h017: subtract each aligned pole in the denominator
        # accumulator. Saturating its negation first loses a low bit
        # at the signed minimum in Direct form I.
        return r.accumulate(seed,terms,d.acc,-1)

    def canonical(self, t, xs):
        r,u,d = self.ar,self.num,self.den
        state = [0]*(max(len(self.a),len(self.b))-1)
        for x in xs:
            seed = r.convert(x,t[2],d.acc,'input')
            z = self.poles(seed,state,d.mem)
            w = self.norm(z,d.acc,d.mem,'state')
            taps = [w]+state
            yield r.convert(self.dot(taps,d.mem),u.acc[2],self.out,'output')
            state = taps[:-1]

    def direct(self, t, xs):
        r,u,d = self.ar,self.num,self.den
        data = [0]*(len(self.b)-1)
        old = [0]*(len(self.a)-1)
        for x in xs:
            z = self.dot([x]+data,t)
            seed = r.convert(z,u.acc[2],d.acc,'join')
            v = self.poles(seed,old,self.out)
            y = self.norm(v,d.acc,self.out,'output')
            data,old = ([x]+data)[:-1],([y]+old)[:-1]
            yield y

    def transposed_i(self, t, xs):
        r,u,d = self.ar,self.num,self.den
        zeros = [0]*(len(self.b)-1)
        poles = [0]*(len(self.a)-1)
        def chain(grid,coeffs,bank,v):
            nxt = []
            for k,h in zip(coeffs[1:],bank[1:]+[0]):
                p = r.product(k,v,self.mult,grid)
                old = r.convert(h,grid.mem[2],grid.acc,'reload')
                z = r.bound(old+p,grid.acc,'addition')
                nxt.append(r.convert(z,grid.acc[2],grid.mem,'state'))
            return nxt
        for x in xs:
            seed = r.convert(x,t[2],d.acc,'input')
            pole = r.convert(poles[0],d.mem[2],d.acc,'reload')
            # One subtraction. At the signed minimum an intermediate
            # saturated negation loses a count even when x-pole fits.
            z = r.bound(seed-pole,d.acc,'addition')
            v = self.norm(z,d.acc,self.mult,'multiplicand')
            h = r.convert(zeros[0],u.mem[2],u.acc,'reload') if zeros else 0
            z = r.bound(r.product(self.b[0],v,self.mult,u)+h,u.acc,'addition')
            yield r.convert(z,u.acc[2],self.out,'output')
            zeros,poles = chain(u,self.b,zeros,v),chain(d,self.a,poles,v)

    def transposed_ii(self, t, xs):
        r,u,d = self.ar,self.num,self.den
        state = [0]*(max(len(self.b),len(self.a))-1)
        b = self.b+(0,)*(len(state)+1-len(self.b))
        for x in xs:
            def feed(k,h):
                p = r.product(k,x,t,u)
                return r.bound(p+r.convert(h,u.mem[2],u.acc,'reload'),u.acc,'addition')
            z = feed(b[0],state[0])
            y = self.norm(z,u.acc,self.out,'output')
            nxt = []
            for i,h in enumerate(state[1:]+[0],1):
                v = feed(b[i],h)
                src = u.acc
                # Only a missing pole omits the join. A written zero uses it.
                if i < len(self.a):
                    p = r.product(self.a[i],y,self.out,d)
                    # One subtraction, as above (recorded: a test).
                    v = r.bound(r.convert(v,src[2],d.acc,'join')-p,d.acc,'addition')
                    src = d.acc
                nxt.append(r.convert(v,src[2],u.mem,'state'))
            state = nxt
            yield y
