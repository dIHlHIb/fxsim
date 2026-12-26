"""A lookup table with fixed-point inputs whose only destinations are automatic Outports: Simulink resolves its output to
double. Asked by engine/fxgraph only after every earlier path has refused the design as unsupported.

Values: the table is rounded into its own type (nearest, ties up), each breakpoint into its type (inherited: the
input's), and both are taken as doubles. From there every step is one IEEE double operation, rounded to nearest even and
never fused. Each input is held between the first and the last breakpoint (Clip); its interval and the fraction
f = (u - b0) / (b1 - b0) follow; a written fraction type rounds f into it by RndMeth. Dimension 1 is interpolated first:
point-slope a + (c - a) * f, Lagrange (1 - f) * a + f * c. Flat takes the lower point, Nearest the upper one from
f = 0.5 on, Above the upper one for every input over the lower point.

What is taken is decided by configuration, types, rounding, sizes and settings (configuration below), never by a table,
breakpoint or input value, except that every parameter must fit its type and the breakpoints must increase."""
import math
import re
import struct
from bisect import bisect_right

import fxfloatsim as F
import fxgraph_lib as G
import fxlookup_double_c as L

MARK = "a lookup table that automatic Outports resolve to double: "
C_FORM = True   # whether engine/fxgraph_core.c has the program --exit-lookup
SAME_OUT = "Inherit: Same as output"
SAME_INPUT = "Inherit: Same as corresponding input"
SLOPE, LAGRANGE = "Linear point-slope", "Linear Lagrange"
METHODS = (SLOPE, LAGRANGE, "Flat", "Nearest", "Above")   # the order is the C program's numbering
SPLINES = ("Cubic spline", "Akima spline")
ROUNDINGS = {"Floor": 0, "Zero": 0, "Simplest": 0, "Ceiling": 1, "Nearest": 2, "Round": 2, "Convergent": 3}   # f >= 0
# the spellings of the records: a value is taken only as written there, since this rule is also asked about requests an
# earlier check refused for their spelling
NUMBER = r"-?\d+(?:\.\d+)?(?:e[-+]?\d+)?"
ROW = r"%s(?:(?: |, ?)%s)*" % (NUMBER, NUMBER)
FIXED = re.compile(r"fixdt\(([01]),(\d+),(-?\d+)\)")


def _written(text):
    """The binary-point type a text writes, else None."""
    m = FIXED.fullmatch(text)
    return tuple(int(v) for v in m.groups()) if m else None


def _word(t):
    """Inside the span of the recorded inputs and tables: 3 to 46 bits, fraction -4 to four past the word."""
    return isinstance(t, tuple) and 3 <= t[1] <= 46 and -4 <= t[2] <= t[1] + 4


def _hardware(hw):
    """x86-64 host or ASIC / FPGA, every other setting left out or at its recorded value."""
    recorded = dict({k: v[0] for k, v in G.HW_RECORDED.items() if v}, ParameterOverflowMsg=G.PARAM_OVERFLOW_DEFAULT,
                    SolverMode="SingleTasking")
    return hw.get("ProdHWDeviceType", "Intel->x86-64 (Windows64)") in (
        "Intel->x86-64 (Windows64)", "ASIC/FPGA", "ASIC/FPGA->ASIC/FPGA") and G.fixed_step(hw) in (None, 1) and all(
            k in ("ProdHWDeviceType", "FixedStep") or str(v) == recorded.get(k) for k, v in hw.items())


def _wiring(design, name, dims, outputs):
    """The sources by input port, when Inports drive the table and the table drives the Outports, nothing else."""
    blocks, sources, driven = design["blocks"], {}, []
    for edge in design["lines"]:
        src, dst, port = edge["src"], edge["dst"], int(edge.get("dport", 1))
        if str(edge.get("sport", 1)) != "1":
            return None
        if dst == name and blocks[src]["type"] == "Inport" and port not in sources:
            sources[port] = src
        elif src == name and dst in outputs and port == 1 and dst not in driven:
            driven.append(dst)
        else:
            return None
    if set(driven) != set(outputs) or set(sources) != set(range(1, dims + 1)) or len(set(sources.values())) != dims:
        return None
    return [sources[d] for d in range(1, dims + 1)]


