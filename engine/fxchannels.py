"""Recorded single-clock channel graphs, reached only after both existing paths refuse.

Inspect the whole graph, including secondary ports and all dialog fields. A
shape outside these rules keeps its earlier diagnostic. A separate script writer validates export. No C lowering.
"""
import math
import re
import struct
from fractions import Fraction as F

from fxlanes import (BOOL, CHANGE, G, HOST, MULTIPLE, Port, REL, RULE, SAMPLE,
                     V, cast, names, parameter, rounding, rows, vector)

FLOAT = ("single", "double")
PERIODS = (.0001, .001, .01, .016, .025, .07, .1, .125, .25, .3, .5, 1., 2.)
ALARMS = {
    "enable": "StateEnableSignalMustBeScalar",
    "reset": "ResetSignalMustBeScalar",
    "dimensions": "PortDimsMismatch42",
}
FIELDS = {
    "Inport": "Port PortDimensions OutDataTypeStr SampleTime",
    "Outport": "Port PortDimensions",
    "Constant": "Value OutDataTypeStr SampleTime",
    "Product": "Inputs SampleTime OutDataTypeStr Multiplication InputSameDT",
    "MinMax": "Function Inputs OutDataTypeStr SampleTime InputSameDT",
    "Switch": "Criteria Threshold OutDataTypeStr SampleTime InputSameDT",
    "RelationalOperator": "Operator OutDataTypeStr SampleTime InputSameDT",
    "BitSlice": "lidx ridx",
    "BitConcat": "numInputs",
    "DataTypeDuplicate": "NumInputPorts",
    "Delay": "DelayLengthSource DelayLength DelayLengthUpperLimit InitialConditionSource InitialCondition "
             "ExternalReset ShowEnablePort PreventDirectFeedthrough InputProcessing SampleTime UseCircularBuffer "
             "DiagnosticForDelayLength RemoveDelayLengthCheckInGeneratedCode",
    "UnitDelay": "InitialCondition InputProcessing SampleTime",
    "DiscreteIntegrator": "InitialCondition InitialConditionSetting InitialConditionSource ExternalReset "
                          "IntegratorMethod gainval LimitOutput LowerSaturationLimit UpperSaturationLimit "
                          "ShowStatePort ShowSaturationPort SampleTime OutDataTypeStr RndMeth SaturateOnIntegerOverflow",
    "DiscreteFilter": "Numerator Denominator InitialStates FilterStructure NumeratorSource DenominatorSource "
                      "InitialStatesSource InputProcessing ExternalReset SampleTime a0EqualsOne RndMeth "
                      "SaturateOnIntegerOverflow NumCoefDataTypeStr DenCoefDataTypeStr NumProductDataTypeStr "
                      "DenProductDataTypeStr NumAccumDataTypeStr DenAccumDataTypeStr StateDataTypeStr OutDataTypeStr",
    "BiquadFilter": "InputProcessing IIRFiltStruct BiQuadCoeffs ScaleValues IC roundingMode overflowMode "
                    "outputMode outputWordLength outputFracLength",
    "HDLCounter": "CountType CountWordLen CountDataType CountFracLen CountMax CountInit CountFromType "
                  "CountFrom CountStep CountSampTime CountResetPort CountLoadPort CountEnbPort CountDirPort CountHitOutputPort",
    "CounterLimited": "uplimit tsamp",
    "CounterFreeRunning": "NumBits tsamp",
    "Mux": "Inputs",
    "Demux": "Outputs",
    "Gain": "Gain ParamDataTypeStr OutDataTypeStr RndMeth SaturateOnIntegerOverflow SampleTime Multiplication",
    "Sum": "Inputs AccumDataTypeStr OutDataTypeStr RndMeth SaturateOnIntegerOverflow SampleTime",
    **dict.fromkeys(CHANGE, "vinit InputProcessing OutDataTypeStr"),
}


class Outside(Exception):
    """This rule makes no prediction."""


def accept(ok):
    if not ok:
        raise Outside


def fixed(t):
    return isinstance(t, tuple) and len(t) == 3


def dtype(t):
    return t if t in FLOAT else G._tstr(t)


def number(s):
    accept(isinstance(s, str) and len(s) <= 80 and re.fullmatch(
        r'[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?', s.strip()))
    x = float(s)
    accept(math.isfinite(x))
    return x


def integer(s):
    x = number(s)
    accept(x.is_integer())
    return int(x)


