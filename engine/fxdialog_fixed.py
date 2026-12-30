"""Host binary-point tables. Search and blend in integer counts throughout."""
from bisect import bisect_right
from fractions import Fraction
from fxdialog import RULE, SAME, POINT, LINEAR, MERGE, FLOATS, check, expect, dtype
from fxirule import cast, quotient, container
from fxlanes import G, parameter, rounding, OVERFLOW

WORK = "IntermediateResultsDataTypeStr"
FRAC = "FractionDataTypeStr"


def axis(i, raw, count, source, grid, uniform):
    key = f"BreakpointsForDimension{i}"
    z, h = raw
    if h is None:
        knots = [parameter(x,grid,key) for x in z]
    else:
        gap = Fraction(h) * Fraction(2)**grid[2]
        check(gap.denominator==1 and gap < 1<<grid[1], key+"Spacing",
              f"Use a positive whole multiple of 2^({-grid[2]}) below 2^{grid[1]} quanta",
              "Simulink:blocks:LookupNdBreakpointsSpacingDoesNotFitInDerivedDatatype")
        start = parameter(z[0],grid,key+"FirstPoint")
        knots = [start+j*int(gap) for j in range(count)]
        check(knots[-1] < 1<<(grid[1]-grid[0]), key+"Spacing",
              "Reduce spacing or widen the breakpoint type", OVERFLOW)
    gaps = {y-x for x,y in zip(knots,knots[1:])}
    check(min(gaps)>0, key, "Increase spacing or breakpoint precision to separate converted knots", MERGE)
    check(not uniform or len(gaps)==1, "IndexSearchMethod", "Use Binary search for uneven converted knots")
    # Compare codes at the finer binary point, without converting one operand
    # to the other's range. Thus a knot opens the interval on its right.
    shift = source[2]-grid[2]
    return [x << max(shift,0) for x in knots], max(-shift,0)


def speed_plan(ts, grids, table, out, auto, last):
    s,w,f = table
    sign,width,frac = out
    two = len(ts)==2
    host = container(width)
    if not auto and two:
        hint = f"Use {WORK}={RULE!r} for automatic Speed (rounding may change)"
        if ts == grids and all(not a and n<=8 for a,n,_ in ts):
            check(frac<=f, "OutDataTypeStr", f"Use at most {f} fractional bits. "+hint)
        if w==32:
            check(width in (8,16,32), "OutDataTypeStr", "Use width 8, 16 or 32. "+hint)
    span = w if auto else w+frac-f
    if two and not auto:
        span = max(span,width)
    if not two and not auto and not grids[0][0] and w + host <= 28:
        # S16's unsigned breakpoint rule leaves the raised floor open
        # when the intermediate loses table bits. For narrow inputs the
        # recorded 9..15-bit table uses the output grid itself.
        # Automatic intermediate precision has its own rule below.
        bits = ts[0][1]
        floor = 32 - max(w, container(bits))
        if floor > span:
            narrow = bits <= 8 and 9 <= w <= 15
            check(frac >= f and w <= host and (not narrow or table == out),
                  FRAC, "The inherited fraction floor is unverified for this combination")
    if ts == grids and all(not a and n<=16 for a,n,_ in ts):
        c = max(container(t[1]) for t in ts)
        if auto:
            span = max(span,16 if two else 32-max(c,w+1))
        elif host+w<32:
            span = max(span,min(32-c,32-host+frac-f))
    places = max(0,min(span,31 if s and w==32 else 31+last))
    if not auto:
        mid = (sign,host,frac)
    elif w<=15:
        mid = (1,16,f+15-w) if two else (1,64,f+places)
    elif not s and w in (16,32):
        mid = table
    else:
        mid = (1,32,f+min(0,31-w))
    same = not s and mid==table
    magnitude = (same or w==32, same or (w if auto else width)==32)
    return mid, places, magnitude


