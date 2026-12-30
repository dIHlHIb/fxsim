"""Graph boundary for one discrete controller, its synchronous sources and one observer."""
import re
from types import SimpleNamespace

import fxgraph_lib as G
from pid_dialog import Dialog, HOST, require
from pid_regions import admit, seconds
from pid_step import Controller


def fields(mapping, allowed, where):
    for k in mapping:
        require(k in allowed, where+k, "removal")


def target(q):
    fields(q, G.REQUEST_FIELDS, "")
    require(q.get("engine", "auto") in ("auto", "python"), "engine", "auto or python")
    require(type(q.get("diagnostics", False)) is bool or q.get("diagnostics") == "optional",
            "diagnostics", "true, false or optional")
    require(q.get("cost", False) is False, "cost", "false")
    require("stop_time" not in q, "stop_time", "removal, use nsteps")
    hw = q.get("hw", {})
    require(isinstance(hw, dict), "hw", "an object or omission")
    defaults = dict(ProdHWDeviceType=HOST, SolverMode="SingleTasking", Solver="FixedStepDiscrete",
                    SolverType="Fixed-step", EnableFixedStepZeroCrossing="off",
                    IntegerOverflowMsg="warning", IntegerSaturationMsg="warning", ParameterOverflowMsg="error")
    fields(hw, set(defaults) | {"FixedStep"}, "hw.")
    for key, v in defaults.items():
        require(hw.get(key, v) == v, "hw."+key, v)
    return hw


def wiring(design, name):
    fields(design, ("blocks", "lines"), "design.")
    blocks, lines = design["blocks"], design.get("lines")
    require(isinstance(lines, list), "design.lines", "a list of one-based connections")
    require(3 <= len(blocks) <= 6, "design.blocks", "one controller, one Outport and 1..4 scalar Inports without feedback")
    for n, b in blocks.items():
        where = "design.blocks."+n+"."
        require(n.strip() and n == n.strip() and not re.search(r"[\x00-\x1f\x7f]|\[[0-9, ]*\]$", n),
                "design.blocks", "nonempty scalar block names without indices or control characters")
        if n == name:
            continue
        require(isinstance(b, dict) and b.get("type") in ("Inport", "Outport"), where+"type",
                "a direct Inport or Outport beside one controller (feedback wiring is outside the recorded region)")
        fields(b, ("type", "Port", "PortDimensions", "OutDataTypeStr", "SampleTime"), where)
        require(b.get("PortDimensions", "-1") in ("-1", "1"), where+"PortDimensions", "1 or -1")
        if "Port" in b:
            require(isinstance(b["Port"], str) and len(b["Port"]) <= 3, where+"Port", "a quoted port number")
    inputs = G.ordered_ports(blocks, "Inport")
    outputs = G.ordered_ports(blocks, "Outport")
    require(len(outputs) == 1, "design.blocks", "one Outport on controller output 1")
    y, ports, observed = outputs[0], {}, False
    for i, line in enumerate(lines):
        at = f"design.lines[{i}]"
        require(isinstance(line, dict), at, "a connection with src and dst")
        fields(line, ("src", "dst", "sport", "dport"), at+".")
        src, dst = line.get("src"), line.get("dst")
        sp, dp = line.get("sport", 1), line.get("dport", 1)
        require(type(sp) is int and sp == 1, at+".sport", "1")
        require(type(dp) is int and dp > 0, at+".dport", "a positive integer")
        if src == name:
            require(dst == y and dp == 1 and not observed, at, "one wire to Outport port 1")
            observed = True
        else:
            require(src in inputs and dst == name, at, "a direct Inport to controller wire")
            require(dp not in ports, at+".dport", "one driver per input")
            ports[dp] = src
    require(observed and set(ports.values()) == set(inputs) and len(inputs) == len(ports),
            "design.lines", "one distinct Inport per controller input and a wired Outport")
    return inputs, y, ports


def period(blocks, name, inputs, hw):
    clocks = {}
    for n, b in blocks.items():
        path = f"design.blocks.{n}.SampleTime"
        value = seconds(b.get("SampleTime", "-1"), path)
        if value != -1:
            require(value > 0, path, "a positive period such as 0.125 or -1 to inherit")
            clocks[n] = value
    sources = [n for n in inputs if n in clocks]
    require(sources, f"design.blocks.{inputs[0] if inputs else name}.SampleTime",
            "a resolved source period such as 0.125")
    t = clocks[sources[0]]
    for n, val in clocks.items():
        require(val == t, f"design.blocks.{n}.SampleTime", f"the source period {float(t)} or -1")
    if "FixedStep" in hw:
        require(seconds(hw["FixedStep"], "hw.FixedStep") == t, "hw.FixedStep", f"the source period {float(t)}")
    return t


