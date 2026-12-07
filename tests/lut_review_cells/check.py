"""Pin, design by design, lookup cells that are not verified against MATLAB, and one 3-D design whose value would
differ from Simulink's: every case must be refused (no answer) on python, auto and c, and the
refusal must come from the rule the cell is about, not from an earlier input / port / parameter check.
Cells: F1 -- host 1-D, unsigned breakpoints, unsigned intermediate type other than a signed
table, falling table or a table value outside the intermediate type, outside the floor scopes (with controls of the
minimal design); rule: inherited fraction type with InternalRulePriority Speed and an unsigned breakpoint type.
F2 -- 1-D step outside a signed intermediate type with saturation on: an explicit intermediate equal to the
table type, and the small ASIC/FPGA cells next to it; rule: a step between neighbouring table values does not fit /
lies outside the signed intermediate type. F3 -- 3-D unsigned-table internal-rule linear designs outside the
supported (input, rounding, saturation, output) tuples; rule: 3-D internal-rule linear interpolation with resolved
table. ND_U8 -- 3-D linear, unsigned 8-bit intermediate, signed table, table fraction more than 4 bits finer than
the intermediate fraction (one step would differ from Simulink); rule: n-D linear interpolation with the unsigned 8-bit intermediate type.
Each case carries "expect": {"rule": signature or list of signatures} (or per engine {"python": ..., "auto": ...,
"c": ...}; a value starting with "code:" pins an error code instead of a message signature). Designs that were not
valid requests are replaced by valid twins (id suffix "/twin", "twin_of", "changed"): one F1 design with
stored inputs above its type clamped; ten F3 designs given InputSameDT off and, where the breakpoints did not fit the
input type they inherit, breakpoints spread over that type. F3 designs with Nearest interpolation are not included:
once valid they are answered, the linear rule does not concern them. Validity witness: every design with
InterpMethod set to Flat (the interpolation-dependent rules do not apply) must be answered (status ok) on every
engine, so nothing else in the request is invalid."""
from collections import Counter
import copy
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
tree = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else here.parents[1]
cases = json.loads(gzip.decompress((here / 'cases.json.gz').read_bytes()))
assert len(cases) == len({c['id'] for c in cases}) == 207
assert Counter(c['cell'] for c in cases) == {'F1': 38, 'F2': 82, 'F3': 86, 'ND_U8': 1}
assert sum('twin_of' in c for c in cases) == 11
assert all(c['id'] == c['twin_of'] + '/twin' and c['changed'] for c in cases if 'twin_of' in c)
env = dict(os.environ, FXGRAPH_RUNLOG=os.devnull, FXGRAPH_ERRLOG=os.devnull)
VALIDATION = ('BAD_INPUT', 'PORT_TYPE_INVALID', 'BAD_PARAM')
MODES = ('python', 'auto', 'c')


def run(requests, mode):
    wire = ''.join(json.dumps(dict(r, engine=mode)) + '\n' for r in requests)
    p = subprocess.run([sys.executable, '-B', str(tree / 'engine/fxgraph')], cwd=tree, input=wire, text=True,
                       capture_output=True, env=env)
    answers = [json.loads(line) for line in p.stdout.splitlines()]
    assert len(answers) == len(requests), p.stderr[-500:]
    return answers


# F3 with the unsigned-table span of the per-step 3-D narrowing (fxgraph_lib _lutnd_dims_outside, unsigned_span):
# the same cell may be refused one check later, as a resolved table / output pair outside the supported pairs
F3_SPAN = 'is recorded for a narrower span: the resolved table / output pair'
# F2 with the ASIC/FPGA saturation tuples (ref/fxcore.py lut1d_asic_sat_step_why): the ASIC/FPGA designs of
# the cell may stop at that tuple check, the same step-outside-the-intermediate-type rule with its tuple named
F2_ASIC = 'inherited fraction type on ASIC/FPGA: a step between neighbouring table values lies outside the intermediate'


def expected(c, mode):
    e = c['expect']
    e = e[mode] if mode in e else e['rule']
    e = e if isinstance(e, list) else [e]
    return e + [F3_SPAN] if c['cell'] == 'F3' else e + [F2_ASIC] if c['cell'] == 'F2' else e


def flat(r):
    r = copy.deepcopy(r)
    r['design']['blocks']['B']['InterpMethod'] = 'Flat'
    return r


bad = []
counts = Counter()
for mode in MODES:
    for c, a in zip(cases, run([c['request'] for c in cases], mode)):
        code, msg = a.get('code'), a.get('message') or ''
        sig = expected(c, mode)
        hit = any(code == s[5:] if s.startswith('code:') else s in msg for s in sig)
        if a.get('status') != 'error' or code in ('INTERNAL', 'CORE_FAILED') + VALIDATION or not hit:
            bad.append(('rule', mode, c['cell'], c['id'], a.get('status'), code, msg[:160]))
        counts[(mode, c['cell'])] += 1
    for c, a in zip(cases, run([flat(c['request']) for c in cases], mode)):
        if a.get('status') != 'ok':
            bad.append(('flat witness', mode, c['cell'], c['id'], a.get('status'), a.get('code'),
                        (a.get('message') or '')[:160]))
assert not bad, bad[:10]
print('PASS', len(cases), 'lookup-cell designs refused by their cell rule on python / auto / c, all valid (Flat '
      'witness answered):', json.dumps({c: n for (m, c), n in sorted(counts.items()) if m == 'python'},
                                        sort_keys=True))
