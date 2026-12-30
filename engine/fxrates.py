"""Refusal-only homogeneous sampled graphs. Schedule exactly, stamp in binary64."""
from fractions import Fraction
from graphlib import CycleError, TopologicalSorter
from types import SimpleNamespace
import math
import re
import struct

import blockspec
import fxgraph_lib as G

HOST = "Intel->x86-64 (Windows64)"
HW = dict(ProdHWDeviceType=HOST, SolverType="Fixed-step", Solver="FixedStepDiscrete",
          SolverMode="SingleTasking", StartTime="0", AutoInsertRateTranBlk="off",
          ParameterOverflowMsg="error", ParameterDowncastMsg="error",
          ParameterPrecisionLossMsg="none", IntegerOverflowMsg="none", IntegerSaturationMsg="none")
STEPS = {Fraction(h) for h in ("1e-4","0.001","0.01","1/8000","1/48000","1","0.1")}
FLOAT = ("double", "single")
RT = "RateTransition"
ZOH = "ZeroOrderHold"
DELAY = "UnitDelay"
SAMPLE = "Elements as channels (sample based)"
DOWN = "Downsample"
UP = "Upsample"
REPEAT = "Repeat"
DSP = {DOWN:"DownsamplingFactor", UP:"UpsamplingFactor", REPEAT:"N"}
MULTI = "Allow multirate processing"
SINGLE = "Enforce single-rate processing"
BRIDGES = {RT,ZOH,*DSP}
OPTIONS = "FactorSource RateOptions InputProcessing "
RULE = "Inherit: Inherit via internal rule"
CONVERT, FIR = "DataTypeConversion", "DiscreteFir"
MATH = {"Gain","Sum",CONVERT,FIR}
ARITH = "OutMin OutMax LockScale RndMeth SaturateOnIntegerOverflow SampleTime OutDataTypeStr "
FIR_SETTINGS = dict(CoefSource="Dialog parameters",FilterStructure="Direct form",InputProcessing=SAMPLE,
                    ExternalReset="None",ShowEnablePort="off",CoefDataTypeStr="Inherit: Same word length as input",
                    CoefMin="[]",CoefMax="[]",ProductDataTypeStr=RULE,AccumDataTypeStr=RULE,
                    OutDataTypeStr="Inherit: Same as input")
FIELDS = {
    "Gain": ARITH+"Gain ParamDataTypeStr Multiplication ParamMin ParamMax",
    "Sum": ARITH+"Inputs InputSameDT IconShape AccumDataTypeStr",
    CONVERT: ARITH+"ConvertRealWorld",
    FIR: ARITH+"Coefficients InitialStates "+" ".join(FIR_SETTINGS),
    REPEAT: OPTIONS+"N ic",
    UP: OPTIONS+"UpsamplingFactor SampleOffset InitialConditions",
    DOWN: OPTIONS+"DownsamplingFactor SampleOffset InitialConditions AllowArbitraryFixedInput",
    ZOH: "SampleTime",
    DELAY: "SampleTime InitialCondition InputProcessing",
    "Inport": "SampleTime PortDimensions OutDataTypeStr",
    "Outport": "PortDimensions",
    RT: "Integrity Deterministic InitialCondition OutPortSampleTimeOpt OutPortSampleTime OutPortSampleTimeMultiple",
}


def candidate(q):
    if not isinstance(q, dict) or not isinstance(q.get("design"), dict):
        return False
    blocks = q["design"].get("blocks")
    return (isinstance(blocks, dict)
            and all(isinstance(b, dict) and isinstance(b.get("type"), str) for b in blocks.values())
            and any(b["type"] in BRIDGES for b in blocks.values())
            and any(b["type"] == "Inport" for b in blocks.values()))


def require(test, where, message):
    if not test:
        raise G.GraphError("UNSUPPORTED", where, message)


def number(x, where):
    s = str(x).strip()
    require(len(s) <= 64 and re.fullmatch(r"[+-]?(?:(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,3})?|\d+/[1-9]\d*)", s),
            where, "Use a finite scalar decimal or whole-number ratio")
    # (a fraction has no minus zero: Simulink's first output was -0 where this road gave +0: a test)
    require(Fraction(s) or s[0] != "-", where, "A minus zero is not settled in a design of several sample rates: write 0")
    return Fraction(s)


def label(t):
    return t if t in FLOAT else G._tstr(t)


