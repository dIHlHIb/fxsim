"""One step of a 1-D Linear Lagrange table on ASIC / FPGA hardware. Integers only.

The host's steps (fxcore._lut1d_lagrange) with the weights in the longest fixed-point word, W = 65535 bits, and kept inside
it: F = Ft + W - Wt fraction bits, as many integer bits as the table has.
  q = (x - b0) / (b1 - b0), rounded with the block's rounding, wrapped into the word (saturated at or beyond the last
  breakpoint); one = 1 and g = one - q in that word, both by the block's overflow setting; each product is rounded to F
  bits on its own, their exact sum is cast once into the output. 'Use last table value' at or beyond the last
  breakpoint: the last table value cast into the output.
The long word matters: where the exact result lies on the output's grid, the sign of the tiny errors decides. fxcore uses
it only inside lut1d_lagrange_asic."""
import functools

W = 65535


def _round(n, k, mode):
    """n / 2^k to an integer (k <= 0: exact)."""
    if k <= 0:
        return n << -k
    q = n >> k
    r = n - (q << k)
    if not r or mode in ("Floor", "Simplest"):
        return q
    if mode == "Ceiling":
        return q + 1
    if mode == "Zero":
        return q + (n < 0)
    half = 1 << (k - 1)
    if r != half:
        return q + (r > half)
    return q + 1 if mode == "Nearest" else q + (n > 0) if mode == "Round" else q + (q & 1)


def _quotient(n, d, mode):
    q, r = divmod(n, d)   # n >= 0, d > 0
    if not r or mode in ("Floor", "Simplest", "Zero"):
        return q
    if mode == "Ceiling" or 2 * r > d:
        return q + 1
    if 2 * r < d:
        return q
    return q + 1 if mode in ("Nearest", "Round") else q + (q & 1)


def _fit(n, s, w, sat):
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    if lo <= n <= hi:
        return n
    _EVENTS.append(sat)
    if sat:
        return lo if n < lo else hi
    n &= (1 << w) - 1
    return n - (1 << w) if s and n >> (w - 1) else n


_EVENTS = []   # the casts of one step that left their type: True saturated, False wrapped


def word(*a):
    """The stored output of one step: x the clipped input, b and t the segment's two breakpoints and table values, all
    stored integers; end: the input is at or beyond the last breakpoint. Each cast that left its type is
    given once to the engine's own cast, whose calls the diagnostics count."""
    import fxcore as fc
    out, events = _word(*a)
    for sat in events:
        fc._overflow(2, 0, 1, "Saturate" if sat else "Wrap")
    return out


@functools.lru_cache(maxsize=4096)
def _word(tt, ot, x, b, t, end, mode, sat, last):
    del _EVENTS[:]
    return _steps(tt, ot, x, b, t, end, mode, sat, last), tuple(_EVENTS)


def _steps(tt, ot, x, b, t, end, mode, sat, last):
    if last and end:
        return _fit(_round(t[1], tt[2] - ot[2], mode), ot[0], ot[1], sat)
    F = tt[2] + W - tt[1]
    q = _fit(_quotient((x - b[0]) << F, b[1] - b[0], mode), 0, W, end)
    g = _fit(_fit(1 << F, 0, W, sat) - q, 0, W, sat)
    y = _round(g * t[0], tt[2], mode) + _round(q * t[1], tt[2], mode)
    return _fit(_round(y, F - ot[2], mode), ot[0], ot[1], sat)
