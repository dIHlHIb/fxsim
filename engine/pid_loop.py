"""One Discrete PID Controller inside a feedback loop: drawn out in basic blocks (pid_parts.py), then answered by the rules for those.

This module holds the admission and no arithmetic. pid_loop_cells.csv lists the forms recorded in a loop; a form that is not in it is
refused by name. The one plant that pid_plant.py knows stays with fxpid.py, which is asked first."""
import csv
import struct
from pathlib import Path

import fxgraph_lib as G
from pid_alone import CONFLICT, LONGEST, SHORTEST, form, inner, plain, settings, shut, unanswered
from pid_dialog import BE, FE, TR, TYPES, Dialog, require
from pid_names import MIXED, every, single_gain_hint, type_field
from pid_regions import seconds

EXPORT = "A Discrete PID Controller in a loop with other blocks has simulation only."


def cells():
    with Path(__file__).with_name("pid_loop_cells.csv").open(newline="") as rows:
        return {tuple(r[:6]) for r in list(csv.reader(rows))[1:]}-shut()


def controllers(q):
    design = q.get("design") if isinstance(q, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict):
        return []
    return [n for n, b in blocks.items() if isinstance(b, dict) and b.get("type") in TYPES]


def in_loop(design, name):
    """Does the output of the block reach one of its inputs?"""
    ahead = {}
    for line in design["lines"]:
        if not isinstance(line, dict) or not all(isinstance(line.get(k), str) for k in ("src", "dst")):
            return False
        ahead.setdefault(line["src"], []).append(line["dst"])
    seen, todo = set(), [name]
    while todo:
        for n in ahead.get(todo.pop(), ()):
            if n == name:
                return True
            if n not in seen:
                seen.add(n)
                todo.append(n)
    return False


def candidate(q):
    names = controllers(q)
    return bool(names) and isinstance(q["design"].get("lines"), list) and any(in_loop(q["design"], n) for n in names)


def period(q, name):
    """The one rate of the design. The blocks that inherit take it from the Inports."""
    found = {}
    for n, b in q["design"]["blocks"].items():
        value = b.get("SampleTime", "-1")
        if str(value).strip() not in ("-1", "inf", "Inf"):
            found[n] = seconds(value, f"design.blocks.{n}.SampleTime")
    require(found, f"design.blocks.{name}.SampleTime", "a period, e.g. 0.01, here or at an Inport")
    step = (q.get("hw") or {}).get("FixedStep") if isinstance(q.get("hw"), dict) else None
    if step is not None and str(step).strip() != "auto":
        found["FixedStep"] = seconds(step, "hw.FixedStep")
    first = found.get(name, next(iter(found.values())))
    for n, value in found.items():
        require(value == first, "hw.FixedStep" if n == "FixedStep" and n not in q["design"]["blocks"] else f"design.blocks.{n}.SampleTime", f"the period of the controller, {float(first)}, or -1")
    return first


def written(q, source):
    """The fixed-point type that the block before the controller writes, or None."""
    kind = G.fc._type_key(q["design"]["blocks"][source].get("OutDataTypeStr", ""))
    return kind if isinstance(kind, tuple) and len(kind) == 3 else None


def admit(q, name, source):
    b = q["design"]["blocks"][name]
    d = Dialog(name, b)
    d.period = period(q, name)
    d.x, d.extended = d.grid or written(q, source), True
    d.library = d.grid is None and d.x is not None
    d.check(SHORTEST <= d.period <= LONGEST, "SampleTime", "a period from 0.001 to 1 second in a loop")
    d.check(d.c != "I", "Controller", "P, PI, PD or PID in a loop. For example, use PI with P=1, I=1, Forward Euler, Floor and no limits. This changes the controller")
    d.check(d.reset == "none", "ExternalReset", "none in a loop")
    d.check(not d.external, "InitialConditionSource", "internal in a loop")
    d.check(not d.ki_ts, "UseKiTs", "off in a loop")
    settings(d)
    row = form(d) if d.grid or d.library else form(d)[:5]+("double",)
    if d.library:
        d.check(d.fields or d.c in ("PI", "PD", "PID"), type_field(d), single_gain_hint(d, loop=True))
        d.check(d.x[0] == 1 and d.x[1] in (8, 16), type_field(d), f"{every()}, or an error of signed 16 bits such as fixdt(1,16,8); it is {G._tstr(d.x)}")
        rule = inner(d, cells(), "inside a loop", row in cells())
        if row in cells():
            plain(d, rule, cells(), "loop")
    if d.grid and d.fm in (BE, TR) and d.period != (1 if d.fm == BE else 2):
        row = row[:3]+("stop",)+row[4:]
        require(row in cells(), f"design.blocks.{name}.FilterMethod", f"{FE} for a filter in fixed point at this period")
        require(False, f"design.blocks.{name}.FilterMethod", f"{FE}: at this period Simulink stops at setup, the types inside the filter disagree",
                *CONFLICT.split())
    if row not in cells():
        unanswered(d, row, cells(), "inside a loop")
    return d


TYPED = ("Sum", "Gain", "Product", "MinMax", "Switch", "DataTypeConversion")


