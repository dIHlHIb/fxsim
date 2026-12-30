"""Index-only blocks on an ordinary clock. The last rule, after every established route.

Filters, delays, counters and stateless casts read the sample index, never the elapsed time.
Native recordings at other periods equal this engine's words at one second for every type in
PROVED (docs/en/GRAPH.md, "Filters, delays and counters at ordinary periods"). The rule asks
the established chain for the same design at one second and changes only the stamps. A block
whose arithmetic contains the period is not in PROVED and keeps its own rules.
"""
from fxcopy import request as deepcopy
import re

import fxclock
import fxgraph_lib as G

HOST = "Intel->x86-64 (Windows64)"
SAMPLE = "Elements as channels (sample based)"
FILTERS = {"DiscreteFilter", "DiscreteTransferFcn", "BiquadFilter", "DiscreteFir"}
STATES = FILTERS | {"Delay", "UnitDelay", "Memory", "TappedDelay", "HDLCounter"}
CASTS = {"DataTypeConversion", "Gain", "Sum", "Saturation"}
PROVED = STATES | CASTS | {"Inport", "Outport"}
# Control ports of a block, by name and idle value, and the policies recorded at other periods. A policy is a cell of its own.
CONTROLS = {"ExternalReset": "None", "ShowEnablePort": "off", "CountResetPort": "off", "CountLoadPort": "off", "CountEnbPort": "off",
            "CountDirPort": "off", "DelayLengthSource": "Dialog", "InitialConditionSource": "Dialog"}
POLICIES = {"Delay": ({"ExternalReset": "Level"}, {"ShowEnablePort": "on"})}
CLOCK = {"TappedDelay": "samptime", "HDLCounter": "CountSampTime"}
KEYS = {"design", "inputs", "nsteps", "stop_time", "outputs", "hw", "engine", "detail"}
# Written lists that describe one channel, not one value per channel.
POLYNOMIALS = {"Numerator", "Denominator", "Coefficients", "BiQuadCoeffs", "ScaleValues"}
CHANNELS = 8
# Advice of the inherited filters that this rule answers at the period of the request.
TRIED = ("circular denominator product", "FilterStructure='Direct form", "Denominator=2")
ADVICE = r"^SampleTime=\S+ is outside the sampled settings\. Use SampleTime="


class Outside(ValueError):
    pass


def need(ok):
    if not ok:
        raise Outside()


def period(blocks, hw):
    """One shared zero-offset period, and the design with every written clock at one second."""
    clocks, twin = set(), {}
    if "FixedStep" in hw:
        clocks.add(fxclock.number(hw["FixedStep"]))
    for name, raw in blocks.items():
        b = twin[name] = dict(raw)
        field = CLOCK.get(b["type"], "SampleTime")
        if b["type"] in ("Inport", "HDLCounter"):
            b.setdefault(field, "1")
        if field in b:
            t = fxclock.number(b[field])
            if t != -1:
                clocks.add(t)
            b[field] = "-1" if t == -1 else "1"
    need(len(clocks) == 1)
    t, = clocks
    need(fxclock.ordinary(t) or t == 1)
    return t, twin


def spelling(q):
    """Check the submitted graph before deleting a port, changing a clock or splitting a lane."""
    from parameter_names import NAMES
    import parameter_door
    need(isinstance(q, dict) and q.keys() <= KEYS)
    d = q["design"]
    need(isinstance(d, dict) and d.keys() == {"blocks", "lines"})
    need(isinstance(d["lines"], list) and isinstance(d["blocks"], dict))
    need(all(isinstance(line, dict) and line.keys() <= {"src", "dst", "sport", "dport"}
             and {"src", "dst"} <= line.keys() for line in d["lines"]))
    for b in d["blocks"].values():
        need(isinstance(b, dict) and isinstance(b.get("type"), str))
        allowed = NAMES.get(b["type"], set())
        if b["type"] == "Memory":
            allowed = allowed | {"InitialCondition", "InheritSampleTime"}
        need(b.keys() - {"type"} <= allowed)
    need(isinstance(q.get("hw", {}), dict) and q.get("hw", {}).keys() <= {"ProdHWDeviceType", "FixedStep"})
    parameter_door.check_inputs(q.get("inputs"), d["blocks"])


