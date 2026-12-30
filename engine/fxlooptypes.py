"""Types of feedback loops in which no block has a written output type.

Reached only by the refusal "this loop has no written type". The rule was found on recorded fixed-point loops and then recorded on 450 loops in double,
single, fixed point and mixtures: types run forward; where a loop holds them up, the block with the largest share of typed inputs hands the type of
its typed input stored in the most bytes to its other inputs, and types run forward again. "Same as first input" is typed as soon as its first input is.
At the end every block must give the type it was assumed to have.

This module holds no arithmetic. The types it finds are written into a copy of the design, the copy goes the normal way, and the answer goes out only
if the compiled type of every signal is the one found here."""
from fxcopy import request as deepcopy
from fractions import Fraction
import json
import os
import re

import fxgraph_lib as G

D, S, B = "double", "single", "boolean"
RULE = "Inherit: Inherit via internal rule"
BACK = "Inherit: Inherit via back propagation"
FIRST = "Inherit: Same as first input"
SAME = "Inherit: Same as input"
VALUE = "Inherit: Inherit from 'Constant value'"
AUTO = "Inherit: auto"
DELAYS = ("UnitDelay", "Delay")
FULL = (RULE, FIRST, BACK)
# the block types of the recorded draw: library rule, and the rules a request may name. A written type is always possible, except where noted in _rule
KINDS = {"Sum": (RULE, FULL), "Switch": (RULE, FULL), "MinMax": (RULE, FULL), "Product": (RULE, FULL), "Gain": (RULE, (RULE, BACK, SAME)),
         "DataTypeConversion": (BACK, (BACK,)), "Constant": (VALUE, (VALUE,)), "Abs": (SAME, (SAME,)), "Saturation": (SAME, (SAME,)),
         "CompareToConstant": (B, ()), "RelationalOperator": (B, ()), "LogicalOperator": (B, ()), "Inport": (AUTO, (AUTO,)),
         "Outport": (AUTO, (AUTO,)), "UnitDelay": ("", ()), "Delay": ("", ())}
WRITES = ("Sum", "Gain", "Product", "MinMax", "Switch", "DataTypeConversion")
ARITHMETIC = ("Sum", "Gain", "Product", "MinMax", "Abs")
INTS = {"%sint%d" % (u, w): (int(not u), w, 0) for u in ("", "u") for w in (8, 16, 32)}
UNTYPED = "this loop has no written type"
# the pair of causes the original names first, recorded for a block on its internal rule
PAIR = ("Simulink:DataType:InvDisagreeInternalRuleDType", "Simulink:DataType:PropForwardDataTypeError")


class Outside(Exception):
    """not in the recorded region: the first refusal stands"""


class EvidenceHold(Outside):
    """A measured disagreement or a transfer with insufficient evidence."""


def supported(ok, why):
    if not ok:
        raise EvidenceHold(why)


class UnresolvedTie(Outside):
    """No measured choice and no single outcome for the competing starts."""


class Branch(Exception):
    """A tie to be checked from every possible start."""


class Contradiction(Exception):
    """the original stops at this block"""
    def __init__(self, block, internal, recorded=False):
        Exception.__init__(self, block)
        self.block, self.internal, self.recorded = block, internal, internal and recorded


def need(ok, why=""):
    if not ok:
        raise Outside(why)


def parse(t):
    """'double', 'single', 'boolean', (s, w, f), or None for a rule and for a type this module does not read"""
    t = str(t).strip()
    if t in (D, S, B):
        return t
    if t in INTS:
        return INTS[t]
    m = re.fullmatch(r"fixdt\(([01]),(\d+),(-?\d+)\)", t.replace(" ", ""))
    return tuple(map(int, m.groups())) if m else None


def text(t):
    return t if isinstance(t, str) else "fixdt(%d,%d,%d)" % t


