"""Sample-by-sample composition of the ordinary and floating-state grammars.

Schedule strongly connected components in dependency order. Only outputs
independent of the current input can be read before their incoming wire.
All such values are captured before any delayed write in the component.
"""
from collections import deque
from graphlib import TopologicalSorter
import math

import fxgraph_lib as G
import fxordinary as ordinary
import fxreal
import fxstate
from fxstate_defaults import FIR, DF, TF, BQ, DTI, FE, RATE, RELAY
from fxstate_filters import recursive
from fxstate_memory import integrator
from fxword import FLOAT, B, S, ARM, require
from fxreal import Port

FILTERS = (FIR, DF, TF, BQ, DTI, RATE, RELAY)
HISTORY = ("UnitDelay", "Delay", "Memory")


def candidate(q):
    if not isinstance(q, dict) or not isinstance(q.get("design"), dict):
        return False
    blocks = q["design"].get("blocks")
    if not isinstance(blocks, dict):
        return False
    ops = [b.get("type") for b in blocks.values() if isinstance(b, dict)]
    return (sum(k not in ("Inport", "Outport") for k in ops) >= 2
            and any(k in FILTERS + HISTORY for k in ops))


def components(wires):
    """Iterative DFS in both directions, including self-loops."""
    forward = {k: [] for k in wires}
    for k, ports in wires.items():
        for src, _ in ports:
            forward[src].append(k)
    seen, finished = set(), []
    for root in forward:
        stack = [(root, False)]
        while stack:
            k, done = stack.pop()
            if done:
                finished.append(k)
            elif k not in seen:
                seen.add(k)
                stack.append((k, True))
                stack.extend((v, False) for v in forward[k])
    for k in reversed(finished):
        if k not in seen:
            continue
        group, stack = [], [k]
        while stack:
            v = stack.pop()
            if v in seen:
                group.append(v)
                seen.remove(v)
                stack.extend(s for s, _ in wires[v])
        yield group


def causal(b):
    k = b["type"]
    if k == DTI:
        return b.get("IntegratorMethod", fxstate.LIB[DTI]["IntegratorMethod"]) == FE
    if k == TF:
        # Count coefficients with the same literal parser as the validator.
        p = {**fxstate.LIB[k], **b}
        ctx = fxstate.Dialog(k, "transfer", p, "double", 1., False)
        return len(ctx.row("Numerator")) < len(ctx.row("Denominator"))
    return k in HISTORY


def schedule(blocks, wires):
    for group in components(wires):
        members = set(group)
        inner = {k: [x for x, _ in wires[k] if x in members] for k in group}
        cuts = []
        entry = []
        if len(group) > 1 or inner[group[0]]:
            cuts = [k for k in group if causal(blocks[k])]
            if not cuts:
                raise G.GraphError("ALGEBRAIC_LOOP", "design.lines",
                                   "Break direct feedback with a positive delay or forward Euler integrator")
            for k in cuts:
                inner[k] = []
            entry = [edge for k in group for edge in wires[k] if edge[0] not in members]
        order = list(TopologicalSorter(inner).static_order())
        yield order, cuts, entry


def shape(port):
    return port.t, len(port.lanes)


def finite(port):
    if port.t in FLOAT:
        require(all(math.isfinite(l[0]) for l in port.lanes))


def fields(b):
    return {k: v for k, v in b.items() if k != "type"}


