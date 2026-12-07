"""Lock: double power with an integer exponent is the exact value rounded once to binary64, on every host.

For 0.89982799138752956 .^ 3 the correctly rounded value is 3fe7508b67ee5086, while x*x*x and some host pow
implementations give ...85. The expectation here is float(Fraction(x) ** n), which does not
depend on the host libm. A fake pow that is one ulp off proves that no integer-exponent path calls the host pow."""
import json
import math
import os
import random
import struct
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

TREE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(TREE))
sys.dont_write_bytecode = True

from fxsim import _marray, _mloop, _mtypedloop, _mdisplay  # noqa: E402
from fxsim._marray import Array, binary, power, integer_power  # noqa: E402
from fxsim._backend import FxError  # noqa: E402

CEX = 0.89982799138752956
CEX_HEX = "3fe7508b67ee5086"   # float(Fraction(CEX) ** 3), checked in main()
fails = []


def hx(v):
    return struct.pack(">d", v).hex()


def check(label, got, want):
    signed = isinstance(got, float) and isinstance(want, float)
    if not (got == want and (not signed or math.copysign(1, got) == math.copysign(1, want))):
        fails.append("%s: got %r want %r" % (label, got, want))


def exact(x, n):
    return float(Fraction(x) ** n)


class OffByOnePow:
    """operator stand-in: pow one ulp high except on the exact bases 0 and +-1."""
    def __getattr__(self, name):
        import operator
        return getattr(operator, name)

    @staticmethod
    def pow(a, b):
        r = a ** b
        return r if a in (0, 1, -1) or not math.isfinite(r) else math.nextafter(r, math.inf)


def sweep(n_values):
    rng = random.Random(20261203)
    xs = []
    for _ in range(n_values):
        kind = rng.randrange(4)
        if kind == 0:
            x = rng.uniform(-4, 4)
        elif kind == 1:
            x = rng.uniform(0.5, 2)
        elif kind == 2:
            x = math.ldexp(rng.uniform(1, 2), rng.randrange(-200, 200)) * rng.choice((1, -1))
        else:
            x = struct.unpack(">d", struct.pack(">Q", rng.getrandbits(63)))[0]   # any finite positive bit pattern
            if not math.isfinite(x) or x == 0:
                x = 1.5
        xs.append(x)
    return xs


def run_power_paths(xs, exps):
    count = 0
    for x in xs:
        for n in exps:
            try:
                want = exact(x, n)
            except (OverflowError, ZeroDivisionError):
                want = None
            try:
                got = power(x, float(n))
            except (OverflowError, ZeroDivisionError):
                got = None
            except FxError:
                continue
            if got is not None and math.isinf(got):
                got = None   # x * x for n == 2 overflows to Inf, the others raise; both are refused downstream
            if got != want or (got == 0 and math.copysign(1, got) != math.copysign(1, want)):
                fails.append("power(%s, %d): got %r want %r" % (x.hex(), n, got, want))
            count += 1
    return count


