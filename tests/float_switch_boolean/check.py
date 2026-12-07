"""Sweep of a Switch on the floating-point path with a boolean or inherited output: data ports and control port each
double, single, boolean, int8, int16, int32, uint8 or fixdt(1,16,4); OutDataTypeStr boolean, the internal rule, or back
propagation from a boolean Outport; two criteria; python, auto and c. Every run must be answered or refused with a
code and a location -- never INTERNAL."""
import json, os, subprocess, sys, itertools, collections
from pathlib import Path
tree = str(Path(__file__).resolve().parents[2])
env = dict(os.environ, FXGRAPH_RUNLOG=os.devnull, FXGRAPH_ERRLOG=os.devnull)
TYPES = ['double', 'single', 'boolean', 'int8', 'int16', 'int32', 'uint8', 'fixdt(1,16,4)']
def inp(t):
    if t == 'double': return {'type': 'double', 'hex': ['3ff0000000000000', '0000000000000000', 'bff0000000000000']}
    if t == 'single': return {'type': 'single', 'hex': ['3f800000', '00000000', 'bf800000']}
    if t == 'boolean': return {'type': 'boolean', 'vals': [1, 0, 1]}
    s, wl, fl = {'int8': (1, 8, 0), 'int16': (1, 16, 0), 'int32': (1, 32, 0), 'uint8': (0, 8, 0), 'fixdt(1,16,4)': (1, 16, 4)}[t]
    return {'s': s, 'wl': wl, 'fl': fl, 'ints': [16, 0, 1 if not s else -16]}
reqs = []
for d1, c, d3 in itertools.product(TYPES, repeat=3):
    for ot in ('boolean', 'Inherit: Inherit via internal rule', 'Inherit: Inherit via back propagation'):
        for crit in ('u2 >= Threshold', 'u2 ~= 0'):
            b = {'x1': {'type': 'Inport'}, 'x2': {'type': 'Inport'}, 'x3': {'type': 'Inport'},
                 'B': {'type': 'Switch', 'OutDataTypeStr': ot, 'Criteria': crit}, 'y': {'type': 'Outport', 'OutDataTypeStr': 'boolean'} if ot.endswith('propagation') else {'type': 'Outport'}}
            lines = [{'src': 'x%d' % i, 'dst': 'B', 'dport': i} for i in (1, 2, 3)] + [{'src': 'B', 'dst': 'y', 'dport': 1}]
            reqs.append(((d1, c, d3, ot, crit), {'design': {'blocks': b, 'lines': lines}, 'nsteps': 3,
                         'inputs': {'x1': inp(d1), 'x2': inp(c), 'x3': inp(d3)}, 'hw': {'ProdHWDeviceType': 'Intel->x86-64 (Windows64)'}}))
cnt = collections.Counter(); bad = []
for eng in ('python', 'auto', 'c'):
    data = ''.join(json.dumps(dict(q, engine=eng)) + '\n' for _k, q in reqs)
    p = subprocess.run([sys.executable, '-B', tree + '/engine/fxgraph'], input=data, capture_output=True, text=True, env=env)
    ans = [json.loads(l) for l in p.stdout.splitlines()]
    assert len(ans) == len(reqs), p.stderr[-400:]
    for (k, _q), a in zip(reqs, ans):
        if a.get('status') == 'ok':
            cnt[(eng, 'ok')] += 1
        elif a.get('code') == 'INTERNAL' or not a.get('where'):
            bad.append((eng, k, a.get('code'), a.get('where'), (a.get('message') or '')[:100])); cnt[(eng, 'BAD')] += 1
        else:
            cnt[(eng, 'refused')] += 1
for k, v in sorted(cnt.items()): print(v, k)
for b in bad[:30]:
    print('BAD', *b)
assert not bad, '%d run(s) gave INTERNAL or an unlocated refusal' % len(bad)
print('PASS %d Switch designs x 3 engines: every answer ok or a located refusal (no INTERNAL)' % len(reqs))
