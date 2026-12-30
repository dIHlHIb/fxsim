"""The joint control key is distinct from the independently checked data axes."""
import json
from pathlib import Path
from fxstate_defaults import FIR, DF, DTI

SYNC = 'UnitDelayEnabledResettableSynchronous'
KEY = ('parent', 'control_class', 'edge_or_level', 'state_policy', 'output_policy', 'state_block', 'filter_sign')


def control_class(t):
    if t == 'boolean':
        return 'Boolean'
    if isinstance(t, str):
        return 'floating'
    return 'integer' if t[2] == 0 and t[1] in (8, 16, 32) else 'fixed'


def mechanism(p):
    """Keep role order, detector, enable restart and boundary policies together."""
    path = [k for k, *_ in p.levels]
    classes = ' '.join(role + '=' + control_class(t) for role, (_, t) in sorted(p.ports.items())
                       if role not in ('x', 'ic'))
    state, output, events = [], [], []
    for kind, setting, clear, _, _ in p.levels:
        if kind == 'EnablePort':
            state.append(setting)
            output.append('reset' if clear else 'held')
            events.append('positive')
        else:
            events.append(setting)
            if kind == 'TriggerPort':
                output.append('held')
    block = p.kind
    if p.kind == 'HDLCounter':
        path.append('reset/load/enable')
        events.append('synchronous')
    elif p.kind == SYNC:
        path.append('enable/reset')
        events.append('synchronous')
    elif p.kind == 'Switch':
        path.append('Switch')
        block = 'UnitDelay'
        events.append('positive')
        state.append('held')
        output.append('transparent')
    else:
        if p.enable is not None:
            path.append('local enable')
            events.append('positive')
            state.append('held')
            output.append('held')
        if p.reset is not None:
            path.append('local reset')
            events.append(p.mode)
    if block == DTI:
        output.append('Output' if p.publish else 'Auto')
    # Both floating formats can represent negative values. Never transfer
    # support from this side of the sign boundary to an unsigned filter.
    sign = '-'
    if block in (FIR, DF):
        sign = 'unsigned' if isinstance(p.t, tuple) and not p.t[0] else 'signed'
    return ('>'.join(path) or 'root', classes, '/'.join(events) or '-',
            '/'.join(state) or '-', '/'.join(output) or '-', block, sign)


def excluded(p):
    """Exclude lost mechanisms regardless of trigger, taps, method or neighbours."""
    gates = [k for k, *_ in p.levels]
    return ((p.kind == FIR and p.enable is not None)
            or (p.kind == DTI and 'EnablePort' in gates)
            or gates == ['EnablePort', 'TriggerPort'])


def axes(p):
    """Count each value once per design. Keep control and data evidence separate."""
    t = p.t
    yield 'lanes', str(p.w)
    if isinstance(t, tuple):
        yield 'word_length', '1-8' if t[1] <= 8 else '9-16' if t[1] <= 16 else 'over16'
        if p.kind not in (FIR, DF):
            yield 'signedness', 'signed' if t[0] else 'unsigned'
        yield 'precision', 'fixed' if t[2] else 'integer'
    else:
        yield 'precision', t
    # All clock expressions and endpoints use fxclock. These classes partition
    # its ordinary interval at the recorded 1 ms and 0.1 s boundaries.
    yield 'period', ('unit' if p.period == 1 else 'up to 1 ms' if p.period <= .001
                     else 'under 100 ms' if p.period < .1 else '100-250 ms')
    yield 'position', 'Sum' if p.tap else 'register' if p.kind == 'UnitDelay' else 'direct'
    yield 'neighbour', 'Sum' if p.add else 'Switch' if p.kind == 'Switch' else 'none'
    for j, (k, *_) in enumerate(p.levels):
        if k == 'TriggerPort':
            yield 'trigger_boundary', 'explicit' if j in p.boundaries else 'implicit'
    if p.kind == DTI:
        yield 'IC_position', 'external' if p.external else 'internal'
        yield 'method', p.method
    for role, (_, ty) in p.ports.items():
        if role in ('x', 'ic'):
            continue
        if isinstance(ty, tuple):
            yield 'control_bits', str(ty[1])
            yield 'control_sign', 'signed' if ty[0] else 'unsigned'
        elif ty != 'boolean':
            yield 'control_precision', ty

def refinements(records):
    """A failed crossing can only restrict a previously admitted mechanism."""
    return {tuple(r['mechanism']): (frozenset(r['split']),
            {tuple(sorted(tuple(x) for x in entry['values']))
             for entry in r['allowed'] if entry['designs'] >= 3}) for r in records}


SPLITS = refinements(json.loads(Path(__file__).with_name('fxcontrol_splits.json').read_text()))


def supported(key, values, splits=SPLITS):
    if key not in splits:
        return True
    required, allowed = splits[key]
    return tuple(sorted({v for v in values if v[0] in required})) in allowed
