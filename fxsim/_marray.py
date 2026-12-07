"""Two-dimensional MATLAB values. Data is in MATLAB linear (column-major) order."""
import math
import struct
from functools import lru_cache
import operator
from dataclasses import dataclass, replace
from fractions import Fraction
from functools import cached_property

from ._backend import FxError


class EmptyCharLiteral(str):
    """the '' literal: a 0x0 char (MATLAB), unlike the 1x0 char that functions such as sprintf return"""
    __slots__ = ()


EMPTY_CHAR_LITERAL = EmptyCharLiteral("")


def need(test, where, message=None):
    if not test:
        raise FxError("UNSUPPORTED", where, message or f"{where} not supported by fxsim")


LIMIT = 2000000


class BlockData:
    """Immutable chunked storage for copy-on-write updates to large MATLAB arrays."""
    width=256

    def __init__(self,blocks,count,facts=None):
        self.blocks=blocks
        self.count=count
        # per block: {predicate key: whether some element satisfies it}; a block's entries are kept only while the
        # block itself (an immutable tuple) is unchanged, so a cached answer always describes the block's values
        self.facts=facts if facts is not None else [{} for _ in blocks]

    def any(self,key,test):
        """Whether some element satisfies test; key names the test (the same key must always mean the same test)."""
        for block,known in zip(self.blocks,self.facts):
            if key not in known:
                known[key]=any(map(test,block))
            if known[key]:
                return True
        return False

    def __len__(self):
        return self.count

    def __iter__(self):
        return (v for block in self.blocks for v in block)

    def __getitem__(self,index):
        if isinstance(index,slice):
            return tuple(self[i] for i in range(*index.indices(self.count)))
        if index<0: index+=self.count
        return self.blocks[index//self.width][index%self.width]

    def __eq__(self,other):
        return len(self)==len(other) and all(x==y for x,y in zip(self,other))

    def __mul__(self,n):
        return tuple(self)*n

    @classmethod
    def update(cls,data,offsets,values):
        if len(data)<1024 or len(offsets)>len(data)//8:
            result=list(data)
            for i,v in zip(offsets,values): result[i]=v
            return tuple(result)
        blocks=list(data.blocks) if isinstance(data,cls) else [
            data[i:i+cls.width] for i in range(0,len(data),cls.width)]
        # unchanged blocks share their entries (what is known about an immutable block holds for every array that
        # holds it); a changed block gets an empty one below
        facts=list(data.facts) if isinstance(data,cls) else [{} for _ in blocks]
        changed={}
        for i,v in zip(offsets,values):
            j,k=divmod(i,cls.width)
            if j not in changed: changed[j]=list(blocks[j])
            changed[j][k]=v
        for j,items in changed.items():
            blocks[j]=tuple(items)
            facts[j]={}          # a changed block forgets what was known about it
        return cls(tuple(blocks),len(data),facts)


@dataclass(frozen=True)
class Array:
    rows: int
    cols: int
    data: tuple
    kind: object = "double"
    fimath: object = None

    def __post_init__(self):
        need(self.rows >= 0 and self.cols >= 0 and self.rows*self.cols == len(self.data)
             and len(self.data) <= LIMIT, "array dimensions")

    @cached_property
    def true_offsets(self):
        return tuple(i for i,v in enumerate(self.data) if v)

    def at(self, r, c):
        return self.data[c*self.rows+r]

    def transpose(self):
        return Array(self.cols, self.rows, tuple(self.at(i,j) for i in range(self.rows)
                                                for j in range(self.cols)), self.kind,self.fimath)


def scalar(x, kind="double"):
    return Array(1, 1, (float(x) if kind == "double" else x,), kind)


def number(x):
    need(isinstance(x, Array) and x.kind in ("double", "logical") and len(x.data)==1, "real scalar",
         "A scalar double or logical value is required here.")
    return x.data[0]


def integer(x):
    v = number(x)
    need(math.isfinite(v) and int(v) == v, "integer argument", "A finite integer-valued scalar is required here.")
    return int(v)


def grid(rows, cell=False):
    if not rows:
        return Array(0,0,(), "cell" if cell else "double")
    if cell:
        n = len(rows[0])
        need(all(len(r)==n for r in rows), "cell dimensions")
        return Array(len(rows), n, tuple(r[c] for c in range(n) for r in rows), "cell")
    if all(isinstance(v,str) for r in rows for v in r):
        need(len(rows)==1, "multirow character array")
        if rows[0] and all(isinstance(v, EmptyCharLiteral) for v in rows[0]):
            return EMPTY_CHAR_LITERAL   # MATLAB: ['' ''] and [x x] with x = '' are 0x0
        return "".join(rows[0])
    need(all(isinstance(v,Array) for r in rows for v in r), "mixed concatenation")
    # MATLAB: an empty double takes no part in concatenation next to non-empty values ([[]; 1 2] is [1 2],
    # [zeros(0,3); 5] is 5)
    def _null(v):
        return v.kind == "double" and not v.data and v.fimath is None
    if any(_null(v) for r in rows for v in r) and not all(_null(v) for r in rows for v in r):
        rows = [[v for v in r if not _null(v)] for r in rows]
        rows = [r for r in rows if r]
        # the dropped empty is still a double operand for the class: [[] true] is double, not logical
        if all(v.kind == "logical" for r in rows for v in r):
            rows = [[replace(v, kind="double", data=tuple(float(x) for x in v.data)) for v in r] for r in rows]
    # double next to logical is double (MATLAB's concatenation class rule)
    kinds_ = {v.kind for r in rows for v in r if v.fimath is None}
    if kinds_ == {"double", "logical"} and all(v.fimath is None for r in rows for v in r):
        rows = [[replace(v, kind="double", data=tuple(float(x) for x in v.data)) if v.kind == "logical" else v
                 for v in r] for r in rows]
    # Empty arrays have special concatenation rules. Keep their existing
    # refusal until the shape can be decided without the empty operands.
    if len(rows) == 1:
        row = rows[0]
        if (all(v.kind in ("double", "logical") and v.data for v in row)
                and any(v.rows != row[0].rows for v in row)):
            raise FxError("NATIVE_REJECTION", "horizontal concatenation", "Row counts must agree.",
                          native_id="MATLAB:catenate:dimensionMismatch")
    from . import _marith as ar
    fixed=[v for row in rows for v in row if ar.isfi(v)]
    if fixed and any(not ar.isfi(v) for row in rows for v in row):
        t=fixed[0]
        need(all(len(r)==1 for r in rows) and all((ar.isfi(v) and v.kind==t.kind and v.fimath==t.fimath)
             or (v.kind=="double" and all(k==0 for k in v.data)) for r in rows for v in r),
             "mixed fi concatenation")
        rows=[[v if ar.isfi(v) else ar.cast(v,t.kind,t.fimath) for v in row] for row in rows]
    kind = rows[0][0].kind
    fm=rows[0][0].fimath
    need(all((v.kind,v.fimath)==(kind,fm) for r in rows for v in r), "mixed array classes or fimath")
    if ar.isfi(rows[0][0]) and any(ar.complex_data(v) for r in rows for v in r):
        # a real fi next to a complex one: the whole array is complex (imaginary parts 0), as in MATLAB
        rows=[[v if ar.complex_data(v) else replace(v,data=tuple(ar.IQ(int(x),0) for x in v.data)) for v in r]
              for r in rows]
    tiles = []
    for row in rows:
        h = row[0].rows
        need(all(v.rows == h for v in row), "horizontal concatenation")
        tiles.append(Array(h,sum(v.cols for v in row),tuple(x for v in row for x in v.data),kind,fm))
    w = tiles[0].cols
    if any(v.cols != w for v in tiles):
        raise FxError("NATIVE_REJECTION", "vertical concatenation", "Column counts must agree.", native_id="MATLAB:catenate:dimensionMismatch")
    return Array(sum(v.rows for v in tiles),w,
                 tuple(v.at(i,j) for j in range(w) for v in tiles for i in range(v.rows)),kind,fm)


def sequence(a, step, b):
    # Accept grids whose endpoints and increments share an exactly representable
    # dyadic lattice. Leave MATLAB's tolerance/endpoint compensation to MATLAB.
    if all(isinstance(v, Array) and v.kind in ("double", "logical") for v in (a, step, b)):
        if any(len(v.data) > 1 for v in (a, step, b)):
            raise FxError("NATIVE_REJECTION", "colon", "Colon operands must be real scalars.",
                          native_id="MATLAB:colon:operandsNotRealScalar")
    first,delta,last=(Fraction.from_float(float(number(v))) for v in (a,step,b))
    unit=max(x.denominator for x in (first,delta,last))
    need(delta and max(abs(x*unit) for x in (first,delta,last))<=2**53
         and unit<=2**32, "colon range")
    count=max(0,int((last-first)//delta)+1)
    need(count<=LIMIT,"colon length")
    if count==0: return Array(1,0,())
    start=int(first*unit); stride=int(delta*unit)
    return Array(1,count,tuple((start+i*stride)/unit for i in range(count)))


def sequential_sum(values):
    total = 0.0
    for value in values:
        total += value
    return total


def sum_lane(values, count, *, strided=False):
    if (strided and count > 100) or (not strided and count > 65536):
        total = 0
        absolute = 0
        for v in values:
            need(isinstance(v,(float,int)) and math.isfinite(v) and int(v)==v,
                 "sum/mean long inexact lane")
            absolute += abs(int(v))
            need(absolute <= 2**53, "sum/mean long inexact lane")
            total += int(v)
        return float(total)
    if strided:
        return sequential_sum(values)
    if count < 44:
        return sequential_sum(values)
    totals = [0.0] * 4
    for i, value in enumerate(values):
        totals[i % 4] += value
    return sequential_sum(totals)


def _high_word(x):
    """Drop the low 32 significand bits of this binary64."""
    return struct.unpack(">d", struct.pack(">d", x)[:4] + bytes(4))[0]


def _positive_fractional_power(base, exponent):
    """Finite real branch, adapted from Sun fdlibm e_pow.c (see NOTICE)."""
    if exponent == 0.5:
        return math.sqrt(base)
    if base == 1.0:
        return 1.0
    frac, shift = math.frexp(base)
    x = frac * 2
    shift -= 1
    # Split log2(base) about one of the exactly representable centers 1 and 1.5.
    upper = struct.unpack(">I", struct.pack(">d", x)[:4])[0]
    use_three_halves = 0x3ff3988e < upper < 0x3ffbb67a
    if upper >= 0x3ffbb67a:
        x *= 0.5
        shift += 1
    center = 1.5 if use_three_halves else 1.0
    delta = x - center
    inv = 1.0 / (x + center)
    s = delta * inv
    sh = _high_word(s)
    den_hi = _high_word(x + center)
    den_lo = x - (den_hi - center)
    sl = inv * ((delta - sh*den_hi) - sh*den_lo)
    square = s*s
    log_coeffs = (0.5999999999999946, 0.4285714285785502, 0.33333332981837743,
                  0.272728123808534, 0.23066074577556175, 0.20697501780033842)
    poly = 0.0
    for c in reversed(log_coeffs):
        poly = c + square*poly
    tail = square*square*poly + sl*(sh+s)
    square = sh*sh
    th = _high_word(3.0 + square + tail)
    tl = tail - ((th - 3.0) - square)
    u = sh*th
    v = sl*th + tl*s
    ph = _high_word(u+v)
    pl = v - (ph-u)
    offset = 0.5849624872207642 if use_three_halves else 0.0
    offset_low = 1.350039202129749e-8 if use_three_halves else 0.0
    zh = 0.9617967009544373*ph
    zl = -7.028461650952758e-9*ph + pl*0.9617966939259756 + offset_low
    log_hi = _high_word(((zh+zl)+offset)+shift)
    log_lo = zl - (((log_hi-shift)-offset)-zh)
    eh = _high_word(exponent)
    prod_hi = eh*log_hi
    prod_lo = (exponent-eh)*log_hi + exponent*log_lo
    product = prod_hi + prod_lo
    need(-1022 < product < 1023, "power outside normal fractional range")
    scale = 0
    if abs(_high_word(product)) > 0.5:
        scale = int(math.copysign(math.floor(abs(product) + 0.5), product))
    prod_hi -= scale
    th = _high_word(prod_lo + prod_hi)
    u = th*0.6931471824645996
    v = (prod_lo-(th-prod_hi))*0.6931471805599453 - th*1.904654299957768e-9
    z = u+v
    rem = v-(z-u)
    t = z*z
    coeffs = (0.16666666666666602, -0.0027777777777015593, 6.613756321437934e-5,
              -1.6533902205465252e-6, 4.1381367970572385e-8)
    poly = 0.0
    for c in reversed(coeffs):
        poly = c + t*poly
    corr = z - t*poly
    ratio = (z*corr)/(corr-2) - (rem + z*rem)
    return math.ldexp(1.0-(ratio-z), scale)


def _power_of_two(sign, total):
    """sign * 2^total rounded to binary64; total is an integer or a half-integer."""
    if total != int(total):
        # 2^(j+1/2) = sqrt(2) * 2^j: math.sqrt is correctly rounded, the scaling is exact for normal results.
        whole = math.floor(total)
        if whole >= 1024:
            raise OverflowError("power result too large")
        if whole <= -1077:
            return math.copysign(0.0, sign)     # below a quarter of the smallest subnormal
        need(-1022 <= whole <= 1022, "power outside normal fractional range")
        return math.copysign(math.ldexp(math.sqrt(2.0), whole), sign)
    total = int(total)
    if total >= 1024:
        raise OverflowError("power result too large")
    if total <= -1075:
        # 2^-1075 is the tie between 0 and the smallest subnormal; it rounds to the even neighbour 0.
        return math.copysign(0.0, sign)
    return math.copysign(math.ldexp(1.0, total), sign)


def integer_power(base, n):
    """base^n for a finite real double base and an integer n, independent of the host libm: the exact rational
    value rounded once to the nearest binary64 (ties to even), with IEEE signs of zero and overflow raising
    OverflowError. Callers bound n for bases that are not powers of two (the rational has |n| * 53 bits)."""
    n = int(n)
    if n == 0:
        return 1.0
    if base == 0 or abs(base) == 1:
        return operator.pow(float(base), n)    # exact on every IEEE host (0^-n raises ZeroDivisionError)
    sign = -1.0 if base < 0 and n % 2 else 1.0
    fraction, shift = math.frexp(abs(base))
    if fraction == 0.5:
        return _power_of_two(sign, (shift - 1) * n)
    # Decide overflow and underflow before building the rational (|n| * 53 bits). The logarithm only places the
    # result far from the range limits; the margin covers any libm's last-bit error many times over.
    estimate = n * math.log2(abs(base))
    margin = 2 + abs(estimate) * 1e-9
    if estimate - margin >= 1024:
        raise OverflowError("power result too large")
    if estimate + margin <= -1076:
        return math.copysign(0.0, sign)
    need(abs(n) <= 4096, "power wide integer exponent")
    result = float(Fraction(base) ** n)
    return math.copysign(result, sign) if result == 0 else result


def power(base, exponent):
    need(not isinstance(exponent,complex), "power complex exponent")
    if isinstance(exponent, float) and exponent != exponent and not isinstance(base, complex):
        return math.nan   # MATLAB: 1^NaN is NaN (C pow gives 1)
    if isinstance(base,complex):
        need(exponent in (0,1,2), "power complex base")
    if exponent == 2:
        return base * base
    if isinstance(base, (int, float)) and isinstance(exponent, (int, float)) and math.isfinite(exponent):
        need(math.isfinite(base), "power nonfinite base")
        if exponent % 1 and base != 0:
            need(abs(exponent) < 2**31, "power large fractional exponent")
            if base > 0:
                return _positive_fractional_power(base, exponent)
            need(exponent % 1 == 0.5, "power negative base fractional exponent")
            need(abs(exponent) == 0.5 or math.frexp(-base)[0] == 0.5 and abs(exponent) <= 10,
                 "power negative base half-integer exponent")
            if abs(exponent) == 0.5:
                magnitude = math.sqrt(-base)
            else:
                magnitude = _power_of_two(1.0, (math.frexp(-base)[1] - 1) * abs(exponent))
            if exponent < 0:
                magnitude = 1.0 / magnitude
            imaginary = magnitude if exponent % 2 == 0.5 else -magnitude
            real = -0.0 if exponent > 0 and imaginary < 0 else 0.0
            return complex(real, imaginary)
        if abs(exponent) > 10 and abs(base) not in (0.0, 1.0):
            # Integral powers of two keep an exact significand even for large
            # exponents. Other wide powers have platform-dependent last bits.
            if math.frexp(abs(base))[0] != 0.5:
                need(abs(exponent) <= 64, "power wide integer exponent")
                exact = Fraction(base) ** int(exponent)
                result = float(exact)
                need(result == exact, "power wide integer exponent")
                return result
        # An integer exponent: the correctly rounded exact power. The host
        # pow differs by an ulp between platforms; MATLAB rounds the exact
        # value on both x86-64 and arm64 (0.89982799138752956^3).
        return integer_power(base, exponent)
    return operator.pow(base, exponent)


@lru_cache(maxsize=1)
def _recorded_dot_kernel():
    import ctypes
    import platform
    import sys
    if sys.platform == "darwin" and platform.machine() == "arm64":
        try:
            lib = ctypes.CDLL("/System/Library/Frameworks/Accelerate.framework/Accelerate")
            dot = lib.cblas_ddot
        except (OSError, AttributeError):
            return None
        ptr = ctypes.POINTER(ctypes.c_double)
        dot.argtypes = (ctypes.c_int, ptr, ctypes.c_int, ptr, ctypes.c_int)
        dot.restype = ctypes.c_double
        return dot
    return None


def exact_product_sum(left, right, max_overlap):
    if not left or not right:
        return True
    # With a common dyadic unit for each vector, the bound also covers every
    # partial sum, independent of the summation order.
    def bounds(values):
        ratios = [v.as_integer_ratio() for v in values if v]
        if not ratios:
            return 0, 0
        p = max(q.bit_length()-1 for _,q in ratios)
        largest = max(abs(n) << (p-(q.bit_length()-1)) for n,q in ratios)
        return largest, p
    if not all(isinstance(v,(int,float)) and math.isfinite(v) for seq in (left,right) for v in seq):
        return False
    if max_overlap == 1:
        return all(math.isfinite(a*b) for a in (min(left),max(left)) for b in (min(right),max(right)))
    a, p = bounds(left)
    b, q = bounds(right)
    return p+q <= 1074 and max_overlap*a*b <= 2**53


def real_dot(left, right):
    n = len(left)
    if n <= 50:
        # The odd leading term is consumed before adjacent pairs.
        start = n % 2
        total = left[0]*right[0] if start else 0.0
        for i in range(start,n,2):
            total += left[i]*right[i] + left[i+1]*right[i+1]
        return total
    kernel = _recorded_dot_kernel()
    if kernel is not None:
        import ctypes
        vector = ctypes.c_double*n
        return kernel(n,vector(*left),1,vector(*right),1)
    # Integer products and their sum can still be certified independent of order.
    need(all(float(x).is_integer() for v in (left,right) for x in v), "long real dot on this platform")
    products = [int(a)*int(b) for a,b in zip(left,right)]
    need(sum(map(abs,products)) <= 2**53, "long real dot exact integer range")
    return float(sum(products))


def arithmetic_result(rows, cols, data):
    # Arithmetic and indexing drop an all-zero imaginary channel.
    # Explicit complex construction and reshape preserve it.
    if any(isinstance(v, complex) for v in data) and all(v.imag == 0 for v in data):
        data = tuple(v.real for v in data)
    return Array(rows, cols, data)


def divide(x, y):
    if not isinstance(x, complex) and not isinstance(y, complex):
        return x / y
    a, b = x.real, x.imag
    c, d = y.real, y.imag
    # On either axis MATLAB division avoids creating a signed zero by
    # multiplying a nonzero component by zero.
    if d == 0:
        real = a / c if a or not b else 0.0
        return complex(real, b / c if b else 0.0)
    if c == 0:
        real = b / d if b or not a else 0.0
        return complex(real, -a / d if a else 0.0)
    if abs(c) == abs(d):
        real_weight = math.copysign(0.5, c)
        imag_weight = math.copysign(0.5, d)
        return complex((a*real_weight + b*imag_weight) / abs(c),
                       (b*real_weight - a*imag_weight) / abs(c))
    if abs(c) > abs(d):
        ratio = d / c
        denominator = c + d*ratio
        real, imag = a + b*ratio, b - a*ratio
    else:
        ratio = c / d
        denominator = d + c*ratio
        real, imag = a*ratio + b, b*ratio - a
    need(math.isfinite(denominator), "complex division range")
    return complex(real / denominator, imag / denominator)


def binary(op, a, b):
    need(isinstance(a,Array) and isinstance(b,Array) and a.kind in ("double","logical")
         and b.kind in ("double","logical"), op)
    comparison = op in ("==","~=","<",">","<=",">=")
    logical=op in ("&","|")
    if op == "^" and a.data and b.data and (
            a.rows != a.cols or b.rows != b.cols or (len(a.data) > 1 and len(b.data) > 1)):
        raise FxError("NATIVE_REJECTION", op, "Matrix power needs a scalar and a square matrix.",
                      native_id="MATLAB:mpower:notScalarAndSquareMatrix")
    if op == "-" and (a.rows != b.rows and 1 not in (a.rows, b.rows)
                      or a.cols != b.cols and 1 not in (a.cols, b.cols)):
        raise FxError("NATIVE_REJECTION", op, "Array dimensions are incompatible.",
                      native_id="MATLAB:sizeDimensionsMustMatch")
    need(comparison or logical or a.kind==b.kind=="double" or op==".*" or
         op=="+" and {a.kind,b.kind}=={"double","logical"}, op+" operand class",
         f"Operator {op!r} cannot combine {a.kind} and {b.kind} operands here.")
    if op == "*" and len(a.data)!=1 and len(b.data)!=1:
        if a.cols != b.rows:
            raise FxError("NATIVE_REJECTION", op, "Left column count must equal right row count.",
                          native_id="MATLAB:innerdim")
        need(a.rows*b.cols*max(1,a.cols)<=LIMIT, "matrix product")
        if a.rows == b.cols == 1:
            if all(not isinstance(x,complex) for v in (a,b) for x in v.data):
                return Array(1,1,(real_dot(a.data,b.data),))
            # The complex row-by-column path accumulates complex pairs.
            products = [x*y for x,y in zip(a.data,b.data)]
            while len(products) > 1:
                pairs = [products[k] + products[k+1] for k in range(0, len(products)-1, 2)]
                if len(products) % 2:
                    pairs.append(products[-1])
                products = pairs
            return arithmetic_result(1, 1, (products[0] if products else 0.0,))
        real = all(isinstance(v,(int,float)) for arr in (a,b) for v in arr.data)
        if real and a.rows == 1 and max(a.cols, b.cols) <= 5:
            return Array(1,b.cols,tuple(real_dot(a.data,b.data[j*b.rows:(j+1)*b.rows])
                                        for j in range(b.cols)))
        if max(a.rows, a.cols, b.cols) > 5:
            need(real and exact_product_sum(a.data,b.data,a.cols),
                 "matrix product inexact accumulation")
        return arithmetic_result(a.rows,b.cols,tuple(sequential_sum(a.at(i,k)*b.at(k,j) for k in range(a.cols))
                                        for j in range(b.cols) for i in range(a.rows)))
    if op=="\\" or op=="/" and len(b.data)!=1:
        from ._mplain import solve_small
        if op=="/":return solve_small(b,a.transpose(),transpose=True).transpose()
        if len(a.data)==1:return binary("/",b,a)
        return solve_small(a,b)
    if op in ("/","^"):
        need(len(b.data)==1 and (op!="/" or b.data[0]!=0), op)
        if op=="^":
            if a.rows == a.cols and len(a.data) > 1 and b.data[0] == 2:
                return binary("*", a, a)
            need(len(a.data)==1, "matrix power")
    if len(a.data)==1:
        rows,cols = b.rows,b.cols
        left,right = a.data*(rows*cols),b.data
    elif len(b.data)==1:
        rows,cols = a.rows,a.cols
        left,right = a.data,b.data*(rows*cols)
    else:
        if (a.rows,a.cols)==(b.rows,b.cols):
            rows,cols,left,right = a.rows,a.cols,a.data,b.data
        else:
            if (a.rows != b.rows and 1 not in (a.rows,b.rows)) or (a.cols != b.cols and 1 not in (a.cols,b.cols)):
                raise FxError("NATIVE_REJECTION", op, "Array dimensions are incompatible.", native_id="MATLAB:sizeDimensionsMustMatch")
            rows=a.rows if b.rows==1 else b.rows
            cols=a.cols if b.cols==1 else b.cols
            if rows*cols>LIMIT:
                from ._mouter import Outer
                return Outer.create(a,b,op)
            def expanded(v):
                return (v.at(0 if v.rows==1 else i,0 if v.cols==1 else j) for j in range(cols) for i in range(rows))
            left,right=expanded(a),expanded(b)
    fn = {"+":operator.add,"-":operator.sub,"*":operator.mul,".*":operator.mul,
          "/":divide,"./":divide,"^":power,".^":power,
          "&":lambda x,y:bool(x) and bool(y),"|":lambda x,y:bool(x) or bool(y),
          "==":operator.eq,"~=":operator.ne,"<":operator.lt,">":operator.gt,
          "<=":operator.le,">=":operator.ge}[op]
    if op == ".^" and len(a.data) > 1 and len(b.data) > 1:
        def vector_power(x, y):
            result = power(x, y)
            if isinstance(x,(int,float)) and x and isinstance(y,(int,float)) and y % 1 == 0 and abs(y) not in (0,1,2):
                magnitude = _positive_fractional_power(abs(x), y)
                need(abs(result) == magnitude, "elementwise power integer exponent")
            return result
        fn = vector_power
    if op in ("<", ">", "<=", ">="):
        relation = fn
        fn = lambda x, y: relation(x.real, y.real)
    if logical and any(isinstance(v, complex) for operand in (a, b) for v in operand.data):
        raise FxError("NATIVE_REJECTION", op, "Logical operators require real values.", native_id="MATLAB:math:mustBeReal")
    try:
        values = tuple(map(fn,left,right))
        if not comparison and not logical:
            try: valid=all(map(math.isfinite,values))
            except TypeError: valid=all(isinstance(v,(int,float,complex)) and math.isfinite(v.real) and math.isfinite(v.imag) for v in values)
            need(valid,op+" nonfinite or complex")
    except ArithmeticError:
        need(False, op+" numeric domain")
    if comparison or logical:
        return Array(rows,cols,values,"logical")
    return arithmetic_result(rows,cols,values)


ALL = object()


def selection(a, indexes):
    def offsets(k, size):
        if k is ALL:
            return range(size)
        if isinstance(k,Array) and k.kind=="logical":
            need(len(k.data)==size,"logical index shape")
            return k.true_offsets
        need(isinstance(k,Array) and k.kind=="double" and (not k.data or len(indexes)==1 or k.rows==1 or k.cols==1)
             and all(float(x).is_integer() and 1<=x<=size for x in k.data), "array index")
        return [int(x)-1 for x in k.data]
    if len(indexes)==1:
        k = indexes[0]
        where = offsets(k,len(a.data))
        if k is ALL:
            h,w = len(where),1
        elif k.kind=="logical":
            if (a.rows, a.cols) == (1, 1) and not where:
                h, w = 0, 0
            elif a.rows == 1 or (a.cols != 1 and k.rows == 1):
                h, w = 1, len(where)
            else:
                h, w = len(where), 1
        elif len(a.data)!=1 and (a.rows==1 or a.cols==1) and (k.rows==1 or k.cols==1):
            h,w = (1,len(where)) if a.rows==1 else (len(where),1)
        else:
            h,w = k.rows,k.cols
        return h,w,where
    need(len(indexes)==2, "index rank")
    rs,cs = offsets(indexes[0],a.rows),offsets(indexes[1],a.cols)
    return len(rs),len(cs),[c*a.rows+r for c in cs for r in rs]


def index(a, indexes, braces=False):
    char = isinstance(a,str)
    if char:
        a = Array(1,len(a),tuple(a),"char")
    need(isinstance(a,Array), "index target")
    if len(indexes)==1 and indexes[0] is ALL and not braces and not char:
        if a.kind=="double":
            return arithmetic_result(len(a.data),1,a.data)
        return Array(len(a.data),1,a.data,a.kind,a.fimath)
    try:
        h,w,off = selection(a,indexes)
    except FxError as err:
        if (err.where != "array index" or braces or a.kind != "double"
                or not a.data or len(indexes) not in (1, 2)):
            raise
        limits = (len(a.data),) if len(indexes) == 1 else (a.rows, a.cols)
        out_of_range = []
        for axis, (key, limit) in enumerate(zip(indexes, limits)):
            if (not isinstance(key, Array) or key.kind != "double" or len(key.data) != 1
                    or not isinstance(key.data[0], (float, int))
                    or not float(key.data[0]).is_integer() or key.data[0] < 1):
                raise
            if key.data[0] > limit:
                out_of_range.append(axis)
        if len(out_of_range) != 1:
            raise
        axis = out_of_range[0]
        limit = limits[axis]
        if len(indexes) == 1:
            raise FxError("NATIVE_REJECTION", "array index", 'Array index out of range: the index must not exceed {}.'.format(limit), native_id='MATLAB:badsubscript') from None
        if axis == 0:
            raise FxError("NATIVE_REJECTION", "array index", 'Array index in position 1 is out of range: it must not exceed {}.'.format(limit), native_id='MATLAB:badsubscript') from None
        raise FxError("NATIVE_REJECTION", "array index", 'Array index in position 2 is out of range: it must not exceed {}.'.format(limit), native_id='MATLAB:badsubscript') from None
    if braces:
        need(a.kind=="cell" and len(off)==1, "cell contents")
        return a.data[off[0]]
    values = tuple(map(a.data.__getitem__,off))
    if char:
        need(h==1, "character index shape")
        return "".join(values)
    if a.kind=="double":
        return arithmetic_result(h,w,values)
    return Array(h,w,values,a.kind,a.fimath)


def typed_equal(a,b):
    # isequal allows different numeric classes when all corresponding values agree.
    if isinstance(a, str) and isinstance(b, Array) and b.kind == "char":
        return (b.rows, b.cols) == (1, len(a)) and tuple(a) == b.data
    if isinstance(b, str) and isinstance(a, Array) and a.kind == "char":
        return typed_equal(b, a)
    # isequal compares values across classes: isequal('a', 97) is true (MATLAB)
    def _numeric(v):
        return isinstance(v, Array) and isinstance(v.kind, str) and v.fimath is None and (
            v.kind in ("double", "logical") or v.kind in ("int8", "int16", "int32", "int64", "uint8", "uint16", "uint32", "uint64"))
    if isinstance(a, str) and _numeric(b) or isinstance(b, str) and _numeric(a):
        s, v = (a, b) if isinstance(a, str) else (b, a)
        if isinstance(s, EmptyCharLiteral):   # MATLAB: the '' literal is 0x0 (equal to [] and zeros(0,0))
            return (v.rows, v.cols) == (0, 0)
        return (v.rows, v.cols) == (1, len(s)) and all(float(ord(c)) == x for c, x in zip(s, v.data))
    from . import _marith as _ar
    if isinstance(a, str) and isinstance(b, Array) and _ar.isfi(b) or isinstance(b, str) and isinstance(a, Array) and _ar.isfi(a):
        # MATLAB: isequal of a fi and a char stops with fixed:fi:operandMustBeNumeric
        raise FxError("NATIVE_REJECTION", "isequal", "Operands must be numeric.", native_id="fixed:fi:operandMustBeNumeric")
    if isinstance(a,Array) and isinstance(b,Array):
        if a.kind=="cell" or b.kind=="cell":
            return (a.kind==b.kind and (a.rows,a.cols)==(b.rows,b.cols)
                    and all(typed_equal(x,y) for x,y in zip(a.data,b.data)))
        if not isinstance(a.kind,str) or not isinstance(b.kind,str):
            need(a.kind==b.kind,"isequal mixed fi")
        # element by element with ==: NaN is never equal (a tuple compare treats the same NaN object as equal)
        return (a.rows,a.cols)==(b.rows,b.cols) and all(x==y for x,y in zip(a.data,b.data))
    return type(a)==type(b) and a==b
