"""Binary-point arithmetic for the MATLAB batch facade, backed by the engine core."""
from dataclasses import dataclass,replace
from ._backend import FxError,options
from functools import lru_cache
import itertools
from . import _mkernel
import math
import operator
import re

from . import _fixed as base, _pyfixed as fx
from ._marray import Array, BlockData, LIMIT, integer, need, scalar

OPS = {"+":"add", "-":"sub", "*":"mul", ".*":"mul", "==":"eq", "~=":"ne",
       "<":"lt", ">":"gt", "<=":"le", ">=":"ge"}
CMPS = {"eq","ne","lt","gt","le","ge"}
INTEGER = re.compile(r"u?int(?:8|16|32|64)$")


class ZeroCode(int):
    """A stored zero whose floating-point sign matters only on conversion."""


NEGATIVE_ZERO = ZeroCode(0)
UNRESOLVED_ZERO = ZeroCode(0)


def floating_code(code, exponent):
    if code is NEGATIVE_ZERO:
        return -0.0
    need(not isinstance(code, ZeroCode), "fi signed zero",
         "The stored integer is zero, but its floating-point sign after this operation is unresolved.")
    return math.ldexp(code, exponent)


def has_zero_sign(x):
    return any(isinstance(v, ZeroCode) for v in x.data)


# A sum rounded to 0 from below may be -0 in MATLAB, like a zero product with a negative operand.
# These two, together with subscripted assignment with Round or into an unsigned target (zero_sign below), form
# the documented sign-of-zero known difference: fxsim gives +0 where MATLAB may give -0. Not refused (refusing
# them would turn away common code). Off.
SUM_ZERO_SIGN_REFUSAL = False


def sum_zero_risk(exact, result_fl, rm):
    """a fi sum whose exact value is negative and whose result code is 0: MATLAB may report -0 only when the sum
    precision ROUNDS the value to 0 (|exact| below one result step and a rounding that goes toward 0; KeepMSB
    Ceiling -0, SpecifyPrecision Ceiling at -0.5 +0, so the sign is left unresolved). Floor never rounds a negative
    value to 0, and a 0 reached by saturation (|exact| of a step or more) is +0 (as for casts)."""
    from fractions import Fraction
    if exact >= 0:
        return False
    q = exact * (Fraction(2) ** result_fl)   # in result steps
    if q <= -1:
        return False
    return {"Floor": False, "Ceiling": True, "Zero": True, "Round": q > Fraction(-1, 2),
            "Convergent": q >= Fraction(-1, 2), "Nearest": q >= Fraction(-1, 2)}.get(rm, True)


def _negative_zero_risk(i, inputs, operation, result_fl=None, rm=None):
    """a zero result whose sign MATLAB may report as -0: a sum below 0 that the sum precision rounds to 0 (see
    sum_zero_risk) is answered +0 (MATLAB may give -0), and zero products with a negative operand are +0 here (MATLAB -0):
    both are the documented sign-of-zero difference, not refused."""
    if operation not in ("add", "sub") or len(inputs) != 2 or result_fl is None:
        return False
    ops = [x.data[0 if len(x.data) == 1 else i] for x in inputs]
    if not all(type(v) is int for v in ops):
        return False
    from fractions import Fraction
    a_, b_ = (Fraction(v) / (Fraction(2) ** x.kind.FractionLength) for v, x in zip(ops, inputs))
    return sum_zero_risk(a_ + b_ if operation == "add" else a_ - b_, result_fl, rm)


def transformed_codes(codes, *inputs, operation=None, result_fl=None, rm=None):
    # Preserve exact stored words. Delay an unresolved sign until a caller
    # actually asks for floating-point values; selection and comparison can
    # continue using ordinary integer semantics.
    if SUM_ZERO_SIGN_REFUSAL and 0 in codes and operation in ("add", "sub") and result_fl is not None and not any(has_zero_sign(x) for x in inputs):
        return tuple(UNRESOLVED_ZERO if type(v) is int and v == 0 and _negative_zero_risk(i, inputs, operation, result_fl, rm)
                     else v for i, v in enumerate(codes))
    if 0 not in codes or not any(has_zero_sign(x) for x in inputs):
        return codes
    def result(i, value):
        if value != 0:
            return value
        operands = [x.data[0 if len(x.data) == 1 else i] for x in inputs]
        if not any(isinstance(v, ZeroCode) for v in operands):
            return value
        if operation == "neg" and operands[0] == 0:
            return 0
        if operation == "add" and all(v == 0 for v in operands) and any(type(v) is int for v in operands):
            return 0
        return UNRESOLVED_ZERO
    return tuple(result(i,v) for i,v in enumerate(codes))


