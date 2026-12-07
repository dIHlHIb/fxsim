"""Signed one-bit vector extraction raises a Simulink widening warning, so its export is refused. Verify both adjacent
export domains."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
pinned = {'signed_two': 'd80c75e79cd67f8214b0a04ca00d77e90c483ddb4163844284cc4a78b04eadf2',
          'unsigned_one': '6820fc6e870194a7c91cd5370584624b45e9d36d506503a86f5b40067865634e'}

def field_case(signed, bits, lanes):
    block = dict(type='ExtractBits', bitsToExtract='Range ending with least significant bit', numBits=str(bits))
    design = dict(blocks=dict(signal=dict(type='Inport'), field=block, result=dict(type='Outport')),
                  lines=[dict(src='signal', dst='field'), dict(src='field', dst='result')])
    inputs = {('signal' if lanes == 1 else f'signal[{k}]'):
              dict(s=signed, wl=12, fl=5, ints=[0,3,2,1,6+k,9+k,20-k]) for k in range(1, lanes+1)}
    return dict(design=design, inputs=inputs)

def call(entry, req):
    p = subprocess.run([root / 'engine' / entry], input=json.dumps(req), text=True, capture_output=True)
    return json.loads(p.stdout)

with tempfile.TemporaryDirectory(dir=root) as tmp:
    for name, sign, bits, lanes in (('signed_one',1,1,3), ('signed_two',1,2,3),
                                    ('unsigned_one',0,1,3), ('scalar',1,1,1)):
        req = field_case(sign, bits, lanes)
        out = Path(tmp) / name
        r = call('fxexport', dict(req, name='field_'+name, out=str(out)))
        if name == 'signed_one':
            assert r['code'] == 'UNSUPPORTED_EXPORT' and r['where'] == 'design.blocks.field', r
            assert 'SimulinkFixedPoint:util:sfix_dtpropBitLess' in r['message'] and not out.exists()
            for e in ('python', 'c'):
                a = call('fxgraph', dict(req, engine=e, outputs='outports'))
                assert a['status'] == 'ok' and a['metrics']['engine'] == e
                for k in range(1, lanes+1):
                    y = a['outputs'][f'result[{k}]']
                    assert y['type'] == 'fixdt(1,2,5)'
                    assert y['ints'] == [(v+2)%4-2 for v in req['inputs'][f'signal[{k}]']['ints']]
        else:
            assert r['status'] == 'ok', r
            if name in pinned:
                manifest = (out / 'manifest.json').read_bytes()
                assert hashlib.sha256(manifest).hexdigest() == pinned[name]
                assert all(hashlib.sha256((out / f).read_bytes()).hexdigest() == expected
                           for f,expected in json.loads(manifest)['files'].items())
    for mode, params in [('Range ending with least significant bit', dict(numBits='int8(1)')),
                         ('Range starting with most significant bit', dict(numBits='1')),
                         ('Range of bits', dict(bitIdxRange='[3 3]'))]:
        req = field_case(1, 1, 2)
        req['design']['blocks']['field'].update(bitsToExtract=mode, **params)
        out = Path(tmp) / 'absent'
        r = call('fxexport', dict(req, name='fieldAlias', out=str(out)))
        assert r['code'] == 'UNSUPPORTED_EXPORT' and 'sfix_dtpropBitLess' in r['message'] and not out.exists(), r
print('PASS vector widening refusal, simulations, adjacent export package digests and scalar export')