def valid(t, where):
    if isinstance(t, tuple):
        require(2 <= t[1] <= 32 and 0 <= t[2] <= 16, where, "Use 2..32 bits and 0..16 fractional bits")
    return t


def cast(x, t, where, param=False, saturate=True):
    if t == G.BOOL:
        return int(x != 0)
    if t in FLOAT:
        v = float(x)
        if t == "single":
            v = struct.unpack(">f", struct.pack(">f", v))[0]
        require(math.isfinite(v), where, "Use finite floating-point values")
        return v
    s, w, f = t
    lo, hi = -(s << (w-1)), (1 << (w-s))-1
    z = x * (1 << f)
    require(math.isfinite(z), where, "Use a finite scaled value")
    if param and not lo-1 < z <= hi+1:
        err = G.GraphError("SIMULINK_ERROR", where, "Initial condition overflows "+label(t))
        err.more = {"error_id": "SimulinkFixedPoint:util:fxpParameterOverflow"}
        raise err
    code = math.floor(z)
    if param and z-code >= .5:
        code += 1
    code = min(hi, max(lo, code)) if saturate else (code-lo) % (1 << w) + lo
    return code / (1 << f)


def lanes(n, w):
    return [n] if w == 1 else [f"{n}[{j+1}]" for j in range(w)]


def sources(q, names, read_inputs):
    data = q.get("inputs")
    require(isinstance(data, dict), "inputs", "Supply each Inport at its own sample period")
    width = 1 if names[0] in data else sum(k.startswith(names[0]+"[") for k in data)
    require(1 <= width <= 4 and set(data) == {l for n in names for l in lanes(n, width)},
            "inputs", "Use equally wide ports of one to four lanes in order, e.g. x[1], x[2]")
    fixed = {n:v for n,v in data.items() if not isinstance(v,dict) or v.get("type") not in FLOAT}
    ts, words, _ = read_inputs({"inputs":fixed}, SimpleNamespace(inports=list(fixed), multirate=True))
    for l, v in data.items():
        loc = "inputs."+l
        if l in fixed:
            t = valid(ts[l], loc)
            scale = 1 if t == G.BOOL else 1 << t[2]
            words[l] = [int(x) if t == G.BOOL else x/scale for x in words[l]]
        else:
            ts[l] = v["type"]
            require(set(v) == {"type","vals"} and isinstance(v["vals"],list)
                    and all(type(x) in (float,int) for x in v["vals"]), loc, "Supply real samples in vals")
            words[l] = [cast(x, ts[l], loc) for x in v["vals"]]
    types, rows = {}, {}
    for n in names:
        keys = lanes(n, width)
        types[n] = ts[keys[0]]
        require(all(ts[k] == types[n] and len(words[k]) == len(words[keys[0]]) and words[k] for k in keys),
                "inputs."+n, "Provide nonempty matching lane types and lengths")
        rows[n] = list(zip(*(words[k] for k in keys)))
    return width, types, rows


def params(b, loc):
    k = b["type"]
    require(k in FIELDS, loc, k+" is outside the sampled rate graph")
    for name, value in b.items():
        require(name == "type" or name in FIELDS[k].split() and isinstance(value, str),
                loc+"."+name, "Use supported dialog fields with text values")
    p = {**blockspec.DEFAULTS.get(k,{}), **blockspec.JSON_LIBRARY_DEFAULTS.get(k,{}), **b}
    if k == FIR and p["OutDataTypeStr"] == "double":
        err = G.GraphError("SIMULINK_ERROR", loc+".OutDataTypeStr",
                           "DiscreteFir rejects literal double. Use Inherit: Same as input with double data")
        err.more = {"error_id":"SimulinkBlock:Foundation:UdtInvalidValue SimulinkBlock:Foundation:UdtInvBuiltin"}
        raise err
    if k == RT:
        require(p["OutPortSampleTimeOpt"] == "Specify" and p["OutPortSampleTimeMultiple"] == "1"
                and all(p[f] in ("on","off") for f in ("Integrity","Deterministic")), loc,
                "Specify the transition period and on/off flags")
    if k == DELAY:
        require(p.get("InputProcessing",SAMPLE) == SAMPLE, loc, "Use sample-based Unit Delay")
    if k in DSP:
        require(p.get("InputProcessing") == SAMPLE, loc+".InputProcessing",
                "Library default is frame based. Specify "+SAMPLE)
        require(p.get("FactorSource","Dialog parameter") == "Dialog parameter"
                and p.get("AllowArbitraryFixedInput","on") == "on"
                and p["RateOptions"] in (SINGLE,MULTI),loc,"Use a dialog factor and a supported rate option")
        f = number(p[DSP[k]],loc+"."+DSP[k])
        phase = number(p.get("SampleOffset","0"),loc+".SampleOffset")
        require(f.denominator == phase.denominator == 1 and 2 <= f <= 20 and 0 <= phase < f,
                loc,"Use integer K from 2 to 20 and phase 0 through K-1")
        p.update(factor=int(f),phase=int(phase))
    return p


