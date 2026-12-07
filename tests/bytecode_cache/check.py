"""The build's bytecode cache never changes what the tools answer. Each case runs a copy of the tree (made without git,
as from the release ZIP):
- the build prepares a checked-hash cache, and the answer equals the answer from plain source;
- an older timestamp cache is replaced, even after a same-size edit with the mtime put back;
- an edited source is read, not its stale cache;
- a cache with another Python's magic number is ignored;
- a PYTHON that is missing, or is not a Python, leaves a successful build that runs from source;
- a cache that cannot be written leaves a successful build that runs from source;
- a tree extracted from a ZIP (no git metadata) builds its cache and answers the same."""
import argparse, json, os, py_compile, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser(); ap.add_argument('--tree', type=Path, default=HERE.parents[1]); TREE = ap.parse_args().tree.resolve()
REQ = {"design": {"blocks": {"u": {"type": "Inport"}, "g": {"type": "Gain", "Gain": "3"}, "y": {"type": "Outport"}},
                  "lines": [{"src": "u", "dst": "g"}, {"src": "g", "dst": "y"}]},
       "inputs": {"u": {"s": 1, "wl": 16, "fl": 0, "ints": [1, 2, 3]}}, "engine": "python"}
env = dict(os.environ, FXGRAPH_RUNLOG=os.devnull, FXGRAPH_ERRLOG=os.devnull)
SKIP = {".git", "runs", "__pycache__"}
fails = []


def copy_tree(dst):
    """The product files only (no git needed): everything but .git, runs and caches; the C cores are built again."""
    for src in TREE.rglob("*"):
        rel = src.relative_to(TREE)
        if SKIP & set(rel.parts) or src.suffix == ".pyc" or not src.is_file():
            continue
        if rel.as_posix() in ("engine/fxchain_core", "engine/fxgraph_core"):
            continue
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst / rel)
    (dst / "runs").mkdir(exist_ok=True)


def build(t, python=sys.executable):
    return subprocess.run(["sh", str(t / "engine/build.sh")], capture_output=True, text=True, env=dict(env, PYTHON=python))


def reply(t, *flags):
    p = subprocess.run([sys.executable, *flags, str(t / "engine/fxgraph")], input=json.dumps(REQ) + "\n", text=True,
                       capture_output=True, env=env, timeout=120)
    return p.stdout + p.stderr


def run(t):
    r = json.loads(reply(t, "-B"))
    return r["outputs"], r["compiled_types"]


def pycs(t):
    return sorted(t.rglob("*.pyc"))


def flags(t):
    return {int.from_bytes(p.read_bytes()[4:8], "little") for p in pycs(t)}


def clear(t):
    for d in list(t.rglob("__pycache__")):
        shutil.rmtree(d, ignore_errors=True)


def expect(what, ok):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        fails.append(what)


MARK = "accepted types: "
NOPE = {"design": {"blocks": {"u": {"type": "Inport"}, "g": {"type": "Nope"}, "y": {"type": "Outport"}},
                   "lines": [{"src": "u", "dst": "g"}, {"src": "g", "dst": "y"}]},
        "inputs": {"u": {"s": 1, "wl": 16, "fl": 0, "ints": [1]}}}