class Stage:
    """One lane generator per channel, retained for the entire request."""
    def __init__(self, plan, name, signature, split):
        b = plan.blocks[name]
        k = b["type"]
        t, width = self.signature = signature
        require(t in FLOAT)
        self.math = fxstate.Arithmetic(fxstate.F.to_single if t == S else float)
        if k in HISTORY:
            dummy = Port(t, [[0.]] * width)
            init = fxreal.evaluate(k, fields(b), [dummy], 1, None)
            # Use the standalone Delay dialog. UnitDelay and Memory hold one sample.
            length = int(b.get("DelayLength", fxreal.OPERATORS[k][0]["DelayLength"])) if k == "Delay" else 1
            self.history = deque([init] * length)
            return
        require(width <= 4)
        default = fxstate.LIB[k]
        require(fields(b).keys() <= default.keys())
        p = plan.dialogs[name] = {**default, **fields(b)}
        require(p.get("ExternalReset", "none").lower() == "none")
        require(p.get("InitialConditionSource") != "external")
        ctx = plan.dialog_class(k, name, p, t, plan.step, False)
        if k == RATE:
            ctx.check(plan.step in fxstate.TIMED_PERIODS, "SampleTime",
                      "Unmeasured time scaling for composed RateLimiter at 1/2000")
        if split and k == DTI:
            initial, self.advance = integrator(ctx, width, split=True)
            self.state = Port(t, [[initial] for _ in range(width)])
        elif split and k == TF:
            create = recursive(ctx, width, transfer=True, split=True)
            self.sections = [create(self.math) for _ in range(width)]
        else:
            require(not split)
            kernel = fxstate.OPERATORS[k](ctx, width)
            self.hits = [False] * plan.n
            self.generators = [kernel(self.math, {"x": self.stream(i)}, self.hits) for i in range(width)]
        plan.pq.update(ctx.pq)

    def stream(self, i):
        for _ in self.hits:
            yield self.current.lanes[i][0]

    def tick(self, port):
        require(shape(port) == self.signature)
        if hasattr(self, "history"):
            old = self.read()
            self.write(port)
            return old
        self.current = port
        return Port(port.t, [[next(g)] for g in self.generators])

    def read(self):
        if hasattr(self, "history"):
            return self.history[0]
        if hasattr(self, "sections"):
            return Port(self.signature[0], [[read()] for read, _ in self.sections])
        return self.state

    def write(self, port):
        require(shape(port) == self.signature)
        if hasattr(self, "history"):
            self.history.popleft()
            self.history.append(port)
        elif hasattr(self, "sections"):
            for (_, tick), x in zip(self.sections, port.lanes, strict=True):
                tick(x[0])
        else:
            self.state = Port(port.t, [[self.advance(self.math, s[0], x[0])]
                                       for s, x in zip(self.state.lanes, port.lanes, strict=True)])
            finite(self.state)


