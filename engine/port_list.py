"""The ports of an exported model as they stand in the file: number, name, type, width and sample time, for who holds them against what was asked; and one line for each output that
Constants alone drive, because Simulink gives such a port the sample time Inf and logs it once. The list is read from what fxexport has just written, the root blocks of the model file
or of the check script, never from the request; what the file does not say is said to be missing."""
import os
import re

UNKNOWN = "not told"


def _period(req):
    """the one period of a design whose Inports all write it, or all leave it (then 1), and which holds nothing with a clock of its own, as text; else None"""
    import fxrequest
    import reply_keeps
    import run_length
    design = fxrequest.without_tags(req)[0]["design"]
    blocks = design["blocks"]
    ins, times = [n for n, b in blocks.items() if b.get("type") == "Inport"], run_length.written(design)
    found, step = set().union(*times.values()), (req.get("hw") or {}).get("FixedStep")
    if not ins or not all(b.get("type") in fxrequest.LET_IN for b in blocks.values()) or len(found) > 1 or None in found or 0 in found or len({n in times for n in ins}) > 1:
        return None
    period = next(iter(found)) if found else 1
    if step is not None and fxrequest._number(step) != period:
        return None
    return str(reply_keeps._as_written(period, blocks))


def _constants(design, port):
    """the Constants without a sample time on the way to an Outport"""
    seen, todo = set(), [port]
    while todo:
        n = todo.pop()
        for x in design.get("lines") or ():
            if x.get("dst") == n and x.get("src") not in seen:
                seen.add(x.get("src"))
                todo.append(x.get("src"))
    return [n for n, b in design["blocks"].items() if n in seen and b.get("type") == "Constant" and str(b.get("SampleTime", "inf")).strip().lower() in ("inf", "-1", "")]


def _answered(design, port, period):
    """whether fxgraph answers the design once the period is written as the warning says"""
    import fxrequest
    timed = set(_constants(design, port)) | {n for n, b in design["blocks"].items() if b.get("type") == "Inport"}
    q = {"design": dict(design, blocks={n: dict(b, SampleTime=period) if n in timed else b for n, b in design["blocks"].items()})}
    shut, fxrequest.OPEN[0] = fxrequest.OPEN[0], True
    try:
        return port in fxrequest.let_in(q["design"])[1]
    finally:
        fxrequest.OPEN[0] = shut


def _quoted(name):
    """a name as MATLAB writes it: a quote in it is doubled, and nothing in it ends the line"""
    return "'%s'" % re.sub("[\\x00-\\x1f\\x85\\u2028\\u2029]", " ", name).replace("'", "''")


def warnings(req, once):
    """one line for each of the outputs in once. Every Constant is named: with the time at all of them the port has it, whatever stands between (recorded: Mux, Selector, Sum)"""
    import fxgraph_lib as G
    import fxrequest
    if not once:
        return []
    design, period, out = fxrequest.without_tags(req)[0]["design"], _period(req), []
    loose = any(b.get("type") == "Inport" and "SampleTime" not in b for b in design["blocks"].values())
    for k, n in enumerate(G.ordered_ports(req["design"]["blocks"], "Outport"), 1):
        if n not in once:
            continue
        by = [_quoted(x) for x in _constants(design, n)]
        said = "Outport %d %s is driven by constants alone: in Simulink its sample time is Inf%s, and it is logged once." % (k, _quoted(n), ", not %s" % period if period else "")
        if period and by:
            said += " If it must run at the period, write SampleTime %s at %s%s%s." % (period, "the Constant " + by[0] if len(by) == 1 else "every one of the Constants " + ", ".join(
                by[:-1]) + " and " + by[-1], ", and at every Inport" if loose else "", "" if _answered(design, n, period) else "; behind the blocks between, fxgraph does not answer that yet")
        out.append(said)
    return out


def _type(text):
    """fixdt(1,8,0) of 1,8,0 or int8"""
    m = re.fullmatch(r"\s*([01]),\s*(\d+),\s*(-?\d+)\s*", str(text))
    if m:
        return "fixdt(%s,%s,%s)" % m.groups()
    m = re.fullmatch(r"(u?)int(8|16|32|64)", str(text))
    return "fixdt(%d,%s,0)" % (not m[1], m[2]) if m else str(text) if re.fullmatch(r"fixdt\([^()]*\)|double|single|boolean", str(text)) else UNKNOWN


