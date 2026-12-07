"""The reciprocal reader must preserve the dialog and the resulting single-LSB differences."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[2]
def call(tool,req):
    a = json.loads(subprocess.run([sys.executable,"-I","-B",str(root/"engine"/tool)],input=json.dumps(req),text=True,capture_output=True).stdout)
    assert a["status"] == "ok", a
    return a

(root/"runs").mkdir(exist_ok=True)
with TemporaryDirectory(dir=root/"runs") as temp:
    words = [205,221,237,253,269]
    for mode in ("Floor","Nearest","Ceiling","Convergent","Round","Zero"):
        d = dict(blocks=dict(x=dict(type="Inport"),q=dict(type="Math",Operator="reciprocal",
                 OutDataTypeStr="fixdt(0,24,18)",RndMeth=mode,SaturateOnIntegerOverflow="on"),y=dict(type="Outport")),
                 lines=[dict(src="x",dst="q"),dict(src="q",dst="y")])
        package = Path(temp)/mode
        call("fxexport",dict(design=d,inputs=dict(x=dict(s=0,wl=16,fl=12,ints=words)),name="inverse",out=str(package)))
        model = call("fxslx",dict(op="read",path=str(package/"inverse.slx"),scope="DUT"))
        assert model["design"]["blocks"]["q"]["RndMeth"] == mode
        y = json.loads((package/"inverse_io.json").read_bytes())["outputs"][0]
        base = 2**30
        expected = [(base//w if mode in ("Floor","Zero") else -(-base//w) if mode == "Ceiling"
                     else (2*base+w)//(2*w)) for w in words]
        assert list(map(int,y["ints"])) == expected
print("PASS reciprocal roundtrip: six modes, thirty words")