def _stop(plan, code, field, text):
    plan["stop"] = (code, "design.blocks.%s.%s" % (plan["name"], field), text)
    return plan


def configuration(design, types, hw):
    """The plan of a design the rule decides, else None. types: {Inport: type}. plan["stop"]: Simulink stops."""
    blocks = design["blocks"]
    tables = [n for n, b in blocks.items() if b.get("type") in ("Lookup1D", "Lookup2D", "LookupND")]
    outputs = sorted(n for n, b in blocks.items() if b.get("type") == "Outport")
    if set(design) != {"blocks", "lines"} or len(tables) != 1 or not 1 <= len(outputs) <= 2 or \
            any("/" in n or any(ch in n for ch in G.RESERVED_CHARS) for n in blocks) or not _hardware(hw):
        return None
    name, = tables
    block = blocks[name]
    dims = {"Lookup1D": 1, "Lookup2D": 2}.get(block["type"]) or {"2": 2, "3": 3, "4": 4}.get(
        str(block.get("NumberOfTableDimensions", "3")))
    if dims is None or len(blocks) != dims + 1 + len(outputs) or \
            block.get("OutDataTypeStr") != F.BACKPROP or \
            any(b["type"] == "Inport" and (not L.defaults_only(b, {"SampleTime", "Port"}) or
                                           str(b.get("SampleTime", "-1")) not in ("1", "-1"))
                for b in blocks.values()) or any(not L.defaults_only(blocks[o], {"Port"}) for o in outputs):
        return None
    sources = _wiring(design, name, dims, outputs)
    if sources is None:
        return None
    # every setting is one of the recorded ones or its library value
    axes = ["BreakpointsForDimension%d" % d for d in range(1, dims + 1)]
    even = str(block.get("BreakpointsSpecification", "Explicit values")) == "Even spacing"
    free = {"type", "OutDataTypeStr", "TableDataTypeStr", "Table", "FractionDataTypeStr", "InterpMethod", "ExtrapMethod"}
    free.update(a + "DataTypeStr" for a in axes)
    if even:
        free.add("BreakpointsSpecification")
        free.update(a + k for a in axes for k in ("FirstPoint", "Spacing"))
    else:
        free.update(axes)
    choice = {"UseLastTableValue": ("on", "off"), "SaturateOnIntegerOverflow": ("on", "off"), "InputSameDT": ("on", "off"),
              "RndMeth": tuple(ROUNDINGS), "InternalRulePriority": ("Speed", "Precision"),
              "IntermediateResultsDataTypeStr": (SAME_OUT, F.INHERIT_RULE)}
    library = dict(F.lib_defaults(block["type"]), **F.LOOKUP_FIXED)
    library.update(NumberOfTableDimensions=str(dims), SampleTime="-1")
    library.update({a + k: v for a in axes for k, v in (
        ("Source", "Dialog"), ("FirstPoint", "1"), ("Spacing", "1"), ("Min", "[]"), ("Max", "[]"))})
    for key, value in block.items():
        text = str(value)
        if key in choice:
            if text not in choice[key]:
                return None
        elif key not in free and (key not in library or text != str(library[key])):
            return None
    # the types
    kinds = [types.get(s) for s in sources]
    if not all(_word(t) for t in kinds) or (
            len(set(kinds)) > 1 and str(block.get("InputSameDT", "on")) != "off"):
        return None
    text = str(block.get("TableDataTypeStr", SAME_OUT))
    table = F.DOUBLE if text in (SAME_OUT, F.DOUBLE) else F.SINGLE if text == F.SINGLE else _written(text)
    if table not in F.FLOATS and not _word(table):
        return None
    points = [str(block.get(a + "DataTypeStr", SAME_INPUT)) for a in axes]
    written = [_written(p) for p in points]
    if any(w is None and p != SAME_INPUT for w, p in zip(written, points)) or any(written) and not all(written):
        return None
    fraction = str(block.get("FractionDataTypeStr", F.INHERIT_RULE))
    if fraction != F.INHERIT_RULE:
        fraction = _written(fraction)
        if fraction is None or fraction[0] or not 8 <= fraction[1] <= 32:
            return None
    else:
        fraction = None
    rare = any(written) + even + (fraction is not None)
    method = str(block.get("InterpMethod", SLOPE))
    extrap = str(block.get("ExtrapMethod", "Linear"))
    linear = method in (SLOPE, LAGRANGE)
    plan = {"name": name, "sources": sources, "outputs": outputs, "kinds": kinds, "table": table, "axes": axes,
            "points": written if any(written) else kinds, "even": even, "fraction": None, "method": method,
            "last": str(block.get("UseLastTableValue", "off")) == "on",
            "rounding": ROUNDINGS[str(block.get("RndMeth", "Simplest"))], "stop": None, "least": 2}
    if rare > 1:
        return None   # two of the rare settings at once: not recorded
    # the methods, and where Simulink stops
    if method == "Below" or method in SPLINES:
        if dims > 3 or any(written) or even or extrap not in ("Clip", "Linear", "Cubic spline"):
            return None
        if method == "Below":
            return _stop(plan, "BAD_PARAM", "InterpMethod", "InterpMethod 'Below' is not a value of this Simulink block "
                         "(SimulinkBlock:Foundation:BadSetParamValue)")
        plan["least"] = 3
        if text == SAME_OUT:
            return _stop(plan, "PORT_TYPE_INVALID", "InterpMethod", "Simulink rejects %s with a fixed-point input "
                         "(Simulink:blocks:SplineOnlyFloat)" % method)
        return _stop(plan, "PORT_TYPE_INVALID", "TableDataTypeStr", "Simulink rejects %s with the table data type "
                     "written; it takes 'Inherit: Same as output' only "
                     "(Simulink:blocks:LookupNdSplineHomogeneousOutput)" % method)
    if method not in METHODS:
        return None
    if linear and extrap == "Linear":
        return None if rare else _stop(
            plan, "PORT_TYPE_INVALID", "ExtrapMethod", "Simulink rejects linear extrapolation unless the input, table and "
            "output are all floating point (Simulink:blocks:OnlyExtrapFloatAndHalf); set ExtrapMethod to Clip")
    if extrap != "Clip" and not (extrap == "Linear" and not linear and (dims < 3 or method == "Above")):
        return None
    if method == "Above" and (rare or dims > 3):
        return None
    if any(written):
        if dims > 2 or method == LAGRANGE:
            return None
        if method == "Nearest":
            return None if written == kinds else _stop(
                plan, "PORT_TYPE_INVALID", "InterpMethod", "Nearest needs breakpoints of the input's data type "
                "(Simulink:blocks:PreLookupNearestUAndBpDataTypeMismatch)")
        if any(p[0] != t[0] or not 5 <= p[1] <= 30 or not -4 <= p[2] <= p[1] + 4 or p[2] < t[2] or
               p[1] - p[2] < t[1] - t[2] for p, t in zip(written, kinds)):
            return None   # recorded: the input's sign, at least its range and its precision
    if even and (dims > 2 or block["type"] == "LookupND" or method == LAGRANGE):
        return None
    if fraction is not None:
        if fraction[1] <= fraction[2]:
            return _stop(plan, "PORT_TYPE_INVALID", "FractionDataTypeStr", "the fraction type %s cannot hold the "
                         "interpolation fraction 1 with UseLastTableValue off "
                         "(Simulink:blocks:PreLookupFractionOverflow)" % F.tname(fraction)) \
                if linear and not plan["last"] else None
        if fraction[1] - fraction[2] > 2:
            return None
        plan["fraction"] = fraction[2] if linear else None   # Flat and Nearest do not read it
    return plan


