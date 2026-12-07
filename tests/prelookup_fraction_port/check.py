"""A Prelookup whose index and fraction outputs also drive Outports, into an Interpolation Using Prelookup: answered
on python and c (the floating-point path's domain check must not read a port output's internal name as a block)."""
from pathlib import Path
import json
import subprocess

here = Path(__file__).resolve().parent
q = json.loads((here / 'request.json').read_text())
for backend in ('python', 'c'):
    p = subprocess.run([here.parents[1] / 'engine/fxgraph'], input=json.dumps(dict(q, engine=backend)), text=True,
                       capture_output=True)
    r = json.loads(p.stdout)
    assert r['status'] == 'ok' and sorted(r['outputs']) == ['f', 'k', 'y'], (backend, r.get('code'), r.get('message'))
print('PASS Prelookup fraction / index ports into Interpolation Using Prelookup, python and c')
