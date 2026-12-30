"""One real sample-based operator on a shared clock, after all older compilers refuse."""
import math
import re
import sys
from fractions import Fraction
from collections import namedtuple

import fxfloat as F
import fxstate_time
from fxstate_pid import controller
import fxgraph_lib as G
from fxstate_defaults import D, S, LIB, BE, PID, FIR, DF, TF, BQ, DTI, DELAY, ENABLE, RESET, RATE, RELAY
from fxstate_filters import fir, recursive, biquad
from fxstate_memory import integrator, memory, rate, relay

HOST = "Intel->x86-64 (Windows64)"
from fxfloat_period import TIMED_PERIODS, PERIODS, RATE_EXTRA, NUMBER, require, clock
Plan = namedtuple("Plan", "kind name port parameters step width n inputs feedback compiled pq run")
Signal = namedtuple("Signal", "type lanes")


def keys(d, allowed, where):
    require(isinstance(d, dict), where, "Expected an object")
    extra = set(d).difference(allowed)
    if extra:
        key = min(extra)
        error = G.GraphError("UNSUPPORTED", where+"."+key, "Outside the recorded floating state settings")
        error.unknown_setting = True
        raise error


def candidate(q, *, timed=False):
    if not isinstance(q, dict) or not isinstance(q.get("inputs"), dict):
        return False
    design = q.get("design")
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict) or not any(
            isinstance(v, dict) and v.get("type") in (D, S) for v in q["inputs"].values()):
        return False
    # A state block inside an unrelated graph cannot explain its refusal.
    # A controlled subsystem has a separate grammar with several blocks.
    stages = []
    for b in blocks.values():
        if not isinstance(b, dict) or not isinstance(b.get("type"), str):
            return False
        if b["type"] not in ("Inport", "Outport"):
            stages.append(b["type"])
    if timed:
        return stages in ([RATE], [PID], [DTI]) or (DTI in stages and ("EnablePort" in stages or "ResetPort" in stages))
    if PID in stages or (DTI in stages and len(stages) != 1):
        return False
    return ("EnablePort" in stages or "ResetPort" in stages or
            len(stages) == 1 and stages[0] in LIB and stages[0] not in (ENABLE, RESET))


def names(n, width):
    return [n] if width == 1 else [f"{n}[{j+1}]" for j in range(width)]


def stream(v, where, canonical=False):
    require(isinstance(v, dict), where, "Expected typed samples")
    t = v.get("type")
    if isinstance(t, dict):
        keys(v, ("type","ints"),where)
        keys(t, ("s","wl","fl"),where+".type")
        v = dict(t, ints=v.get("ints"))
    if t in (D, S):
        field = "hex" if "hex" in v else "vals"
        keys(v, ("type",field), where)
        xs = v.get(field)
        require(isinstance(xs, list) and 0 < len(xs) <= G.MAX_STEPS, where, "Check sample count")
        if field == "hex":
            pattern = re.compile("[0-9A-Fa-f]{%d}" % (16 if t == D else 8))
            words = ("fff8000000000000",) if t == D else ("ffc00000",)
            if canonical:
                words += ("7ff8000000000000",) if t == D else ("7fc00000",)
            data = []
            for h in xs:
                require(isinstance(h, str) and pattern.fullmatch(h), where, "Expected IEEE hex samples")
                x = F.from_hex(h, t)
                require(not math.isnan(x) or h.lower() in words, where,
                        "Use a recorded canonical quiet NaN sign" if canonical else "Only negative canonical quiet source NaNs were recorded")
                data.append(x)
        else:
            # Finite floats fit already. Keep the original predicate for
            # huge integers, non-numbers and non-finite samples.
            try:
                plain = set(map(type, xs)) <= {int, float} and all(map(math.isfinite, xs))
            except OverflowError:
                plain = False
            require(plain and min(xs) >= -sys.float_info.max and max(xs) <= sys.float_info.max or
                    all(type(x) in (int, float) and abs(x) <= sys.float_info.max for x in xs),
                    where, "Write finite samples or supply hex")
            cast = F.to_single if t == S else float
            data = list(map(float, xs)) if t == D else [cast(float(x)) for x in xs]
            require(all(map(math.isfinite, data)), where, "Use hex for nonfinite samples")
    else:
        data = v.get("ints")
        require(isinstance(data, list) and 0 < len(data) <= G.MAX_STEPS, where, "Check control length")
        desc = {k:x for k,x in v.items() if k != "ints"}
        if desc == {"type":"boolean"}:
            require(set(map(type, data)) == {int} and min(data) >= 0 and max(data) <= 1, where, "Expected Boolean 0 or 1")
        else:
            require(desc == {"s":1,"wl":8,"fl":0} and all(type(x) is int for x in desc.values())
                    and set(map(type, data)) == {int} and min(data) >= -128 and max(data) <= 127, where, "Expected signed int8")
            t = "int8"
    return t, data


