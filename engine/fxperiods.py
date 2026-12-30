"""Synchronous lane graphs. Called only after all existing responders decline.

The integrator and scalar slew limits depend on elapsed time. Other kernels
operate in sample indices. No mixed rates, resampling or untyped sources.
"""
from fractions import Fraction
from graphlib import TopologicalSorter
import math
import re
import fxclock

import fxlanes as L
import fxscaled
from fxgraph_lib import GraphError, MAX_BLOCKS, MAX_STEPS, _tstr
from fxhdl import COUNTER_DEFAULTS

TIMELESS = {"Memory", "TappedDelay", "DeadZone", "WrapToZero", "SaturationDynamic",
            "CompareToZero", "BitReduce", "BitSlice", "BitShift", "BitRotate",
            "BitConcat", *L.CHANGE, *L.EDGE}
FIELDS = {k: set(L.FIELDS[k].split()) for k in TIMELESS | L.STRUCTURAL |
          {"Ground", "SignalSpecification", "ZeroOrderHold"}}
FIR_GRID = dict(InitialStates="0", InputProcessing=L.SAMPLE, SampleTime="-1",
                CoefDataTypeStr="fixdt(1,16,14)", ProductDataTypeStr="fixdt(1,32,22)",
                AccumDataTypeStr="fixdt(1,32,22)", OutDataTypeStr="Inherit: Same as input",
                RndMeth="Floor", SaturateOnIntegerOverflow="off")
FIELDS.update(RateLimiter=set(L.FIELDS["RateLimiter"].split()),
              DiscreteFir=set(FIR_GRID) | {"FilterStructure", "Coefficients", "TapSumDataTypeStr"},
              HDLCounter=set(COUNTER_DEFAULTS),
              UnitDelay={"InitialCondition", "InputProcessing", "SampleTime"},
              Delay={"InitialCondition", "InputProcessing", "SampleTime", "DelayLength",
                     "ShowEnablePort", "ExternalReset"},
              DiscreteIntegrator=set(("SampleTime IntegratorMethod gainval InitialCondition "
                 "InitialConditionSetting OutDataTypeStr RndMeth SaturateOnIntegerOverflow "
                 "LimitOutput UpperSaturationLimit LowerSaturationLimit").split()))
DEFAULTS = {
    "Delay": dict(DelayLengthSource="Dialog", DelayLengthUpperLimit="100",
                  InitialConditionSource="Dialog", ExternalReset="None", ShowEnablePort="off",
                  PreventDirectFeedthrough="off", UseCircularBuffer="off",
                  DiagnosticForDelayLength="None", RemoveDelayLengthCheckInGeneratedCode="off"),
    "DiscreteIntegrator": dict(ExternalReset="none", InitialConditionSource="internal",
                               ShowStatePort="off", ShowSaturationPort="off", IgnoreLimit="off")
}


def accept(ok):
    if not ok:
        raise ValueError("outside synchronous lane rule")


def horizon(q, length, period):
    if "stop_time" not in q:
        n = q.get("nsteps", length)
        accept(type(n) is int and (length is None or n <= length))
    else:
        accept("nsteps" not in q)
        stop = fxclock.number(q["stop_time"])
        n = fxclock.count(period, stop, MAX_STEPS)
        accept(length is None or n == length)
    accept(1 <= n <= MAX_STEPS and (n <= 3000 or fxclock.legacy(period)))
    return n


def prepare(blocks, hw):
    clocks, result = set(), {}
    if "FixedStep" in hw:
        clocks.add(fxclock.number(hw["FixedStep"]))
    for name, raw in blocks.items():
        accept(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name))
        k = raw["type"]
        defaults = DEFAULTS.get(k, {})
        b = {p: v for p, v in raw.items() if p not in defaults or defaults[p] != v}
        accept(b.keys() <= FIELDS[k] | {"type"})
        field = {"TappedDelay": "samptime", "HDLCounter": "CountSampTime"}.get(k, "SampleTime")
        if field in b or k in ("Inport", "HDLCounter", "ZeroOrderHold"):
            x = fxclock.number(b.get(field, "1" if k != "ZeroOrderHold" else "-1"))
            if x == -1:
                accept(k not in ("HDLCounter", "ZeroOrderHold"))
            else:
                clocks.add(x)
            # Inherited and matched tap clocks use the same delay line.
            b[field] = "-1" if k == "TappedDelay" or x == -1 else str(x)
        accept(all(isinstance(v, str) for v in b.values()))
        result[name] = b
    accept(len(clocks) == 1)
    t = clocks.pop()
    accept(fxclock.ordinary(t) or t == 1)
    return t, result