def answer(q, name, read_inputs, max_work):
    hw = target(q)
    design = q["design"]
    blocks = design["blocks"]
    plant = None
    if any(isinstance(b, dict) and n != name and b.get("type") not in ("Inport", "Outport")
           for n, b in blocks.items()):
        from pid_plant import Plant
        plant = Plant(design, name)
    inputs, y, ports = wiring(plant.core if plant else design, name)
    t = period(blocks, name, inputs, hw)
    d = Dialog(name, blocks[name])
    require(set(ports) == set(range(1, len(d.ports)+1)), "design.lines",
            "one wire per port in order ("+", ".join(d.ports)+
            f") for ExternalReset={d.reset} and InitialConditionSource={d.b['InitialConditionSource']}")
    role = {key: ports[i] for i, key in enumerate(d.ports, 1)}
    types, signals, length = read_inputs(q, SimpleNamespace(inports=inputs, multirate=False))
    for n in inputs:
        grid = types[n]
        require(grid != G.BOOL and 2 <= grid[1] <= 64 and -6 <= grid[2] <= grid[1]+8,
                "inputs."+n, "binary-point words of width W=2..64, fl=-6..W+8")
        declared = ("Inherit: auto", G._tstr(grid))
        if grid in ((1, 16, 0), (1, 32, 0)):
            declared += (f"int{grid[1]}",)
        require(blocks[n].get("OutDataTypeStr", "Inherit: auto") in declared,
                f"design.blocks.{n}.OutDataTypeStr", "Inherit: auto or "+G._tstr(grid))
    require(blocks[y].get("OutDataTypeStr", "Inherit: auto") == "Inherit: auto",
            f"design.blocks.{y}.OutDataTypeStr", "Inherit: auto")
    ticks = q.get("nsteps", length)
    require(type(ticks) is int and 1 <= ticks <= min(G.MAX_STEPS, length) and ticks*len(blocks) <= max_work,
            "nsteps", "a positive prefix within the sample count and engine work limits")
    want = q.get("outputs", "outports")
    wanted = [y] if want == "outports" else list(blocks) if want == "all" else want
    require(isinstance(wanted, list) and wanted and all(isinstance(k, str) and k in blocks for k in wanted),
            "outputs", "outports, all or a list of wired block names")

    data = {k: signals[n] for k, n in role.items()}
    if plant:
        plant.prepare(types)
    ports_ = {k: types[n] for k, n in role.items()}

    def wide():
        """The wider table reads the block alone, without reset and with its start values written inside."""
        import pid_alone
        import pid_branches
        d = Dialog(name, blocks[name])
        s, w, f = ports_["x"]
        if s and 6 <= w <= 32 and not pid_alone.recorded_plain(d, (s, w, f), "alone"):
            require(0 <= f <= w+2, f"inputs.{role['x']}.fl", f"0 to {w+2} fractional bits for this input of {w} bits, for example {w//2}; it has {f}. "
                                                            "Scale its samples, and a type written at the Inport, together with it")
        pid_alone.admit(d, t, ports_)
        return d, "alone", pid_branches.watched(d)

    def run(pid):
        words = []
        for i in range(ticks):
            controls = {k.lower(): data[k][i] for k in d.ports[1:]}
            words.append(pid.advance(data["x"][i], **controls))
        return words

    alone = not plant and len(d.ports) == 1 and not d.ki_ts
    try:
        d.check(not d.fields, next(iter(d.fields), ""), "all type fields on one type in a design with a reset, a start value from outside or this plant")
        d.start_within_limits(True)
        admission = admit(d, t, ports_, data, plant)
        pid = Controller(d)
    except G.GraphError as error:
        if error.code != "UNSUPPORTED" or not alone:
            raise
        try:
            d, admission, pid = wide()
        except G.GraphError as wider:
            # Where only the form is missing from the table, the first refusal says more: it names a value or a period that is answered.
            raise (error if wider.where.endswith(".Controller") else wider) from None
    words = None
    if not plant:
        try:
            words = run(pid)
        except G.GraphError as error:
            # The library's PI with P and I at 1: two readings of the constant between the units part at this tick, and the older rule stops.
            # The recordings inside the fence of pid_alone.py settle which one it is.
            if error.code != "UNSUPPORTED" or not alone or admission == "alone":
                raise
            try:
                d, admission, pid = wide()
            except G.GraphError:
                raise error from None
            words = run(pid)
    types[name] = pid.grid
    if plant:
        signals[y] = plant.run(pid, data, ticks, signals)
        types[y] = types[plant.sensor]
    else:
        signals[name] = signals[y] = words
        types[y] = pid.grid
        if admission == "alone":
            import pid_branches
            pid_branches.check(d, pid.watch.seen)
    compiled = {n: G._tstr(g) for n, g in types.items()}
    if pid.slope:
        compiled[name] = compiled[y] = pid.type_text()
    outputs = {n: dict(type=compiled[n], s=types[n][0], wl=types[n][1], fl=types[n][2],
                       ints=signals[n][:ticks]) for n in wanted}
    if pid.slope:
        for out in outputs.values():
            if out["type"] == pid.type_text():
                out.update(slope=str(pid.slope), bias="0")
    res = dict(status="ok", pid_region=admission, compiled_types=compiled, compiled_port_types={}, parameter_quantization=pid.notes,
               outputs=outputs, hw={"ProdHWDeviceType": HOST, **hw}, hw_default=not hw,
               metrics=dict(engine="python", nblocks=len(blocks), nsteps=ticks))
    if q.get("diagnostics"):
        res["diagnostics"] = pid.diagnostics(name, signals[name])
    return res