def _of_model(path, told):
    """the root ports of a model file; the type and the width of an output from told, the exporter's own list of what its check compares"""
    import xml.etree.ElementTree as X
    import zipfile
    with zipfile.ZipFile(path) as z:
        root = X.fromstring(z.read("simulink/systems/system_root.xml"))
    ports = {"Inport": [], "Outport": []}
    told = {x["root_block"]: x for x in told}
    for b in root.iter("Block"):
        kind = b.get("BlockType")
        if kind not in ports:
            continue
        p, name = {x.get("Name"): x.text for x in b.findall("P")}, b.get("Name")
        own = told.get(name, {})
        width = p.get("PortDimensions", "") if kind == "Inport" else str(own.get("width", ""))
        ports[kind].append({"number": int(p.get("Port", 1)), "name": name, "type": _type(p.get("OutDataTypeStr") if kind == "Inport" else own.get("type")),
                            "width": int(width) if width.isdigit() else UNKNOWN, "sample_time": p.get("SampleTime") or UNKNOWN})
    return ports


def _texts(row):
    return [x.replace("''", "'") for x in re.findall(r"'((?:[^']|'')*)'", row)]


def _of_script(text, blocks):
    """the root ports of a check script written by engine/fxany_script.py or engine/fxloop_script.py, or None. It builds them as b1, b2 and so on; the port numbers are the
    design's (fxregion_export.right_ports has compared them), so an input is named by its number, and an output by the name that the script itself prints"""
    call = text[:text.find("\nfunction ")] if "\nfunction " in text else text
    head = re.match(r"fx(any|loop)\('[^']*','([^']*)',", call)
    if not head:
        return None
    import fxgraph_lib as G
    ports, order, rows = {"Inport": [], "Outport": []}, {k: G.ordered_ports(blocks, k) for k in ("Inport", "Outport")}, re.findall(r"^ *(\{'b[0-9]+',.*\})(?:\}|, \.\.\.)", call, re.M)
    results = {}
    for m in re.finditer(r"\{'(b[0-9]+)','((?:[^']|'')*)','((?:[^']|'')*)',(?:'[^']*'|\[[^\]]*\])(?:,([0-9]+),'(once|every)')?\}", call):   # (many words stand in brackets, over several lines)
        results[m[1]] = (m[2].replace("''", "'"), _type(m[3]), int(m[4] or 1), m[5])
    step = head[2][:-2] if head[2].endswith(".0") else head[2]
    for r in rows:
        m = re.match(r"\{'(b([0-9]+))','(?:simulink/)?(Sources/In1|Sinks/Out1)',", r)
        if not m:
            continue
        kind, settings = "Inport" if "In1" in m[3] else "Outport", _texts(r[r.index("{", 1):])
        p = dict(zip(settings[::2], settings[1::2]))
        number = int(p.get("Port", len(ports[kind]) + 1))
        name = order[kind][number - 1]
        line = {"number": number, "name": name, "block": m[1]}
        if kind == "Inport":
            line.update(type=_type(p.get("OutDataTypeStr")), width=int(p["PortDimensions"]), sample_time=step)
        else:
            told, t, w, how = results.get(m[1], (None, UNKNOWN, UNKNOWN, None))
            line.update(type=t, width=w, sample_time="Inf" if how == "once" else step if how or head[1] == "loop" else UNKNOWN)
            if told != name:
                return None
        ports[kind].append(line)
    return ports if all(len(ports[k]) == len(order[k]) for k in ports) else None


def written(req, res, root):
    """{"port_warning", "ports", "ports_note"} of a finished export"""
    import fxgraph_lib as G
    import fxrequest
    out, folder = {}, os.path.join(root, str(req.get("out")))
    try:
        once = {n for n, says in fxrequest.logged_once(fxrequest.without_tags(req)[0]["design"]).items() if says == fxrequest.ONCE}
        said = warnings(req, once)
        if said:
            out["port_warning"] = said
    except (G.GraphError, KeyError, TypeError, ValueError):
        pass
    ports = None
    try:
        model = [f for f in res.get("files") or () if f.endswith(".slx")]
        if model:
            ports = _of_model(os.path.join(folder, model[0]), res["outputs"])
        elif "main.m" in (res.get("files") or ()):
            with open(os.path.join(folder, "main.m"), encoding="utf-8") as f:
                ports = _of_script(f.read(), req["design"]["blocks"])
    except (OSError, KeyError, IndexError, TypeError, ValueError, SyntaxError):   # (a model file that is no XML is a SyntaxError)
        ports = None
    if ports is None:
        out["ports"] = "not told: the ports of this form of script are not read"
        return out
    out["ports"] = {k: sorted(ports[t], key=lambda x: x["number"]) for k, t in (("inputs", "Inport"), ("outputs", "Outport"))}
    if any("block" in x for v in out["ports"].values() for x in v):
        out["ports_note"] = "the check script builds a model of its own and names its blocks b1, b2 and so on: block is the name there, name is the name in your design"
    return out