class ControlWidth(ValueError):
    """A direct controlled Delay was identified, but its control is wide."""


def delay(b, x, *controls):
    accept(x.width > 1 and b.get("InputProcessing", L.SAMPLE) == L.SAMPLE)
    L.bounds(x.t, 32, 27, 8)
    length = b.get("DelayLength", L.G.JSON_LIBRARY_DEFAULTS["Delay"]["DelayLength"]) if b["type"] == "Delay" else "1"
    n = L.integer(length, "DelayLength")
    accept(n in (1, 2, 3, 4, 5, 8))
    start = L.rows(b.get("InitialCondition", "0"), "InitialCondition")
    if len(start) == len(start[0]) == 1:
        start = [start[0]*n]*x.width
    elif n == 1 and len(start) == 1:
        start = [[v] for v in start[0]]
    accept(len(start) == x.width and all(len(a) == n for a in start))
    # Same scalar-control recurrence as FX87 TREE50, with the unconnected
    # controls represented by their constant active/inactive values.
    enable = b.get("ShowEnablePort", "off")
    mode = b.get("ExternalReset", "None")
    accept(enable in ("on", "off") and mode in ("None", "Rising", "Falling", "Either", "Level", "Level hold"))
    accept(len(controls) == int(enable == "on") + int(mode != "None"))
    if controls:
        accept("/" not in length and fxclock.number(length) == n)
    accept(all(p.width == 1 and p.t in (L.BOOL, (0,8,0), (1,8,0)) for p in controls))
    from fxchannels import delay_rows
    en = controls[0] if enable == "on" else None
    rst = controls[-1] if mode != "None" else None
    initial = [[L.parameter(v, x.t, "InitialCondition") for v in prefix] for prefix in start]
    return L.Port(x.t, delay_rows(x, initial, mode, en, rst))


def integrator(b, x, t):
    """Prove the shared FX82 precision before using the existing vector recurrence."""
    accept(x.width > 1)
    L.bounds(x.t, 32, 27, 8)
    method = b.get("IntegratorMethod", fxscaled.METHODS[0])
    gain = L.expand(L.vector(b.get("gainval", "1"), "gainval"), x.width, "gainval")
    accept(all(2.**-53 <= g <= 16 for g in gain))
    spec = b.get("OutDataTypeStr", L.RULE)
    if spec != L.RULE:
        out = L.G.fc._named_type(spec)
        accept(out == x.t)
        b = dict(b, OutDataTypeStr=_tstr(out))
    else:
        # Preserve the established binary inheritance test. An arbitrary
        # non-binary slope is not a pinned binary-point output.
        accept(len(set(gain)) == 1)
    half = method == fxscaled.METHODS[2]
    factors = [Fraction((g*t)/(2 if half else 1)) for g in gain]
    out, _, _ = fxscaled.coefficients(x.t, factors, b.get("OutDataTypeStr", L.RULE))
    p = x.bits - x.t[0]
    for factor, row in zip(factors, x.lanes):
        u = factor * 2**p * Fraction(2)**(out[2]-x.t[2])
        width = math.frexp(float(u))[1]
        c = math.floor(u + Fraction(1, 2))
        accept(2 <= width <= 32 and u.denominator != 2 and c < 2**width)
        # Withhold the entire vector at a tie, including runtime products.
        accept(all((v*c) % (1 << p) != 1 << (p-1) for v in row))
    if b.get("LimitOutput", "off") == "off":
        b = {k:v for k,v in b.items() if (k,v) not in
             (("LowerSaturationLimit","-inf"), ("UpperSaturationLimit","inf"))}
    for field in ("InitialCondition", "LowerSaturationLimit", "UpperSaturationLimit"):
        if field in b:
            for v in L.vector(b[field], field):
                accept((Fraction(v) * Fraction(2)**out[2]).denominator != 2)
    return fxscaled.integrate(b, [x], t, checked_clock=True)


