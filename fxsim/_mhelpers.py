"""Numeric and array builtins shared by function and script execution."""
import math
import operator
import re
import cmath
import itertools
from dataclasses import replace
from functools import lru_cache

from ._backend import FxError
from . import _marith as ar, _pyfixed as fx
from ._marray import Array, LIMIT, binary, integer, need, number, scalar, sum_lane

MISSING = object()
INT = ar.INTEGER


def value_type(value):
    if isinstance(value, Array):
        return "embedded.fi" if ar.isfi(value) else value.kind
    if isinstance(value, str):
        return "char"
    if type(value) is dict:
        return "struct"
    from ._mbuild import Dataset, Series, SimOutput
    return {Dataset: "Simulink.SimulationData.Dataset", Series: "timeseries",
            SimOutput: "Simulink.SimulationOutput", fx._Math: "embedded.fimath"}.get(type(value), type(value).__name__)


def wide_literal(kind, node):
    if kind not in ("int64", "uint64"):
        return None
    # MATLAB: only a bare literal or a literal with a direct unary minus keeps its exact digits; int64(+N),
    # int64((N)) and int64(-(N)) round N to a double first
    sign = 1
    if node[0] == "unary" and node[1] == "-" and len(node) == 3:
        sign, node = -1, node[2]
    if node[0] == "number" and len(node) == 2 and node[1].isdigit():
        return clamp_int(sign * int(node[1]), kind)
    return None


def round_away(v):
    if isinstance(v,int):
        return v
    rem,whole=math.modf(v)
    return int(whole)+(1 if rem>=0.5 else -1 if rem<=-0.5 else 0)


@lru_cache(maxsize=8)
def bounds(kind):
    w=int(kind.lstrip("uint"))
    signed=kind.startswith("int")
    low=-(1<<(w-1)) if signed else 0
    high=(1<<(w-int(signed)))-1
    return low,high

def clamp_int(v,kind):
    low,high=bounds(kind)
    z=v if isinstance(v,int) else round_away(v)
    return low if z<low else high if z>high else z