@dataclass(frozen=True)
class IQ:
    real: int
    imag: int


def _complex_or_iq(v):
    return isinstance(v,(complex,IQ))


def _complex(v):
    return isinstance(v,complex)


def complex_data(x):
    test=_complex_or_iq if isfi(x) else _complex
    if isinstance(x.data,BlockData):   # large arrays: a block's answer is kept until that block changes
        return x.data.any(test.__name__,test)
    return any(map(test,x.data))


def combine(x,y, *, stored_imaginary=False):
    need(isinstance(x,Array) and isinstance(y,Array) and x.kind==y.kind and x.fimath==y.fimath
         and (x.rows,x.cols)==(y.rows,y.cols) and not complex_data(x) and not complex_data(y),"complex")
    need(isfi(x) or x.kind=="double","complex input type")
    ctor=IQ if isfi(x) else complex
    # complex(fi,fi) inserts the imaginary stored words, which have no zero sign.
    imag = map(int,y.data) if stored_imaginary and isfi(y) else y.data
    return replace(x,data=tuple(ctor(r,i) for r,i in zip(x.data,imag)))


def component(x,attr):
    return replace(x,data=tuple(getattr(v,attr) for v in x.data))


def isfi(a):
    return isinstance(a, Array) and isinstance(a.kind, base.numerictype)


def fmarg(v):
    return integer(v) if isinstance(v, Array) else v


def make_fimath(args, inherited=None):
    if args and isinstance(args[0], fx._Math):
        inherited = None
    base = (inherited,) if inherited is not None else ()
    return fx.fimath(*base, *(fmarg(v) for v in args))


@lru_cache(maxsize=512)
def mathopts(fm):
    return (fm or fx._Math()).record()


def zero_sign(s, drop, rm, target_signed, wl, context):
    """sign of a fi-to-fi cast whose result code is 0 (source code s, drop fraction bits), from MATLAB results:
    'neg' (-0), 'pos' (+0) or 'unresolved' (refused when observed). Only a negative value within one target step
    of 0 that the rounding itself takes to 0 can be -0: Floor, Round at -0.5 and below, Convergent below -0.5 round
    to -1 and the 0 comes from saturation or wrap (+0); Nearest is +0. Constructors (fi(x, ...)) with
    Convergent / Zero / Ceiling / Round give -0 (word lengths 2..64); subscripted assignment with Zero / Ceiling
    gives -0 and with Convergent +0; Round and unsigned targets in an assignment are answered +0 (the documented
    sign-of-zero difference)."""
    if not (s < 0 and drop > 0 and -s < (1 << drop)):
        return "pos"
    half = 1 << (drop - 1)
    rounds_to_zero = {"Ceiling": True, "Zero": True, "Floor": False, "Round": -s < half,
                      "Convergent": -s <= half, "Nearest": -s <= half}.get(rm)
    if rounds_to_zero is None:
        return "unresolved"
    if not rounds_to_zero or rm == "Nearest":
        return "pos"
    if context == "assign":
        # Zero / Ceiling -0, Convergent +0; Round and unsigned targets keep the earlier +0 (sign of zero
        # only, the documented known-difference class; refusing them dropped answers in common code)
        return "neg" if rm in ("Zero", "Ceiling") and target_signed else "pos"
    return "neg" if 2 <= wl <= 64 else "unresolved"