def refusal(t):
    p = subprocess.run([sys.executable, "-B", str(t / "engine/fxgraph")], input=json.dumps(NOPE) + "\n", text=True,
                       capture_output=True, env=env, timeout=120)
    return json.loads(p.stdout)["message"]
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp) / "t"
    copy_tree(t)
    b0 = subprocess.run(["sh", "-c", "cd engine && clang -O2 -std=c99 -ffp-contract=off -o fxchain_core fxchain_core.c -lm "
                         "&& clang -O2 -std=c99 -ffp-contract=off -o fxgraph_core fxgraph_core.c -lm"], cwd=t, capture_output=True)
    assert b0.returncode == 0, b0.stderr
    BASE = run(t)                                       # plain source, no cache anywhere
    assert not pycs(t)
    b = build(t)
    expect("build prepares a checked-hash cache", b.returncode == 0 and "bytecode ok" in b.stdout and len(pycs(t)) > 20)
    expect("every cached file is checked-hash (flags 3)", flags(t) == {3})
    expect("answers with the cache", run(t) == BASE)

    # an older timestamp cache, then a same-size edit with the mtime put back: the build must replace the cache
    clear(t)
    subprocess.run([sys.executable, "-m", "compileall", "-q", "engine", "ref", "fxsim"], cwd=t, check=True)
    expect("setup: a timestamp cache exists (flags 0)", flags(t) == {0})
    lib = t / "engine/fxgraph_lib.py"
    src, st = lib.read_text(), lib.stat()
    assert MARK in src
    edited = src.replace(MARK, "ACCEPTED types: ", 1)          # same size, visible in a refusal
    assert len(edited.encode()) == len(src.encode()) and edited != src
    lib.write_text(edited)
    os.utime(lib, ns=(st.st_atime_ns, st.st_mtime_ns))
    b = build(t)
    expect("after a timestamp cache the build writes checked-hash entries only", b.returncode == 0 and flags(t) == {3})
    expect("the same-size, same-mtime edit is what runs", "ACCEPTED types: " in refusal(t))
    lib.write_text(src.replace(MARK, "accepted-types: ", 1))     # edited after the build: read from source
    expect("an edited source is read, not its stale cache", "accepted-types: " in refusal(t))
    lib.write_text(src); os.utime(lib, ns=(st.st_atime_ns, st.st_mtime_ns))
    build(t)
    expect("restored source answers again", run(t) == BASE and "accepted types: " in refusal(t))

    # a cache from another Python: change the magic number of every cached file -> ignored, answers unchanged
    for pc in pycs(t):
        raw = bytearray(pc.read_bytes()); raw[0] ^= 0xFF; pc.write_bytes(bytes(raw))
    expect("a cache with another magic number is ignored", run(t) == BASE)
    clear(t)

    # a PYTHON that is missing or is not a Python
    for bad in ("/nonexistent/python", "/bin/true"):
        b = build(t, bad)
        expect(f"PYTHON={bad}: build succeeds, says skipped, writes no cache",
               b.returncode == 0 and "bytecode skipped" in b.stderr and "bytecode ok" not in b.stdout and not pycs(t))
        expect(f"PYTHON={bad}: the tools answer from source", run(t) == BASE)

    # a cache that cannot be written (a plain file where each __pycache__ directory would go)
    blocked = sorted({py.parent for d in ("engine", "ref", "fxsim") for py in (t / d).rglob("*.py")})
    for d in blocked:
        (d / "__pycache__").write_text("")
    b = build(t)
    expect("unwritable cache: the build succeeds and says the bytecode was skipped",
           b.returncode == 0 and "build ok" in b.stdout and "bytecode skipped" in b.stderr)
    expect("unwritable cache: nothing cached and the tools answer from source", not pycs(t) and run(t) == BASE)
    for d in blocked:
        (d / "__pycache__").unlink()

    # a tree extracted from a ZIP (no git metadata, modes restored by the reader as a user would)
    z = Path(tmp) / "pkg.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(t.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and f.name not in ("fxchain_core", "fxgraph_core"):
                zf.write(f, f.relative_to(t).as_posix())
    x = Path(tmp) / "x"
    with zipfile.ZipFile(z) as zf:
        zf.extractall(x)
    for f in x.rglob("*"):
        if f.is_file():
            f.chmod(0o755 if f.parent.name == "engine" and "." not in f.name else 0o644)
    b = build(x)
    expect("ZIP without git: build ok with a checked-hash cache",
           b.returncode == 0 and "bytecode ok" in b.stdout and not (x / ".git").exists() and flags(x) == {3})
    expect("ZIP without git: same answer", run(x) == BASE)
print("PASS bytecode cache cases" if not fails else "FAIL %d bytecode cache cases" % len(fails))
sys.exit(bool(fails))
