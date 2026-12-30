"""One double dialog Constant alongside sampled scalar binary-point data."""
from math import ldexp
from fxsampled import (BOOL, REL, RULE, Port, bounds, cast, choice, require, rounding,
                     vector, written)
from fxflags import FIRST, MISMATCH

CONSUMERS = {"MinMax", "Sum", "RelationalOperator", "Switch", "Product"}


def check(blocks, wires):
    constants = [n for n,b in blocks.items() if b["type"] == "Constant"]
    require(len(constants) == 1 and not wires[constants[0]], "Constant count or wiring",
            "Use one scalar double Constant without input ports")
    c, = constants
    sampled = False
    for n,b in blocks.items():
        k = b["type"]
        if k in ("Inport", "Outport", "Constant"):
            continue
        sources = [src for src,_ in wires[n].values()]
        require(k in CONSUMERS and sources.count(c) == 1 and
                all(src == c or blocks[src]["type"] == "Inport" for src in sources),
                "unsupported double path", "Feed one Constant and fixed Inports directly into Sum, Product, MinMax, Switch or RelationalOperator")
        sampled = True
    require(sampled, "no sampled consumer", "Wire Constant and a fixed Inport into Sum")


def constant(b, ticks):
    choice(b.get("OutDataTypeStr","double"), ("double",), "OutDataTypeStr")
    values = vector(b.get("Value","1"), "Value", -562949953421312.5, 2**54)
    require(len(values)==1, "Constant is not scalar", "Write Value=0.5")
    return Port("double", [values*ticks])


def evaluate(k, b, ports, period):
    mode, sat = rounding(b)
    spec = b.get("OutDataTypeStr", RULE)
    if k == "Sum":
        signs = choice(b.get("Inputs"), ("++","+-","-+","+++","++-","+-+","-++"), "Inputs")
        require("AccumDataTypeStr" not in b, "explicit accumulation", "Omit AccumDataTypeStr")
        count = len(signs)
        first = signs.index("+")
    else:
        count = 3 if k == "Switch" else 2
    require(period == 1 and len(ports)==count and all(p.width==1 for p in ports),
            "Constant consumer dimensions or clock", f"Use {count} scalar ports at SampleTime=1")
    for p in ports:
        if p.t != "double":
            bounds(p.t, f=63, bottom=-3)
    same = choice(b.get("InputSameDT","off"), ("off","on"), "InputSameDT")
    require(same == "off", "mixed Constant and fixed data", "Use InputSameDT=off", MISMATCH)
    if k == "Product":
        choice(b.get("Inputs","**"), ("**",), "Inputs")
        choice(b.get("Multiplication","Element-wise(.*)"), ("Element-wise(.*)",), "Multiplication")
    if k == "MinMax":
        choice(b.get("Inputs","1"), ("2",), "Inputs")
        fn = min if choice(b.get("Function","min"), ("min","max"), "Function")=="min" else max
    if k == "Switch":
        require(ports[1].t == (1,8,0), "unsupported control", "Wire a fixdt(1,8,0) control")
        choice(b.get("Threshold","0"), ("0",), "Threshold")
        cond = choice(b.get("Criteria","u2 > Threshold"), ("u2 ~= 0","u2 > Threshold","u2 >= Threshold"), "Criteria")
    if k == "RelationalOperator":
        fn = REL[choice(b.get("Operator","<="), REL, "Operator")]
        choice(b.get("OutDataTypeStr","boolean"), ("boolean",), "OutDataTypeStr")
        out = BOOL
    elif spec == FIRST:
        out = ports[0].t
    else:
        out = "double" if spec == RULE else written(spec,64,58,3,-2)

    def step(*raw):
        vals = [v if p.t=="double" else ldexp(v,-p.t[2]) for p,v in zip(ports,raw)]
        if k == "Switch":
            c = raw[1]
            take = c!=0 if cond=="u2 ~= 0" else c>0 if cond=="u2 > Threshold" else c>=0
            i = 0 if take else 2
            # Only a floating route crosses the binary64 boundary.
            if out != "double" and ports[i].t != "double":
                return cast(raw[i], ports[i].t[2], out, mode, sat)
            value = vals[i]
        elif k == "Sum":
            value = vals[first]
            for i,v in enumerate(vals):
                if i != first:
                    value = value+v if signs[i]=="+" else value-v
        elif k == "Product":
            value = vals[0]*vals[1]
        elif k == "RelationalOperator":
            return int(fn(*vals))
        else:
            value = fn(*vals)
        if out == "double":
            return value
        n,d = value.as_integer_ratio()
        return cast(n,d.bit_length()-1,out,"Zero" if mode=="Simplest" else mode,sat)
    return Port(out, [list(map(step, *(p.lanes[0] for p in ports)))])
