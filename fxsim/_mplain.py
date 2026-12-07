"""Double-precision helper operations for batch scripts."""
import bisect
import cmath
import itertools
import math
from dataclasses import replace

from ._marray import Array, LIMIT, exact_product_sum, integer, need, sequential_sum, sum_lane


def axis(x, arg):
    dim = integer(arg) if arg is not None else (2 if x.rows == 1 else 1)
    need(dim in (1, 2), "dimension")
    return dim


def lanes(x, dim):
    if dim == 1:
        for col in range(x.cols):
            yield range(col * x.rows, (col + 1) * x.rows)
    else:
        for row in range(x.rows):
            yield range(row, len(x.data), x.rows)


def numeric(x, name):
    need(isinstance(x, Array) and x.kind == "double", name)
    return x


def vector(x, name):
    numeric(x, name)
    need(x.data and (x.rows == 1 or x.cols == 1), name)


def shaped(values, row, kind="double"):
    data = tuple(values)
    return Array(1, len(data), data, kind) if row else Array(len(data), 1, data, kind)


def log_value(name, v):
    if not isinstance(v,complex) and math.isnan(v):return math.nan
    if v == 0:
        return -math.inf
    if not isinstance(v, complex) and v >= 0:
        if name == "log10" and math.isfinite(v):
            # Split the binary exponent contribution before adding the
            # mantissa term; rounding the entire natural logarithm first
            # loses the low term on some supported positive real inputs.
            fraction, exponent = math.frexp(v)
            if exponent > 0:
                fraction *= 2
                exponent -= 1
            high = 0.301029995663611771306
            low = 3.69423907715893078616e-13
            mantissa = 0.434294481903251816668 * math.log(fraction)
            return exponent*high + (exponent*low + mantissa)
        return getattr(math, name)(v)
    if name == "log2":
        return cmath.log(v) / math.log(2)
    return getattr(cmath, name)(v)


def frequency_response(args, outputs):
    need(2 <= len(args) <= 4 and outputs in (1,2), "freqz")
    b, a = args[:2]
    vector(b, "freqz numerator")
    vector(a, "freqz denominator")
    need(a.data[0] != 0, "freqz denominator")
    grid = args[2] if len(args)>2 else Array(1,1,(512.0,))
    vector(grid, "freqz grid")
    fs = None
    if len(args)==4:
        numeric(args[3], "freqz sample rate")
        need(len(args[3].data)==1, "freqz sample rate")
        fs = args[3].data[0]
        need(isinstance(fs,(int,float)) and math.isfinite(fs) and fs>0, "freqz sample rate")
    if len(grid.data)==1:
        n = integer(grid)
        need(0<n<=LIMIT, "freqz count")
        limit = math.pi if fs is None else fs / 2
        end = limit - limit/n
        need(math.isfinite(end * (n-1)), "freqz grid range")
        w = (0.0,) if n == 1 else tuple((k*end)/(n-1) for k in range(n-1)) + (end,)
    else:
        w = tuple(grid.data)
        need(all(isinstance(v,(int,float)) and math.isfinite(v) for v in w), "freqz grid")
    need(len(b.data)==len(a.data)==1 and all(isinstance(v,(int,float)) and math.isfinite(v)
         for v in (b.data[0],a.data[0])), "freqz frequency-dependent transfer function")
    gain = b.data[0] / a.data[0]
    need(math.isfinite(gain), "freqz gain")
    response = (gain,) * len(w)
    row = len(grid.data) > 1 and grid.rows == 1
    h = shaped(response, row)
    return (h, shaped(w, row)) if outputs == 2 else h