def stored(t):
    """bytes a value of the type takes"""
    if isinstance(t, str):
        return {D: 8, S: 4, B: 1}[t]
    return next((b for b in (1, 2, 4, 8) if t[1] <= 8 * b), 8 * -(-t[1] // 64))


def floats_first(t):
    """another order that explains the older recordings as well: used only to see whether the choice matters"""
    return {D: 1 << 20, S: 1 << 19}.get(t) or stored(t)


class Net:
    """the design as the rule sees it, checked against the region"""
    def __init__(self, req):
        design, inputs = req["design"], req.get("inputs")
        need(isinstance(design, dict) and set(design) == {"blocks", "lines"} and isinstance(inputs, dict), "design fields")
        self.b = design["blocks"]
        need(all(isinstance(v, dict) and isinstance(v.get("type"), str) for v in self.b.values()), "blocks")
        self.src, self.use = {n: {} for n in self.b}, {n: [] for n in self.b}
        for x in design["lines"]:
            a, z, i, j = x["src"], x["dst"], str(x.get("sport", 1)), str(x.get("dport", 1))
            need(a in self.b and z in self.b and i.isdigit() and j.isdigit() and int(j) not in self.src[z], "lines")
            self.src[z][int(j)] = a
            self.use[a].append((z, int(j), int(i)))
        self.hw, self._rings = req.get("hw"), {}
        self.loop = self._loops()
        need(self.loop, "no loop")
        self.known = {n: b["type"] in KINDS for n, b in self.b.items()}
        for n in self.loop:
            need(all(self.known[m] for m in [n, *self.src[n].values(), *(u for u, _, _ in self.use[n])]), "a block of another kind at the loop")
        self.given = {}
        for n, v in inputs.items():
            if n not in self.b:
                continue   # one lane of a vector: that Inport stays without a type
            t = v.get("type", v)
            self.given[n] = tuple(t[k] for k in ("s", "wl", "fl")) if isinstance(t, dict) else parse(t)
            need(self.given[n] is not None, "an input type")
        for n in self.b:
            if self.known[n]:
                self._settings(n)
        times = {str(b["SampleTime"]).strip() for b in self.b.values() if "SampleTime" in b and b["type"] != "Constant"} - {"-1"}
        need(len(times) <= 1, "one sample time")
        fed = self._after({n for n, b in self.b.items() if b["type"] == "Inport"})
        for n in self.loop:   # its clock comes in from an Inport, or back from a block behind it that has one
            need(n in fed or self._after({n}) & fed or times and any(self.b[m].get("SampleTime", "-1") != "-1" for m in self.ring(n)), "a loop without a clock")

    def _after(self, start):
        """the blocks a signal of these reaches"""
        seen, todo = set(), list(start)
        while todo:
            for u, _, _ in self.use[todo.pop()]:
                if u not in seen:
                    seen.add(u)
                    todo.append(u)
        return seen

    def _loops(self):
        """the blocks on a circle"""
        return {n for n in self.b if n in self._after({n})}

    def ring(self, n):
        """the blocks on a circle with block n"""
        if n not in self._rings:
            group = {m for m in self._after({n}) if n in self._after({m})}
            self._rings.update(dict.fromkeys(group, group))
        return self._rings[n]

    def _settings(self, n):
        b, k = self.b[n], self.b[n]["type"]
        r = self.rule(n)
        if k not in DELAYS:
            need(parse(r) is not None or r in KINDS[k][1], "an output rule that is not recorded in a loop")
        if KINDS[k][0] == B:
            need(r == B, "a comparison that does not give a boolean")
        if k == "Delay":
            need(set(self.src[n]) <= {1, 2} and (2 not in self.src[n] or b.get("InitialConditionSource") == "Input port"), "ports of a Delay")
            need(str(b.get("DelayLengthSource", "Dialog")) == "Dialog" and str(b.get("ShowEnablePort", "off")) == "off" and
                 str(b.get("ExternalReset", "None")).lower() == "none", "ports of a Delay")
        need(all(i == 1 for _, _, i in self.use[n]), "output ports")
        need(k == "Inport" or bool(self.src[n]) == (k != "Constant"), "inputs")
        if k in DELAYS or k in ("Gain", "Abs", "Saturation", "DataTypeConversion", "Outport", "CompareToConstant"):
            need(1 in self.src[n] and (k == "Delay" or len(self.src[n]) == 1), "inputs")
        if k == "Switch":
            need(set(self.src[n]) == {1, 2, 3}, "inputs")
        if k == "Constant":
            need(re.fullmatch(r"\s*(?:true|false|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*", str(b.get("Value", "1"))), "a scalar number")

    def rule(self, n):
        return str(self.b[n].get("OutDataTypeStr", KINDS[self.b[n]["type"]][0])).strip()

    def data(self, n):
        """the ports whose type can be handed on"""
        k = self.b[n]["type"]
        return [p for p in ((1, 3) if k == "Switch" else (1,) if k == "Delay" else sorted(self.src[n])) if p in self.src[n]]

    def own(self, n):
        """the type a block has whatever comes in"""
        if not self.known[n]:
            return None
        k, r = self.b[n]["type"], self.rule(n)
        if k == "Inport":
            need(n in self.given or parse(r) is None, "an Inport without samples")
            return self.given.get(n)
        if k in DELAYS or k == "Outport":
            return None
        if r == VALUE:
            return B if str(self.b[n].get("Value", "1")).strip() in ("true", "false") else D
        return parse(r)


_answers = {}


def internal_rule(net, n, ts):
    """the type the block's internal rule gives in fixed point: asked of this engine with a design of that one block"""
    b = {k: v for k, v in net.b[n].items() if k in ("type", "Inputs", "Gain", "ParamDataTypeStr", "Function", "AccumDataTypeStr", "RndMeth",
                                                    "SaturateOnIntegerOverflow")}
    key = repr((sorted(b.items()), ts, sorted((net.hw or {}).items())))
    if key not in _answers:
        import fxregion_api
        import parameter_door
        kind = b["type"]
        blocks, lines, inputs = {"b": dict(b, OutDataTypeStr=RULE), "y": {"type": "Outport"}}, [{"src": "b", "dst": "y"}], {}
        ports = list(zip((1, 3) if kind == "Switch" else range(1, len(ts) + 1), ts))
        if kind == "Switch":
            blocks["b"]["Criteria"] = "u2 ~= 0"
            ports.append((2, B))
        for p, t in ports:
            blocks["i%d" % p] = {"type": "Inport", "SampleTime": "1"}
            lines.append({"src": "i%d" % p, "dst": "b", "dport": p})
            inputs["i%d" % p] = {"type": B, "ints": [0]} if t == B else {"s": t[0], "wl": t[1], "fl": t[2], "ints": [0]}
        q = {"design": {"blocks": blocks, "lines": lines}, "inputs": inputs}
        if net.hw:
            q["hw"] = {k: v for k, v in net.hw.items() if k in ("ProdHWDeviceType", "ProdLongLongMode")}
        try:
            with parameter_door.own_design():
                got = parse(fxregion_api.handle(q)["compiled_types"]["b"])
        except G.GraphError:
            got = None
        if len(_answers) >= 4096:
            _answers.clear()
        _answers[key] = got
    need(_answers[key] is not None, "an internal rule this engine does not have")
    return _answers[key]


class Types:
    """One run. Choices are supplied only to check agreement over all possible starts."""
    def __init__(self, net, size=stored, choices=()):
        self.net, self.size, self.choices = net, size, iter(choices)
        self.t, self.start, self.exits, self.handed, self.tied, self.alone = {}, None, {}, set(), False, None
        self.outside = self.free = False
        self.meets = None   # who waits for the loop when nothing moves any more: kind, waiting ports, number of inputs, in the loop or outside
        for n in net.b:
            t = net.own(n)
            if t is not None:
                self.t[n] = t
        self.first = dict(self.t)
        for n in sorted(net.loop):
            self._typed_exit(n)
        self.forward()
        self.settle()
        self.check()
        # recorded: back propagation into an open path gives double, whatever the loop carries
        need(all(net.rule(n) != BACK or n in self.handed or n in self.exits for n in net.loop) or set(self.t.values()) <= {D, B},
             "back propagation that nothing in the loop answers")

    def _typed_exit(self, n):
        """an Outport with a written type, reached at once or through delays, types the block that drives it"""
        net = self.net
        if n in self.t or net.b[n]["type"] in DELAYS or net.rule(n) not in (RULE, BACK):
            return
        seen, todo = {n}, [n]
        while todo:
            for u, p, _ in sorted(net.use[todo.pop()]):
                if net.b[u]["type"] == "Outport" and parse(net.rule(u)):
                    self.t[n] = self.exits[n] = parse(net.rule(u))
                    return
                if net.b[u]["type"] in DELAYS and p == 1 and u not in seen:
                    seen.add(u)
                    todo.append(u)

    def local(self, n, ts):
        """the type of block n from those of its data inputs"""
        net, k, r = self.net, self.net.b[n]["type"], self.net.rule(n)
        if k in DELAYS or k == "Outport" or r in (SAME, FIRST):
            return ts[0]
        if r == BACK and self.start is not None:
            return self.start
        if k == "DataTypeConversion":
            return ts[0]
        if D in ts or S in ts:
            return D if D in ts else S
        if k == "Switch" and len(set(ts)) == 1:
            return ts[0]
        return internal_rule(net, n, ts)

    def forward(self):
        net, moved = self.net, True
        while moved:
            moved = False
            for n in net.b:
                if n in self.t or not net.known[n] or not net.src[n]:
                    continue
                ts = [self.t.get(net.src[n][p]) for p in net.data(n)]
                if None not in ts:
                    self.t[n] = self.local(n, ts)
                    moved = True
                elif ts[0] is not None and net.rule(n) == FIRST:
                    self.t[n] = ts[0]
                    moved = True

    def missing(self):
        return [n for n in sorted(self.net.b) if self.net.known[n] and n not in self.t]

    def starters(self):
        """Typed fraction, loop membership, block, offered type and open ports."""
        net, out = self.net, []
        for n in sorted(net.b):
            k = net.b[n]["type"]
            if not net.known[n] or k in DELAYS or k == "Outport" or not net.src[n]:
                continue
            open_ = [p for p in net.data(n) if net.src[n][p] not in self.t]
            typed = [m for m in net.src[n].values() if m in self.t]
            if not open_ or not typed:
                continue
            ts = [self.t[net.src[n][p]] for p in net.data(n) if net.src[n][p] in self.t] or [D]   # only the control of a Switch: double
            out.append((Fraction(len(typed), len(net.src[n])), n in net.loop, n, max(ts, key=self.size), open_))
        return out

    def measured_start(self, found):
        """CR1 C order, 25 pairs. Walk from the tapped signal in the direction
        of flow. The next arithmetic block, skipping the delay, starts the ring.
        This observation is confined to two binary Sum/MinMax blocks, two
        external Inports, one UnitDelay and one direct output tap.
        """
        net = self.net
        if len(found) != 2 or len(net.loop) != 3 or not all(x[1] for x in found):
            return None
        delays = [n for n in net.loop if net.b[n]["type"] == "UnitDelay"]
        if len(delays) != 1:
            return None
        delay = delays[0]
        second = net.src[delay][1]
        if second == delay or net.rule(second) != FIRST:
            return None
        first = net.src[second].get(1)
        if first not in net.loop - {second, delay} or net.rule(first) not in (FIRST, RULE):
            return None
        by_block = {x[2]: x for x in found}
        if set(by_block) != {first, second}:
            return None
        sources = set()
        for n, prior in ((first, delay), (second, first)):
            if net.b[n]["type"] not in ("Sum", "MinMax") or set(net.src[n]) != {1, 2}:
                return None
            p, = by_block[n][4]
            if net.src[n][p] != prior:
                return None
            src = net.src[n][3-p]
            if net.b[src]["type"] != "Inport":
                return None
            sources.add(src)
        if len(sources) != 2:
            return None
        ts = {x[3] for x in found}
        if ts != {D, S} and not all(isinstance(t, tuple) and t[1] <= 32 for t in ts):
            return None
        taps = [n for n in net.loop for u, _, _ in net.use[n] if net.b[u]["type"] == "Outport"]
        if len(taps) == 1:
            # FX102 h032/h035 contradict the walk for a direct tap on the
            # second of two first-input Sums. FB1 f363 has a second delayed
            # branch there and records the opposite type. Without that
            # branch require agreement of both starts, even in a sparse call.
            if (taps[0] == second and ts == {D, S} and net.rule(first) == FIRST
                    and all(net.b[n]["type"] == "Sum" for n in (first, second))
                    and not any(u != delay and net.b[u]["type"] in DELAYS and port == 1
                                for u, port, _ in net.use[second])):
                return None
            return by_block[second if taps[0] == first else first]

    def settle(self):
        net = self.net
        for _ in range(3 * len(net.b)):
            left = self.missing()
            if not left:
                return
            if self.meets is None:
                self.meets = {"meets|%s|%s of %d|%s" % (b["type"], "+".join(map(str, w)), len(net.src[n]), "in" if n in net.loop else "out")
                              for n, b in net.b.items() if net.known[n] and len(net.src[n]) > 1
                              for w in [[p for p, m in sorted(net.src[n].items()) if m not in self.t]] if w and len(w) < len(net.src[n])}
            # Recorded (RING23): a Switch that has both data inputs and waits for its control only makes the loop double, not the type found here.
            supported(not any(b["type"] == "Switch" and net.src[n].get(2) in left and all(net.src[n].get(p) in self.t for p in (1, 3))
                         for n, b in net.b.items()), "a Switch that waits for its control only")
            found = self.starters()
            if not found:
                d = next((n for n in left if net.b[n]["type"] in DELAYS), None)
                need(d is not None, "no delay to start at")
                self.t[d] = self.start = D
                self.free = True
                self.forward()
                continue
            if self.alone is None:
                self.alone = len(found) == 1 and found[0][1]
            top = max(x[:2] for x in found)
            found = [x for x in found if x[:2] == top]
            self.tied = self.tied or len({x[3] for x in found}) > 1
            pick = found[0] if len(found) == 1 else self.measured_start(found)
            if pick is None:
                choice = next(self.choices, None)
                if choice is None:
                    raise Branch(len(found))
                pick = found[choice]
            # RING23/0 and FB3/01 failed with port 3 alone. Two joint starts have
            # independent evidence. Keep the hold for other later-port transfers.
            if net.b[pick[2]]["type"] == "Product" and max(pick[4]) >= 3:
                joint = tuple(sorted(pick[4])), pick[2] in net.loop
                supported(len(net.src[pick[2]]) == 3 and joint in (((1, 3), False), ((2, 3), True)),
                          "unverified Product transfer involving the third input")
            self.start = pick[3]
            self.outside = self.outside or not pick[1]
            for p in pick[4]:
                self.backward(net.src[pick[2]][p], self.start)
            self.forward()
        need(not self.missing(), "a signal without a type")

    def backward(self, n, t):
        """the given type goes on through blocks that keep the type of their one data input"""
        net = self.net
        while n not in self.t:
            need(net.known[n], "a block of another kind before the loop")
            self.t[n] = t
            self.handed.add(n)
            ports = net.data(n)
            if len(ports) != 1 or net.b[n]["type"] not in DELAYS and net.rule(n) not in (SAME, FIRST):
                return
            n = net.src[n][ports[0]]

    def stop(self, n):
        net = self.net
        while net.b[n]["type"] in DELAYS:
            n = net.src[n][1]
        # The two identifiers are recorded without exception where every type is fixed point and one block alone can start its loop. Beside a floating
        # type the original often runs; with a reader outside, a typed Outport or a Product in the loop it names other causes
        plain = self.alone and not self.exits and not any(net.b[m]["type"] == "Product" for m in net.loop) and not {D, S} & set(self.first.values())
        raise Contradiction(n, net.rule(n) == RULE, bool(plain))

    def check(self):
        """every block gives the type it was assumed to have"""
        net = self.net
        for n in sorted(net.b):
            if not net.known[n] or n in self.first or n in self.exits or not net.src[n]:
                continue
            if self.t[n] == B and net.b[n]["type"] in ARITHMETIC:
                self.stop(n)
            if self.local(n, [self.t[net.src[n][p]] for p in net.data(n)]) != self.t[n]:
                self.stop(n)
        for n, t in self.exits.items():
            if net.rule(n) == RULE and self.local(n, [self.t[net.src[n][p]] for p in net.data(n)]) != t:
                raise Contradiction(n, True)
        for n in sorted(net.b):
            b = net.b[n]
            if not net.known[n]:
                continue
            if b["type"] == "Outport" and parse(net.rule(n)) not in (None, self.t[n]):
                m = net.src[n][1]
                seen = set()
                while net.b[m]["type"] in DELAYS:
                    need(m not in seen, "delay-only cycle")
                    seen.add(m)
                    m = net.src[m][1]
                raise Contradiction(m, net.rule(m) == RULE)
            if b["type"] == "Delay" and 2 in net.src[n] and self.t[net.src[n][2]] != self.t[n]:
                raise Contradiction(n, False)
            if str(b.get("InputSameDT", "off")) == "on" and len({self.t[net.src[n][p]] for p in net.data(n)}) > 1:
                raise Contradiction(n, False)


def outcome(net, size=stored):
    """For unmeasured ties require agreement, including recorded stops.
    Bound the entire search, so no partial set of choices can decide a type.
    """
    pending, answer, signature = [()], None, None
    for _ in range(32):
        if not pending:
            return answer
        choices = pending.pop()
        try:
            run = Types(net, size, choices)
            result, key = (run, None), (run.t, cells(run) if choices else None)
        except Branch as branch:
            count, = branch.args
            if len(pending) + count > 32:
                break
            pending.extend(choices + (i,) for i in range(count))
            continue
        except Contradiction as e:
            result, key = (None, e), (e.block, e.internal, e.recorded)
        except EvidenceHold:
            raise
        except Outside as e:
            if choices:
                raise UnresolvedTie("unsupported start") from e
            raise
        if answer is not None and key != signature:
            raise UnresolvedTie("competing starts disagree")
        answer, signature = result, key
    if pending:
        raise UnresolvedTie("too many competing starts")
    return answer


def group(t):
    """double, single, integer or fixed"""
    return t if isinstance(t, str) else "fixed" if t[2] or t[1] not in (8, 16, 32, 64) else "integer"


def cells(run):
    """what a design asks of the recordings. A mechanism: loop block, delays of its loop, class of the typed signals that enter the loop; and every
    way of typing other than the plain one, with that class. An axis: a value that was recorded with some mechanism and may stand with any other.
    No axis, because the rule does not see them: the period (five were recorded without a difference, and the path that answers has its own list), and
    the kind of block a typed signal comes from, unless a block before the loop takes its type from behind"""
    net, t, out = run.net, run.t, set()
    before = lambda a: [m for m in net.b if (m == a or a in net._after({m})) and not (a in net.loop and m in net.ring(a)) and net.known[m]]
    way = [x for x, ok in (
        ("typed Outport", run.exits), ("equal starts of different types", run.tied), ("started outside", run.outside),
        ("no typed input", run.free), ("initial condition port", any(net.b[n]["type"] == "Delay" and 2 in net.src[n] for n in net.loop)),
        ("InputSameDT on", any(net.b[n].get("InputSameDT") == "on" for n in net.loop))) if ok]
    for n in net.loop:
        k, ring = net.b[n]["type"], net.ring(n)
        need(len(ring) <= LARGEST, "a loop of more blocks than were recorded")
        enter = [(z, p, a) for z in ring for p, a in net.src[z].items() if a not in ring]
        many = {group(t[a]) for _, _, a in enter} - {B}
        kind = "mixed" if len(many) > 1 else "".join(many) or "none"
        out.update("way|%s|%s" % (x, kind) for x in way)
        out.add("axis|blocks|%d" % len(ring))
        out.update("axis|bytes|%d" % stored(t[m]) for m in ring if not isinstance(t[m], str))
        out.update("axis|enters at|%d" % p for _, p, _ in enter)
        out.update("axis|closes at|%d" % p for z in ring for p, a in net.src[z].items() if a in ring)
        out.update("axis|fed by|" + net.b[a]["type"] for a in {a for _, _, a in enter} if any(net.rule(m) == BACK for m in before(a)))
        out.update("axis|read by|" + net.b[u]["type"] for z in ring for u, _, _ in net.use[z] if u not in ring)
        if k in DELAYS:
            continue
        out.add("|".join(("loop", k, "+".join(sorted({net.b[m]["type"] for m in ring} & set(DELAYS))), kind)))
        if net.rule(n) != KINDS[k][0]:
            out.add("|".join(("rule", k, net.rule(n) if parse(net.rule(n)) is None else "written", kind)))
    return out


# recorded designs in which the original ran with the types of this rule, for every cell; the largest recorded loop
LARGEST, ENOUGH = 10, 3
_table = []


def evidence():
    """Load the original mechanisms and FB3 counts together on first use."""
    if not _table:
        root = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(root, "loop_cells.json"), encoding="utf-8") as f:
            original = json.load(f)
        with open(os.path.join(root, "loop_neighbours.json"), encoding="utf-8") as f:
            additional = json.load(f)
        _table.append((original, additional))
    return _table[0]


def recorded(cell):
    original, additional = evidence()
    return original.get(cell, 0) + additional.get(cell, (0, 0))[1]


def met(cell, run):
    """Mixed inputs need mixed recordings. Otherwise all matching designs count."""
    mixed = len({t for t in run.first.values() if t != B}) >= 2
    return evidence()[1].get(cell, (0, 0))[0 if mixed else 1]


def uniform_float(run):
    """Only the choice of an in-ring donor may be immaterial.

    Check a completed, consistent run. Walk upstream to real type sources,
    stopping at written outputs. A downstream reader supplies no evidence.
    Initial conditions cannot establish the data type of a delay.
    """
    if run.free or run.outside or run.exits or run.tied:
        return False
    net = run.net
    pending = set(net.loop)
    while pending:
        n = next(iter(pending))
        ring = net.ring(n)
        pending.difference_update(ring)
        value = run.t[n]
        if value not in (D, S) or len(ring) > LARGEST:
            return False
        source = False
        seen, todo = set(), list(ring)
        while todo:
            z = todo.pop()
            if z in seen:
                continue
            seen.add(z)
            if not net.known[z] or run.t.get(z) != value:
                return False
            if z in run.first:
                source = True
                continue
            if net.rule(z) == BACK or (z in run.handed and z not in ring):
                return False
            if net.b[z]["type"] in DELAYS:
                todo.append(net.src[z][1])
            else:
                todo.extend(net.src[z].values())
        if not source:
            return False
    return True


def resolve(req, sparse=False):
    """the type of every signal of a request; Outside where the rule has not been recorded, Contradiction where the original stops"""
    try:
        net = Net(req)
        run, stop = outcome(net)
        other, halt = outcome(net, floats_first)
        need(sparse or not run or all(recorded(c) >= ENOUGH for c in cells(run)), "fewer than three recordings")
        if run:
            missing = [c for c in run.meets or () if met(c, run) < ENOUGH]
            if missing:
                # N2_FPERIOD 119. No new donor rule for mixed or fixed types,
                # an outside reader, or a mechanism lacking its own evidence.
                supported(all(c.endswith("|in") for c in missing) and uniform_float(run)
                          and (not sparse or all(recorded(c) >= ENOUGH for c in cells(run))),
                          "insufficient matching neighbour recordings")
    except EvidenceHold as e:
        # The floating caller treats Outside as no opinion. A recorded hold
        # must also stop that caller, without changing unrelated fallbacks.
        if sparse:
            raise G.GraphError("UNSUPPORTED", "design", str(e)) from None
        raise
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
        raise Outside("malformed: %r" % e) from e
    need((run and run.t) == (other and other.t) and (stop and (stop.block, stop.internal)) == (halt and (halt.block, halt.internal)), "two orders of the types disagree")
    if stop:
        raise stop
    return net, run.t


def written(req, net, types, every=True):
    """a copy of the request with the types of its loops written out; every=False: only where the rule in the dialog is not the internal one"""
    q = deepcopy(req)
    for n in net.loop:
        if net.b[n]["type"] in WRITES and (every or net.rule(n) in (BACK, FIRST)):
            q["design"]["blocks"][n]["OutDataTypeStr"] = text(types[n])
    return q


def _normal(q, read, limit):
    """the answer of the established paths to a design with its types written"""
    import fxregion_api as graph
    import fxroutes
    try:
        _, _, reply, hit, refusal = graph.established(deepcopy(q), None)
        if hit or refusal:
            raise G.GraphError("UNSUPPORTED", "design", "The typed graph did not pass admission")
    except G.GraphError as error:
        reply = fxroutes.resolve(q, error, read, limit, graph.float_options, infer=False)
    return reply


def _network(req, net, types, limit):
    """the same through the sample-by-sample composition, which infers one floating type around a loop unless it is told the types"""
    import fxfloat_network
    from fxregion_api import float_options as _float_options
    q = written(req, net, types, every=False)
    given = {n: text(t) for n, t in types.items()}
    return _float_options(q, fxfloat_network.solve(q, limit, given)[1])


def agrees(res, net, types):
    """every signal of the reply has the type found here, and none is missing"""
    got = res.get("compiled_types") or {}
    return all(n in got and parse(got[n]) == t for n, t in types.items() if net.b[n]["type"] != "Outport" or n in got)


def unlike(net, types):
    """whether signals of two types enter a loop, booleans aside: at an input of a block of the loop whose line comes from a block outside it. Where all types from
    outside are not alike, a design with a way for a type to travel back is refused as well: a block that inherits by back propagation (a Data Type Conversion by its
    library value), a Signal Specification, an Outport with a written type, inputs that must be of one type; and where a block behind the loop
    writes its output type. Which type Simulink hands round a loop with unlike ones is not
    known well enough: in MinMax min, then Sum, both 'Same as first input' with the delay at their first ports, the original took the type that enters at the Sum, and
    this rule the other (on the Mac, 28 December 2026)"""
    rings = [net.ring(n) for n in net.loop]
    entering = lambda ring: {a for z in ring for a in net.src[z].values() if a not in ring}
    kinds = lambda names: {types[a] for a in names if a in types} - {B}
    if any(len(kinds(entering(ring))) > 1 for ring in rings):
        return True
    if len(kinds({a for ring in rings for a in entering(ring)} | {n for n in net.b if not net.src[n]})) < 2:
        return False
    # a block behind the loop that writes its own output type: recorded 330 times without a difference, but twice only on Windows (28 December 2026), so refused for now
    inside, behind = {z for ring in rings for z in ring}, set()
    todo = list(inside)
    while todo:
        z = todo.pop()
        for n in net.b:
            if n not in inside | behind and z in net.src[n].values():
                behind.add(n)
                todo.append(n)
    if any("OutDataTypeStr" in net.b[n] and not str(net.b[n]["OutDataTypeStr"]).strip().startswith("Inherit") and net.b[n]["type"] not in (
            "RelationalOperator", "LogicalOperator") for n in behind):
        return True
    for n, b in net.b.items():
        rule = net.rule(n) if b["type"] in KINDS else str(b.get("OutDataTypeStr", "Inherit: auto")).strip()
        if rule == BACK or b["type"] == "SignalSpecification" or not net.known[n] or b["type"] == "Outport" and not rule.startswith("Inherit") or \
                "on" in (str(b.get(k, "off")).strip().lower() for k in ("InputSameDT", "AllPortsSameDT")):
            return True
    return False


def answer(req, original, read, limit):
    """the reply to a request that was refused for an untyped loop, or None. Raises only where the types contradict each other.
    """
    if not (original.code == "UNSUPPORTED" and original.message.startswith(UNTYPED)):
        return None
    try:
        net, types = resolve(req)
    except Outside:
        return None
    except Contradiction as e:
        raise contradiction(req, e) from None
    if unlike(net, types):
        return None
    q = {k: v for k, v in req.items() if k not in ("name", "out")}
    for way in (lambda: _normal(written(q, net, types), read, limit), lambda: _network(q, net, types, limit)):
        try:
            res = way()
        except G.GraphError:
            continue
        if res.get("status", "ok") == "ok" and agrees(res, net, types):
            res["compiled_types"] = dict(res["compiled_types"], **{n: text(t) for n, t in types.items()})
            return res
    return None


def contradiction(req, e):
    """the refusal of a loop whose blocks do not give the types they were assumed to have"""
    kind = req["design"]["blocks"][e.block]["type"]
    field = ".OutDataTypeStr" if kind in WRITES else ""
    where = e.block if kind in WRITES else "a block of this loop"
    # Keep the S16 diagnostic when the library must supply the rule.
    # The comparison recordings name the internal rule explicitly.
    if e.recorded and req["design"]["blocks"][e.block].get("OutDataTypeStr") == RULE:
        return G.GraphError("TYPE_MISMATCH", "design.blocks." + e.block + field, "The inherited types around the loop through %s contradict each other: the "
                            "internal rule of this %s gives another type than the loop hands it. Simulink rejects the model (%s, %s). Write OutDataTypeStr at %s."
                            % (e.block, kind, *(x.split(":")[-1] for x in PAIR), where))
    return G.GraphError("UNSUPPORTED", "design.blocks." + e.block + field, "The inherited types around the loop through %s (%s) contradict each other. Write "
                        "OutDataTypeStr at %s." % (e.block, kind, where))