def circuit(design):
    keys(design, ("blocks","lines"), "design")
    blocks, lines = design["blocks"], design.get("lines")
    require(isinstance(lines, list), "design.lines", "Supply the complete single-stage wiring")
    groups = {}
    for n,b in blocks.items():
        where = "design.blocks."+n
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:/[A-Za-z][A-Za-z0-9_]*)?", n)
                and isinstance(b, dict) and "type" in b and all(isinstance(x,str) and x.isascii() and x.isprintable() for x in b.values()),
                where, "Use simple block names and string dialog values")
        groups.setdefault(b["type"],[]).append(n)
    wires = {}
    for j,line in enumerate(lines):
        where = f"design.lines[{j}]"
        keys(line, ("src","dst","sport","dport"), where)
        a,b = line.get("src"),line.get("dst")
        s,i = line.get("sport",1),line.get("dport",1)
        require(isinstance(a,str) and a in blocks and isinstance(b,str) and b in blocks and
                type(s) is type(i) is int and s == 1 and 1 <= i <= 3 and (b,i) not in wires,
                where, "Check source, destination and port numbers")
        wires[b,i] = a
    def one(k):
        ns = groups.get(k,[])
        require(len(ns)==1, "design.blocks", "Expected one "+k)
        return ns[0]
    y = one("Outport")
    def source(n,i=1):
        require((n,i) in wires, "design.lines", f"Missing input {i} on {n}")
        return wires.pop((n,i))
    end = source(y)
    ins = groups.get("Inport",[])
    require(all("/" not in n for n in [*ins,y]), "design.blocks", "Use root Inports and Outport")
    feedback = False
    roles = {}
    if "EnablePort" in groups or "ResetPort" in groups:
        k, name, p, feedback, roles = subsystem(blocks, groups, one, source, end)
    else:
        name = end
        k = blocks[name]["type"]
        require(k in LIB and k not in (ENABLE,RESET) and len(blocks)==len(ins)+2 and "/" not in name,
                "design.blocks", "Use one recorded floating block")
        b = blocks[name]
        keys(b, (*LIB[k],"type"), "design.blocks."+name)
        p = {**LIB[k], **{key:v for key,v in b.items() if key!="type"}}
        roles["x"] = source(name)
        if p.get("ShowEnablePort")=="on":
            roles["e"] = source(name,len(roles)+1)
        if p.get("ExternalReset","none").lower()!="none" and k != PID:
            roles["r"] = source(name,len(roles)+1)
        if p.get("InitialConditionSource")=="external" and k != PID:
            roles["ic"] = source(name,len(roles)+1)
    require(not wires and sorted(roles.values())==sorted(ins), "design.lines",
            "Supply a separate Inport per data and control port, and one Outport")
    return k,name,y,p,feedback,roles