def chain(q, read, limit, stop=None):
    """The public admission chain once more. Only a complete answer comes back."""
    import fxregion_api as graph
    import fxroutes
    import request_aliases as aliases
    notes = []
    q = deepcopy(q)
    try:
        _, _, result, hit, refusal = graph.established(deepcopy(q), None)
        need(not hit)
    except G.GraphError as error:
        # An alias of a setting stays with the path that reports its note.
        need(error.code == "TYPE_UNRESOLVED" or aliases.candidate(deepcopy(q), error, notes) is None)
        result = fxroutes.resolve(q, error, read, limit, graph.float_options, stop=stop or route)
        result.pop("_region", None)
        result.pop("_step_export", None)
        refusal = None
    if refusal is not None:
        raise refusal
    need(result.get("status") == "ok")
    return result


def layout(blocks, data):
    """Channel names per root for a homogeneous sample-based vector graph."""
    roots = {}
    for name, b in blocks.items():
        need(b.get("InputProcessing", SAMPLE if b["type"] != "BiquadFilter" else "") == SAMPLE)
        need(b.get("ExternalReset", "None") == "None" and b.get("ShowEnablePort", "off") == "off")
        need(b.get("Multiplication", "Element-wise(K.*u)") == "Element-wise(K.*u)")
        need(b["type"] not in ("TappedDelay", "HDLCounter"))
        need(all(key in POLYNOMIALS or "[" not in v or v == "[]" for key, v in b.items()))
        if b["type"] == "Sum":
            need(re.fullmatch(r"[|]?[+-]{2,}", b.get("Inputs", "++")))   # one input would add the channels
        if b["type"] == "Inport":
            w = sum(key.startswith(name + "[") for key in data)
            need(2 <= w <= CHANNELS and name not in data)
            roots[name] = [f"{name}[{j}]" for j in range(1, w + 1)]
    widths = {len(v) for v in roots.values()}
    need(len(widths) == 1 and len(data) == sum(map(len, roots.values())))
    width, = widths
    need(all(b.get("PortDimensions", "-1") in ("-1", str(width)) for b in blocks.values()))
    for keys in roots.values():
        need(len({tuple(data[k].get(f) for f in ("type", "s", "wl", "fl")) for k in keys}) == 1)
    return roots, width


def channels(q, read, limit):
    """Each channel through the scalar compiler. All of them, with one set of types, or nothing."""
    blocks, data = q["design"]["blocks"], q.get("inputs", {})
    need(any(b["type"] in FILTERS for b in blocks.values()))
    roots, width = layout(blocks, data)
    template = deepcopy(q)
    for b in template["design"]["blocks"].values():
        b.pop("PortDimensions", None)
    outputs, compiled, first = {}, {}, None
    for j in range(width):
        lane = dict(template, inputs={n: data[keys[j]] for n, keys in roots.items()}, outputs="all")
        result = chain(lane, read, limit)
        need("sample_times" not in result)
        need(set(result["outputs"]) == set(blocks))
        if first is None:
            first = result
        need(all(result.get(k) == first.get(k) for k in ("compiled_types", "accumulator_types", "hw")))
        for name, row in result["outputs"].items():
            outputs[f"{name}[{j+1}]"] = {k: v for k, v in row.items() if k != "t"}
            compiled[f"{name}[{j+1}]"] = row["type"]
    want = q.get("outputs", "outports")
    if want == "outports":
        want = [f"{n}[{j+1}]" for n in G.ordered_ports(blocks, "Outport") for j in range(width)]
    elif want == "all":
        want = list(outputs)
    need(isinstance(want, list) and want and all(isinstance(k, str) and k in outputs for k in want))
    return dict(status="ok", compiled_types=compiled, compiled_port_types={},
                parameter_quantization=first.get("parameter_quantization", {}),
                outputs={k: outputs[k] for k in want}, hw=first["hw"], hw_default=first["hw_default"],
                metrics=dict(engine="python", nsteps=len(next(iter(data.values()))["ints"]), nblocks=len(blocks)))


