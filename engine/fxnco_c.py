"""Forced-C replay for a single recorded phase-increment NCO with direct scalar ports."""
from functools import lru_cache
import json
from pathlib import Path
import struct
import subprocess

import blockspec
import fxgraph_lib as G
import fxhdlnco as N


@lru_cache(maxsize=1)
def domain():
    rows = json.loads(Path(__file__).with_name('nco_port_domain.json').read_bytes())
    return {tuple(r[:-1]): r[-1] for r in rows}


def signature(p, inc_type, target):
    return (target, *inc_type, int(p['AccumulatorWL']), int(p['NumQuantizerAccumulatorBits']),
            p['Waveform'], int(p['OutputWL']), int(p['OutputFL']), p['PhasePort'], p['LUTCompress'],
            int(p['NumDitherBits']) if p['DitherSource'] == 'Property' else 0)


def plan(req, types, ints, records, nsteps):
    design = req['design']
    hw = req.get('hw') or {}
    target = hw.get('ProdHWDeviceType', 'Intel->x86-64 (Windows64)')
    if (set(hw) - {'ProdHWDeviceType'} or set(design) != {'blocks', 'lines'} or
            req.get('diagnostics', False) or req.get('cost', False) or
            req.get('outputs', 'outports') != 'outports'):
        return None
    if target not in ('Intel->x86-64 (Windows64)', 'ASIC/FPGA', 'ASIC/FPGA->ASIC/FPGA'):
        return None
    blocks = design['blocks']
    ncos = [k for k, b in blocks.items() if b['type'] == 'HDLNCO']
    if len(ncos) != 1 or len(types) != 2:
        return None
    name = ncos[0]
    for k, b in blocks.items():
        if k != name and (b['type'] not in ('Inport', 'Outport') or set(b) != {'type'}):
            return None
    where = 'design.blocks.' + name
    effective = {**blockspec.JSON_LIBRARY_DEFAULTS["HDLNCO"], **blocks[name]}
    p, a, q, inc = N.params(effective, where)
    if (inc is not None or N.inputs(p) != ['inc', 'valid'] or p['PhaseOffset'] != '0' or
            p['SimulateUsing'] != 'Code generation'):
        return None
    ports = N.ports(p)
    feeds, sinks = {}, {}
    for edge in design['lines']:
        src, dst = edge['src'], edge['dst']
        sp, dp = int(edge.get('sport', 1)), int(edge.get('dport', 1))
        if src in types and dst == name and sp == 1 and dp not in feeds:
            feeds[dp] = src
        elif src == name and blocks[dst]['type'] == 'Outport' and dp == 1 and sp not in sinks:
            sinks[sp] = dst
        else:
            return None
    if set(feeds) != {1, 2} or set(feeds.values()) != set(types) or set(sinks) != set(range(1, len(ports) + 1)):
        return None
    it, vt = types[feeds[1]], types[feeds[2]]
    if vt != G.BOOL or not isinstance(it, tuple) or it[2] != 0:
        return None
    key = signature(p, it, 'asic' if target.startswith('ASIC') else 'host') + (
        str(effective.get('PhaseQuantization', 'on')).strip(),)   # as written: no record shows 'on' and 'off' alike
    gaps = domain().get(key)
    if gaps is None:
        return None
    kernel = N.Kernel(p, a, q, inc, 'sin', (it, vt), where)
    valid = ints[feeds[2]][:nsteps]
    if not (gaps and kernel.gaps_ok) and 0 in valid:
        step = valid.index(0)
        raise G.GraphError('UNSUPPORTED', where, 'valid is 0 at step %d: this C configuration requires valid high' % step)
    outputs = {}
    column = {'sin': 0, 'cos': 1, 'phase': 2, 'valid': 3}
    for i, role in enumerate(ports, 1):
        if role == 'cplx':
            outputs[sinks[i] + '.re'] = 1
            outputs[sinks[i] + '.im'] = 0
        else:
            outputs[sinks[i]] = column[role]
    if set(records) != set(outputs):
        return None
    ab, cb, pf = N.lutc_split(q, kernel.wl) if kernel.lutc else (0, 0, 0)
    header = (a, q, kernel.wl, kernel.fl, int(kernel.lutc), kernel.dither, ab, cb, pf, nsteps)
    return header, ints[feeds[1]][:nsteps], valid, outputs


def run(plan, timeout):
    header, increments, valid, outputs = plan
    sample = struct.Struct('=qB')
    prefix = struct.pack('=10i', *header)
    data = bytearray(len(prefix) + sample.size * len(valid))
    data[:len(prefix)] = prefix
    for i, (increment, enabled) in enumerate(zip(increments, valid)):
        sample.pack_into(data, len(prefix) + i * sample.size, increment, enabled)
    try:
        core = subprocess.run([G.CORE, '--nco-port'], input=data, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise G.GraphError('CORE_UNAVAILABLE', 'engine', 'cannot run the phase-increment C core') from e
    record = struct.Struct('=4q')
    if core.returncode or len(core.stdout) != record.size * len(valid):
        raise G.GraphError('CORE_UNAVAILABLE', 'engine', 'invalid phase-increment C trace; rebuild the graph core')
    logs = {name: [] for name in outputs}
    for sample_values in record.iter_unpack(core.stdout):
        for name, col in outputs.items():
            logs[name].append(sample_values[col])
    return logs
