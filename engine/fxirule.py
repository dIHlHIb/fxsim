"""Lookup tables with the intermediate type by the internal rule, one rule for one to three dimensions, ASIC / FPGA and
host. Integers only. fxgraph_lib asks for it only where its own
rules refuse (Design._irule_form): Linear point-slope, Clip, priority Speed, the fraction type inherited.

types (signed, word, fraction); Wt, Ft: the table's word and fraction; C: the container 8 / 16 / 32 / 64 of an input word.
FRACTION BITS F of f = (u - b[k]) / (b[k+1] - b[k]), rounded with the block's rounding:
  ASIC: Wt
  host, 2 and 3 dimensions: Wt, at least 16 where every input is unsigned with at most 16 bits
  host, 1 dimension: Wt; unsigned input: max(Wt, 32 - max(Wt, C)), but 31 - Wt where C = 8 and Wt is 9 .. 15
  host: at most 31, or 32 with 'use last table value' (a signed table of 32 bits: 31)
  'use last table value': at or beyond the last breakpoint the last index and f = 0; f at most 1 - 2^-F (host: F 8, 16, 32 only)
INTERMEDIATE TYPE:
  ASIC (1, Wt + 1, Ft);  host, 2 and 3 dimensions, Wt <= 31: (1, 32, Ft + max(0, 15 - Wt));  host, 1 dimension: Wt <= 15
  (1, 64, Ft + F), Wt 16 .. 31 (1, 32, Ft);  host, all: a signed table of 32 bits (1, 32, Ft - 1), an unsigned one of 32 bits
  and every wider one (1, 64, Ft)
STEPS dimension 1 first: y = y0 + f * (y1 - y0), the difference exact; the product is cast into the intermediate type with two
  more bits, the start value and the sum into the intermediate type, each with the block's rounding and overflow. Falling
  steps are taken from their size on the host for tables of 32 bits and unsigned ones of 16 bits (1 dimension: up to 16).
  One cast into the output."""

import fxcore as fc

MARK = "a lookup table with the intermediate type by the internal rule, opened by its type rule: "


def container(w):
    return 8 if w <= 8 else 16 if w <= 16 else 32 if w <= 32 else 64


def raised_floor(bits, work, gain):
    """Least fraction bits of a 1-D host table, Speed, inherited fraction, signed work, unsigned input and breakpoints of at most
    16 bits. bits: the input's word; work: the intermediate word; gain: Fi - Ft. The fraction has Wt + gain bits, at least this:
    what the input's container leaves of 32 bits, and no more than what the intermediate's container leaves, moved by gain.
    All 175 recorded designs of this shape in tests/ agree; the cells they fill: a test"""
    return min(32 - container(bits), 32 - container(work) + gain)


def cast(n, frac, t, rm, sat):
    """n * 2^-frac into the type t: the stored integer."""
    k = frac - t[2]
    if k <= 0:
        q = n << -k
    else:
        q = n >> k
        r = n - (q << k)
        if r and rm not in ("Floor", "Simplest"):
            half = 1 << (k - 1)
            if rm == "Ceiling":
                q += 1
            elif rm == "Zero":
                q += n < 0
            elif r != half:
                q += r > half
            else:
                q += 1 if rm == "Nearest" else n > 0 if rm == "Round" else q & 1
    s, w = t[0], t[1]
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    if lo <= q <= hi:
        return q
    return fc._overflow(q, s, w, "Saturate" if sat else "Wrap")   # the engine's own cast: diagnostics count it


def quotient(n, d, rm):   # n >= 0, d > 0
    q, r = divmod(n, d)
    if not r or rm in ("Floor", "Simplest", "Zero"):
        return q
    if rm == "Ceiling" or 2 * r > d:
        return q + 1
    if 2 * r < d:
        return q
    return q + (q & 1) if rm == "Convergent" else q + 1


def plan(xts, tt, last, asic):
    """(F, the intermediate type, falling steps from their size)."""
    w, f, dims = tt[1], tt[2], len(xts)
    if asic:
        return w, (1, w + 1, f), False
    top = 32 if last and not (w == 32 and tt[0]) else 31
    if dims > 1:
        bits = max(16, w) if all(not t[0] and t[1] <= 16 for t in xts) else w
    elif xts[0][0]:
        bits = w
    else:
        c = container(xts[0][1])
        bits = 31 - w if c == 8 and 9 <= w <= 15 else max(w, 32 - max(w, c))
    bits = min(bits, top)
    if w > 32 or w == 32 and not tt[0]:
        it = (1, 64, f)
    elif w == 32:
        it = (1, 32, f - 1)
    elif dims == 1:
        it = (1, 64, f + bits) if w <= 15 else (1, 32, f)
    else:
        it = (1, 32, f + max(0, 15 - w))
    return bits, it, w == 32 or not tt[0] and (w == 16 or dims == 1 and w < 16)


def kernel(xts, tt, ot, breaks, values, rm, sat, last, asic):
    """The block's step function: stored inputs in, the stored output word out. values: dimension 1 runs fastest."""
    bits, it, size = plan(xts, tt, last, asic)
    one, dims, ft, fi = 1 << bits, len(xts), tt[2], it[2]
    term, clip = (1, it[1] + 2, fi), last and (asic or bits in (8, 16, 32))
    stride = [1]
    for b in breaks[:-1]:
        stride.append(stride[-1] * len(b))

    def step(v):
        where = []
        for u, b in zip(v, breaks):
            if last and u >= b[-1]:
                where.append((len(b) - 1, 0))
                continue
            u, k = min(max(u, b[0]), b[-1]), 0
            while k < len(b) - 2 and u >= b[k + 1]:
                k += 1
            f = quotient((u - b[k]) << bits, b[k + 1] - b[k], rm)
            where.append((k, one - 1 if clip and f >= one else f))

        def at(a, o):   # (the value, its fraction length) after dimension a
            k, f = where[a]
            if a == 0:
                y0, g = values[o + k], ft
                d = values[o + k + 1] - y0 if f else 0
            else:
                y0, g = at(a - 1, o + k * stride[a]), fi
                d = at(a - 1, o + (k + 1) * stride[a]) - y0 if f else 0
            p = -cast(f * -d, bits + g, term, rm, sat) if d < 0 and size else cast(f * d, bits + g, term, rm, sat)
            return cast(cast(y0, g, it, rm, sat) + p, fi, it, rm, sat)
        return cast(at(dims - 1, 0), fi, ot, rm, sat)
    return step
