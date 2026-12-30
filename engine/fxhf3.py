"""Everyday forms around a design that is answered already. Asked last, after every other road has declined.

Each rule removes one recorded shell, asks the established roads for what is left, and puts the shell back:
  pin       a conversion without a type takes the type written on the Outport behind it
  counter   an HDL Counter with control ports counts samples, whatever the period
  slope     a conversion of a fixed-point signal to a slope and bias type has no clock
  modulo    the event counter: increment, Switch, Wrap To Zero, Unit Delay
  history   a Delay with enable and reset, or with its length from a port
  lanes     comparisons with zero and the logic behind them, lane by lane
  stage     the last block before the Outports turns fixed point into floating point
No rule rounds anything the recordings do not show."""
from collections import defaultdict
from copy import deepcopy
from fractions import Fraction
from itertools import count as counting
from math import inf, isfinite
from pathlib import Path
import re

import fxclock
import fxgraph_lib as G
import fxhdl
import fxmultirate
import fxnum
import fxreal
import option_validation
import parameter_bounds
from fxchannels import delay_hit
from fxhdl import COUNTER_DEFAULTS
from fxordinary import HOST, inputs, names, out
from fxword import B, D, S, FLOAT, floating, require

IO = ("Inport", "Outport")
BACK = "Inherit: Inherit via back propagation"
RULE = "Inherit: Inherit via internal rule"
VALUE = "Inherit: Inherit from 'Constant value'"
AUTO = "Inherit: auto"
RWV = "Real World Value (RWV)"
SAMPLE = "Elements as channels (sample based)"
FRACTIONS = range(-2, 18)
PLAIN = {"DataTypeConversion", "Gain", "Sum", "Bias", "Product", "Switch", "MinMax", "Abs", "UnaryMinus", "Saturation",
         "RelationalOperator", "LogicalOperator", "CompareToConstant", "CompareToZero", "BitwiseOperator",
         "UnitDelay", "Delay", "Constant", *IO}
READ = PLAIN | {"HDLCounter", "WrapToZero", "IncrementRealWorld"}
LANES = {"CompareToZero", "CompareToConstant", "BitwiseOperator", "LogicalOperator", "UnitDelay", *IO}


# what the registers of the shared readers do not hold of the blocks this file reads itself
NUMBERS = {"Delay": {"DelayLengthUpperLimit": "scalar"}, "HDLCounter": dict.fromkeys(parameter_bounds.NAMED_NUMERIC["HDLCounter"], "scalar")}


# What was recorded, beside this file in fxhf3_recorded.tsv: kind, number of recorded designs with every type and word right, one of them, names.
#   way   every decision one recorded design went through, by name. A new design is answered only when all its decisions stand together in one of them.
#   axis  a value that changes no decision of a rule (the type that a Delay holds, a comparison, a rounding): recorded once in that rule is enough
# a test asks a recorded design for each row.
TABLE = [row.split("\t") for row in Path(__file__).with_name("fxhf3_recorded.tsv").read_text(encoding="utf-8").splitlines()[1:]]
WAYS = [frozenset(row[3].split("; ")) for row in TABLE if row[0] == "way"]
AXES = {row[3] for row in TABLE if row[0] == "axis"}


def grade(t):
    """the class of a type that a decision may hang on"""
    if isinstance(t, str) and t not in (B, *FLOAT):
        t = dtype(t)
    if isinstance(t, str):
        return t
    s, w, f = t
    return ("signed" if s else "unsigned") + " above 32 bits"*(w > 32) + (
        " whole" if f == 0 else " with a fraction below 0" if f < 0 else " with a fraction above the word" if f > w else " with a fraction")


class Broken(G.GraphError):
    """The design breaks a rule of its own blocks. No other road answers it, so this is the reason that is told."""


def shared(read, *args):
    """what a shared reader of the engine gives back; what it refuses is the reason that is told"""
    try:
        return read(*args)
    except G.GraphError as error:
        raise Broken(error.code, error.where, error.message) from None


def numeral(kind, field, text):
    """canonical text of a dialog number by the one number reader, or its NumError; None for a field that is no number"""
    how = {**G.NUMERIC_VALUES.get(kind, {}), **NUMBERS.get(kind, {})}.get(field)
    return how and fxnum.canonical(text, how)


def dialogs(blocks):
    """Every setting as the shared readers of the engine give it: options and flags in their one spelling, each field held against
    the dialog of its block, each number parsed. A setting that is wrong in itself is told, also one that is inactive or that a
    rule here would never look at. One that is only not evaluated stays as it is written: `fields` tells it when a rule reads that block."""
    blocks = deepcopy(blocks)
    shared(G.canonicalize_design, dict(blocks=blocks))
    shared(option_validation.check, dict(blocks=blocks))
    for n, b in blocks.items():
        k = b["type"]
        for field, text in b.items():
            where = "design.blocks.%s.%s" % (n, field)
            if field == "type" or k not in READ:
                continue
            try:
                G._check_params(k, {field: text}, "design.blocks." + n)
            except G.GraphError as error:       # not supported by the road that checks here: these rules answer some of that
                if error.code == "BAD_PARAM":
                    raise Broken(error.code, error.where, error.message) from None
            value = numeral(k, field, text)
            # a Constant and the fields the original takes in more forms have further readers inside
            if isinstance(value, fxnum.NumError) and value.code == "BAD_PARAM" and k != "Constant" and (k, field) not in G.SIMULINK_ACCEPTS_NUMERIC:
                raise Broken(value.code, where, value.message)
        # a number that is only not evaluated is told by `fields`
        if k == "HDLCounter" and not any(isinstance(numeral(k, field, text), fxnum.NumError) for field, text in b.items()):       # its settings have one reader, the one that builds the counter; the clock is read by the frame
            try:
                fxhdl._counter(n, {**b, "CountSampTime": "1"}, "", {}, {}, lambda *a: None, defaultdict(list), "design.blocks." + n)
            except G.GraphError as error:
                if error.code == "BAD_PARAM":
                    raise Broken(error.code, error.where, error.message) from None
    return blocks


def double_of(text):
    """a finite dialog number as the double it is"""
    v = fxnum.canonical(text, "scalar")
    require(not isinstance(v, fxnum.NumError))
    v = float(v)
    require(isfinite(v))
    return v


def integer(text):
    v = double_of(text)
    require(v == int(v))
    return int(v)


# parts of a reply that are rebuilt; all others are carried over
CORE = {"status", "summary", "compiled_types", "compiled_port_types", "outputs", "export", "hw", "hw_default", "metrics", "input_sha256",
        "timing", "_region", "refusal_kind", "next_step"}