def wiring(d, blocks, stages=None):
    lines = d.get("lines")
    require(set(d) == {"blocks","lines"} and isinstance(lines,list), "design", "Use blocks and lines")
    arity = {"Inport":0, "Sum":2}
    if stages:
        arity.update(stages.ARITY)
    src = {n:[None]*arity.get(b["type"],1) for n,b in blocks.items()}
    for l in lines:
        require(isinstance(l,dict) and set(l) <= {"src","dst","sport","dport"}
                and all(isinstance(l.get(k),str) and l[k] in blocks for k in ("src","dst")),
                "design.lines", "Wire named blocks")
        a,n,i = l["src"],l["dst"],l.get("dport",1)
        require(type(i) is int and 1 <= i <= len(src[n]) and src[n][i-1] is None
                and type(l.get("sport",1)) is int and l.get("sport",1) == 1 and blocks[a]["type"] != "Outport",
                "design.lines", "Wire each input exactly once from port 1")
        src[n][i-1] = a
    require(all(all(v) for v in src.values()), "design.lines", "Connect every input")
    try:
        # Read old state before evaluating the input to a delay. Direct
        # dependencies, including both Sum inputs, must still be acyclic.
        order = list(TopologicalSorter({n:[] if blocks[n]["type"] == DELAY else pins
                                        for n,pins in src.items()}).static_order())
    except CycleError:
        raise G.GraphError("UNSUPPORTED","design.lines","Break each feedback path with a Unit Delay") from None
    # A Sum constrained to equal input signatures is an anchor. Resolve
    # from either known side, then check every edge, including the cut.
    infer = []
    pending = dict(src)
    while pending:
        ready = [n for n,pins in pending.items() if not pins or
                 (any(a not in pending for a in pins) if blocks[n]["type"] == "Sum"
                  else pins[0] not in pending)]
        require(ready,"design.lines","Connect each loop to a typed source")
        for n in ready:
            infer.append(n)
            del pending[n]
    return src, order, infer


def dtype(text, loc):
    if text in FLOAT:
        return text
    if text == "boolean":
        return G.BOOL
    m = re.fullmatch(r"(u?)int(8|16|32)",text)
    if m:
        return (int(not m[1]),int(m[2]),0)
    m = re.fullmatch(r"fixdt\(([01]),(\d{1,2}),(\d{1,2})\)",text.replace(" ",""))
    require(m,loc,"Specify single, double, boolean, integer or binary-point fixdt")
    return valid(tuple(map(int,m.groups())),loc)


def ordinary(p, t, loc):
    k = p["type"]
    require(p.get("OutMin","[]") == p.get("OutMax","[]") == "[]" and p.get("LockScale","off") == "off"
            and p["RndMeth"] == "Floor" and p["SaturateOnIntegerOverflow"] in ("on","off"),
            loc,"Use Floor with saturation or wrap and no output limits")
    out = p["OutDataTypeStr"]
    if k == CONVERT:
        require(p["ConvertRealWorld"] == "Real World Value (RWV)",loc,"Use real-world conversion")
        return dtype(out,loc+".OutDataTypeStr")
    if k == FIR:
        require(t == "double" and all(p.get(key,v)==v for key,v in FIR_SETTINGS.items())
                and re.fullmatch(r"\[\s*0?\.5[ ,]+0?\.5\s*\]",p["Coefficients"])
                and number(p["InitialStates"],loc) == 0,loc,"Use the two-tap double average with inherited output")
        return t
    require(t != G.BOOL,loc,"Use numeric arithmetic")
    if k == "Gain":
        require(p.get("Multiplication","Element-wise(K.*u)") == "Element-wise(K.*u)"
                and p.get("ParamMin","[]") == p.get("ParamMax","[]") == "[]",loc,"Use scalar gain")
        param = p["ParamDataTypeStr"]
        require(param == RULE and t in FLOAT or dtype(param,loc) == t,loc,"Specify the input type for the gain")
        scale = float(number(p["Gain"],loc+".Gain"))
        require(scale in (.25,.5,1,2) and cast(scale,t,loc) == scale,loc,"Use an exact dyadic gain")
        p["scale"] = scale
    else:
        require(p["Inputs"] in ("++","+-") and p.get("InputSameDT","off") in ("on","off")
                and p.get("IconShape","rectangular") in ("round","rectangular"),
                loc,"Use two same-type inputs with ++ or +-")
        acc = p["AccumDataTypeStr"]
        require(acc == RULE or dtype(acc,loc) == t,loc,"Use same-type accumulation")
    if out == RULE:
        require(t in FLOAT or k == "Sum" and G.fc._sum_out_rule([t,t],[8,16,32]) == t,
                loc,"Specify the input type for the output")
    else:
        require(dtype(out,loc)==t,loc,"Use a same-type output")
    return t


