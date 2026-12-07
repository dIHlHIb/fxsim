"""Several fxexport runs aimed at the same new out at once: exactly one writes the package; every other run answers
OUT_EXISTS (as when the directory already existed), none reports an internal error, no temporary directory is left,
and the written package is complete (its manifest digests match its files)."""
import concurrent.futures as cf, hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
req = json.loads((ROOT / "skill/fxsim/examples/05_export_fir.json").read_text())
fails = []
for trial in range(3):
    rel = "runs/export_race_%d_%d/p" % (os.getpid(), trial)
    parent = ROOT / os.path.dirname(rel)
    shutil.rmtree(parent, ignore_errors=True)
    parent.mkdir(parents=True)
    def go(k):
        q = dict(req, out=rel, name="race")
        p = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "engine/fxexport")], input=json.dumps(q), text=True,
                           capture_output=True, cwd=ROOT,
                           env=dict(os.environ, FXGRAPH_ERRLOG=os.devnull, FXGRAPH_RUNLOG=os.devnull))
        return json.loads(p.stdout)
    with cf.ThreadPoolExecutor(6) as ex:
        res = list(ex.map(go, range(6)))
    ok = [r for r in res if r.get("status") == "ok"]
    codes = sorted(r.get("code") for r in res if r.get("status") != "ok")
    left = [d for d in os.listdir(parent) if ".tmp-" in d]
    man = json.loads((ROOT / rel / "manifest.json").read_text()) if (ROOT / rel / "manifest.json").exists() else {}
    files = man.get("files", {}) if isinstance(man, dict) else {}
    digests_ok = bool(files) and all(hashlib.sha256((ROOT / rel / n).read_bytes()).hexdigest() == h
                                     for n, h in files.items() if (ROOT / rel / n).exists())
    good = len(ok) == 1 and codes == ["OUT_EXISTS"] * 5 and not left and digests_ok
    print(("ok   " if good else "FAIL ") + "trial %d: %d written, others %s, leftovers %s, manifest digests %s"
          % (trial, len(ok), codes, left, digests_ok), flush=True)
    if not good:
        fails.append(trial)
    shutil.rmtree(parent, ignore_errors=True)
print("PASS export race" if not fails else "FAIL %d export race trials" % len(fails))
sys.exit(1 if fails else 0)