def cast(x, target, local, *, named_properties=False, signed_zero=True):
    need(isinstance(x,Array) and x.kind != "cell", "fi input")
    if isfi(x) and x.kind==target and x.fimath==local: return x
    engine = fx._engine()
    t = (target.SignednessBool, target.WordLength, target.FractionLength)
    fm = mathopts(local)
    if complex_data(x):
        return combine(*(cast(component(x, part), target, local, named_properties=named_properties,
                              signed_zero=signed_zero)
                         for part in ("real", "imag")))
    if isfi(x):
        if x.kind == target:
            codes = x.data
        else:
            codes = transformed_codes(tuple(map(_mkernel.convert_type(x.kind,target,fm),x.data)), x)
            if signed_zero:
                drop = x.kind.FractionLength - t[2]
                ctx = "assign" if signed_zero == "assign" else "construct"
                codes = tuple({"neg": NEGATIVE_ZERO, "unresolved": UNRESOLVED_ZERO}.get(
                                  zero_sign(s, drop, fm["rm"], t[0], t[1], ctx), c)
                              if type(c) is int and c == 0 and type(s) is int else c
                              for c, s in zip(codes, x.data))
    elif x.kind == "double":
        scale=math.ldexp(1.,t[2])
        limit=_mkernel.conversion(t[2],target,fm)
        def nearest(v):
            lo=math.floor(v)
            return lo+int(v-lo>=0.5)
        def away(v):
            k=nearest(abs(v))
            return -k if v<0 else k
        rnd={"Nearest":nearest,"Round":away,"Convergent":round,"Floor":math.floor,"Ceiling":math.ceil,"Zero":math.trunc}[fm["rm"]]
        def quant(v):
            scaled=v*scale
            if math.isfinite(scaled) and (scaled!=0 or v==0):
                rounded = rnd(scaled)
                if rounded == 0 and math.copysign(1, v) < 0:
                    # With name/value properties the MATLAB constructor clears
                    # an input -0. Its narrow convergent rounding also yields +0.
                    if named_properties and (v == 0 or (fm["rm"] == "Convergent" and t[1] <= 52)):
                        return 0
                    if v == 0 or fm["rm"] != "Nearest":
                        return NEGATIVE_ZERO if 2 <= t[1] <= 52 else UNRESOLVED_ZERO
                return limit(rounded)
            need(math.isfinite(v),"fi input","Use finite real inputs.")
            num,den=v.as_integer_ratio()
            code = engine._cast(num,den.bit_length()-1,*t,fm)
            return UNRESOLVED_ZERO if scaled == 0 and v < 0 and code == 0 else code
        if len(x.data)>16 and isinstance(x.data,tuple) and x.data[0] != 0 and x.data.count(x.data[0])==len(x.data):
            codes=(quant(x.data[0]),)*len(x.data)
        else:codes=tuple(map(quant,x.data))
    else:
        need(x.kind=="logical" or INTEGER.fullmatch(x.kind), "fi input class")
        codes = tuple(engine._cast(int(v),0,*t,fm) for v in x.data)
    return Array(x.rows,x.cols,codes,target,local)


