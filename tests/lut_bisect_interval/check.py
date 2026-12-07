"""Pin the 1-D lookup interval search through the plan (ref/fxcore.py _lut1d_planned_interval) to the linear scan it
replaces: the same index k on every query, and the linear scan itself wherever the breakpoints are not strictly
increasing Fractions or the input is not a Fraction (binary search never called there). Breakpoints on fixed-point
grids (the shape _lut_setup produces), table sizes 2 .. 5000; queries on every breakpoint (or a sample of them on large
tables), just above and below each, one grid step above and below, midpoints, both ends, far outside, random points,
clipped as _blk_lut1d clips them and unclipped. Seeded: the same queries on every run."""
from fractions import Fraction
from pathlib import Path
import random
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / "ref"))
import fxcore as fc


def old_scan(bq, uu, last):
    """The linear scan of _blk_lut1d as it was before the plan's binary search, verbatim."""
    k = 0
    while k < last - 1 and uu >= bq[k + 1]:
        k += 1
    return k


calls = {"bisect": 0, "check": 0}
real_bisect, real_check = fc.bisect_right, fc._lut_strict_fractions


def counted_bisect(*a, **kw):
    calls["bisect"] += 1
    return real_bisect(*a, **kw)


def counted_check(bq):
    calls["check"] += 1
    return real_check(bq)


fc.bisect_right, fc._lut_strict_fractions = counted_bisect, counted_check
rng = random.Random(20261205)


def grid_table(n):
    """n strictly increasing breakpoints on the grid 2^-F (gaps of one grid step included), F in 0 .. 24."""
    F = rng.randint(0, 24)
    step = Fraction(1, 1 << F)
    start = rng.randint(-(1 << 20), 1 << 20)
    gaps = [1 if rng.random() < 0.3 else rng.randint(1, 1 << rng.randint(1, 16)) for _ in range(n - 1)]
    nums = [start]
    for g in gaps:
        nums.append(nums[-1] + g)
    return [Fraction(x) * step for x in nums], step


def queries(bq, step):
    n, last = len(bq), len(bq) - 1
    tiny = step / (1 << rng.randint(1, 40))
    sel = range(n) if n <= 256 else sorted(set(list(range(8)) + list(range(n - 8, n)) + rng.sample(range(n), 120)))
    qs = []
    for j in sel:
        b = bq[j]
        qs += [b, b + tiny, b - tiny, b + step, b - step]
        if j < last:
            qs.append((b + bq[j + 1]) / 2)
    span = bq[last] - bq[0]
    qs += [bq[0], bq[last], bq[0] - span - 1, bq[last] + span + 1, Fraction(-(10 ** 12)), Fraction(10 ** 12),
           bq[0] - tiny, bq[last] + tiny]
    qs += [bq[0] + span * Fraction(rng.randint(0, 1 << 30), 1 << 30) for _ in range(min(64, 4 * n))]
    return qs


def check_table(bq, qs, expect_fast):
    """Every query on one plan (the verdict computed once for this list), clipped and unclipped."""
    plan, last = {}, len(bq) - 1
    c0, b0 = calls["check"], calls["bisect"]
    m = 0
    for q in qs:
        for uu in (min(max(q, bq[0]), bq[last]), q):
            got, want = fc._lut1d_planned_interval(plan, bq, uu, last), old_scan(bq, uu, last)
            assert got == want, (len(bq), bq[:3], uu, got, want)
            m += 1
    assert calls["check"] - c0 == 1, "the breakpoint check must run once per list"
    assert plan["interval"][0] is bq and plan["interval"][1] is expect_fast
    if expect_fast:
        assert calls["bisect"] - b0 == m
    else:
        assert calls["bisect"] == b0, "binary search used on a table that is not strictly increasing Fractions"
    return m


# 1. strictly increasing grid tables, sizes 2 .. 5000 (log-uniform, plus the end sizes), >= 100,000 queries
sizes = [2, 3, 4, 4096, 5000]
nq = ntab = hits = 0
while nq < 120000 or ntab < len(sizes):
    n = sizes[ntab] if ntab < len(sizes) else int(round(2 * 2500 ** rng.random()))
    bq, step = grid_table(n)
    qs = queries(bq, step)
    bset = set(bq)
    hits += sum(1 for q in qs if q in bset)
    nq += check_table(bq, qs, True)
    ntab += 1
assert nq >= 100000
print(f"PASS {nq} queries on {ntab} strictly increasing tables (sizes 2 .. 5000, {hits} exact breakpoint hits): "
      f"binary search index == linear scan index")

# 2. one list, many samples: the verdict is computed once; a new list (even with equal values) is checked again
bq, step = grid_table(300)
plan = {}
c0 = calls["check"]
for q in queries(bq, step):
    fc._lut1d_planned_interval(plan, bq, min(max(q, bq[0]), bq[-1]), len(bq) - 1)
assert calls["check"] - c0 == 1
copy_ = list(bq)
assert fc._lut1d_planned_interval(plan, copy_, bq[5], len(bq) - 1) == 5 and calls["check"] - c0 == 2
assert plan["interval"][0] is copy_
print("PASS breakpoint check once per list, again for a new list")

# 3. not strictly increasing, or not all Fractions, or a non-Fraction input: the linear scan, binary search never called
bad = 0
for t in range(240):
    n = rng.randint(2, 160)
    bq, step = grid_table(n)
    kind = t % 6
    if kind == 0:   # one tie
        j = rng.randint(1, n - 1)
        bq[j] = bq[j - 1]
    elif kind == 1:   # one step down
        j = rng.randint(1, n - 1)
        bq[j] = bq[j - 1] - step
    elif kind == 2:   # decreasing
        bq.reverse()
    elif kind == 3:   # shuffled
        rng.shuffle(bq)
        if all(a < b for a, b in zip(bq, bq[1:])):
            bq.reverse()
    elif kind == 4:   # constant
        bq = [bq[0]] * n
    else:   # strictly increasing but one entry an int / float (equal value): not all Fractions
        j = rng.randrange(n)
        bq[j] = float(bq[j]) if bq[j].denominator != 1 or rng.random() < 0.5 else int(bq[j])
    nq_ = check_table(bq, queries([b if isinstance(b, Fraction) else Fraction(b) for b in bq], step), False)
    bad += nq_
assert not fc._lut_strict_fractions([Fraction(1)]) and not fc._lut_strict_fractions([])
bq = [Fraction(k, 4) for k in range(50)]   # 0 .. 12.25
plan, b0, fast = {}, calls["bisect"], 0
for q in (0.5, 2.5, 13.0, -1.0, float("nan"), float("inf"), float("-inf"), 3, Fraction(5, 2)):
    for uu in (min(max(q, bq[0]), bq[-1]), q):
        fast += type(uu) is Fraction
        assert fc._lut1d_planned_interval(plan, bq, uu, 49) == old_scan(bq, uu, 49), (q, uu)
assert calls["bisect"] == b0 + fast and fast == 6   # 13.0 / inf / -1.0 / -inf clip to a breakpoint; 5/2 twice
print(f"PASS {bad} queries on 240 tables that are not strictly increasing Fractions, and 12 non-Fraction queries: "
      f"linear scan, binary search not called")