def subsystem(blocks,groups,one,source,end):
    enabled = "EnablePort" in groups
    k = ENABLE if enabled else RESET
    control = one("EnablePort" if enabled else "ResetPort")
    child = DTI in groups
    state = one(DTI if child else "UnitDelay")
    root = control.split("/")[0]
    feedback = "Sum" in groups
    inner = [control,state]
    p = dict(LIB[k])

    def fields(n,options):
        b = blocks[n]
        keys(b, ("type",*options), "design.blocks."+n)
        p.update({key:b[key] for key in options if key in b})

    if child:
        require(not feedback, "design.blocks", "Use a single integrator in the subsystem")
        p.update(LIB[DTI])
        fields(state, LIB[DTI])
        require(p["InitialConditionSource"]=="internal" and p["ExternalReset"]=="none",
                "design.blocks."+state, "Use an internal IC and the subsystem control only")
    else:
        fields(state, ("InitialCondition",))
    roles = {"e" if enabled else "r":source(control)}
    if enabled:
        fields(control, ("StatesWhenEnabling",))
        out = one("EnabledOutport")
        inner.append(out)
        fields(out, ("OutputWhenDisabled","InitialOutput"))
        require(p["InitialOutput"]!="[]", "design.blocks."+out+".InitialOutput",
                "Supply a scalar InitialOutput. The empty library setting lacks a fresh recording.")
        require(end==out and source(out)==state,"design.lines","Wire the delay to the enabled output" if not child else "Wire the integrator to the enabled output")
    else:
        fields(control, ("ResetTriggerType",))
        require(end==state,"design.lines","Wire the integrator to the root output" if child else "Wire the delay to the root output")
    x = source(state)
    if feedback:
        adder = one("Sum")
        inner.append(adder)
        b = blocks[adder]
        keys(b, ("type","Inputs","AccumDataTypeStr","OutDataTypeStr"), "design.blocks."+adder)
        require(b.get("Inputs","++")=="++" and x==adder and source(adder,2)==state,
                "design.lines","Add data on port 1 to the state on port 2")
        x = source(adder)
    roles["x"] = x
    require(len(blocks)==len(inner)+3 and all(n.startswith(root+"/") for n in inner)
            and root not in [n for n in blocks if n not in inner],
            "design.blocks","Use one subsystem and two root Inports")
    return k,state,p,feedback,roles


def ports(q, roles, y, k, timed, canonical):
    blocks = q["design"]["blocks"]
    for n,b in blocks.items():
        if "Port" in b:
            require(len(b["Port"])<=2,"design.blocks."+n+".Port","Invalid port number")
    G.ordered_ports(blocks, "Inport")
    G.ordered_ports(blocks, "Outport")
    data, compiled, periods, used, lengths = {}, {}, set(), set(), set()
    hw = q.get("hw", {})
    keys(hw, ("ProdHWDeviceType","FixedStep"), "hw")
    require(hw.get("ProdHWDeviceType",HOST)==HOST, "hw.ProdHWDeviceType", "Use the default Intel target")
    if not timed and "FixedStep" in hw:
        periods.add(clock(hw["FixedStep"],"hw.FixedStep",k))
    for role,n in roles.items():
        suffixes = names(n, 1 if n in q["inputs"] else sum(z.startswith(n+"[") for z in q["inputs"]))
        require(1 <= len(suffixes) <= 4, "inputs."+n, "Use a scalar or two to four indexed lanes")
        lanes = []
        t = None
        for key in suffixes:
            ty, xs = stream(q["inputs"].get(key), "inputs."+key, canonical and role=="x")
            require(not lanes or ty==t, "inputs."+key, "Lane types must match")
            t = ty
            lanes.append(xs)
            compiled[key] = t
            used.add(key)
            lengths.add(len(xs))
        data[role] = Signal(t,lanes)
    require(used == q["inputs"].keys() and len(lengths)==1, "inputs", "Supply exactly the wired signals of equal length")
    typ, lanes = data["x"]
    w = len(lanes)
    require(typ in (S,D), "inputs", "Data must be single or double")
    length = lengths.pop()
    count = q.get("nsteps", length)
    require(type(count) is int and 1 <= count <= length,"nsteps","Expected a positive count within the stimulus")
    for role,n in {**roles, "y":y}.items():
        t, rows = data.get(role, data["x"])
        loc = "design.blocks."+n
        b = blocks[n]
        keys(b, ("type","Port","PortDimensions","SampleTime","OutDataTypeStr"),loc)
        if role in ("e","r"):
            good = t in ("boolean","int8") or (k==ENABLE and t==typ and all(map(math.isfinite,rows[0])))
            require(len(rows)==1 and good,loc,"Expected a scalar control of a recorded type")
        else:
            require((len(rows), t)==(w,typ),loc,"Match data width and precision")
        require(b.get("PortDimensions","-1") in ("-1",str(len(rows))),loc+".PortDimensions","Width mismatch")
        require(b.get("OutDataTypeStr",t) in (t,"Inherit: auto"),loc+".OutDataTypeStr","Type mismatch")
        ts = b.get("SampleTime", "-1" if role=="y" else "1")
        if not timed and ts != "-1":
            periods.add(clock(ts,loc+".SampleTime",k))
    require(len(periods)<=1,"design","Use one period without offset")
    step = next(iter(periods),1.)
    if timed:
        step,count = fxstate_time.resolve(q,length,k in (DTI,RATE))
    if k == PID or (k in (ENABLE,RESET) and timed):
        require(all(math.isfinite(x) for lane in lanes for x in lane), "inputs."+roles["x"],
                "Use finite data for PID and conditional integrators")
    if k == RATE and (timed or step in RATE_EXTRA):
        require(all(math.isfinite(x) for lane in lanes for x in lane), "inputs."+roles["x"],
                "Use finite Rate Limiter samples at this period")
    return data,compiled,step,count