# settings the original has not on these blocks (fxgraph_lib: ParamUnknown); it is no matter of the clock whether they agree with it
TIMELESS = {*G.NO_SAMPLE_TIME, "CompareToConstant", "IncrementRealWorld", "Bias", "HDLCounter"}


def due(original):
    """A request is offered to these rules when it was not supported. One that is wrong in itself keeps its reason."""
    return (original.code == "UNSUPPORTED" or original.code == "MISSING_FIELD" and original.where.startswith("inputs.")
            or original.code == "BAD_TYPE" and original.message.partition(" is no type")[0].count(",") == 3)


def declares(b, row):
    """the type written on a root port is the type of its signal"""
    text = b.get("OutDataTypeStr", AUTO)
    have = row["type"] if isinstance(row.get("type"), str) else label((row["s"], row["wl"], row["fl"]))
    return text == AUTO or (text if text in (B, *FLOAT) else label(dtype(text))) == have


def entries(b):
    """number of input ports a block shows with these settings; None for a block no rule of this file reads itself"""
    k, p = b["type"], {**G.DEFAULTS.get(b["type"], {}), **b}
    if k in ("Inport", "Constant"):
        return 0
    if k in ("Outport", "DataTypeConversion", "UnitDelay", "CompareToZero", "CompareToConstant", "WrapToZero", "IncrementRealWorld"):
        return 1
    if k == "Switch":
        return 3
    if k == "Product" and p["Inputs"] in ("2", "**"):
        return 2
    if k == "Delay":
        return (1 + (p.get("DelayLengthSource", "Dialog") == "Input port") + (p.get("ShowEnablePort", "off") == "on")
                + (p.get("ExternalReset", "None") != "None") + (p.get("InitialConditionSource", "Dialog") == "Input port"))
    if k == "HDLCounter" and p["CountLoadPort"] == p["CountDirPort"] == "off":
        return (p["CountResetPort"] == "on") + (p["CountEnbPort"] == "on")
    return None


def dtype(text):
    """(sign, word, fraction) of a written binary-point type"""
    t = G.fc.parse_type(text)
    require(t is not None)
    s, w, f = t
    require(s in (0, 1) and 2 <= w <= 64 and -99 <= f <= 99)
    return s, w, f


def label(t):
    return t if isinstance(t, str) else "fixdt(%d,%d,%d)" % t


def rails(t):
    s, w, _ = t
    return -(s << (w-1)), (1 << (w-s))-1


def code(text, t):
    """A dialog number that the type holds exactly. A rounded one keeps its earlier refusal."""
    if t in FLOAT:
        v = double_of(text)
        require(floating(v, t) == v)
        return v
    v = Fraction(double_of(text)) * Fraction(2)**t[2]
    lo, hi = rails(t)
    require(v.denominator == 1 and lo <= v <= hi)
    return int(v)


