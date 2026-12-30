"""Boolean and binary-point data ports. All working values are stored codes."""
from fxsampled import (BOOL, MULTIPLE, REL, RULE, bounds, cast, choice, lift, require,
                     rounding, unverified, written)

FIRST = "Inherit: Same as first input"
MISMATCH = MULTIPLE + "Simulink:DataType:InputPortDataTypeMismatch"


def compare(b, ports):
    require(len(ports) == 2 and any(p.t == BOOL for p in ports), "comparison needs a flag",
            "Use two Boolean inputs or one flag and one fixed input")
    a, z = ports
    op = REL[choice(b.get("Operator", "<="), REL, "Operator")]
    mode, _ = rounding({"RndMeth":"Simplest", **b})
    spec = b.get("OutDataTypeStr", "boolean")
    out = {"boolean": BOOL, "fixdt(0,8,0)": (0,8,0), "fixdt(1,16,0)": (1,16,0)}
    choice(spec, out, "OutDataTypeStr")
    same = choice(b.get("InputSameDT", "off"), ("off", "on"), "InputSameDT")
    require(same == "off" or a.t == z.t, "input types differ", "Set InputSameDT=off", MISMATCH)

    def align(p, v):
        if p.t == BOOL:
            return v * unit
        if w <= 32 and f > 31:
            return cast(v, f, (0,32,31), mode, True)
        return v << max(0, -f)

    s, w, f = (0,1,0)
    for p in ports:
        if p.t != BOOL:
            bounds(p.t, f=65)
            s, w, f = p.t
    # A short signed input uses the sign position for true at fraction 31.
    unit = -2**31 if s and w < 32 and f == 31 else 1 << max(0, min(f,31) if w <= 32 else f)
    broadcast = (0,) if a.t == z.t else (0 if a.t == BOOL else 1,)
    return lift(ports, lambda xs, _: (out[spec], (int(op(align(a,x), align(z,y)))
                                                for x,y in zip(*xs))), broadcast=broadcast)


def switch(b, ports):
    require(len(ports) == 3 and ports[1].t == BOOL and (ports[0].t == BOOL) != (ports[2].t == BOOL),
            "invalid Switch ports", "Use a Boolean control and one flag and one word as data")
    choice(b.get("Criteria","u2 > Threshold"), ("u2 ~= 0","u2 > Threshold"), "Criteria")
    choice(b.get("Threshold","0"), ("0","0.0"), "Threshold")
    choice(b.get("InputSameDT", "off"), ("off",), "InputSameDT")
    mode, sat = rounding(b)
    a, _, z = ports
    num = 2 if a.t == BOOL else 0
    bounds(ports[num].t, f=65, bottom=-8)
    def rank(t):
        return (8, 0) if t == BOOL else (t[1]-t[0]-t[2], t[2])
    target = b.get("OutDataTypeStr", RULE)
    if target == RULE:
        out = a.t if rank(a.t) > rank(z.t) else z.t
    else:
        out = a.t if target == FIRST else written(target, f=52)
    def select(x, flag, y):
        value, t = (x,a.t) if flag else (y,z.t)
        if out == BOOL:
            return int(value != 0)
        return cast(value, 0 if t == BOOL else t[2], out, mode, sat)
    return lift(ports, lambda xs, _: (out, map(select,*xs)), broadcast=(1,2-num))


def accumulator(t, out, sx, sb, sat):
    s, w, f = t
    full = max(f, 0)
    ends = [sx * v << (full-f) for v in (-(s << (w-1)), (1 << (w-s))-1)]
    # Logical counts are 0/1, but propagation budgets an unsigned byte.
    span = sb * 255 << full
    lo, hi = min(ends)+min(0,span), max(ends)+max(0,span)
    sign = int(lo < 0)
    need = sign + max(hi.bit_length(), (~lo).bit_length() if sign else 0)
    if need <= 32:
        return sign,32,full
    require(out[1] < 32 or out[1] > 32 and not sat,
            f"full Sum range needs {need} bits with {out[1]}-bit destination",
            "The sampled accumulator is unverified at this boundary. If changing the design is acceptable, "
            "write OutDataTypeStr=fixdt(1,31,0) or use a wider-than-32 wrapping output")
    width = max(32, out[1])
    used = need if sat else min(width, need)
    drop = need - used + max(0, 32*((used+31)//32) - width)
    # Preserve the coarser scale during both input casts, before addition.
    fraction = min(full, max(out[2], full-drop))
    if fraction < 0 and not (32 <= w <= 63 and 0 <= f <= 3 and
                             (6 <= out[1] <= 30 or 33 <= out[1] <= 53)):
        unverified("OutDataTypeStr", f"Boolean Sum needs {need} bits and an unverified negative working fraction",
                   f"OutDataTypeStr=fixdt({out[0]},{out[1]},0)")
    return sign, width, fraction


def add(b, ports):
    require(len(ports) == 2 and (ports[0].t == BOOL) != (ports[1].t == BOOL),
            "mixed Sum port types", "Wire one Boolean and one word")
    signs = choice(b.get("Inputs"), ("++", "+-", "-+"), "Inputs")
    choice(b.get("InputSameDT", "off"), ("off",), "InputSameDT")
    choice(b.get("AccumDataTypeStr", RULE), (RULE,), "AccumDataTypeStr")
    mode, sat = rounding(b)
    out = written(b.get("OutDataTypeStr"), f=61)
    num = int(ports[0].t == BOOL)
    t = ports[num].t
    bounds(t, f=65)
    sx, sb = (1 if v == "+" else -1 for v in (signs[::-1] if num else signs))
    acc = accumulator(t, out, sx, sb, sat)
    def total(x, bit):
        u = sx*cast(x, t[2], acc, mode, sat) + sb*cast(bit, 0, acc, mode, sat)
        return cast(cast(u, acc[2], acc, mode, sat), acc[2], out, mode, sat)
    return lift(ports, lambda xs, _: (out, map(total,xs[num],xs[1-num])), broadcast=(1-num,))
