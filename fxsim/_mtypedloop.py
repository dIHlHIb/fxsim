"""Lower bounded scalar numeric loops using parsed nodes and typed stored values.

All changes are local until the loop succeeds, including indexed and slice writes.
Only constant unit-stride subranges are accepted for vector shifts.
"""
import math
from . import _marith as ar, _mkernel as kernel, _pyfixed as fx
from ._marray import Array, LIMIT, scalar, power
from ._mloop import Lower, Outside, compiled, ensure, finite, offset, shift, truth
from ._mhelpers import INT, clamp_int, _nanmin, _nanmax
from ._backend import FxError


def integral(v):
    ensure(isinstance(v,(int,float)) and math.isfinite(v) and int(v)==v and abs(v)<=2**53)
    return int(v)


def modulus(a,b):
    ensure(a.is_integer() and b.is_integer() and abs(a)<=2**53 and abs(b)<=2**53 and b!=0)
    return a%b


def unit_range(a,b):
    a,b=integral(a),integral(b)
    ensure(0 < b-a+1 <= LIMIT)
    return map(float,range(a,b+1))


def floor_quotient(a, b, kind):
    ensure(b != 0)
    return clamp_int(a // b, kind)


def assigned(body):
    out=set()
    for step in body:
        _,kind,*items=step
        if kind=="for":
            out.add(items[0]);out|=assigned(items[2])
        elif kind=="while":
            out|=assigned(items[2])
        elif kind=="if":
            out|=assigned(items[2])|assigned(items[3] or [])
        elif kind=="statement":
            d=items[0]
            if d and d[0]=="var":out.add(d[1])
            elif d and d[0]=="apply" and d[1][0]=="var":out.add(d[1][1])
            else:out.add(None)
        else:out.add(None)
    return out


def mentions(node,out):
    if isinstance(node,(tuple,list)):
        if len(node)==2 and node[0]=="var" and isinstance(node[1],str):out.add(node[1])
        for x in node:mentions(x,out)
    return out


def killed_scalars(body):
    seen=set();out=set()
    for step in body:
        _,kind,*items=step
        if kind=="statement" and items[0] and items[0][0]=="var":
            d=items[0][1]
            if d not in seen and d not in mentions(items[1],set()):out.add(d)
        mentions(step,seen)
    return out


def _sqrt(v):
    """the interpreter's sqrt: sqrt(-0) is +0 (MATLAB)"""
    return math.sqrt(v) + 0.0


def negzero_guard(cast, fm, source, target, context="construct"):
    """a lowered fi-to-fi cast: where the interpreter's zero-sign rule (ar.zero_sign) gives -0 or an unresolved
    sign, the loop goes back to the interpreter (the lowered loop holds no signed-zero codes)"""
    drop = source.FractionLength - target.FractionLength
    rm = ar.mathopts(fm)["rm"]
    if drop <= 0:
        return cast
    def guarded(v):
        r = cast(v)
        if r == 0 and v < 0 and ar.zero_sign(v, drop, rm, target.SignednessBool, target.WordLength, context) != "pos":
            raise Outside()
        return r
    return guarded


def zero_sign_guard(fun, operation, ta, tb, typ=None, fm=None):
    """a lowered fi sum whose zero result the interpreter leaves with an unresolved sign (ar.sum_zero_risk: a
    negative exact sum rounded to 0 by the sum precision) hands the loop back to it"""
    if operation not in ("add", "sub") or typ is None or not ar.SUM_ZERO_SIGN_REFUSAL:
        return fun
    from fractions import Fraction
    fa, fb = Fraction(2) ** ta.FractionLength, Fraction(2) ** tb.FractionLength
    rm = ar.mathopts(fm)["rm"]
    fl = typ.FractionLength
    def guarded(x, y):
        r = fun(x, y)
        if r == 0 and ar.sum_zero_risk((x / fa + y / fb) if operation == "add" else (x / fa - y / fb), fl, rm):
            raise Outside()
        return r
    return guarded


def floored(v):
    """the interpreter's floor: IEEE, -0 stays -0"""
    r=float(math.floor(v))
    return math.copysign(0.0,v) if r==0 else r


def rounded(v):
    frac,whole=math.modf(v)
    return whole+math.copysign(1,v) if abs(frac)>=0.5 else whole


class IntegerExpression(Lower):
    """Compile one pure local return expression with its own scalar arguments."""
    def __init__(self, parameters, kinds):
        super().__init__({})
        self.formals = {name: ("p" + str(i), kind)
                        for i, (name, kind) in enumerate(zip(parameters, kinds))}

    def expr(self, node):
        if node[0] == "var":
            ensure(node[1] in self.formals)
            return self.formals[node[1]]
        if node[0] == "apply":
            ensure(node[1][0] == "var" and node[1][1] not in self.formals)
            if node[1][1] == "idivide":
                args = node[3]
                ensure(node[2] == "(" and len(args) == 3 and args[2] == ("char", "floor"))
                left, kind = self.expr(args[0])
                right, other = self.expr(args[1])
                ensure(kind == other and INT.fullmatch(kind))
                return f"quotient({left},{right},{kind!r})", kind
        if node[0] == "binary" and node[1] == "^":
            raise Outside()
        return super().expr(node)

    def function(self, expr):
        body, kind = self.expr(expr)
        ensure(INT.fullmatch(kind))
        params = ",".join(slot for slot, _ in self.formals.values())
        namespace = {"__builtins__": {}, "shift": shift, "quotient": floor_quotient,
                     "clip": clamp_int, "finite": finite, "float": float}
        exec(compiled(f"def call({params}):\n    return {body}"), namespace)
        return namespace["call"], kind


class Typed(Lower):
    def __init__(self, workspace, closure_type, local_functions):
        super().__init__(workspace)
        self.closure_type=closure_type
        self.local_functions = local_functions
        self.lexical=None

    def bind(self,value):
        k="helper"+str(len(self.args))
        self.args[k]=value
        return k

    def describe(self,name):
        if name not in self.kinds and ar.isfi(self.ws.get(name)):
            x=self.ws[name]
            ensure(not ar.complex_data(x) and not ar.has_zero_sign(x))
            many=len(x.data)!=1
            self.kinds[name]=((x.kind,x.fimath),many)
            self.args[self.slot(name)]=x.data if many else x.data[0]
        return super().describe(name)

    def expr(self,e):
        tag=e[0]
        if self.lexical is not None and tag=="var":
            args,captured=self.lexical
            if e[1] in args:return args[e[1]]
            v=captured.get(e[1])
            ensure(isinstance(v,Array) and v.kind=="double" and len(v.data)==1)
            return repr(finite(v.data[0])),"double"
        if tag=="binary":
            op=e[1]
            l,a=self.expr(e[2])
            r,b=self.expr(e[3])
            if isinstance(a,tuple) or isinstance(b,tuple):
                ensure(isinstance(a,tuple) and isinstance(b,tuple) and op in ("+","-","*",".*"))
                ensure(a[1] is None or b[1] is None or a[1]==b[1])
                fm=a[1] or b[1]
                typ,fun=kernel.plan(ar.OPS[op],a[0],b[0],fm)
                return f"{self.bind(zero_sign_guard(fun, ar.OPS[op], a[0], b[0], typ, fm))}({l},{r})",(typ,fm)
            if op == "^" and isinstance(a, str) and INT.fullmatch(a):
                exponent = e[3]
                ensure(exponent[0] == "number" and 0 <= integral(float(exponent[1])) <= 128)
                return f"clip({l}**{int(float(exponent[1]))},{a!r})", a
            if op=="/":
                ensure(a==b=="double")
                return f"finite({l}/{r})","double"
            return self.binary_expr(op,e[2],e[3],l,a,r,b)
        if tag=="apply" and e[1][0]=="var" and e[2]=="(":
            name=e[1][1]
            args=e[3]
            # a name the loop body assigns but that is not a variable yet here: a function call on the first
            # iteration, an index of the new variable afterwards -- left to the interpreter
            ensure(not (name in getattr(self,"assigned",()) and name not in self.ws and name not in self.kinds))
            obj=self.ws.get(name)
            if self.lexical is not None:
                ensure(name=="mod" and name not in self.lexical[1] and name not in self.lexical[0])
            elif isinstance(obj,self.closure_type):
                # a handle the loop body rebinds is not that function on every iteration
                ensure(name not in getattr(self,"assigned",()) and name not in self.kinds)
                ensure(len(args)==len(obj.names))
                # names in the body resolve where the handle was made: its local functions or private/ may own mod
                ensure("mod" not in (obj.local_functions or {}))
                origin=getattr(obj,"origin",None)
                if origin is not None:
                    where=origin.parent if origin.parent.name=="private" else origin.parent/"private"
                    ensure(not (where/"mod.m").exists())
                bound=dict(zip(obj.names,[self.expr(v) for v in args]))
                self.lexical=bound,obj.workspace
                try:return self.expr(obj.expr)
                finally:self.lexical=None
            if self.lexical is None and name not in self.ws and name not in self.kinds:
                if name == "sqrt" and len(args) == 1:
                    val, typ = self.expr(args[0])
                    ensure(typ == "double")
                    return f"{self.bind(_sqrt)}({val})", typ
                if name in self.local_functions:
                    header, body = self.local_functions[name]
                    _, formals, outputs = header
                    ensure("varargin" not in formals and "varargout" not in outputs)   # a cell parameter: not inlined
                    ensure(len(formals) == len(args) == len(set(formals)) and len(outputs) == 1 and
                           len(body) == 1 and body[0][1] == "statement" and
                           body[0][2] == ("var", outputs[0]) and body[0][4])
                    values = [self.expr(arg) for arg in args]
                    ensure(all(isinstance(t, str) and (t == "double" or INT.fullmatch(t))
                               for _, t in values))
                    compiler = IntegerExpression(formals, [t for _, t in values])
                    fun, kind = compiler.function(body[0][3])
                    params = ",".join(v for v, _ in values)
                    return f"{self.bind(fun)}({params})", kind
                if name in ("min", "max") and len(args) == 2:
                    left, kind = self.expr(args[0])
                    right, other = self.expr(args[1])
                    if kind == other == "double":   # the interpreter's NaN rule (_mhelpers._nanmin / _nanmax)
                        return f"{self.bind(_nanmin if name == 'min' else _nanmax)}({left},{right})", "double"
                    ensure(isinstance(kind, str) and kind == other and INT.fullmatch(kind))
                    fn = min if name == "min" else max
                    return f"{self.bind(fn)}({left},{right})", kind
            if name=="mod" and (self.lexical is not None or (name not in self.ws and name not in self.kinds)) and len(args)==2:
                # (inside a closure body mod is resolved in the closure's scope -- the builtin -- not the caller's)
                (v,a),(w,b)=[self.expr(t) for t in args]
                ensure(a==b=="double")
                return f"mod({v},{w})","double"
            if name=="fi" and not self.shadowed(name) and len(args)==5:
                sg,wl,fl=[integral(self.const(a)) for a in args[1:4]]
                ensure(sg in (0,1) and args[4][0]=="var" and args[4][1] not in self.assigned)
                fm0=self.ws.get(args[4][1]);ensure(isinstance(fm0,fx._Math))
                try:typ=fx.numerictype(sg,wl,fl)
                except FxError:raise Outside()
                fm=ar.make_fimath([fm0],None)
                v,kind=self.expr(args[0])
                if isinstance(kind,tuple):
                    cast=negzero_guard(kernel.convert_type(kind[0],typ,ar.mathopts(fm)),fm,kind[0],typ)
                    return f"{self.bind(cast)}({v})",(typ,fm)
                ensure(kind=="double")
                value=ar.cast(scalar(self.const(args[0])),typ,fm)
                ensure(type(value.data[0]) is int)  # signed-zero marker codes stay in the interpreter
                return repr(value.data[0]),(typ,fm)
            if name=="fi" and not self.shadowed(name) and len(args)==4:
                # fi(v,s,w,f): the interpreter's construct() with no fimath argument keeps the source's fimath
                # (none for a double source) and casts with it
                sg,wl,fl=[integral(self.const(a)) for a in args[1:4]]
                ensure(sg in (0,1))
                try:typ=fx.numerictype(sg,wl,fl)
                except FxError:raise Outside()
                v,kind=self.expr(args[0])
                if isinstance(kind,tuple):
                    cast=negzero_guard(kernel.convert_type(kind[0],typ,ar.mathopts(kind[1])),kind[1],kind[0],typ)
                    return f"{self.bind(cast)}({v})",(typ,kind[1])
                ensure(kind=="double")
                value=ar.cast(scalar(self.const(args[0])),typ,None)
                ensure(type(value.data[0]) is int)  # signed-zero marker codes stay in the interpreter
                return repr(value.data[0]),(typ,None)
            if name in ("numel","length") and not self.shadowed(name) and len(args)==1:
                return repr(self.const(e)),"double"
            if name in ("abs","floor","round") and not self.shadowed(name) and len(args)==1:
                v,kind=self.expr(args[0]);ensure(kind=="double")
                fn={"abs":"abs","floor":"floored","round":"rounded"}[name]
                return f"float({fn}({v}))","double"
            if name=="bitsra" and not self.shadowed(name) and len(args)==2:
                v,kind=self.expr(args[0]);ensure(isinstance(kind,tuple) and kind[0].WordLength>1)   # 1-bit: MATLAB error
                k=integral(self.const(args[1]));ensure(0<=k<=128)
                typ,fun=kernel.plan("bitshift",kind[0],None,kind[1],-k)
                return f"{self.bind(fun)}({v})",(typ,kind[1])
            if name=="fi" and name not in self.ws and name not in self.kinds and len(args)==3:
                ensure(args[1][0]==args[2][0]=="var")
                typ=self.ws.get(args[1][1]);fm=self.ws.get(args[2][1])
                ensure(isinstance(typ,fx.numerictype) and isinstance(fm,fx._Math))
                ensure(args[1][1] not in self.changed and args[2][1] not in self.changed)
                v,kind=self.expr(args[0])
                if isinstance(kind,tuple):
                    cast=negzero_guard(kernel.convert_type(kind[0],typ,ar.mathopts(fm)),fm,kind[0],typ)
                    return f"{self.bind(cast)}({v})",(typ,fm)
                ensure(args[0][0]=="number" and kind=="double")
                value=ar.cast(scalar(float(args[0][1])),typ,fm)
                return repr(value.data[0]),(typ,fm)
            if name=="double" and name not in self.ws and name not in self.kinds and len(args)==1:
                v,kind=self.expr(args[0])
                if isinstance(kind,tuple):
                    return f"ldexp({v},{-kind[0].FractionLength})","double"
                return f"float({v})","double"
        return super().expr(e)

    def const(self,e):
        """Loop-invariant double expression folded at lowering time."""
        t=e[0]
        if t=="number":return float(e[1])
        if t=="var":
            n=e[1]
            ensure(n not in self.assigned and n in self.ws)
            x=self.ws[n]
            ensure(isinstance(x,Array) and x.kind=="double" and len(x.data)==1 and math.isfinite(x.data[0]))
            return x.data[0]
        if t=="unary" and e[1] in "+-":
            v=self.const(e[2]);return -v if e[1]=="-" else v
        if t=="binary" and e[1] in ("+","-","*"):
            a,b=self.const(e[2]),self.const(e[3])
            v=a+b if e[1]=="+" else a-b if e[1]=="-" else a*b
            return finite(v)
        if t=="apply" and e[1][0]=="var" and e[1][1] in ("numel","length") and e[2]=="(" and len(e[3])==1 and e[3][0][0]=="var":
            n=e[3][0][1]
            ensure(n not in self.assigned and isinstance(self.ws.get(n),Array) and not self.shadowed(e[1][1]))
            shape=(self.ws[n].rows,self.ws[n].cols)   # the interpreter's rule (_mbatch builtin numel / length)
            return float(math.prod(shape)) if e[1][1]=="numel" else float(max(shape) if all(shape) else 0)
        raise Outside()

    def shadowed(self,name):
        return name in self.ws or name in self.kinds or name in getattr(self,"assigned",())

    def subscript(self, name, args):
        if args == [("end",)]:
            ensure(len(self.ws[name].data) > 0)   # end of an empty array: the interpreter's own error
            return str(len(self.ws[name].data)-1)
        return super().subscript(name, args)

    def span(self,name,e):
        x=self.ws.get(name)
        ensure(isinstance(x,Array) and len(x.data)>1 and (x.rows==1 or x.cols==1))
        ensure(e[0]=="range" and e[2][0]=="number" and float(e[2][1])==1)
        def bound(node):
            if node==("end",):return len(x.data)
            if node[0] == "binary" and node[1] == "-" and node[2] == ("end",) and node[3][0] == "number":
                return len(x.data) - integral(float(node[3][1]))
            ensure(node[0]=="number")
            return integral(float(node[1]))
        first,last=bound(e[1]),bound(e[3])
        ensure(1<=first<=last<=len(x.data))
        return first-1,last

    def slice_write(self,dest,expr,pad):
        if dest[0]=="apply" and dest[1][0]=="var" and dest[2]=="(" and len(dest[3])==1 and dest[3][0][0]=="range":
            ensure(expr[0]=="apply" and expr[1][0]=="var" and expr[2]=="(" and len(expr[3])==1)
            lhs,rhs=dest[1][1],expr[1][1]
            ensure(self.describe(lhs)==self.describe(rhs))
            a,b=self.span(lhs,dest[3][0])
            c,d=self.span(rhs,expr[3][0])
            ensure(b-a==d-c)
            self.changed.add(lhs)
            self.lines.append(f"{pad}{self.slot(lhs)}[{a}:{b}]={self.slot(rhs)}[{c}:{d}]")
            return True
        if dest[0]=="var" and expr[0]=="grid" and not expr[2]:
            rows=expr[1]
            if len(rows) == 1 and len(rows[0]) == 2:
                head, tail = rows[0]
                name = dest[1]
                ensure(tail[0] == "apply" and tail[1] == dest and tail[2] == "(" and len(tail[3]) == 1)
                start, end = self.span(name, tail[3][0])
                x = self.ws[name]
                ensure(x.rows == 1 and start == 0 and end == x.cols-1)
                val, kind = self.expr(head)
                ensure(self.describe(name) == (kind, True))
                self.changed.add(name)
                slot = self.slot(name)
                self.lines.append(f"{pad}{slot}=[{val}]+{slot}[:{end}]")
                return True
            ensure(len(rows)==2 and all(len(row)==1 for row in rows))
            part=rows[0][0]
            name=dest[1]
            ensure(part[0]=="apply" and part[1]==dest and part[2]=="(" and len(part[3])==1)
            start,end=self.span(name,part[3][0])
            ensure(self.ws[name].cols==1 and end-start+1==self.ws[name].rows)
            val,kind=self.expr(rows[1][0])
            ensure(self.describe(name)==(kind,True))
            slot=self.slot(name)
            self.changed.add(name)
            self.lines.append(f"{pad}{slot}={slot}[{start}:{end}]+[{val}]")
            return True
        return False

    def body(self,body,indent=1):
        pad="    "*indent
        if not body:self.lines.append(pad+"pass")
        for step in body:
            _,kind,*items=step
            if kind == "while":
                _, condition, branch, _ = items
                test, typ = self.expr(condition)
                ensure(typ in ("double", "logical"))
                counter = "iterations" + str(len(self.lines))
                self.lines.append(f"{pad}{counter}=0")
                if typ == "double":   # NaN: MATLAB:nologicalnan in the interpreter, so hand the loop back
                    test = f"truth({test})"
                self.lines.append(f"{pad}while {test}:")
                self.lines.append(f"{pad}    {counter}+=1")
                self.lines.append(f"{pad}    if {counter}>{LIMIT}: raise outside()")
                self.body(branch, indent+1)
                continue
            if kind=="for":
                var,expr,yes,_=items
                ensure(expr[0]=="range" and expr[2][0]=="number" and float(expr[2][1])==1)
                a,ak=self.expr(expr[1]); b,bk=self.expr(expr[3])
                ensure(ak==bk=="double")
                if var in self.ws or var in self.kinds:ensure(self.describe(var)==("double",False))
                self.kinds[var]=("double",False)
                self.changed.add(var)
                self.lines.append(f"{pad}for {self.slot(var)} in span({a},{b}):")
                self.body(yes,indent+1)
                continue
            if kind!="statement":
                super().body([step],indent)
                continue
            dest,expr,muted=items
            ensure(muted and dest)
            if self.slice_write(dest,expr,pad):continue
            rhs,t=self.expr(expr)
            if dest[0]=="var":
                name=dest[1]
                if (name in self.ws or name in self.kinds) and not (name in self.killed and name not in self.kinds):
                    ensure(self.describe(name)==(t,False))
                self.kinds[name]=t,False
                lhs=self.slot(name)
            else:
                ensure(dest[0]=="apply" and dest[1][0]=="var" and dest[2]=="(")
                name=dest[1][1]; old,many=self.describe(name)
                if isinstance(old,tuple) and isinstance(t,tuple):
                    cast=negzero_guard(kernel.convert_type(t[0],old[0],ar.mathopts(old[1])),old[1],t[0],old[0],"assign")
                    rhs=f"{self.bind(cast)}({rhs})"
                else:ensure(t==old)
                if many:lhs=f"{self.slot(name)}[{self.subscript(name,dest[3])}]"
                else:
                    ensure(dest[3]==[("all",)])
                    lhs=self.slot(name)
            self.changed.add(name)
            self.lines.append(f"{pad}{lhs}={rhs}")

    def run(self,var,values,body):
        ensure(values and var not in ("true","false"))
        ensure(all(isinstance(v,(int,float)) for v in values))   # complex loop values: the interpreter's business
        self.assigned=assigned(body)|{var}
        self.killed=killed_scalars(body)
        ensure(None not in self.assigned)
        self.kinds[var]=("double",False)
        self.changed.add(var)
        self.lines.append(f"for {self.slot(var)} in iterator:")
        self.body(body)
        env=dict(self.args,iterator=values)
        for name in self.changed:
            if self.kinds[name][1]:
                slot=self.slot(name)
                env[slot]=list(env[slot])
        helpers=dict(__builtins__={},off=offset,finite=finite,clip=clamp_int,shift=shift,
                     outside=Outside,truth=truth,float=float,power=power,ldexp=math.ldexp,mod=modulus,span=unit_range,
                     abs=abs,floored=floored,rounded=rounded,min=min,max=max)
        exec(compiled("\n".join(self.lines)),helpers,env)
        new={}
        for name in self.changed:
            slot=self.slot(name)
            if slot not in env:continue
            typ,many=self.kinds[name]
            k,fm=typ if isinstance(typ,tuple) else (typ,None)
            if many:
                x=self.ws[name]
                new[name]=Array(x.rows,x.cols,tuple(env[slot]),k,fm)
            else:new[name]=Array(1,1,(env[slot],),k,fm)
        self.ws.update(new)


def try_typed(workspace,var,values,body,closure_type,local_functions=None):
    if len(values)<64:return False
    try:
        Typed(workspace,closure_type,local_functions or {}).run(var,values,body)
        return True
    except (Outside,KeyError,NameError,ValueError,TypeError,AttributeError,ArithmeticError):
        return False