def parameters(plan, block):
    """(table values, sizes, breakpoints per dimension) as doubles, or None: a parameter outside its type, or breakpoints
    that do not match the table or do not increase, keep the earlier refusal. Roundings are noted in F.NOTES."""
    where, dims = "design.blocks." + plan["name"], len(plan["axes"])
    shaped, matrix = r"reshape\(\[%s\], ?\[%s\]\)" % (ROW, ROW), r"\[%s(?:; ?%s)*\]" % (ROW, ROW)
    form = r"\[%s\]" % ROW if dims == 1 else "%s|%s" % (shaped, matrix) if dims == 2 else shaped
    if not re.fullmatch(form, str(block["Table"])) or not plan["even"] and any(
            not re.fullmatch(r"\[%s\]" % ROW, str(block[a])) for a in plan["axes"]):
        return None
    raw, shape = F.terminal_values(block["Table"], dims, where + ".Table")
    if len(shape) != dims or not plan["least"] <= min(shape) or max(shape) > (4096 if dims < 3 else 6) or \
            len(raw) != math.prod(shape) or len(raw) > 65536 or not all(math.isfinite(v) for v in raw):
        return None
    tt = plan["table"]
    if tt == F.DOUBLE:
        table = list(raw)
    elif tt == F.SINGLE:
        table = [F.F.to_single(v) for v in raw]
        if not all(math.isfinite(v) for v in table):
            return None
    else:
        table = [math.ldexp(F._q_param(v, tt, where + ".Table", loc=F._loc(where + ".Table", j, len(raw))), -tt[2])
                 for j, v in enumerate(raw)]
    axes = []
    for key, t, size in zip(plan["axes"], plan["points"], shape):
        at = where + "." + key
        if plan["even"]:
            first, step = (str(block.get(key + k, "")) for k in ("FirstPoint", "Spacing"))
            if not re.fullmatch(NUMBER, first) or not re.fullmatch(NUMBER, step):
                return None
            row = [float(first) + float(step) * j for j in range(size)]
        else:
            row = F.fixed_lookup_vector(block[key], at)
        words = [F._q_param(v, t, at, loc=F._loc(at, j, len(row))) for j, v in enumerate(row)]
        if len(words) != size or any(a >= b for a, b in zip(words, words[1:])):
            return None
        axes.append([math.ldexp(w, -t[2]) for w in words])
    return table, shape, axes