def default_construct(x, params):
    """Supported real binary-point overloads with omitted fraction length."""
    need(x.rows == 1 and x.cols > 0 and not complex_data(x), "fi default input shape")
    need(all(isinstance(v, Array) and v.kind == "double" and len(v.data) == 1
             and not complex_data(v) for v in params), "fi default parameters")
    signed = integer(params[0]) if params else 1
    need(signed in (0, 1), "fi signedness")
    # The only integer input class taken here is a scalar int8.
    need(x.kind == "double" or (x.kind == "int8" and x.cols == 1), "fi default input class")
    if x.kind == "int8" and len(params) == 1:
        return cast(x, fx.numerictype(signed, 8, 0), None)
    width = integer(params[1]) if len(params) == 2 else 16
    need(width == 16 or (width == 8 and x.kind == "double" and x.cols == 1),
         "fi default word length")
    need(all(math.isfinite(v) and (v != 0 or math.copysign(1, v) > 0) for v in x.data),
         "fi default input", "Default scaling requires finite real values in the supported domain.")
    low, high = min(x.data), max(x.data)
    # Ignore unsigned negatives when choosing the shared scale. Zero alone
    # uses all available magnitude bits as fraction bits.
    magnitude_bits = width - signed
    bounds = {v for v in (low, high) if v > 0 or (signed and v < 0)}
    if bounds:
        # The endpoint policies are not distinguished when a value just
        # outside the code range rounds back inside, or just below a power of
        # two would round past the largest positive code. Infer a scale only
        # when the row's limiting value settles it under all three criteria.
        strict, permissive = [], []
        for value in bounds:
            mantissa, exponent = math.frexp(value)
            by_exponent = magnitude_bits - exponent + int(mantissa == -0.5)
            over_max = math.ldexp(mantissa, magnitude_bits) > (1 << magnitude_bits) - 1
            strict.append(by_exponent - int(over_max))
            rounded = fx._engine()._best_precision_fl(value, signed, width)
            permissive.append(max(rounded, by_exponent))
        fl = min(strict)
        need(fl == min(permissive), "fi default precision",
             "Best-precision scaling at this quantizer boundary is outside the supported scope.")
    else:
        fl = magnitude_bits
    target = fx.numerictype(signed, width, fl)
    if not signed and low < 0:
        x = replace(x, data=tuple(max(0, v) for v in x.data))
    return cast(x, target, None)


def construct(args):
    need(args and isinstance(args[0],Array),"fi")
    x=args[0]
    if len(args)==1:
        if isfi(x): return x
        if isinstance(x.kind, str) and INTEGER.fullmatch(x.kind):
            return cast(x,fx.numerictype(int(x.kind.startswith("int")),int(x.kind.lstrip("uint")),0),None)
        return default_construct(x, ())
    if isinstance(args[1],str):
        props=options(args[1:],{},"fi")
        keys=("Signed","WordLength","FractionLength")
        need(all(k in props for k in keys),"fi numeric properties")
        target=fx.numerictype(*(fmarg(props.pop(k)) for k in keys))
        rest = [item for pair in props.items() for item in pair]
        fm = make_fimath(rest, x.fimath) if rest else x.fimath
        return cast(x,target,fm,named_properties=bool(rest))
    if isinstance(args[1],fx.numerictype):
        target, rest = args[1],args[2:]
    else:
        if len(args) < 4:
            return default_construct(x, args[1:])
        if len(args) == 5 and all(isinstance(v, Array) and v.kind == "double" and len(v.data) == 1 for v in args[1:5]):
            # fi(v, s, w, slope, bias): slope / bias scaling. MATLAB: a slope that is not positive and finite is
            # fixed:numerictype:invalidNonPositiveSlope; slope / bias scaling itself is not supported here
            slope = args[3].data[0]
            if not (isinstance(slope, float) and math.isfinite(slope) and slope > 0):
                raise FxError("NATIVE_REJECTION", "fi", "The total slope must be positive and finite.",
                              native_id="fixed:numerictype:invalidNonPositiveSlope")
            need(False, "fi slope and bias scaling")
        target, rest = fx.numerictype(*map(integer,args[1:4])),args[4:]
    fm = make_fimath(rest, x.fimath) if rest else x.fimath
    return cast(x,target,fm,named_properties=any(isinstance(arg,str) for arg in rest))


def expand_pair(a, b):
    if min(len(a.data), len(b.data)) <= 1 or (a.rows, a.cols) == (b.rows, b.cols):
        return a, b
    rows, cols = max(a.rows, b.rows), max(a.cols, b.cols)
    need(rows * cols <= LIMIT and all(x.rows in (1, rows) and x.cols in (1, cols) for x in (a, b)), "fi shape")
    def expand(x):
        return replace(x, rows=rows, cols=cols, data=tuple(
            x.at(0 if x.rows == 1 else i, 0 if x.cols == 1 else j)
            for j in range(cols) for i in range(rows)))
    return expand(a), expand(b)