class Dialog:
    validated_clock = False
    max_taps = 7

    def __init__(self, k, name, p, t, step, feedback, *, timed=False):
        self.timed = timed
        self.k, self.name, self.p, self.t, self.step = k,name,p,t,step
        self.feedback = feedback
        self.round = F.to_single if t==S else float
        self.pq = {}
        self.where = "design.blocks."+name
        if k == DTI and not timed and not self.validated_clock:
            self.check(step in TIMED_PERIODS, "SampleTime",
                       "Unmeasured time scaling for "+k+". Use 0.001, 1/8000 or 1/48000 instead of 1/2000")

    def check(self, condition, key, message):
        require(condition, self.where+"."+key, message)

    def vary(self, fields):
        for key, value in self.p.items():
            if key not in fields.split() and key!="SampleTime":
                self.check(value==LIB[self.k][key], key, f"Use the library default {LIB[self.k][key]!r}")
        if "SampleTime" in self.p and not self.timed:
            value = self.p["SampleTime"]
            if value != "-1":
                self.check(clock(value, self.where+".SampleTime", self.k)==self.step,"SampleTime","Match the root clock")
            self.p["SampleTime"] = repr(self.step)

    def choice(self, key, choices):
        value = self.p[key]
        self.check(value in choices, key, "Use one of "+", ".join(choices))
        return value

    def cast(self, x, key):
        y = self.round(x)
        self.check(math.isfinite(y),key,"Parameter outside the signal range")
        if y != x:
            self.pq[self.where+"."+key] = dict(written=repr(x), type=self.t, used=repr(y),
                                                 why="rounded to signal precision")
        return y

    def number(self, key, *, wide=False):
        s = self.p[key].strip()
        if s=="eps" and key in ("OffSwitchValue","OnSwitchValue"):
            s = repr(2.**-52)
        self.check(len(s)<=80 and re.fullmatch(NUMBER,s) and math.isfinite(float(s)),key,"Use a finite decimal")
        x = float(s)
        return x if wide else self.cast(x,key)

    def row(self, key, text=None, prefix=""):
        s = (self.p[key] if text is None else text).strip()
        if s.startswith("[") and s.endswith("]"):
            s = s[1:-1].strip()
        elif text is None:
            self.check(re.fullmatch(NUMBER,s),key,"Bracket a coefficient vector")
        self.check(len(s)<=600,key,"Use a short vector")
        words = re.split(r"\s*,\s*|\s+", s)
        limit = self.max_taps if self.k == FIR and key == "Coefficients" else 7
        self.check(1<=len(words)<=limit and all(re.fullmatch(NUMBER,z) and math.isfinite(float(z)) for z in words),
                   key,"Expected real decimal coefficients")
        return [self.cast(float(z),f"{key}[{prefix}{j}]") for j,z in enumerate(words,1)]

    def states(self, key, n, width):
        values = self.row(key)
        self.check(len(values)==1 or width==1 and len(values)==n,key,"Use one common IC or a scalar channel's state vector")
        return values*n if len(values)==1 else values


class Arithmetic:
    def __init__(self, cast):
        self.cast = cast
        self.generated = False

    def op(self, x):
        if x != x:
            self.generated = True
            return F.POS_NAN
        return self.cast(x)

    def add(self,a,b,negative=False):
        if a!=a or b!=b:
            return a if a!=a else b
        return self.op(a-b if negative else a+b)

    def mul(self,a,b):
        if a!=a or b!=b:
            return a if a!=a else b
        return self.op(a*b)

    def mac(self,s,c,x):
        v = self.mul(c,x)
        return v if s is None else self.add(s,v)

    def dot(self,coeff,xs,seed=None):
        y = seed
        for c,x in zip(coeff,xs,strict=True):
            v = self.mul(c,x)
            y = v if y is None else self.add(y,v,seed is not None)
        return y