def in_double(q, name):
    """The design with double written at every block that would inherit it. Only where nothing but double can enter: then no rule of
    inheritance has a choice. The path for doubles reads identifiers only, so the blocks get such names; they are given back."""
    blocks = q["design"]["blocks"]
    fix = f"design.blocks.{name}.{str(blocks[name].get('Controller', 'PID'))[0]}GainOutDataTypeStr"
    new = {}
    for n, b in blocks.items():
        said = str(b.get("OutDataTypeStr", "Inherit"))
        if b.get("type") == "Inport":
            given = (q.get("inputs") or {}).get(n)
            require(isinstance(given, dict) and given.get("type") == "double" and said in ("double", "Inherit: auto", "Inherit"), fix,
                    f"{every()}, because {n} is not double")
        elif n != name:
            require(said == "double" or said.startswith("Inherit"), fix, f"{every()}, because {n} writes {said}")
        b = dict(b)
        if b.get("type") in TYPED:
            b["OutDataTypeStr"] = "double"
        new[n] = b
    return dict(q, design=dict(q["design"], blocks=new))


# Blocks that count samples and never read the period
TIMELESS = TYPED + ("Inport", "Outport", "Constant", "UnitDelay", "Delay", "Saturation", "Abs", "RelationalOperator", "LogicalOperator",
                    "CompareToConstant", "CompareToZero")


def by_samples(q):
    """The drawn controller holds its period in its constants. Where no other block reads the period, the design is asked at one second:
    the path for doubles has a list of periods for blocks that do."""
    blocks = q["design"]["blocks"]
    if any(b.get("type") not in TIMELESS for b in blocks.values()):
        return q
    new = {n: dict(b, SampleTime="1") if str(b.get("SampleTime", "-1")).strip() not in ("-1", "inf", "Inf") else b for n, b in blocks.items()}
    hw = {k: v for k, v in (q.get("hw") or {}).items() if k != "FixedStep"}
    return dict({k: v for k, v in q.items() if k != "hw"}, design=dict(q["design"], blocks=new), **({"hw": hw} if hw else {}))


def plain_names(q):
    """(the request with identifiers for names, {identifier: name})"""
    short = {n: "b%d" % i for i, n in enumerate(q["design"]["blocks"])}
    design = dict(blocks={short[n]: b for n, b in q["design"]["blocks"].items()},
                  lines=[dict(x, src=short[x["src"]], dst=short[x["dst"]]) for x in q["design"]["lines"]])
    new = dict(q, design=design, inputs={short[n]: v for n, v in q["inputs"].items()})
    if isinstance(q.get("outputs"), list):
        new["outputs"] = [short.get(n, n) for n in q["outputs"]]
    return new, {v: k for k, v in short.items()}


def names_back(result, names):
    for key in ("outputs", "compiled_types", "compiled_port_types", "assumed_defaults", "parameter_quantization"):
        part = result.get(key)
        if isinstance(part, dict):
            result[key] = {names.get(k.split(".")[0], k.split(".")[0])+k[len(k.split(".")[0]):]: v for k, v in part.items()}


def signal(result, n, name, d):
    """The error must arrive in the arithmetic that the admission assumed."""
    text = str(result["compiled_types"].get(n))
    where = f"design.blocks.{name}.{type_field(d)}"
    if d.library:
        require(G.fc._type_key(text) == d.x, where, f"{every()}: the input is {text}")
        return
    if d.grid is None:
        require(text == "double", where, f"{every()}: the input is {text}, and only a double loop was "
                "recorded with inherited types")
        return
    t = G.fc._named_type(text)
    require(t is not None and t[0] == 1 and t[1] in (8, 16, 32), where, f"an input of signed 8, 16 or 32 bits; it is {text}")


def samples(out):
    if "hex" in out:
        return [struct.unpack(">d", bytes.fromhex(h))[0] for h in out["hex"]]
    return out["ints"] if "ints" in out else out["vals"]


def watched_ports(whole, ends):
    """The path for doubles gives only what Outports show: two more of them, for the check at the end."""
    blocks, lines, extra = dict(whole["design"]["blocks"]), list(whole["design"]["lines"]), []
    for n in ends:
        port = n+"_seen"
        while port in blocks:
            port += "_"
        blocks[port] = dict(type="Outport")
        lines.append(dict(src=n, sport=1, dst=port, dport=1))
        extra.append(port)
    return dict(whole, design=dict(blocks=blocks, lines=lines)), extra


def same(d, result, source, name, error, given):
    """The drawn blocks and the controller's own rule must give one word at every tick, and every branch it took must be recorded."""
    import pid_branches
    if d.grid:
        d.x = G.fc._named_type(str(result["compiled_types"][source]))     # (the error that did arrive)
    rule = pid_branches.watched(d)
    require([rule.advance(x) for x in error] == given, f"design.blocks.{name}", "another design: here the controller drawn out in basic blocks and its own rule disagree")
    pid_branches.check(d, rule.watch.seen)