class Frame:
    """One host clock, plain names, every dialog value a string."""
    def __init__(self, q, read, limit, options):
        require(isinstance(q, dict) and q.keys() <= {"design", "inputs", "nsteps", "hw", "engine", "detail", "outputs"})
        require(q.get("outputs", "outports") == "outports" and isinstance(q.get("inputs"), dict))
        hw = q.get("hw", {})
        require(isinstance(hw, dict) and hw.keys() <= {"ProdHWDeviceType"} and hw.get("ProdHWDeviceType", HOST) == HOST)
        d = q["design"]
        self.q, self.read, self.limit, self.options = q, read, limit, options
        for n, b in d["blocks"].items():
            require(re.fullmatch("[a-zA-Z][a-zA-Z0-9_]*", n) and all(isinstance(v, str) for v in b.values()))
        self.blocks = dialogs(d["blocks"])
        self.wires = {n: {} for n in self.blocks}
        self.uses = {n: [] for n in self.blocks}
        for line in d["lines"]:
            require(isinstance(line, dict) and line.keys() <= {"src", "sport", "dst", "dport"})
            a, i, z, j = line["src"], line.get("sport", 1), line["dst"], line.get("dport", 1)
            require(type(i) is type(j) is int and self.blocks[a]["type"] != "Outport")
            if j in self.wires[z]:
                raise Broken("BAD_CONNECTION", "design.lines[%d]" % d["lines"].index(line), "%s input %d is driven twice" % (z, j))
            self.wires[z][j] = a, i
            self.uses[a].append((z, j))
        ports = {n: entries(b) for n, b in self.blocks.items()}
        for k, line in enumerate(d["lines"]):
            a, z, i, j = line["src"], line["dst"], line.get("sport", 1), line.get("dport", 1)
            if i != 1 and ports[a] is not None and self.blocks[a]["type"] != "HDLCounter":
                raise Broken("BAD_CONNECTION", "design.lines[%d]" % k, "%s has no output port %d" % (a, i))
            if ports[z] is not None and not 1 <= j <= ports[z]:
                raise Broken("BAD_CONNECTION", "design.lines[%d]" % k, "%s has no input port %d" % (z, j))
        # an open port is grounded by the original; no recording here shows that
        require(all(w is None or len(self.wires[n]) == w for n, w in ports.items()))
        require(not any("SampleTime" in b and b["type"] in TIMELESS for b in self.blocks.values()))
        clocks = set()
        for n, b in self.blocks.items():
            k = b["type"]
            t = b.get("CountSampTime" if k == "HDLCounter" else "SampleTime", "1" if k in ("Inport", "HDLCounter") else "-1")
            if not (k == "Constant" and float(shared(fxnum.canonical, t, "scalar")) in (inf, -1.)):
                # what the reader of periods does not evaluate, an expression, is refused with its reason; at any other text the refusal of the base stands
                try:
                    fxmultirate._frac(t, "design.blocks.%s.%s" % (n, "CountSampTime" if k == "HDLCounter" else "SampleTime"))
                except G.GraphError as error:
                    if error.code == "UNSUPPORTED":
                        raise Broken(error.code, error.where, error.message) from None
                    raise
                clocks.add(fxclock.number(t))
                # these two set the clock; one that inherits it is not recorded
                require(k not in ("Inport", "HDLCounter") or fxclock.number(t) != -1)
        self.period, = clocks - {-1.}
        require(fxclock.ordinary(self.period) or self.period == 1)
        self.kinds = {b["type"] for b in self.blocks.values()}
        self.inports = [n for n, b in self.blocks.items() if b["type"] == "Inport"]
        self.outports = [n for n, b in self.blocks.items() if b["type"] == "Outport"]
        require(self.inports and self.outports and all(len(self.wires[n]) == 1 for n in self.outports))
        for n in self.outports:
            require(self.blocks[n].keys() <= {"type", "Port", "SampleTime", "OutDataTypeStr"})
        for kind in IO:
            shared(G.ordered_ports, self.blocks, kind)
        self.keys = {}
        for n in self.inports:
            w = 1 if n in q["inputs"] else sum(k.startswith(n+"[") for k in q["inputs"])
            self.keys[n] = names(n, w)
            b = self.blocks[n]
            # a root port declares its signal, it does not convert it
            require(b.keys() <= {"type", "Port", "PortDimensions", "SampleTime", "OutDataTypeStr"})
            size = b.get("PortDimensions", "-1")
            require("[" not in size and fxnum.dims(size) in ("-1", str(w)))
            require(declares(b, q["inputs"][self.keys[n][0]]))
        require({k for row in self.keys.values() for k in row} == set(q["inputs"]))
        # this frame has one clock, so every Inport has as many samples, before a rule takes one lane, one branch or the first steps
        have = {k: len(v) for k, row in q["inputs"].items() for w, v in row.items() if w in ("ints", "vals", "hex", "bool")}
        first = next(iter(have))
        for k, size in have.items():
            if size != have[first]:
                raise Broken("BAD_INPUT", "inputs.%s" % k, "%s has %d samples and %s, at the same sample time, %d: all inputs of one period must "
                             "have the same length" % (k, size, first, have[first]))
        require(have.keys() == q["inputs"].keys() and have[first])
        # a block that nothing reads is in no recording
        require(all(self.uses[n] for n in self.blocks if n not in self.outports))
        self.way = set()

    def branch(self, *words):
        """one decision on the way to the answer"""
        self.way.add(" ".join(filter(None, words)))

    def axis(self, *words):
        require(" ".join(filter(None, words)) in AXES)

    def recorded(self):
        """one recorded design took every decision that this one takes"""
        require(any(self.way <= way for way in WAYS))

    def given(self, n):
        """type of the samples of an Inport"""
        v = self.q["inputs"][self.keys[n][0]]
        return v["type"] if isinstance(v.get("type"), str) else (v["s"], v["wl"], v["fl"])

    def source(self, n, j=1):
        a, i = self.wires[n][j]
        require(i == 1)
        return a

    def fields(self, n, *known, **fixed):
        """the dialog of one block: only the known fields vary, all others stand at the recorded value"""
        b = {k: v for k, v in self.blocks[n].items() if k not in ("type", "SampleTime")}
        kind = self.blocks[n]["type"]
        require(b.keys() <= {*known, *fixed})
        for k, v in b.items():
            value = numeral(kind, k, v)
            if isinstance(value, fxnum.NumError):       # no two rules that read a dialog take the same kinds of blocks: no later one answers
                raise Broken(value.code, "design.blocks.%s.%s" % (n, k), value.message)
            require(k in known or (v == fixed[k] if value is None else double_of(v) == double_of(fixed[k])))
        return b

    def ports(self, ids, real=False):
        """(type, lanes) of Inports, by the reader every other road uses; floating samples by the reader of the floating roads"""
        class Inputs:
            inports = [k for n in ids for k in self.keys[n]]
            multirate = False
        floats = {k: inputs(self.q["inputs"][k]) for k in Inputs.inports if real and self.q["inputs"][k].get("type") in FLOAT}
        Inputs.inports = [k for k in Inputs.inports if k not in floats]
        plain = dict(self.q, inputs={k: self.q["inputs"][k] for k in Inputs.inports})
        types, words, length = self.read(plain, Inputs) if Inputs.inports else ({}, {}, None)
        for k, (t, row) in floats.items():
            # a sample that is no number is in no recording
            require(all(map(isfinite, row)))
            types[k], words[k] = t, row
        sizes = {len(words[k]) for k in types} | ({length} if length is not None else set())
        length, = sizes
        n = self.q.get("nsteps", length)
        require(type(n) is int and 1 <= n <= length and n * len(self.blocks) * 8 <= self.limit)
        found = {}
        for p in ids:
            t = types[self.keys[p][0]]
            require((real or t not in FLOAT) and all(types[k] == t for k in self.keys[p]))
            t = B if t == G.BOOL else t if t in FLOAT else tuple(t)
            require(t in (B, *FLOAT) or len(t) == 3)
            found[p] = t, [words[k][:n] for k in self.keys[p]]
        return n, found

    def ask(self, blocks, lines, inputs=None):
        q = dict(self.q, design=dict(blocks=deepcopy(blocks), lines=deepcopy(lines)))
        if inputs is not None:
            q["inputs"] = inputs
        import fxregion_api
        import fxroutes
        try:
            reply = fxregion_api.established(deepcopy(q), None)[2]
            # what the command line says beside an answer: wraps and saturations, values left out, samples outside a type
            import say
            for k, v in say.beside(deepcopy(q), reply, fxregion_api.aside).items():
                reply[k] = (reply.get(k) or []) + v if k == "warnings" else v
            return reply
        except G.GraphError as original:
            return fxroutes.resolve(q, original, self.read, self.limit, self.options)

    def stamp(self, reply):
        """the reply of the same samples at period 1, told at this period"""
        for row in reply["outputs"].values():
            row["t"] = fxclock.stamps(self.period, len(row.get("ints", row.get("bool", ()))))
        return self.closed(reply)

    @staticmethod
    def closed(reply):
        reply["export"] = dict(possible=False, code="UNSUPPORTED", where="design", message="This form has simulation only")
        return reply

    @staticmethod
    def carry(whole, part, keep, key=lambda n: n, added=()):
        """What happened inside is still told: overflow, rounded parameters, values left out, whatever the inner reply says about
        the blocks in keep. key names the element of a block in an overflow line; added: the ports a rule put there itself."""
        def ours(text):
            return any(w in added for w in re.findall("[A-Za-z0-9_]+", str(text)))

        for k, v in part.items():
            # A projected design must never replace the caller's graph in a checker.
            if k in CORE or k == "_form":
                continue
            # Per-output times are carried in outputs. A uniform inner clock is not multirate.
            if k == "sample_times" and isinstance(v, dict) and len(set(v.values())) == 1:
                continue
            if isinstance(v, dict):
                rows = {a: x for a, x in v.items() if (a.split(".")[2] in keep if a.startswith("design.blocks.") else not ours(a))}
                whole.setdefault(k, {}).update(rows)
            elif isinstance(v, list) and isinstance(whole.get(k, []), list):
                rows = [x for x in v if (x["block"].partition("[")[0] in keep if isinstance(x, dict) and "block" in x else not ours(x))]
                rows = [dict(x, block=key(x["block"])) if isinstance(x, dict) and "first_step" in x else x for x in rows]
                if rows:
                    whole[k] = whole.get(k, []) + [x for x in rows if x not in whole.get(k, [])]
            else:
                whole[k] = v
        return whole

    def settled(self, reply, rule):
        """the declaration on every Outport against the signal that arrives there"""
        for n in self.outports if rule not in (pin, slope) else ():
            text, have = self.blocks[n].get("OutDataTypeStr", AUTO), reply["compiled_types"].get(n) or reply["compiled_types"][n+"[1]"]
            if not declares(self.blocks[n], dict(type=have)):
                raise Broken("TYPE_MISMATCH", "design.blocks.%s.OutDataTypeStr" % n, "the port declares %s but its signal compiles to %s "
                             "(a port does not convert: Simulink reports a data type mismatch)" % (text, have))
        return reply

    def twin(self):
        blocks = deepcopy(self.blocks)
        for b in blocks.values():
            for k in ("SampleTime", "CountSampTime"):
                if k in b and fxclock.number(b[k]) != -1:
                    b[k] = "1"
        return self.stamp(self.ask(blocks, self.q["design"]["lines"]))

    def reply(self, compiled, rows, n):
        outputs = {}
        for name, (t, lanes) in rows.items():
            for key, row in zip(names(name, len(lanes)), lanes):
                compiled[key] = label(t)
                outputs[key] = out(t, row) if t in FLOAT or t == B else dict(type=label(t), s=t[0], wl=t[1], fl=t[2], ints=row)
        return self.closed(dict(status="ok", compiled_types=compiled, compiled_port_types={}, outputs=outputs,
                                hw={"ProdHWDeviceType": HOST}, hw_default="ProdHWDeviceType" not in self.q.get("hw", {}),
                                metrics=dict(engine="python", nblocks=len(self.blocks), nsteps=n)))

    def told(self, found, *more):
        """compiled types of Inports and of further (name, type, width)"""
        rows = [(k, t, len(lanes)) for k, (t, lanes) in found.items()] + list(more)
        return {key: label(t) for k, t, w in rows for key in names(k, w)}


