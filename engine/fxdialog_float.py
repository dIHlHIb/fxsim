"""Separate floating operations in input precision, then two ordered passes."""
import math
from bisect import bisect_right
from fxdialog import (RULE, SAME, FLOATS, POINT, LINEAR, check, expect, fp)

FIX = (1,16,8)


def code(x):
    scaled = x*256.
    if scaled <= -32768:
        return -32768
    if scaled >= 32767:
        return 32767
    check(not math.isnan(scaled), "OutDataTypeStr", "Keep a floating result for a NaN interpolation")
    n = math.floor(scaled)
    return n+int(scaled>=n+.5)


def search(b, axis, x, rnd, fixed):
    z, h = axis
    method = b["InterpMethod"]
    end = len(z)-1
    clip = b["ExtrapMethod"]=="Clip" or method!=POINT
    if x<=z[0]:
        if method!=POINT:
            return 0,None
        if clip and x<z[0]:
            return 0,0.
        span = h if h is not None else rnd(z[1]-z[0])
        return 0,rnd(rnd(x-z[0])/span)
    reciprocal = h is not None and not fixed and method!="Nearest"
    if reciprocal:
        inv = rnd(1./h)
        q = rnd(rnd(x-z[0])*inv)
        high = not q<end
    else:
        high = not x<z[-1]
    if high and clip:
        if b["UseLastTableValue"]=="on" or method!=POINT:
            return end,None
        return end-1,1.
    if high:
        i = end-1
    elif h is None:
        i = bisect_right(z,x)-1
    else:
        i = min(end-1,int(q if reciprocal else rnd(rnd(x-z[0])/h)))
    if method=="Flat":
        return i,None
    dx = rnd(x-z[i])
    if method=="Nearest":
        return i+int(dx>=rnd(z[i+1]-x)),None
    if reciprocal:
        return i,rnd(dx*inv)
    return i,rnd(dx/(h if h is not None else rnd(z[i+1]-z[i])))


def coverage(b, source, out, spaced, two, data):
    """Only the observed type changes with Linear are native stops."""
    point = b["InterpMethod"]==POINT
    last = b["UseLastTableValue"]=="on"
    linear = b["ExtrapMethod"]=="Linear"
    parts = b["IntermediateResultsDataTypeStr"]==SAME
    for i,stream in enumerate(data,1):
        for x in stream:
            if not math.isfinite(x):
                check(point and source==out, f"inputs axis {i}",
                      "Use matching floating point-slope for nonfinite samples")
                check(not math.isnan(x) or fp.bits(x,source) in ("ffc00000","fff8000000000000"),
                      f"inputs axis {i}", "Use the recorded negative quiet NaN (ffc00000 or fff8000000000000)")
    if source==FIX:
        expect(b,"ExtrapMethod","Clip")
        if spaced or not two:
            expect(b,"UseLastTableValue","off" if spaced else "on")
    elif out in FLOATS:
        if point:
            check(not linear or out==source, "ExtrapMethod", "Use Clip or match floating precision", LINEAR)
        else:
            expect(b,"ExtrapMethod","Clip")
            if not two:
                check(not spaced or out!=source,"BreakpointsSpecification",
                      "Use Explicit values and IndexSearchMethod=Binary search for matching 1-D selection")
                check(spaced or out==source,"OutDataTypeStr",f"Use {source} for 1-D vector selection")
    elif linear:
        if source=="double":
            known = not spaced and (two or not parts)
        else:
            known = parts if spaced or not two else not parts
        check(False,"ExtrapMethod","Use Clip with a covered last-value flag and working type",
              LINEAR if known else None)
    elif not two:
        expect(b,"UseLastTableValue","off" if spaced else "on")
    elif spaced:
        check(source=="single" and parts,"BreakpointsSpecification",
              "Use Explicit values, Binary search and IntermediateResultsDataTypeStr=double")
    else:
        check(not parts or source=="double" and not last,"IntermediateResultsDataTypeStr",
              "Use double for 2-D fixed output with vectors")


