"""Draft MATLAB writer for validated scalar PID graphs and prospective batches."""
from hashlib import sha256
import os
from pathlib import Path
import re

import fxgraph_lib as G
from matlab_text import quoted
from pid_dialog import DEFAULTS, TYPES, require
from pid_names import MIXED
from pid_regions import seconds

LIB = {
    "Sum": "simulink/Math Operations/Sum",
    "Gain": "simulink/Math Operations/Gain",
    "UnitDelay": "simulink/Discrete/Unit Delay",
    "DataTypeConversion": "simulink/Signal Attributes/Data Type Conversion",
    **{name: "simulink/Discrete/Discrete PID Controller" for name in TYPES},
}
EXTRA = {"Gain": {"Multiplication": "Element-wise(K.*u)"},
         "DataTypeConversion": {"ConvertRealWorld": "Real World Value (RWV)"},
         "Sum": {"InputSameDT": "off"}}


def literal(text):
    return quoted(text)


def cell(items):
    return "{"+", ...\n    ".join(items)+"}"


def stream(t, words, n):
    s, w, f = t
    mask = (1 << w)-1
    bits = "".join(format(x & mask, f"0{w}b") for x in words[:n])
    parts = [literal(bits[i:i+768]) for i in range(0, len(bits), 768)]
    return "{%d,%d,%d,[" % (s, w, f) + " ...\n    ".join(parts) + "]}"


def program(model, q, expected=None):
    """One call only. No expected values appear in a recording."""
    blocks, lines = q["design"]["blocks"], q["design"]["lines"]
    for name in [model, *blocks]:
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,47}", name), "name",
                "ASCII identifiers up to 48 characters in script mode")
    sources = G.ordered_ports(blocks, "Inport")
    y, = G.ordered_ports(blocks, "Outport")
    n = q.get("nsteps", len(q["inputs"][sources[0]]["ints"]))
    step = next(str(blocks[k]["SampleTime"]) for k in sources
                if seconds(blocks[k].get("SampleTime", "-1"), "SampleTime") > 0)
    inputs, nodes = [], []
    for k in sources:
        record = q["inputs"][k]
        typ = record.get("type", record)
        grid = tuple(typ[f] for f in ("s", "wl", "fl"))
        text = blocks[k].get("OutDataTypeStr", "Inherit: auto")
        if text == "Inherit: auto":
            text = G._tstr(grid)
        inputs.append("{%s,%s,%s}" % (literal(k), literal(text), stream(grid, record["ints"], n)))
    for k, b in blocks.items():
        kind = b["type"]
        if k in sources or k == y:
            continue
        if MIXED in b:   # (the script hands every setting to Simulink by its name, and passes over one that is not there: it would check another design)
            raise G.GraphError("UNSUPPORTED", "design.blocks.%s" % k, "this check script cannot set these types yet: some inner type fields of this controller are written and others not; "
                               "one type in every field, or Precision, is written into a script")
        params = dict(DEFAULTS if kind in TYPES else EXTRA.get(kind, {}))
        params.update(b)
        del params["type"]
        grid = params.pop("Precision", "")
        if kind not in TYPES:
            params.setdefault("SampleTime", step if kind == "UnitDelay" else "-1")
        pairs = [literal(field)+","+literal(str(value)) for field, value in params.items()]
        nodes.append("{%s,%s,%s,%s}" % (literal(k), literal(LIB[kind]), literal(grid), cell(pairs)))
    wires = ["{%s,%s,%d}" % (literal(line["src"]), literal(line["dst"]), line.get("dport", 1))
             for line in lines]
    want = "{}"
    if expected is not None:
        r = expected["outputs"][y]
        require("slope" not in r, "Precision", "binary-point output for script mode")
        want = stream((r["s"], r["wl"], r["fl"]), r["ints"], n)
    return "fxrun(%s,%s,%d, ...\n    %s, ...\n    %s, ...\n    %s, ...\n    %s,%s);\n" % (
        literal(model), literal(step), n, cell(inputs), cell(nodes), cell(wires), literal(y), want)


def render(calls):
    runtime = Path(__file__).with_name("pid_runtime.m.in").read_text()
    return ("% Self-contained scalar PID check. Fresh library instances, no saved model.\n"
            + "\n".join(calls) + "\n" + runtime).encode("utf-8")


def publish(req, root, run):
    G.check_request_fields(req, ("design", "inputs", "hw", "nsteps", "name", "out", "mode", "engine"))
    model, dest = req.get("name"), req.get("out")
    require(isinstance(model, str), "name", "an ASCII model identifier")
    require(isinstance(dest, str) and dest, "out", "a fresh relative package directory")
    root = Path(root).resolve()
    path = (root/dest).resolve()
    require(root in path.parents and not os.path.lexists(path), "out", "a fresh directory inside the package")
    q = {k: v for k, v in req.items() if k not in ("name", "out", "mode")}
    answer = run(q)
    content = render([program(model, q, answer)])
    filename = "main.m"
    try:
        path.mkdir(parents=True, exist_ok=False)
        with (path/filename).open("xb") as handle:
            handle.write(content)
    except OSError as exc:
        raise G.GraphError("WRITE_FAILED", "out", str(exc)) from exc
    command = "run(" + literal(str(path/filename)) + ")"
    return dict(status="ok", format="script", draft=True, name=model, check_command=command,
                out=str(path.relative_to(root)), files={filename: sha256(content).hexdigest()},
                nsteps=answer["metrics"]["nsteps"])