def values(s, key, width):
    a = vector(s, key)
    accept(len(a) in (1, width))
    return a * width if len(a) == 1 else a


def inherited(b, **defaults):
    accept(all(b.get(k, v) == v for k, v in defaults.items()))


def delay_hit(mode, r, a, b):
    up = a < 0 <= r or a == 0 < r and b >= 0
    down = a > 0 >= r or a == 0 > r and b <= 0
    return {"None": False, "Rising": up, "Falling": down, "Either": up or down,
            "Level": r != 0 or a != 0, "Level hold": r != 0}[mode]


def control(p, width):
    accept(p.width in (1, width) and p.t in (BOOL, (0,8,0), (1,8,0)))


def lane(p, i):
    return p.lanes[i if p.width > 1 else 0]


def delay(b, ports):
    x, *rest = ports
    t, w = x.t, x.width
    inherited(b, InputProcessing=SAMPLE, InitialConditionSource="Dialog", PreventDirectFeedthrough="off",
              DiagnosticForDelayLength="None", UseCircularBuffer="off", RemoveDelayLengthCheckInGeneratedCode="off")
    kind = b.get("DelayLengthSource", "Dialog")
    length = integer(b.get("DelayLength", "2"))
    limit = integer(b.get("DelayLengthUpperLimit", "100"))
    initial = b.get("InitialCondition", "0")
    mode = b.get("ExternalReset", "None")
    enable = b.get("ShowEnablePort", "off")
    accept(mode in ("None","Rising","Falling","Either","Level","Level hold") and enable in ("off","on"))
    if kind == "Input port":
        accept(length == 2 and len(rest) == 1 and rest[0].t == (0,8,0) and mode == "None" and enable == "off"
               and 2 <= limit <= 16 and number(initial) == 0 and (w > 1 or t[0] == 0))
        select, = rest
        accept(select.width in (1,w))
        if select.width > 1:
            return "dimensions"
        return Port(t, [[row[i-n] if i >= n else 0 for i, raw in enumerate(select.lanes[0])
                         for n in [min(raw, limit)]] for row in x.lanes])
    accept(w > 1 and kind == "Dialog" and length in (1,2,3,4,5,8) and limit == 100)
    accept(len(rest) == int(enable == "on") + int(mode != "None"))
    for p in rest:
        control(p,w)
    en = rest[0] if enable == "on" else None
    rst = rest[-1] if mode != "None" else None
    ic = rows(initial,"InitialCondition")
    if len(ic) == len(ic[0]) == 1:
        ic = [ic[0]*length]*w
    elif length == 1 and len(ic) == 1:
        ic = [[v] for v in ic[0]]
    accept(len(ic) == w and all(len(row) == length for row in ic))
    start = [[parameter(a,t,"InitialCondition") for a in row] for row in ic]
    if en and en.width > 1:
        return "enable"
    if rst and rst.width > 1:
        return "reset"
    return Port(t, delay_rows(x, start, mode, en, rst))


def delay_rows(x, start, mode, en, rst):
    """At a disabled hit retain both queue and output, but advance reset history."""
    result = []
    for i,row in enumerate(x.lanes):
        queue = start[i].copy()
        a = before = held = 0
        ys = []
        for j,u in enumerate(row):
            r = rst.lanes[0][j] if rst else 0
            hit = delay_hit(mode,r,a,before)
            before,a = a,r
            if not en or en.lanes[0][j] > 0:
                if hit:
                    queue = start[i].copy()
                held = queue.pop(0)
                queue.append(u)
            ys.append(held)
        result.append(ys)
    return result


