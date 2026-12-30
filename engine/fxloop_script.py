"""A standalone check of a design whose loop types were found by engine/fxlooptypes.py.

The script builds what the request says: a type that was left to inherit stays so. It compares the compiled type of every signal with the reply
before it compares a word, so a loop that Simulink types otherwise fails by name."""
import hashlib
from fractions import Fraction
from pathlib import Path
import re

import fxgraph_lib as G
from matlab_text import quoted
import fxlooptypes as T
from parameter_door import EVERY

HOST = "Intel->x86-64 (Windows64)"
MATH, LOGIC = ("Math Operations/", r"Math\nOperations/"), ("Logic and Bit Operations/", r"Logic and Bit\nOperations/")
PATHS = {k: (a, b) for k, a, b in (
    *((k, MATH[0] + k, MATH[1] + k) for k in ("Sum", "Gain", "Product", "MinMax", "Abs")),
    ("Switch", "Signal Routing/Switch", r"Signal\nRouting/Switch"), ("Saturation", "Discontinuities/Saturation", "Discontinuities/Saturation"),
    ("DataTypeConversion", "Signal Attributes/Data Type Conversion", r"Signal\nAttributes/Data Type Conversion"),
    ("UnitDelay", "Discrete/Unit Delay", "Discrete/Unit Delay"), ("Delay", "Discrete/Delay", "Discrete/Delay"),
    ("Constant", "Sources/Constant", "Sources/Constant"), ("Inport", "Sources/In1", "Sources/In1"), ("Outport", "Sinks/Out1", "Sinks/Out1"),
    ("CompareToConstant", LOGIC[0] + "Compare To Constant", LOGIC[1] + r"Compare\nTo Constant"),
    ("RelationalOperator", LOGIC[0] + "Relational Operator", LOGIC[1] + r"Relational\nOperator"),
    ("LogicalOperator", LOGIC[0] + "Logical Operator", LOGIC[1] + r"Logical\nOperator"))}