def pin(f):
    require(f.kinds <= {"DataTypeConversion", "UnitDelay", *IO})
    todo = [n for n, b in f.blocks.items() if b["type"] == "DataTypeConversion" and b.get("OutDataTypeStr", BACK) == BACK]
    require(todo)
    blocks = deepcopy(f.blocks)
    for n in todo:
        k, steps, states = n, 0, []
        while f.blocks[k]["type"] != "Outport":
            (k, _), = f.uses[k]
            require(f.blocks[k]["type"] in ("UnitDelay", "Outport"))
            if f.blocks[k]["type"] == "UnitDelay":
                steps += 1
                states.append(f.blocks[k].get("InitialCondition", "0"))
        a = f.source(n)
        require(f.blocks[a]["type"] == "Inport")
        f.branch("typed by its Outport", "through %d Unit Delay" % steps if steps else "")
        f.branch("from", "floating point" if f.given(a) in FLOAT else "fixed point")
        f.axis("typed by its Outport, from", grade(f.given(a)))
        f.axis("typed by its Outport, to", grade(dtype(f.blocks[k].get("OutDataTypeStr", AUTO))))
        f.axis("typed by its Outport,", "vector" if len(f.keys[a]) > 1 else "scalar")
        f.axis("typed by its Outport,", f.blocks[n].get("RndMeth", "Floor"))
        goal = f.blocks[k].get("OutDataTypeStr", AUTO)
        require(dtype(goal)[1] <= 32)
        for text in states:     # one that the type does not hold exactly is in no recording
            code(text, dtype(goal))
        blocks[n]["OutDataTypeStr"] = goal
    return f.ask(blocks, f.q["design"]["lines"])


def counter(f):
    require(f.kinds == {"HDLCounter", *IO} and sum(b["type"] == "HDLCounter" for b in f.blocks.values()) == 1)
    if f.period == 1:
        return gated(f)
    p, = ({**COUNTER_DEFAULTS, **b} for b in f.blocks.values() if b["type"] == "HDLCounter")
    step = double_of(p["CountStep"])
    f.branch("counter at another period", p["CountDataType"], p["CountType"], "+".join(k for k, field in SHOWN if p[field] == "on"))
    f.branch("step", "1" if step == 1 else "above 1" if step > 1 else "below 1")
    f.branch("whole" if integer(p["CountFracLen"]) == 0 else "with a fraction")
    return f.twin()


SHOWN = (("reset", "CountResetPort"), ("load", "CountLoadPort"), ("enable", "CountEnbPort"), ("direction", "CountDirPort"), ("hit", "CountHitOutputPort"))


def gated(f):
    """Reset wins over enable; both act on the count of the next sample. At CountMax the count goes back to CountInit."""
    require(len(f.outports) == 1 and len(f.blocks) == len(f.inports)+2)
    n, = (k for k, b in f.blocks.items() if b["type"] == "HDLCounter")
    require(f.source(f.outports[0]) == n)
    b = f.fields(n, *COUNTER_DEFAULTS)
    p = {**COUNTER_DEFAULTS, **b}
    require(p["CountDataType"] == "Unsigned" and p["CountFromType"] == "Initial value"
            and integer(p["CountFracLen"]) == 0 and "CountFrom" not in b
            and all(p[k] == "off" for k in ("CountLoadPort", "CountDirPort", "CountHitOutputPort")))
    reset, enable = p["CountResetPort"] == "on", p["CountEnbPort"] == "on"
    size, found = f.ports([f.source(n, j) for j in range(1, len(f.wires[n])+1)])
    rows = [x[0] for t, x in found.values() if t == B and len(x) == 1]
    require(found.keys() == set(f.inports) and (reset or enable) and len(rows) == len(found) == len(f.wires[n]) == reset + enable)
    kind = p["CountType"]
    width, start, step, top = (integer(p[k]) for k in ("CountWordLen", "CountInit", "CountStep", "CountMax"))
    require(3 <= width <= 16 and 0 <= start < 1 << width and (step == 1 or kind == "Free running" and 1 <= step < 1 << width))
    require(kind == "Free running" or kind in ("Count limited", "Modulo") and start < top < 1 << width)
    off, on = rows[0] if reset else [0]*size, rows[-1] if enable else [1]*size
    ways = "+".join(["reset"]*reset + ["enable"]*enable)
    f.branch("counter", kind, ways)
    f.branch("step", "1" if step == 1 else "above 1, 8 bits" if width == 8 else "above 1, 3 bits" if width == 3 else "above 1, other words")
    v, seen, taken = start, [], set()
    for r, e in zip(off, on):
        seen.append(v)
        if r:
            taken.add("reset beside enable" if e else "reset while not enabled")
            v = start
        elif e:
            free, last = kind == "Free running", v + step >> width if kind == "Free running" else v == top
            taken.add(("wraps" if last else "counts") + (" free" if free else " at CountMax" if last else ""))
            v = (v+step) % (1 << width) if free else start if last else v+1
        else:
            taken.add("holds")
    f.way |= taken
    t = 0, width, 0
    return f.reply(f.told(found, (n, t, 1)), {f.outports[0]: (t, [seen])}, size)


