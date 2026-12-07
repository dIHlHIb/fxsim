"""Check export provenance against the submitted design, including the exact-clock retry.

Run with a built product tree. Use --packages to retain the public example packages for a run in MATLAB.
"""
import argparse
from copy import deepcopy
import hashlib
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile
from io import BytesIO


def digest(data):
    return hashlib.sha256(data).hexdigest()


def switch(params, one_based=False):
    ports = ('sel', 'a', 'b')
    blocks = {n: dict(type='Inport', Port=str(i)) for i, n in enumerate(ports, 1)}
    blocks['m'] = dict(type='MultiportSwitch', Inputs='2', **params)
    blocks['y'] = dict(type='Outport')
    lines = [dict(src=n, dst='m', dport=i) for i, n in enumerate(ports, 1)]
    lines.append(dict(src='m', dst='y'))
    words = ([1, 2, 1] if one_based else [0, 1, 0], [2, 3, 4], [7, 8, 9])
    inputs = {n: dict(s=1, wl=8, fl=0, ints=w) for n, w in zip(ports, words)}
    return dict(name='aliasModel', nsteps=3, design=dict(blocks=blocks, lines=lines), inputs=inputs)


def exact(rate):
    blocks = dict(x=dict(type='Inport', SampleTime='0.001', OutDataTypeStr='fixdt(1,16,8)'),
                  up=dict(type='Upsample', UpsamplingFactor=rate, SampleOffset='0',
                          InputProcessing='Elements as channels (sample based)', RateOptions='Allow multirate processing'),
                  y=dict(type='Outport'))
    return dict(name='clockModel', design=dict(blocks=blocks, lines=[dict(src='x', dst='up'), dict(src='up', dst='y')]),
                inputs=dict(x=dict(s=1, wl=16, fl=8, ints=[7, 3, 1, -2, 0])), stop_time='0.004')


def cases():
    zero = {'DataPortOrder': 'Zero-based contiguous'}
    one = {'DataPortOrder': 'One-based contiguous'}
    yield 'zero', switch(zero), None
    yield 'one', switch(one, True), None
    yield 'alias_on', switch({'zeroidx': 'on'}), 'zero'
    yield 'alias_off', switch({'zeroidx': 'off'}, True), 'one'
    yield 'enum', switch({'DataPortOrder': 'zero-BASED contiguous'}), 'zero'
    yield 'flag_reference', switch(dict(zero, SaturateOnIntegerOverflow='off')), None
    yield 'flag', switch(dict(zero, SaturateOnIntegerOverflow='OFF')), 'flag_reference'
    yield 'text_reference', switch(dict(zero, SampleTime='-1')), None
    yield 'text', switch(dict(zero, SampleTime='-1\r\n')), 'text_reference'
    yield 'exact_reference', exact('2'), None
    yield 'exact_text', exact('2\r\n'), 'exact_reference'


def main(root, packages):
    loader = SourceFileLoader('fxexport_cli', str(root/'engine/fxexport'))
    cli = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(cli)
    saved = {}
    with tempfile.TemporaryDirectory(dir=root) as temp:
        for key, req, reference in cases():
            req['out'] = str(Path(temp)/key)
            raw = json.dumps(req, indent=1).encode()
            proc = subprocess.run([root/'engine/fxexport'], input=raw, capture_output=True)
            reply = json.loads(proc.stdout)
            assert proc.returncode == 0 and reply['input_sha256'] == digest(raw), (key, reply)
            files = {p.name: p.read_bytes() for p in Path(req['out']).iterdir()}
            assert reply['files'] == {n: digest(b) for n, b in files.items()}
            manifest = json.loads(files['manifest.json'])
            model = req['name']
            checker = 'check_' + model + '.m'
            submitted = digest(json.dumps(req['design'], separators=(',', ':'), sort_keys=True).encode())
            assert submitted == manifest['request_sha256'], key
            token = ("~isequal(mf.request_sha256, '%s')" % submitted).encode()
            assert files[checker].count(token) == 1 and manifest['files'][checker] == digest(files[checker])
            io = json.loads(files[model + '_io.json'])
            if model == 'aliasModel':
                assert io['outputs'][0]['ints'] == ['2', '8', '4']
            else:
                with zipfile.ZipFile(BytesIO(files[model + '.slx'])) as z:
                    assert z.comment == cli.S.EXACT_CLOCK_FORMAT
            if reference:
                prev = saved[reference]
                old = json.loads(prev['manifest.json'])
                assert submitted != old['request_sha256'] and old['design_sha256'] == manifest['design_sha256']
                for n in (model + '.slx', model + '_io.json'):
                    assert prev[n] == files[n], (key, n)
                assert files[checker] == prev[checker].replace(old['request_sha256'].encode(), submitted.encode(), 1)
                old['request_sha256'] = submitted
                old['files'][checker] = digest(files[checker])
                assert old == manifest, key
            saved[key] = files
            before = deepcopy(req)
            again, _ = cli.E.export_package(req, cli.run_fxgraph, cli.read_slx, cli.list_slx)
            assert req == before and files == again, key
            if packages:
                dest = packages/key
                dest.mkdir(parents=True)
                for n, b in files.items():
                    (dest/n).write_bytes(b)
        for key, params in [('invalid', dict(zeroidx='invalid')), ('conflict', dict(zeroidx='on', DataPortOrder='Zero-based contiguous'))]:
            req = switch(params)
            req['out'] = str(Path(temp)/key)
            before = deepcopy(req)
            try:
                cli.handle(req)
            except cli.G.GraphError as err:
                assert (err.code, err.where) == ('BAD_PARAM', 'design.blocks.m.zeroidx')
            else:
                raise AssertionError(key)
            assert req == before and not Path(req['out']).exists(), key
    print('11 successful designs, six normalized spellings, two refusals passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('product', type=Path)
    parser.add_argument('--packages', type=Path)
    args = parser.parse_args()
    main(args.product.resolve(), args.packages)
