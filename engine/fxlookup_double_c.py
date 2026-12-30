"""Forced-C plans for two recorded, single-rate lookup graphs with a back-propagated double result."""
from functools import lru_cache
from fractions import Fraction
import json
import math
import re
import os
import struct

import fxfloatsim as F
import fxgraph_lib as G


@lru_cache(maxsize=1)
def domain():
    with open(os.path.join(os.path.dirname(__file__), 'lookup_double_c_domain.json'), 'rb') as stream:
        data = json.loads(stream.read())
    return {family: {(hw, tuple(t), table, method, extrap, size, cast)
                     for hw, t, table, method, extrap, size, cast in rows}
            for family, rows in data.items()}


def defaults_only(block, allowed):
    defaults = F.lib_defaults(block['type'])
    return all(k == 'type' or k in allowed or
               (k in defaults and str(v).strip() == str(defaults[k]).strip())
               for k, v in block.items())


def _on_grid(values, t):
    return all((Fraction(v) * Fraction(2) ** t[2]).denominator == 1 for v in values)


def terminal_layout(design, ins):
    """A single dialog lookup with fixed inputs and table, directly driving automatic Outports."""
    if set(design) != {"blocks", "lines"}:
        return None
    blocks = design["blocks"]
    tables = [k for k, b in blocks.items() if b["type"] in ("Lookup1D", "Lookup2D")]
    if len(tables) != 1:
        return None
    name = tables[0]
    block = blocks[name]
    dims = 1 if block["type"] == "Lookup1D" else 2
    outputs = {k for k, b in blocks.items() if b["type"] == "Outport"}
    if not outputs or set(blocks) != set(ins) | outputs | {name}:
        return None
    #
    if (any(not defaults_only(blocks[k], {"SampleTime", "Port"}) or
            str(blocks[k].get("SampleTime", "-1")).strip() not in ("1", "-1") for k in ins)
            or any(not defaults_only(blocks[k], {"Port"}) for k in outputs)):
        return None
    fields = {"OutDataTypeStr", "TableDataTypeStr", "Table", "InterpMethod", "ExtrapMethod",
              "InputSameDT", "InternalRulePriority", "IntermediateResultsDataTypeStr", "UseLastTableValue"}
    fields.update("BreakpointsForDimension%d" % i for i in range(1, dims + 1))
    # a 1-D table with RndMeth or saturation written: the double
    # result reads neither (native BPEXIT_1). Taken only with a table and breakpoints exact in their types (below)
    written = False
    if dims == 1:
        fields.update(("RndMeth", "SaturateOnIntegerOverflow"))
        written = not defaults_only({k: v for k, v in block.items() if k in (
            "type", "RndMeth", "SaturateOnIntegerOverflow")}, set())
        if str(block.get("RndMeth", "Floor")).strip() not in (
                "Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest") or \
                str(block.get("SaturateOnIntegerOverflow", "off")).strip() not in ("on", "off"):
            return None
    if (not defaults_only(block, fields) or block.get("OutDataTypeStr") != F.BACKPROP
            or block.get("ExtrapMethod") != "Clip" or block.get("UseLastTableValue", "off") != "off"
            or block.get("InputSameDT", "on") not in ("on", "off")
            or block.get("InternalRulePriority", "Speed") not in ("Speed", "Precision")
            or block.get("IntermediateResultsDataTypeStr", "Inherit: Same as output") != "Inherit: Same as output"):
        return None
    method = block.get("InterpMethod", "Linear point-slope")
    tt = F.parse_type(block.get("TableDataTypeStr", "Inherit: Same as output"))
    xts = {t for t, _ in ins.values()}
    if len(xts) != 1 or not isinstance(tt, tuple):
        return None
    xt = next(iter(xts))
    if not isinstance(xt, tuple):
        return None
    outside = F._fixed_table_double_outside(xt, tt, method, "Clip", "off")
    if outside and (dims != 1 or F._fixed_table_double_outside(xt, tt, method, "Clip", "off", wide="direct")):
        return None
    if outside or written:
        try:
            if not (_on_grid(F.fixed_lookup_vector(block["Table"], name), tt)
                    and _on_grid(F.fixed_lookup_vector(block["BreakpointsForDimension1"], name), xt)):
                return None
        except (F.FloatError, KeyError, ValueError, TypeError):
            return None
    sources = {}
    connected = set()
    for edge in design["lines"]:
        src, dst = edge["src"], edge["dst"]
        port = int(edge.get("dport", 1))
        if int(edge.get("sport", 1)) != 1:
            return None
        if src in ins and dst == name and port not in sources:
            sources[port] = src
        elif src == name and dst in outputs and port == 1 and dst not in connected:
            connected.add(dst)
        else:
            return None
    if set(sources) != set(range(1, dims + 1)) or set(sources.values()) != set(ins) or outputs != connected:
        return None
    return name, [sources[i] for i in range(1, dims + 1)], sorted(outputs), xt, tt