def intbinary(op,a,b):
    ia,ib=(isinstance(v.kind,str) and INT.fullmatch(v.kind) for v in (a,b))
    kind=a.kind if ia else b.kind
    if op in ("<", ">", "<=", ">=", "==", "~=") and (ia and b.kind == "double" or ib and a.kind == "double"):
        if op not in ("==","~=") and ar.complex_data(b if ia else a):
            raise FxError("NATIVE_REJECTION", op, "Integer ordering requires real operands.", native_id="MATLAB:relop:complexIntegers")
        # Keep stored Python integers exact while using ordinary array expansion.
        return binary(op, replace(a,kind="double"), replace(b,kind="double"))
    if op == "*" and min(len(a.data), len(b.data)) > 1:   # MATLAB: checked before the class mix
        raise FxError("NATIVE_REJECTION", op, "Integer matrix multiplication requires a scalar operand.",
                      native_id="MATLAB:mtimes:integerNotSupported")
    if op in ("+", "-", "*", ".*") and a.kind != b.kind and (
            ia and ib or ia and b.kind == "double" and len(b.data) > 1
            or ib and a.kind == "double" and len(a.data) > 1):
        raise FxError("NATIVE_REJECTION", op, "Combine integers with the same class or a scalar double.",
                      native_id="MATLAB:mixedClasses")
    need(a.kind==b.kind or (not ia and a.kind=="double" and len(a.data)==1)
         or (not ib and b.kind=="double" and len(b.data)==1),"integer classes")
    if op == "*" and min(len(a.data), len(b.data)) > 1:
        raise FxError("NATIVE_REJECTION", op, "Integer matrix multiplication requires a scalar operand.",
                      native_id="MATLAB:mtimes:integerNotSupported")
    need(op!="*" or min(len(a.data),len(b.data))==1,"integer matrix product")
    need(len(a.data)==1 or len(b.data)==1 or (a.rows,a.cols)==(b.rows,b.cols),"integer shape")
    if op in ("/","./") and ia and not ib:
        from fractions import Fraction
        need(len(b.data)==1 and isinstance(b.data[0],(int,float)) and math.isfinite(b.data[0])
             and b.data[0]!=0, "integer division by scalar")
        divisor = Fraction(b.data[0])
        def rounded_quotient(v):
            if kind not in ("int64", "uint64"):
                quotient = float(v) / float(divisor)
                low, high = bounds(kind)
                return clamp_int(min(high, max(low, quotient)), kind)
            exact = Fraction(v) / divisor
            whole, rem = divmod(abs(exact.numerator), exact.denominator)
            rounded = whole + (2*rem >= exact.denominator)
            result = clamp_int(-rounded if exact < 0 else rounded, kind)
            if math.frexp(abs(float(divisor)))[0] != 0.5:
                need(abs(v) <= 2**53 and abs(exact) <= 2**53 and
                     result == clamp_int(float(v) / float(divisor), kind),
                     "64-bit integer division rounding")
            return result
        return replace(a,data=tuple(rounded_quotient(v) for v in a.data))
    if op in ("^",".^"):
        need(ia and not ib and len(a.data)==len(b.data)==1 and 0<=integer(b)<=128,"integer power")
        return Array(1,1,(clamp_int(a.data[0]**integer(b),kind),),kind)
    fn={"+":operator.add,"-":operator.sub,"*":operator.mul,".*":operator.mul,
        "<":operator.lt,">":operator.gt,"<=":operator.le,">=":operator.ge,"==":operator.eq,"~=":operator.ne}.get(op)
    need(fn is not None,"integer "+op)
    shape=b if len(a.data)==1 else a
    cmp=op in ("<",">","<=",">=","==","~=")
    if not cmp and (not ia or not ib) and not (a if not ia else b).data[0].is_integer():
        # Keep this path exact even around int64 limits.
        from fractions import Fraction
        conv=Fraction
    else:
        conv=(lambda x:x) if cmp else int
    double_class = conv is not int and not cmp and kind not in ("int64","uint64")
    def one(i):
        x,y=a.data[0 if len(a.data)==1 else i],b.data[0 if len(b.data)==1 else i]
        if double_class:
            # MATLAB: an 8- / 16- / 32-bit integer class with a double is computed in IEEE double, then rounded
            # half away from zero (int8(5)*0.7 is 3.5 in double, so 4; int64 keeps the exact 3.4999...)
            from fractions import Fraction
            r=Fraction(fn(float(x),float(y)))
            mag=(abs(r.numerator)*2+r.denominator)//(2*r.denominator)
            return clamp_int(-mag if r<0 else mag,kind)
        r=fn(conv(x),conv(y))
        if cmp: return r
        if kind in ("int64","uint64") and op in ("+","-") and not isinstance(r,int):
            # a 64-bit class plus / minus a non-integer double next to a tie: MATLAB's rounding there is not
            # established (int64(3)-(0.7-0.2) is 4 in MATLAB), so such a result is refused rather than guessed
            from fractions import Fraction
            gap=abs(abs(r)-int(abs(r))-Fraction(1,2))
            need(not (0<gap<=Fraction(1,2**30)), "integer "+op,
                 "a 64-bit integer %s a double whose exact result lies within 2^-30 of a half, but not on it: MATLAB's "
                 "rounding there is not reproduced" % ("plus" if op=="+" else "minus"))
        if not isinstance(r,int) and r.denominator!=1:
            mag=(abs(r.numerator)*2+r.denominator)//(2*r.denominator)
            r=-mag if r<0 else mag
        return clamp_int(int(r),kind)
    return Array(shape.rows,shape.cols,tuple(one(i) for i in range(len(shape.data))),"logical" if cmp else kind)


def dims(args):
    if len(args)==1 and isinstance(args[0],Array) and (args[0].rows,args[0].cols)==(1,2):
        args=[scalar(v) for v in args[0].data]
    need(len(args) in (1,2),"array dimensions")
    h,w=integer(args[0]),integer(args[-1])
    need(h>=0 and w>=0 and h*w<=LIMIT,"array dimensions")
    return h,w


