"""Single-rate scalar graphs with a controlled state.

This is a closed graph grammar. Every block, port and setting must be consumed
before the first tick. In particular the presence of a ResetPort never enables
a general subsystem lowering. Types are (signed, word, fraction) throughout.
"""
from collections import deque
from fractions import Fraction
import math
import re

import fxgraph_lib as G
import fxdtiwide as DTI

fc = G.fc
HOST = "Intel->x86-64 (Windows64)"
PERIODS = (0.03125, 0.125, 0.25, 0.5, 1, 2)
LENGTHS = ("1", "2", "3", "4", "5", "8", "12", "16")
EDGES = ("rising", "falling", "either", "level", "level hold")
METHODS = ("Integration: Forward Euler", "Integration: Backward Euler", "Integration: Trapezoidal")
ROUND = ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest")
INHERIT = "Inherit: Inherit via internal rule"
MEMORY = ("UnitDelay", "Delay", "DiscreteIntegrator")
ARITH = ("RndMeth", "SaturateOnIntegerOverflow", "OutDataTypeStr")
FIELDS = {
    "Inport": ("SampleTime",),
    "Outport": (),
    "ResetPort": ("ResetTriggerType",),
    "EnablePort": ("StatesWhenEnabling",),
    "EnabledOutport": ("OutputWhenDisabled", "InitialOutput"),
    "UnitDelay": ("SampleTime", "InitialCondition"),
    "Delay": ("SampleTime", "DelayLength", "DelayLengthSource", "InitialCondition",
              "InitialConditionSource", "ShowEnablePort", "ExternalReset"),
    "DiscreteIntegrator": ARITH + ("SampleTime", "IntegratorMethod", "gainval", "ExternalReset",
                                   "InitialCondition", "InitialConditionSource", "InitialConditionSetting",
                                   "LimitOutput"),
    "Gain": ARITH + ("Gain", "ParamDataTypeStr", "SampleTime"),
    "Sum": ARITH + ("Inputs", "AccumDataTypeStr", "SampleTime"),
}


def has_control_port(b):
    """Reset, enable and external initial state belong to this compiler."""
    return b.get("type") in ("Delay", "DiscreteIntegrator") and (
        str(b.get("ExternalReset", "none")).strip().lower() != "none"
        or str(b.get("ShowEnablePort", "off")).strip().lower() != "off"
        or str(b.get("InitialConditionSource", "internal")).strip().lower() == "external")


def candidate(blocks):
    """Called only for a non-plain graph. The result selects a compiler, never an answer."""
    gates = sorted(n for n,b in blocks.items() if isinstance(b, dict) and b.get("type") in ("ResetPort", "EnablePort"))
    if len(gates) > 1:
        refuse(at(gates[1]), "Multiple subsystem controls", "Keep one EnablePort or one ResetPort.")
    if gates:
        return gates[0]
    for name, b in sorted(blocks.items()):
        if not isinstance(b, dict):
            continue
        kind = b.get("type")
        if kind == "built-in/DiscreteIntegrator" or (
                kind == "DiscreteIntegrator" and str(b.get("InitialConditionSetting", "")).strip() == "Output"):
            return name
        if has_control_port(b):
            return name


def refuse(where, reason, repair, native=None):
    more = {"next_step": repair}
    if native:
        ids = ["MATLAB:MException:MultipleErrors", "Simulink:DataType:" + native]
        more["native_ids"] = ids
        reason += " (" + " ".join(ids) + ")"
    err = G.GraphError("PORT_TYPE_INVALID" if native else "UNSUPPORTED", where, reason + ". " + repair)
    err.more = more
    raise err


def at(n, key=None):
    return "design.blocks." + n + ("." + key if key else "")


def number(v, where):
    text = str(v).strip()
    if re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", text):
        value = float(text)
        if math.isfinite(value) and (value or not re.search("[1-9]", text.lower().split("e")[0])):
            return value
    refuse(where, "Expected a finite scalar", "Write one decimal literal in the parameter's range.")


def check_type(t, where, widths=(2, 64), fractions=(-12, 78), extra=14):
    least, most = widths
    low, high = fractions
    if (not isinstance(t, tuple) or not least <= t[1] <= most
            or not low <= t[2] <= min(high, t[1] + extra)):
        refuse(where, "Outside the recorded binary-point range",
               f"Use scalar fixdt with {least} to {most} bits and fraction {low} to min({high},wl+{extra}), e.g. fixdt(1,16,4).")