def integrate(b, ports, period):
    from fxscaled import METHODS, coefficients
    x,*rest = ports
    t,w = x.t,x.width
    inherited(b, ShowStatePort="off", ShowSaturationPort="off")
    accept(period in (.125,.25,.5,1.,2.))
    method = b.get("IntegratorMethod",METHODS[0])
    setting = b.get("InitialConditionSetting","Auto")
    mode = b.get("ExternalReset","none")
    source = b.get("InitialConditionSource","internal")
    accept(method in METHODS and setting in ("Auto","Output") and source in ("internal","external"))
    accept(mode in ("none","rising","falling","either","level","sampled level"))
    accept(len(rest) == int(mode != "none")+int(source == "external"))
    rst = rest[0] if mode != "none" else None
    ic = rest[-1] if source == "external" else None
    if rst:
        control(rst,w)
    gains = values(b.get("gainval","1"),"gainval",w)
    accept(all(g in (.25,.5,1,2) for g in gains))
    spec = b.get("OutDataTypeStr",RULE)
    if spec == RULE:
        accept(len(set(gains)) == 1)
    else:
        accept(G.fc._named_type(spec) == t)
        spec = dtype(t)
    factors = [F(g*period/(2 if method == METHODS[2] else 1)) for g in gains]
    out,coef,frac = coefficients(t,factors,spec)
    accept(frac is not None)
    if ic:
        accept(ic.width in (1,w) and ic.t == out and number(b.get("InitialCondition","0")) == 0
               and setting == "Output" and period == 1 and all(g == 1 for g in gains))
    starts = values(b.get("InitialCondition","0"),"InitialCondition",w)
    limited = b.get("LimitOutput","off")
    accept(limited in ("off","on"))
    if limited == "on":
        lower = values(b["LowerSaturationLimit"],"LowerSaturationLimit",w)
        upper = values(b["UpperSaturationLimit"],"UpperSaturationLimit",w)
    else:
        inherited(b, LowerSaturationLimit="-inf", UpperSaturationLimit="inf")
    rm,sat = rounding(b)
    result = []
    for i,row in enumerate(x.lanes):
        start = parameter(starts[i],out,"InitialCondition")
        if limited == "on":
            lo = parameter(lower[i],out,"LowerSaturationLimit")
            hi = parameter(upper[i],out,"UpperSaturationLimit")
            accept(lo <= start <= hi)
        def limit(z):
            return max(lo,min(hi,z)) if limited == "on" else z
        def add(z,h):
            return limit(cast(z+h,out[2],out,rm,sat))
        ys = []
        prev = 0
        for j,u in enumerate(row):
            r = lane(rst,i)[j] if rst else 0
            rise,fall = prev <= 0 < r, prev > 0 >= r
            load = j == 0 or {"none":False,"rising":rise,"falling":fall,"either":rise or fall,
                              "level":prev != 0 or r != 0,"sampled level":r != 0}[mode]
            prev = r
            if load:
                state = limit(lane(ic,i)[j] if ic else start)
            inc = cast(u*coef[i],out[2]+frac,out,rm,sat)
            if method != METHODS[0] and (not load or setting == "Auto"):
                state = add(state,inc)
            ys.append(state)
            if method != METHODS[1]:
                state = add(state,inc)
        result.append(ys)
    return Port(out,result)


