"""One scalar Relay, Rate Limiter or direct form II Discrete Transfer Fcn.

The public graph reader checks names and syntax first. The compiler below
consumes every port, setting and input before making a native stop prediction.
Only dialog values (and rate * period) use floating point. Arithmetic on
samples and filter history uses integers in the indicated binary points.
"""
from fractions import Fraction
import math
import re
import sys

import fxgraph_lib as G
import fxiir
from fxcontrolled import EDGES, HOST, PERIODS, ROUND, at, check_type, number, refuse

fc = G.fc
RATE_PERIODS = tuple(sorted(PERIODS + (.01, .07, .1, .29, .7)))
ALL = "Inherit: All ports same datatype"
RELAY = ("OffSwitchValue", "OnSwitchValue", "OnOutputValue", "OffOutputValue")
RATE = ("RisingSlewLimit", "FallingSlewLimit", "InitialCondition")
PINS = ("State", "NumCoef", "DenCoef", "NumProduct", "DenProduct", "NumAccum", "DenAccum", "Out")
PIN_KEYS = {k: k + "DataTypeStr" for k in PINS}
RESET = ("None",) + tuple(e.capitalize() for e in EDGES)
WIRING = "Wire Inport to port 1, optional transfer reset to port 2 and the block to one Outport."


def stop(where, ids, why, remedy):
    err = G.GraphError("PORT_TYPE_INVALID", where, why + " (" + " ".join(ids) + "). " + remedy)
    err.more = {"native_ids": ids, "next_step": remedy}
    raise err


def literal(value, where):
    text = str(value).strip()
    if text.count("/") == 1:
        left, right = (number(v, where) for v in text.split("/"))
        if not right:
            refuse(where, "Zero denominator", "Use a finite decimal or a ratio such as 1/2.")
        x = left / right
        if not math.isfinite(x) or (left and not x):
            refuse(where, "Ratio outside binary64 range", "Use a finite normal decimal or zero.")
    else:
        x = number(text, where)
    if x and abs(x) < sys.float_info.min:
        refuse(where, "Subnormal parameter", "Use zero or a normal binary64 decimal.")
    return x


def row(value, where):
    text = str(value).strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1].strip(" \t")
        if re.search(r"[;\r\n]|^,|,$|,\s*,", text):
            refuse(where, "Expected one coefficient row", "Use a row such as [1 0].")
        return [literal(v, where) for v in re.split(r"[,\s]+", text)]
    return [literal(text, where)]


def pin(value, where, alternative):
    t = fc._named_type(value)
    if value in ("int64", "uint64"):
        t = (int(value == "int64"), 64, 0)
    if not isinstance(t, tuple) or t[0] not in (0, 1):
        refuse(where, f"Unresolved type {value!r}", f"Write {alternative} or a binary-point fixdt(s,w,f).")
    return t


class Dialog:
    """Collect conversion failures by parameter, with one location per vector element."""
    def __init__(self, name, block):
        self.name, self.block = name, block
        self.notes, self.bad = {}, {}

    def where(self, key):
        return at(self.name, key)

    def text(self, key, default=None):
        if key not in self.block and default is None:
            refuse(self.where(key), f"Missing {key}", f"Set {key} explicitly as in fxlookup block {self.block['type']}.")
        return str(self.block.get(key, default)).strip()

    def choose(self, key, values, default=None):
        text = self.text(key, default)
        if text not in values:
            refuse(self.where(key), f"Unsupported {key} {text!r}", f"Set {key} to " + " or ".join(values) + ".")
        return text

    def value(self, key, default=None):
        return literal(self.text(key, default), self.where(key))

    def convert(self, key, value, t, index=0, size=1):
        where = G._elem_where(self.where(key), index, size)
        try:
            G._param_overflow(value, t, where, key, notes=self.notes)
        except G.GraphError as err:
            if err.code != "PORT_TYPE_INVALID":
                raise
            self.bad.setdefault(key, (where, t))
        return fc._quant_param(value, *t)

    def finish(self):
        if not self.bad:
            return
        key, (where, t) = next(iter(self.bad.items()))
        if len(self.bad) > 1:
            repair = ("Inherit both coefficient types." if key in ("Numerator", "Denominator") else
                      "Bring these settings into range on their target grids before retrying.")
            refuse(where, "Unknown error order for " + " and ".join(self.bad), repair)
        what = "weighted " + key if key in RATE[:2] else key
        if key in ("Numerator", "Denominator"):
            repair = f"Omit {key[:3]}CoefDataTypeStr to inherit its scale."
        elif key in RATE[:2]:
            repair = f"Reduce the magnitude of {key} until its weighted step fits {G._tstr(t)}."
        else:
            s, w, f = t
            lo, hi = -(1 << (w-1)) if s else 0, (1 << (w-s))-1
            repair = f"Choose {key} between {math.ldexp(lo, -f):g} and {math.ldexp(hi, -f):g}."
        stop(where, ["SimulinkFixedPoint:util:fxpParameterOverflow"],
             f"{what} exceeds the conversion limits of {G._tstr(t)}", repair)


