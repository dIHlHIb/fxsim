"""Two speed-ups that must not change an answer:
(a) large MATLAB arrays remember per 256-wide block whether they hold complex values; after any sequence of indexed
    writes (real or complex, any block, round trips) the remembered answer equals a full scan of the values;
(b) ref/fxcore._parse_fixdt and _quant_param remember results; they equal the uncached functions on every input
    (equal values of different types, every (s, w, f)), and an unhashable argument raises exactly the original error."""
import random, sys
from fractions import Fraction
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "ref"))
from fxsim import _marith as ar
from fxsim._marray import Array, BlockData
import fxcore
fails = []
def expect(what, ok):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok: fails.append(what)

# (a) ---------------------------------------------------------------------------------------------------------
def full_scan(x):
    t = (lambda v: isinstance(v, (complex, ar.IQ))) if ar.isfi(x) else (lambda v: isinstance(v, complex))
    return any(t(v) for v in x.data)
rng = random.Random(20261205)
fi_kind = None
try:
    from fxsim import _fixed
    fi_kind = _fixed.numerictype(1, 16, 8)
except Exception:
    pass
for kind, real, cplx in (("double", lambda: rng.uniform(-1, 1), lambda: complex(rng.uniform(-1, 1), 1)),) + \
        (((fi_kind, lambda: rng.randrange(-100, 100), lambda: ar.IQ(rng.randrange(-100, 100), 1)),) if fi_kind else ()):
    for n in (1024, 1500, 4000):                       # BlockData sizes, a last partial block included
        x = Array(n, 1, tuple(real() for _ in range(n)), kind)
        mism = 0
        for step in range(300):
            k = rng.choice([0, 255, 256, n - 1, rng.randrange(n)])
            v = cplx() if rng.random() < 0.3 else real()
            x = Array(n, 1, BlockData.update(x.data, [k], [v]), kind)
            if step % 50 == 49:                         # clear every complex value again: answer must return to False
                offs = [i for i, w in enumerate(x.data) if isinstance(w, (complex, ar.IQ))]
                x = Array(n, 1, BlockData.update(x.data, offs, [real() for _ in offs]), kind)
            mism += ar.complex_data(x) != full_scan(x)
        expect(f"(a) {('fi' if kind is fi_kind else 'double')} array of {n}: cached complex answer = full scan after "
               f"300 writes", mism == 0 and isinstance(x.data, BlockData))

# (b) ---------------------------------------------------------------------------------------------------------
pf, qp = fxcore._parse_fixdt, fxcore._quant_param
texts = ["fixdt(1,16,8)", " fixdt(0, 8, 2) ", "fixdt('sfix16_En8')", "fixdt(true,8,2)", "fixdt(1,16,2^-8,0)",
         "fixdt(1,8,2^3)", "double", "fixdt(1,1_6,8)", "fixdt(1,16,8)"] * 2
expect("(b) _parse_fixdt cached = uncached", all(pf(t) == pf.uncached(t) for t in texts))
vals = [0.1, 1, 1.0, Fraction(1), True, -0.0, 0.0, 2.5, -2.5, 1e9, -1e9, Fraction(1, 3), 3.999, "0.25"]
types = [(1, 8, 4), (0, 8, 4), (1, 16, 15), (1, 4, 0), (True, 8, 4), (1, 8, -2)]
ok = all(qp(v, *t) == qp.uncached(v, *t) for _ in range(2) for v in vals for t in types)
expect("(b) _quant_param cached = uncached (equal values of other types, every type, repeated)", ok)
def raised(fn, *a):
    try:
        return ("value", fn(*a))
    except Exception as e:
        return ("error", type(e).__name__, str(e))
expect("(b) unhashable argument: the original outcome", raised(pf, ["fixdt(1,8,4)"]) == raised(pf.uncached, ["fixdt(1,8,4)"])
       and raised(qp, [1], 1, 8, 4) == raised(qp.uncached, [1], 1, 8, 4))
expect("(b) errors are not remembered", raised(qp, float("nan"), 1, 8, 4) == raised(qp.uncached, float("nan"), 1, 8, 4)
       and raised(qp, "x", 1, 8, 4) == raised(qp.uncached, "x", 1, 8, 4))
print("PASS perf cache cases" if not fails else "FAIL %d perf cache cases" % len(fails))
sys.exit(bool(fails))