def builtin(name, a, outputs):
    if name == "realmin":
        need(not a and outputs == 1, name)
        return Array(1, 1, (float.fromhex("0x1p-1022"),))
    if name == "linspace":
        need(len(a) == 3 and outputs == 1, name,
             f"linspace requires three inputs and one output here. Received {len(a)} input(s) and {outputs} output(s).")
        start, stop, count = a
        need(all(isinstance(v, Array) and v.kind == "double" and len(v.data) == 1 for v in a), name,
             "linspace requires scalar double arguments here.")
        first, last = start.data[0], stop.data[0]
        n = integer(count)
        need(isinstance(last, (int, float)) and math.isfinite(last) and first == 0 and
             math.copysign(1, first) > 0 and 1 <= n <= LIMIT and math.isfinite(last*n), name,
             f"linspace requires positive zero as the start, a finite real stop, a count in 1..{LIMIT}, "
             "and a finite stop times count.")
        if n == 1:
            return shaped([last], True)
        return shaped([first, *(k*last/(n-1) for k in range(1, n-1)), last], True)
    if name == "mat2str":
        need(len(a) == 1 and outputs == 1, name,
             f"mat2str takes one input and returns one output here. Received {len(a)} input(s) and {outputs} output(s).")
        x = a[0]
        need(isinstance(x, Array) and x.kind == "double", name, "mat2str requires a double array here.")
        need(all(isinstance(v, (int, float)) and v == int(v) and abs(v) < 10**14
                 and (v or math.copysign(1, v) > 0) for v in x.data), "mat2str real integer matrix",
             "mat2str requires real integer entries of magnitude below 1e14 and excludes negative zero.")
        if len(x.data) == 1:
            return str(int(x.data[0]))
        if not x.data and (x.rows, x.cols) != (0, 0):
            return "zeros(%d,%d)" % (x.rows, x.cols)   # MATLAB: mat2str(zeros(1,0)) is 'zeros(1,0)'
        rows = (" ".join(str(int(x.at(i, j))) for j in range(x.cols)) for i in range(x.rows))
        return "[" + (";".join(rows) if x.data else "") + "]"
    if name == "flipud":
        need(len(a) == 1 and outputs == 1, name)
        x = numeric(a[0], name)
        return replace(x, data=tuple(x.at(i, j) for j in range(x.cols) for i in reversed(range(x.rows))))
    if name in ("min", "max") and len(a) == 3:
        x, empty, dim = a
        need(outputs == 1 and isinstance(empty, Array) and empty.kind == "double" and
             (empty.rows, empty.cols) == (0, 0), name)
        numeric(x, name)
        need(x.data and all(isinstance(v, (int, float)) and math.isfinite(v) and
             (v or math.copysign(1, v) > 0) for v in x.data), name + " finite reduction")
        from ._mhelpers import reduce_values
        return reduce_values(name, x, axis(x, dim))
    if name=="diff" and len(a)==1 and outputs==1:
        x=a[0]
        vector(x,name)
        if len(x.data) == 1:
            return Array(0,0,())
        values=tuple(x.data[i+1]-x.data[i] for i in range(len(x.data)-1))
        return shaped(values,x.rows==1)
    if name=="freqz":
        return frequency_response(a,outputs)
    x = a[0] if a else None
    if name in ("hypot","atan2"):
        need(len(a)==2 and outputs==1,name)
        y=a[1]
        numeric(x,name); numeric(y,name)
        need(not any(isinstance(v,complex) for z in a for v in z.data),name)
        need((x.rows,x.cols)==(y.rows,y.cols) or len(x.data)==1 or len(y.data)==1,name+" shape")
        shape=y if len(x.data)==1 else x
        def values(z):
            return itertools.repeat(z.data[0],len(shape.data)) if len(z.data)==1 else z.data
        def atan2(yv, xv):
            r = math.atan2(yv, xv)
            if r == 0 and math.copysign(1.0, r) < 0:
                # MATLAB: atan2(-0,0) is +0; other signed-zero inputs are not supported yet
                need(xv == 0, "atan2 of a signed zero")
                return 0.0
            return r
        fn = atan2 if name == "atan2" else math.hypot
        return replace(shape,data=tuple(map(fn,values(x),values(y))))
    if name=="bitsra" and isinstance(x,Array) and isinstance(x.kind,str) and x.kind.startswith(("uint","int")):
        need(len(a)==2 and outputs==1,name)
        k=integer(a[1])
        need(0<=k<=int(x.kind.lstrip("uint")),name)
        return replace(x,data=tuple(i>>k for i in x.data))
    if name in ("log", "log2", "log10"):
        need(len(a) == 1 and (outputs == 1 or name=="log2" and outputs==2), name)
        numeric(x, name)
        if outputs==2:
            need(all(isinstance(v,(float,int)) and math.isfinite(v) for v in x.data),name)
            pairs=tuple(map(math.frexp,x.data))
            return replace(x,data=tuple(v[0] for v in pairs)),replace(x,data=tuple(float(v[1]) for v in pairs))
        return replace(x, data=tuple(log_value(name, v) for v in x.data))
    if name == "find":
        need(1 <= len(a) <= 3 and outputs in (1, 2, 3), name)
        need(isinstance(x, Array) and (x.kind in ("logical", "double") or
             isinstance(x.kind, str) and x.kind.startswith(("int", "uint"))), name)
        k = integer(a[1]) if len(a) > 1 else len(x.data)
        direction = a[2] if len(a) == 3 else "first"
        need(k >= 0 and direction in ("first", "last"), name)
        indices = range(len(x.data))
        if direction == "last":
            indices = reversed(indices)
        hits = list(itertools.islice((i for i in indices if x.data[i]), min(k,len(x.data))))
        if direction == "last":
            hits.reverse()
        def pack(values, kind="double"):
            if not hits and ((x.rows, x.cols) in ((1, 1), (0, 0))):
                return Array(0, 0, (), kind)
            return shaped(values, x.rows == 1, kind)
        if outputs == 1:
            return pack(float(i + 1) for i in hits)
        rc = pack(float(i % x.rows + 1) for i in hits), pack(float(i // x.rows + 1) for i in hits)
        return rc if outputs == 2 else (*rc, pack((x.data[i] for i in hits), x.kind))
    if name == "mean" or name == "cumsum" and isinstance(x, Array) and x.kind == "double":
        need(len(a) in (1, 2) and outputs == 1, name)
        need(isinstance(x, Array) and x.kind in ("double", "logical"), name)
        if name == "mean" and len(a)==1 and (x.rows,x.cols)==(0,0):
            return Array(1,1,(math.nan,))
        dim = axis(x, a[1] if len(a) == 2 else None)
        if name == "mean":
            values = tuple(sum_lane((x.data[i] for i in ix),len(ix),strided=dim==2 and x.rows>1) / len(ix) if ix else math.nan for ix in lanes(x, dim))
            return Array(1, x.cols, values) if dim == 1 else Array(x.rows, 1, values)
        result = list(x.data)
        for ix in lanes(x, dim):
            total = 0.
            for i in ix:
                total += x.data[i]
                result[i] = total
        return replace(x, data=tuple(result))
    if name == "conv":
        need(len(a) in (2, 3) and outputs == 1, name)
        y = a[1]
        vector(x, name)
        vector(y, name)
        mode = a[2] if len(a) == 3 else "full"
        need(mode in ("full", "same", "valid"), name)
        n, m = len(x.data), len(y.data)
        need(n + m - 1 <= LIMIT, "convolution size")
        start, count = {"full": (0, n+m-1), "same": (m//2, n), "valid": (m-1,max(0,n-m+1))}[mode]
        need(not count or exact_product_sum(x.data, y.data, min(n, m)),
             "conv inexact accumulation")
        def element(k):
            return sequential_sum(x.data[i]*y.data[k-i] for i in range(max(0,k-m+1), min(k+1,n)))
        return shaped((element(k) for k in range(start,start+count)),
                      (x.cols != 1 or y.cols != 1) if mode == "full" else x.rows == 1)
    if name == "filter":
        need(len(a) == 3 and outputs == 1, name)
        b, den, signal = a
        vector(b, name)
        vector(den, name)
        numeric(signal, name)
        need(den.data[0] != 0, name)
        length = max(len(b.data),len(den.data))
        def coefficients(v):
            return [c/den.data[0] for c in v.data] + [0.]*(length - len(v.data))
        bn, an = coefficients(b), coefficients(den)
        result = [0.] * len(signal.data)
        for ix in lanes(signal, axis(signal, None)):
            state = [0.] * length
            for i in ix:
                v = signal.data[i]
                y = bn[0]*v + state[0]
                for j in range(1,length):
                    state[j-1] = (bn[j]*v + state[j]) - an[j]*y
                result[i] = y
        return replace(signal,data=tuple(result))
    if name == "histcounts":
        need(len(a) == 2 and outputs == 1, name)
        values, edges = a
        numeric(values, name)
        vector(edges, name)
        need(len(edges.data) >= 2 and all(isinstance(v, (float,int)) for v in edges.data)
             and all(lo < hi for lo, hi in zip(edges.data, edges.data[1:])), "histcounts edges")
        counts = [0.0] * (len(edges.data)-1)
        for v in values.data:
            need(isinstance(v, (float, int)), "histcounts real values")
            if edges.data[0] <= v <= edges.data[-1]:
                index = min(len(counts)-1, bisect.bisect_right(edges.data, v)-1)
                counts[index] += 1
        return shaped(counts, True)
    if name == "histc":
        need(len(a)==2 and outputs==1, name)
        vector(x,name)
        edges=a[1]
        vector(edges,name)
        need(all(not isinstance(v,complex) and not math.isnan(v) for v in edges.data) and
             all(b>a for a,b in zip(edges.data,edges.data[1:])),name)
        counts=[0.]*len(edges.data)
        for v in x.data:
            if edges.data[0] <= v <= edges.data[-1]:
                counts[bisect.bisect_right(edges.data,v)-1]+=1.
        return shaped(counts,x.rows==1)
    return None


def solve_small(a,b,transpose=False):
    """Solve well-conditioned real two-equation systems by partial pivoting."""
    numeric(a,"left division")
    numeric(b,"left division")
    need(a.rows==a.cols==b.rows==2 and b.cols>0,"left division dimensions")
    need(all(isinstance(v,(int,float)) and math.isfinite(v) for x in (a,b) for v in x.data),"left division inputs")
    threshold=max(map(abs,a.data))*math.sqrt(math.ulp(1.))
    if not transpose and a.at(0,1) == 0 and a.at(1,0) != 0:
        diagonal, lower, _, last = a.data
        need(min(abs(diagonal), abs(last)) > threshold, "left division condition")
        values = []
        for j in range(b.cols):
            first = b.at(0,j) / diagonal
            second = (b.at(1,j) - lower * first) / last
            need(math.isfinite(first) and math.isfinite(second), "left division result")
            values.extend((first,second))
        return Array(2,b.cols,tuple(values))
    p,q=(1,0) if abs(a.at(1,0))>abs(a.at(0,0)) else (0,1)
    u,v=a.at(p,0),a.at(p,1)
    need(abs(u)>threshold,"left division condition")
    multiplier=a.at(q,0)/u
    pivot=a.at(q,1)-multiplier*v
    need(math.isfinite(pivot) and abs(pivot)>threshold,"left division condition")
    answer=[]
    for j in range(b.cols):
        if transpose:
            # Solve U' then L' with the original divisor's pivot order.
            first = b.at(0,j)/u
            second = (b.at(1,j)-v*first)/pivot
            first -= multiplier*second
            x,y = (first,second) if p==0 else (second,first)
        else:
            y=(b.at(q,j)-multiplier*b.at(p,j))/pivot
            x=(b.at(p,j)-v*y)/u
        need(math.isfinite(x) and math.isfinite(y),"left division result")
        answer.extend((x,y))
    return Array(2,b.cols,tuple(answer))