def relay(d, t, xs):
    d.choose("ZeroCross", ("off", "on"))   # (no other values with either: 3 pairs of Simulink runs, fixed point and double)
    low, high, on, off = (d.value(k) for k in RELAY)
    if low > high:
        refuse(d.where(RELAY[0]), "Reversed switch values", "Set OffSwitchValue at or below OnSwitchValue.")
    how = d.text("OutDataTypeStr", ALL)
    where = d.where("OutDataTypeStr")
    if how in ("Inherit: Same as input", "Inherit: Same as driving input"):
        stop(where, ["SimulinkBlock:Foundation:UdtInvalidValue", "SimulinkBlock:Foundation:UdtInvInherit"],
             f"Invalid Relay inheritance {how!r}", f"Use {ALL}.")
    out = t if how == ALL else pin(how, where, ALL)
    check_type(out, where)
    low, high, on, off = (d.convert(k, v, g) for k, v, g in zip(RELAY, (low, high, on, off), (t, t, out, out)))
    d.finish()
    held = off
    result = []
    for x in xs:
        if x >= high:  # On wins even if the quantized band collapses.
            held = on
        elif x <= low:
            held = off
        result.append(held)
    return out, result


def rate(d, t, xs, period):
    d.choose("SampleTimeMode", ("inherited",), "inherited")
    rise, fall, ic = (d.value(k, G.DEFAULTS["RateLimiter"][k]) for k in RATE)
    if rise <= 0 or fall >= 0:
        refuse(d.where(RATE[0 if rise <= 0 else 1]), "Invalid slew sign",
               "Use positive RisingSlewLimit and negative FallingSlewLimit.")
    up, down = rise * period, fall * period
    for key, value in zip(RATE, (up, down)):
        if not math.isfinite(value) or abs(value) < sys.float_info.min:
            refuse(d.where(key), "Nonfinite or underflowed weighted slew",
                   "Choose a normal product of slew and period, e.g. +1 and -1 at period 1.")
    up = d.convert(RATE[0], up, t)
    # On an unsigned grid round the magnitude. On a signed one a negative
    # half tie goes toward zero instead.
    down = d.convert(RATE[1], down, t) if t[0] else -d.convert(RATE[1], -down, t)
    # _param_overflow sees the value presented to the quantizer, in
    # units per tick. The dialog itself is signed, in units per second.
    for key in RATE[:2]:
        note = d.notes.get(d.where(key))
        if note:
            magnitude = not t[0] and key == RATE[1]
            note.update(weighted=note["written"], written=d.text(key, "1" if key == RATE[0] else "-1"),
                        period=period, written_units="units/second", weighted_and_used_units="units/tick",
                        convention="unsigned magnitude, subtract used" if magnitude else "signed increment")
    previous = d.convert(RATE[2], ic, t)
    d.finish()
    result = []
    for x in xs:
        previous += max(down, min(up, x - previous))
        result.append(previous)
    return t, result


def filter_pins(d, t):
    pins = {}
    for name, key in PIN_KEYS.items():
        default = fxiir.DEFAULTS[key]
        value = d.text(key, default)
        if value == default:
            continue
        g = pin(value, d.where(key), default)
        s, w, f = g
        if not s or not 2 <= w <= 64:
            refuse(d.where(key), "Expected a signed 2 to 64 bit pin", f"Set {key} to {default}.")
        if name.endswith("Coef") and not (w >= 3 and w-f in (1, 2, 3) or name == "DenCoef" and -4 <= f <= -1):
            refuse(d.where(key), "Unsupported coefficient scale", f"Set {key} to {default} or fixdt(1,16,14).")
        pins[name] = g
    st = pins.get("State", t)
    for name, ref in (("State", t), ("NumProduct", st), ("DenProduct", st),
                      ("NumAccum", pins.get("NumProduct", st)), ("DenAccum", pins.get("DenProduct", st)), ("Out", st)):
        if name in pins:
            _, w, f = pins[name]
            delta = 3 if name == "DenProduct" else 2
            if min(abs(f-ref[2]), abs((w-f)-(ref[1]-ref[2]))) > delta:
                key = PIN_KEYS[name]
                refuse(d.where(key), f"Both fraction and integer span differ by more than {delta} from {G._tstr(ref)}",
                       f"Set {key} to {fxiir.DEFAULTS[key]}.")
    return pins