def pair(a,b,op,expand):
    need(isfi(a) and isfi(b),"fi operand classes")
    if op not in CMPS and op != "divide" and a.fimath and b.fimath and a.fimath!=b.fimath:
        raise FxError("NATIVE_REJECTION","fimath","Conflicting local fimath settings.",native_id="fixed:fi:fimathMismatch")
    if expand or op in CMPS or op == "divide":
        a,b=expand_pair(a,b)
    shape=b if len(a.data)==1 else a
    need(shape.data and (len(a.data)==1 or len(b.data)==1 or (a.rows,a.cols)==(b.rows,b.cols)),
         "fi shape")
    return a,b,shape,a.fimath or b.fimath


def element(op,a,b=None,*,expand=False,**params):
    need(isfi(a),"fi operand")
    if not a.data or b is not None and not b.data:
        empty=a if not a.data else b
        need(b is None or (a.rows,a.cols)==(b.rows,b.cols) or len(a.data)==1 or len(b.data)==1,"empty fi shape")
        def exemplar(v): return replace(v,rows=1,cols=1,data=(v.data[0] if v.data else 0,))
        probe=element(op,exemplar(a),exemplar(b) if b is not None else None,**params)
        return replace(probe,rows=empty.rows,cols=empty.cols,data=())
    if isinstance(a.data[0],IQ) or (b is not None and b.data and isinstance(b.data[0],IQ)):
        need(b is not None and op in ("add","mul"),"complex fi "+op)
        ar,ai=component(a,"real"),component(a,"imag")
        br,bi=component(b,"real"),component(b,"imag")
        if op=="add": return combine(element("add",ar,br),element("add",ai,bi))
        need(isinstance(a.data[0],IQ) and isinstance(b.data[0],IQ),"mixed real/complex fi product")
        return combine(element("sub",element("mul",ar,br),element("mul",ai,bi)),
                       element("add",element("mul",ar,bi),element("mul",ai,br)))
    if b is None:
        shape,local=a,a.fimath
    else:
        a,b,shape,local=pair(a,b,op,expand)
    engine=fx._engine()
    def bits(x,j):
        t=x.kind
        return engine._out(t.SignednessBool,t.WordLength,t.FractionLength,x.data[0 if len(x.data)==1 else j])
    if op in ("add","sub","mul","neg","abs","bitshift"):
        typ,operation=_mkernel.plan(op,a.kind,b.kind if b is not None else None,local,params.get("k",0))
        left=a.data if len(a.data)!=1 else itertools.repeat(a.data[0],len(shape.data))
        if b is None:
            codes=tuple(map(operation,left))
        else:
            right=b.data if len(b.data)!=1 else itertools.repeat(b.data[0],len(shape.data))
            codes=tuple(map(operation,left,right))
        operands = (a,) if b is None else (a,b)
        return Array(shape.rows,shape.cols,transformed_codes(codes, *operands, operation=op,
                                                               result_fl=getattr(typ, "FractionLength", None),
                                                               rm=mathopts(local)["rm"]),typ,local)
    comp=op in CMPS
    case=dict(fm=mathopts(local),op="cmp" if comp else op,**params)
    if comp:
        case["cmp"]=op
    result=[]
    for j in range(len(shape.data)):
        case["a"]=bits(a,j)
        if b is not None:
            case["b"]=bits(b,j)
        r=engine.eval_case(case)
        if comp:
            result.append(bool(r["bool"]))
        else:
            s,w,f,v=engine._decode(r)
            result.append(v)
    codes = tuple(result) if comp else transformed_codes(tuple(result), a, b)
    return Array(shape.rows,shape.cols,codes,"logical" if comp else fx.numerictype(s,w,f),
                 None if comp else local)


def compare_double(op,x,d,left):
    need(isfi(x) and isinstance(d,Array) and d.kind=="double" and len(d.data)==1
         and not complex_data(x) and math.isfinite(d.data[0]),"mixed comparison operands")
    fn={"<":operator.lt,"<=":operator.le,"==":operator.eq,"~=":operator.ne,">=":operator.ge,">":operator.gt}[op]
    num,den=d.data[0].as_integer_ratio()
    f=x.kind.FractionLength
    rhs=num<<max(f,0)
    scale=den<<max(-f,0)
    upper_inclusive = (left and op == ">=") or (not left and op == "<=")
    maximum = (1 << (x.kind.WordLength - int(x.kind.SignednessBool))) - 1
    values=[]
    for code in x.data:
        lhs=code*scale
        exact=fn(lhs,rhs) if left else fn(rhs,lhs)
        if int(float(code))!=code:
            rounded=math.ldexp(float(code),-f)
            as_double=fn(rounded,d.data[0]) if left else fn(d.data[0],rounded)
            need(exact==as_double,"wide mixed comparison","The wide rounding paths are not distinguished here.")
        if upper_inclusive and code == maximum and lhs < rhs < lhs + scale:
            exact = True
        values.append(exact)
    return Array(x.rows,x.cols,tuple(values),"logical")