def slope(f):
    require(f.period != 1 and f.kinds == {"DataTypeConversion", *IO} and len(f.blocks) == 3)
    b, = (b for b in f.blocks.values() if b["type"] == "DataTypeConversion")
    require(b.get("OutDataTypeStr", "").count(",") == 3)
    f.branch("slope at another period")
    f.axis("slope at another period, of", grade(f.given(f.inports[0])))
    f.axis("slope at another period,", b.get("RndMeth", "Floor"))
    return f.twin()


def modulo(f):
    role = {"UnitDelay": "d", "IncrementRealWorld": "add", "Switch": "next", "WrapToZero": "wrap"}
    at = {role[b["type"]]: n for n, b in f.blocks.items() if b["type"] in role}
    require(f.kinds == {*role, *IO} and len(f.blocks) == 6 and len(f.inports) == 1)
    d, add, nxt, wrap = (at[k] for k in ("d", "add", "next", "wrap"))
    require(f.source(d) == wrap and f.source(add) == d and f.source(nxt, 1) == add and f.source(nxt, 2) == f.inports[0]
            and f.source(nxt, 3) == d and f.source(wrap) == nxt and f.source(f.outports[0]) in (wrap, d))
    p = f.fields(nxt, "OutDataTypeStr", Criteria="u2 ~= 0", Threshold="0", InputSameDT="off", RndMeth="Floor",
                 SaturateOnIntegerOverflow="off")
    require(p.get("Criteria") == "u2 ~= 0")
    f.fields(add)
    t = dtype(p.get("OutDataTypeStr", RULE))
    require(t[1] <= 32 and 0 <= t[2] <= t[1]-t[0]-1)
    state = code(f.fields(d, "InitialCondition", InputProcessing=SAMPLE).get("InitialCondition", "0"), t)
    top = code(f.fields(wrap, "Threshold").get("Threshold", "255"), t)
    n, found = f.ports(f.inports)
    kind, (en,) = found[f.inports[0]]
    require(kind == B)
    lo, hi = rails(t)
    f.branch("event loop", grade(t))
    f.branch("threshold", "whole" if top % (1 << t[2]) == 0 else "with a fraction")
    f.branch("first state", "whole" if state % (1 << t[2]) == 0 else "with a fraction")
    for o in f.outports:
        f.branch("shows", f.blocks[f.source(o)]["type"])
    seen, over, taken = {d: [], wrap: []}, [], set()
    for k, hit in enumerate(en):
        seen[d].append(state)
        if state + (1 << t[2]) > hi:        # the increment runs at every sample, also where the Switch does not take it
            over.append(k)
        v = (state + (1 << t[2]) - lo) % (hi-lo+1) + lo if hit else state
        taken.add(("increment wraps" if state + (1 << t[2]) > hi else "increment") if hit else "holds")
        if v > top:
            taken.add("back to zero")
        state = 0 if v > top else v
        seen[wrap].append(state)
    f.way |= taken | ({"increment wraps unseen"} if over and "increment wraps" not in taken else set())
    whole = f.reply(f.told(found, *((k, t, 1) for k in (d, add, nxt, wrap))),
                    {o: (t, [seen[f.source(o)]]) for o in f.outports}, n)
    if over:
        whole["overflow"] = [dict(block=add, first_step=over[0], wraps=len(over))]
    return whole


def history(f):
    require(f.kinds == {"Delay", *IO} and len(f.outports) == 1 and len(f.blocks) == len(f.inports)+2)
    n, = (k for k, b in f.blocks.items() if b["type"] == "Delay")
    require(f.source(f.outports[0]) == n)
    p = f.fields(n, "DelayLength", "DelayLengthUpperLimit", "InitialCondition", "ShowEnablePort", "ExternalReset",
                 "PreventDirectFeedthrough", "DelayLengthSource", InitialConditionSource="Dialog", InputProcessing=SAMPLE,
                 DiagnosticForDelayLength="None", UseCircularBuffer="off", RemoveDelayLengthCheckInGeneratedCode="off")
    port = p.get("DelayLengthSource", "Dialog") == "Input port"
    enable, mode = p.get("ShowEnablePort", "off") == "on", p.get("ExternalReset", "None")
    size, found = f.ports([f.source(n, j) for j in range(1, len(f.wires[n])+1)], True)
    require(found.keys() == set(f.inports))
    (t, x), *controls = found.values()
    require(len(controls) == port + enable + (mode != "None") and all(len(c) == 1 for _, c in controls))
    # recorded controls: boolean and whole numbers of 1, 8, 16 and 32 bits
    require(t != B and all(kind == B or kind[1] in (1, 8, 16, 32) and kind[2] == 0 for kind, _ in controls))
    start = code(p.get("InitialCondition", "0"), t)
    if port:
        require(not enable and mode == "None")
        # length 0 shows the input itself, unless direct feedthrough is prevented
        low = {"off": 0, "on": 1}[p.get("PreventDirectFeedthrough", "off")]
        kind, (length,) = controls[0]
        require(kind == (0, 8, 0))
        limit = integer(p.get("DelayLengthUpperLimit", "100"))
        require(1 <= limit <= 16)
        f.branch("length from a port", "0 counts as 1" if low else "0 shows the input", "of", "floating point" if t in FLOAT else "fixed point")
        f.axis("Delay of", grade(t))
        f.axis("Delay,", "vector" if len(x) > 1 else "scalar")
        for way, hit in (("length 0", 0 in length), ("length above the limit", max(length) > limit), ("length within", any(0 < v <= limit for v in length))):
            if hit:
                f.branch(way)
        rows = []
        for u in x:
            past = [start]*limit + u
            rows.append([past[limit+i-min(max(v, low), limit)] for i, v in enumerate(length)])
    else:
        require(enable and p.get("PreventDirectFeedthrough", "off") == "off" and p.get("DelayLengthSource", "Dialog") == "Dialog")
        require(mode in ("None", "Rising", "Falling", "Either", "Level", "Level hold"))
        depth = integer(p.get("DelayLength", "2"))
        require(1 <= depth <= 16)
        en = controls[0][1][0]
        rst = controls[1][1][0] if mode != "None" else [0]*size
        f.branch("enable with reset", mode, "of", "floating point" if t in FLOAT else "fixed point")
        f.axis("Delay of", grade(t))
        f.axis("Delay,", "vector" if len(x) > 1 else "scalar")
        for port, (kind, (row,)) in zip(("enable", "reset"), controls):
            f.axis(port, "is", grade(kind), "of %d bits" % kind[1] if kind != B else "")
            if any(v < 0 for v in row):
                f.branch(port, "below zero")
        rows = []
        for u in x:
            queue, a, before, held, row, ran, taken = [start]*depth, 0, 0, 0.0 if t in FLOAT else 0, [], False, set()
            for v, e, r in zip(u, en, rst):
                hit = delay_hit(mode, r, a, before)
                taken.add("reset while not enabled" if hit and not e > 0 else "reset beside enable" if hit else "enabled" if e > 0 else "holds" if ran else "holds before the first enable")
                ran = ran or e > 0
                before, a = a, r
                if e > 0:
                    if hit:
                        queue = [start]*depth
                    held = queue.pop(0)
                    queue.append(v)
                row.append(held)
            f.way |= taken
            rows.append(row)
    return f.reply(f.told(found, (n, t, len(rows))), {f.outports[0]: (t, rows)}, size)


