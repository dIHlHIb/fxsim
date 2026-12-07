"""Exercise save_system -> saved_model with real sidecars and no authored JSON graph."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import subprocess

here = Path(__file__).resolve().parent
root = here.parents[1]
(root / "runs").mkdir(exist_ok=True)
with TemporaryDirectory(dir=root/"runs") as scratch:
    tmp = Path(scratch)
    (tmp/"author.m").write_bytes((here/"author.m").read_bytes())
    subprocess.run([root/"fxsim-matlab", "-batch", "author"], cwd=tmp, check=True)
    model = tmp/"portDelay.slx"
    dest = tmp/"delivery"
    manifest = tmp/"portDelay_manifest.json"
    io = tmp/"portDelay_io.json"
    original_manifest = manifest.read_bytes()
    original_io = io.read_bytes()

    def call(**options):
        req = dict(saved_model=str(model), out=str(dest), **options)
        p = subprocess.run([root/"engine/fxexport"], input=json.dumps(req), capture_output=True,text=True)
        return json.loads(p.stdout)

    def refused():
        result = call()
        assert result["status"] == "error" and result["code"] == "BAD_INPUT" and not dest.exists(), result

    for synthetic, corrupt_word in [(True,False),(False,False),(False,True)]:
        mf = json.loads(original_manifest)
        if synthetic:
            mf["check_only_zero_sources"] = ["drive"]
        else:
            rows = json.loads(original_io)
            rows["outputs"][0]["ints"][2] = "8"
            io.write_text(json.dumps(rows))
            if corrupt_word:
                mf["files"][io.name] = hashlib.sha256(io.read_bytes()).hexdigest()
        manifest.write_text(json.dumps(mf))
        refused()
        io.write_bytes(original_io)
    manifest.write_bytes(original_manifest)
    assert call(design={})["status"] == "error" and not dest.exists()
    result = call()
    assert result["status"] == "ok", result
    y = json.loads((dest/io.name).read_bytes())["outputs"][0]
    assert (y["type"],list(map(int,y["ints"])),y["t"]) == ("1,12,3",[0,10,-16,28,0],[0,.25,.5,.75,1])
    assert call()["code"] == "OUT_EXISTS"
print("PASS saved SLX, bound stimulus, time, type, output words and refusal controls")
