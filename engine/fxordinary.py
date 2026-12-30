"""Final-refusal extension for real, feed-forward graphs at one ordinary period."""
from graphlib import TopologicalSorter
import math
import re

import fxgraph_lib as G
import fxfloat_period
from fxreal import OPERATORS, Port, evaluate
import fxword
from fxword import B, D, FLOAT, floating, from_word, grid, rails, require, word

HOST = "Intel->x86-64 (Windows64)"
MATH = {"RoundingFunction": ("floor", "ceil", "round", "fix"),
        "Math": ("square", "magnitude^2", "reciprocal"), "Sqrt": ("sqrt", "signedSqrt")}
IO = {"Inport", "Outport"}
MIXED = {"Product", "Sum", "MinMax", "Switch"}


def names(name, width):
    require(1 <= width <= 8)
    return [name] if width == 1 else [f"{name}[{i+1}]" for i in range(width)]


def inputs(row):
    require(isinstance(row, dict))
    t = row.get("type")
    if t in FLOAT:
        if "hex" in row:
            require(set(row) == {"type", "hex"} and isinstance(row["hex"], list))
            return t, [from_word(x, t) for x in row["hex"]]
        xs = row["vals"]
        require(set(row) == {"type", "vals"} and isinstance(xs, list))
        require(all(type(x) in (float, int) and math.isfinite(x) for x in xs))
        xs = [floating(float(x), t) for x in xs]
        require(all(map(math.isfinite, xs)))
        return t, xs
    xs = row["ints"]
    require(isinstance(xs, list))
    if t == B:
        require(set(row) == {"type", "ints"})
        lo, hi = 0, 1
    else:
        require(set(row) == {"s", "wl", "fl", "ints"})
        require(all(type(row[k]) is int for k in ("s", "wl", "fl")))
        t = "fixdt({s},{wl},{fl})".format(**row)
        lo, hi = rails(t)
    require(all(type(x) is int and lo <= x <= hi for x in xs))
    return t, xs


def out(t, xs):
    if t in FLOAT:
        return dict(type=t, hex=[word(x, t) for x in xs],
                    vals=[x if math.isfinite(x) else None for x in xs])
    if t == B:
        return dict(type=t, bool=xs)
    s, w, f = grid(t)
    return dict(type=t, s=s, wl=w, fl=f, ints=xs)


def connections(blocks, lines):
    require(isinstance(lines, list) and len(lines) <= 8 * len(blocks))
    incoming = {k: {} for k in blocks}
    used = set()
    for line in lines:
        require(isinstance(line, dict) and set(line) <= {"src", "dst", "sport", "dport"})
        a, b = line["src"], line["dst"]
        i, j = line.get("sport", 1), line.get("dport", 1)
        require(a in blocks and b in blocks and blocks[a]["type"] != "Outport")
        require(type(i) is int and type(j) is int and 1 <= i <= 8 and 1 <= j <= 8)
        require(j not in incoming[b])
        incoming[b][j] = a, i
        used.add((a, i))
    wires = {k: [w[i+1] for i in range(len(w))] for k, w in incoming.items()}
    return wires, used


def backprop(order, blocks, wires):
    pins = {}
    for k in reversed(order):
        op = blocks[k]["type"]
        if op == "SignalSpecification":
            pin = blocks[k]["OutDataTypeStr"]
        elif k in pins and op in ("UnitDelay", "Delay"):
            pin = pins[k]
        else:
            continue
        (src, i), = wires[k]
        require(i == 1 and pin in FLOAT and pins.setdefault(src, pin) == pin)
    return pins


def sample_period(value, where):
    # Keep existing decimal spellings and accept the state path's rational clocks.
    if "/" in value:
        return fxfloat_period.clock(value, where)
    step = float(value)
    require(step in fxfloat_period.PERIODS)
    return step


def sources(q, blocks, hw):
    data = q["inputs"]
    require(isinstance(data, dict) and data)
    counts, clocks, keys = {}, set(), {}
    for name in data:
        k = name.split("[", 1)[0]
        counts[k] = counts.get(k, 0)+1
    if "FixedStep" in hw:
        require(isinstance(hw["FixedStep"], str))
        clocks.add(sample_period(hw["FixedStep"], "hw.FixedStep"))
    for k, b in blocks.items():
        if b["type"] in IO:
            require(set(b) <= {"type", "SampleTime", "Port", "PortDimensions", "OutDataTypeStr"})
            require(b.get("OutDataTypeStr", "Inherit: auto") == "Inherit: auto")
        if b["type"] == "Inport":
            keys[k] = names(k, counts[k])
        if b["type"] != "Constant" and b.get("SampleTime", "-1") != "-1":
            clocks.add(sample_period(b["SampleTime"], "design.blocks."+k+".SampleTime"))
    require(len(clocks) <= 1)
    require(set(data) == {x for ids in keys.values() for x in ids})
    size = None
    sources = {}
    for k, ids in keys.items():
        tt, lanes = zip(*(inputs(data[i]) for i in ids))
        if size is None:
            size = len(lanes[0])
        require(len(set(tt)) == 1 and all(len(lane) == size for lane in lanes))
        sources[k] = Port(tt[0], list(lanes))
    n = q.get("nsteps", size)
    require(type(n) is int and 1 <= n <= size <= G.MAX_STEPS)
    return n, {k: Port(t, [l[:n] for l in lanes]) for k, (t, lanes) in sources.items()}


