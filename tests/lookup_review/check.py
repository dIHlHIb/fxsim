"""1-D Lookup Table shapes that once gave a wrong answer or crashed: the raised fraction floor with an intermediate
fraction coarser than the table's, an 8-bit input with a 12-bit table, a table word over the intermediate word, and
double breakpoints with linear interpolation -- each refused with UNSUPPORTED (no wrong answer, no INTERNAL) on
python and c. Three of the raised-floor residuals are listed designs (engine/recorded_restore.json): Python
answers them from their frozen engine copy, C still refuses."""
from pathlib import Path
import json
import subprocess

here = Path(__file__).resolve().parent
RESTORED = {'residual_1.json', 'residual_2.json', 'residual_3.json'}
for f in sorted(here.glob('*.json')):
    q = json.loads(f.read_text())
    for backend in ('python', 'c'):
        p = subprocess.run([here.parents[1] / 'engine/fxgraph'], input=json.dumps(dict(q, engine=backend)), text=True,
                           capture_output=True)
        r = json.loads(p.stdout)
        if f.name in RESTORED and backend == 'python':
            # a listed design (engine/recorded_restore.json): answered by its frozen engine copy
            assert r['status'] == 'ok' and r['metrics']['restored_from_receipt']['design'].startswith('listed-'), \
                (f.name, backend, r.get('code'), r.get('message'))
            continue
        assert r['status'] == 'error' and r['code'] == 'UNSUPPORTED', (f.name, backend, r.get('code'), r.get('message'))
print("PASS the 1-D lookup shapes refused on python and c, except the three listed designs, answered on python")
