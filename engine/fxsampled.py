"""Additional sampled rules after the ordinary graph, lane and shorthand paths.

Use the same Port, arithmetic kernels and validation helpers. Keep compilation
separate because these forms have different field, source and clock limits.
"""
from graphlib import CycleError, TopologicalSorter
from fxlanes import (
    BOOL, CHANGE, EDGE, EXPORT, Fraction, G, HOST, MULTIPLE,
    OVERFLOW, Port, RATES, REL, ROUND, RULE,
    SAMPLE, STRUCTURAL, V, boolean, boundaries, bounds,
    bus, cast, check_lookup, choice, dynamic, expand,
    filter_parameters, integer, lift, limit_parameters, names, pack,
    parameter, re, require, rounding, rows, sampled,
    scalar, source, taps, unary, vector, written,
)

FIELDS = {
    "DiscreteIntegrator": "IntegratorMethod SampleTime gainval InitialCondition InitialConditionSetting OutDataTypeStr RndMeth "
                          "SaturateOnIntegerOverflow LimitOutput LowerSaturationLimit UpperSaturationLimit",
    "Mux": "Inputs",
    "Delay": "DelayLength InitialCondition InputProcessing SampleTime",
    "UnitDelay": "InitialCondition InputProcessing SampleTime",
    "Backlash": "BacklashWidth InitialOutput",
    "Constant": "Value OutDataTypeStr",
    "MinMax": "Function Inputs InputSameDT OutDataTypeStr RndMeth SaturateOnIntegerOverflow",
    "DiscreteFir": "",
    "Lookup_n-D": "",
    "RelationalOperator": "Operator InputSameDT OutDataTypeStr RndMeth",
    "Switch": "Criteria Threshold InputSameDT OutDataTypeStr RndMeth SaturateOnIntegerOverflow",
    "Sum": "Inputs InputSameDT AccumDataTypeStr OutDataTypeStr RndMeth SaturateOnIntegerOverflow",
    "BusCreator": "Inputs", "BusSelector": "OutputSignals",
    "Ground": "", "SignalSpecification": "OutDataTypeStr", "ZeroOrderHold": "SampleTime",
    "Step": "Time InitialValue FinalValue SampleTime OutDataTypeStr VectorParams1D",
    "Ramp": "start slope InitialOutput VectorParams1D", "RoundingFunction": "Operator",
    "DataTypeConversion": "OutDataTypeStr RndMeth SaturateOnIntegerOverflow ConvertRealWorld",
    "LogicalOperator": "Inputs Operator OutDataTypeStr",
    "Product": "Inputs InputSameDT Multiplication OutDataTypeStr RndMeth SaturateOnIntegerOverflow",
    "Gain": "Gain Multiplication ParamDataTypeStr OutDataTypeStr RndMeth SaturateOnIntegerOverflow",
    "Sqrt": "Operator OutDataTypeStr RndMeth SaturateOnIntegerOverflow",
    **{k: "Numerator Denominator InitialStates FilterStructure OutDataTypeStr RndMeth "
       "SaturateOnIntegerOverflow SampleTime InputProcessing NumCoefDataTypeStr DenCoefDataTypeStr "
       "NumProductDataTypeStr DenProductDataTypeStr" for k in ("DiscreteFilter", "DiscreteTransferFcn")},
    **{k: "NumberOfTableDimensions ExtrapMethod InterpMethod BreakpointsForDimension1 "
       "BreakpointsForDimension2 TableDataTypeStr Table OutDataTypeStr RndMeth SaturateOnIntegerOverflow"
       for k in ("Lookup1D", "Lookup2D")},
    "DirectLookupND": "NumberOfTableDimensions TableDataTypeStr Table InputsSelectThisObjectFromTable",
    "TappedDelay": "NumDelays DelayOrder vinit samptime includeCurrent",
    "SaturationDynamic": "OutDataTypeStr RndMeth DoSatur",
    "DeadZone": "LowerValue UpperValue SaturateOnIntegerOverflow",
    "RateLimiter": "RisingSlewLimit FallingSlewLimit InitialCondition SampleTimeMode",
    "WrapToZero": "Threshold",
    "Inport": "SampleTime PortDimensions Port OutDataTypeStr",
    "Outport": "Port PortDimensions",
    "BitSlice": "lidx ridx", "BitConcat": "numInputs",
    "BitShift": "mode N", "BitRotate": "mode N", "BitReduce": "mode",
    "CompareToZero": "relop OutDataTypeStr",
    **{k: "vinit InputProcessing OutDataTypeStr" for k in (*CHANGE, *EDGE)},
    "Memory": "InitialCondition InheritSampleTime",
}
SAMPLED = {"Memory", "BitReduce", "TappedDelay", "SaturationDynamic", "Ground",
           "Step", "Ramp", "RoundingFunction", "BusCreator", "BusSelector"}