def reduce_values(n,x,dimension=None):
    need(isinstance(x,Array) and x.kind!="cell" and x.data,n)
    if ar.isfi(x):
        need(n=="sum" and dimension is None,n+" fi")
        return ar.vsum(x)
    dim=dimension or (2 if x.rows==1 else 1)
    need(dim in (1,2),n+" dimension")
    shape=(1,x.cols) if dim==1 else (x.rows,1)
    seq=([x.at(r,c) for r in range(x.rows)] for c in range(x.cols)) if dim==1 else (
         [x.at(r,c) for c in range(x.cols)] for r in range(x.rows))
    fn={"sum":lambda q: sum_lane(q,len(q),strided=dim==2 and x.rows>1),"prod":lambda q: __import__("functools").reduce(lambda p,v: p*float(v), q, 1.0),"max":_nanmax_all,"min":_nanmin_all,"any":lambda q: any(v == v and v != 0 for v in q),"all":all}[n]   # MATLAB: any ignores NaN, all counts it as nonzero
    if (dim==1 and x.cols==1) or (dim==2 and x.rows==1):
        seq=(x.data,)
    kind="double" if n in ("sum","prod") else "logical" if n in ("any","all") else x.kind
    return Array(*shape,tuple(fn(v) for v in seq),kind)