def compared(f):
    """Comparisons of a floating-point Inport with a constant become boolean Inports of the logic behind them."""
    floats = {n for n in f.inports if f.q["inputs"][f.keys[n][0]].get("type") in FLOAT}
    front, rest = {}, deepcopy(f.blocks)
    for n, b in f.blocks.items():
        zero = b["type"] == "CompareToZero"
        if (zero or b["type"] == "CompareToConstant") and f.source(n) in floats:
            a = f.source(n)
            f.fields(n, "relop", "OutDataTypeStr", *([] if zero else ["const"]), ZeroCross="off")
            to = b.get("OutDataTypeStr", B)
            require(to in (B, "uint8"))
            _, found = f.ports([a], True)
            t, rows = found[a]
            level, test = 0. if zero else code(b.get("const", "3.0"), t), fxreal.REL[b.get("relop", "<=")]
            f.axis("compare", t)
            f.axis("compare floating point", b.get("relop", "<="))
            f.axis("compare to", to)
            for z, _ in f.uses[n]:
                f.branch("compare", "with zero" if zero else "with a constant", "for", f.blocks[z]["type"], f.blocks[z].get("Operator", "AND") if f.blocks[z]["type"] == "LogicalOperator" else "")
            front[n] = B if to == B else (0, 8, 0), [[int(test(x, level)) for x in row] for row in rows]
            rest[n] = {"type": "Inport", "SampleTime": repr(f.period)}
    for n in floats:
        require(f.uses[n] and all(z in front for z, _ in f.uses[n]))
        del rest[n]
    require(all(t == B or f.blocks[z]["type"] == "Outport" for n, (t, _) in front.items() for z, _ in f.uses[n]))
    return front, rest, [x for x in f.q["design"]["lines"] if x["dst"] not in front]


def widths(f):
    """elements of every signal: an Inport has its own, any other block the widest of its inputs"""
    size = {n: len(k) for n, k in f.keys.items()}
    todo = [n for n in f.blocks if n not in size]
    require(all(f.wires[n] for n in todo))
    size.update(dict.fromkeys(todo, 1))
    for _ in todo:
        for n in todo:
            size[n] = max(size[a] for a, _ in f.wires[n].values())
    require(all(size[a] in (1, size[n]) for n in todo for a, _ in f.wires[n].values()))
    return size


def reduces(f, n):
    """One input without a mask makes one element of the whole vector (recorded: fxvector._one_input), NOT excepted."""
    b, k = f.blocks[n], f.blocks[n]["type"]
    return len(f.wires[n]) == 1 and (k == "LogicalOperator" and b.get("Operator", "AND") != "NOT"
                                     or k == "BitwiseOperator" and b.get("UseBitMask", "on") == "off" and b.get("logicop", "AND") != "NOT")


def lanes(f):
    require("CompareToZero" in f.kinds and f.kinds <= LANES and not any("[" in v for b in f.blocks.values() for v in b.values()))
    size = widths(f)
    # no lane alone holds what a reduction gives, and its result has another width
    for n in f.blocks:
        if size[n] > 1 and reduces(f, n):
            raise Broken("UNSUPPORTED", "design.blocks.%s" % n, "%s has one input and no mask: it makes one element of its whole vector. That is not "
                         "answered beside comparisons that are taken element by element" % n)
    width = max(size.values())
    f.axis("compare,", "vector" if width > 1 else "scalar")
    real = any(row.get("type") in FLOAT for row in f.q["inputs"].values())
    require(width > 1 or real)
    blocks, lines, front = f.blocks, f.q["design"]["lines"], {}
    if real:
        front, blocks, lines = compared(f)
        # a comparison that is shown as it is keeps its own type; only its boolean readers are asked for
        direct = {o for o in f.outports if f.source(o) in front}
        lines = [x for x in lines if x["dst"] not in direct]
        used = {x["src"] for x in lines}
        blocks = {n: b for n, b in blocks.items() if n not in direct and (n not in front or n in used)}
    compiled = {k: f.q["inputs"][k]["type"] for n in f.inports if n not in blocks for k in f.keys[n]}
    compiled.update({key: label(t) for n, (t, rows) in front.items() for key in names(n, len(rows))})
    shown = {o: front[f.source(o)] for o in f.outports if f.source(o) in front}
    compiled.update({key: label(t) for o, (t, rows) in shown.items() for key in names(o, len(rows))})
    # the comparisons hold the steps that are asked for; the Inports beside them are cut to the same
    steps = f.q.get("nsteps") if front else None
    given = {k: {w: v[:steps] if isinstance(v, list) else v for w, v in row.items()} for k, row in f.q["inputs"].items()}
    parts = []
    for i in range(width if blocks else 0):
        data = {n: given[k[i] if len(k) > 1 else k[0]] for n, k in f.keys.items()}
        data.update({n: dict(type=B, ints=row[i if len(row) > 1 else 0]) for n, (_, row) in front.items()})
        parts.append(f.ask(blocks, lines, {n: v for n, v in data.items() if n in blocks}))
    for n, b in blocks.items() if parts else ():
        if b["type"] not in IO:
            ins = [a for a, _ in f.wires[n].values()]
            f.branch(b["type"], b.get("Operator", "AND") if b["type"] == "LogicalOperator" else b.get("logicop", "AND") if b["type"] == "BitwiseOperator" else "",
                     "of", " and ".join(sorted({grade(parts[0]["compiled_types"][a]) for a in ins})), "%d inputs" % len(ins) if len(ins) > 1 else "",
                     "" if {size[a] for a in ins} | {size[n]} == {width} else "with a scalar beside a vector")
            if "relop" in b:
                f.axis("compare fixed point", b["relop"])
    for n, k in f.keys.items():
        f.branch("" if len(k) == width else "a scalar Inport beside a vector")
    f.way.discard("")
    taken = {}
    for i, part in enumerate(parts):
        for n in blocks:
            if i < size[n]:
                key = names(n, size[n])[i]
                compiled[key] = part["compiled_types"][n]
                if n in part["outputs"]:
                    taken[key] = part["outputs"][n]
    count = {len(row) for _, rows in front.values() for row in rows} | {len(r.get("ints", r.get("bool", ()))) for r in taken.values()}
    require(len(count) == 1)
    whole = f.reply(compiled, shown, count.pop())
    whole["outputs"] = {k: {**whole["outputs"], **taken}[k] for o in f.outports for k in names(o, size[o])}
    for i, part in enumerate(parts):
        f.carry(whole, part, {n for n in blocks if i < size[n] and n not in front}, lambda n: names(n, size[n])[i])
    return whole