def host(width):
    return 32 * ((width + 31) // 32)


class AlignmentError(G.GraphError):
    """This refusal takes precedence over alternative filter lowerings."""


def check_alignment(where, t, st, dp):
    # A very coarse feedback product can require shifting through more
    # bits than the input container holds. Record that boundary before
    # trusting the ordinary host alignment or any proposed cap there.
    bits = fc._native_container(t[1], (8, 16, 32))
    gap = max(t[2], st[2]) - dp[2]
    if gap > bits:
        repair = f"Set DenAccumDataTypeStr explicitly to {G._tstr(dp)} to use the product grid."
        err = AlignmentError("UNSUPPORTED", where,
                             f"Unverified inherited DenAccum alignment. The finer input/state fraction exceeds "
                             f"the DenProduct fraction by {gap} bits, beyond the {bits}-bit input container. " + repair)
        err.more = {"next_step": repair}
        raise err


def filter_plan(d, t, *, pins=None):
    a, b = (row(d.text(k, fxiir.DEFAULTS[k]), d.where(k)) for k in ("Denominator", "Numerator"))
    if not 2 <= len(a) <= 5:
        refuse(d.where("Denominator"), "Unsupported order", "Write 2 to 5 coefficients, e.g. [1 0].")
    if len(b) > len(a):
        refuse(d.where("Numerator"), "Improper transfer function", "Use at most as many terms as in Denominator.")
    if not .75 <= a[0] <= 128 or any(abs(x) > 16 for x in a[1:]):
        refuse(d.where("Denominator"), "Denominator outside the measured range",
               "Use a leading term in [0.75,128] and later magnitudes at most 16.")
    if not any(b) or any(x and not .0625 <= abs(x) <= 2.125 for x in b):
        refuse(d.where("Numerator"), "Zero or out-of-range numerator",
               "Use at least one nonzero term, with all nonzero magnitudes in [1/16,17/8].")
    ic = d.value("InitialStates", "0")
    if pins is None:
        pins = filter_pins(d, t)
    if not t[0]:
        stop(at(d.name), ["MATLAB:MException:MultipleErrors", "SimulinkBlock:Foundation:SignedOnlyPortDType"],
             "Unsigned DiscreteTransferFcn input", "Use a signed fixed-point data input.")
    st = pins.get("State", t)
    raw, limit = Fraction(ic) * Fraction(2)**st[2], 1 << (st[1]-1)
    if not -limit <= raw <= limit-1:
        refuse(d.where("InitialStates"), "InitialStates must fit before rounding on " + G._tstr(st),
               "Choose an in-range scalar, e.g. 0.")
    initial = d.convert("InitialStates", ic, st)

    def terms(name, key, values):
        c = pins.get(name+"Coef") or (1, t[1], fxiir.coef_fl(values, t[1]))
        codes = [d.convert(key, x, c, i, len(values)) for i, x in enumerate(values)]
        width = fc._native_container(st[1]+c[1], (8, 16, 32))
        prod = pins.get(name+"Product", (1, width, st[2]+c[2]))
        return c[2], codes, prod

    af, a, dp = terms("Den", "Denominator", a)
    bf, b, np = terms("Num", "Numerator", b)
    d.finish()
    if not a[0]:
        refuse(d.where("DenCoefDataTypeStr"), "Leading denominator coefficient quantizes to zero",
               "Inherit DenCoefDataTypeStr or choose a finer binary point.")
    if "DenAccum" not in pins:
        check_alignment(d.where("DenAccumDataTypeStr"), t, st, dp)
    # Keep the integer span of the *promoted* product when aligning x.
    width = host(max(dp[1], t[1]))
    whole = max(dp[1]-dp[2], t[1]-t[2])
    da = pins.get("DenAccum", (1, width, min(max(dp[2], t[2]), width-whole)))
    na = pins.get("NumAccum", (1, host(np[1]), np[2]))
    return st, initial, af, a, dp, da, bf, [0]*(len(a)-len(b)) + b, np, na, pins.get("Out", na)


def transfer(d, t, xs, mode, resets, *, pins=None):
    method = d.choose("RndMeth", ROUND, "Floor")
    sat = d.choose("SaturateOnIntegerOverflow", ("on", "off"), "off")
    st, ic, af, a, dp, da, bf, b, np, na, out = filter_plan(d, t, pins=pins)
    om = "Saturate" if sat == "on" else "Wrap"
    fm = dict(rm="Floor" if method == "Simplest" else method, om=om)
    # a0 is positive. Quotient and dividend share the accumulator scale.
    num, den = 1 << max(af, 0), a[0] << max(-af, 0)
    div = "Zero" if method == "Simplest" else method

    def accumulate(total, samples, coeffs, frac, product, acc, sign):
        for v, c in zip(samples, coeffs):
            p = fc._cast(v*c, st[2]+frac, *product, fm)
            operand = fc._cast(p, product[2], *acc, fm)
            total = fc._overflow(total + sign*operand, 1, acc[1], om)
        return total

    initial = [ic] * (len(a)-1)
    history = initial
    prev = before = 0
    result = []
    for i, x in enumerate(xs):
        if resets is not None:
            r = resets[i]
            if fc.delay_reset(mode, r, prev, before):
                history = initial
            before, prev = prev, r
        seed = fc._cast(x, t[2], *da, fm)
        total = accumulate(seed, history, a[1:], af, dp, da, -1)
        q = fc._overflow(fc._round_quot(total*num, den, div), 1, da[1], om)
        taps = [fc._cast(q, da[2], *st, fm)] + history
        y = accumulate(0, taps, b, bf, np, na, 1)
        result.append(fc._cast(y, na[2], *out, fm))
        history = taps[:-1]
    return out, result


def fields(n, block, keys):
    extra = sorted(set(block) - {"type"} - set(keys))
    if extra:
        key = extra[0]
        refuse(at(n, key), f"Unmeasured {key} on {block['type']}", f"Omit {key}.")


def settings(d):
    kind = d.block["type"]
    if kind == "Relay":
        fields(d.name, d.block, (*RELAY, "ZeroCross", "OutDataTypeStr"))
    elif kind == "RateLimiter":
        fields(d.name, d.block, (*RATE, "SampleTimeMode"))
    else:
        fields(d.name, d.block, fxiir.DEFAULTS)
        variable = {"Numerator", "Denominator", "InitialStates", "RndMeth", "SaturateOnIntegerOverflow",
                    "ExternalReset", "SampleTime", *PIN_KEYS.values()}
        for key, default in fxiir.DEFAULTS.items():
            if key not in variable:
                d.choose(key, (default,), default)
        return d.choose("ExternalReset", RESET, "None")
    return "None"


def wiring(design, name, mode):
    blocks = design["blocks"]
    nports = 1 if mode == "None" else 2
    inputs, outputs = [], []
    for n, b in blocks.items():
        if "/" in n or not isinstance(b, dict):
            refuse(at(n), "Expected a root block", WIRING)
        if n == name:
            continue
        if b.get("type") == "Inport":
            inputs.append(n)
        elif b.get("type") == "Outport":
            outputs.append(n)
        else:
            refuse(at(n), f"No measured scalar composition of {blocks[name]['type']} with {b.get('type')}",
                   "The single-block rule only covers the isolated block. Keep the circuit intact for recording.")
        fields(n, b, ("Port", "PortDimensions", "SampleTime", "OutDataTypeStr"))
        if str(b.get("PortDimensions", "-1")).strip() not in ("1", "-1"):
            refuse(at(n, "PortDimensions"), "Expected a scalar", "Set PortDimensions to 1.")
    if len(outputs) != 1 or len(inputs) != nports:
        refuse("design.blocks", f"Expected {nports} Inport(s) and one Outport for ExternalReset {mode}", WIRING)
    y = outputs[0]
    src = {}
    for i, line in enumerate(design["lines"]):
        loc = f"design.lines[{i}]"
        if not isinstance(line, dict) or str(line.get("sport", 1)) != "1":
            refuse(loc, "Expected one wire from output 1", WIRING)
        key = (line.get("dst"), str(line.get("dport", 1)))
        if not isinstance(key[0], str) or key in src or not isinstance(line.get("src"), str):
            refuse(loc, "Missing source or duplicate destination", WIRING)
        src[key] = line["src"]
    ports = [src.get((name, str(i))) for i in range(1, nports+1)]
    if len(src) != nports+1 or src.get((y, "1")) != name or set(ports) != set(inputs):
        refuse("design.lines", "Missing, extra or misdirected wire", WIRING)
    labels = set()
    for n in inputs + [y]:
        if "Port" in blocks[n]:
            label = str(blocks[n]["Port"]).strip()
            if label not in ("1", "2")[:1 if n == y else nports] or (n != y and label in labels):
                refuse(at(n, "Port"), "Invalid or duplicate Port", "Omit Port or number Inports from 1 and use Outport 1.")
            labels.add(label)
    return ports, y


def sample_time(blocks, n):
    text = str(blocks[n].get("SampleTime", "-1")).strip()
    where = at(n, "SampleTime")
    if text.startswith("["):
        parts = row(text, where)
        if len(parts) != 2 or parts[1] != 0:
            refuse(where, "Expected a period with zero offset", "Write a scalar period or [period 0].")
        value = parts[0]
    else:
        value = literal(text, where)
    return None if value == -1 else value


def clock(blocks, ports, y, d):
    kind = d.block["type"]
    periods = RATE_PERIODS if kind == "RateLimiter" else PERIODS
    period = None
    for n in ports + [y] + ([d.name] if kind == "DiscreteTransferFcn" else []):
        value = sample_time(blocks, n)
        if value is None:
            continue
        if value <= 0 or (period is not None and value != period) or (n not in ports and period is None and value != 1):
            near = period or 1
            refuse(at(n, "SampleTime"), "Invalid or mixed SampleTime",
                   f"Use SampleTime {near} on all Inports and inherit elsewhere.")
        period = value
    return period or 1, periods


def plain_segments(req, d, x, y, t, xs, resets, mode, run):
    """Apply the existing plain compiler and its coverage tests between
    reset hits. Reset is the only operation stripped from the graph.
    No new coefficient, scale, initialization or clock rule is inferred.
    """
    b = dict(d.block, ExternalReset="None")
    blocks = req["design"]["blocks"]
    source = dict(blocks[x], Port="1")
    design = dict(blocks={x: source, d.name: b, y: blocks[y]},
                  lines=[dict(src=x, dst=d.name, dport=1), dict(src=d.name, dst=y, dport=1)])
    prev = before = 0
    cuts = [0]
    for i, r in enumerate(resets[:len(xs)]):
        if i and fc.delay_reset(mode, r, prev, before):
            cuts.append(i)
        before, prev = prev, r
    values = []
    # Every reset restores the same history. Within this call, identical
    # short integer intervals therefore have identical inputs, settings
    # and initial state. Keep only successful runs and bound retained data.
    repeated = {}
    for start, end in zip(cuts, cuts[1:] + [len(xs)]):
        q = dict(req, design=dict(design, blocks={n: dict(v) for n,v in design["blocks"].items()}),
                 inputs={x: dict(s=t[0], wl=t[1], fl=t[2], ints=xs[start:end])}, outputs="outports")
        for key in ("nsteps", "stop_time", "detail"):
            q.pop(key, None)
        segment = q["inputs"][x]["ints"]
        key = tuple(segment) if len(segment) <= 64 and set(map(type, segment)) == {int} else None
        reply = repeated.get(key)
        if reply is None:
            reply = run(q)
            if key is not None and len(repeated) < 64:
                repeated[key] = reply
        result = reply["outputs"][y]
        values.extend(result["ints"])
    d.notes = reply.get("parameter_quantization", {})
    return (result["s"], result["wl"], result["fl"]), values


def port_type(blocks, name, t):
    value = str(blocks[name].get("OutDataTypeStr", "Inherit: auto")).strip()
    where = at(name, "OutDataTypeStr")
    if value != "Inherit: auto" and pin(value, where, "Inherit: auto") != t:
        refuse(where, "Port type changes the signal grid", f"Omit OutDataTypeStr or write {G._tstr(t)}.")


def simulate(req, name, read_inputs, max_work, plain_run):
    from types import SimpleNamespace
    G.check_request_fields(req, G.REQUEST_FIELDS)
    design = req["design"]
    blocks = design["blocks"]
    d = Dialog(name, blocks[name])
    kind = d.block["type"]
    if req.get("engine", "auto") not in ("auto", "python"):
        refuse("engine", f"The scalar {kind} extension runs in Python", "Use engine auto or python.")
    hw = req.get("hw", {})
    if (set(hw) - {"ProdHWDeviceType", "ParameterOverflowMsg"} or hw.get("ProdHWDeviceType", HOST) != HOST
            or hw.get("ParameterOverflowMsg", "error") != "error"):
        refuse("hw", f"The scalar {kind} extension requires Intel with default diagnostics", "Omit hw.")
    if req.get("diagnostics", False) is not False:
        refuse("diagnostics", "The scalar path has no event counts", "Omit diagnostics.")
    if set(design) != {"blocks", "lines"} or not isinstance(design["lines"], list):
        refuse("design", "Expected just blocks and lines", WIRING)
    mode = settings(d)
    ports, y = wiring(design, name, mode)
    period, periods = clock(blocks, ports, y, d)
    try:
        types, samples, count = read_inputs(req, SimpleNamespace(inports=ports, multirate=False))
    except G.GraphError as err:
        err.more = {"next_step": "Supply equal-length scalar {s,wl,fl,ints} streams with every code in range."}
        raise
    steps = req.get("nsteps", count)
    if type(steps) is not int or not 1 <= steps <= min(count, G.MAX_STEPS) or steps * len(blocks) > max_work:
        refuse("nsteps", "Invalid or excessive run length", "Give nonempty equal-length inputs and a valid prefix length.")
    if "stop_time" in req:
        import fxrequest
        last = Fraction(str(period)) * (count - 1)
        if "nsteps" in req or fxrequest._number(str(req["stop_time"])) != last:
            refuse("stop_time", "Expected the last input instant and no nsteps",
                   f"Use stop_time {last} alone, or omit it and use nsteps.")
    want = req.get("outputs", "outports")
    record = [y] if want == "outports" else list(blocks) if want == "all" else want
    if not isinstance(record, list) or any(not isinstance(n, str) or n not in blocks for n in record):
        refuse("outputs", "Unknown signal", "Use outports, all or a list of block names.")
    x = ports[0]
    t = types[x]
    check_type(t, "inputs." + x)
    resets = None
    if len(ports) == 2:
        r = ports[1]
        g = types[r]
        if g != (0, 1, 0) and not (isinstance(g, tuple) and g[1] in (8, 16, 32) and g[2] == 0):
            refuse("inputs." + r, "Unsupported transfer reset type",
                   "Use unscaled signed or unsigned 8, 16 or 32 bits, or fixdt(0,1,0).")
        resets = samples[r]
    for n in ports:
        port_type(blocks, n, types[n])
    xs = samples[x][:steps]
    try:
        if period not in periods:
            near = min(periods, key=lambda p: abs(p-period))
            refuse(at(x, "SampleTime"), f"Unmeasured SampleTime {period}",
                   f"Use SampleTime {near} on all Inports and inherit elsewhere.")
        if kind == "Relay":
            out, values = relay(d, t, xs)
        elif kind == "RateLimiter":
            out, values = rate(d, t, xs, period)
        else:
            out, values = transfer(d, t, xs, mode, resets)
    except G.GraphError as scalar_error:
        if resets is None or scalar_error.code != "UNSUPPORTED" or isinstance(scalar_error, AlignmentError):
            raise
        try:
            out, values = plain_segments(req, d, x, y, t, xs, resets, mode, plain_run)
        except G.GraphError as plain_error:
            record_refusal(scalar_error, plain_error)
            raise scalar_error from None
    port_type(blocks, y, out)
    types[name] = types[y] = out
    samples[name] = samples[y] = values
    compiled = {n: G._tstr(types[n]) for n in blocks}
    outputs = {}
    for n in record:
        s, w, f = types[n]
        outputs[n] = dict(type=compiled[n], s=s, wl=w, fl=f, ints=samples[n][:steps])
    return dict(status="ok", compiled_types=compiled, compiled_port_types={}, parameter_quantization=d.notes,
                outputs=outputs, hw={"ProdHWDeviceType": HOST}, hw_default=not hw,
                metrics=dict(engine="python", nblocks=len(blocks)))


def record_refusal(error, prior):
    error.more = dict(getattr(error, "more", {}), prior_refusal=dict(
        code=prior.code, where=prior.where, message=prior.message, **getattr(prior, "more", {})))