def affine(b):
    text = b.get("OutDataTypeStr")
    return isinstance(text,str) and text.startswith("fixdt(") and text.count(",")==3


def extension(q):
    """Recognize additional sampled domains only after established dispatch fails."""
    if not isinstance(q, dict) or not isinstance(q.get("design"), dict):
        return False
    bs = q["design"].get("blocks")
    data = q.get("inputs", {})
    if not isinstance(bs, dict) or not isinstance(data, dict):
        return False
    if not all(isinstance(b, dict) and isinstance(b.get("type"), str) for b in bs.values()):
        return False
    kinds = {b["type"] for b in bs.values()}
    if kinds & {"UnitDelay","Delay","Mux"}:
        if not (kinds & {"UnitDelay","Delay"} and "Sum" in kinds and
                ("Mux" in kinds or any("[" in n for n in data))):
            return False
        lines = q["design"].get("lines")
        if not isinstance(lines,list) or not all(isinstance(l,dict) and isinstance(l.get("src"),str)
                                                 and isinstance(l.get("dst"),str) for l in lines):
            return False
        graph = TopologicalSorter()
        for line in lines:
            graph.add(line["dst"],line["src"])
        try:
            graph.prepare()
            return False
        except CycleError:
            return True
    if "Constant" in kinds:
        return (kinds <= STRUCTURAL | {"Constant","Sum","Switch","RelationalOperator","Product","MinMax"}
                and any(b["type"] == "Constant" and b.get("OutDataTypeStr","double") == "double" for b in bs.values())
                and any("InputSameDT" in b or "Operator" in b or "Inputs" in b or "Criteria" in b for b in bs.values()))
    if "DiscreteIntegrator" in kinds and kinds <= FIELDS.keys():
        # Omitted means library Auto. Preserve the scalar engine, including
        # its reset, feedback, diagnostics, export and error paths.
        if sum(b["type"]=="DiscreteIntegrator" for b in bs.values())>1 or any("[" in n for n in data) or any(
                b["type"] == "DiscreteIntegrator" and b.get("InitialConditionSetting") == "Output"
                for b in bs.values()):
            return True
    if "DataTypeConversion" in kinds and any(
            b["type"] == "DataTypeConversion" and affine(b) for b in bs.values()):
        return True
    if kinds & {"DiscreteFir","DiscreteFilter"} and any((b["type"]=="DiscreteFir" and "Coefficients" in b and b.get("FilterStructure","Direct form")!="Direct form")
           or (b["type"]=="DiscreteFilter" and "Numerator" in b and b.get("FilterStructure","Direct form II")!="Direct form II")
           for b in bs.values()):
        return True
    if kinds & {"Lookup_n-D","Backlash"}:
        return True
    if kinds & {"RelationalOperator", "Switch", "Sum"} and kinds <= FIELDS.keys():
        return any(isinstance(v, dict) and v.get("type") == "boolean" for v in data.values())
    return False