def binary(op,a,b):
    if op in ("/", "./"):
        need(isfi(a) and isfi(b) and not complex_data(a) and not complex_data(b), "fi "+op)
        need(a.data and b.data, "empty fi division")
        if op == "/" and len(b.data) != 1:
            raise FxError("NATIVE_REJECTION", "fi /", "The divisor must be scalar.",
                          native_id="fixed:fi:divideNonScalarDivisor")
        left, right = a.kind, b.kind
        need(2 <= min(left.WordLength, right.WordLength) and max(left.WordLength, right.WordLength) <= 8,
             "fi "+op, "Operator quotient types are supported for 2–8 bit operands.")
        target = fx.numerictype(int(left.SignednessBool or right.SignednessBool),
                                max(left.WordLength, right.WordLength),
                                left.FractionLength - right.FractionLength)
        return element("divide", a, b, t=target.record())
    need(op in OPS, "fi "+op)
    if isfi(a) and isinstance(b,Array) and b.kind=="double":
        if OPS[op] in CMPS: return compare_double(op,a,b,True)
        need(op in ("+","*") and len(b.data)==1,"mixed fi/double "+op)
        t=a.kind
        if op=="*":
            v=b.data[0]
            need(isinstance(v,(float,int)) and math.isfinite(v),"mixed fi multiply")
            f=(t.WordLength-int(t.SignednessBool) if v==0 or v<0 and not t.SignednessBool else
               fx._engine().gain_param_fl(v,t.SignednessBool,t.WordLength,False))
            t=fx.numerictype(t.SignednessBool,t.WordLength,f)
        b=cast(b,t,a.fimath)
    elif isfi(b) and isinstance(a,Array) and a.kind=="double":
        if OPS[op] in CMPS: return compare_double(op,b,a,False)
        need(op=="-" and len(a.data)==1,"mixed double/fi "+op)
        a=cast(a,b.kind,b.fimath)
    need(isfi(a) and isfi(b),"fi operand classes")
    if op=="*" and len(a.data)>1 and len(b.data)>1:
        if a.cols == 1 and b.rows == 1:
            need(not complex_data(a) and not complex_data(b), "complex fi outer product")
            local = a.fimath or b.fimath or fx._Math()
            need(local.SumMode == local.ProductMode == "FullPrecision", "fi outer product precision")
            return element("mul", a, b, expand=True)
        need(a.rows==1 and b.cols==1 and a.cols==b.rows,"fi matrix product")
        result=fx.dot(fx._Value(a.kind,a.data,a.fimath),fx._Value(b.kind,b.data,b.fimath))
        codes = (UNRESOLVED_ZERO,) if result.codes == (0,) and (has_zero_sign(a) or has_zero_sign(b)) else result.codes
        return Array(1,1,codes,result.numerictype,result.local)
    return element(OPS[op],a,b,expand=True)


def vsum(x):
    need(isfi(x) and (x.rows==1 or x.cols==1) and len(x.data)>=2,"sum(fi) vector")
    e=fx._engine()
    t=x.kind
    v=dict(t.record(),bins=[e._out(t.SignednessBool,t.WordLength,t.FractionLength,n)["bin"] for n in x.data])
    r=e.eval_case(dict(op="sum",av=v,fm=mathopts(x.fimath)))
    s,w,f,n=e._decode(r)
    code = UNRESOLVED_ZERO if n == 0 and has_zero_sign(x) else n
    return Array(1,1,(code,),fx.numerictype(s,w,f),x.fimath)