def _round_fraction(f, length, rounding):
    scaled = math.ldexp(f, length)   # 0 <= f <= 1: every step here is exact
    low = float(math.floor(scaled))
    rest = scaled - low
    up = rest > 0 if rounding == 1 else rest >= 0.5 if rounding == 2 else \
        rest > 0.5 or (rest == 0.5 and low % 2 == 1) if rounding == 3 else False
    return math.ldexp(low + 1.0 if up else low, -length)


def values(plan, table, shape, axes, data):
    """The output samples; data: the stored inputs, one list per dimension."""
    strides, method, lagrange = [1], plan["method"], plan["method"] == LAGRANGE
    for size in shape[:-1]:
        strides.append(strides[-1] * size)

    def at(place, d, i):
        if d < 0:
            return table[i]
        k, f = place[d]
        a = at(place, d - 1, i + k * strides[d])
        if f is None:
            return a
        b = at(place, d - 1, i + (k + 1) * strides[d])
        return (1.0 - f) * a + f * b if lagrange else a + (b - a) * f
    out = []
    for sample in zip(*data):
        place = []
        for word, t, grid in zip(sample, plan["kinds"], axes):
            u = math.ldexp(word, -t[2])
            end = u >= grid[-1]
            u = min(max(u, grid[0]), grid[-1])
            k = min(max(bisect_right(grid, u) - 1, 0), len(grid) - 2)
            if end and (plan["last"] or method == "Flat"):
                place.append((len(grid) - 1, None))
            elif method == "Flat":
                place.append((k, None))
            elif method == "Above":
                place.append((len(grid) - 1 if end else k + (u > grid[k]), None))
            else:
                f = (u - grid[k]) / (grid[k + 1] - grid[k])
                if method == "Nearest":
                    place.append((k + (f >= 0.5), None))
                else:
                    place.append((k, f if plan["fraction"] is None else
                                  _round_fraction(f, plan["fraction"], plan["rounding"])))
        out.append(at(place, len(place) - 1, 0))
    return out