def clocked_scalar(name, b, x, period, notes):
    """Only the scalar paths with recorded clock sweeps and exact FIR casts."""
    accept(x.width == 1 and fxclock.ordinary(period) and x.t != L.BOOL)
    words, = x.lanes
    if b["type"] == "RateLimiter":
        import fxscalar
        accept(x.t[1] in (16, 20, 24) and x.t[2] == 6)
        dialog = fxscalar.Dialog(name, b)
        for key in fxscalar.RATE:
            weighted = dialog.value(key, L.G.DEFAULTS["RateLimiter"][key]) * (1 if key == "InitialCondition" else period)
            accept((Fraction(weighted) * 2**x.t[2]).denominator != 2)
        dt, result = fxscalar.rate(dialog, x.t, words, period)
        notes.update(dialog.notes)
        return L.Port(dt, [result])
    import fxforms
    # The grid restricts admission. It is never a source of defaults.
    # The three written fixed-point types cannot be inferred from this grid.
    from fxstate_defaults import LIB, FIR
    b = {**{k: LIB[FIR][k] for k in FIELDS[FIR]}, **b}
    accept(x.t == (1, 16, 8) and all(b[k] == v for k,v in FIR_GRID.items()))
    form = b["FilterStructure"]
    accept(form in ("Direct form", *fxforms.FIR))
    if form == "Direct form symmetric":
        accept(b["TapSumDataTypeStr"] == "fixdt(1,18,8)")
    else:
        accept(b.pop("TapSumDataTypeStr") == LIB[FIR]["TapSumDataTypeStr"])
    taps = L.vector(b["Coefficients"], "Coefficients")
    # Products of eighths and input multiples of eight have exact codes.
    # The absolute bound also protects each intermediate sum and FIR state.
    accept(2 <= len(taps) <= 4 and all((v * 8).is_integer() for v in taps))
    accept(sum(map(abs, taps)) <= 2 and all(abs(v) <= 8192 and v % 8 == 0 for v in words))
    if form == "Direct form":
        b = dict(b, FilterStructure="Direct form transposed")
    return fxforms.evaluate(b, [x], 1)


def counter(b, n):
    p = {**COUNTER_DEFAULTS, **b}
    accept(all(p[k] == "off" for k in ("CountEnbPort", "CountDirPort", "CountLoadPort", "CountResetPort")))
    accept(p["CountDataType"] == "Unsigned" and p["CountFromType"] == "Initial value")
    accept(p["CountFracLen"] == "0" and p["CountHitOutputPort"] in ("on", "off"))
    kind = p["CountType"]
    accept(kind in ("Count limited", "Modulo", "Free running"))
    w, start, top, step = (L.integer(p[k], k) for k in
                          ("CountWordLen", "CountInit", "CountMax", "CountStep"))
    accept(3 <= w <= 16 and 0 <= start < (1 << w) and step == 1)
    accept("CountFrom" not in b or L.integer(b["CountFrom"], "CountFrom") == start)
    if kind == "Free running":
        top = (1 << w)-1
        reset = 0
    else:
        accept(start < top < (1 << w))
        reset = start
    row, v = [], start
    for _ in range(n):
        row.append(v)
        v = reset if v == top else v+1
    ports = [L.Port((0,w,0), [row])]
    if p["CountHitOutputPort"] == "on":
        ports.append(L.Port(L.BOOL, [[int(z == top) for z in row]]))
    return ports