def warning_free(design, ins):
    """ True when Simulink gives no overflow and no parameter warning for the layout of
    terminal_layout: the result is double, so no step can overflow, and the table and breakpoints are exact in their
    types. Native: BPEXIT_1, 39 1-D designs, and G14_isd0, two input types: none prints a warning. Otherwise False: not
    evaluated."""
    layout = terminal_layout(design, ins)
    if layout is None:
        return False
    name, order, _outs, _t, tt = layout
    types = [ins[k][0] for k in order]
    if len(order) == 2 and types[0] == types[1]:
        return False   # one input type: one native record only
    block = design["blocks"][name]
    try:
        return _on_grid(F.terminal_values(block["Table"], len(order), name)[0], tt) and all(
            _on_grid(F.fixed_lookup_vector(block["BreakpointsForDimension%d" % i], name), t)
            for i, t in enumerate(types, 1))
    except (F.FloatError, KeyError, ValueError, TypeError):
        return False


def terminal_run(layout, design, ins, n):
    name, sources, outputs, xt, tt = layout
    block = design["blocks"][name]
    where = "design.blocks." + name
    values, shape = F.terminal_values(block["Table"], len(sources), where + ".Table")
    if any(size > 4096 for size in shape) or len(values) > 65536:
        return None
    axes = []
    for i, size in enumerate(shape, 1):
        key = "BreakpointsForDimension%d" % i
        raw = F.fixed_lookup_vector(block[key], where + "." + key)
        words = [F._q_param(v, xt, where, loc=F._loc(where + "." + key, j, size)) for j, v in enumerate(raw)]
        if len(words) != size or any(a >= b for a, b in zip(words, words[1:])):
            raise F.FloatError("BAD_PARAM", where + "." + key, "breakpoints must match the table and strictly increase")
        axes.append(words)
    table = [math.ldexp(F._q_param(v, tt, where, loc=F._loc(where + ".Table", j, len(values))), -tt[2])
             for j, v in enumerate(values)]
    mode = ("Linear point-slope", "Flat", "Nearest").index(block.get("InterpMethod", "Linear point-slope"))
    payload = bytearray(struct.pack("=4i", mode, n, shape[0], shape[1] if len(shape) == 2 else 1))
    for axis in axes:
        payload.extend(struct.pack("=%dq" % len(axis), *axis))
    payload.extend(struct.pack("=%dd" % len(table), *table))
    for source in sources:
        payload.extend(struct.pack("=%dq" % n, *ins[source][1][:n]))
    try:
        import subprocess
        run = subprocess.run([G.CORE, "--terminal-lookup"], input=payload, capture_output=True)
    except OSError as exc:
        raise F.FloatError("CORE_UNAVAILABLE", "engine", str(exc)) from exc
    if run.returncode or len(run.stdout) != 8 * n:
        raise F.FloatError("CORE_UNAVAILABLE", "engine", "C lookup returned an incomplete double trace")
    trace = list(struct.unpack("=%dd" % n, run.stdout))
    types = {k: xt for k in sources}
    types.update({k: F.DOUBLE for k in [name, *outputs]})
    return {k: (F.DOUBLE, trace) for k in outputs}, types