def answer(q, established, resolve):
    names = controllers(q)
    require(len(names) == 1, "design.blocks", "one Discrete PID Controller: two of them in one design were not compared with Simulink")
    name, = names
    into = [x for x in q["design"]["lines"] if x["dst"] == name]
    require(len(into) == 1 and str(into[0].get("dport", 1)) == "1", f"design.blocks.{name}", "one input, the error")
    require(all(str(x.get("sport", 1)) == "1" for x in q["design"]["lines"] if x["src"] == name), f"design.blocks.{name}", "output 1 only")
    require(not q.get("diagnostics"), "diagnostics", "false: the rule that answers this design counts no overflows")
    require("stop_time" not in q, "stop_time", "removal, use nsteps")
    if isinstance(q.get("outputs"), list):   # (looked at before the controller is drawn out: its parts have names of their own)
        for x in q["outputs"]:
            if not isinstance(x, str):
                raise G.GraphError("BAD_PARAM", "outputs", "outports, all, or a list of block names")
            if x.split("[")[0] not in q["design"]["blocks"] and x not in q["design"]["blocks"]:
                raise G.GraphError("BAD_PARAM", "outputs", "unknown block %r" % x)
    hw = q.get("hw") or {}
    require(isinstance(hw, dict) and str(hw.get("ProdHWDeviceType", "Intel->x86-64 (Windows64)")) == "Intel->x86-64 (Windows64)",
            "hw.ProdHWDeviceType", "Intel->x86-64 (Windows64)")
    whole, back, short = q, None, {}
    source = into[0]["src"]
    mixed = MIXED in q["design"]["blocks"][name]
    require(not mixed or written(q, source), f"design.blocks.{source}.OutDataTypeStr", "a written type such as fixdt(1,16,8), since the controller writes some of its types")
    if q["design"]["blocks"][name].get("Precision", "Inherit") == "Inherit" and not written(q, source):
        whole = in_double(q, name)     # (first: what is not double is refused for that, not as a form in double)
    d = admit(q, name, source)
    import pid_parts
    design, parts = pid_parts.expand(whole["design"], name, d)
    whole = dict(whole, design=design)
    if not d.grid and not d.library:
        whole, back = plain_names(by_samples(whole))
        short = {v: k for k, v in back.items()}
    drawn = set(parts.blocks)
    # The error and the output of the controller are read too, for the check at the end.
    asked, seen = whole.get("outputs", "outports"), [source, name]
    if back:
        whole, seen = watched_ports(whole, [short[n] for n in (source, name)])
        if isinstance(asked, list):
            whole = dict(whole, outputs=asked+seen)
    elif asked == "outports":
        asked = [n for n, b in whole["design"]["blocks"].items() if b.get("type") == "Outport"]
    if not back and isinstance(asked, list):
        whole = dict(whole, outputs=asked+[n for n in seen if n not in asked])
    try:
        try:
            result = established(whole)
        except G.GraphError as refusal:
            result = resolve(whole, refusal)
    except G.GraphError as last:
        at = str(last.where).split(".")
        if back and len(at) > 2:
            at[2] = back.get(at[2], at[2])
            last.where = ".".join(at)
        if len(at) > 2 and at[2] in drawn | {name}:
            raise G.GraphError(last.code, f"design.blocks.{name}", "with the controller drawn out in basic blocks: "+last.message) from None
        raise
    rows = [samples(result["outputs"].pop(n) if back else result["outputs"][n]) for n in seen]
    if back:
        for part in ("compiled_types", "compiled_port_types"):
            for n in seen:
                (result.get(part) or {}).pop(n, None)
        names_back(result, back)
        if d.period != 1:   # (asked at one second, by_samples: the true times are those of the period this rule has read, in whatever way it is written)
            import fxclock
            for n, row in result["outputs"].items():
                row.pop("t", None)
                row.pop("period", None)
                if n not in (result.get("simulink_logs_once") or ()):
                    row["t"] = fxclock.stamps(float(d.period), next(len(row[k]) for k in ("hex", "ints", "bool", "vals") if isinstance(row.get(k), list)))
    signal(result, source, name, d)
    same(d, result, source, name, *rows)
    if not back and isinstance(asked, list):
        result["outputs"] = {n: v for n, v in result["outputs"].items() if n in asked}
    for key in ("outputs", "compiled_types", "compiled_port_types", "assumed_defaults", "parameter_quantization"):
        part = result.get(key)
        if isinstance(part, dict):
            result[key] = {k: v for k, v in part.items() if k.split(".")[0].split("[")[0] not in drawn | ({name} if key != "outputs" and key != "compiled_types" else set())}
    result.setdefault("parameter_quantization", {}).update(parts.notes)
    if isinstance(result.get("overflow"), list):
        result["overflow"] = [dict(e, block=name) if e.get("block") in drawn else e for e in result["overflow"]]
    if isinstance(result.get("metrics"), dict) and "nblocks" in result["metrics"]:
        result["metrics"]["nblocks"] = len(q["design"]["blocks"])
    result.pop("_form", None)
    result["export"] = dict(possible=False, code="UNSUPPORTED", where="design.blocks."+name, message=EXPORT)
    return result