def main():
    # 1. the counterexample through power(), binary() scalar and array forms
    check("cex exact value", hx(exact(CEX, 3)), CEX_HEX)
    check("power(cex, 3)", hx(power(CEX, 3.0)), CEX_HEX)
    check("integer_power(cex, 3)", hx(integer_power(CEX, 3)), CEX_HEX)
    for op in ("^", ".^"):
        r = binary(op, Array(1, 1, (CEX,)), Array(1, 1, (3.0,)))
        check("binary %s scalar" % op, hx(r.data[0]), CEX_HEX)
    r = binary(".^", Array(1, 3, (CEX, CEX, CEX)), Array(1, 1, (3.0,)))
    check("binary .^ vector", [hx(v) for v in r.data], [CEX_HEX] * 3)
    r = binary(".^", Array(1, 2, (CEX, CEX)), Array(1, 2, (3.0, 3.0)))
    check("binary .^ elementwise", [hx(v) for v in r.data], [CEX_HEX] * 2)
    # the compiled loop paths bind the same power()
    check("loop power binding", _mloop.power is power and _mtypedloop.power is power, True)

    # 2. with a pow that is one ulp off, no integer-exponent result changes
    real_operator = _marray.operator
    _marray.operator = OffByOnePow()
    try:
        check("cex under off-by-one pow", hx(power(CEX, 3.0)), CEX_HEX)
        swept = run_power_paths(sweep(2000), range(-5, 8))
    finally:
        _marray.operator = real_operator
    swept += run_power_paths(sweep(500), (-10, -9, -8, -6, 8, 9, 10))

    # 3. IEEE edge cases
    edges = [((0.0, 3), 0.0), ((-0.0, 3), -0.0), ((-0.0, 2), 0.0), ((-0.0, 4), 0.0), ((0.0, 0), 1.0),
             ((-0.0, 0), 1.0), ((-1.0, 3), -1.0), ((-1.0, 4), 1.0), ((1.0, -7), 1.0), ((-2.0, 3), -8.0),
             ((-2.0, -3), -0.125), ((2.0, -1074), 5e-324), ((2.0, -1075), 0.0), ((-2.0, -1075), -0.0),
             ((0.5, 1074), 5e-324), ((-1e-110, 3), -0.0), ((1e-110, 3), 0.0), ((-1e-200, -3), None),
             ((1e200, 3), None), ((3.0, 1e300), None), ((-1.0, 1e300), 1.0)]
    for (b, n), want in edges:
        try:
            got = integer_power(b, n) if abs(n) <= 4096 else power(b, float(n))
        except (OverflowError, ZeroDivisionError):
            got = None
        except FxError:
            got = "refused"
        if want is None:
            check("edge %r^%r" % (b, n), got in (None, "refused"), True)
        else:
            check("edge %r^%r" % (b, n), got, want)
    for b, n in ((0.0, -1), (-0.0, -3)):
        try:
            integer_power(b, n)
            fails.append("edge %r^%r did not raise" % (b, n))
        except ZeroDivisionError:
            pass
    # a large pow-of-two exponent is decided without building the rational
    check("2^-(2^40)", integer_power(2.0, -(1 << 40)), 0.0)
    try:
        integer_power(1.0000001, 1 << 20)
        fails.append("1.0000001^(2^20) did not refuse")
    except FxError:
        pass
    check("0.75^(2^40) underflows", integer_power(0.75, 1 << 40), 0.0)
    check("-0.75^(2^40+1) underflows", integer_power(-0.75, (1 << 40) + 1), -0.0)
    check("1.5^(2^40) overflows", _raises(lambda: integer_power(1.5, 1 << 40), OverflowError), True)
    # the display scale is the correctly rounded power of ten (10^23 is not the host pow's 1.0000000000000001e23)
    check("display 10^23", integer_power(10.0, 23), 1e23)
    check("display 10^-5", integer_power(10.0, -5), 1e-05)

    # 4. end to end through the batch entry point
    script = ("x = 0.89982799138752956;\nfprintf('%.17g\\n', x .^ 3);\nfprintf('%.17g\\n', x ^ 3);\n"
              "fprintf('%.17g\\n', [x x] .^ 3);\nfprintf('%.17g\\n', [x x] .^ [3 3]);\n"
              "w = zeros(1,2);\nfor k = 1:2\n  w(k) = x ^ 3;\nend\nfprintf('%.17g\\n', w);\n")
    want_text = repr(float.fromhex("0x1.7508b67ee5086p-1"))
    with tempfile.TemporaryDirectory(dir=TREE / "tests" / "pow_exact") as wd:
        Path(wd, "probe.m").write_text(script)
        env = dict(os.environ, FXSIM_ROOT=str(TREE), PYTHONDONTWRITEBYTECODE="1")
        run = subprocess.run([sys.executable, "-B", str(TREE / "fxsim-matlab"), "-batch", "run('probe.m')"],
                             cwd=wd, env=env, capture_output=True, text=True, timeout=60)
    lines = run.stdout.split()
    if run.returncode or len(lines) != 8 or any(float(v) != float(want_text) for v in lines):
        fails.append("batch: exit %d stdout %r stderr %r" % (run.returncode, run.stdout, run.stderr[-300:]))

    print("power sweep: %d (x, n) pairs, exponents -10..10 except -7" % swept)
    for f in fails[:30]:
        print("FAIL", f)
    print("pow_exact: %d failures" % len(fails))
    return 1 if fails else 0


def _raises(fn, exc):
    try:
        fn()
    except exc:
        return True
    return False


if __name__ == "__main__":
    sys.exit(main())