def filters(b, ports):
    x,*rest = ports
    t,w = x.t,x.width
    accept(t[0] and t[2] >= 0)
    bq = b["type"] == "BiquadFilter"
    frame = False
    result_type = t
    mode = "None"
    if bq:
        accept(not rest)
        processing = b.get("InputProcessing","Columns as channels (frame based)")
        accept(processing in (SAMPLE,"Columns as channels (frame based)"))
        frame = processing != SAMPLE
        coeff = rows(b["BiQuadCoeffs"],"BiQuadCoeffs")
        accept(len(coeff) in (1,2))
        scale = vector(b.get("ScaleValues","1"),"ScaleValues")
        if scale == [1]:
            scale = [1]*(len(coeff)+1)
        accept(len(scale) == len(coeff)+1 and scale[-1] == 1 and all(s in (.5,1) for s in scale))
        form = b.get("IIRFiltStruct","Direct form II transposed")
        output = b.get("outputMode","Same as accumulator")
        accept(output in ("Same as accumulator","Binary point scaling"))
        if output == "Binary point scaling":
            result_type = (1,integer(b["outputWordLength"]),integer(b["outputFracLength"]))
            accept(result_type == (1,16,12))
        rm,sat = rounding(dict(RndMeth=b.get("roundingMode","Floor"),
                               SaturateOnIntegerOverflow=b.get("overflowMode","off")))
        initial = rows(b.get("IC","0"),"IC")
    else:
        inherited(b, NumeratorSource="Dialog", DenominatorSource="Dialog", InitialStatesSource="Dialog",
                  InputProcessing=SAMPLE, a0EqualsOne="off", FilterStructure="Direct form II")
        for k in ("Num","Den"):
            accept(G.fc._named_type(b[k+"CoefDataTypeStr"]) == (1,16,14))
        for k in ("NumProduct","DenProduct","NumAccum","DenAccum","State","Out"):
            accept(G.fc._named_type(b[k+"DataTypeStr"]) == t)
        mode = b.get("ExternalReset","None")
        accept(mode in ("None","Rising","Falling","Either") and len(rest) == int(mode != "None"))
        if rest:
            control(rest[0],w)
        num,den = (vector(b[k],k) for k in ("Numerator","Denominator"))
        accept(len(num) == len(den) == 3)
        coeff,scale,form = [num+den],[1],"Direct form II"
        rm,sat = rounding(b)
        initial = rows(b.get("InitialStates","0"),"InitialStates")
    accept(form in ("Direct form II","Direct form II transposed"))
    accept(all(len(c) == 6 and c[3] == 1 and all(abs(v) <= 1 and (v*8).is_integer() for v in c) for c in coeff))
    if len(initial) == len(initial[0]) == 1:
        initial = [[initial[0][0]]*w for _ in range(2*len(coeff))]
    else:
        accept(not frame and len(coeff) == 1 and len(initial) == 2 and all(len(row) == w for row in initial))
    states = [[parameter(v,t,"IC") for v in row] for row in initial]
    if rest and rest[0].width > 1:
        return "reset"
    def fit(z):
        return cast(z,t[2],t,rm,sat)
    def mul(c,z):
        return cast(c*z,t[2]+3,t,rm,sat)
    data = [[u for hit in zip(*x.lanes) for u in hit]] if frame else x.lanes
    for m,c in enumerate(coeff):
        b0,b1,b2,_,a1,a2 = (int(v*8) for v in c)
        gain = int(scale[m]*8)
        next_rows = []
        for i,row in enumerate(data):
            start = states[2*m][i],states[2*m+1][i]
            s1,s2 = start
            prev = before = 0
            ys = []
            for j,u in enumerate(row):
                if rest:
                    r = rest[0].lanes[0][j]
                    if delay_hit(mode,r,prev,before):
                        s1,s2 = start
                    before,prev = prev,r
                v = mul(gain,u)
                if form == "Direct form II":
                    h = fit(fit(v-mul(a1,s1))-mul(a2,s2))
                    z = fit(fit(mul(b0,h)+mul(b1,s1))+mul(b2,s2))
                    s1,s2 = h,s1
                else:
                    z = fit(mul(b0,v)+s1)
                    s1 = fit(fit(mul(b1,v)+s2)-mul(a1,z))
                    s2 = fit(mul(b2,v)-mul(a2,z))
                ys.append(z)
            next_rows.append(ys)
        data = next_rows
    if frame:
        data = [data[0][i::w] for i in range(w)]
    return Port(result_type,[[cast(z,t[2],result_type,rm,sat) for z in row] for row in data])