def builtin(n,args):
    a=args
    x=a[0] if a else None
    if n=="sscanf":
        need(len(a)==2 and isinstance(x,str) and isinstance(a[1],str),n)
        m=re.fullmatch(r"([a-zA-Z]*)%d",a[1]); need(m,n)
        v=re.fullmatch(re.escape(m[1])+r"([+-]?[0-9]+)",x)
        return scalar(int(v[1])) if v else Array(0,0,())
    if n=="strcmp" and len(a)==2 and isinstance(x,str) and isinstance(a[1],Array) and a[1].kind=="cell":
        need(all(isinstance(v,str) for v in a[1].data),n)
        return replace(a[1],kind="logical",data=tuple(x==v for v in a[1].data))
    if n=="dec2bin":
        need(len(a)==2 and isinstance(x,Array) and x.kind=="double" and all(int(v)==v and v>=0 for v in x.data),n)
        w=integer(a[1]); need(1<=w<=64 and len(x.data)*w<=LIMIT and all(v<2**w for v in x.data),n)
        rows=[format(int(v),f"0{w}b") for v in x.data]
        return Array(len(rows),w,tuple(row[j] for j in range(w) for row in rows),"char")
    if n=="bin2dec":
        need(len(a)==1 and isinstance(x,Array) and x.kind=="char" and 1<=x.cols<=53 and all(v in ("0","1") for v in x.data),n)
        return Array(x.rows,1,tuple(float(int("".join(x.at(i,j) for j in range(x.cols)),2)) for i in range(x.rows)))
    if n=="fliplr":
        need(len(a)==1 and isinstance(x,Array),n)
        return replace(x,data=tuple(x.at(i,j) for j in reversed(range(x.cols)) for i in range(x.rows)))
    if n=="cumsum":
        need(len(a)==1 and isinstance(x,Array) and (x.rows==1 or x.cols==1)
             and isinstance(x.kind,str) and INT.fullmatch(x.kind),n)
        vals=tuple(itertools.accumulate(x.data))
        need(all(v==clamp_int(v,x.kind) for v in vals),n+" overflow")
        return replace(x,data=vals)
    if n=="idivide":
        need(len(a)==3 and isinstance(x,Array) and isinstance(a[1],Array) and x.kind==a[1].kind
             and INT.fullmatch(x.kind) and len(a[1].data)==1 and a[2] in ("fix","floor"),n)
        k=a[1].data[0]; need(k!=0,n)
        return replace(x,data=tuple(clamp_int(v//k if a[2]=="floor" else abs(v)//abs(k)*(-1 if (v<0)!=(k<0) else 1),x.kind) for v in x.data))
    if n in ("sign","abs") and isinstance(x,Array) and isinstance(x.kind,str) and INT.fullmatch(x.kind):
        need(len(a)==1,n)
        return replace(x,data=tuple(clamp_int(abs(v) if n=="abs" else (v>0)-(v<0),x.kind) for v in x.data))
    if n in ("char","lower"):
        need(len(a)==1 and isinstance(x,str),n)
        return x.lower() if n=="lower" and x else x   # (lower('') keeps the 0x0 literal, MATLAB)
    if n in ("strcmpi","contains","startsWith","strncmp"):
        need(len(a)==(3 if n=="strncmp" else 2) and all(isinstance(v,str) for v in a[:2]),n)
        y=a[1]
        if n=="strncmp":
            k=integer(a[2]); need(k>=0,n)
            flag=x[:k]==y[:k]
        else:
            flag={"strcmpi":x.lower()==y.lower(),"contains":y in x,"startsWith":x.startswith(y)}[n]
        return scalar(flag,"logical")
    if n=="isa":
        need(len(a)==2 and isinstance(a[1],str),n)
        kind="embedded.fi" if ar.isfi(x) else x.kind if isinstance(x,Array) else "char" if isinstance(x,str) else None
        need(kind is not None,n)
        integer_class = bool(INT.fullmatch(kind))
        floating_class = kind in ("single", "double")
        classes = {"integer": integer_class, "float": floating_class, "numeric": integer_class or floating_class}
        return scalar(kind == a[1] or classes.get(a[1], False), "logical")
    if n in ("zeros","ones","cell"):
        kind="cell" if n=="cell" else "double"
        if a and isinstance(a[-1],str):
            kind=a[-1]; need(n!="cell" and (kind=="double" or INT.fullmatch(kind)),n)
            a=a[:-1]
        h,w=dims(a)
        v=Array(0,0,()) if kind=="cell" else (float(n=="ones") if kind=="double" else int(n=="ones"))
        return Array(h,w,(v,)*(h*w),kind)
    if n=="repmat":
        need(len(a) in (2,3) and isinstance(x,Array),n)
        r,c=dims(a[1:])
        need(len(x.data)*r*c<=LIMIT,n)
        return Array(x.rows*r,x.cols*c,tuple(x.at(i%x.rows,j%x.cols) for j in range(x.cols*c)
                                                for i in range(x.rows*r)),x.kind,x.fimath)
    if INT.fullmatch(n):
        need(len(a)==1 and isinstance(x,Array) and x.kind!="cell",n)
        if ar.isfi(x):
            # Scale with integer arithmetic so raw 64-bit inputs do not lose bits.
            from fractions import Fraction
            f=x.kind.FractionLength
            vals=(Fraction(v,1<<f) if f>=0 else v<<-f for v in x.data)
            def convert(v):
                if isinstance(v,Fraction):
                    mag=(2*abs(v.numerator)+v.denominator)//(2*v.denominator)
                    v=-mag if v<0 else mag
                return clamp_int(v,n)
        else:
            vals=x.data
            convert=lambda v:clamp_int(v,n)
        return Array(x.rows,x.cols,tuple(convert(v) for v in vals),n)
    if n in ("min","max") and len(a)==2:
        y=a[1]
        if isinstance(x,Array) and isinstance(y,Array) and isinstance(x.kind,str) and isinstance(y.kind,str) and x.kind!=y.kind:
            if INT.fullmatch(x.kind) and INT.fullmatch(y.kind):
                raise FxError("NATIVE_REJECTION", n, "Both integer operands must have the same class.",
                              native_id="MATLAB:mixedClasses")
            i=x if INT.fullmatch(x.kind) else y
            d=y if i is x else x
            need(INT.fullmatch(i.kind) and d.kind=="double" and len(d.data)==1 and
                 d.data[0]==clamp_int(d.data[0],i.kind),n+" integer bound")
            v=replace(d,data=(int(d.data[0]),),kind=i.kind)
            x,y=(i,v) if i is x else (v,i)
        need(isinstance(x,Array) and isinstance(y,Array) and x.kind==y.kind and isinstance(x.kind,str)
             and x.kind!="cell" and (len(x.data)==1 or len(y.data)==1 or (x.rows,x.cols)==(y.rows,y.cols)),n)
        q=y if len(x.data)==1 else x
        fn=_nanmin if n=="min" else _nanmax
        return Array(q.rows,q.cols,tuple(fn(x.data[0 if len(x.data)==1 else i],y.data[0 if len(y.data)==1 else i])
                                        for i in range(len(q.data))),x.kind)
    if n in ("sum","prod","min","max","any","all"):
        need(len(a)==1 or len(a)==2 and n in ("sum","prod","any","all"),n)
        return reduce_values(n,x,integer(a[1]) if len(a)==2 else None)
    if n=="mod":
        need(len(a)==2 and all(isinstance(v,Array) for v in a),n)
        y=a[1]
        if isinstance(x.kind,str) and INT.fullmatch(x.kind):
            need(len(y.data)==1 and (y.kind==x.kind or y.kind=="double") and y.data[0]!=0
                 and y.data[0]==clamp_int(y.data[0],x.kind),n)
            return replace(x,data=tuple(v%int(y.data[0]) for v in x.data))
        need(x.kind==y.kind=="double",n)
        need(len(y.data)==1 and y.data[0]!=0 and all(v.is_integer() and abs(v)<=2**53 for v in (*x.data,*y.data)),n)
        return replace(x,data=tuple(v%y.data[0] for v in x.data))
    if n=="ceil" and len(a)==1 and isinstance(x,Array) and x.kind=="double":
        def rounded(v):
            need(isinstance(v,(int,float)),n)
            if not math.isfinite(v):
                return v
            return math.copysign(float(abs(math.ceil(v))),v)
        return replace(x,data=tuple(rounded(v) for v in x.data))
    if n in ("sin","cos","exp","sqrt","atan","log2","sign"):
        if len(a)!=1 or not isinstance(x,Array) or x.kind!="double":
            received = ", ".join(map(value_type, a)) or "no arguments"
            raise FxError("UNSUPPORTED", n, f"{n} requires one double array in this batch interface. "
                                            f"Received {received}.")
        # MATLAB: sign(NaN) is NaN; sqrt(-0) is +0
        fn=(lambda v:v if v!=v else (v>0)-(v<0)) if n=="sign" else (lambda v:math.sqrt(v)+0.0) if n=="sqrt" else getattr(math,n)
        return replace(x,data=tuple(cmath.exp(v) if isinstance(v,complex) and n=="exp" else float(fn(v)) for v in x.data))
    if n in ("real","imag"):
        need(len(a)==1 and isinstance(x,Array) and x.kind!="cell",n)
        data=tuple(getattr(v,n) for v in x.data)
        return replace(x,data=data)
    if n=="bitshift" and isinstance(x,Array) and isinstance(x.kind,str) and INT.fullmatch(x.kind):
        need(len(a)==2,n)
        k=integer(a[1]); w=int(x.kind.lstrip("uint"))
        need(abs(k)<=w,n)
        def shift(v):
            if k<0: return v>>-k
            z=(v<<k)% (1<<w)
            return z-(1<<w) if x.kind.startswith("int") and z>>(w-1) else z
        return replace(x,data=tuple(shift(v) for v in x.data))
    if n=="error":
        need(len(a)==1 and isinstance(x,str),n)
        raise FxError("MATLAB_ERROR","error",x,native_id="")   # MATLAB: error('msg') has an empty identifier
    return MISSING


def _nanmin(a, b):
    """MATLAB min of two values: one NaN operand gives the other one; two NaN operands give the first, payload and
    all (MATLAB)."""
    if isinstance(a, float) and math.isnan(a):
        return a if isinstance(b, float) and math.isnan(b) else b
    if isinstance(b, float) and math.isnan(b):
        return a
    return min(a, b)


def _nanmax(a, b):
    if isinstance(a, float) and math.isnan(a):
        return a if isinstance(b, float) and math.isnan(b) else b
    if isinstance(b, float) and math.isnan(b):
        return a
    return max(a, b)


def _nanmax_all(q):
    """MATLAB max of a vector: NaN values are skipped (NaN only when all are NaN)."""
    vals = [v for v in q if not (isinstance(v, float) and math.isnan(v))]
    return max(vals) if vals else max(q)


def _nanmin_all(q):
    vals = [v for v in q if not (isinstance(v, float) and math.isnan(v))]
    return min(vals) if vals else min(q)