def trace(b, ts, out, table, grids, mat, raw, data):
    check(b["ExtrapMethod"]=="Clip", "ExtrapMethod", "Use Clip with fixed operands", LINEAR)
    uniform = b["IndexSearchMethod"]=="Evenly spaced points"
    axes = [axis(i,r,n,t,g,uniform) for i,(r,n,t,g) in
            enumerate(zip(raw,(len(mat),len(mat[0])),ts,grids),1)]
    mat = [[parameter(v,table,"Table") for v in row] for row in mat]
    expect(b, "InterpMethod", POINT, "Nearest")
    nearest = b["InterpMethod"]=="Nearest"
    last = b["UseLastTableValue"]=="on"
    speed = b["InternalRulePriority"]=="Speed"
    auto = b[WORK]==RULE
    rnd, sat = rounding(b)
    two = len(ts)==2
    if nearest:
        for i,(t,g) in enumerate(zip(ts,grids),1):
            check(t==g,f"BreakpointsForDimension{i}DataTypeStr",
                  "For Nearest omit the breakpoint type to match its input",
                  "Simulink:blocks:PreLookupNearestUAndBpDataTypeMismatch")
    ft = dtype(b,FRAC,RULE,None)
    if ft:
        check(ft not in FLOATS and 0<=ft[2]<=32 and ft[1]<=32, FRAC, f"Use {RULE!r}")
        check(ft[2]<=ft[1]-ft[0]-int(not last), FRAC, "Reserve room for one or inherit the fraction",
              "Simulink:blocks:PreLookupFractionOverflow")
    work = None if auto else dtype(b,WORK,SAME,out)
    check(work not in FLOATS, WORK, f"Use {SAME!r}")
    s,w,f = table
    extended = not nearest and (not s or auto and speed)
    if nearest:
        mid, places = table, 0
    elif extended:
        check(speed, "InternalRulePriority", "Use Speed for unsigned tables or signed work with a signed table for Precision")
        expect(b,WORK,RULE,SAME)
        expect(b,FRAC,RULE)
        check(w<=32, "TableDataTypeStr", "Use at most 32 bits")
        check(out[1]<=32, "OutDataTypeStr", "Use at most 32 bits")
        mid, places, magnitude = speed_plan(ts,grids,table,out,auto,last)
    else:
        check(w<32, "TableDataTypeStr", f"Use a signed table of at most 31 bits or automatic Speed with {WORK}={RULE!r}")
        mid = (1,32,f+31-w) if auto else work
        check(mid[0] and mid[1]<=32, WORK, "Choose signed work through 32 bits, such as fixdt(1,32,8)")
        storage = container(mid[1])
        span = w-f+mid[2]
        check(speed or span<storage, WORK, "Precision needs a difference bit. Reduce working fractional length")
        if two:
            span = max(span,mid[1])
        if all(not a and n<=16 for a,n,_ in ts+grids):
            span = max(span,16)
        places = ft[2] if ft else min(31+last,span) if speed else 31+last
        check(ft or places>=1, FRAC, "Write fixdt(0,16,15) for the fraction")
    unit = 1<<places
    top = (1<<(ft[1]-ft[0]))-1 if ft else unit-int(extended and last and places in (8,16,32))

    def locate(x, axis):
        z, shift = axis
        x <<= shift
        if x>=z[-1] and (last or nearest):
            return len(z)-1,None
        i = min(len(z)-2,max(0,bisect_right(z,x)-1))
        gap = z[i+1]-z[i]
        dx = min(gap,max(0,x-z[i]))
        if nearest:
            return i+int(2*dx>=gap),None
        q = quotient(dx<<places,gap,rnd)
        check(not (speed and ft and q>top), FRAC, "Interior Speed carry. Use fixdt(0,16,15)")
        return i,min(q,top)

    def blend(a, b1, ratio, second=False):
        source_f = mid[2] if second else f
        delta = b1-a if ratio is not None else 0
        if extended:
            base = cast(a,source_f,mid,rnd,sat)
            if ratio is None:
                return base
            # Pass two reads host words, but the signed subtractor is sized
            # from the *declared* output width, even with saturation on.
            if second and not auto and not magnitude[1]:
                delta = cast(delta,0,(1,container(out[1]+1),0),"Floor",False)
            if second and s and w==32:
                delta = (-1 if delta<0 else 1)*(abs(delta)%(1<<31))
            term = delta*ratio
            down = magnitude[second] and term<0
            inc = cast(-term if down else term,source_f+places,mid,rnd,sat)
            return cast(base-inc if down else base+inc,mid[2],mid,rnd,sat)
        # Signed work retains sub-count bits in the difference. Check the
        # host range *before* masking, including that exact difference.
        shift = mid[2]-source_f
        scale = 1<<max(0,shift)
        den = 1<<max(0,-shift)
        limit = 1<<(storage-1)
        mode = "Floor" if rnd=="Simplest" else rnd
        base = G.fc._round_quot(a*scale,den,mode)
        down = second and speed and mid[1]==32 and delta<0
        term = delta*scale*(ratio or 0)
        inc = G.fc._round_quot(-term if down else term,den*unit,mode)
        if down:
            inc = -inc
        check(-limit*den<=delta*scale<=(limit-1)*den and
              all(-limit<=v<limit for v in (base,inc,base+inc)), WORK,
              "Aligned value exceeds signed storage. Reduce working fraction length or Table span")
        return base+inc

    def sample(xs):
        i,r = locate(xs[0],axes[0])
        j,q = locate(xs[1],axes[1]) if two else (0,None)
        if nearest:
            y = mat[i][j]
        else:
            def col(k):
                return blend(mat[i][k],mat[i+1][k] if r is not None else 0,r)
            y = col(j)
            if two:
                y = blend(y,col(j+1) if q is not None else 0,q,True)
        return cast(y,mid[2],out,rnd,sat)
    return [sample(xs) for xs in zip(*data)]