def stateless(b, ports):
    k = b["type"]
    x = ports[0]
    t,w = x.t,x.width
    accept(all(p.width == w for p in ports))
    inherited(b, InputSameDT="off")
    if k in CHANGE:
        inherited(b, InputProcessing=SAMPLE)
        accept(len(ports) == 1 and fixed(t) and t[1] <= 32 and t[2] <= 27)
        spec = b.get("OutDataTypeStr","boolean")
        accept(spec in ("uint8","boolean"))
        ic = values(b.get("vinit","0"),"vinit",w)
        result = []
        for row,v in zip(x.lanes,ic):
            prev = parameter(v,t,"vinit")
            result.append([int(CHANGE[k](a,z)) for a,z in zip(row,[prev]+row[:-1])])
        return Port(BOOL if spec == "boolean" else (0,8,0),result)
    if k == "BitSlice":
        hi,lo = integer(b.get("lidx","7")),integer(b.get("ridx","0"))
        accept(len(ports) == 1 and fixed(t) and w == 1 and 0 <= lo < t[1] and lo <= hi <= t[1]+2)
        width = hi-lo+1
        return Port((0,width,0),[[(v % (1 << t[1]) >> lo) % (1 << width) for v in x.lanes[0]]])
    if k == "BitConcat":
        accept(w == 1 and 2 <= len(ports) == integer(b.get("numInputs","2")) <= 4)
        accept(all(fixed(p.t) for p in ports[:-1]) and ports[-1].t not in FLOAT)
        size = sum(p.bits for p in ports)
        accept(3 <= size <= 96)
        result = [0]*len(x.lanes[0])
        for p in ports:
            result = [(a << p.bits) | (z & ((1 << p.bits)-1)) for a,z in zip(result,p.lanes[0])]
        return Port((0,size,0),[result])
    accept(len(ports) == (3 if k == "Switch" else 2))
    u = ports[1]
    if k == "DataTypeDuplicate":
        accept(w == 1 and integer(b.get("NumInputPorts","2")) == 2 and fixed(t) and t == u.t)
        return x
    for p in ports:
        if fixed(p.t):
            accept(8 <= p.t[1] <= 32 and 0 <= p.t[2] <= 16)
    def real(p,i):
        if fixed(p.t):
            return [math.ldexp(z,-p.t[2]) for z in p.lanes[i]]
        return p.lanes[i]
    if k == "RelationalOperator":
        inherited(b, OutDataTypeStr="boolean")
        accept((u.t == BOOL and (t == BOOL or fixed(t))) or (w == 1 and t == u.t == "single"))
        cmp = REL[b.get("Operator","<=")]
        return Port(BOOL,[[int(cmp(a,z)) for a,z in zip(real(x,i),real(u,i))] for i in range(w)])
    inherited(b, OutDataTypeStr=RULE)
    if k == "Switch":
        accept(w == 1 and t == ports[2].t == "double" and fixed(u.t) and u.t[0])
        cmp = {"u2 > Threshold": REL[">"],"u2 >= Threshold": REL[">="]}[b.get("Criteria","u2 > Threshold")]
        threshold = number(b.get("Threshold","0"))
        accept(threshold.is_integer() and -1 <= threshold <= 2)
        data = [a if cmp(c,threshold) else z for a,c,z in zip(*(real(p,0) for p in ports))]
        return Port(t,[data])
    if k == "Product":
        accept(b.get("Inputs","2") in ("2","**"))
        inherited(b, Multiplication="Element-wise(.*)")
        if fixed(t) and u.t == BOOL:
            return Port(t,[[a if c else 0 for a,c in zip(a_row,c_row)] for a_row,c_row in zip(x.lanes,u.lanes)])
        op = lambda a,z: a*z
    else:
        accept(k == "MinMax" and b["Inputs"] == "2")
        op = {"min":min, "max":max}[b.get("Function","min")]
    accept(w == 1 and ((fixed(t) and u.t == "double") or (k == "Product" and t == "double" and fixed(u.t))))
    data = list(map(op,real(x,0),real(u,0)))
    accept(all(math.isfinite(z) for z in data))
    return Port("double",[data])


def hdl(b, rst, en, ticks):
    inherited(b, CountDataType="Unsigned", CountFromType="Initial value", CountLoadPort="off",
              CountDirPort="off", CountHitOutputPort="off")
    accept(b["CountResetPort"] == b["CountEnbPort"] == "on" and rst.t == en.t == BOOL)
    accept(rst.width == en.width and integer(b.get("CountWordLen","8")) == 8)
    kind = b.get("CountType","Count limited")
    frac = integer(b.get("CountFracLen","0"))
    accept(kind in ("Count limited","Modulo","Free running") and frac in (0,2) and (kind != "Modulo" or frac == 0))
    t = (0,8,frac)
    start,step,top = (integer(b.get(k,v)) << frac for k,v in
                      (("CountInit","0"),("CountStep","1"),("CountMax","25")))
    accept(0 <= start < top < 256 and 0 < step <= top-start and
           (kind != "Count limited" or step == 1 << frac))
    accept(integer(b.get("CountFrom","0")) << frac == start)
    if rst.width > 1:
        return "dimensions"
    z = start
    data = []
    for j in range(ticks):
        data.append(z)
        if rst.lanes[0][j]:
            z = start
        elif en.lanes[0][j]:
            if kind == "Modulo":
                z = start + (z+step-start) % (top-start+1)
            elif kind == "Count limited" and z == top:
                z = start
            else:
                z = (z+step) % 256
    return Port(t,[data])


def timer(b,ticks):
    if b["type"] == "CounterLimited":
        m = integer(b.get("uplimit","7")) + 1
        accept(3 <= m <= 65537)
        w = next(w for w in (8,16,32) if m <= 1 << w)
    else:
        w = integer(b.get("NumBits","16"))
        accept(2 <= w <= 32)
        m = 1 << w
    return Port((0,w,0),[[j % m for j in range(ticks)]])