def options(req):
    G.check_request_fields(req, G.REQUEST_FIELDS)
    if req.get("engine", "auto") not in ("auto", "python"):
        refuse("engine", "Controlled blocks run in Python", "Use engine auto or python.")
    if req.get("diagnostics", False) is not False:
        refuse("diagnostics", "Controlled runs have no event counts", "Omit diagnostics.")
    hw = req.get("hw", {})
    if not isinstance(hw, dict) or hw.get("ProdHWDeviceType", HOST) != HOST or set(hw) - {"ProdHWDeviceType"}:
        refuse("hw", "Only the default Intel target was recorded with controls", "Omit hw.")
    if set(req["design"]) - {"blocks", "lines"}:
        refuse("design", "Extra design constraints with controls", "Use just blocks and lines.")
    if not isinstance(req["design"].get("lines"), list):
        refuse("design.lines", "Expected a list of wires", "Supply one src and dst object per wire.")


class Circuit:
    multirate = False

    def __init__(self, design, control):
        self.blocks = design["blocks"]
        if self.blocks[control]["type"] == "built-in/DiscreteIntegrator":
            block = dict(self.blocks[control], type="DiscreteIntegrator")
            block.setdefault("InitialConditionSetting", "Output")
            self.blocks = {**self.blocks, control: block}
        self.notes = {}
        self.types = {}
        self.ports = {}
        self.remaining = set(self.blocks)
        self.scope = ""
        self.reset = self.enable = self.external = self.tail = self.add = self.gain = None
        self.mode = "None"
        self.integrator = None
        self.enabled = self.kind(control) == "EnablePort"
        self.resettable = self.kind(control) == "ResetPort"
        self.outer = self.enabled or self.resettable
        if self.outer:
            if control.count("/") != 1:
                refuse(at(control), f"{self.kind(control)} needs one subsystem level", "Use S/control and name the state S/d.")
            self.scope = control.split("/")[0] + "/"
        for n, b in self.blocks.items():
            kind = self.kind(n)
            if kind not in FIELDS:
                refuse(at(n), f"{kind} is outside the controlled graph",
                       "Use one state between Inport and Outport, with an optional feedback Sum.")
            extra = sorted(set(b) - {"type"} - set(FIELDS[kind]))
            if extra:
                refuse(at(n, extra[0]), f"{extra[0]} was not recorded on this {kind}", "Omit this parameter.")
            prefix = "" if kind in ("Inport", "Outport") else self.scope
            if not n.startswith(prefix) or "/" in n[len(prefix):]:
                refuse(at(n), "Wrong subsystem level", "Keep ports at the root and state, Gain and Sum beside the control port.")
        for i, line in enumerate(design["lines"]):
            loc = f"design.lines[{i}]"
            if not isinstance(line, dict) or any(not isinstance(line.get(k), str) or line[k] not in self.blocks
                                                 for k in ("src", "dst")):
                refuse(loc, "Missing line endpoint", "Wire two named blocks using src and dst.")
            dst = line["dst"]
            port = str(line.get("dport", 1))
            if str(line.get("sport", 1)) != "1" or port not in ("1", "2", "3") or (dst, int(port)) in self.ports:
                refuse(loc, "Invalid or duplicate port", "Use sport 1 and wire each required dport once.")
            self.ports[dst, int(port)] = line["src"]
        self.inports = [n for n in self.blocks if self.kind(n) == "Inport"]
        ys = [n for n in self.blocks if self.kind(n) == "Outport"]
        if len(ys) != 1:
            refuse("design.blocks", "Expected one observation", "Connect the final state to one Outport.")
        self.y = self.take(ys[0], ("Outport",))
        end = self.source(self.y)
        if self.enabled:
            self.take(control, ("EnablePort",))
            self.enable = self.input(control)
            self.restart = self.choice(control, "StatesWhenEnabling", ("held", "reset")) == "reset"
            self.boundary = self.take(end, ("EnabledOutport",))
            self.clear = self.choice(end, "OutputWhenDisabled", ("held", "reset")) == "reset"
            if "InitialOutput" not in self.blocks[end]:
                refuse(at(end), "Missing InitialOutput", "Set InitialOutput to a scalar on the output grid, e.g. 0.")
            end = self.source(end)
        elif self.resettable:
            self.take(control, ("ResetPort",))
            self.mode = self.choice(control, "ResetTriggerType", EDGES).capitalize()
            self.reset = self.input(control)
        if self.outer:
            if self.kind(end) == "UnitDelay" and self.kind(self.ports.get((end, 1))) in MEMORY:
                self.tail = self.take(end, ("UnitDelay",))
                end = self.source(end)
        elif end != control:
            refuse(at(self.y), "The output is not the controlled state", "Wire the controlled block directly to the Outport.")
        self.state = self.take(end, MEMORY)
        data = self.source(end)
        if self.kind(data) == "Sum":
            self.add = self.take(data, ("Sum",))
            self.choice(data, "Inputs", ("++",))
            if self.source(data, 2) != end:
                refuse(at(data), "Unexpected feedback path", "Wire the first state to Sum port 2 and the input or pre-Gain to port 1.")
            data = self.source(data)
        if self.outer and self.kind(data) == "Gain":
            self.gain = self.take(data, ("Gain",))
            data = self.source(data)
        self.x = self.take(data, ("Inport",))
        if self.kind(end) == "DiscreteIntegrator":
            self.integrator_ports()
        elif self.kind(end) == "Delay":
            self.delay_ports()
        if self.remaining or self.ports:
            name = min(self.remaining) if self.remaining else min(self.ports)[0]
            refuse(at(name), "Unused block or extra wire in this graph",
                   "Use one input per port, one state and just its recorded control and feedback lines.")

    def kind(self, n):
        b = self.blocks.get(n)
        return b["type"] if isinstance(b, dict) and isinstance(b.get("type"), str) else None

    def source(self, n, port=1):
        src = self.ports.pop((n, port), None)
        if src is None:
            kind = self.kind(n)
            guide = {
                "Delay": "Connect data, optional enable, then optional reset.",
                "DiscreteIntegrator": "Connect data, optional reset, then optional IC.",
                "Sum": "Connect data to 1 and the primary state to 2.",
                "Outport": "Connect the final state or EnabledOutport.",
                "EnabledOutport": "Connect the last state inside the subsystem.",
            }
            refuse(at(n), f"Missing input {port} of {kind}",
                   guide.get(kind, f"Wire a separate root Inport to {n}."))
        return src

    def take(self, n, kinds):
        if n not in self.remaining or self.kind(n) not in kinds:
            refuse(at(n), "Shared or unexpected block in this position", "Use a distinct " + " or ".join(kinds) + ".")
        self.remaining.remove(n)
        return n

    def input(self, n, port=1):
        return self.take(self.source(n, port), ("Inport",))

    def text(self, n, key, default=""):
        return str(self.blocks[n].get(key, default)).strip()

    def choice(self, n, key, choices, default=None):
        v = self.text(n, key, choices[0] if default is None else default)
        if v not in choices:
            refuse(at(n, key), f"{key} {v!r} is outside the recorded settings",
                   f"Set {key} to " + " or ".join(choices) + ".")
        return v

    def delay_ports(self):
        n = self.state
        self.choice(n, "DelayLengthSource", ("Dialog",))
        self.choice(n, "InitialConditionSource", ("Dialog",))
        en = self.choice(n, "ShowEnablePort", ("off",) if self.outer else ("off", "on"))
        mode = self.choice(n, "ExternalReset", ("None",) if self.resettable else ("None",) + tuple(e.capitalize() for e in EDGES))
        if self.resettable:
            return
        self.mode = mode
        if en == "on":
            self.enable = self.input(n, 2)
        if mode != "None":
            self.reset = self.input(n, 3 if en == "on" else 2)
        if not self.enable and not self.reset:
            refuse(at(n), "No active control", "Set ShowEnablePort to on and wire port 2.")

    def integrator_ports(self):
        n = self.state
        self.choice(n, "LimitOutput", ("off",))
        if self.outer:
            self.setting = self.choice(n, "InitialConditionSetting", ("Auto",), "unset")
            self.choice(n, "InitialConditionSource", ("internal",))
            if self.resettable:
                self.choice(n, "ExternalReset", ("none",))
            elif self.choice(n, "ExternalReset", ("none", *DTI.TRIGGER)) != "none":
                self.reset = self.input(n, 2)
            return
        # S16's library and the recorded built-in start differently on
        # backward Euler and trapezoidal resets. Never guess the dialog.
        self.setting = self.choice(n, "InitialConditionSetting", ("Output", "Auto"), "unset")
        if self.choice(n, "ExternalReset", ("none", *DTI.TRIGGER)) != "none":
            self.reset = self.input(n, 2)
        if self.choice(n, "InitialConditionSource", ("internal", "external")) == "external":
            port = 3 if self.reset else 2
            if "InitialCondition" in self.blocks[n]:
                refuse(at(n, "InitialCondition"), "Two IC sources", f"With external IC use just port {port}.")
            self.external = self.input(n, port)

    def clocks(self):
        period = None
        for n in [*self.inports, self.state, self.tail]:
            if n is None:
                continue
            ts = self.text(n, "SampleTime", "-1")
            if ts == "-1":
                continue
            if ts.startswith("["):
                refuse(at(n, "SampleTime"), f"Non-scalar period {ts}",
                       "Use one scalar period with zero offset throughout, e.g. 1.")
            value = number(ts, at(n, "SampleTime"))
            if value not in PERIODS or period is not None and period != value:
                refuse(at(n, "SampleTime"), f"Unrecorded or mixed period {ts}",
                       "Use one SampleTime on all inputs and the state, e.g. 1.")
            period = value
        period = period or 1
        for n in (self.add, self.gain):
            if n:
                ts = self.text(n, "SampleTime", "-1")
                if ts != "-1" and number(ts, at(n, "SampleTime")) != period:
                    refuse(at(n, "SampleTime"), f"Period {ts} differs from the graph period",
                           f"Omit SampleTime here or set it to {period}.")
        return period

    def arithmetic(self, n):
        rm = self.choice(n, "RndMeth", ROUND)
        sat = self.choice(n, "SaturateOnIntegerOverflow", ("off", "on"))
        return rm, "Saturate" if sat == "on" else "Wrap"

    def parameter(self, n, key, t, default="0"):
        where = at(n, key)
        text = self.text(n, key, default)
        value = Fraction(number(text, where))
        s, w, f = t
        unit = Fraction(2) ** -f
        high = ((1 << (w-s)) - 1) * unit
        if value > high:
            # Wide all-ones rails can round up one code in binary64.
            # Only the exact decimal endpoint was confirmed.
            from decimal import Decimal
            if Decimal(text) == high:
                value = high
        if not (-(1 << (w-1)) if s else 0) * unit <= value <= high:
            refuse(where, f"{key} is outside {G._tstr(t)} before rounding", "Use an in-range value such as 0.")
        G._param_note(value, t, where, self.notes)
        return fc._quant_param(value, *t)

    def pinned(self, n, key, t):
        if fc._named_type(self.text(n, key)) != t:
            refuse(at(n, key), "Feedback and pre-gain arithmetic must stay on the input grid",
                   f"Set {key} to {G._tstr(t)}.")

    def setup_integrator(self, data, period):
        n = self.state
        method = self.choice(n, "IntegratorMethod", METHODS)
        if self.add and method != METHODS[0]:
            refuse(at(n, "IntegratorMethod"), "Direct feedthrough in this loop", f"Use {METHODS[0]} with feedback.")
        gain = number(self.text(n, "gainval", "1"), at(n, "gainval"))
        out = self.text(n, "OutDataTypeStr", INHERIT)
        pin = fc._named_type(out)
        if not self.outer and (self.setting == "Output" or not self.reset):
            if self.add or period != 1 or gain != 1 or (out != INHERIT and pin != data):
                refuse(at(n, "InitialConditionSetting"), "Output or a standalone integrator without reset has narrower coverage",
                       "Use gainval and SampleTime 1, no feedback and an inherited output or the input type.")
        if self.add:
            self.pinned(n, "OutDataTypeStr", data)
        if out != INHERIT:
            # Round two adds same-width shifts beyond the normal bounds.
            # Preserve the earlier directly measured Auto pins down to -14.
            shifted = (isinstance(pin, tuple) and pin[:2] == data[:2]
                       and pin[2] - data[2] in (-3, -2, -1, 1, 2))
            if not shifted:
                if not self.outer and isinstance(pin, tuple) and pin[2] < -12:
                    check_type(pin, at(n, "OutDataTypeStr"), (3, 63), (-14, 65))
                else:
                    check_type(pin, at(n, "OutDataTypeStr"))
            if pin[0] != data[0]:
                refuse(at(n, "OutDataTypeStr"), "A change of signedness was not recorded", "Keep the input signedness.")
        p = {k: str(v).strip() for k, v in self.blocks[n].items()}
        p.update(IntegratorMethod=method, gainval=str(gain), OutDataTypeStr=out, _DtiT=period,
                 InitialConditionSetting=self.setting)
        if gain not in (0.5, 1, 2, 4):
            # Non-power-of-two runtime gains were drawn at period one,
            # on an explicit output equal to the input.
            if (gain not in (0.1, 0.3, 0.625, 1.5) or period != 1 or pin != data
                    or not 8 <= data[1] <= 30
                    or not 2 <= fc.dti_word_gain(p, data)[2] <= 32):
                refuse(at(n, "gainval"), "Unrecorded gain, period or runtime word",
                       "Use gainval 0.5, 1, 2 or 4. Other measured gains require period 1, an 8 to 30 bit input and matching explicit output.")
        t = fc._dti_type(p, data)[:3]
        start = None
        if self.external:
            external = self.types[self.external]
            if external != t:
                native = (self.setting == "Auto" and self.reset and pin == data
                          and isinstance(external, tuple) and external[::2] == t[::2] and external[1] in (8, 16))
                refuse("inputs." + self.external, "External IC differs from the state type",
                       f"Use {G._tstr(t)} on IC port {3 if self.reset else 2}.",
                       "InputPortDataTypeMismatch" if native else None)
        else:
            start = self.parameter(n, "InitialCondition", t)
        self.integrator = DTI.Integrator(p, data, start, None)
        return t

    def compile(self, types):
        self.types.update(types)
        period = self.clocks()
        n, data = self.state, types[self.x]
        integral = self.kind(n) == "DiscreteIntegrator"
        check_type(data, "inputs." + self.x)
        invalid = []
        for port, role in ((self.enable, "Enable"), (self.reset, "Reset")):
            if not port:
                continue
            t = types[port]
            if (role == "Enable" and self.enabled) or (role == "Reset" and integral and not self.resettable):
                check_type(t, "inputs." + port)
            elif not isinstance(t, tuple) or t[2] or t[1] > 64:
                refuse("inputs." + port, f"{role} requires unscaled integer samples", "Use fixdt(1,8,0).")
            elif t[1] not in (8, 16, 32) and t != (0, 1, 0):
                invalid.append((port, role))
        if len(invalid) > 1:
            refuse("inputs", "Both Delay control types are incompatible and diagnostic order is unverified",
                   "Use int8 for enable and reset.")
        arithmetic = [self.arithmetic(b) for b in (self.add, self.gain, n if integral else None) if b]
        if len(set(arithmetic)) > 1:
            refuse(at(n), "Mixed arithmetic settings",
                   "Use the same RndMeth and SaturateOnIntegerOverflow on Sum, Gain and integrator.")
        if arithmetic:
            self.rm, self.om = arithmetic[0]
        if self.add:
            for key in ("OutDataTypeStr", "AccumDataTypeStr"):
                self.pinned(self.add, key, data)
            self.types[self.add] = data
        if self.gain:
            self.pinned(self.gain, "OutDataTypeStr", data)
            gt = fc._named_type(self.text(self.gain, "ParamDataTypeStr"))
            if not isinstance(gt, tuple) or not (gt[0] and gt[1] in (8, 16, 32) and gt[2] in (2, 4, 6)):
                refuse(at(self.gain, "ParamDataTypeStr"), "Unrecorded Gain parameter type", "Use fixdt(1,16,4).")
            if number(self.text(self.gain, "Gain"), at(self.gain, "Gain")) not in (-1, -0.75, 0.3, 0.375, 0.5, 1.25):
                refuse(at(self.gain, "Gain"), "Unrecorded scale", "Use -1, -0.75, 0.3, 0.375, 0.5 or 1.25.")
            self.scale = self.parameter(self.gain, "Gain", gt) * Fraction(2) ** -gt[2]
            self.types[self.gain] = data
        if integral:
            out = self.setup_integrator(data, period)
        else:
            out = data
            size = 1 if self.kind(n) == "UnitDelay" else int(self.choice(n, "DelayLength", LENGTHS, "2"))
            self.initial = [self.parameter(n, "InitialCondition", out)] * size
        self.types[n] = self.types[self.y] = out
        if self.enabled:
            self.types[self.boundary] = out
            self.initial_output = self.parameter(self.boundary, "InitialOutput", out)
        if self.tail:
            self.types[self.tail] = out
            self.tail_ic = self.parameter(self.tail, "InitialCondition", out)

        if invalid:
            port, role = invalid[0]
            refuse("inputs." + port, f"Invalid {role} type {G._tstr(types[port])}",
                   "Use unscaled int8, int16, int32, their unsigned versions, or fixdt(0,1,0).",
                   f"Invalid{role}InputDataType")

    def run(self, samples, steps, record):
        rows = {n: [] for n in record}
        data = self.types[self.x]
        integ = self.integrator
        queue = None if integ else deque(self.initial)
        held = prev = before = 0
        published = self.initial_output if self.enabled else None
        running = False
        tail = self.tail_ic if self.tail else None
        for i in range(steps):
            tick = {n: xs[i] for n, xs in samples.items()}
            x = tick[self.x]
            r = tick.get(self.reset, 0)
            active = tick.get(self.enable, 1) > 0
            if self.enabled and not active:
                # A disabled subsystem does not even sample the inner reset.
                running = False
                if self.clear:
                    published = self.initial_output
                tick[self.boundary] = tick[self.y] = published
                for name, row in rows.items():
                    row.append(tick[name])
                continue
            restart = self.enabled and not running and self.restart
            running = True
            # Standalone Delay consumes a crossing even when disabled.
            # Integrator-local triggers are handled in begin().
            hit = fc.delay_reset(self.mode, r, prev, before)
            before, prev = prev, r
            if self.gain:
                tick[self.gain] = x = fc._overflow(DTI.rounded(x * self.scale, self.rm), *data[:2], self.om)
            if self.tail and (restart or (hit and self.resettable)):
                tail = self.tail_ic
            if integ:
                head = integ.begin(r, tick.get(self.external), restart or hit)
            else:
                if active and (restart or hit):
                    queue = deque(self.initial)
                head = queue[0] if active else held
            if self.add:
                tick[self.add] = x = fc._overflow(x + head, *data[:2], self.om)
            if integ:
                held = integ.advance(x)
            elif active:
                held = queue.popleft()
                queue.append(x)
            tick[self.state] = held
            if self.tail:
                tick[self.tail], tail = tail, held
            tick[self.y] = tick[self.tail or self.state]
            if self.enabled:
                published = tick[self.boundary] = tick[self.y]
            for name, row in rows.items():
                row.append(tick[name])
        return rows