def terminal_exit(design, types, hw):
    """ (table, its sources by port, Outports, table type or None) of one 2-D / 3-D
    lookup table typed by back propagation, fed by root Inports of period 1 and driving one or two automatic Outports:
    the result is double; else None. The gate reads settings and types, and that every
    parameter fits its type; no recorded value. Native: 20 designs of
    lut_g1235_native/g14 and the 48 of the separate set, all equal. Span of those records: every input fixdt of 6 to
    32 bits, fraction 0 to the word, of one type or (InputSameDT off) of several; table fixdt of 6 to 32 bits,
    fraction 0 to one below the word (signed: to the word), or 'Same as output' (double); 2 to 5 points per dimension; Linear point-slope,
    Flat or Nearest; Clip; UseLastTableValue, every rounding, saturation; intermediate 'Same as output' or the internal
    rule; x86-64 host or ASIC / FPGA. The spellings are those of the records."""
    blocks = design["blocks"]
    tables = [k for k, b in blocks.items() if b.get("type") in ("Lookup2D", "LookupND")]
    outputs = [k for k, b in blocks.items() if b.get("type") == "Outport"]
    if len(tables) != 1 or not 1 <= len(outputs) <= 2 or set(design) != {"blocks", "lines"}:
        return None
    name = tables[0]
    block = blocks[name]
    # a 2-D table may be written as LookupND with NumberOfTableDimensions 2 (42 blind designs, all equal)
    dims = 2 if block["type"] == "Lookup2D" or str(block.get("NumberOfTableDimensions", "3")).strip() == "2" else 3
    if len(blocks) != dims + 1 + len(outputs) or str(block.get("OutDataTypeStr", "")).strip() != F.BACKPROP or \
            any(b["type"] == "Inport" and (not defaults_only(b, {"SampleTime", "Port"}) or
                                           str(b.get("SampleTime", "-1")).strip() not in ("1", "-1"))
                for b in blocks.values()) or any(not defaults_only(blocks[o], {"Port"}) for o in outputs):
        return None
    sources, driven = {}, []
    for edge in design["lines"]:
        src, dst, port = edge["src"], edge["dst"], int(edge.get("dport", 1))
        if str(edge.get("sport", 1)) != "1":
            return None
        if dst == name and blocks[src]["type"] == "Inport" and port not in sources:
            sources[port] = src
        elif src == name and dst in outputs and port == 1 and dst not in driven:
            driven.append(dst)
        else:
            return None
    if set(driven) != set(outputs) or set(sources) != set(range(1, dims + 1)) or len(set(sources.values())) != dims:
        return None
    hw = hw if isinstance(hw, dict) else {}
    recorded = dict({k: v[0] for k, v in G.HW_RECORDED.items() if v}, ParameterOverflowMsg=G.PARAM_OVERFLOW_DEFAULT,
                    SolverMode="SingleTasking")
    if hw.get("ProdHWDeviceType", "Intel->x86-64 (Windows64)") not in (
            "Intel->x86-64 (Windows64)", "ASIC/FPGA", "ASIC/FPGA->ASIC/FPGA") or G.fixed_step(hw) not in (None, 1) or \
            any(k not in ("ProdHWDeviceType", "FixedStep") and str(v).strip() != recorded.get(k) for k, v in hw.items()):
        return None
    choice = {"InterpMethod": ("Linear point-slope", "Flat", "Nearest"), "ExtrapMethod": ("Clip",),
              "UseLastTableValue": ("on", "off"), "SaturateOnIntegerOverflow": ("on", "off"),
              "RndMeth": ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest"),
              "InputSameDT": ("on", "off"),
              "IntermediateResultsDataTypeStr": ("Inherit: Same as output", F.INHERIT_RULE)}
    if str(block.get("ExtrapMethod", "Linear")).strip() != "Clip":
        return None
    library = dict(F.lib_defaults(block["type"]), **F.LOOKUP_FIXED)
    library.update(NumberOfTableDimensions=str(dims), SampleTime="-1", **{
        "BreakpointsForDimension%d%s" % (d, key): value for d in range(1, dims + 1) for key, value in (
            ("DataTypeStr", "Inherit: Same as corresponding input"), ("Source", "Dialog"), ("FirstPoint", "1"),
            ("Spacing", "1"), ("Min", "[]"), ("Max", "[]"))})
    points = ["BreakpointsForDimension%d" % d for d in range(1, dims + 1)]
    for key, value in block.items():
        text = str(value).strip()
        if key in choice:
            if text not in choice[key]:
                return None
        elif key not in ("type", "OutDataTypeStr", "TableDataTypeStr", "Table", *points) and (
                key not in library or text != str(library[key]).strip()):
            return None
    kinds = [types.get(sources[d]) for d in range(1, dims + 1)]
    if any(not isinstance(t, tuple) or not (6 <= t[1] <= 32 and 0 <= t[2] <= t[1]) for t in kinds) or (
            len(set(kinds)) > 1 and str(block.get("InputSameDT", "on")).strip() != "off"):
        return None   # (with InputSameDT on Simulink stops at different input types)
    text, table_type = str(block.get("TableDataTypeStr", "Inherit: Same as output")), None
    if text != "Inherit: Same as output":
        if not re.fullmatch(r"fixdt\([01],\d+,\d+\)", text):
            return None
        table_type = F.parse_type(text)
        if not (6 <= table_type[1] <= 32 and 0 <= table_type[2] < table_type[1] + table_type[0]):
            return None
    number = r"-?\d+(?:\.\d+)?(?:e[-+]?\d+)?"
    row = r"\[%s(?: %s)*\]" % (number, number)
    if any(not re.fullmatch(row, str(block.get(k, ""))) for k in points) or not re.fullmatch(
            r"reshape\(%s, ?\[%s\]\)" % (row, " ".join(["[2-5]"] * dims)), str(block.get("Table", ""))):
        return None
    try:   # a parameter outside its type, or breakpoints that do not match or increase: the earlier refusal stands
        values, shape = F.terminal_values(block["Table"], dims, name)
        for v in values if table_type else ():
            F._q_param(v, table_type, name)
        for key, kind, size in zip(points, kinds, shape):
            row = [F._q_param(v, kind, name) for v in F.fixed_lookup_vector(block[key], name)]
            if len(row) != size or any(a >= b for a, b in zip(row, row[1:])):
                return None
    except (F.FloatError, ValueError, OverflowError):
        return None
    return name, [sources[d] for d in range(1, dims + 1)], sorted(outputs), table_type