def solve(q, read, limit):
    need(isinstance(q, dict) and q.keys() <= KEYS and q.get("engine", "auto") in ("auto", "python"))
    d, hw, data = q["design"], q.get("hw", {}), q.get("inputs", {})
    need(isinstance(d, dict) and d.keys() == {"blocks", "lines"} and isinstance(d["blocks"], dict)
         and isinstance(d["lines"], list) and isinstance(data, dict))
    need(isinstance(hw, dict) and hw.keys() <= {"ProdHWDeviceType", "FixedStep"}
         and hw.get("ProdHWDeviceType", HOST) == HOST)
    blocks = d["blocks"]
    need(all(isinstance(b, dict) and b.get("type") in PROVED and all(isinstance(v, str) for v in b.values())
             for b in blocks.values()))
    need(any(b["type"] in STATES or b["type"] == "DataTypeConversion" for b in blocks.values()))
    for b in blocks.values():
        written = {k: b[k] for k, idle in CONTROLS.items() if b.get(k, idle) != idle}
        need(not written or written in POLICIES.get(b["type"], ()))
    # Stored integers and flags only. The floating paths own their clocks.
    need(all(isinstance(v, dict) and isinstance(v.get("ints"), list) for v in data.values()))
    t, twin = period(blocks, hw)
    lengths = {len(v["ints"]) for v in data.values()}
    need(len(lengths) <= 1)
    from fxperiods import horizon
    try:
        n = horizon(q, next(iter(lengths), None), t)
    except ValueError:
        raise Outside() from None
    unit = {k: v for k, v in q.items() if k not in ("stop_time", "hw")}
    unit.update(design=dict(d, blocks=twin), nsteps=n)
    try:
        need(t != 1 or "stop_time" in q)   # at one second the chain has already declined the whole graph
        result = chain(unit, read, limit)
        need("sample_times" not in result)
    except (Outside, G.GraphError) as error:
        try:
            need(not getattr(error, "more", {}).get("error_id"))   # a recorded stop at one second is no evidence at this period
            result = channels(unit, read, limit)
        except (Outside, G.GraphError):
            raise error from None
    if hw:
        result["hw"], result["hw_default"] = dict(result["hw"], **hw), "ProdHWDeviceType" not in hw
    stamps = fxclock.stamps(t, n)
    for row in result["outputs"].values():
        need(len(row.get("ints", row.get("bool", ()))) == n)
        row["t"] = stamps
    result["export"] = dict(possible=False, code="UNSUPPORTED", where="design",
                            message="The ordinary clock on filters, delays and counters has simulation only")
    return result


def cause(q, best, read, limit):
    """The established refusal, unless its advice of another period is wrong: the design is then asked at one second."""
    if not re.search(ADVICE, best.message):
        return best
    try:
        blocks, hw = q["design"]["blocks"], q.get("hw", {})
        t, twin = period(blocks, hw)
        need(t != 1 and "stop_time" not in q)
        unit = {k: v for k, v in q.items() if k != "hw"}
        unit["design"] = dict(q["design"], blocks=twin)
        try:
            chain(unit, read, limit)
            return best                    # one second helps, as advised
        except G.GraphError as error:
            found = error
        try:
            channels(unit, read, limit)
            return best
        except (Outside, G.GraphError):
            pass
    except (Outside, G.GraphError, ArithmeticError, ValueError, TypeError, AttributeError, LookupError):
        return best                        # not decided
    said = "The period is not the only cause. This design is refused with SampleTime=1 as well"
    if any(text in found.message for text in TRIED):
        said += ". " + found.message
    told = G.GraphError("UNSUPPORTED", found.where, said)
    told.more = {}
    return told


def route(q, read, limit, writer=None, best=None):
    """The answer, or None. With best given, a refusal that only blames the period gives way to the true cause."""
    if writer is not None or read is None:
        return None
    try:
        spelling(q)
        return solve(q, read, limit)
    except (Outside, G.GraphError, ArithmeticError, ValueError, TypeError, AttributeError, LookupError):
        found = best and cause(q, best, read, limit)
    if found is not best:
        raise found
    return None   # the established diagnosis stands