# the library values the answer assumed for what the request leaves out, written so that no version of the library can differ
ASSUMED = ("Inputs", "Gain", "Function", "Criteria", "Threshold", "UpperLimit", "LowerLimit", "InitialCondition", "DelayLength", "Value", "relop", "const",
           "Operator", "OutDataTypeStr", "AccumDataTypeStr", "ParamDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "ConvertRealWorld")


def refuse(ok, why):
    if not ok:
        raise G.GraphError("UNSUPPORTED_EXPORT", "design", why)


def quote(s):
    return quoted(str(s))


def row(words):
    """a list of words as one text, in lines of a length any editor shows"""
    parts = [" ".join(words[i:i + 100]) for i in range(0, len(words), 100)]
    return quote(parts[0]) if len(parts) == 1 else "[" + "' ' ...\n    ".join(quote(p) + " " for p in parts) + "]"


def native(t):
    """the name Simulink compiles a type to"""
    if isinstance(t, str):
        return t
    s, w, f = t
    if f == 0 and w in (8, 16, 32):
        return "%sint%d" % ("" if s else "u", w)
    return "%sfix%d%s" % ("s" if s else "u", w, "_En%d" % f if f > 0 else "_E%d" % -f if f else "")


def number(text):
    return Fraction(*map(Fraction, str(text).split("/"))) if "/" in str(text) else Fraction(str(text))


def samples(res):
    first = next(iter(res["outputs"].values()))
    return len(next(first[k] for k in ("hex", "ints", "bool") if k in first))


def check(req):
    """raise where the script cannot stand for the request"""
    blocks, hw = req["design"]["blocks"], req.get("hw") or {}
    refuse(all(b["type"] in PATHS for b in blocks.values()), "The check script of an inherited loop holds the sixteen block types of its recordings only.")
    refuse(set(hw) <= {"ProdHWDeviceType", "FixedStep"} and "->" in hw.get("ProdHWDeviceType", HOST), "This target has no check script of an inherited loop.")
    refuse("stop_time" not in req, "Give nsteps instead of stop_time for the check script of an inherited loop.")
    for v in req["inputs"].values():
        t = v.get("type", v)
        refuse(not isinstance(t, dict) or t["wl"] <= 53, "The check script of an inherited loop feeds words of up to 53 bits.")


def period(req):
    blocks, hw = req["design"]["blocks"], req.get("hw") or {}
    found = [b["SampleTime"] for b in blocks.values() if b["type"] != "Constant" and str(b.get("SampleTime", "-1")).strip() != "-1"] + [
        hw[k] for k in ("FixedStep",) if k in hw]
    try:
        steps = {number(x) for x in found} or {Fraction(1)}
    except (ValueError, ZeroDivisionError):
        steps = ()
    refuse(len(steps) == 1, "Write one sample time for the check script of an inherited loop.")
    return repr(float(steps.pop()))


def render(model, req, res):
    import meeting
    defaults, _ = meeting._defaults()
    check(req)
    blocks, lines = req["design"]["blocks"], req["design"]["lines"]
    step, ids = period(req), {n: "b%d" % i for i, n in enumerate(blocks, 1)}
    types = {n: T.parse(t) for n, t in res["compiled_types"].items()}
    # numbered as they are added: Simulink renumbers a port that is ahead of its turn. The outputs are compared by name
    order = {k: [n for n, b in blocks.items() if b["type"] == k] for k in ("Inport", "Outport")}
    n = samples(res)
    made, feeds = [], []
    for name, b in blocks.items():
        kind = b["type"]
        p = {k: v for k, v in defaults.get(kind, {}).items() if k in ASSUMED}
        p.update({k: v for k, v in b.items() if k != "type" and k not in EVERY and v != ""})
        if kind in order:
            p["Port"] = str(order[kind].index(name) + 1)
        if kind == "Inport":
            p.update(OutDataTypeStr=T.text(types[name]), SampleTime=step, PortDimensions="1", Interpolate="off")
        elif "SampleTime" in p and kind != "Constant" and p["SampleTime"].strip() != "-1":
            p["SampleTime"] = step
        made.append("{%s,%s,%s,{%s}}" % (quote(ids[name]), *map(quote, PATHS[kind]), ",".join("%s,%s" % (quote(k), quote(v)) for k, v in p.items())))
    for name in order["Inport"]:
        v, t = req["inputs"][name], types[name]
        if isinstance(t, str) and "hex" not in v and t != T.B:
            from fxordinary import inputs
            from fxword import word
            words = [word(x, t) for x in inputs(v)[1]]
        else:
            words = [str(int(x)) if "ints" in v else x.lower() for x in v.get("ints") or v["hex"]]
        s, w, f = (0, 0, 0) if isinstance(t, str) else t
        feeds.append("{%s,%s,%d,%d,%d,%s}" % (quote(ids[name]), quote(t if isinstance(t, str) else "fixed"), s, w, f, row(words[:n])))
    wires = ["{%s,%d,%s,%d}" % (quote(ids[x["src"]]), int(x.get("sport", 1)), quote(ids[x["dst"]]), int(x.get("dport", 1))) for x in lines]
    signals = ["{%s,%d,%s,%s}" % (quote(ids[k]), blocks[k]["type"] != "Outport", quote(native(t)), quote(k)) for k, t in types.items()]
    outs = []
    for name in order["Outport"]:
        y = res["outputs"][name]
        words = y.get("hex") or [str(int(x)) for x in y.get("ints", y.get("bool", ()))]
        outs.append("{%s,%s,%s,%s}" % (quote(ids[name]), quote(name), quote(T.text(types[name])), row(list(words))))
    group = lambda rows: "{ ...\n  " + ", ...\n  ".join(rows) + "}"
    head = ",".join((quote(model), quote(step), str(n), quote((req.get("hw") or {}).get("ProdHWDeviceType", HOST))))
    return "fxloop(" + head + "," + ", ...\n ".join(map(group, (made, wires, feeds, signals, outs))) + ");\n"


def package(request, res):
    """({'main.m': bytes}, summary) of a request with name and the reply to it"""
    G.check_request_fields(request, ("design", "inputs", "hw", "nsteps", "name", "out"))
    model = request.get("name")
    if not isinstance(model, str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,49}", model) or model in (
            "break case catch classdef continue else elseif end for function global if otherwise parfor "
            "persistent return spmd switch try while fxloop").split():
        raise G.GraphError("BAD_PARAM" if "name" in request else "MISSING_FIELD", "name",
                           "Use a non-keyword model name of 1 to 50 letters, digits or underscores")
    text = render(model, request, res) + Path(__file__).with_name("fxloop_check.m.in").read_text(encoding="ascii")
    refuse(text.isascii(), "Use ASCII names for the check script of an inherited loop.")
    source = text.encode("ascii")
    names = G.ordered_ports(request["design"]["blocks"], "Outport")
    return {"main.m": source}, dict(model=model, format="script", script="main.m", samples=samples(res),
                                    outports=names, files={"main.m": hashlib.sha256(source).hexdigest()})