def terminal_exit_request(req):
    """Whether a request is such a design (fxgraph: a listed recorded design on engine c; fxexport: 3-D tables)."""
    try:
        return terminal_exit(req["design"], {k: tuple(v[f] for f in ("s", "wl", "fl")) for k, v in
                                             req["inputs"].items()}, req.get("hw")) is not None
    except (KeyError, TypeError, ValueError, AttributeError, F.FloatError, G.GraphError):
        return False


def exit_run(parts, design, ins, n, core):
    """({Outport: (double, values)}, compiled types, exact) of a terminal_exit design: the table rounded into its own
    type, each breakpoint into its input's; then in double, dimension 1 first, a + f * (b - a); Flat the lower point,
    Nearest the upper one on a tie. exact: no parameter needed rounding. core: the C core computes the values."""
    name, sources, outputs, tt = parts
    block, where, dims = design["blocks"][name], "design.blocks." + name, len(sources)
    raw, shape = F.terminal_values(block["Table"], dims, where + ".Table")
    table = raw if tt is None else [
        math.ldexp(F._q_param(v, tt, where, loc=F._loc(where + ".Table", j, len(raw))), -tt[2]) for j, v in enumerate(raw)]
    exact, words = table == raw, []
    for d, src in enumerate(sources, 1):
        key, t = "%s.BreakpointsForDimension%d" % (where, d), ins[src][0]
        raw = F.fixed_lookup_vector(block["BreakpointsForDimension%d" % d], key)
        row = [F._q_param(v, t, where, loc=F._loc(key, j, len(raw))) for j, v in enumerate(raw)]
        if len(row) != shape[d - 1] or any(a >= b for a, b in zip(row, row[1:])):
            raise F.FloatError("BAD_PARAM", key, "breakpoints must match the table and strictly increase")
        exact = exact and [math.ldexp(w, -t[2]) for w in row] == raw
        words.append(row)
    kinds = [ins[src][0] for src in sources]
    axes = [[math.ldexp(w, -t[2]) for w in row] for row, t in zip(words, kinds)]
    method = str(block.get("InterpMethod", "Linear point-slope")).strip()
    last = str(block.get("UseLastTableValue", "off")).strip()
    values = [F._lk_eval([F.to_float(ins[src][1][k], t, F.DOUBLE) for src, t in zip(sources, kinds)], axes, table, shape,
                         method, "Clip", last, lambda v: v, None, k) for k in range(n)]
    if core:
        same = _exit_core([ins[src][1][:n] for src in sources], kinds, words, axes, table, shape, method,
                          last == "on")
        if [F.bits(v, F.DOUBLE) for v in same] != [F.bits(v, F.DOUBLE) for v in values]:
            raise F.FloatError("CORE_FAILED", "engine", "the C core's lookup trace differs from the reference")
        values = same
    types = {src: ins[src][0] for src in sources}
    types.update({k: F.DOUBLE for k in [name, *outputs]})
    return {o: (F.DOUBLE, values) for o in outputs}, types, exact