class Circuit:
    fields = FIELDS

    def __init__(self,q,read_inputs,max_work):
        import parameter_door
        import fxrequest
        parameter_door.check_request(q)
        fxrequest.plain_digits(q)
        accept(isinstance(q,dict) and set(q) <= {"design","inputs","nsteps","hw","engine","outputs","diagnostics","detail"})
        accept(q.get("engine","auto") in ("auto","python") and q.get("diagnostics",False) is False)
        hw = q.get("hw",{})
        accept(isinstance(hw,dict) and set(hw) <= {"ProdHWDeviceType","FixedStep"}
               and hw.get("ProdHWDeviceType",HOST) == HOST)
        d = q["design"]
        accept(isinstance(d,dict) and set(d) == {"blocks","lines"} and isinstance(d["lines"],list)
               and isinstance(d["blocks"],dict))
        self.blocks = blocks = d["blocks"]
        accept(2 <= len(blocks) <= 24 and len(d["lines"]) <= 32)
        wires = {n:{} for n in blocks}
        for edge in d["lines"]:
            accept(isinstance(edge,dict) and set(edge) <= {"src","sport","dst","dport"})
            src,dst = edge["src"],edge["dst"]
            sp,dp = edge.get("sport",1),edge.get("dport",1)
            accept(src in blocks and dst in blocks and type(sp) is int and 1 <= sp <= 8
                   and type(dp) is int and 1 <= dp <= 8 and dp not in wires[dst])
            wires[dst][dp] = src,sp
        self.ins = {n:[ports[i+1] for i in range(len(ports))] for n,ports in wires.items()}
        inputs = q.get("inputs",{})
        accept(isinstance(inputs,dict) and len(inputs) <= 32)
        keys,periods = {},set()
        if "FixedStep" in hw:
            periods.add(number(str(hw["FixedStep"])))
        for n,b in blocks.items():
            accept(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*",n) and isinstance(b,dict))
            k = b["type"]
            accept(k in self.fields and set(b) <= {"type",*self.fields[k].split()} and
                   all(isinstance(v,str) and len(v) <= 2048 for v in b.values()))
            if k == "Inport":
                w = 1 if n in inputs else sum(key.startswith(n+"[") for key in inputs)
                accept(1 <= w <= 8 and not wires[n])
                keys[n] = names(n,w)
            if k in ("CounterLimited","CounterFreeRunning","HDLCounter"):
                periods.add(number(b.get("CountSampTime" if k == "HDLCounter" else "tsamp","1")))
            elif k == "Constant":
                accept(b.get("SampleTime","inf").lower() == "inf" and not wires[n])
            elif k == "Inport" or "SampleTime" in b:
                p = number(b.get("SampleTime","1"))
                if p != -1:
                    periods.add(p)
        V.check_ports(d)
        accept(len(periods) == 1 and next(iter(periods)) in PERIODS)
        self.period = periods.pop()
        self.y, = [n for n in blocks if self.kind(n) == "Outport"]
        (self.root,sp), = self.ins[self.y]
        accept(sp == 1 and self.root != self.y)
        self.used = {self.y}
        self.ports = {}
        accept(set(inputs) == {key for seq in keys.values() for key in seq})
        # Split out finite floating inputs. Use the engine reader unchanged
        # for stored words, including samples past a requested prefix.
        floats = {k:v for k,v in inputs.items() if isinstance(v,dict) and v.get("type") in FLOAT}
        words = {k:v for k,v in inputs.items() if k not in floats}
        class Sources:
            inports = list(words)
            multirate = False
        types,data,length = read_inputs(dict(q,inputs=words),Sources)
        for k,v in floats.items():
            accept(set(v) == {"type","vals"} and isinstance(v["vals"],list))
            vals = v["vals"]
            accept(length is None or length == len(vals))
            length = len(vals)
            accept(all(type(z) in (int,float) and math.isfinite(z) for z in vals))
            types[k] = v["type"]
            data[k] = [struct.unpack(">f",struct.pack(">f",z))[0] for z in vals] if v["type"] == "single" else list(map(float,vals))
            accept(all(math.isfinite(z) for z in data[k]))
        self.ticks = q.get("nsteps",length)
        accept(type(self.ticks) is int and 1 <= self.ticks <= G.MAX_STEPS and
               (length is None or self.ticks <= length) and self.ticks*len(blocks)*8 <= max_work)
        for n,seq in keys.items():
            t = types[seq[0]]
            accept(all(types[s] == t for s in seq))
            if fixed(t):
                accept(2 <= t[1] <= 64 and -1 <= t[2] <= 58)
            accept(all(type(v) is int for key in seq for v in data[key]) if t == BOOL else True)
            accept(blocks[n].get("OutDataTypeStr","Inherit: auto") in ("Inherit: auto",dtype(t)))
            accept(blocks[n].get("PortDimensions","-1") in ("-1",str(len(seq))))
            self.ports[n] = Port(t,[data[s][:self.ticks] for s in seq])

    def kind(self,n):
        return self.blocks[n]["type"]

    def take(self,edge,kind):
        n,sp = edge
        accept(sp == 1 and self.kind(n) == kind)
        self.used.add(n)
        return n

    def source(self,edge):
        return self.ports[self.take(edge,"Inport")]

    def control_source(self,edge):
        n,sp = edge
        if self.kind(n) != "Demux":
            return self.source(edge)
        self.used.add(n)
        src, = self.ins[n]
        port = self.source(src)
        accept(integer(self.blocks[n]["Outputs"]) == port.width and sp <= port.width)
        return Port(port.t,[port.lanes[sp-1]])

    def count(self,edge):
        n,sp = edge
        accept(sp == 1)
        self.used.add(n)
        k = self.kind(n)
        if k == "HDLCounter":
            accept(self.period == 1)
            r,e = self.ins[n]
            result = hdl(self.blocks[n],self.control_source(r),self.control_source(e),self.ticks)
        else:
            accept(k in ("CounterLimited","CounterFreeRunning") and not self.ins[n])
            result = timer(self.blocks[n],self.ticks)
        if isinstance(result,Port):
            self.ports[n] = result
        return result

    def register(self):
        n = self.root
        b = self.blocks[n]
        inherited(b, InputProcessing=SAMPLE)
        feed, = self.ins[n]
        k = self.kind(feed[0])
        if k == "Sum":
            diff = self.take(feed,"Sum")
            data,scale = self.ins[diff]
            gain = self.take(scale,"Gain")
            accept(self.ins[gain] == [(n,1)])
            x = self.source(data)
        elif k == "Switch":
            reset = self.take(feed,"Switch")
            zero,r,data = self.ins[reset]
            c = self.take(zero,"Constant")
            mux = self.take(data,"Switch")
            inp,e,back = self.ins[mux]
            accept(back == (n,1))
            x,rst,en = self.source(inp),self.source(r),self.source(e)
            accept(en.t == rst.t == BOOL and en.width in (1,x.width) and rst.width in (1,x.width))
            accept(number(self.blocks[c]["Value"]) == 0 and G.fc._named_type(self.blocks[c]["OutDataTypeStr"]) == x.t)
            for name in (mux,reset):
                switch = self.blocks[name]
                accept(switch["Criteria"] == "u2 ~= 0" and G.fc._named_type(switch["OutDataTypeStr"]) == x.t)
                inherited(switch,InputSameDT="off",Threshold="0")
        else:
            x = self.source(feed)
        t,w = x.t,x.width
        accept(w > 1 and fixed(t) and 8 <= t[1] <= 32 and t[2] <= 27)
        if k == "Sum":
            a,g = self.blocks[diff],self.blocks[gain]
            accept(a["Inputs"] == "+-" and G.fc._named_type(a["AccumDataTypeStr"]) == t)
            for block in (a,g):
                accept(G.fc._named_type(block["OutDataTypeStr"]) == t and rounding(block) == ("Floor",False))
            inherited(g,Multiplication="Element-wise(K.*u)")
            accept(G.fc._named_type(g["ParamDataTypeStr"]) == (1,16,12))
            factors = values(g["Gain"],"Gain",w)
            accept(all(.125 <= v <= 2 and (8*v).is_integer() for v in factors))
        start = values(b.get("InitialCondition","0"),"InitialCondition",w)
        data = []
        for i,row in enumerate(x.lanes):
            state = parameter(start[i],t,"InitialCondition")
            ys = []
            for j,u in enumerate(row):
                ys.append(state)
                if k == "Sum":
                    v = cast(state*int(factors[i]*8),t[2]+3,t,"Floor",False)
                    state = cast(u-v,t[2],t,"Floor",False)
                elif k == "Switch":
                    if lane(rst,i)[j]:
                        state = 0
                    elif lane(en,i)[j]:
                        state = u
                else:
                    state = u
            data.append(ys)
        return Port(t,data)

    def compute(self):
        n = self.root
        self.used.add(n)
        b = self.blocks[n]
        k = b["type"]
        incoming = self.ins[n]
        if k == "Inport":
            # Data Type Duplicate constrains the wires and has no output.
            check, = [key for key in self.blocks if self.kind(key) == "DataTypeDuplicate"]
            self.used.add(check)
            accept(self.ins[check][0] == (n,1))
            return stateless(self.blocks[check],[self.source(edge) for edge in self.ins[check]])
        if k == "Mux":
            accept(2 <= len(incoming) == integer(b["Inputs"]) <= 8)
            ports = [self.count(edge) for edge in incoming]
            accept(all(isinstance(p,Port) and p.t == ports[0].t and p.width == 1 for p in ports))
            return Port(ports[0].t,[p.lanes[0] for p in ports])
        if k in ("CounterLimited","CounterFreeRunning","HDLCounter"):
            return self.count((n,1))
        if k == "UnitDelay":
            return self.register()
        ports = []
        for edge in incoming:
            if self.kind(edge[0]) == "Constant":
                accept(k in ("Product","MinMax") and len(ports) == 1)
                c = self.take(edge,"Constant")
                p = self.blocks[c]
                accept(p.get("OutDataTypeStr","double") == "double")
                val = number(p.get("Value","1"))
                self.ports[c] = Port("double",[[val]*self.ticks])
                ports.append(self.ports[c])
            else:
                ports.append(self.source(edge))
        accept(ports and k != "DataTypeDuplicate")
        if k in ("Delay","DiscreteIntegrator","BiquadFilter","DiscreteFilter"):
            t = ports[0].t
            accept(fixed(t) and 8 <= t[1] <= 32 and -1 <= t[2] <= 27)
            if k == "Delay":
                return delay(b,ports)
            accept(ports[0].width > 1)
            if k == "DiscreteIntegrator":
                return integrate(b,ports,self.period)
            return filters(b,ports)
        return stateless(b,ports)

    def reply(self,q):
        result = self.compute()
        accept(self.used == set(self.blocks))
        want = q.get("outputs","outports")
        if isinstance(result,str):
            accept(want == "outports" and "PortDimensions" not in self.blocks[self.y])
            where = "design.blocks."+self.root
            exc = G.GraphError("SIMULINK_ERROR",where,
                self.kind(self.root)+" requires scalar control ports here. Use one control for the entire vector.")
            exc.more = {"error_id":MULTIPLE+"Simulink:Engine:"+ALARMS[result]}
            raise exc
        accept(self.blocks[self.y].get("PortDimensions","-1") in ("-1",str(result.width)))
        self.ports[self.root] = self.ports[self.y] = result
        compiled,signals = {},{}
        for n,p in self.ports.items():
            for name,row in zip(names(n,p.width),p.lanes):
                compiled[name] = dtype(p.t)
                signals[name] = p.t,row
        if want == "outports":
            want = names(self.y,result.width)
        elif want == "all":
            accept(set(self.ports) == set(self.blocks))
            want = list(signals)
        accept(isinstance(want,list) and want and all(isinstance(x,str) and x in signals for x in want))
        outputs = {}
        for name in want:
            t,row = signals[name]
            if t == BOOL:
                outputs[name] = {"type":"boolean","bool":row}
            elif t in FLOAT:
                fmt = ">d" if t == "double" else ">f"
                outputs[name] = dict(type=t,vals=row,hex=[struct.pack(fmt,x).hex() for x in row])
            else:
                outputs[name] = dict(type=dtype(t),s=t[0],wl=t[1],fl=t[2],ints=row)
        return dict(status="ok",outputs=outputs,compiled_types=compiled,compiled_port_types={},
                    hw={"ProdHWDeviceType":HOST},hw_default="ProdHWDeviceType" not in q.get("hw",{}),
                    metrics=dict(nsteps=self.ticks,nblocks=len(self.blocks),engine="python"),
                    export=dict(possible=False,code="UNSUPPORTED",where="design",
                                message="These channel graphs support simulation only."))


def answer(q, read_inputs, max_work):
    """Return None to keep the original error on any unsupported or malformed shape."""
    try:
        return Circuit(q,read_inputs,max_work).reply(q)
    except G.GraphError as e:
        if (getattr(e,"more",{}).get("error_id") in
                {MULTIPLE+"Simulink:Engine:"+v for v in ALARMS.values()}):
            raise
    except (Outside, KeyError, IndexError, ValueError, TypeError, ArithmeticError, struct.error):
        pass
    return None