class Plan:
    extra = ()
    dialog_class = fxstate.Dialog

    def circulating(self, result, signature):
        return shape(result) == signature

    def __init__(self, q, limit, given=None):
        self.given = given
        require(self.extra or candidate(q))
        self.blocks, self.wires, self.used, self.n, self.sources = ordinary.prepare(q, limit, FILTERS + self.extra)
        self.order = list(schedule(self.blocks, self.wires))
        require(self.extra or any(b["type"] in FILTERS for b in self.blocks.values())
                or any(c for _, c, _ in self.order))
        self.limit = limit
        self.hw = q.get("hw", {})
        periods = {fxstate.clock(b.get("SampleTime", "1"), "design.blocks."+k+".SampleTime")
                   for k, b in self.blocks.items() if b["type"] == "Inport" and b.get("SampleTime") != "-1"}
        if "FixedStep" in self.hw:
            periods.add(fxstate.clock(self.hw["FixedStep"], "hw.FixedStep"))
        require(len(periods) <= 1)
        self.step = next(iter(periods), 1.)
        self.pins = ordinary.backprop([k for order, _, _ in self.order for k in order], self.blocks, self.wires)
        self.pq, self.dialogs, self.stages = {}, {}, {}
        self.prepared = {}
        self.traces, self.compiled, self.additional = {}, {}, {}
        self.outputs, self.work = [], 0
        for k, b in self.blocks.items():
            if b["type"] in FILTERS + HISTORY + ("Outport",):
                require(len(self.wires[k]) == 1)
            if b["type"] == "Inport":
                require(not self.wires[k])
            if b["type"] == "Outport":
                self.outputs.append(k)
            require(all(v.isascii() and (not v or v.isprintable()) for v in b.values()))
        require(self.outputs)

    def stage(self, k, signature, split=False):
        if k not in self.stages:
            self.stages[k] = Stage(self, k, signature, split)
        return self.stages[k]

    def store(self, k, j, port):
        finite(port)
        t, width = shape(port)
        op = self.blocks[k]["type"]
        if (k, j) not in self.traces:
            require(1 <= width <= 8 and (op == "Outport" or (k, j) in self.used))
            if op in ordinary.IO:
                require(self.blocks[k].get("PortDimensions", "-1") in ("-1", str(width)))
            self.work += width*self.n
            require(self.work <= self.limit)
            self.traces[k, j] = Port(t, [[] for _ in port.lanes])
            label = "fixdt(0,8,0)" if t == "uint8" else t
            if j == 1:
                self.compiled.update(dict.fromkeys(ordinary.names(k, width), label))
            else:
                self.additional.setdefault(k, {})[str(j)] = label
        trace = self.traces[k, j]
        require(shape(trace) == shape(port))
        for row, sample in zip(trace.lanes, port.lanes, strict=True):
            row.append(sample[0])
        self.values[k, j] = port

    def compute(self, k, tick):
        block = self.blocks[k]
        op = block["type"]
        ports = [self.values[edge] for edge in self.wires[k]]
        if op == "Inport":
            source = self.sources[k]
            return Port(source.t, [[x[tick]] for x in source.lanes])
        if op == "Outport":
            return ports[0]
        if op in FILTERS + HISTORY:
            return self.stage(k, shape(ports[0])).tick(ports[0])
        if op in ordinary.MATH:
            require(block.get("Operator", fxreal.OPERATORS[op][0]["Operator"]) in ordinary.MATH[op])
        ordinary.compatible(op, ports, [self.blocks[a]["type"] for a, _ in self.wires[k]])
        # Check the same fixed fields on the first visit, after the same
        # port checks. Kernels still get a fresh parameter dict every tick.
        if k not in self.prepared:
            self.prepared[k] = fxreal.prepare(op, fields(block))
        fn, params = self.prepared[k]
        return fn(params.copy(), ports, 1, self.pins.get(k))

    def evaluate(self):
        for tick in range(self.n):
            self.values = {}
            for order, cuts, entry in self.order:
                if cuts and self.given:
                    signature = {k: (self.given[k], 1) for k in order}
                elif cuts:
                    # Infer homogeneous circulation only from typed incoming data.
                    incoming = [self.values[e] for e in entry if self.values[e].t in FLOAT]
                    require(incoming and len({p.t for p in incoming}) == 1)
                    signature = dict.fromkeys(order, (incoming[0].t, max(len(p.lanes) for p in incoming)))
                for k in order:
                    if k in cuts:
                        result = self.stage(k, signature[k], True).read()
                    else:
                        result = self.compute(k, tick)
                    if cuts:
                        require(isinstance(result, Port) and self.circulating(result, signature[k]))
                    for j, p in enumerate(result if isinstance(result, list) else [result], 1):
                        self.store(k, j, p)
                for k in cuts:
                    self.stages[k].write(self.values[self.wires[k][0]])
        require(not any(s.math.generated for s in self.stages.values()))
        outputs = {}
        for k in self.outputs:
            _, lanes = self.traces[k, 1]
            for name, xs in zip(ordinary.names(k, len(lanes)), lanes, strict=True):
                outputs[name] = ordinary.out(self.compiled[name], xs)
        device = {"ProdHWDeviceType": ordinary.HOST}
        if ARM:
            device["execution_host"] = "macOS-arm64"
        return dict(status="ok", compiled_types=self.compiled, compiled_port_types=self.additional,
                    outputs=outputs, hw=device, hw_default="ProdHWDeviceType" not in self.hw,
                    parameter_quantization=self.pq,
                    metrics=dict(engine="python-float", nsteps=self.n, nblocks=len(self.blocks)),
                    export=dict(possible=True, next_step="Run fxexport with a valid name and a fresh out for a checked script"))


def agrees(q, types):
    """False where the recorded rule for untyped loops gives another type than the one inferred here; a loop it does not know passes"""
    import fxlooptypes
    if any(b.get("type") == "DataTypeConversion" and str(b.get("OutDataTypeStr", fxlooptypes.BACK)).strip() == fxlooptypes.BACK for b in q["design"]["blocks"].values()):
        return True   # (a Data Type Conversion without a type before such a loop is double in Simulink, 212 recorded of 212, N2ONE; that rule gives it its input's type)
    try:
        found = fxlooptypes.resolve(q, sparse=True)[1]
    except fxlooptypes.UnresolvedTie:
        return True   # (undecided there; the type inferred here was Simulink's in 212 recorded loops of 212, N2ONE)
    except (fxlooptypes.Outside, fxlooptypes.Contradiction):
        return True
    return all(types.get(n, fxlooptypes.text(t)) == fxlooptypes.text(t) for n, t in found.items())


def solve(q, limit, given=None):
    try:
        plan = Plan(q, limit, given)
        reply = plan.evaluate()
        require(given or not any(c for _, c, _ in plan.order) or agrees(q, reply["compiled_types"]))
        return plan, reply
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, StopIteration) as e:
        raise G.GraphError("UNSUPPORTED", "design", "Outside the single-rate floating composition rules") from e
