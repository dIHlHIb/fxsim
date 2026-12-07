"""Check typed root declarations through both JSON commands, including the original request binding."""
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[2]
(root/"runs").mkdir(exist_ok=True)
def call(tool,q):
    return json.loads(subprocess.run([root/"engine"/tool],input=json.dumps(q),text=True,capture_output=True).stdout)

with TemporaryDirectory(dir=root/"runs") as work:
    for idx,(decl,record,valid) in enumerate([
        ("fixdt(1, 11, 2)",dict(s=1,wl=11,fl=2,ints=[-2,1]),True),
        ("int16",dict(type=dict(s=1,wl=16,fl=0),ints=[-3,4]),True),
        ("boolean",dict(type="boolean",ints=[0,1]),True),
        ("fixdt(1,8,2)",dict(s=0,wl=8,fl=2,ints=[2,1]),False),
        ("fixdt(1,8,2)",dict(s=1,wl=8,fl=1,ints=[2,1]),False),
        ("boolean",dict(s=0,wl=1,fl=0,ints=[0,1]),False),
        ("Inherit: auto",dict(s=1,wl=8,fl=0,ints=[2,1]),False)]):
        d = dict(blocks=dict(x=dict(type="Inport",OutDataTypeStr=decl),y=dict(type="Outport")),
                 lines=[dict(src="x",dst="y")])
        q = dict(design=d,inputs=dict(x=record))
        dest = Path(work)/str(idx)
        g = call("fxgraph",q)
        e = call("fxexport",dict(q,out=str(dest),name="typedRoot"))
        if valid:
            assert e["status"] == g["status"] == "ok", (e,g)
            y = g["outputs"]["y"]
            assert y.get("ints",y.get("bool")) == record["ints"]
            assert json.loads((dest/"manifest.json").read_bytes())["request_sha256"] == hashlib.sha256(
                json.dumps(d,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        else:
            assert all(a["status"] == "error" and a["where"] == "design.blocks.x.OutDataTypeStr" for a in (g,e)), (g,e)
            assert not dest.exists()
print("PASS 7 root-type pairs, graph values and export request digests")