def buffered_transition(p, source_period, output_period):
    """Only a protected slow-to-fast transfer can read an initial value."""
    return source_period > output_period and p["Integrity"] == "on"


def compile_graph(blocks, src, order, types, width, stages=None):
    periods, parameters = {}, {}
    for n in order:
        p = blocks[n]
        k = p["type"]
        loc = "design.blocks."+n
        require(p.get("PortDimensions","-1") in ("-1", str(width)), loc, "Check port dimensions")
        if stages and k in stages.KINDS:
            periods[n], types[n] = stages.compile_stage(p, src[n], periods, types, width, loc)
        elif k == "Inport":
            require(p.get("OutDataTypeStr","Inherit: auto") == "Inherit: auto" or
                    dtype(p["OutDataTypeStr"],loc) == types[n], loc,
                    "Inport type must match its data")
            periods[n] = number(p.get("SampleTime","-1"), loc+".SampleTime")
        else:
            a = next(x for x in src[n] if x in periods)
            periods[n], types[n] = periods[a], types[a]
            if k in MATH:
                written = number(p.get("SampleTime","-1"),loc+".SampleTime")
                require(written in (-1,periods[a]),loc,"Use one rate and type on all arithmetic inputs")
                types[n] = ordinary(p,types[a],loc)
            if k in DSP:
                if k in (UP,REPEAT):
                    periods[n] /= p["factor"]
                elif p["RateOptions"] == MULTI:
                    periods[n] *= p["factor"]
                key = "ic" if k == REPEAT else "InitialConditions"
                field = loc+"."+key
                ic = float(number(p[key],field))
                if k != DOWN or p["RateOptions"] == SINGLE or p["phase"]:
                    parameters[n] = (ic,field)
            if k == ZOH:
                periods[n] = number(p.get("SampleTime","-1"),loc+".SampleTime")
                require(periods[n] != periods[a],loc,"Use a distinct hold period")
            if k == DELAY:
                written = number(p.get("SampleTime","-1"),loc+".SampleTime")
                require(written in (-1,periods[a]),loc,"Delay must run on its input rate")
                field = loc+".InitialCondition"
                parameters[n] = (float(number(p["InitialCondition"],field)),field)
            if k == RT:
                periods[n] = number(p["OutPortSampleTime"], loc+".OutPortSampleTime")
                require(periods[n] != periods[a], loc, "Use distinct port rates")
                field = loc+".InitialCondition"
                ic = float(number(p["InitialCondition"], field))
                if buffered_transition(p, periods[a], periods[n]):
                    parameters[n] = (ic,field)
        require(periods[n] > 0, loc, "Specify a positive sample period")
    for n,pins in src.items():
        if stages and blocks[n]["type"] in stages.KINDS:
            stages.check_inputs(blocks[n], pins, periods, types, "design.blocks."+n)
        elif len(pins)>1:
            require(all(periods[a] == periods[n] and types[a] == types[n] for a in pins),
                    "design.blocks."+n, "Use one type and period on both Sum inputs")
    rates = sorted(set(periods.values()))
    base = rates[0]
    if stages:
        stages.check_rates(rates, periods, src)
    else:
        require((base in STEPS or base*2 in STEPS) and len(rates) <= 3 and rates[-1] <= base*20
                and all(b%a == 0 for a,b in zip(rates,rates[1:])), "design",
                "Use harmonic clocks on a supported base with total ratio at most 20")
    step = {n:int(h/base) for n,h in periods.items()}
    # A written port period wins, even on a different branch. A DSP-only
    # clock is rounded after the factor operation on the input double.
    stamps = {h:float(h) for n,h in periods.items() if blocks[n]["type"] in ("Inport",ZOH,RT,"CounterLimited")
              or number(blocks[n].get("SampleTime","-1"),"design.blocks."+n) > 0}
    while rates_missing := set(rates)-stamps.keys():
        found = {}
        for n,p in blocks.items():
            out = periods[n]
            if out in rates_missing and p["type"] in DSP and periods[src[n][0]] in stamps:
                pin = stamps[periods[src[n][0]]]
                native = pin*p["factor"] if p["type"] == DOWN else pin/p["factor"]
                require(found.setdefault(out,native) == native,"design","Conflicting derived periods")
        require(found,"design","Missing source period")
        stamps.update(found)
    return base, periods, step, stamps, parameters