def trace(b, ts, out, table, grids, mat, raw, data):
    source = ts[0]
    fixed = source==FIX
    check(source in (*FLOATS,FIX) and all(t==source for t in ts), "inputs",
          "Use matching double or single axes, or fixdt(1,16,8) axes into double")
    for i,(g,t) in enumerate(zip(grids,ts),1):
        check(g==t,f"BreakpointsForDimension{i}DataTypeStr","Omit to match the corresponding input")
    check(table==("double" if fixed else source), "TableDataTypeStr",
          f"Write {'double' if fixed else source} to match the search precision")
    check(out in FLOATS or out==FIX, "OutDataTypeStr", "Use double, single or fixdt(1,16,8)")
    if fixed:
        expect(b,"InterpMethod",POINT)
        check(out=="double", "OutDataTypeStr", "Use double for fixed inputs and a double table")
    expect(b,"SampleTime","-1")
    expect(b,"FractionDataTypeStr",RULE)
    expect(b,"InternalRulePriority","Speed")
    expect(b,"BeginIndexSearchUsingPreviousIndexResult","off")
    expect(b,"IndexSearchMethod","Evenly spaced points" if raw[0][1] is not None else "Binary search")
    inter = b["IntermediateResultsDataTypeStr"]
    if out==FIX:
        expect(b,"InterpMethod",POINT)
        expect(b,"IntermediateResultsDataTypeStr",SAME,"double")
        expect(b,"RndMeth","Nearest")
        expect(b,"SaturateOnIntegerOverflow","on")
    else:
        expect(b,"IntermediateResultsDataTypeStr",SAME)
        expect(b,"RndMeth","Simplest")
        expect(b,"SaturateOnIntegerOverflow","off")
    rnd = fp.to_single if table=="single" else float
    mat = [[rnd(v) for v in row] for row in mat]
    check(all(math.isfinite(v) for row in mat for v in row), "Table", "Use finite entries after conversion")
    axes = []
    for i,((z,h),n) in enumerate(zip(raw,(len(mat),len(mat[0])))):
        key = f"BreakpointsForDimension{i+1}"
        store = (lambda x: code(x)/256.) if fixed else rnd
        check(3<=n<=200,key,"Use 3 to 200 knots on each floating lookup axis")
        origin = z[0]
        if fixed:
            check(all(-128<=x<=32767/256 for x in z) and (h is None or h<=32767/256),
                  key,"Keep breakpoints and spacing in fixdt(1,16,8) range")
        z = [store(x) for x in z]
        if h is not None:
            check(not any(x==0 and math.copysign(1.,x)<0 for x in (origin,z[0])),
                  key+"FirstPoint","For a negative-zero origin use Explicit values on all axes and Binary search, keeping the sign")
            h = store(h)
            check(h>0 and math.isfinite(h),key+"Spacing","Use a finite positive spacing after conversion")
            if not fixed and b["InterpMethod"]!="Nearest":
                check(math.isfinite(rnd(1./h)),key+"Spacing","Increase spacing for a finite reciprocal")
            z += [rnd(z[0]+rnd(j*h)) for j in range(1,n)]
            check(not fixed or z[-1]<=32767/256,key+"Spacing","Keep the last point in fixdt(1,16,8) range")
        check(all(map(math.isfinite,z)) and all(x<y and math.isfinite(rnd(y-x)) for x,y in zip(z,z[1:])),key,
              "Separate finite knots after conversion")
        if fixed:
            data[i] = [x/256. for x in data[i]]
        axes.append((z,h))
    if not fixed and len(ts) == 1 and axes[0][0][0] == 0 and mat[0][0] == 0 and math.copysign(1., mat[0][0]) < 0:
        # FX78/FX88: equality computes (u - +0) even at the first
        # breakpoint. Only a strictly smaller input clips to +0. The
        # slope can change the sign again when the product is added.
        origin = axes[0][0][0]
        check(b["ExtrapMethod"] == "Clip" and b["InterpMethod"] == POINT
              and out == source == table and axes[0][1] is None
              and math.copysign(1., origin) > 0,
              "Table", "The first negative-zero cell requires a recorded sign rule")
    coverage(b,source,out,axes[0][1] is not None,len(ts)==2,data)
    parts = out==FIX and inter==SAME
    work = out if inter==SAME else inter
    def blend(a, other, f, second=False):
        if parts:
            inc = code(rnd(rnd(other-a)*f))
            return min(32767,max(-32768,code(a)+inc))/256.
        if table=="double" and work=="single":
            # Pass two subtracts first-pass single results in single.
            delta = fp.to_single(other-a) if second else other-a
            return fp.to_single(fp.to_single(a)+fp.to_single(delta*f))
        if table=="single" and work=="double":
            return a+(other-a)*f
        if math.isnan(f):
            return fp.quiet_nan(f)
        return rnd(rnd(rnd(other-a)*f)+a)

    def sample(xs):
        i,f = search(b,axes[0],xs[0],rnd,fixed)
        j,g = search(b,axes[1],xs[1],rnd,fixed) if len(xs)>1 else (0,None)
        def column(k):
            a = mat[i][k]
            if f is not None:
                return blend(a,mat[i+1][k],f)
            if parts:
                return code(a)/256.
            return fp.to_single(a) if work=="single" else a
        y = column(j)
        if g is not None:
            y = blend(y,column(j+1),g,True)
        return code(y) if out==FIX else fp.to_single(y) if out=="single" else y
    return [sample(xs) for xs in zip(*data)]