def simulate(req, control, read_inputs, max_work):
    options(req)
    c = Circuit(req["design"], control)
    types, samples, count = read_inputs(req, c)
    steps = req.get("nsteps", count)
    if type(steps) is not int or not 1 <= steps <= min(count, G.MAX_STEPS) or steps * len(c.blocks) > max_work:
        refuse("nsteps", "Invalid or excessive run length", "Supply equal nonempty inputs and request at most their length.")
    if "stop_time" in req:
        refuse("stop_time", "Controlled graphs run by sample count", "Omit stop_time and give nsteps.")
    c.compile(types)
    want = req.get("outputs", "outports")
    record = [c.y] if want == "outports" else list(c.types) if want == "all" else want
    if not isinstance(record, list) or any(not isinstance(n, str) or n not in c.types for n in record):
        refuse("outputs", "Unknown signal or a port with no output", "Use outports, all or a list of signal names.")
    if c.enabled and set(record) - set(c.inports) - {c.y, c.boundary}:
        refuse("outputs", "An internal signal has no sample on disabled ticks",
               "Request outports or name the root inputs, EnabledOutport and root Outport.")
    rows = c.run(samples, steps, record)
    compiled = {n: G._tstr(t) for n, t in c.types.items()}
    outputs = {}
    for n, row in rows.items():
        s, w, f = c.types[n]
        outputs[n] = dict(type=compiled[n], s=s, wl=w, fl=f, ints=row)
    return dict(status="ok", compiled_types=compiled, compiled_port_types={}, parameter_quantization=c.notes,
                outputs=outputs, hw={"ProdHWDeviceType": HOST}, hw_default=not req.get("hw"),
                metrics=dict(engine="python", nblocks=len(c.blocks)))