def candidate(q):
    d = q.get("design") if isinstance(q, dict) else None
    blocks = d.get("blocks") if isinstance(d, dict) else None
    if not isinstance(blocks, dict) or not blocks:
        return False
    if any(not isinstance(b, dict) or not isinstance(b.get("type"), str) for b in blocks.values()):
        return False
    kinds = {b["type"] for b in blocks.values()}
    # Keep the control compiler's original diagnostic, including in fxexport.
    # An internal integrator with Output can still use the sampled extension.
    if kinds & {"EnablePort", "ResetPort", "built-in/DiscreteIntegrator"}:
        return False
    if kinds & {"DiscreteIntegrator", "Delay"}:
        from fxcontrolled import has_control_port
        if any(has_control_port(b) for b in blocks.values()):
            return False
    if extension(q):
        return True
    if kinds & {"Mux", "UnitDelay", "Delay", "RelationalOperator", "Switch", "Sum",
                "Constant", "MinMax", "DiscreteIntegrator", "DiscreteFir"}:
        return False
    if kinds & SAMPLED and not kinds <= FIELDS.keys():
        name = next(n for n,b in blocks.items() if b["type"] not in FIELDS)
        raise G.GraphError("UNSUPPORTED", "design.blocks."+name,
                           f"{blocks[name]['type']} cannot share the sampled lane path. "
                           "Run the sampled branch separately with typed Inports and Outports")
    if not kinds <= FIELDS.keys() or not kinds - STRUCTURAL:
        return False
    inputs = q.get("inputs", {})
    if not isinstance(inputs, dict):
        return False
    if kinds & SAMPLED:
        return True
    if any(isinstance(x, dict) and x.get("type") == "boolean" for x in inputs.values()):
        return True
    # Existing fixed arithmetic (in particular matrix Gain) keeps its own
    # validation, even on a vector whose parameters fail before simulation.
    arithmetic = {"Gain", "LogicalOperator", "Product", "DataTypeConversion"}
    return bool(kinds - STRUCTURAL - arithmetic) and any("[" in x for x in inputs)


def unverified(field, reason, setting):
    """A simulation boundary, without predicting a native stop."""
    raise G.GraphError("UNSUPPORTED", field, f"{reason}. If changing the design, use {setting}")


def backlash(b, ports):
    require(len(ports)==1, "Backlash input count", "Wire one integer input")
    x, = ports
    require(x.t != BOOL and x.t[2]==0 and x.bits in (8,16,32),
            "Backlash requires an unscaled integer", "Use fixdt(1,16,0)",
            MULTIPLE+"Simulink:blocks:PortValidationInputError" if x.t != BOOL and x.t[2]!=0 else None)
    widths = vector(b.get("BacklashWidth","1"), "BacklashWidth", .49,33.49)
    initial = vector(b.get("InitialOutput","0"), "InitialOutput", -4.500001,4.500001)
    def one(xs,p):
        h = parameter(p["BacklashWidth"],x.t,"BacklashWidth")//2
        y = parameter(p["InitialOutput"],x.t,"InitialOutput")
        values = []
        for v in xs[0]:
            y = min(v+h,max(v-h,y))
            values.append(y)
        return x.t,values
    return lift(ports,one,{"BacklashWidth":widths,"InitialOutput":initial})


