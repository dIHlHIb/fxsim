"""One check script for any answered design of one sample rate that no other writer takes: it builds the model block by block from the library, with the settings
the request states and no others, feeds the inputs and holds every word of every root Outport against the reply. Native: a recording, 60 designs,
each kind of block that had no script before at least once: 60 PASS; the same 60 with one bit of one word changed: 60 FAIL (with the check program before 28 December 2026, 14:30Z; the one that stands now is recorded by ANY3).

library_paths.json: where each block type stands in the library; the same paths and the same way of building made the recordings this engine was held against.
None is returned for what the script cannot stand for: several rates, subsystems, a block without a path, words of more than 64 bits, other solver settings."""
from fractions import Fraction
import hashlib
import json
import os
import re

import fxgraph_lib as G
from fxloop_script import HOST, quote, row
from parameter_door import EVERY

# settings that must stand before others can be set
FIRST = ("CountType", "CountDataType", "CountWordLen", "CountFracLen", "CountMax", "IndexOptions", "NumberOfTableDimensions", "Inputs", "numInputs", "BreakpointsSpecification", "PulseType")
WORDS = ("break case catch classdef continue else elseif end for function global if otherwise parfor persistent return spmd switch try while fxany").split()
_paths = None


def paths():
    global _paths
    if _paths is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "library_paths.json"), encoding="utf-8") as f:
            _paths = json.load(f)
    return _paths


class Cannot(Exception):
    pass


def need(ok, why):
    if not ok:
        raise Cannot(why)


def _number(text):
    try:
        x = Fraction(str(text).strip())
    except (ValueError, ZeroDivisionError):
        raise Cannot("a sample time that is no plain number") from None
    need(x > 0, "a sample time")
    return x


def _lanes(group, name):
    """the elements of a signal in their order: x, or x[1], x[2] ..."""
    if name in group:
        return [group[name]]
    out = [group[k] for k in ("%s[%d]" % (name, i) for i in range(1, 1 + len(group))) if k in group]
    need(out and len(out) == sum(k.startswith(name + "[") for k in group), "the elements of a signal")
    return out


def _type(v):
    t = v.get("type", v)
    if isinstance(t, dict):
        return "fixdt(%d,%d,%d)" % (int(t["s"]), t["wl"], t["fl"])
    return t


def _words(v):
    if v.get("hex"):
        return [x.lower() for x in v["hex"]]
    if v.get("vals") is not None:
        from fxword import word
        from fxordinary import inputs
        return [word(x, _type(v)) for x in inputs(v)[1]]
    return [str(int(x)) for x in (v["ints"] if v.get("ints") is not None else v["bool"])]


def _nan(word):
    n, top = int(word, 16), 0x7ff << 52 if len(word) == 16 else 0xff << 23
    return n & ((1 << (len(word) * 4 - 1)) - 1) > top


def _clock(req, res):
    """(step, samples): one rate from time 0"""
    counts = {len(_words(y)) for y in res["outputs"].values()}
    need(len(counts) == 1 and "sample_times" not in res, "outputs of several rates")
    n = counts.pop()
    blocks = req["design"]["blocks"]
    stated = {_number(b[k]) for b in blocks.values() for k in ("SampleTime", "tsamp", "CountSampTime")
              if k in b and str(b[k]).strip() not in ("-1", "") and not (b["type"] == "Constant" and str(b[k]).strip().lower() == "inf")}
    hw = req.get("hw") or {}
    stated |= {_number(hw["FixedStep"])} if "FixedStep" in hw else set()
    need(len(stated) <= 1, "several sample times")
    step = stated.pop() if stated else Fraction(1)
    for y in res["outputs"].values():
        t = y.get("t") or y.get("time")
        need(t is None or len(t) == n and all(abs(float(Fraction(str(x))) - i * float(step)) <= 1e-9 * max(1., i) * float(step) for i, x in enumerate(t)), "other times")
    return step, n


