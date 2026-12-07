"""Forced-C plans for two supported, single-rate lookup graphs with a back-propagated double result."""
from functools import lru_cache
import json
import math
from pathlib import Path
import struct
import subprocess

import fxfloatsim as F
import fxgraph_lib as G


@lru_cache(maxsize=1)
def domain():
    data = json.loads(Path(__file__).with_name('lookup_double_c_domain.json').read_bytes())
    return {family: {(hw, tuple(t), table, method, extrap, size, cast)
                     for hw, t, table, method, extrap, size, cast in rows}
            for family, rows in data.items()}


def defaults_only(block, allowed):
    defaults = F.lib_defaults(block['type'])
    return all(k == 'type' or k in allowed or
               (k in defaults and str(v).strip() == str(defaults[k]).strip())
               for k, v in block.items())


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
    if (any(not defaults_only(blocks[k], {"SampleTime"}) or
            str(blocks[k].get("SampleTime", "-1")).strip() not in ("1", "-1") for k in ins)
            or any(not defaults_only(blocks[k], set()) for k in outputs)):
        return None
    fields = {"OutDataTypeStr", "TableDataTypeStr", "Table", "InterpMethod", "ExtrapMethod",
              "InputSameDT", "InternalRulePriority", "IntermediateResultsDataTypeStr", "UseLastTableValue"}
    fields.update("BreakpointsForDimension%d" % i for i in range(1, dims + 1))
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
    if not isinstance(xt, tuple) or F._fixed_table_double_outside(xt, tt, method, "Clip", "off"):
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
        run = subprocess.run([G.CORE, "--terminal-lookup"], input=payload, capture_output=True)
    except OSError as exc:
        raise F.FloatError("CORE_UNAVAILABLE", "engine", str(exc)) from exc
    if run.returncode or len(run.stdout) != 8 * n:
        raise F.FloatError("CORE_UNAVAILABLE", "engine", "C lookup returned an incomplete double trace")
    trace = list(struct.unpack("=%dd" % n, run.stdout))
    types = {k: xt for k in sources}
    types.update({k: F.DOUBLE for k in [name, *outputs]})
    return {k: (F.DOUBLE, trace) for k in outputs}, types


def run(req, design, ins, n):
    layout = terminal_layout(design, ins)
    if layout:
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