def _core_call(flag, payload, n):
    try:
        import subprocess
        run = subprocess.run([G.CORE, flag], input=bytes(payload), capture_output=True)
    except OSError as exc:
        raise F.FloatError("CORE_UNAVAILABLE", "engine", str(exc)) from exc
    if run.returncode or len(run.stdout) != 8 * n:
        raise F.FloatError("CORE_UNAVAILABLE", "engine", "the C core did not return the lookup trace")
    return list(struct.unpack("=%dd" % n, run.stdout))


def _exit_core(inputs, kinds, words, axes, table, shape, method, last):
    """The same values from the C core, by its two existing programs. --terminal-lookup finds the cell of every input: per
    dimension a 1-D table of the numbers 0, 1, 2 ... with the design's own breakpoints, Flat or Nearest. For the linear
    method --float-plan then gets, per step, each input with its cell's two breakpoints and the 4 or 8 table values of
    the cell, and computes the fractions and the interpolation. Python only reads the table at the cell found."""
    n, dims = len(inputs[0]), len(words)
    mode = 2 if method == "Nearest" else 1
    cells = []
    for data, row in zip(inputs, words):
        payload = struct.pack("=4i", mode, n, len(row), 1) + struct.pack("=%dq" % len(row), *row) + \
            struct.pack("=%dd" % len(row), *range(len(row))) + struct.pack("=%dq" % n, *data)
        cells.append([int(v) for v in _core_call("--terminal-lookup", payload, n)])
    strides = [1]
    for size in shape:
        strides.append(strides[-1] * size)
    if method != "Linear point-slope":
        return [table[sum(c[k] * s for c, s in zip(cells, strides))] for k in range(n)]
    corners, rows = 1 << dims, []
    for k in range(n):
        ends, row = [], []
        for cell, data, points, axis, t in zip(cells, inputs, words, axes, kinds):
            top = len(axis) - 1
            if cell[k] == top and last:   # the last table value itself, no interpolation
                ends.append((top, top))
                row += [0.0, 0.0, 1.0]
            else:
                low = min(cell[k], top - 1)
                u = min(max(data[k], points[0]), points[-1])
                ends.append((low, low + 1))
                row += [math.ldexp(u, -t[2]), axis[low], axis[low + 1]]
        row += [table[sum(ends[d][c >> d & 1] * strides[d] for d in range(dims))] for c in range(corners)]
        rows.append(row)
    width = 3 * dims + corners
    ops, count = [[0, k, k] for k in range(width)], width

    def add(code, a, b, mask):
        nonlocal count
        ops.append([code, count, 2, 0, 0, a, b, 0, 0, mask])
        count += 1
        return count - 1
    level = list(range(3 * dims, width))
    for d in range(dims):
        f = add(6, add(5, 3 * d, 3 * d + 1, 2), add(5, 3 * d + 2, 3 * d + 1, 2), 2)   # (u - b0) / (b1 - b0)
        level = [add(5, low, add(6, f, add(5, high, low, 2), 0), 0) for low, high in zip(level[::2], level[1::2])]
    payload = bytearray(struct.pack("=6i", n, count, len(ops), width, 1, 0))
    for o in ops:
        payload.extend(struct.pack("=12d", *(o + [0] * (12 - len(o)))))
    for column in zip(*rows):
        payload.extend(struct.pack("=%dd" % n, *column))
    payload.extend(struct.pack("=i", level[0]))
    return _core_call("--float-plan", payload, n)


# engine c answers a table that automatic Outports resolve to double only at a setting with a native record equal here, per
# number of dimensions, whichever of the three forms below or engine/fxlookup_exit.py computes it. 1-D: the recordings,
# EXPLORATION_AUTOX_1 and 2, a recording and a test; 2-D: EXPLORATION_AUTOX_3 and 4 and the last two; 3-D and
# 4-D: a recording, ND_EXIT_2, EXPLORATION_LOOKUP_DOUBLE_5 and 6, a recording
# Without a record: InputSameDT off with one input; Zero and Convergent in 4-D
ALL_ROUNDINGS = ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest")
RECORDED_ON_C = {
    1: {"InputSameDT": ("on",), "RndMeth": ALL_ROUNDINGS},
    2: {"InputSameDT": ("on", "off"), "RndMeth": ALL_ROUNDINGS},
    3: {"InputSameDT": ("on", "off"), "RndMeth": ALL_ROUNDINGS},
    4: {"InputSameDT": ("on", "off"), "RndMeth": ("Floor", "Ceiling", "Nearest", "Round", "Simplest")}}


