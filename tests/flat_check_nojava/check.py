"""The flat-model checker written by save_system runs on a MATLAB without Java: every Java call sits inside the
`if usejava('jvm')` branch of filehash, which otherwise uses the plain MATLAB SHA-256 (checked on the FIPS 180-2
vectors first, the same routine as fxexport's checker), and the loaded-file check compares name and SHA-256, not
Java canonical paths. (This test reads the checker source; it does not run MATLAB.)"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
src = (ROOT / "fxsim/flat_check.m.in").read_text()
fails = 0


def check(label, ok):
    global fails
    print(("ok   " if ok else "FAIL ") + label)
    fails += not ok


lines = src.splitlines()
start = next((i for i, l in enumerate(lines) if l.strip() == "if usejava('jvm')"), None)
end = next((i for i in range(start or 0, len(lines)) if lines[i].strip() == "end"), None) if start is not None else None
java_lines = [i for i, l in enumerate(lines) if "java." in l.lower()]
check("filehash has a usejava('jvm') branch", start is not None and end is not None)
check("every Java call is inside that branch", bool(java_lines) and all(start < i < end for i in java_lines))
check("no Java canonical path", "getCanonicalPath" not in src)
check("plain SHA-256 is self-checked on both FIPS 180-2 vectors",
      "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad" in src
      and "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1" in src)
fx = (ROOT / "engine/fxexport_lib.py").read_text()
a = src[src.index("function h=sha256_plain"):].split("\nfunction y=rotr32")[0]
b = fx[fx.index("function h = sha256_plain"):].split("\nfunction y = rotr32")[0]
norm = lambda s: re.sub(r"%.*", "", s.replace("%%", "%")).replace(" ", "").replace("\n", "")
check("plain SHA-256 is fxexport's routine", norm(a) == norm(b))
print("PASS flat check without Java" if not fails else "FAIL %d flat check without Java" % fails)
sys.exit(1 if fails else 0)