def exact(t, to):
    """fixed point that enters floating point by one rounding of its exact value; more than 53 bits into single are rounded once or twice, by the host"""
    require(t == B or t[1] <= 64 and (to == D or t[1]-t[0] <= 53) and t[2] in FRACTIONS)


def stage(f):
    """Conversion to double or single, or a Switch or Product of a fixed-point signal and a double constant, right before the Outports."""
    require(f.kinds <= PLAIN)
    last = {}
    for n in dict.fromkeys(f.source(o) for o in f.outports):
        b = f.blocks[n]
        if b["type"] == "DataTypeConversion" and b.get("OutDataTypeStr") in FLOAT:
            f.fields(n, "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", ConvertRealWorld=RWV)
        elif b["type"] == "Switch" and b.get("OutDataTypeStr", RULE) == RULE:
            f.fields(n, "RndMeth", "SaturateOnIntegerOverflow", OutDataTypeStr=RULE, Criteria="u2 ~= 0", Threshold="0", InputSameDT="off")
            require(b.get("Criteria") == "u2 ~= 0" and len(f.wires[n]) == 3)
        elif b["type"] == "Product" and b.get("OutDataTypeStr", RULE) == RULE:
            f.fields(n, "RndMeth", "SaturateOnIntegerOverflow", "Inputs", OutDataTypeStr=RULE, InputSameDT="off",
                     Multiplication="Element-wise(.*)")
            require(b.get("Inputs", "**") in ("**", "2") and len(f.wires[n]) == 2)
        else:
            continue
        require(all(f.blocks[z]["type"] == "Outport" for z, _ in f.uses[n]))
        last[n] = b["type"]
    require(last)
    values, taps = {}, []
    for n, k in last.items():
        real = 0
        for j in range(1, len(f.wires[n])+1):
            a = f.source(n, j)
            b = f.blocks[a]
            if b["type"] == "Constant" and k != "DataTypeConversion":
                f.fields(a, "Value", OutDataTypeStr=b.get("OutDataTypeStr") if b.get("OutDataTypeStr") in (D, VALUE) else None)
                values[a] = D, [[double_of(b.get("Value", "1"))]]
                real += 1
            else:
                taps.append(a)
        require(k == "DataTypeConversion" or real == 1)
    taps = list(dict.fromkeys(taps + [f.source(o) for o in f.outports if f.source(o) not in last]))
    require(not any(f.blocks[a]["type"] == "Constant" for a in taps))
    ids = [a for a in taps if f.blocks[a]["type"] == "Inport"]
    size, found = f.ports(ids) if ids else (None, {})
    values.update(found)
    part = None
    compiled = f.told({**found, **{k: v for k, v in values.items() if v[0] == D}})
    inner = [a for a in taps if a not in ids]
    if inner:
        keep, todo = set(), list(inner)
        while todo:
            a = todo.pop()
            if a not in keep:
                keep.add(a)
                todo += [s for s, _ in f.wires[a].values()]
        blocks = {k: f.blocks[k] for k in keep}
        # a type that comes from the block behind would no longer see the block that is taken away
        require(not any("back propagation" in v for b in blocks.values() for v in b.values()))
        require(all("OutDataTypeStr" in b for b in blocks.values() if b["type"] == "DataTypeConversion"))
        lines = [x for x in f.q["design"]["lines"] if x["dst"] in keep]
        # Outports by names the user has not taken; nothing below goes by the look of a name
        ports = dict(zip(inner, (k for k in map("everyday%d".__mod__, counting(1)) if k not in f.blocks)))
        for a, port in ports.items():
            blocks[port] = {"type": "Outport"}
            lines.append(dict(src=a, sport=1, dst=port, dport=1))
        used = [k for n in f.inports if n in keep for k in f.keys[n]]
        part = f.ask(blocks, lines, {k: f.q["inputs"][k] for k in used})
        compiled.update({k: t for k, t in part["compiled_types"].items() if k.partition("[")[0] in keep})
        for a, port in ports.items():
            rows = [part["outputs"][k] for k in part["outputs"] if k.partition("[")[0] == port]
            kind = rows[0]["type"]
            require(rows and all(r["type"] == kind for r in rows) and kind not in FLOAT)
            values[a] = B if kind == B else dtype(kind), [r["bool" if kind == B else "ints"] for r in rows]
            require(size in (None, len(rows[0].get("ints", rows[0].get("bool")))))
            size = len(values[a][1][0])
    # every block is accounted for: one that leads nowhere would be left out without a word
    require(set(f.blocks) - set(f.outports) == {k.partition("[")[0] for k in compiled} | set(last))
    rows = {}
    for n, k in last.items():
        b = f.blocks[n]
        ins = [values[f.source(n, j)] for j in range(1, len(f.wires[n])+1)]
        to = b["OutDataTypeStr"] if k == "DataTypeConversion" else D
        width = max(len(x) for _, x in ins)
        require(all(len(x) in (1, width) for _, x in ins))

        def cast(port, i, tick):
            t, x = port
            x = x[i if len(x) > 1 else 0]
            if t == D:
                return x[0]
            exact(t, to)
            return floating(Fraction(x[tick]) if t == B else Fraction(x[tick]) * Fraction(2)**-t[2], to)

        if k == "Switch":
            require(ins[1][0] == B and B not in (ins[0][0], ins[2][0]))
        if k == "Product":
            require(B not in (ins[0][0], ins[1][0]))
        at = [j for j in range(len(ins)) if ins[j][0] != D and (k, j) != ("Switch", 1)]
        for j in at:
            t = ins[j][0]
            exact(t, to)        # also where no sample comes to be read
            f.branch("last", k, "" if k == "DataTypeConversion" else "with the constant " + ("first" if ins[0][0] == D else "last"), "to", to, "of", "boolean" if t == B else "fixed point")
            f.axis("last", k, "of", grade(t))
            f.axis("last", k + ",", "vector" if width > 1 else "scalar")
            f.branch("rounds" if t != B and t[1]-t[0] > (53 if to == D else 24) else "exact")
            f.branch("behind", "a block" if f.source(n, j+1) in inner else "an Inport")
            if k == "Switch" and width > 1:
                f.branch("one control" if len(ins[1][1]) == 1 else "a control for each element", "of one value" if len(ins[j][1]) == 1 else "")
        table = []
        for i in range(width):
            row = []
            for tick in range(size):
                if k == "Switch":
                    c = ins[1][1]
                    hit = c[i if len(c) > 1 else 0][tick]
                    f.branch("takes the", "first" if hit else "last")
                    row.append(cast(ins[0 if hit else 2], i, tick))
                elif k == "Product":
                    row.append(cast(ins[0], i, tick) * cast(ins[1], i, tick))
                else:
                    row.append(cast(ins[0], i, tick))
            table.append(row)
        values[n] = to, table
        compiled.update({key: to for key in names(n, width)})
    whole = f.reply(compiled, {o: values[f.source(o)] for o in f.outports}, size)
    if part:
        whole["compiled_port_types"] = part.get("compiled_port_types") or {}
        f.carry(whole, part, set(f.blocks), added=set(ports.values()))
    return whole


