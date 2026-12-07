"""Replay public Direct Lookup requests through the graph and export CLIs.

Optional: --receipts <dir> with one JSON record per case (manifest digest and verdicts). The receipts come from running
the exported packages in native MATLAB, a recording step that is not part of this package; with them the check also
requires the exact package bytes and both verdicts.
"""
import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WARNING_IDS = {
    'Simulink:blocks:DirectLookupNdBlockIndexOutOfRangeWarnMsg',
    'Simulink:blocks:DirectLookupNdBlockNumOfIndexOutOfRangeWarnMsg',
}
LEGS = ('judge', 'script', 'reverse_judge', 'reverse_script')


def run(entry, request):
    proc = subprocess.run([ROOT / 'engine' / entry], cwd=ROOT, input=json.dumps(request),
                          capture_output=True, text=True, timeout=90)
    return json.loads(proc.stdout)


def check_case(name, case, out, receipts):
    request = case['request']
    result = run('fxexport', dict(request, name='dlut_' + name, out=str(out)))
    want = case['want']
    if want != 'ok':
        assert result['status'] == 'error' and not out.exists(), result
        if want == 'sim_error':
            assert result['code'] == 'SIM_DIAGNOSTIC' and 'IndexOutOfRangeErrorMsg' in result['message'], result
            return
        assert result['code'] == 'UNSUPPORTED_EXPORT', result
        if want == 'index_refused':
            assert 'directly from a root Inport' in result['message'] and 'off-grid' not in result['message'], result
        elif want == 'multirate_refused':
            assert 'single-rate simulations' in result['message'], result
        elif want == 'float_refused':
            assert 'double' in result['message'] and result['where'].endswith('.TableDataTypeStr'), result
        else:
            raise ValueError(want)
        graph = run('fxgraph', dict(request, engine='python'))
        assert graph['status'] == 'ok', graph
        if want == 'index_refused':
            assert graph['outputs']['y']['ints'] == [512], graph['outputs']
            c = run('fxgraph', dict(request, engine='c'))
            assert c['outputs']['y']['ints'] == [512], c
        if 'expected' in case:
            assert [v['vals'] for k, v in sorted(graph['outputs'].items())] == case['expected'], graph['outputs']
        return

    assert result['status'] == 'ok', result
    manifest = json.loads((out / 'manifest.json').read_text())
    io = json.loads((out / (manifest['model'] + '_io.json')).read_text())
    warnings = io['warnings_allowed']
    assert {w['id'] for w in warnings} == (WARNING_IDS if case['warning'] else set()), warnings
    assert len(warnings) == (2 if case['warning'] else 0), warnings
    assert all(w == {'id': w['id'], 'blocks': ['DUT/B']} for w in warnings), warnings
    for block, definition in request['design']['blocks'].items():
        if definition['type'] != 'DirectLookupND':
            continue
        readback = [p['value'] for p in io['block_params']
                    if p['block'] == 'DUT/' + block and p['param'] == 'InputsSelectThisObjectFromTable']
        expected = 'Vector' if definition.get('InputsSelectThisObjectFromTable', 'Element').strip() == 'Column' else 'Element'
        assert readback == [expected], (block, readback)
    if 'expected' in case:
        assert [[int(v) for v in e['ints']] for e in io['outputs']] == case['expected'], io['outputs']
    if name in ('three', 'column'):
        for engine in ('python', 'c'):
            graph = run('fxgraph', dict(request, engine=engine))
            assert [v['ints'] for _, v in sorted(graph['outputs'].items())] == case['expected'], graph
    if receipts is None:
        return
    record = json.loads((receipts / (name + '.json')).read_text())
    assert record['package'] == name and record['model'] == manifest['model'], record['package']
    assert tuple(record[k]['verdict'] for k in LEGS) == ('PASS', 'PASS', 'FAIL', 'FAIL'), name
    digest = hashlib.sha256((out / 'manifest.json').read_bytes()).hexdigest()
    assert digest == record['script']['manifest_sha256'], (name, 'export bytes differ from the MATLAB run record')
    for file, expected_hash in manifest['files'].items():
        assert hashlib.sha256((out / file).read_bytes()).hexdigest() == expected_hash, file
    assert record['bind']['request_sha256'] == manifest['request_sha256'], name
    assert record['bind']['design_sha256'] == manifest['design_sha256'], name
    assert record['judge']['digest_binding']['source'] == 'bind_file', name
    assert set(record['judge']['warning_ids']) == {w['id'] for w in warnings}, name
    for leg in LEGS[:2]:
        assert record[leg]['outputs_checked'] == len(io['outputs']), (name, leg)
        assert record[leg]['samples_checked'] == sum(len(o['t']) for o in io['outputs']), (name, leg)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--receipts', type=Path)
    args = parser.parse_args()
    cases = json.loads((HERE / 'cases.json').read_text())
    (ROOT / 'runs').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / 'runs') as tmp:
        for name, case in cases.items():
            try:
                check_case(name, case, Path(tmp) / name, args.receipts)
            except (AssertionError, KeyError) as exc:
                raise AssertionError(name) from exc
    print(f'PASS {len(cases)} Direct Lookup export cases')


if __name__ == '__main__':
    main()