def _core(plan, table, shape, axes, data):
    """The same samples from the C core."""
    n, dims = len(data[0]), len(shape)

    def four(v):
        return struct.pack("=4i", *(list(v) + [0] * (4 - dims)))
    payload = bytearray(struct.pack("=8i", dims, METHODS.index(plan["method"]), int(plan["last"]), n, plan["rounding"],
                                    -1 if plan["fraction"] is None else plan["fraction"], 0, 0))
    payload.extend(four(shape) + four(t[2] for t in plan["kinds"]))
    for grid in axes:
        payload.extend(struct.pack("=%dd" % len(grid), *grid))
    payload.extend(struct.pack("=%dd" % len(table), *table))
    for row in data:
        payload.extend(struct.pack("=%dq" % n, *row))
    return L._core_call("--exit-lookup", payload, n)


def answer(req, refusal):
    """The reply for a design the rule decides; None: the refusal (a GraphError) stands. Raises GraphError where Simulink
    stops, or where the request's length, clock or options do not fit."""
    if refusal.code != "UNSUPPORTED" or refusal.where in ("diagnostics", "cost", "outputs") or not isinstance(req, dict):
        return None
    engine = req.get("engine", "auto")
    F.NOTES.clear()
    try:
        design, hw = req["design"], req.get("hw")
        if not any(b.get("type") in ("Lookup1D", "Lookup2D", "LookupND") for b in design["blocks"].values()):
            return None
        ins = F._float_inputs(req, design)
        plan = configuration(design, {n: t for n, (t, _v) in ins.items()}, {} if hw is None else hw)
        if plan is None or set(req.get("inputs") or {}) != set(ins) or engine not in ("auto", "python", "c"):
            return None
        block = design["blocks"][plan["name"]]
        read = parameters(plan, block)
        if read is None:
            return None
    except (F.FloatError, G.GraphError, KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return None
    if plan["stop"]:
        raise G.GraphError(*plan["stop"])
    if engine == "c" and not (C_FORM and L.recorded_on_c(block)):
        return None
    try:
        _clocked, _end, n, period = F._run_plan(req, design, ins)
        if type(n) is not int or n < 1 or n > G.MAX_STEPS:
            raise F.FloatError("LIMIT_EXCEEDED", "nsteps", "Expected 1..%d steps" % G.MAX_STEPS)
        if any(len(v) < n for _t, v in ins.values()):
            raise F.FloatError("BAD_INPUT", "nsteps", "nsteps exceeds the supplied input length")
        data = [ins[s][1][:n] for s in plan["sources"]]
        out = values(plan, *read, data)
        if not all(math.isfinite(v) for v in out):
            return None   # table values beyond the double range between two points: not recorded
        if engine == "c":
            same = _core(plan, *read, data)
            if [F.bits(v, F.DOUBLE) for v in same] != [F.bits(v, F.DOUBLE) for v in out]:
                raise F.FloatError("CORE_FAILED", "engine", "the C core's lookup trace differs from the reference")
            out = same
    except F.FloatError as e:
        raise G.GraphError(e.code, e.where or "design", e.message)
    outputs = {}
    for o in plan["outputs"]:
        outputs[o] = {"type": F.DOUBLE, "vals": out, "hex": [F.bits(v, F.DOUBLE) for v in out]}
        if period is not None and period != 1:
            outputs[o].update(period=str(period), t=[str(i * period) for i in range(n)])
    types = {s: ins[s][0] for s in plan["sources"]}
    types.update({b: F.DOUBLE for b in [plan["name"], *plan["outputs"]]})
    return {"status": "ok", "compiled_types": {b: F.tname(t) for b, t in sorted(types.items())}, "outputs": outputs,
            "parameter_quantization": dict(sorted(F.NOTES.items())),
            "assumed_defaults": {o: {"OutDataTypeStr": F.lib_defaults("Outport")["OutDataTypeStr"]}
                                 for o in plan["outputs"] if "OutDataTypeStr" not in design["blocks"][o]},
            "simulink_warnings": {"expected": [], "unchecked": [
                {"block": "design", "why": "the floating-point path does not evaluate Simulink warnings"},
                {"block": plan["name"], "why": MARK + "whether Simulink warns of it is not evaluated"}]},
            "metrics": {"nsteps": n, "nblocks": len(design["blocks"]), "engine": "c" if engine == "c" else "python-float"},
            "note": "floating-point signals: values in vals (null for NaN / Inf), exact IEEE bit patterns in hex"}


def beside(req, refusal, handle):
    """A lookup table with fixed-point inputs, output back-propagated, that drives one Gain or Data Type Conversion (and
    perhaps automatic Outports of its own): neither gives it a type, so Simulink resolves it to double, as an automatic
    Outport does. Its words are the rule's above; the block behind it is answered as the same block fed by a root Inport of
    these doubles (handle: the engine on that smaller design). None: the refusal stands."""
    if refusal.code != "UNSUPPORTED" or refusal.where in ("diagnostics", "cost", "outputs") or not isinstance(req, dict):
        return None
    try:
        design = req["design"]
        blocks, lines = design["blocks"], design["lines"]
        tables = [n for n, b in blocks.items() if b.get("type") in ("Lookup1D", "Lookup2D", "LookupND")]
        behind = [n for n, b in blocks.items() if b.get("type") in ("Gain", "DataTypeConversion")]
        exits = [n for n, b in blocks.items() if b.get("type") == "Outport"]
        if set(design) != {"blocks", "lines"} or len(tables) != 1 or len(behind) != 1 or not 1 <= len(exits) <= 3 or \
                any("/" in n or any(ch in n for ch in G.RESERVED_CHARS) for n in blocks) or \
                blocks[tables[0]].get("OutDataTypeStr") != F.BACKPROP or \
                any(not L.defaults_only(blocks[o], {"Port", "OutDataTypeStr"}) for o in exits) or \
                req.get("engine", "auto") not in ("auto", "python", "c"):
            return None
        if not G.NEW_RULES[0]:
            return None
        (t,), (k,) = tables, behind
        if str(blocks[k].get("SampleTime", "-1")).strip() != "-1":
            return None
        auto = "Inherit: auto"
        given = {o: str(blocks[o].get("OutDataTypeStr", auto)).strip() for o in exits}
        into, first, second, near = [], [], [], []
        for ln in lines:
            s, d = ln["src"], ln["dst"]
            if str(ln.get("sport", 1)) != "1":
                return None
            if d == t and blocks[s]["type"] == "Inport":
                first.append(ln)
            elif s == t and d == k and str(ln.get("dport", 1)) == "1":
                into.append(ln)
            elif s == t and d in exits:
                near.append(d)
            elif s == k and d in exits:
                second.append(dict(ln))
            else:
                return None
        if len(into) != 1 or not second or sorted(near + [ln["dst"] for ln in second]) != sorted(exits):
            return None
        # a typed Outport is taken where it says the type the block behind has, or gives it to a conversion that asks
        kt = str(blocks[k].get("OutDataTypeStr", "")).strip()
        said = {given[ln["dst"]] for ln in second}
        if any(given[o] != auto for o in near):
            return None
        behind_ = blocks[k]
        if kt == F.BACKPROP:
            if behind_["type"] != "DataTypeConversion" or len(said) != 1 or not _written(min(said)):
                return None
            behind_ = dict(behind_, OutDataTypeStr=min(said))
        elif said != {auto} and (said - {auto} != {kt} or not _written(kt)):
            return None
        if kt in F.INT_NAMES:   # int16 is fixdt(1,16,0): one type, two spellings
            behind_ = dict(behind_, OutDataTypeStr=F.tname(F.INT_NAMES[kt]))
        probe = "exit"
        while probe in blocks:
            probe += "_"
        entries = {n: b for n, b in blocks.items() if b.get("type") == "Inport"}
        a = answer(dict(req, design={"blocks": dict(entries, **{t: blocks[t], probe: {"type": "Outport"}}),
                                     "lines": first + [{"src": t, "dst": probe}]}), refusal)
        if a is None:
            return None
        o = a["outputs"].pop(probe)
        if "period" in o:
            return None
        small = dict(req, design={"blocks": dict({probe: {"type": "Inport"}, k: behind_}, **{
            ln["dst"]: {"type": "Outport"} for ln in second}), "lines": [{"src": probe, "dst": k}] + second},
            inputs={probe: {"type": F.DOUBLE, "hex": o["hex"]}})
        b = handle(small)
    except G.GraphError as e:
        if e.code in ("UNSUPPORTED", "UNSUPPORTED_WIDTH", "BAD_INPUT", "MISSING_FIELD"):
            return None
        raise
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    if not isinstance(b, dict) or b.get("status") != "ok":
        return None
    out = dict(a)
    out["outputs"] = dict({n: dict(o) for n in near}, **b["outputs"])
    out["compiled_types"] = {n: x for n, x in sorted(dict(a["compiled_types"], **b["compiled_types"]).items()) if n != probe}
    for n in near:
        out["compiled_types"][n] = F.DOUBLE
    for key in ("parameter_quantization", "assumed_defaults"):
        out[key] = {n: x for n, x in sorted(dict(a.get(key) or {}, **(b.get(key) or {})).items()) if n != probe}
    wa, wb = a.get("simulink_warnings") or {}, b.get("simulink_warnings") or {}
    out["simulink_warnings"] = dict(wa, **{x: [w for w in list(wa.get(x) or []) + list(wb.get(x) or [])
                                               if w.get("block") != probe] for x in ("expected", "unchecked")})
    out["metrics"] = dict(a["metrics"], nblocks=len(blocks))
    return out


def answered(res):
    """The name of the lookup table when this reply is the rule's, else None."""
    for u in (res.get("simulink_warnings") or {}).get("unchecked") or []:
        if MARK in str(u.get("why")):
            return str(u.get("block"))
    return None


def export_outside(design, name):
    """Why a design the rule answered has no package, else None."""
    b = design["blocks"].get(name) or {}
    if not C_FORM:
        return "engine c has no form for it"
    if b.get("type") == "LookupND" and str(b.get("NumberOfTableDimensions", "3")).strip() == "2":
        return "write a table of two dimensions as Lookup2D"
    if b.get("InterpMethod") == "Above":
        return "InterpMethod 'Above' is not read back from a saved model"
    return None


# what the 55 exported packages of this rule that passed in Simulink hold
CELL_TABLE_WORDS = (6, 8, 12, 16, 24, 32, 40)
CELL_OUTPUT_WORDS = (2, 5, 8, 11, 16, 19, 24, 32)
CELL_DEVICES = ("ASIC/FPGA->ASIC/FPGA", "ASIC/FPGA", "Intel->x86-64 (Windows64)")


def outside_cell(design, inputs, hw):
    """Why a design lies outside the configurations of the rule's packages that passed in Simulink, else None"""
    blocks, lines = design["blocks"], design["lines"]
    of = lambda *t: [n for n in blocks if blocks[n].get("type") in t]   # noqa: E731
    tables, behind, ins, outs = of("Lookup1D", "Lookup2D", "LookupND"), of("Gain", "DataTypeConversion"), of("Inport"), of("Outport")
    if len(tables) != 1 or len(behind) != 1 or len(tables + behind + ins + outs) != len(blocks):
        return "one lookup table and one Gain or Data Type Conversion behind it"
    t, k = blocks[tables[0]], blocks[behind[0]]
    dims = {"Lookup1D": 1, "Lookup2D": 2, "LookupND": 3}[t["type"]]
    if dims == 3 and str(t.get("NumberOfTableDimensions", "3")).strip() != "3" or len(ins) != dims:
        return "tables of one to three dimensions, each input a root Inport of its own"
    src = {(l["dst"], l.get("dport", 1)): l["src"] for l in lines}
    if len(lines) != dims + 1 + len(outs) or any(src.get((tables[0], d + 1)) not in ins for d in range(dims)) or \
            src.get((behind[0], 1)) != tables[0] or \
            sorted(src.get((o, 1), "") for o in outs) not in ([behind[0]], sorted([behind[0], tables[0]])):
        return "root Inports, the table, the block behind it and its Outport, and at most one Outport on the table"
    if any(set(blocks[n]) - {"type"} for n in ins + outs):
        return "root ports without settings of their own"
    axes = ["BreakpointsForDimension%d" % (d + 1) for d in range(dims)]
    known = {"type", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow"}
    more = sorted(set(t) - known - set(axes) - {"Table", "TableDataTypeStr", "InterpMethod", "ExtrapMethod", "UseLastTableValue"} -
                  ({"NumberOfTableDimensions"} if dims == 3 else set())) + sorted(set(k) - known - {"Gain"})
    if more:
        return "%s left out" % ", ".join(more)
    if t.get("ExtrapMethod") != "Clip" or t.get("InterpMethod", SLOPE) not in (SLOPE, LAGRANGE, "Flat", "Nearest"):
        return "ExtrapMethod Clip with Linear point-slope, Linear Lagrange, Flat or Nearest"

    def word(text):
        m, w = FIXED.fullmatch(str(text).replace(" ", "")), re.fullmatch(r"u?int(8|16|32)", str(text))
        return (int(m[2]), int(m[3])) if m else (int(w[1]), 0) if w else None
    if "TableDataTypeStr" in t:
        w = word(t["TableDataTypeStr"])
        if not w or w[0] not in CELL_TABLE_WORDS or not 0 <= w[1] <= 31:
            return "table data of %s bits and 0 to 31 fraction bits" % ", ".join(map(str, CELL_TABLE_WORDS))
    if k.get("OutDataTypeStr") != "Inherit: Inherit via internal rule":
        w = word(k.get("OutDataTypeStr"))
        if not w or w[0] not in CELL_OUTPUT_WORDS or not 0 <= w[1] <= 30:
            return "an output behind the table of %s bits and 0 to 30 fraction bits" % ", ".join(map(str, CELL_OUTPUT_WORDS))
    if any(not 2 <= len(re.findall(r"[^\s,\[\]]+", str(t.get(a, "")))) <= (9 if dims == 1 else 4) for a in axes):
        return "2 to 9 breakpoints for one dimension, 2 to 4 for each of two or three"
    if any((inputs.get(n) or {}).get("type") or not 5 <= inputs[n]["wl"] <= 46 or not -2 <= inputs[n]["fl"] <= 46 for n in ins):
        return "fixed-point inputs of 5 to 46 bits and -2 to 46 fraction bits"
    if str((hw or {}).get("ProdHWDeviceType", CELL_DEVICES[2])) not in CELL_DEVICES or set(hw or {}) - {"ProdHWDeviceType"}:
        return "the device ASIC/FPGA or Intel x86-64 (Windows64) and no other hardware setting"
    return None