def evaluate(k, b, ports, period, ticks):
    if k == "Backlash":
        require(period in RATES,"Backlash clock","Use SampleTime=1")
        return backlash(b,ports)

    if k=="DiscreteFir" or k=="DiscreteFilter" and b.get("FilterStructure","Direct form II")!="Direct form II":
        import fxforms
        return fxforms.evaluate(b,ports,period)
    if k == "DiscreteIntegrator":
        from fxscaled import integrate
        return integrate(b, ports, period)
    if k == "Lookup_n-D":
        import fxclip
        return fxclip.lookup(b, ports, period)
    if k in ("RelationalOperator", "Switch", "Sum"):
        import fxflags
        return {"RelationalOperator": fxflags.compare, "Switch": fxflags.switch, "Sum": fxflags.add}[k](b, ports)
    if k in ("Step", "Ramp"):
        return source(k, b, period, ticks)
    if k in ("ZeroOrderHold", "SignalSpecification", "RoundingFunction") or (
            k == "DataTypeConversion" and ports and ports[0].t == "double"):
        return sampled(k, b, ports)
    if k in ("DataTypeConversion", "LogicalOperator", "Product", "Gain"):
        return boolean(k, b, ports)
    if k in ("Lookup1D", "Lookup2D", "DiscreteTransferFcn", "DiscreteFilter", "Sqrt"):
        rounding(b)
    if k in ("Lookup1D", "Lookup2D", "DirectLookupND"):
        check_lookup(k, b, ports)
        return scalar(b, ports, period)
    if k in ("Sqrt", "DiscreteFilter", "DiscreteTransferFcn"):
        require(len(ports) == 1, "wrong port count", "Use one input")
        if k != "Sqrt":
            return scalar(b, ports, period, filter_parameters(k, b, ports))
        x, = ports
        bounds(x.t, f=61)
        choice(b.get("Operator", "sqrt"), ("sqrt",), "Operator")
        require(all(min(data) >= 0 for data in x.lanes), "negative radicand",
                "Supply only nonnegative samples", "SimulinkFixedPoint:util:fxpSqrt_negativeinputnotsupported")
        if b.get("OutDataTypeStr") != RULE:
            written(b.get("OutDataTypeStr"), 64, 31, 4, 0)
        return scalar(b, ports, period)
    if k == "SaturationDynamic":
        return dynamic(b, ports)
    if k in ("TappedDelay", "RateLimiter", "DeadZone", "WrapToZero"):
        require(len(ports) == 1, "wrong port count", "Use a single input")
        if k == "TappedDelay":
            return taps(b, ports[0])
        return scalar(b, ports, period, limit_parameters(k, b, ports, period))
    if k == "BitConcat":
        count = integer(b.get("numInputs", "2"), "numInputs")
        require(1 <= count <= 4 and count == len(ports), "BitConcat port count",
                "Wire numInputs=1..4 in high-to-low order")
        return pack(ports)
    require(len(ports) == 1, f"{k} needs one input", "Connect port 1 only")
    if k == "Outport":
        return ports[0]
    return unary(k, b, ports[0])


def check_dimensions(b, port):
    if "PortDimensions" in b:
        choice(integer(b["PortDimensions"], "PortDimensions"), (port.width, -1), "PortDimensions")
    if "OutDataTypeStr" in b:
        import fxscaled
        choice(b["OutDataTypeStr"], (fxscaled.describe(port.t), "Inherit: auto"), "OutDataTypeStr")


def implicit(b):
    """Fold equivalent spellings only after the established engine declined."""
    k = b["type"]
    if k=="Lookup_n-D":
        names = ["BreakpointsForDimension1DataTypeStr", "TableDataTypeStr",
                 "FractionDataTypeStr", "IntermediateResultsDataTypeStr"]
        if b.get("NumberOfTableDimensions")=="2":
            names.append("BreakpointsForDimension2DataTypeStr")
        defaults = {key:G.DEFAULTS["Lookup2D"][key] for key in names}
        defaults["SampleTime"] = "-1"
    elif k=="DiscreteFir":
        defaults = {key:G.DEFAULTS[k][key] for key in
                    ("CoefDataTypeStr","ProductDataTypeStr","AccumDataTypeStr")}
        if b.get("FilterStructure")=="Direct form symmetric":
            defaults["TapSumDataTypeStr"] = RULE
        if b.get("FilterStructure")=="Direct form transposed":
            defaults["StateDataTypeStr"] = G.DEFAULTS[k]["StateDataTypeStr"]
    elif k=="DiscreteFilter" and b.get("FilterStructure","Direct form II")!="Direct form II":
        from fxiir import DEFAULTS
        defaults = {p+s:DEFAULTS[p+s] for p in ("Num","Den")
                    for s in ("CoefDataTypeStr","ProductDataTypeStr","AccumDataTypeStr")}
        if b.get("FilterStructure")=="Direct form I transposed":
            for key in ("StateDataTypeStr","MultiplicandDataTypeStr"):
                defaults[key] = DEFAULTS[key]
    elif k=="Constant":
        defaults = {"SampleTime":"Inf" if b.get("SampleTime")=="Inf" else "inf"}
    elif k=="DiscreteIntegrator":
        defaults = {"InitialConditionSource":"internal"}
    elif k=="Sum":
        defaults = {"AccumDataTypeStr":RULE}
    else:
        return b
    return {key:v for key,v in b.items() if key not in defaults or v!=defaults[key]}