def feedback(q, read, limit):
    """Change the clock only when the exact sampled feedback rule accepts."""
    import fxsampled
    from fxcopy import request as deepcopy
    accept(fxsampled.extension(q))
    twin = deepcopy(q)
    clocks = set()
    hw = twin.get("hw", {})
    if "FixedStep" in hw:
        clocks.add(fxclock.number(hw["FixedStep"]))
        hw["FixedStep"] = "1"
    for b in twin["design"]["blocks"].values():
        k = b["type"]
        accept(k in {"Inport", "Outport", "Sum", "Gain", "Product", "DataTypeConversion",
                     "Mux", "Delay", "UnitDelay"})
        if k == "Inport" or "SampleTime" in b:
            t = fxclock.number(b.get("SampleTime", "1"))
            if t != -1:
                clocks.add(t)
                b["SampleTime"] = "1"
    period, = clocks
    accept(fxclock.legacy(period) and period != 1)
    answer = fxsampled.run(twin, read, limit)
    stamps = fxclock.stamps(period, answer["metrics"]["nsteps"])
    for row in answer["outputs"].values():
        row["t"] = stamps
    return answer


def run(q, read, limit, *, package=False):
    accept(q.keys() <= {"design", "inputs", "nsteps", "stop_time", "outputs", "hw", "engine",
                        "detail", "diagnostics", "cost"})
    accept(q.get("engine", "auto") in ("auto", "python") and q.get("diagnostics", False) is False
           and q.get("cost", False) is False)
    hw, d, data = q.get("hw", {}), q["design"], q.get("inputs", {})
    accept(isinstance(data, dict) and isinstance(hw, dict) and hw.keys() <= {"ProdHWDeviceType", "FixedStep"}
           and hw.get("ProdHWDeviceType", L.HOST) == L.HOST)
    accept(isinstance(d, dict) and set(d) == {"blocks", "lines"} and isinstance(d["lines"], list)
           and isinstance(d["blocks"], dict) and 1 <= len(d["blocks"]) <= MAX_BLOCKS)
    if not package and any(b["type"] == "Sum" for b in d["blocks"].values()):
        return feedback(q, read, limit)
    t, blocks = prepare(d["blocks"], hw)
    kinds = {b["type"] for b in blocks.values()}
    accept(kinds - L.STRUCTURAL and "Outport" in kinds)
    L.V.check_ports(d)
    wires = {n: {} for n in blocks}
    for line in d["lines"]:
        accept(isinstance(line, dict) and line.keys() <= {"src", "sport", "dst", "dport"})
        a, z = line["src"], line["dst"]
        i, j = line.get("sport", 1), line.get("dport", 1)
        accept(type(i) is type(j) is int and i in (1, 2) and 1 <= j <= 4 and j not in wires[z])
        accept(blocks[a]["type"] != "Outport")
        wires[z][j] = a, i
    order = TopologicalSorter({n: [a for a, _ in r.values()] for n, r in wires.items()}).static_order()
    ground = L.boundaries(blocks, wires)
    keys = {}
    for n, b in blocks.items():
        if b["type"] == "Inport":
            w = 1 if n in data else sum(k.startswith(n+"[") for k in data)
            accept(1 <= w <= 8 and not wires[n])
            keys[n] = L.names(n, w)

    # One second is a control. Do not bypass existing scalar gates at that clock.
    if t == 1 and "stop_time" not in q:
        accept(any(len(row) > 1 for row in keys.values()))

    class Inputs:
        inports = dict.fromkeys(k for row in keys.values() for k in row)
        multirate = False

    types, words, length = read(q, Inputs)
    ticks = horizon(q, length, t)
    accept(ticks * len(blocks) * (17 if "TappedDelay" in kinds else 8) <= limit)
    signals, compiled, ports, logged, outputs = {}, {}, {}, {}, []
    notes = {}
    for n in order:
        b = blocks[n]
        k = b["type"]
        ins = [signals[wires[n][j+1]] for j in range(len(wires[n]))]
        if k == "Inport":
            dt = types[keys[n][0]]
            accept(all(types[x] == dt and all(type(v) is int for v in words[x]) for x in keys[n]))
            if dt != L.BOOL:
                L.bounds(dt, f=65)
            port = L.Port(dt, [words[x][:ticks] for x in keys[n]])
        elif k in ("RateLimiter", "DiscreteFir"):
            accept("stop_time" in q and len(blocks) == 3 and kinds == {"Inport", k, "Outport"})
            x, = ins
            port = clocked_scalar(n, b, x, t, notes)
        elif k == "Ground":
            port = L.Port(ground[n], [[0]*ticks])
        elif k == "HDLCounter":
            accept(not ins)
            port, *hit = counter(b, ticks)
            if hit:
                signals[n, 2] = hit[0]
                ports[n] = {"2": "boolean"}
        elif k in ("UnitDelay", "Delay", "DiscreteIntegrator"):
            if k == "DiscreteIntegrator":
                x, = ins
                port = integrator(b, x, t)
            else:
                if len(ins) > 1:
                    # Restrict the control extension to the direct FX87 shape.
                    accept(t != 1 and k == "Delay" and kinds == {"Delay", "Inport", "Outport"})
                    accept(len(blocks) == len(keys) + 2 and len(keys) == len(ins))
                    accept({src for src, sp in wires[n].values()} == keys.keys())
                    y, = [a for a in blocks if blocks[a]["type"] == "Outport"]
                    accept(wires[y] == {1: (n, 1)})
                    if any(p.width != 1 for p in ins[1:]):
                        raise ControlWidth(n)
                port = delay(b, *ins)
        else:
            # Explicit whitelist above excludes time products and all rate changes.
            port = L.evaluate(k, b, ins, 1, ticks)
        accept(1 <= port.width <= (17 if k in ("TappedDelay", "Outport") else 8))
        if k in L.STRUCTURAL:
            L.check_dimensions(b, port)
        signals[n, 1] = port
        for key, row in zip(L.names(n, port.width), port.lanes):
            compiled[key] = _tstr(port.t)
            logged[key] = port.t, row
            if k == "Outport":
                outputs.append(key)
    want = q.get("outputs", "outports")
    want = outputs if want == "outports" else list(logged) if want == "all" else want
    accept(isinstance(want, list) and want and all(isinstance(key, str) and key in logged for key in want))
    result = {}
    stamps = fxclock.stamps(t, ticks)
    for key in want:
        dt, row = logged[key]
        values = dict(bool=row) if dt == L.BOOL else dict(s=dt[0], wl=dt[1], fl=dt[2], ints=row)
        result[key] = dict(type=compiled[key], t=stamps, **values)
    import fxperiod_export
    export = dict(possible=False, code="UNSUPPORTED", where="design",
                  message="Checked lane scripts require two or more hits and supported dialog settings.")
    # Retain explicit period spellings on export. The simulation copy may
    # have normalized a matched tap clock to inherited.
    script = fxperiod_export.describe(d["blocks"], wires, signals, t, ticks, q.get("stop_time"), package)
    if script is not None:
        export = dict(possible=True, next_step="Run fxexport with a valid name and a new out for a checked script")
    reply = dict(status="ok", compiled_types=compiled, compiled_port_types=ports, outputs=result,
                 hw={"ProdHWDeviceType": L.HOST}, hw_default="ProdHWDeviceType" not in hw,
                 metrics=dict(engine="python", nblocks=len(blocks), nsteps=ticks),
                 export=export)
    if notes:
        reply["parameter_quantization"] = notes
    return (reply, script) if package else reply


def answer(q, read, limit):
    try:
        if isinstance(q, dict):
            return run(q, read, limit)
    except ControlWidth as error:
        # No native stop prediction at this clock. Point to the first
        # unsupported input instead of blaming an indexed data source.
        raise GraphError("UNSUPPORTED", "design.blocks." + error.args[0],
                         "Use one scalar enable or reset for all Delay channels at this period") from None
    except (GraphError, ArithmeticError, ValueError, TypeError, AttributeError, LookupError):
        # No speculative diagnosis replaces an established refusal.
        return None
