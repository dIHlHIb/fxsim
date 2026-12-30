#!/usr/bin/env python3
"""python3 -B selftest.py     is this copy whole and does it compute here what it computed where it was made? No MATLAB, no network, about a minute.
1. every file against MANIFEST.sha256; 2. the compiled program of fxgraph answers; 3. the examples of examples/ for fxgraph: the reply
must equal the stored one but for times and the list of blockers, which has a time limit; 4. the accumulator of README.md: 31 + 2 in eight bits wraps to -31; 5. a word of 200 bits through a delay.
The stored replies are fxsim's own. Passing says the installation is good; it does not compare anything with MATLAB: the check script of an exported package does."""
import hashlib, json, os, subprocess, sys
for _k in ("FXGRAPH_ERRLOG", "FXGRAPH_RUNLOG", "FXGRAPH_RESULTS"): os.environ.pop(_k, None)   # so that this test writes into this folder only
ROOT = os.path.dirname(os.path.abspath(__file__)); EX = os.path.join(ROOT, "examples"); bad = []
TOOL = {"01_sim_iir": "fxgraph", "02_overflow_summary": "fxgraph", "10_blocks_mix": "fxgraph",
        "20_err_typo_param": "fxgraph", "21_err_double_in_fxgraph": "fxgraph", "22_err_algebraic_loop": "fxgraph", "23_err_inherited_loop_type_mismatch": "fxgraph"}


def say(ok, what, why=""):
    print(("ok    " if ok else "FAILED ") + what + (": " + why if why else ""), flush=True)
    if not ok:
        bad.append(what)


def bare(x):
    if isinstance(x, dict):
        return {k: bare(v) for k, v in x.items() if k not in ("timing_ms", "run", "time", "elapsed_s", "wall_s", "blockers")}
    return [bare(v) for v in x] if isinstance(x, list) else x


def same(a, b):
    """stored a against new b; a long list may be stored as its first items and a last one that says how many follow"""
    if isinstance(a, dict) and isinstance(b, dict):
        return sorted(a) == sorted(b) and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        cut = bool(a) and isinstance(a[-1], str) and a[-1].startswith("...") and not (b and b[-1] == a[-1])
        n = len(a) - 1 if cut else len(a)
        return (len(b) >= n if cut else len(b) == n) and all(same(x, y) for x, y in zip(a[:n], b))
    return a == b


gone = []
for l in open(os.path.join(ROOT, "MANIFEST.sha256"), encoding="utf-8"):
    h, _, f = l.rstrip("\n").partition("  ")
    try:
        if hashlib.sha256(open(os.path.join(ROOT, f), "rb").read()).hexdigest() != h:
            gone.append(f + " differs")
    except OSError:
        gone.append(f + " is missing")
say(not gone, "files against MANIFEST.sha256", ", ".join(gone[:5]))
for n, tool in TOOL.items():
    want = json.load(open(os.path.join(EX, n + ".result.json"), encoding="utf-8"))["stdout"]
    p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "engine", tool)], stdin=open(os.path.join(EX, n + ".json"), "rb"), capture_output=True, cwd=ROOT)
    try:
        got = json.loads(p.stdout)
    except ValueError:
        say(False, n, (p.stderr or p.stdout).decode("utf-8", "replace").strip()[-200:]); continue
    a, b = bare(want), bare(got)
    say(same(a, b), "example " + n, "" if same(a, b) else "differs in " + ", ".join(k for k in sorted(set(a) | set(b)) if not same(a.get(k), b.get(k)))[:150])
q = json.load(open(os.path.join(EX, "01_sim_iir.json"), encoding="utf-8")); q["engine"] = "c"   # refused where the compiled program is missing
p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "engine", "fxgraph")], input=json.dumps(q).encode(), capture_output=True, cwd=ROOT)
try: got = json.loads(p.stdout)
except ValueError: got = {"message": (p.stderr or p.stdout).decode("utf-8", "replace")[-200:]}
say(got.get("status") == "ok", "the compiled program answers", "" if got.get("status") == "ok" else str(got.get("message")))
p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "engine", "fxgraph")], stdin=open(os.path.join(EX, "accumulator.json"), "rb"), capture_output=True, cwd=ROOT)
try: got = json.loads(p.stdout)["outputs"]["y"]["ints"]
except (ValueError, KeyError): got = (p.stdout + p.stderr)[-200:]
say(got == [124, -124], "accumulator: 31 + 2 in eight bits wraps to -31", "" if got == [124, -124] else str(got))
q = {"design": {"blocks": {"x": {"type": "Inport"}, "D": {"type": "UnitDelay", "InitialCondition": "0"}}, "lines": [{"src": "x", "dst": "D"}]}, "inputs": {"x": {"s": 1, "wl": 200, "fl": 0, "ints": [-2 ** 199, 2 ** 130 + 5, 7]}}, "outputs": ["D"]}
got = (json.loads(subprocess.run([sys.executable, "-I", os.path.join(ROOT, "engine", "fxgraph")], input=json.dumps(q).encode(), capture_output=True, cwd=ROOT).stdout or b"{}").get("outputs") or {}).get("D", {}).get("ints")
say(got == [0, -2 ** 199, 2 ** 130 + 5], "a word of 200 bits keeps every bit through a delay", "" if got == [0, -2 ** 199, 2 ** 130 + 5] else str(got)[:150])
print("SELF-TEST PASSED" if not bad else "SELF-TEST FAILED: %d" % len(bad)); sys.exit(1 if bad else 0)