def recorded_on_c(block):
    dims = {"Lookup1D": 1, "Lookup2D": 2}.get(block["type"]) or int(str(block.get("NumberOfTableDimensions", "3")))
    values = dict(RECORDED_ON_C[dims], InternalRulePriority=("Speed", "Precision"), SaturateOnIntegerOverflow=("off", "on"))
    return all(k not in block or str(block[k]).strip() in v for k, v in values.items())


def run(req, design, ins, n):
    layout = terminal_layout(design, ins)
    if layout and recorded_on_c(design["blocks"][layout[0]]):
        return terminal_run(layout, design, ins, n)
    if set(design) != {'blocks', 'lines'} or len(ins) != 1 or req.get('outputs', 'outports') != 'outports':
        return None
    if set(req) - {'design', 'inputs', 'hw', 'nsteps', 'stop_time', 'engine', 'outputs'}:
        return None
    hw = req.get('hw') or {}
    target = hw.get('ProdHWDeviceType', 'Intel->x86-64 (Windows64)')
    if set(hw) - {'ProdHWDeviceType'} or target not in ('Intel->x86-64 (Windows64)', 'ASIC/FPGA', 'ASIC/FPGA->ASIC/FPGA'):
        return None
    hw_kind = 'host' if target.startswith('Intel') else 'asic'
    blocks = design['blocks']
    names = {}
    for name, block in blocks.items():
        names.setdefault(block['type'], []).append(name)
    src = next(iter(ins))
    xt, samples = ins[src]
    if not isinstance(xt, tuple) or not defaults_only(blocks[src], set()):
        return None
    pre = 'Prelookup' in names
    lut_kind = 'InterpolationUsingPrelookup' if pre else 'Lookup1D'
    kinds = {'Inport', 'Outport', lut_kind}
    if pre:
        kinds.add('Prelookup')
    if not pre and 'DataTypeConversion' in names:
        kinds.add('DataTypeConversion')
    if set(names) != kinds or any(len(v) != 1 for k, v in names.items() if k != 'Outport'):
        return None
    outputs = names['Outport']
    if len(outputs) != (3 if pre else 1) or any(not defaults_only(blocks[o], set()) for o in outputs):
        return None
    lut = names[lut_kind][0]
    block = blocks[lut]
    bp_field = 'BreakpointsData' if pre else 'BreakpointsForDimension1'
    allowed = {'Table', 'TableDataTypeStr', 'InterpMethod', 'ExtrapMethod', 'OutDataTypeStr',
               'NumberOfTableDimensions' if pre else bp_field}
    if not defaults_only(block, allowed) or block.get('OutDataTypeStr') != F.BACKPROP:
        return None
    # Match roles and every edge independently of block names or insertion order.
    pre_name = names['Prelookup'][0] if pre else None
    cast = names.get('DataTypeConversion', [None])[0]
    if cast and not defaults_only(blocks[cast], {'OutDataTypeStr'}):
        return None
    cast_text = blocks[cast].get('OutDataTypeStr', '') if cast else ''
    bp_block = blocks[pre_name] if pre else block
    if pre and (block.get('NumberOfTableDimensions') != '1' or bp_block.get('ExtrapMethod') != 'Clip'
                or not defaults_only(bp_block, {bp_field, 'ExtrapMethod'})):
        return None
    expected = {(src, 1, pre_name or lut, 1)}
    if pre:
        expected.update({(pre_name, 1, lut, 1), (pre_name, 2, lut, 2)})
    if cast:
        expected.add((lut, 1, cast, 1))
    endpoints = {(cast or lut, 1): 'value'}
    if pre:
        endpoints.update({(pre_name, 1): 'index', (pre_name, 2): 'fraction'})
    ports = {}
    edges = set()
    for line in design['lines']:
        edge = (line['src'], int(line.get('sport', 1)), line['dst'], int(line.get('dport', 1)))
        edges.add(edge)
        if edge[2] in outputs and edge[3] == 1 and edge[:2] in endpoints:
            ports[edge[2]] = endpoints[edge[:2]]
            expected.add(edge)
    if set(ports.values()) != set(endpoints.values()) or edges != expected or len(edges) != len(design['lines']):
        return None

    where = 'design.blocks.' + lut
    method = block.get('InterpMethod', 'Linear point-slope')
    table_type = block.get('TableDataTypeStr', 'Inherit: Same as output')
    raw = F._lookup_nums(block['Table'], where + '.Table')
    family = 'prelookup' if pre else 'lookup'
    signature = (hw_kind, xt, table_type, method, block.get('ExtrapMethod', 'Linear'), len(raw), cast_text)
    if signature not in domain()[family]:
        return None
    if table_type == 'Inherit: Same as output':
        # The three native double tables contain finite normal values within these magnitudes.
        if not all(0.0877 <= abs(v) <= 3.011977 for v in raw):
            return None
        table = raw
    else:
        tt = F.parse_type(table_type)
        table = [math.ldexp(F._q_param(v, tt, where + '.Table', loc=F._loc(where + '.Table', j, len(raw))), -tt[2])
                 for j, v in enumerate(raw)]
    low = -(1 << (xt[1] - 1)) if xt[0] else 0
    high = (1 << (xt[1] - xt[0])) - 1
    key = 'design.blocks.' + (pre_name or lut) + '.' + bp_field
    raw_bp = F._lookup_nums(bp_block[bp_field], key)
    if any(not math.ldexp(low, -xt[2]) <= v <= math.ldexp(high, -xt[2]) for v in raw_bp):
        return None
    if pre:
        params = dict(F.lib_defaults('Prelookup'), **bp_block)
        bp, ft = G.fc._prelookup_setup(params, xt, hw_kind == 'asic')
        bps = [int(v * (1 << xt[2])) for v in bp]
        ff = ft[2]
    else:
        bps = [F._q_param(v, xt, where, loc=F._loc(key, j, len(raw_bp))) for j, v in enumerate(raw_bp)]
        ff = -1
    if len(bps) != len(table) or any(a >= b for a, b in zip(bps, bps[1:])):
        return None
    if n > G.MAX_STEPS or n > len(samples) or n < 1:
        raise F.FloatError('BAD_INPUT', 'nsteps', 'lookup input does not cover the requested step count')
    original = req['inputs'][src].get('ints', [])
    if any(type(v) is not int or not low <= v <= high for v in original[:n]):
        raise F.FloatError('BAD_INPUT', 'inputs.' + src, 'stored input must be an integer in its declared type')
    ct = F.parse_type(cast_text) if cast else None
    cast_fields = ct or (-1, 0, 0)
    mode = ('Linear point-slope', 'Flat', 'Nearest').index(method)
    header = struct.pack('=7i', mode, ff, len(table), n, *cast_fields)
    payload = header + struct.pack('=%dq' % len(bps), *bps) + struct.pack('=%dd' % len(table), *table)
    payload += struct.pack('=%dq' % n, *samples[:n])
    try:
        import subprocess
        p = subprocess.run([G.CORE, '--lookup-double'], input=payload, capture_output=True)
    except OSError as e:
        raise F.FloatError('CORE_UNAVAILABLE', 'engine', 'cannot start the lookup C core: %s' % e) from e
    record = struct.Struct('=dII')
    if p.returncode or len(p.stdout) != record.size * n:
        raise F.FloatError('CORE_UNAVAILABLE', 'engine', 'lookup C core did not return the requested trace; rebuild it')
    values = {role: [] for role in endpoints.values()}
    for y, k, f in record.iter_unpack(p.stdout):
        values['value'].append(int(y) if ct else y)
        if pre:
            values['index'].append(k)
            values['fraction'].append(f)
    types = {src: xt, lut: F.DOUBLE}
    if cast:
        types[cast] = ct
    if pre:
        types[pre_name] = (0, 32, 0)
    out_types = {'value': ct or F.DOUBLE, 'index': (0, 32, 0), 'fraction': (0, ff + 1, ff)}
    outs = {}
    for name, role in ports.items():
        types[name] = out_types[role]
        outs[name] = (types[name], values[role])
    return outs, types