def run(q, read_inputs, max_work):
    """Validate the whole graph, then evaluate in signal order. No partial answers."""
    G.check_request_fields(q, ("design", "inputs", "nsteps", "outputs", "hw", "engine",
                               "detail", "diagnostics", "cost"))
    require(q.get("engine", "auto") in ("auto", "python"), "no native lane implementation",
            "Use engine=auto or python", where="engine")
    require(q.get("diagnostics", False) is False and q.get("cost", False) is False,
            "no event counts or cost for the sampled path", "Omit diagnostics and cost", where="diagnostics" if q.get("diagnostics", False) is not False else "cost")
    hw = q.get("hw", {})
    require(isinstance(hw, dict) and set(hw) <= {"ProdHWDeviceType", "FixedStep"}
            and hw.get("ProdHWDeviceType", HOST) == HOST, "sampled path is Intel only",
            f"Use ProdHWDeviceType={HOST}", where="hw")
    d = q["design"]
    blocks = {n:implicit(b) for n,b in d["blocks"].items()}
    lines = d.get("lines")
    require(set(d) == {"blocks", "lines"} and isinstance(lines, list)
            and len(blocks) <= G.MAX_BLOCKS, "invalid sampled graph", "Use only blocks and lines")
    feedback = any(b["type"] in ("UnitDelay","Delay") for b in blocks.values())
    wires = {n: {} for n in blocks}
    for line in lines:
        require(isinstance(line, dict) and set(line) <= {"src","dst","sport","dport"}
                and all(isinstance(line.get(key), str) and line[key] in blocks for key in ("src","dst")),
                "unknown wire or endpoint", "Use src, dst and one-based sport and dport")
        i, j = line.get("sport", 1), line.get("dport", 1)
        src, dst = line["src"], line["dst"]
        require(type(i) is int and type(j) is int and 1 <= i <= 5 and 1 <= j <= (8 if feedback else 4)
                and j not in wires[dst] and blocks[src]["type"] != "Outport",
                f"invalid connection to {dst}", "Wire each port once in order from 1")
        wires[dst][j] = src, i
    try:
        order = list(TopologicalSorter({n: {x for x, _ in w.values()} for n, w in wires.items()}).static_order())
    except CycleError:
        require(feedback, "feedback on sampled path", "Use feed-forward wiring or a fixed vector loop with UnitDelay")
        order = list(blocks)
    V.check_ports(d)
    keys, clocks = {}, set()
    def clock(v, where):
        try:
            p = float(Fraction(str(v)))
        except (ValueError, OverflowError, ZeroDivisionError) as exc:
            raise G.GraphError("BAD_PARAM",where,"Invalid clock. Use a finite sample period.") from exc
        if clocks and p not in clocks:
            raise G.GraphError("UNSUPPORTED",where,
                               f"Different periods {sorted(clocks | {p})}. This path needs one common sample period.")
        clocks.add(p)
    if "FixedStep" in hw:
        clock(hw["FixedStep"],"hw.FixedStep")
    for n, b in blocks.items():
        k = b["type"]
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", n), f"unsupported block name {n!r}",
                "Use a letter followed by letters, digits or underscores")
        require(k in FIELDS, f"{k} cannot share the sampled path", "Use typed Inports and Outports on this branch")
        fields = FIELDS[k]
        if k=="DiscreteFir" or k=="DiscreteFilter" and b.get("FilterStructure","Direct form II")!="Direct form II":
            import fxforms
            if k == "DiscreteFir":
                choice(b.get("FilterStructure"), fxforms.FIR, "FilterStructure")
            fields = fxforms.fields(b)
        if k == "Lookup_n-D":
            import fxclip
            fields = fxclip.FIELDS
        extra = set(b) - set(fields.split()) - {"type"}
        if extra:
            raise G.GraphError("UNSUPPORTED", "design.blocks."+n+"."+min(extra),
                               f"{k} does not take {sorted(extra)}. Use {fields or 'no parameters'}")
        require(all(isinstance(v, str) for v in b.values()), f"{n} dialog values must be strings",
                "Quote each value, including numbers")
        if k == "RateLimiter" and b.get("SampleTimeMode", "inherited") != "inherited":
            raise G.GraphError("UNSUPPORTED", f"design.blocks.{n}.SampleTimeMode",
                               f"RateLimiter SampleTimeMode={b['SampleTimeMode']!r}. Use SampleTimeMode='inherited'")
        # Invalid delay counts stop during dialog validation, before other
        # branches attempt type propagation (including Ground receivers).
        if k == "RelationalOperator" and b.get("OutDataTypeStr") == "uint8":
            e = G.GraphError("SIMULINK_ERROR", "design.blocks."+n+".OutDataTypeStr",
                             "RelationalOperator rejects uint8. Write fixdt(0,8,0)")
            e.more = {"error_id": "SimulinkBlock:Foundation:UdtInvalidValue SimulinkBlock:Foundation:UdtInvBuiltin"}
            raise e
        if k == "TappedDelay":
            depth = integer(b.get("NumDelays", "4"), "NumDelays")
            if depth < -1 or depth == 0:
                e = G.GraphError("SIMULINK_ERROR", "design.blocks."+n+".NumDelays",
                                 "Invalid NumDelays. Use a positive depth such as 4")
                e.more = {"error_id": "SimulinkFixedPoint:util:fxpNumDelayPositiveOrInherited"}
                raise e
        if k == "Inport" and "SampleTime" not in b:
            clock("1","design.blocks."+n+".SampleTime")
        if "SampleTime" in b and b["SampleTime"] != "-1":
            clock(b["SampleTime"],"design.blocks."+n+".SampleTime")
        if k == "Inport":
            require(not wires[n], f"{n} is an input", "Remove its incoming wire")
            data = q.get("inputs", {})
            width = 1 if n in data else sum(x.startswith(n+"[") for x in data)
            if feedback:
                choice(width,(1,2,3,4,5,8),"input width")
            else:
                require(1 <= width <= 5, f"{n} has width {width}", "Use a scalar or 2..5 indexed lanes",
                        where="inputs."+n)
            keys[n] = names(n, width)
    period = choice(next(iter(clocks), 1), RATES+(.25,), "SampleTime")
    if period == .25:
        source_clock = next((f"design.blocks.{n}.SampleTime" for n, b in blocks.items()
                             if "SampleTime" in b and b["SampleTime"] != "-1"), "hw.FixedStep")
        require(all(b["type"] in ("Outport", "Inport", "Ramp", "Step", "ZeroOrderHold", "RoundingFunction", "DataTypeConversion", "DiscreteIntegrator")
                    for b in blocks.values()), "quarter-second clock outside source, integration or conversion", "SampleTime=0.5 is the nearest slower supported period and changes the timing", where=source_clock)
    import fxscaled
    scaled = {n for n,b in blocks.items() if b["type"]=="DataTypeConversion" and affine(b)}
    converted = set(scaled)
    reverse = {}
    if scaled:
        for n,b in blocks.items():
            for src,_ in wires[n].values():
                if n in scaled:
                    require(blocks[src]["type"]=="Inport", "affine conversion source", "Wire a fixed Inport directly")
                if src in scaled and b["type"]!="Outport":
                    require(b["type"]=="DataTypeConversion", "biased propagation", "Use a reverse binary-point conversion or Outport")
                    require(len(wires[n])==1 and len(wires[src])==1 and 1 in wires[src],
                            "reverse conversion wiring", "Use a unary conversion in each direction")
                    reverse[n] = wires[src][1]
                    converted.add(n)
    mixed = any(v["type"] == "Constant" for v in blocks.values())
    if mixed:
        import fxmixed
        fxmixed.check(blocks, wires)
    if not mixed and not feedback:
        for n,b in blocks.items():
            k = b["type"]
            if k in ("Backlash","Lookup_n-D","DiscreteIntegrator","DiscreteFir","RelationalOperator","Sum","Switch") or (
                    k == "DiscreteFilter" and b.get("FilterStructure","Direct form II") != "Direct form II"):
                # Propagate complete fitted codes only between feed-forward
                # stages with local output inference and fixed input grids.
                sources = {"Inport"}
                if k in ("DiscreteFir","DiscreteIntegrator","Backlash"):
                    sources.update(("DiscreteFilter","DiscreteFir","DiscreteIntegrator","Lookup_n-D","Backlash"))
                if any(blocks[src]["type"] not in sources for src,_ in wires[n].values()):
                    raise G.GraphError("UNSUPPORTED", "design.blocks."+n,
                                       f"Unsupported source for {k}. Use a typed Inport or simulate stages separately.")
    ground = boundaries(blocks, wires)
    # Multiple simultaneous fraction diagnostics have an outer identifier.
    fraction_errors = 0
    for b in blocks.values():
        if b["type"] == "Lookup_n-D" and "FractionDataTypeStr" in b:
            s, w, f = written(b["FractionDataTypeStr"],32,32,8,7)
            fraction_errors += f > w-s-int(b.get("UseLastTableValue") != "on")
    class Inputs:
        # Validate in block and lane order even if several rows are invalid.
        inports = dict.fromkeys(x for seq in keys.values() for x in seq)
        multirate = False
    types, data, length = read_inputs(q, Inputs)
    ticks = q.get("nsteps", length)
    require(type(ticks) is int and 1 <= ticks <= G.MAX_STEPS and (length is None or ticks <= length)
            and ticks * len(blocks) * (8 if feedback else 5) <= max_work, "invalid or excessive nsteps", "Supply a short trace and nsteps=1 or more")
    inputs = {}
    kinds = {b["type"] for b in blocks.values()}
    floor = -8 if "Switch" in kinds and not mixed else -3 if kinds & {
        "DiscreteFir","DiscreteFilter","DiscreteIntegrator","Lookup_n-D","Constant","UnitDelay","Delay"} or scaled else -1
    for n in keys:
        t = types[keys[n][0]]
        require(all(types[x] == t for x in keys[n]), "mixed lane types", f"Use {G._tstr(t)} throughout")
        if t != BOOL:
            bounds(t, f=65, bottom=floor)
        require(all(type(v) is int for x in keys[n] for v in data[x]),
                "non-integer sample", "Write stored integer samples")
        port = Port(t, [data[x][:ticks] for x in keys[n]])
        inputs[n] = port
    if feedback:
        import fxfeedback
        loop = fxfeedback.simulate(blocks,wires,inputs,ticks,period)
    signals, logged, compiled, outputs = {}, {}, {}, []
    compiled_ports = {}
    connected = {edge for ins in wires.values() for edge in ins.values()}
    for n in order:
        b = blocks[n]
        k = b["type"]
        try:
            incoming = {} if feedback else wires[n]
            require(set(incoming) == set(range(1, len(incoming)+1)), "missing input port", "Number ports from 1")
            require(all(x in signals for x in incoming.values()), "unknown source port", "Use an existing sport, starting at 1")
            ports = [signals[incoming[i+1]] for i in range(len(incoming))]
            if k in ("BusCreator", "BusSelector"):
                require((n, 1) in connected,
                        "unused bus", "Connect a BusSelector and one Outport per chosen leaf")
                value = bus(k, b, ports)
                if k == "BusCreator":
                    signals[n, 1] = value
                else:
                    for i, leaf in enumerate(value, 1):
                        require((n, i) in connected, f"unwired selection {i}",
                                "Wire each sport to an Outport or remove it from OutputSignals")
                        signals[n, i] = leaf
                        if i == 1:
                            compiled[n] = G._tstr(leaf.t)
                        else:
                            compiled_ports.setdefault(n, {})[str(i)] = G._tstr(leaf.t)
                continue
            require(all(isinstance(x, Port) for x in ports), "bus used as a signal",
                    "Select a leaf with BusSelector first")
            if k != "Outport":
                require(all(p.t == BOOL or p.t=="double" or len(p.t)==3 or n in converted for p in ports),
                        "unsupported scaled signal propagation", "Route this result to an Outport")
            if feedback:
                port = loop[n]
            elif k == "Ground":
                port = Port(ground[n], [[0]*ticks])
            elif n in keys:
                port = inputs[n]
            elif n in converted:
                port = fxscaled.convert(b,ports)
                if n in reverse:
                    original = signals[reverse[n]].t
                    require(port.t == original, "reverse conversion target",
                            "Return to the Inport type "+G._tstr(original))
            elif k == "Constant":
                port = fxmixed.constant(b,ticks)
            elif mixed and k in fxmixed.CONSUMERS:
                port = fxmixed.evaluate(k,b,ports,period)
            else:
                port = evaluate(k, b, ports, period, ticks)
            signals[n, 1] = port
            if k in ("Inport", "Outport"):
                check_dimensions(b, port)
            for name, words in zip(names(n, port.width), port.lanes):
                if port.t == "double":
                    compiled[name] = "double"
                    if not mixed:
                        continue
                else:
                    compiled[name] = fxscaled.describe(port.t)
                logged[name] = (port.t, words)
                if k == "Outport":
                    outputs.append(name)
        except G.GraphError as e:
            if fraction_errors > 1:
                import fxclip
                if getattr(e, "more", {}).get("error_id") == fxclip.FRACTION:
                    e.more["error_id"] = MULTIPLE+fxclip.FRACTION
            e.where = "design.blocks."+n + ("."+e.where if e.where else "")
            e.message = k + ": " + e.message
            raise
    want = q.get("outputs", "outports")
    wanted = outputs if want == "outports" else list(logged) if want == "all" else want
    require(isinstance(wanted, list) and wanted and all(isinstance(x,str) and x in logged for x in wanted),
            "unavailable outputs", "Wire an Outport or list individual lanes such as y[1]")
    ans = {}
    for n in wanted:
        t, xs = logged[n]
        if t == "double":
            import struct
            ans[n] = {"type":"double", "vals":xs, "hex":[struct.pack(">d",v).hex() for v in xs]}
            continue
        ans[n] = ({"type": "boolean", "bool": xs} if t == BOOL else
                  {"type": compiled[n], "s": t[0], "wl": t[1], "fl": t[2], "ints": xs})
        if len(t)==5:
            ans[n].update(slope=str(t[3]), bias=str(t[4]))
    export = dict(possible=False, code="UNSUPPORTED", where="design", message=EXPORT)
    if extension(q):
        export.update(refusal_kind="not_supported", next_step=EXPORT)
    return dict(status="ok", compiled_types=compiled, compiled_port_types=compiled_ports, outputs=ans,
                hw={"ProdHWDeviceType": HOST}, hw_default="ProdHWDeviceType" not in hw,
                metrics=dict(engine="python", nblocks=len(blocks), nsteps=ticks),
                export=export)


def answer(q, read_inputs, max_work):
    try:
        return run(q, read_inputs, max_work)
    except G.GraphError as exc:
        if not exc.where:
            exc.where = "design"
        raise
    except (ValueError, OverflowError, ZeroDivisionError) as exc:
        raise G.GraphError("BAD_PARAM", "design", f"Invalid number ({exc}). Use finite decimal values and SampleTime=1") from exc