def resets(mode, xs, n, integral=False):
    """Clock the edge detector every tick, including ticks when state is disabled."""
    mode = mode.lower()
    if mode=="none":
        return [False]*n
    previous = before = 0
    hits = []
    for now in xs[:n]:
        if mode in ("level","level hold","sampled level"):
            hit = now != 0 or (mode=="level" and previous!=0)
        else:
            if integral:
                rise,fall = previous <= 0 < now, previous > 0 >= now
            else:
                rise = previous < 0 <= now or previous == 0 < now and before>=0
                fall = previous > 0 >= now or previous == 0 > now and before<=0
            hit = (rise and mode in ("rising","either")) or (fall and mode in ("falling","either"))
        hits.append(hit)
        before,previous = previous,now
    return hits


OPERATORS = {
    FIR: fir, DF: recursive, TF: lambda ctx, width: recursive(ctx, width, transfer=True),
    PID: controller, BQ: biquad, DTI: integrator, DELAY: memory, RATE: rate, RELAY: relay,
    ENABLE: memory, RESET: memory,
}


def compile_request(q, max_work, *, timed=False):
    keys(q, ("design","inputs","hw","nsteps","stop_time","engine","detail","outputs","diagnostics","cost"),"request")
    require(q.get("engine","auto") in ("auto","python"),"engine","Use auto or Python for floating state")
    k,name,y,p,feedback,roles = circuit(q["design"])
    child = k in (ENABLE,RESET) and "IntegratorMethod" in p
    if timed:
        require(child or k in (PID,DTI,RATE),"design","Expected one time-scaled operator")
    else:
        require(not child and k != PID,"design","Use a supported storage block")
    require(timed or "stop_time" not in q,"stop_time","Use a sample count")
    canonical = timed and k == DTI and p["IntegratorMethod"] == BE
    data,compiled,step,count = ports(q,roles,y,k,timed,canonical)
    t,lanes = data["x"]
    width = len(lanes)
    require(count*width*len(q["design"]["blocks"])<=max_work,"nsteps","Work limit exceeded")
    if feedback:
        for n,b in q["design"]["blocks"].items():
            if b["type"]=="Sum":
                for field in ("AccumDataTypeStr","OutDataTypeStr"):
                    require(b.get(field,t)==t, "design.blocks."+n+"."+field, "Match the data type")
    operator = DTI if child else k
    ctx = Dialog(operator,name,p,t,step,feedback,timed=timed)
    require(k in OPERATORS,ctx.where,"Unrecorded floating operator")
    run = OPERATORS[operator](ctx,width)
    if timed:
        fxstate_time.check_cell(k,p,width,t,ctx.where)
    for n,b in q["design"]["blocks"].items():
        if b["type"] in ("EnablePort","ResetPort"):
            compiled[n] = data["e" if k==ENABLE else "r"].type
        elif b["type"]!="Inport":
            for key in names(n,width):
                compiled[key] = t
    return Plan(k,name,y,p,step,width,count,data,feedback,compiled,ctx.pq,run)


def evaluate(plan):
    t = plan.inputs["x"].type
    a = Arithmetic(F.to_single if t==S else float)
    p = plan.parameters
    mode = p.get("ResetTriggerType",p.get("ExternalReset","none"))
    r = plan.inputs.get("r")
    hits = resets(mode,r.lanes[0] if r else [],plan.n,plan.kind==DTI)
    outputs = {}
    for i,name in enumerate(names(plan.port, plan.width)):
        data = {k:s.lanes[i if len(s.lanes)>1 else 0][:plan.n] for k,s in plan.inputs.items()}
        xs = list(plan.run(a,data,hits))
        outputs[name] = dict(type=t,vals=[v if math.isfinite(v) else None for v in xs],
                             hex=[F.bits(v,t) for v in xs])
    result = dict(status="ok",compiled_types=plan.compiled,outputs=outputs,parameter_quantization=plan.pq)
    if a.generated:
        result["warnings"] = [dict(code="NAN_HOST",message="Generated NaN signs follow the Apple silicon macOS recordings.")]
    return result