def delay_notes(blocks, src, step, selected):
    # The scheduling contract is independent of how a particular logger
    # materializes held values. Never infer its row count from fanout.
    affected = {pins[0] for n,pins in src.items() if blocks[n]["type"] == ZOH
                and blocks[pins[0]]["type"] == DELAY and step[pins[0]] > step[n]}
    return [dict(code="UNIT_DELAY_LOG_ROWS", where="design.blocks."+n, signal=n,
                 message=n+" is shown at its own sample hits. Simulink may log more rows "
                         "before a faster Zero-Order Hold. The original log row count is not claimed.")
            for n in sorted(affected & selected)]


def execute(blocks, src, order, step, types, initial, data, width, last):
    hist = {n:[] for n in blocks}
    # The previous input of a Unit Delay is immutable in hist. Other state
    # banks also publish their writes only after all hits on this tick.
    state = {}
    for tick in range(last+1):
        pending = {}
        for n in order:
            if tick % step[n]:
                continue
            j = tick // step[n]
            if n in data:
                hist[n].append(data[n][j])
                continue
            p = blocks[n]
            if "_stage" in p:
                row, update = p["_stage"](j, [hist[a][-1] for a in src[n]], state.get(n))
                hist[n].append(row)
                if update is not None:
                    pending[n] = update
                continue
            a = src[n][0]
            k = p["type"]
            i = tick // step[a]
            if k == DELAY:
                i -= 1
            if k == DOWN:
                i -= (i-p["phase"]) % p["factor"]
            if k == RT and buffered_transition(p, step[a], step[n]):
                i = i-1 if p["Deterministic"] == "on" else (tick-step[n])//step[a]
            row = hist[a][i] if i >= 0 else initial[n]
            if k == UP and j % p["factor"] != p["phase"]:
                row = (0.0 if types[n] in FLOAT else 0,)*width
            if k in MATH:
                if k == "Gain":
                    row = [p["scale"]*x for x in row]
                elif k == "Sum":
                    sign = 1 if p["Inputs"] == "++" else -1
                    row = [x+sign*y for x,y in zip(row,hist[src[n][1]][i])]
                elif k == FIR:
                    prev = hist[a][i-1] if i else (0,)*width
                    row = [.5*x+.5*y for x,y in zip(row,prev)]
                row = tuple(cast(x,types[n],"design.blocks."+n, saturate=p["SaturateOnIntegerOverflow"]=="on")
                            for x in row)
            hist[n].append(row)
        state.update(pending)
    return hist