RULES = (pin, counter, slope, modulo, history, lanes, stage)


def builtin(q, original, read, limit, options):
    """The original has no output type 'uint8' on a RelationalOperator; the way out is named only when it is answered."""
    d = deepcopy(q)
    rows = [n for n, b in d["design"]["blocks"].items()
            if isinstance(b, dict) and b.get("type") == "RelationalOperator" and b.get("OutDataTypeStr") == "uint8"]
    if not rows or original.where != "design.blocks.%s.OutDataTypeStr" % rows[0]:
        return original
    for n in rows:
        d["design"]["blocks"][n]["OutDataTypeStr"] = "fixdt(0,8,0)"
    import fxregion_api
    import fxroutes
    try:
        try:
            fxregion_api.established(deepcopy(d), None)
        except G.GraphError as first:
            fxroutes.resolve(d, first, read, limit, options)
    except G.GraphError:
        return original
    return G.GraphError("PORT_TYPE_INVALID", original.where, "a RelationalOperator does not take 'uint8' as its output type "
                        "(Simulink SimulinkBlock:Foundation:UdtInvBuiltin); write fixdt(0,8,0)")


def answer(q, read, limit, options, only=None):
    try:
        f = Frame(q, read, limit, options)
    except Broken:
        raise
    except (ValueError, LookupError, TypeError, ArithmeticError, AttributeError, G.GraphError):
        return None
    for rule in RULES if only is None else (only,):
        try:
            f.way = set()
            reply = rule(f)
            for o in f.outports:
                if f.source(o) in f.inports:
                    f.branch("an Inport is shown")
            if len(f.outports) > 1:
                f.branch("several Outports")
            f.recorded()
            return f.settled(reply, rule)
        except Broken:
            raise
        except (ValueError, LookupError, TypeError, ArithmeticError, AttributeError, G.GraphError):
            continue
    return None


def once(reply, more):
    """more, what the command line says beside this answer, without a second word on what the rules have said: wraps that were counted stand in
    place of "not counted", and a warning is given once. Settings left out are told by the command line, for the whole design."""
    said = more.get("warnings") or []
    own = [w for w in reply.pop("warnings", None) or [] if w["code"] != "LEFT_OUT" and w not in said]
    if own:
        reply["warnings"] = own
    return {k: v for k, v in more.items() if k != "overflow" or not reply.get("overflow")}


def last(q, original, refused, read, limit, options):
    """The answer of these rules behind every other reading, or the refusal that stands. fxroutes._resolve ends here."""
    import fxrequest
    import fxroutes
    import parameter_door
    d = q.get("design") if isinstance(q, dict) else None
    if (not isinstance(d, dict) or set(d) != {"blocks", "lines"} or not isinstance(d["blocks"], dict)
            or not 1 <= len(d["blocks"]) <= G.MAX_BLOCKS or not isinstance(d["lines"], list)
            or q.get("engine", "auto") not in ("auto", "python")
            or original.where in ("outputs", "detail", "diagnostics", "cost", "engine", "hw")):
        raise refused
    for err in (original, refused):
        if (isinstance(err, fxroutes.HalfStepRefusal) or getattr(err, "open_point", False) or getattr(err, "thin_cell", False)
                or err.code in ("UNSUPPORTED_WIDTH", "LIMIT_EXCEEDED", "BAD_JSON", "SIMULINK_ERROR")
                or getattr(err, "more", {}).get("error_id") or getattr(err, "more", {}).get("native_ids")
                or fxroutes.SIMULINK_STOPS.search(str(err)) or fxroutes.OPEN_IN_THE_RECORDINGS.search(str(err))):
            raise refused
    only = None
    try:
        fxrequest.plain_digits(q)
        parameter_door.check_request(q)
    except G.GraphError as error:
        if error.code != "UNSUPPORTED" or not error.where.endswith(".CountSampTime"):
            raise refused
        only = counter
    if only or all(due(err) for err in (original, refused)):
        result = answer(q, read, limit, options, only)
        if result is not None:
            result["_region"] = "hf3"
            return result
    if refused.where.endswith(".OutDataTypeStr"):
        refused = builtin(q, refused, read, limit, options)
    raise refused