def compatible(op, ports, kinds):
    if op == "DataTypeConversion":
        return
    if op in MIXED:
        data = list(zip(ports, kinds))
        if op == "Switch":
            data = data[::2]
        if any(a.t not in FLOAT for a, _ in data):
            require(len(data) == 2 and any(k == "Constant" and a.t == D for a, k in data))
            require(all(a.t in FLOAT or a.t == "fixdt(1,16,8)" for a, _ in data))


def canonical(b):
    """A Divide names the two fixed signs. Never override a competing dialog."""
    op = b["type"]
    if op == "Divide":
        require("Inputs" not in b and "Multiplication" not in b)
        return dict(b, type="Product", Inputs="*/")
    names = {"Sign": "Signum", "MultiPortSwitch": "MultiportSwitch", "Saturate": "Saturation",
             "Unit Delay": "UnitDelay", "Data Type Conversion": "DataTypeConversion"}
    return dict(b, type=names[op]) if op in names else b


def prepare(q, max_work, additional=()):
    require(isinstance(q, dict) and set(q) <= {"design", "inputs", "nsteps", "engine", "hw",
                                              "outputs", "cost", "diagnostics", "detail"})
    require(q.get("engine", "auto") in ("auto", "python"))
    hw, d = q.get("hw", {}), q["design"]
    require(isinstance(hw, dict) and set(hw) <= {"ProdHWDeviceType", "FixedStep"})
    require(hw.get("ProdHWDeviceType", HOST) == HOST)
    require(isinstance(d, dict) and set(d) == {"blocks", "lines"})
    blocks = d["blocks"]
    require(isinstance(blocks, dict) and 1 <= len(blocks) <= G.MAX_BLOCKS)
    for k, b in blocks.items():
        require(re.fullmatch("[a-zA-Z][a-zA-Z0-9_]*", k) and isinstance(b, dict))
        require(all(isinstance(v, str) for v in b.values()))
    blocks = {k: canonical(b) for k, b in blocks.items()}
    require(all(b["type"] in OPERATORS or b["type"] in IO or b["type"] in additional for b in blocks.values()))
    for op in IO:
        G.ordered_ports(blocks, op)
    wires, used = connections(blocks, d["lines"])
    n, src = sources(q, blocks, hw)
    require(n*len(blocks) <= max_work)
    return blocks, wires, used, n, src


def run(q, max_work):
    blocks, wires, used, n, src = prepare(q, max_work)
    hw = q.get("hw", {})
    order = list(TopologicalSorter({k: [a for a, i in v] for k, v in wires.items()}).static_order())
    pins = backprop(order, blocks, wires)
    signals, compiled, extra, outputs = {}, {}, {}, {}
    work = 0
    for k in order:
        b = blocks[k]
        op = b["type"]
        ports = [signals[a] for a in wires[k]]
        if op == "Inport":
            require(not ports)
            value = src[k]
        elif op == "Outport":
            value, = ports
        else:
            fields = {name: v for name, v in b.items() if name != "type"}
            if op in MATH:
                require(fields.get("Operator", OPERATORS[op][0]["Operator"]) in MATH[op])
            compatible(op, ports, [blocks[a]["type"] for a, j in wires[k]])
            value = evaluate(op, fields, ports, n, pins.get(k))
        for j, a in enumerate(value if isinstance(value, list) else [value], 1):
            if op != "Outport":
                require((k, j) in used)
            signals[k, j] = a
            width = len(a.lanes)
            work += width * n
            require(work <= max_work and 1 <= width <= 8)
            if op in IO:
                require(b.get("PortDimensions", "-1") in ("-1", str(width)))
            t = "fixdt(0,8,0)" if a.t == "uint8" else a.t
            if j > 1:
                extra.setdefault(k, {})[str(j)] = t
                continue
            for name, lane in zip(names(k, width), a.lanes):
                compiled[name] = t
                if op == "Outport":
                    outputs[name] = out(t, lane)
    require(outputs and any(t in FLOAT for t in compiled.values()))
    device = dict(ProdHWDeviceType=HOST)
    if fxword.ARM:
        device["execution_host"] = "macOS-arm64"
    return dict(status="ok", compiled_types=compiled, compiled_port_types=extra, outputs=outputs,
                hw=device, hw_default="ProdHWDeviceType" not in hw,
                metrics=dict(engine="python-float", nblocks=len(blocks), nsteps=n),
                export=dict(possible=False, code="UNSUPPORTED", where="design",
                            message="No script export on the ordinary floating fallback.",
                            next_step="Use the simulated outputs directly. This graph has no checked script."))


def retry(q, max_work):
    try:
        return run(q, max_work)
    except (G.GraphError, ValueError, KeyError, TypeError, IndexError, OverflowError):
        return None