def render(model, req, res):
    design, hw = req["design"], req.get("hw") or {}
    blocks, lines = design["blocks"], design["lines"]
    need(set(hw) <= {"ProdHWDeviceType", "FixedStep", "ParameterOverflowMsg", "SolverMode"} and hw.get("SolverMode", "SingleTasking") in ("SingleTasking", "Auto")   # (one rate: Auto is single tasking)
         and hw.get("ParameterOverflowMsg", "error") == "error", "other model settings")
    need(all("/" not in n for n in blocks) and all(b["type"] in ("Inport", "Outport") or b["type"] in paths() for b in blocks.values()), "a block without a path")
    step, n = _clock(req, res)
    text = "%.17g" % float(step)
    ids = {x: "b%d" % i for i, x in enumerate(blocks, 1)}
    order = {k: G.ordered_ports(blocks, k) for k in ("Inport", "Outport")}
    need(bool(order["Outport"]), "a script needs an Outport to check")
    made, feeds, outs = [], [], []
    for name in [*order["Inport"], *(x for x in blocks if blocks[x]["type"] not in order), *order["Outport"]]:
        b = blocks[name]
        p = {k: str(v) for k, v in b.items() if k not in ("type", "Port") and k not in EVERY and str(v) != ""}
        path = {"Inport": "simulink/Sources/In1", "Outport": "simulink/Sinks/Out1"}.get(b["type"]) or paths()[b["type"]]
        if b["type"] == "Inport":
            group = _lanes(req["inputs"], name)
            kinds = {_type(v) for v in group}
            need(len(kinds) == 1, "elements of several types")
            kind = kinds.pop()
            p.update(OutDataTypeStr=kind, SampleTime=text, PortDimensions=str(len(group)), Interpolate="off")
            words = [w for v in group for w in _words(v)[:n]]
            need(len(words) == n * len(group), "samples")
            m = re.fullmatch(r"fixdt\((\d),(\d+),(-?\d+)\)", kind)
            need(not m or int(m[2]) <= 64, "input words of more than 64 bits")
            feeds.append("{%s,%s,%d,%s,%d,%s}" % (quote(ids[name]), quote("fixed" if m else kind), int(m[1]) if m else 0, m[2] if m else 0, int(m[3]) if m else 0, row(words)))
            feeds[-1] = feeds[-1][:-1] + ",%d}" % len(group)
        made.append("{%s,%s,{%s}}" % (quote(ids[name]), quote(path), ",".join("%s,%s" % (quote(k), quote(p[k])) for k in sorted(
            p, key=lambda k: (FIRST.index(k) if k in FIRST else len(FIRST), k)))))
    for name in order["Outport"]:
        group = _lanes(res["outputs"], name)
        kinds = {_type(v) if isinstance(v.get("type"), str) else _type(v) for v in group}
        need(len(kinds) == 1, "elements of several types")
        need(re.fullmatch(r"fixdt\([01],\d+,-?\d+\)|double|single|boolean", next(iter(kinds))), "a type with a slope or a bias")
        need(not any(_nan(w) for v in group for w in _words(v) if v.get("hex")), "a NaN, whose sign and payload are the processor's own")
        outs.append("{%s,%s,%s,%s,%d}" % (quote(ids[name]), quote(name), quote(kinds.pop()), row([w for v in group for w in _words(v)]), len(group)))
    wires = ["{%s,%d,%s,%d}" % (quote(ids[x["src"]]), int(x.get("sport", 1)), quote(ids[x["dst"]]), int(x.get("dport", 1))) for x in lines]
    import fxrequest
    alone = fxrequest.constant_outputs(design, res.get("compiled_types"))   # (Simulink logs these once: only where that is decided does the script allow it, by name)
    try:
        once = {x for x, says in fxrequest.logged_once(design, res.get("compiled_types")).items() if says == fxrequest.ONCE}
    except G.GraphError:
        once = set()
    need(set(alone) <= once, "an output of constants alone whose log is not decided")
    outs = [x[:-1] + ",%s}" % quote("once" if name in once else "every") for x, name in zip(outs, order["Outport"])]
    stop = str(req["stop_time"]).strip() if req.get("stop_time") is not None else ""
    need(re.fullmatch(r"[0-9.eE+/-]*", stop) is not None, "a stop time that is no plain number")
    group = lambda rows: "{ ...\n  " + ", ...\n  ".join(rows) + "}"
    head = ",".join((quote(model), quote(text), str(n), quote(hw.get("ProdHWDeviceType", HOST)), quote(hw.get("SolverMode", "SingleTasking")), quote(stop)))
    return "fxany(" + head + "," + ", ...\n ".join(map(group, (made, wires, feeds, outs))) + ");\n", n


def package(request, res):
    """({'main.m': bytes}, summary), or None where this script cannot stand for the design"""
    model = request.get("name")
    try:
        text, n = render(model, request, res)
    except (Cannot, KeyError, TypeError, ValueError, AttributeError):
        return None
    if not isinstance(model, str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,49}", model) or model in WORDS:
        raise G.GraphError("BAD_PARAM" if "name" in request else "MISSING_FIELD", "name", "Use a non-keyword model name of 1 to 50 letters, digits or underscores")
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fxany_check.m.in"), encoding="ascii") as f:
        text += f.read()
    if not text.isascii():
        return None
    source = text.encode("ascii")
    return {"main.m": source}, dict(model=model, format="script", script="main.m", samples=n, outports=G.ordered_ports(request["design"]["blocks"], "Outport"),
                                    files={"main.m": hashlib.sha256(source).hexdigest()})