def report(q, blocks, types, hist, width, base, step, stamps, src, last):
    by_lane = {key:(n,i) for n in blocks for i,key in enumerate(lanes(n,width))}
    compiled = {key:label(types[n]) for key,(n,i) in by_lane.items()}
    wanted = q.get("outputs","outports")
    if wanted == "outports":
        wanted = [key for key,(n,i) in by_lane.items() if blocks[n]["type"] == "Outport"]
    elif wanted == "all":
        wanted = list(by_lane)
    require(isinstance(wanted,list) and wanted and all(isinstance(x,str) and x in by_lane for x in wanted),
            "outputs", "Wire Outports or request specific lanes")
    ans, clocks = {}, {}
    for key in dict.fromkeys(wanted):
        n,i = by_lane[key]
        stride, t = step[n], types[n]
        h = stride*base
        if h not in clocks:
            native = stamps[h]
            ticks = []
            for j in range(last//stride+1):
                exact, stamp = j*h, j*native
                ticks.append(str(exact if float(exact) == stamp else Fraction(stamp)))
            clocks[h] = dict(t=ticks, period=str(h if float(h)==native else Fraction(native)))
        out = ans[key] = dict(type=compiled[key], **clocks[h])
        xs = [row[i] for row in hist[n]]
        if t == G.BOOL:
            out["bool"] = xs
        elif t in FLOAT:
            fmt = ">d" if t == "double" else ">f"
            out.update(vals=xs, hex=[struct.pack(fmt,x).hex() for x in xs])
        else:
            out.update(s=t[0], wl=t[1], fl=t[2], ints=[int(x*(1<<t[2])) for x in xs])
    notes = delay_notes(blocks,src,step,{by_lane[key][0] for key in ans})
    return dict(status="ok", compiled_types=compiled, compiled_port_types={}, outputs=ans,
                **({"warnings":notes} if notes else {}),
                hw={"ProdHWDeviceType": HOST}, hw_default="ProdHWDeviceType" not in q.get("hw",{}),
                metrics=dict(engine="python", nblocks=len(blocks), nsteps=last+1, stop_time=str(last*base)),
                export=export_verdict(blocks))


def export_verdict(blocks):
    if not any(p["type"] == "Outport" for p in blocks.values()):
        return dict(possible=False, code="UNSUPPORTED", where="design.blocks",
                    message="Connect at least one root Outport for a script check")
    if any(not (v.strip().isascii() and v.strip().isprintable())
           for p in blocks.values() for v in p.values() if isinstance(v,str)):
        return dict(possible=False, code="UNSUPPORTED", where="design.blocks",
                    message="Use printable ASCII dialog fields for script export")
    return dict(possible=True, format="script",
                next_step="Run fxexport with typed inputs, a model name and a fresh output directory")


def run(q, read_inputs, max_work, plan=None, stages=None):
    require(q.get("detail","full") in ("full","summary"),"detail","Use full or summary")
    require(set(q) <= {"design","engine","inputs","outputs","hw","stop_time","detail"}, "request",
            "Use stop_time for sampled graphs without diagnostics or cost requests")
    require(q.get("engine","auto") in ("auto","python"), "engine", "Use auto or python")
    hw = q.get("hw",{})
    require(isinstance(hw,dict) and all(k == "FixedStep" or k in HW and HW[k] == v for k,v in hw.items()),
            "hw", "Use the fixed-step discrete single-task host configuration")
    d = q["design"]
    require(len(d["blocks"]) <= 256 and all(re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,62}",n)
            for n in d["blocks"]), "design.blocks", "Use simple block names and at most 256 blocks")
    parse = stages.params if stages else params
    blocks = {n:parse(b, "design.blocks."+n) for n,b in d["blocks"].items()}
    src, order, infer = wiring(d,blocks,stages)
    width, types, data = sources(q,[n for n in order if blocks[n]["type"]=="Inport"],read_inputs)
    base, periods, step, stamps, parameters = compile_graph(blocks,src,infer,types,width,stages)
    if "FixedStep" in hw:
        require(number(hw["FixedStep"],"hw.FixedStep") == base, "hw.FixedStep", "Use the fastest period")
    end = min((len(rows)-1)*periods[n] for n,rows in data.items())
    count = number(q.get("stop_time",end),"stop_time")/base
    require(count.denominator == 1 and count >= 0, "stop_time", "Stop at a nonnegative base hit")
    last = int(count)
    require(all(last//step[n] < len(rows) for n,rows in data.items()), "inputs", "Supply every hit through stop_time")
    if (last+1)*width*len(blocks) > max_work:
        raise G.GraphError("LIMIT_EXCEEDED","stop_time","Too many block steps")
    initial = {}
    errors = []
    for n,(ic,field) in parameters.items():
        try:
            initial[n] = (cast(ic,types[n],field,True),)*width
        except G.GraphError as e:
            errors.append(e)
    require(len(errors) < 2,"design","Multiple invalid initial conditions are outside the recorded cases")
    if errors:
        raise errors[0]
    hist = execute(blocks,src,order,step,types,initial,data,width,last)
    if plan is not None:
        plan.extend((blocks,src,types,width,data,base,step,last))
    return report(q,blocks,types,hist,width,base,step,stamps,src,last)


def answer(q, read_inputs, max_work, plan=None, stages=None):
    try:
        return run(q, read_inputs, max_work, plan, stages)
    except (ValueError, OverflowError, ZeroDivisionError, struct.error) as e:
        raise G.GraphError("BAD_PARAM","design","Use finite real parameters and inputs") from e
