"""Exact fixed-point core: models MATLAB fi quantize/cast/add/sub/mul/neg with integer arithmetic."""
from bisect import bisect_right
import contextvars
import math
import os
import functools
import re
import struct
from decimal import Decimal
from fractions import Fraction

ERR_MINWL = "fixed:numerictype:invalidMinWordLengthCodegen"


class FxInputError(ValueError):
    """Malformed input record or inconsistent operands: stable code, where, message."""

    def __init__(self, code, where, message):
        ValueError.__init__(self, "%s: %s" % (code, message))
        self.code, self.where, self.message = code, where, message


_INT_CLASSES = {"int8": (1, 8), "uint8": (0, 8), "int16": (1, 16), "uint16": (0, 16), "int32": (1, 32),
                "uint32": (0, 32), "int64": (1, 64), "uint64": (0, 64)}


def _check_type(v, where):
    s, wl, fl = v.get("s"), v.get("wl"), v.get("fl")
    for k, x in (("s", s), ("wl", wl), ("fl", fl)):
        if not isinstance(x, int) or isinstance(x, bool):
            raise FxInputError("BAD_TYPE", where + "." + k, "integer required, got %r" % (x,))
    if s not in (0, 1) or wl < 1:
        raise FxInputError("BAD_TYPE", where, "s must be 0 or 1 and wl >= 1, got s=%r wl=%r" % (s, wl))
    return s, wl, fl


def _check_bin(b, wl, where):
    if not isinstance(b, str) or len(b) != wl or set(b) - set("01"):
        raise FxInputError("BAD_VALUE", where, "bit string of exactly %d characters 0/1 required" % wl)


def _decode(v, where="value"):
    """Return (signed, wl, fl, int value) from a value record."""
    if "cls" in v:  # built-in integer recorded as {"cls": "int16"|"uint8"|..., "num": "..."}
        cls = v["cls"]
        if cls not in _INT_CLASSES:
            raise FxInputError("BAD_TYPE", where + ".cls", "unknown integer class %r" % (cls,))
        s, w = _INT_CLASSES[cls]
        try:
            n = int(v["num"])
        except (TypeError, ValueError, KeyError):
            raise FxInputError("BAD_VALUE", where + ".num", "integer required")
        lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
        if not lo <= n <= hi:
            raise FxInputError("BAD_VALUE", where + ".num", "%d outside %s" % (n, cls))
        return s, w, 0, n
    s, wl, fl = _check_type(v, where)
    _check_bin(v.get("bin"), wl, where + ".bin")
    n = int(v["bin"], 2)
    if s and n >> (wl - 1):
        n -= 1 << wl
    return s, wl, fl, n


def _round_div(n, sh, rm):
    """Divide integer n by 2**sh (sh>0) with the given rounding method."""
    q = n >> sh  # floor
    r = n - (q << sh)  # remainder in [0, 2**sh)
    if r == 0:
        return q
    half = 1 << (sh - 1)
    if rm == "Floor":
        return q
    if rm == "Ceiling":
        return q + 1
    if rm == "Zero":
        return q + 1 if n < 0 else q
    if rm == "Nearest":  # ties toward +inf
        return q + 1 if r >= half else q
    if rm == "Round":  # ties away from zero
        if r > half:
            return q + 1
        if r < half:
            return q
        return q + 1 if n > 0 else q
    if rm == "Convergent":  # ties to even
        if r > half:
            return q + 1
        if r < half:
            return q
        return q + (q & 1)
    raise ValueError(rm)


def _shift_round(n, fl_from, fl_to, rm):
    sh = fl_from - fl_to
    if sh <= 0:
        return n << (-sh)
    return _round_div(n, sh, rm)


def _div0():
    """Called where a division by zero saturates by the dividend's sign (no-op; engine run_diagnostics counts it)."""


def _lut_fraction_limited():
    """Called where an n-D Lookup Table keeps a fraction below 1 that rounded to 1 one LSB below 1 (no-op; the engine's
    run_diagnostics counts it): Simulink reports that limit as a saturation, whatever the block's overflow setting."""


def lut_limit_reported(asic, dims, F, word, same_output=False):
    """Where Simulink's warning for a linear lookup's fraction kept below 1 is recorded, 2-D and 3-D tables: on ASIC / FPGA;
    on the host where the fraction has the block's own word (word: the table's under the internal rule, the output's under
    'Same as output') and that word is 8 bits, or 16 bits for a 3-D table under the internal rule - the fraction then fills
    its container. A fraction lifted to 16 bits from a narrower word does not warn, other widths are not limited there;
    a 16-bit word in the other forms is not recorded."""
    return dims in (2, 3) and (asic or F == word and (F == 8 or F == 16 and dims == 3 and not same_output))


def _overflow(n, s, wl, om):
    lo, hi = (-(1 << (wl - 1)), (1 << (wl - 1)) - 1) if s else (0, (1 << wl) - 1)
    if lo <= n <= hi:
        return n
    if om == "Saturate":
        return lo if n < lo else hi
    n &= (1 << wl) - 1
    if s and n >> (wl - 1):
        n -= 1 << wl
    return n


# the same function under a name engine run_diagnostics does not patch: for quantisations that are not run-time
# events of the current step (a recomputed history, parameter quantisation) -- recordings
_overflow_plain = _overflow


def _cast(n, fl_from, s, wl, fl, fm):
    return _overflow(_shift_round(n, fl_from, fl, fm["rm"]), s, wl, fm["om"])


def _out(s, wl, fl, n):
    return {"s": int(s), "wl": wl, "fl": fl, "bin": format(n & ((1 << wl) - 1), "0%db" % wl)}


def _x_to_fraction(hexstr):
    d = struct.unpack(">d", bytes.fromhex(hexstr))[0]
    return Fraction(d)


def _mode_type(mode, wl_spec, fl_spec, full_wl, full_fl):
    """Result type (wl, fl) for a non-FullPrecision mode, given the full-precision type."""
    if mode == "FullPrecision":
        return full_wl, full_fl
    if mode == "KeepLSB":
        return wl_spec, full_fl
    if mode == "KeepMSB":
        return wl_spec, wl_spec - (full_wl - full_fl)
    return wl_spec, fl_spec


def _round_sig(n, p):
    """Round integer n to p significant bits (nearest, ties to even); returns an integer."""
    drop = abs(n).bit_length() - p
    if drop <= 0:
        return n
    sign = -1 if n < 0 else 1
    return sign * (_round_div(abs(n), drop, "Convergent") << drop)


def _round_sum(n, f, s, tw, tf, fm, p):
    """The exact sum n * 2**-f in the sum type (s, tw, tf), without CastBeforeSum: native first rounds it to p significant bits.
    With more than 53 bits the roundings to nearest are floor(x + 1/2), and that addition is rounded to p bits as well: 0.5 - 2^-66
    has 65 bits and still gives 1. In binary64 (p = 53) the rounding is exact (the recordings: x7, x8, x9 and 483
    of the 486 recordings of J13 AB14, none different)."""
    n, sh, rm = _round_sig(n, p), f - tf, fm["rm"]
    half = 1 << sh >> 1 if sh > 0 else 0
    if p > 53 and half and rm in ("Nearest", "Round", "Convergent") and n & (2 * half - 1) != half:
        sign = -1 if rm == "Round" and n < 0 else 1
        return _overflow(sign * (_round_sig(sign * n + half, p) >> sh), s, tw, fm["om"])
    return _cast(n, f, s, tw, tf, fm)


def _add_sub(case, sub):
    fm = case["fm"]
    sa, wa, fa, na = _decode(case["a"])
    sb, wb, fb, nb = _decode(case["b"])
    s = 1 if (sa or sb) else 0
    # full precision type
    fl = max(fa, fb)
    ia = wa - fa
    ib = wb - fb
    full_wl = max(ia, ib) + 1 + (1 if sa != sb else 0) + fl
    tw, tf = _mode_type(fm["sm"], fm["swl"], fm["sfl"], full_wl, fl)
    if fm["cbs"] and fm["sm"] != "FullPrecision":
        na = _cast(na, fa, s, tw, tf, fm)
        nb = _cast(nb, fb, s, tw, tf, fm)
        fa = fb = tf
    f = max(fa, fb)
    total = (na << (f - fa)) + ((-nb if sub else nb) << (f - fb))
    if fm["sm"] != "FullPrecision" and not fm["cbs"]:
        # observed: the exact sum is first rounded to a limited number of significant bits
        mw = max(wa, wb, fm["swl"])
        total = _round_sig(total, 53 if mw <= 52 else max(mw, 64) + 1)
    return _out(s, tw, tf, _cast(total, f, s, tw, tf, fm))


def _mul(case):
    fm = case["fm"]
    sa, wa, fa, na = _decode(case["a"])
    sb, wb, fb, nb = _decode(case["b"])
    s = 1 if (sa or sb) else 0
    full_wl, full_fl = wa + wb, fa + fb
    tw, tf = _mode_type(fm["pm"], fm["pwl"], fm["pfl"], full_wl, full_fl)
    return _out(s, tw, tf, _cast(na * nb, full_fl, s, tw, tf, fm))


def _cmp(case):
    sa, wa, fa, na = _decode(case["a"])
    sb, wb, fb, nb = _decode(case["b"])
    f = max(fa, fb)
    x, y = na << (f - fa), nb << (f - fb)
    r = {"lt": x < y, "le": x <= y, "gt": x > y, "ge": x >= y, "eq": x == y, "ne": x != y}[case["cmp"]]
    return {"bool": int(r)}


def _bitshift(case):
    fm = case["fm"]
    s, w, f, n = _decode(case["a"])
    k = case["k"]
    n = n << k if k >= 0 else n >> (-k)
    return _out(s, w, f, _overflow(n, s, w, fm["om"]))


def _abs(case):
    fm = case["fm"]
    s, w, f, n = _decode(case["a"])
    return _out(s, w, f, _overflow(abs(n), s, w, fm["om"]))


def _divide(case):
    fm = case["fm"]
    t = case["t"]
    sa, wa, fa, na = _decode(case["a"])
    sb, wb, fb, nb = _decode(case["b"])
    if nb == 0:
        # division by zero: saturates by the sign of the dividend, whatever the overflow action
        lo, hi = (-(1 << (t["wl"] - 1)), (1 << (t["wl"] - 1)) - 1) if t["s"] else (0, (1 << t["wl"]) - 1)
        _div0()
        return _out(t["s"], t["wl"], t["fl"], lo if na < 0 else hi)
    e = t["fl"] + fb - fa
    num = na << e if e >= 0 else na
    den = nb if e >= 0 else nb << (-e)
    if den < 0:
        num, den = -num, -den
    # observed: the quotient is first rounded (nearest, ties to even) to P significant bits
    # recordings (99840 cases): 53 significant bits when the target has <= 22 bits and both operands
    # have <= 32 bits (any rounding mode); otherwise max(129, T + 11). T = 23 is not in the data.
    if t["wl"] <= 22 and max(wa, wb) <= 32:
        prec = 53
    else:
        prec = max(129, t["wl"] + 11)  # recordings: 129 up to T ~ 118 bits, 138 at T=127, 139 at T=128
    num, den = _round_sig_ratio(num, den, prec)
    n = _round_quot(num, den, fm["rm"])
    return _out(t["s"], t["wl"], t["fl"], _overflow(n, t["s"], t["wl"], fm["om"]))


def _round_sig_ratio(num, den, p):
    """Round num/den (den > 0) to p significant bits, nearest with ties to even; returns (num', den')."""
    if num == 0:
        return num, den
    a = abs(num)
    e = a.bit_length() - den.bit_length()  # first guess; corrected below
    # exact binade: find e with 2**(e-1) <= |x| < 2**e
    while True:
        lo_ok = (a << max(1 - e, 0)) >= (den << max(e - 1, 0))
        hi_ok = (a << max(-e, 0)) < (den << max(e, 0))
        if not lo_ok:
            e -= 1
        elif not hi_ok:
            e += 1
        else:
            break
    k = p - e  # scale so that the integer part has p bits
    if k >= 0:
        q = _round_quot(a << k, den, "Convergent")
        out_num, out_den = q, 1 << k
    else:
        q = _round_quot(a, den << (-k), "Convergent")
        out_num, out_den = q << (-k), 1
    return (-out_num if num < 0 else out_num), out_den


def _round_quot(num, den, rm):
    """Round the rational num/den (den > 0) to an integer with the given rounding method."""
    q, r = divmod(num, den)
    if r == 0:
        return q
    if rm == "Floor":
        return q
    if rm == "Ceiling":
        return q + 1
    if rm == "Zero":
        return q + 1 if num < 0 else q
    c = 2 * r - den  # compare the remainder with half
    if c > 0:
        return q + 1
    if c < 0:
        return q
    if rm == "Nearest":
        return q + 1
    if rm == "Round":
        return q + 1 if num > 0 else q
    return q + (q & 1)


def _decode_vec(v, where="vector"):
    s, wl, fl = _check_type(v, where)
    bins = v.get("bins")
    if not isinstance(bins, list) or not bins:
        raise FxInputError("BAD_DIMENSION", where + ".bins", "non-empty list of bit strings required")
    ns = []
    for i, b in enumerate(bins):
        _check_bin(b, wl, "%s.bins[%d]" % (where, i))
        n = int(b, 2)
        if s and n >> (wl - 1):
            n -= 1 << wl
        ns.append(n)
    return s, wl, fl, ns


def _accumulate(items, f_in, s, tw, tf, fm, cast_each):
    """Sequentially accumulate integers (fraction length f_in) into the sum type (tw, tf)."""
    acc = 0
    for x in items:
        if cast_each:
            x = _cast(x, f_in, s, tw, tf, fm)
            fx = tf
        else:
            fx = f_in
        f = max(tf, fx)
        total = (acc << (f - tf)) + (x << (f - fx))
        if not cast_each:
            # observed: without cast-before-sum the exact running sum is first limited in significance
            m = fm["swl"]
            total = _round_sig(total, 53 if m <= 52 else max(m, 64) + 1)
        acc = _cast(total, f, s, tw, tf, fm)
    return acc


def _sum_type(fm, wl_in, fl_in, n):
    full_wl = wl_in + (n - 1).bit_length()  # growth by ceil(log2(n)) bits
    return _mode_type(fm["sm"], fm["swl"], fm["sfl"], full_wl, fl_in)


def _vsum(case):
    fm = case["fm"]
    s, wl, fl, ns = _decode_vec(case["av"])
    tw, tf = _sum_type(fm, wl, fl, len(ns))
    if fm["sm"] == "FullPrecision":
        return _out(s, tw, tf, _cast(sum(ns), fl, s, tw, tf, fm))
    return _out(s, tw, tf, _accumulate(ns, fl, s, tw, tf, fm, bool(fm["cbs"])))


def _dot(case):
    fm = case["fm"]
    s1, w1, f1, xs = _decode_vec(case["av"], "av")
    s2, w2, f2, ys = _decode_vec(case["bv"], "bv")
    if len(xs) != len(ys):
        raise FxInputError("BAD_DIMENSION", "bv.bins", "dot product of vectors of lengths %d and %d" % (len(xs), len(ys)))
    s = 1 if (s1 or s2) else 0
    full_fl = f1 + f2
    pw, pf = _mode_type(fm["pm"], fm["pwl"], fm["pfl"], w1 + w2, full_fl)
    tw, tf = _sum_type(fm, pw, pf, len(xs))
    return _out(s, tw, tf, _dot_code([x * y for x, y in zip(xs, ys)], full_fl, w1 + w2, s, (pw, pf), (tw, tf), fm, bool(s1 and s2)))


def _dot_code(products, f, w, s, product, total, fm, both_signed):
    """The stored integer of one element of a matrix product: the exact products (w bits, fraction length f) taken to the product
    type and added in order in the sum type, both given as (word, fraction length).
    Recorded (the recordings): where the exact product, the product type and the sum type all have at most 52 bits native
    works in binary64, and CastBeforeSum does nothing there. A type with all integer bits of its exact input is then not limited:
    a product or a sum that rounding alone lifts past the largest value is kept, whatever the overflow action."""
    (pw, pf), (tw, tf) = product, total
    small = max(w, pw, tw) <= 52
    keep_product = small and pw - pf >= w - f
    # the sum of n products: ceil(log2(n)) more bits; two signed factors stay below 2^(w-2) except at the corner, n <= 2^k - 1 fits
    n = len(products)
    keep_sum = small and tw - tf >= w - f + (n.bit_length() - 1 if both_signed else (n - 1).bit_length())
    cast_each = bool(fm["cbs"]) and w > 52
    rm, om = fm["rm"], fm["om"]
    f_sum = max(tf, pf)
    top = (1 << (pw - s)) - 1
    acc = 0
    for v in products:
        q = _shift_round(v, f, pf, rm)
        if not (keep_product and q > top):
            q = _overflow(q, s, pw, om)
        if cast_each:
            acc = _overflow(acc + _cast(q, pf, s, tw, tf, fm), s, tw, om)
            continue
        v = (acc << (f_sum - tf)) + (q << (f_sum - pf))
        if keep_sum:
            acc = _shift_round(v, f_sum, tf, rm)
        elif small or fm["cbs"] or fm["sm"] == "FullPrecision":
            acc = _cast(v, f_sum, s, tw, tf, fm)
        else:
            acc = _round_sum(v, f_sum, s, tw, tf, fm, 53 if tw <= 52 else max(tw, 64) + 1)
    return _overflow(acc, s, tw, "Wrap")


def _outer_code(v, f, w, s, product, total, fm):
    """The stored integer of one element of a column times a row (v: the exact product, as for _dot_code) in the product type.
    With at most 52 bits everywhere the product passes through the sum type; the way back drops fraction bits (recorded).
    None when it drops bits that are not zero: natively double(z) still shows them (15.5 with fraction length 0; the recordings
    r1/h07, h08, k24) while the stored integer has lost them."""
    (pw, pf), (tw, tf) = product, total
    if max(w, pw, tw) > 52:
        return _cast(v, f, s, pw, pf, fm)
    rm, om = fm["rm"], fm["om"]
    q = _shift_round(v, f, pf, rm)
    if pw - pf < w - f:
        q = _overflow(q, s, pw, om)
    if fm["sm"] != "FullPrecision":
        q = _shift_round(q, pf, tf, rm)
        if tw - tf < w - f:
            q = _overflow(q, s, tw, om)
        if tf > pf and q & (1 << (tf - pf)) - 1:
            return None
        q = _shift_round(q, tf, pf, "Zero")
        if tw - tf < w - f:
            q = _overflow(q, s, pw, om)
    return _overflow(q, s, pw, "Wrap")


# ---------------------------------------------------------------------------
# Simulink block level . One case = one time step of one block.
# Rules are derived from the recorded
# behaviour of individual blocks.
# ---------------------------------------------------------------------------

_INHERIT_RULE = "Inherit: Inherit via internal rule"
_SAME_FIRST = "Inherit: Same as first input"
_SAME_INPUT = "Inherit: Same as input"
# Observed: a parameter whose value cannot be represented at all in an unsigned
# best-precision type (negative value) gets this fraction length.
_BEST_PREC_FL_UNREPRESENTABLE = 1000


def parse_type(text):
    """The one reading of a fixed-point data type string: 'fixdt(s,w,f)' or a built-in integer name
    int8 .. uint32 -> (s, w, f); None for anything else ('Inherit: ...', double, ...). Every resolver of an explicit
    type uses it, so an accumulator written int8 means what fixdt(1,8,0) means (ASIC Sum read it as unset)."""
    t = _parse_fixdt(text)
    if t is None and isinstance(text, str) and text.strip() in _NAMED_INT:
        t = _NAMED_INT[text.strip()]
    return t


def _pure_cached(fn, maxsize=4096):
    """fn with its results remembered per argument tuple. Only for pure functions whose result is decided by the
    arguments' values (equal arguments, e.g. 1 and 1.0, give the same result); an argument that cannot be hashed
    calls fn directly, so every error is raised exactly as before (errors are never remembered)."""
    cached = functools.lru_cache(maxsize=maxsize)(fn)

    @functools.wraps(fn)
    def call(*args):
        try:
            hash(args)
        except TypeError:
            return fn(*args)
        return cached(*args)
    call.uncached = fn
    return call


def _parse_fixdt(text):
    """'fixdt(s,w,f)' -> (s, w, f); None for anything else."""
    text = text.strip()
    if not text.startswith("fixdt(") or not text.endswith(")"):
        return None
    m_ = re.match(r"^fixdt\(\s*'([su])fix([0-9]+)(?:_E(n?)([0-9]+))?'\s*\)$", text)
    if m_:
        # the type named by its compiled name (type-string survey: fixdt('ufix1'), fixdt('ufix17') in real models):
        # sfixW_EnF is fraction length F, sfixW_EF fraction length -F, no suffix 0
        f = int(m_.group(4)) if m_.group(4) else 0
        return (1 if m_.group(1) == "s" else 0), int(m_.group(2)), (f if m_.group(3) == "n" else -f)
    parts = [p.strip() for p in text[6:-1].split(",")]
    # coverage per block: the signedness may be written true / false, and the slope-bias
    # form fixdt(s, w, slope, bias) with a power-of-two slope and zero bias is the binary-point type itself
    if parts and parts[0] in ("true", "false"):
        parts[0] = "1" if parts[0] == "true" else "0"
    if len(parts) == 4 and re.match(r"^[+-]?(?:0+(?:\.0*)?|\.0+)$", parts[3]):
        m = re.match(r"^2\s*\^\s*(?:\(\s*([+-]?[0-9]+)\s*\)|([+-]?[0-9]+))$", parts[2])   # paired parentheses
        if not m:
            return None
        parts = [parts[0], parts[1], str(-int(m.group(1) or m.group(2)))]
    if len(parts) != 3:
        return None
    # ASCII integers only (int() read 'fixdt(1,1_6,8)' as sfix16_En8 and accepts non-ASCII digits);
    # anything else, e.g. 'fixdt(1,8,2^3)', is not a fixdt the engine reads (was an uncaught error)
    if not all(re.match(r"^[+-]?[0-9]+$", x) for x in parts):
        return None
    return int(parts[0]), int(parts[1]), int(parts[2])


_parse_fixdt = _pure_cached(_parse_fixdt)   # pure in its text; called per sample by the kernels


def _hw_words(case):
    """Native integer sizes of the production hardware, smallest first; [] for ASIC/FPGA (no native sizes:
    internal rules keep the full-precision word)."""
    hw = case.get("hw") or {}
    if _asic(hw):
        return []
    sizes = {8, 16, int(hw.get("ProdBitPerInt", 32)), int(hw.get("ProdBitPerLong", 32))}
    if hw.get("ProdLongLongMode") == "on":
        sizes.add(int(hw.get("ProdBitPerLongLong", 64)))
    return sorted(sizes)


def _asic(hw):
    """Production hardware ASIC/FPGA: no native integer sizes. Evidence so far (recordings
    recordings): an inherited Gain output keeps the full-precision word (12 + 12 -> 24 bits, not 32).
    Other internal rules on ASIC/FPGA are not observed and keep the native-size behaviour."""
    return str((hw or {}).get("ProdHWDeviceType", "")).startswith("ASIC/FPGA")


def _native_container(w, words):
    """Round a word length up to the next native size; wider types are left as they are."""
    for n in words:
        if w <= n:
            return n
    return w


def _blk_fm(params):
    """fimath-like dict for a block. 'Simplest' behaves as Floor in every observed block."""
    rm = params.get("RndMeth", "Floor")
    if rm == "Simplest":
        rm = "Floor"
    om = "Saturate" if params.get("SaturateOnIntegerOverflow") == "on" else "Wrap"
    return {"rm": rm, "om": om}


def _ins(case):
    return [_decode(v) for v in case["ins"]]


def _int_bits(s, w, f, s_target):
    """Integer bits (sign bit included) a value of type (s, w, f) needs in a type of signedness s_target."""
    return w - f + (1 if (s_target and not s) else 0)


def _quant_param(value, s, w, f):
    """Quantise a double block parameter to (s, w, f): round to nearest, saturate."""
    x = Fraction(value) * (Fraction(2) ** f)
    n = _round_quot(x.numerator, x.denominator, "Nearest")
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    return max(lo, min(hi, n))


_quant_param = _pure_cached(_quant_param)   # pure in the exact value and (s, w, f)


def _best_precision_fl(value, s, w):
    """Largest fraction length whose nearest-rounded value still fits in (s, w)."""
    g = Fraction(value)
    if g == 0 or (not s and g < 0):
        return _BEST_PREC_FL_UNREPRESENTABLE
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    a = abs(g)
    f = w + 2 - (a.numerator.bit_length() - a.denominator.bit_length())
    while True:
        x = g * (Fraction(2) ** f)
        n = _round_quot(x.numerator, x.denominator, "Nearest")
        if lo <= n <= hi:
            return f
        f -= 1


def gain_param_fl(value, s, w, asic, out_rule=True):
    """Best-precision fraction length of a Gain parameter under the internal rule.
    A positive value: the largest fraction whose nearest-rounded value still fits (_best_precision_fl; recordings,
    other recorded ASIC configurations). A negative value must fit as it is, before rounding: recordings (targeted
    recording, 3,200 Gains on x86-64 and 3,200 on ASIC/FPGA: a value just beyond the most negative code takes the
    coarser scale; 6,400 of 6,400 parameter types, while rounding-fits is wrong on all 3,200 such values; strict
    for positive values would be wrong on all 1,600 positive controls). recordings asic / out_rule: kept for the
    callers' signature (the rule is the same on both hardware classes and does not depend on the output rule)."""
    f = _best_precision_fl(value, s, w)
    if s and value < 0 and f != _BEST_PREC_FL_UNREPRESENTABLE:
        g = Fraction(value)
        while g * (Fraction(2) ** f) < -(1 << (w - 1)):
            f -= 1
    return f


def gain_off_the_carry(value, s, w):
    """Refuses a positive gain so close below a power of two that its nearest code in w bits is that power: gain_param_fl then gives one fraction bit less and stores the power
    itself. On an input of 8 bits that is what Simulink does (48 recorded designs, 127.5, 255 and 32767 among them); on a boolean it is not: 0.9999999999 is fixdt(0,32,32)
    there, not fixdt(0,32,31) (the original on a Mac, 28 December 2026). No recording has such a gain on an input of another word."""
    g = Fraction(value)
    if g > 0 and w != 8:
        f = _best_precision_fl(value, s, w)
        if f != _BEST_PREC_FL_UNREPRESENTABLE and g * Fraction(2) ** (f + 1) < 1 << (w - s):
            raise ParamUnrecorded("Gain %r lies so close below a power of two that it rounds to it in %d bits, and which type Simulink gives the parameter there is not known for every word: write the "
                                  "power of two itself, or a type in ParamDataTypeStr" % (value, w))


def gains_off_the_carry(values, s, w, fractions):
    """The same for the elements of one Gain, which share the least of their fractions: refused where only such gains ask for the least one."""
    low, first = min(fractions), None
    for value in (v for v, f in zip(values, fractions) if f == low):
        try:
            gain_off_the_carry(value, s, w)
            return
        except ParamUnrecorded as e:
            first = first or e
    if first:
        raise first


def bool_gain_param_type(value, asic, out_rule=True):
    """Parameter type of a Gain fed by a boolean with ParamDataTypeStr 'Inherit: Inherit via internal rule'
    (26 gains on the host and on ASIC/FPGA): unsigned for a
    positive gain, signed for a negative one, at best precision in the SHORTEST word that holds the gain exactly --
    on the host the first of 8 / 16 / 32 bits (32 when none is exact: 0.3 -> ufix32_En33, recorded with
    recordings), on ASIC/FPGA any word length (3 -> ufix2, 1000 -> ufix7_E3, -129 -> sfix9, -128 ->
    sfix2_E6, a double that no shorter word holds: 0.3 -> ufix53_En54). A signed word has at least two bits.
    With the internal-rule output the output type is the parameter type (all 52 recordings but ASIC gain 1,
    whose output is ufix9 -- refused by the caller). Raises ValueError for a gain the rule does not cover (0)."""
    g = Fraction(value)
    if g == 0:
        raise ValueError("gain 0 with a boolean input is not recorded")
    s = 1 if g < 0 else 0
    words = (8, 16, 32) if not asic else range(2 if s else 1, 65)
    for w in words:
        f = gain_param_fl(value, s, w, asic, out_rule)
        if f != _BEST_PREC_FL_UNREPRESENTABLE and (g * Fraction(2) ** f).denominator == 1:
            return (s, w, f)
    if not asic:
        gain_off_the_carry(value, s, 32)
        return (s, 32, gain_param_fl(value, s, 32, asic, out_rule))
    raise ValueError("gain %r is not exactly representable in 64 bits" % value)


UFIX1 = (0, 1, 0)


def one_bit_product(ta, tb, words):
    """recordings: on a host target, a product of two factors of which exactly
    one is ufix1 with fraction 0 (a plain 0 / 1) takes the other factor's type as its internal-rule type, no bits
    added. Both ufix1: the general rule (uint8 on a host, ufix2 on ASIC/FPGA). Returns None when the rule does not
    apply. ASIC/FPGA the same (17 recordings)."""
    if (tuple(ta) == UFIX1) == (tuple(tb) == UFIX1):   # on ASIC/FPGA too
        return None
    return tuple(tb) if tuple(ta) == UFIX1 else tuple(ta)


def gain_inherit_out(si, wi, fi_, pt, words):
    """Output type of a Gain with the internal rule: the full-precision product, padded to a native size when it fits
    one -- except for a one-bit factor (one_bit_product): a ufix1 input gives the parameter type (sfix11_E26, not
    sfix16), a ufix1 parameter gives the input type (ufix17_En8; recordings), both
    ufix1 give uint8."""
    t = one_bit_product((si, wi, fi_), tuple(pt), words)
    if t is not None:
        return t
    return ((1 if (si or pt[0]) else 0), _native_container(wi + pt[1], words), fi_ + pt[2])


def _blk_gain(case):
    p = case["params"]
    words = _hw_words(case)
    si, wi, fi_, ni = _ins(case)[0]
    g = float(p["Gain"])
    pt = parse_type(p["ParamDataTypeStr"])
    if pt is None:  # internal rule: input signedness and word length, best precision
        gain_off_the_carry(g, si, wi)
        pt = (si, wi, gain_param_fl(g, si, wi, _asic(case.get("hw")), p["OutDataTypeStr"] == _INHERIT_RULE))
    npar = _quant_param(g, *pt)
    full_s, full_w, full_f = (1 if (si or pt[0]) else 0), wi + pt[1], fi_ + pt[2]
    ot = p["OutDataTypeStr"]
    t = parse_type(ot)
    if t is None:
        if ot == _SAME_INPUT:
            t = (si, wi, fi_)
        else:  # internal rule (gain_inherit_out)
            t = gain_inherit_out(si, wi, fi_, pt, words)
    s, w, f = t
    return _out(s, w, f, _cast(ni * npar, full_f, s, w, f, _blk_fm(p)))


def _blk_dtc(case):
    p = case["params"]
    s, w, f = parse_type(p["OutDataTypeStr"])
    si, wi, fi_, ni = _ins(case)[0]
    fm = _blk_fm(p)
    if p.get("ConvertRealWorld", "").startswith("Stored Integer"):
        return _out(s, w, f, _overflow(ni, s, w, fm["om"]))
    return _out(s, w, f, _cast(ni, fi_, s, w, f, fm))


def _container32(w, words):
    """Native container up to the long word; wider words round up to a multiple of it (
    33..64 -> 64, 65..96 -> 96, ... 260 -> 288)."""
    if not words:
        return w
    big = words[-1]
    return _native_container(w, words) if w <= big else -(-w // big) * big


def _sum_out_rule(types, words):
    """Sum output 'internal rule': the widest input word (native container; wider than the long word: next
    multiple of it), range of the widest-range input."""
    s = 1 if any(t[0] for t in types) else 0
    ib = max(_int_bits(t[0], t[1], t[2], s) for t in types)
    w = _container32(max(t[1] for t in types), words)
    return s, w, min(max(t[2] for t in types), w - ib)


SUM_ACC_RULE = "readout"  # "readout": fitted to the direct accumulator readout; "legacy": §25.3


def _sum_range_bits(types, signs, s, f):
    """Total bits (at fraction length f) of the smallest type of signedness s that holds every possible sum."""
    lo = hi = 0
    for (ts, tw, tf), sg in zip(types, signs):
        a, b = ((-(1 << (tw - 1)), (1 << (tw - 1)) - 1) if ts else (0, (1 << tw) - 1))
        a, b = a << (f - tf), b << (f - tf)
        lo, hi = (lo + a, hi + b) if sg == "+" else (lo - b, hi - a)
    if s:
        return max(hi.bit_length(), (-lo - 1).bit_length() if lo < 0 else 0) + 1
    return max(hi.bit_length(), 1)


def _sum_acc_container(n, big):
    """Container of the exact sum: its width rounded up to a multiple of the long word, at least two long
    words (inputs <= 32 bits: always 64; recordings has wider ones)."""
    return max(2 * big, -(-n // big) * big)


def _sum_acc_rule(types, signs, out_t, sat, words):
    """Sum accumulator 'internal rule' (fitted to recordings,
    1512/1512 types). I = integer bits of the exact range of the sum."""
    if SUM_ACC_RULE == "legacy":
        return _sum_acc_rule_legacy(types, signs, out_t, sat, words)
    s = 1 if (any(t[0] for t in types) or "-" in signs) else 0
    f = max(t[2] for t in types)
    if "+" not in signs:  # no '+' input: the accumulator starts from 0 and the output LSB counts too
        f = max(f, out_t[2])
    n = _sum_range_bits(types, signs, s, f)
    if not words:   # ASIC/FPGA: the exact range of the sum
        if len(types) == 1 and n < 2:
            # recordings (108 cells): a one-input Sum keeps its input's type, except that a one-bit
            # input becomes two bits (ufix1_En100 -> ufix2_En100, recordings; ufix1 / ufix1_En10 -> ufix2 / _En10)
            n = 2
        return s, n, f
    big = words[-1]
    if n <= big:
        # the exact type fits the long word: the accumulator IS the long word (one-input
        # '-' of ufix1_E2 -> sfix32_En5, '+-' of sfix4_En2 / ufix8 -> sfix32_En2; every recorded host accumulator is
        # 32 bits or wider). The smallest native container (8 / 16 bits) was never recorded: recordings's -127
        return s, big, f
    I = n - f
    W = out_t[1] if out_t[1] > big else big
    fl_o = min(out_t[2], f) if "+" in signs else out_t[2]
    C = _sum_acc_container(n, big)
    if sat:
        other = f - (C - W)
    elif out_t[1] > big:
        # wrapping, output wider than the long word: the accumulator is the output-sized container (two long words
        # at least) with fraction min(f, W - I) shifted down by the container bits beyond W. At W = 48 this is
        # min(f - 16, big - I), the form fitted to the readouts (W = 33 .. 47: no readout where it beats the output
        # fraction). recordings: W = 33 .. 64 (recordings and 3).
        # W > 2 long words (sum_acc_b3, recordings graphs): an exact sum that fits two long words keeps its
        # fraction f; a wider one takes the same form; an integer range wider than two words is refused where it
        # matters (sum_acc_unobserved)
        # the container: two long words, else W rounded up to a long word -- up to three long words; beyond that
        # (97 .. 128 bits) the output word itself (with W = 100 .. 124
        # the 128-bit container's shift kept too few bits -- 1 LSB under Zero rounding -- while 68 .. 96 need 96)
        # above three long words the input fraction f is kept unshifted
        # when it is the smaller term (f < W - I, sum_acc_b5); when the range term decides (W - I <= f) the
        # 32-bit-rounded container's shift applies as below 96 bits (W = 100 with I = 40: 32, not 60)
        C32 = max(2 * big, -(-W // big) * big)
        if W > 2 * big and n <= 2 * big:
            other = f
        elif W <= 3 * big:
            other = min(f, W - I) - (C32 - W)
        else:
            # recordings (recordings with the feasible accumulator fractions of sum_acc_b7 / b5): over
            # three long words the input fraction is kept while the exact sum fits three long words (n <= 96: 7-14
            # needs >= 43 of f = 52, 6-09 >= 47 of 64); a wider exact sum takes the same shifted form as below 96 bits
            # (7-06 needs >= 48 = 64 - 16, shift-w100 <= 32 = 60 - 28, edge-w108 <= 46: 44; the earlier "f < W - I"
            # split gave edge-w108 En64, which Simulink contradicts)
            other = f if n <= 3 * big else min(f, W - I) - (C32 - W)
    else:
        other = W - I
    fl = fl_o if other is None else max(fl_o, other)
    out_wins = fl == out_t[2] and (other is None or out_t[2] > other)
    sign = 0 if s == 0 else (out_t[0] if (out_t[1] >= big and out_wins) else 1)
    return sign, W, fl


def sum_acc_unobserved(types, signs, out_t, sat, words, rm=None):
    """Wrapping Sum, accumulator by the internal rule, output wider than two long words, exact sum wider than two long
    words: the regions the recordings do not support are refused rather than guessed.
      W = 65 .. 96 (container 96, recordings): refused when the integer range of the
        sum exceeds two long words and the rule keeps fewer fraction bits than the inputs (sum_acc_b3: Simulink keeps
        more there).
      W > 96 (sum_acc_b5, sum_acc_b7): with an integer range beyond two long words the earlier
        refusal stands (the fraction computed with the 32-bit-rounded container throughout, as in earlier versions: 672
        such cells had been opened without a recording)."""
    if not words or not isinstance(out_t, tuple) or out_t[1] <= 2 * words[-1]:
        return None
    big = words[-1]
    W = out_t[1]
    sg = "".join(signs)
    if sat and not (sg == "++" and len(types) == 2 and rm == "Zero" and W <= 128):
        # saturating Sums are recorded for '++' of two inputs, Zero rounding, W = 65 .. 128: W = 72 .. 128 with
        # accumulator probes (the rule's fraction is in every feasible interval, exactly 36 at W = 100 and 48 at
        # W = 112), W = 65 .. 71 by native output words (a test sfix66 pairs, the W = 72 probe
        # inputs, a mixed-fraction pair); other saturating shapes over two long words are not recorded
        return ("Sum accumulator by the internal rule with a %d-bit saturating output (over two long words, signs %s, "
                "rounding %s): only '++' of two inputs with Zero rounding up to 128 bits is recorded"
                "; not supported" % (W, sg, rm))
    s = 1 if (any(t[0] for t in types) or "-" in signs) else 0
    f = max(t[2] for t in types)
    fl_o = min(out_t[2], f) if "+" in signs else out_t[2]
    if "+" not in signs:
        f = max(f, out_t[2])
    n = _sum_range_bits(types, signs, s, f)
    if n <= 2 * big:
        return None
    I = n - f
    where = ("Sum accumulator by the internal rule with a %d-bit %s output, a %d-bit integer range and input "
             "fraction %d" % (W, "saturating" if sat else "wrapping", I, f))
    # wrapping over three long words the input fraction
    # is kept at n = 92 (W = 108) and shifted at n = 100 (W = 108) and 104 (W = 112, which rules out "keep f while
    # n + 4 < W"); no recorded wrapping cell lies between, so the rule's "n <= 96" is not pinned for n = 93 .. 99 --
    # refused there when keeping f would give another fraction (recordings pins the saturating form
    # on both sides of the container step)
    if not sat and W > 3 * big and 93 <= n <= 99 and \
            max(fl_o, f) != max(fl_o, min(f, W - I) - (-(-W // big) * big - W)):
        return where + ": with a %d-bit exact sum the recordings do not pin whether the input fraction is kept " \
                       "(kept at 92, shifted at 100); not supported" % n
    if W > 3 * big:
        # over three long words only '++' of two inputs, Zero / Floor rounding, wrapping is recorded
        # (sum_acc_b5, sum_acc_b7, sum_wide_acc); recordings has four other shapes
        # ('+-', '-++', '+-+'), which still match with the accumulator fraction moved by +-4 -- they pin nothing
        # recordings (recordings = 100 / 128): '+-', '-+', '++-', '+++' with Zero rounding, and '++' of two
        # inputs with Ceiling / Convergent / Round, all wrapping -- the rule's fraction in every feasible interval
        # (Round exactly 32 at W = 100); Nearest could not be pinned, other combinations are not recorded
        recorded = (sg == "++" and len(types) == 2 and rm in ("Zero", "Floor")) or \
            (W <= 128 and not sat and rm == "Zero" and sg in ("+-", "-+", "++-", "+++")) or \
            (W <= 128 and not sat and sg == "++" and len(types) == 2 and rm in ("Ceiling", "Convergent", "Round"))
        if not recorded:
            return where + ": over three long words the recorded shapes are '++' of two inputs (Zero / Floor; up to " \
                           "128 bits also Ceiling / Convergent / Round) and up to 128 bits '+-', '-+', '++-', '+++' " \
                           "with Zero rounding (signs %s, rounding %s); not supported" % (sg, rm)
        if I > 2 * big:
            C = -(-W // big) * big
            if max(fl_o, min(f, W - I) - (C - W)) < f:
                return where + ": an integer range beyond two long words with an output this wide is not recorded; " \
                               "not supported"
        return None
    if I > 2 * big and _sum_acc_rule(types, signs, out_t, sat, words)[2] < f:
        return where + ': the rule keeps fewer fraction bits than the inputs, Simulink keeps more' \
                       "; not supported"
    return None


def _sum_acc_rule_legacy(types, signs, out_t, sat, words):
    """Sum accumulator 'internal rule' (fitted to recordings; the >native branch is only partly pinned down)."""
    s = 1 if (any(t[0] for t in types) or "-" in signs) else 0
    ib = max(_int_bits(t[0], t[1], t[2], s) for t in types) + (len(types) - 1).bit_length()
    f = max(t[2] for t in types)
    if not words:
        return s, ib + f, f
    big = words[-1]
    if ib + f <= big:  # ideal type fits a native word
        return s, _native_container(ib + f, words), f
    keep_out = min(out_t[2], f)  # never finer than the inputs, align to the output LSB
    ow = out_t[1]
    if ow > big:  # output itself wider than the native word
        return s, -(-ow // big) * big, keep_out
    if sat:
        return s, big, keep_out
    return s, big, max(big - ib, keep_out)


def sum_one_input_unobserved(p, ntypes, words, vec_reduce=False, max_wl=0):
    """A one-input Sum (Inputs '+', '1', '|+', or a single vector input summed over its elements) with an output or
    accumulator by the internal rule on ASIC/FPGA: recordings --
    Simulink types ufix1_En100 into ufix2_En100, the exact-range rule gives ufix1_En100; not recorded systematically
    (recordings requests recorded-sum1-*). Recorded and allowed since: '+' / '|+' with inputs up to 32 bits, vector sums of
    up to 8 elements of up to 32 bits; a one-input '-' and wider cases stay refused.
    Returns the reason or None."""
    if words or not (ntypes == 1 or vec_reduce):
        return None
    sg = str(p.get("Inputs", "+")).replace("|", "").strip()
    if not vec_reduce and sg in ("+", "1") and max_wl <= 32:
        # recordings (Inputs '+' and '|+', 1 .. 32-bit inputs, signed and unsigned): recorded; the
        # rule is _sum_acc_rule's exact range with a one-bit input widened to two bits
        return None
    if not vec_reduce and sg == "-" and max_wl <= 8:
        # recordings: one-input '-' of ufix1_E2 / ufix4_E1 / ufix8 / sfix8_En2
        # on ASIC/FPGA -- accumulator and output types (Fixed-Point Tool readouts) and values equal to the
        # exact-range rule; opened within the recorded input widths
        return None
    if vec_reduce and ntypes <= 8 and max_wl <= 32:
        # recordings (12 ASIC cells: widths 2 / 3 / 8, ufix1_En100 .. sfix32_En10): the exact range of
        # the elements' sum, as for a multi-input Sum -- types and values equal; opened within the recorded sizes
        return None
    if _INHERIT_RULE not in (p.get("OutDataTypeStr"), p.get("AccumDataTypeStr")):
        return None
    return ("one-input Sum%s with a type by the internal rule on ASIC/FPGA: Simulink adds a bit the exact-range rule "
            "does not, not recorded; not supported" % (" over a vector" if vec_reduce else ""))


def _sum_types(p, types, signs, fm, words):
    """(output, accumulator) types of a Sum. ASIC/FPGA (words == []; recordings outputs and 71/71
    accumulator readouts): the accumulator rule keeps the exact range of the sum, and the output internal rule is
    the accumulator type."""
    def resolve(text):
        t = parse_type(text)
        if t is not None:
            return t
        if text == _SAME_FIRST:
            return tuple(types[0])
        return None
    sat = fm["om"] == "Saturate"
    if not words and p["OutDataTypeStr"] == _INHERIT_RULE:
        placeholder = (1, 64, max(t[2] for t in types))   # only its fraction length is read (no '+' input)
        acc_t = resolve(p["AccumDataTypeStr"]) or _sum_acc_rule(types, signs, placeholder, sat, words)
        return acc_t, acc_t
    out_t = resolve(p["OutDataTypeStr"]) or _sum_out_rule(types, words)
    acc_t = resolve(p["AccumDataTypeStr"]) or _sum_acc_rule(types, signs, out_t, sat, words)
    return out_t, acc_t


def _blk_sum(case, n):
    p = case["params"]
    words = _hw_words(case)
    vals = _ins(case)
    types = [(v[0], v[1], v[2]) for v in vals]
    signs = str(p.get("Inputs", "+" * n)).replace("|", "").strip()
    if signs.isdigit():  # Simulink also accepts a port count, meaning all '+'
        signs = "+" * int(signs)
    fm = _blk_fm(p)

    def resolve(text):
        t = parse_type(text)
        if t is not None:
            return t
        if text == _SAME_FIRST:
            return types[0]
        return None

    out_t, acc_t = _sum_types(p, types, signs, fm, words)
    s, w, f = acc_t
    xs = [_cast(n_, f_, s, w, f, fm) for (_s, _w, f_, n_) in vals]
    # observed order: start from the first '+' input, then the others in port order
    first = signs.index("+") if "+" in signs else None
    acc = xs[first] if first is not None else 0
    for i, (sg, x) in enumerate(zip(signs, xs)):
        if i == first:
            continue
        acc = _overflow(acc + x if sg == "+" else acc - x, s, w, fm["om"])
    os_, ow, of = out_t
    return _out(os_, ow, of, _cast(acc, f, os_, ow, of, fm))


def _blk_product2(case):
    p = case["params"]
    words = _hw_words(case)
    (sa, wa, fa, na), (sb, wb, fb, nb) = _ins(case)
    full_s, full_w, full_f = (1 if (sa or sb) else 0), wa + wb, fa + fb
    ot = p["OutDataTypeStr"]
    t = parse_type(ot)
    if t is None:
        if ot == _SAME_FIRST:
            t = (sa, wa, fa)
        else:  # internal rule: same as Gain, one-bit factor included (one_bit_product)
            t = one_bit_product((sa, wa, fa), (sb, wb, fb), words) or (full_s, _native_container(full_w, words), full_f)
    s, w, f = t
    return _out(s, w, f, _cast(na * nb, full_f, s, w, f, _blk_fm(p)))


def _blk_saturation(case):
    p = case["params"]
    s, w, f, n = _ins(case)[0]
    hi = _quant_param(float(p["UpperLimit"]), s, w, f)
    lo = _quant_param(float(p["LowerLimit"]), s, w, f)
    return _out(s, w, f, min(max(n, lo), hi))


_RELOPS = {"==": lambda a, b: a == b, "~=": lambda a, b: a != b, "<": lambda a, b: a < b,
           "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}


RELOP_SPAN_LIMIT = 31  # fraction lengths further apart than this (both inputs <= 32 bits) -> lossy compare


def relop_lossy_type(ta, tb, words):
    """The type both inputs of a Relational Operator are cast to first (relop_cast_fm), or None for an exact
    comparison. On the host, when both inputs fit 32 bits and their fraction lengths differ by
    32 or more, the input with the greater range widened to 32 bits with its MSB kept -- an unsigned such type
    clamps negative values to 0. ASIC/FPGA (words == []): exact (recordings system grid,
    5 designs with spans of 34 .. 36 compare exactly)."""
    if not words or max(ta[1], tb[1]) > 32:
        return None
    span = abs(ta[2] - tb[2])
    fine = max((ta, tb), key=lambda t: t[2])
    # recordings (recordings, recordings): a span
    # of exactly 31 is lossy too when both inputs are signed and the finer one is 32 bits (int8 vs sfix32_En31 '=='
    # gives [1, 0] for [1, -1]); ufix32_En31 or sfix31_En31 against int8 stay exact (21 / 21 such pairs lossy,
    # 658 other span <= 31 pairs exact)
    if span <= RELOP_SPAN_LIMIT and not (span == 31 and ta[0] and tb[0] and fine[1] == 32):
        return None
    g = max((ta, tb), key=lambda t: t[1] - t[2])
    return (g[0], 32, 32 - (g[1] - g[2]))


def relop_cast_fm(p):
    """Rounding of the lossy Relational Operator cast (
    recordings): the block's RndMeth, Simplest as Floor, saturating (the engine had always used Floor:
    Ceiling, Convergent, Nearest, Round and Zero compared wrongly)."""
    rm = str(p.get("RndMeth", "Floor"))
    return {"rm": "Floor" if rm == "Simplest" else rm, "om": "Saturate"}


RELOP_ASIC_IDEAL_MAX = 248   # exact at 184 / 187 / 248


def relop_wide_unobserved(ta, tb, words):
    """Return a refusal reason above the recorded 248-bit ASIC/FPGA comparison width, or None."""
    if words:
        return None
    s = 1 if (ta[0] or tb[0]) else 0
    f = max(ta[2], tb[2])
    ideal = max(t[1] - t[2] + (1 if s and not t[0] else 0) for t in (ta, tb)) + f
    if ideal > RELOP_ASIC_IDEAL_MAX:
        return ("Relational Operator on ASIC/FPGA with an ideal common type of %d bits: exact comparison is recorded up "
                "to %d bits; not supported" % (ideal, RELOP_ASIC_IDEAL_MAX))
    return None


def _blk_relop(case):
    """Exact comparison, except where relop_lossy_type gives a cast type (host, fraction spans of 32 or more)."""
    (sa, wa, fa, na), (sb, wb, fb, nb) = _ins(case)
    op = _RELOPS[case["params"]["Operator"]]
    c = relop_lossy_type((sa, wa, fa), (sb, wb, fb), _hw_words(case))
    if c is not None:
        cs, cw, cf = c
        fm = relop_cast_fm(case["params"])
        return {"bool": int(op(_cast(na, fa, cs, cw, cf, fm), _cast(nb, fb, cs, cw, cf, fm)))}
    f = max(fa, fb)
    return {"bool": int(op(na << (f - fa), nb << (f - fb)))}


def _blk_abs(case):
    s, w, f, n = _ins(case)[0]
    return _out(s, w, f, _overflow(abs(n), s, w, _blk_fm(case["params"])["om"]))


def _blk_uminus(case):
    s, w, f, n = _ins(case)[0]
    return _out(s, w, f, _overflow(-n, s, w, _blk_fm(case["params"])["om"]))


def _minmax_compare_type(types, out_t, words):
    """Type the MinMax inputs are converted to before comparing (fitted to recordings).
    Inputs wider than the long word: the container is the widest input word rounded up to
    a multiple of the long word; if the ideal common type fits it the comparison is exact, else the
    integer bits are kept (34 graphs). Inputs within the long word: the branches below."""
    s = 1 if any(t[0] for t in types) else 0
    ib = max(_int_bits(t[0], t[1], t[2], s) for t in types)
    f = max(t[2] for t in types)
    if not words:
        return s, ib + f, f
    big = words[-1]
    if ib + f <= big:  # ideal common type fits a native word
        return s, _native_container(ib + f, words), f
    wc = _container32(max(t[1] for t in types), words)
    if wc > big:
        if ib + f <= wc:
            return (s, wc, f)
        # Simulink compares exactly while the ideal common
        # type is at most 128 bits (sweep 57 .. 128 bits, every fraction bit the output shows is kept; the old
        # "keep the integer bits in the input container" cut one LSB: sfix53_En6 vs ufix48_En32 -> ufix53_En18);
        # cannot tell the two apart (the cut was invisible in all 35 graphs)
        if ib + f <= 128:
            return (s, ib + f, f)
        # Wider common types are screened by minmax_wide_unobserved.
        return (s, wc, min(f, wc - ib))
    if out_t[1] > big:
        # inputs within the long word, output wider: Simulink
        # compares exactly; the output-sized container lost the integer bits when the ideal type was wider than it
        # (sfix32_En31 vs sfix32_E20 into fixdt(1,64,20) wrapped). Rounding is monotone, so where nothing overflows the
        # exact comparison and the old container give the same result (recordings unchanged)
        if ib + f <= 128:
            return s, ib + f, f
        return s, -(-out_t[1] // big) * big, min(out_t[2], f)   # refused where it can overflow (minmax_wide_unobserved)
    # otherwise: the input with the greatest range, widened to the native word (keep its MSB);
    # a signed one is additionally not made finer than the output
    g = max(types, key=lambda t: (t[1] - t[2], -t[0]))  # range tie: the unsigned input (port-independent)
    fl = big - (g[1] - g[2])
    if s == 0 and g[1] < big and out_t[2] < fl:
        # recordings (recordings mmdr-a / c): every input unsigned and the
        # output coarser than this comparison type -- Simulink rounds the selected input once, from its own value to
        # the output (Convergent and Nearest recorded); rounding into the comparison type first and then into the
        # output gave other values. The exact ideal common type gives that single rounding; recordings
        # (the 97 modules of this class, Round / Nearest formerly refused as contradicting the rule) and recordings
        # agree with it (all modes). Whether Simulink's selection is exact where inputs tie only in the narrower type
        # is not visible in any recording (both choices give the same values there)
        return (0, ib + f, f)
    if g[1] >= big:
        # recordingsb (ufix13_En13 vs sfix32_En2 into sfix5,
        # Convergent -- Simulink 0, the capped type gave 1): an input that already fills the long word is the
        # comparison type as it is, not made coarser down to the output; recordings
        # agree (64 + 256 cases newly equal, none lost)
        return g[0], big, fl
    return g[0], big, (min(fl, out_t[2]) if g[0] else fl)


def minmax_mixed_sign_many(types, out_t, words, rm, explicit_out=True):
    """a host MinMax with
    three or more inputs mixing unsigned and signed types was answered with one rounding from the exact minimum, while
    Simulink rounds into the running pair's type first (fixdt(1,12,6), fixdt(0,10,6), fixdt(1,16,10) into
    fixdt(1,16,4), Nearest: Simulink 42, engine 41). Two Floor roundings equal one, so only a rounding other than Floor
    is refused -- the same gate as the validated domain; recordings
    (mixed signs, Floor) stay answered. A reason string, or None."""
    if not words or len(types) < 3 or any(len(t) != 3 for t in types):
        return None
    if any(t[0] == 0 for t in types) and any(t[0] == 1 for t in types) and str(rm) != "Floor":
        return ("MinMax with %d inputs mixing unsigned and signed types (%s) and RndMeth %s: the comparison order and "
                "roundings are not recorded; not supported" % (len(types), ", ".join(_tname(t) for t in types), rm))
    return None


# Recordings (552 models, R2026b) of the class minmax_capped_wrap refuses: the exceeding input was recorded in one
# shape only -- unsigned, filling the long word, one fraction bit finer than U, where U is g (the signed widest-range
# input) widened to the long word with its MSB kept. Simulink converts that input in two steps: into U with the
# block's rounding, wrapping there (the all-ones value carries to 2^(long - 1) under Ceiling / Round / Nearest /
# Convergent and becomes U's most negative value), and from U into the comparison type with the block's rounding again
# (0.5 + 2^-32 against sfix2_En1 into an integer output, Convergent: 0.5 in U, then 0 -- one rounding gives 1). Every
# other input is rounded once, as before. The two-step conversion fits all 635 recorded designs at every step. With two
# inputs this shape is the whole class (an exceeding input has one integer bit less than g as unsigned, and the ideal
# type passes the long word only if it fills it). Three or more inputs stay refused: they were recorded with Floor
# only (where one and two roundings agree), and other exceeding shapes exist there.
# The span is what was recorded, axis values opened only where crossed with another axis:
#   long 32 (words 8 / 16 / 32), two inputs in either order, min / max:
#     g of MMCW_G x the five outputs MMCW_OUT, Floor / Convergent (g x output crossed; min / max and the port order
#       alternate over that grid, each crossed with g and with the output);
#     g = sfix2_En1 also x outputs of 8 / 16 / 31 / 32 bits, signed / unsigned, fraction 0 / 5 (Floor / Convergent);
#     g = int16 x MMCW_OUT16, all six rounding modes (the unsigned input on port 1 for the four others);
#     g = int16 into fixdt(1,8,0) / fixdt(1,12,0): the recorded tuples only (MMCW_TUPLES).
#   The designs recorded with a 64-bit long fit the same conversion with U 64 bits wide; that hardware is not opened
#   (one block shape recorded on it), so other native word sets stay refused here.
MMCW_G = frozenset([(1, 2, 1), (1, 8, 0), (1, 8, 3), (1, 12, 2), (1, 16, 4), (1, 24, 10), (1, 31, 0)])
MMCW_OUT = frozenset([(0, 32, 0), (1, 32, 0), (0, 32, 5), (1, 16, 0), (0, 8, 0)])
MMCW_OUT2 = frozenset((s, w, f) for s in (0, 1) for w in (8, 16, 31, 32) for f in (0, 5))   # g = sfix2_En1
MMCW_OUT16 = frozenset([(1, 16, 0), (1, 16, 2), (0, 32, 0), (1, 32, 0)])                    # g = int16
MMCW_TUPLES = frozenset([((1, 8, 0), "max", "Convergent", 0), ((1, 8, 0), "min", "Convergent", 1),
                         ((1, 12, 0), "min", "Convergent", 1)])   # g = int16: (output, function, rounding, x's port)


def minmax_carry_span(types, out_t, words, rnd, om, fn):
    """The recorded two-step span (see above): returns (k, U) -- input k is converted into U (rounding, wrapping) and
    from there into the comparison type -- or None. rnd is RndMeth as written, fn 'min' or 'max'."""
    if om == "Saturate" or not words or len(types) != 2 or not isinstance(out_t, tuple) or \
            any(len(t) != 3 for t in types) or fn not in ("min", "max"):
        return None
    ws = [int(x) for x in words]
    big = ws[-1]
    ts = [tuple(t) for t in types]
    out_t = tuple(out_t)
    for k in (0, 1):
        x, g = ts[k], ts[1 - k]
        ib = g[1] - g[2]
        if not (g[0] == 1 and g[1] < big and x == (0, big, big + 1 - ib)):
            continue
        u = (1, big, big - ib)
        if tuple(_minmax_compare_type(ts, out_t, ws)) != (1, big, out_t[2]) or not out_t[2] < u[2] or out_t[1] > big:
            return None
        if ws == [8, 16, 32]:
            if g in MMCW_G and rnd in ("Floor", "Convergent") and \
                    (out_t in MMCW_OUT or (g == (1, 2, 1) and out_t in MMCW_OUT2)):
                return k, u
            if g == (1, 16, 0) and out_t in MMCW_OUT16 and (
                    rnd in ("Floor", "Convergent") or (k == 0 and rnd in ("Ceiling", "Zero", "Round", "Nearest"))):
                return k, u
            if g == (1, 16, 0) and (out_t, fn, rnd, k) in MMCW_TUPLES:
                return k, u
        return None
    return None


def minmax_capped_wrap(types, out_t, words, om, rnd=None, fn=None):
    """recordings in Simulink R2026b: a signed widest-range input makes the comparison type
    the long word with the fraction cut to the output's (the last branch of _minmax_compare_type); there, with
    saturation off, an input whose range exceeds the output type's (ufix32_En17 near 2^15 into int16, Convergent)
    was compared without wrapping while Simulink's minimum shows the input wrapped into the output type first
    (-32768 at every step). Which comparison Simulink uses where an input wraps on the way to the output is not
    recorded for this branch -- refused there, except the recorded two-step span (minmax_carry_span, given RndMeth as
    written and the function), which is answered. A reason string, or None."""
    if om == "Saturate" or not words or not isinstance(out_t, tuple) or any(len(t) != 3 for t in types):
        return None
    try:
        cs, cw, cf = _minmax_compare_type(types, out_t, words)
    except (ValueError, TypeError, IndexError):
        return None
    big = words[-1]
    g = max(types, key=lambda t: (t[1] - t[2], -t[0]))
    # an output as wide as the long word does not exempt the class: ufix32_En17 against int16 into uint32 under
    # Round is 4294934528 at the all-ones input in Simulink (the carry wraps), not 32768
    if not (g[0] and cw == big and cf == out_t[2] and cf < big - (g[1] - g[2])):
        return None
    if rnd is not None and minmax_carry_span(types, out_t, words, rnd, om, fn) is not None:
        return None

    def rng(t):
        sc = Fraction(1, 2 ** t[2]) if t[2] >= 0 else Fraction(2 ** -t[2])
        return ((-(1 << (t[1] - 1)) if t[0] else 0) * sc, ((1 << (t[1] - t[0])) - 1) * sc)
    # the recorded designs of this branch
    # have every input inside the range of the widest-range input g; the finding's ufix32_En17 reaches 32767.99,
    # above g = int16 -- only that is refused (an input exceeding the output alone is recorded equal)
    # also has an sfix25_En20 input beyond g = sfix4_E1 that matches unrounded (fraction = the
    # comparison fraction); the finding's input is rounded into the comparison type (17 -> 0 fraction bits) --
    # only an input that is rounded on the way in and can exceed g's range is refused
    glo, ghi = rng(g)
    for t in types:
        lo, hi = rng(t)
        if t[2] > cf and (hi > ghi or lo < glo):
            return (('MinMax with saturation off whose input %s can exceed the range of the '
                "widest-range input %s (comparison type %s, output %s): Simulink's comparison "
                'there is not recorded (in the recorded case the input wrapped as in a %d-bit '
                'type); set SaturateOnIntegerOverflow on or give the inputs types whose ranges nest')
                    % (_tstr_short(t), _tstr_short(g), _tstr_short((cs, cw, cf)), _tstr_short(out_t), g[1]))
    return None


def minmax_wide_unobserved(types, out_t, words):
    """MinMax supports input, output and ideal common types up to 128 bits on both profiles."""
    if any(len(t) != 3 for t in types) or not isinstance(out_t, tuple):   # host and ASIC/FPGA alike
        return None
    s = 1 if any(t[0] for t in types) else 0
    ib = max(_int_bits(t[0], t[1], t[2], s) for t in types)
    f = max(t[2] for t in types)
    w = max([t[1] for t in types] + [out_t[1]])
    if w > 128:
        return "MinMax supports input and output types up to 128 bits (requested %d bits)" % w
    if ib + f > 128:
        return "MinMax supports an ideal common type up to 128 bits (requested %d bits)" % (ib + f)
    return None


def minmax_unresolved(types, out_t, words, rm):
    """Formerly refused two classes of MinMax (22 modules contradicted the
    comparison-type rule, Round / Nearest, ideal common type over the long word, inputs and output within it):
      (a) every input unsigned, output coarser than the comparison type (20 wrong) -- explained by a single rounding
          of the selected input, computed in _minmax_compare_type;
      (b) every input rounded in the comparison cast, output fraction equal to the comparison type's (2 wrong) --
          those 2 were unsigned modules of (a); with (a) fixed all 40 modules of (b) match.
    recordings now matches 69120 / 69120 with nothing refused. Kept as the hook callers check;
    returns None."""
    return None


# R2026b host comparison domain for one coarse input and explicit s16E8 output.
MM3C_OUT = (1, 16, 8)
MM3C_OTHERS = frozenset([(1, 16, 8), (1, 16, 10), (1, 16, 12), (1, 20, 12), (1, 12, 9)])
MM3C_COARSE = frozenset([(1, 16, 7), (1, 16, 4), (1, 16, 0)])
MM3C_RND = ("Floor", "Nearest", "Zero")
MM3C_WORDS = [8, 16, 32]


def _minmax_coarse_span_recorded(types, out_t, words, rnd):
    """True when a host MinMax lies in the recorded span of recordings: 3 .. 5 inputs, output
    fixdt(1,16,8), exactly one input coarser than the output (fixdt(1,16,7), (1,16,4) or (1,16,0)) placed first,
    in the middle (index n // 2) or last, the others fixdt(1,16,8), (1,16,10), (1,16,12), (1,20,12) or (1,12,9),
    RndMeth Floor / Nearest / Zero (as written), saturation on or off, Intel x86-64 words (8, 16, 32)."""
    if list(words) != MM3C_WORDS or tuple(out_t) != MM3C_OUT or rnd not in MM3C_RND:
        return False
    ts = [tuple(t) for t in types]
    n = len(ts)
    if not 3 <= n <= 5:
        return False
    coarse = [k for k, t in enumerate(ts) if t in MM3C_COARSE]
    if len(coarse) != 1 or coarse[0] not in (0, n // 2, n - 1):
        return False
    return all(t in MM3C_OTHERS for k, t in enumerate(ts) if k != coarse[0])


def coarse_minmax_type(types, out_t, words, params):
    """Common comparison grid in the recorded explicit-output host domain."""
    if (_parse_fixdt(str(params.get("OutDataTypeStr", ""))) != MM3C_OUT
            or str(params.get("InputSameDT", "off")) != "off"
            or not _minmax_coarse_span_recorded(types, out_t, words, params.get("RndMeth", "Floor"))):
        return None
    fractions = [t[2] for t in types]
    anchor = max(list(dict.fromkeys(fractions))[:2])
    target = out_t[2]
    return (1, 32, target if fractions.count(target) >= fractions.count(anchor) else anchor)

# Host MinMax with three or more inputs (R2026b recordings): Simulink compares left to right in pairs and keeps the
# running result in an intermediate type: the first pair in the ideal common type (largest integer bits + largest
# fraction bits); a later pair in the running result's own type when its integer bits strictly exceed the next
# input's (the next input is rounded into it with the block's rounding mode), else in the ideal common type of the
# two. The running type is kept only while it is "fresh" -- made by an ideal step that changed the type, or by a step
# that kept it; an ideal step that leaves the type as it was ends that, and the following steps compare in the ideal
# type again until one of them changes it. The selected value is cast to the output at the end. That rule fits every
# recorded step of the all-signed host designs; designs with an unsigned input are not fitted by any left-to-right
# chain of local types, so the rule is used only on the recorded spans below.
def minmax_chain_types(types):
    """Intermediate type of each pairwise step (input 2 .. n) of the host MinMax chain (see above)."""
    a = tuple(types[0])
    out = []
    fresh = False
    for k, b in enumerate(types[1:], 1):
        s = 1 if (a[0] or b[0]) else 0
        ia, ib = _int_bits(a[0], a[1], a[2], s), _int_bits(b[0], b[1], b[2], s)
        if k > 1 and fresh and ia > ib:
            t = (s, ia + a[2], a[2])
        else:
            f = max(a[2], b[2])
            t = (s, max(ia, ib) + f, f)
            fresh = t != a
        out.append(t)
        a = t
    return out


# On the coarse span (coarse_minmax_type) every pairwise step uses the one common grid fixdt(1,32,K).
def minmax_coarse_types(types, out_t, words, params):
    """Step types of the host MinMax on the coarse span: fixdt(1,32,K) at every pairwise step."""
    return [coarse_minmax_type(types, out_t, words, params)] * (len(types) - 1)


# The exact-chain span: where no step of the pairwise chain keeps the running type with a shorter fraction than the
# next input's (rounding that input), every step's type is the ideal type of the pair, the chain is an exact
# comparison (every input sfix16, ideal type at most 30 bits inside the 32-bit long) and the selected input is
# rounded once into the output -- the _minmax_compare_type answer. That answer fits every recorded step of the
# all-signed host designs whose chain has no such step; designs with such a step are fitted by neither the chain nor
# the single rounding and stay refused, as do unsigned inputs. Span: 3 .. 8 inputs, each sfix16_En0 .. sfix16_En14,
# output / RndMeth / saturation one of the recorded triples below, Intel x86-64 words (8, 16, 32).
MM3X_TRIPLES = frozenset([
    ((0, 16, 8), "Ceiling", "off"), ((0, 16, 8), "Ceiling", "on"), ((0, 16, 8), "Nearest", "off"),
    ((0, 16, 8), "Round", "on"), ((0, 16, 8), "Zero", "off"),
    ((1, 8, 2), "Ceiling", "off"), ((1, 8, 2), "Ceiling", "on"), ((1, 8, 2), "Floor", "on"),
    ((1, 8, 2), "Nearest", "on"), ((1, 8, 2), "Round", "off"), ((1, 8, 2), "Zero", "off"), ((1, 8, 2), "Zero", "on"),
    ((1, 12, 6), "Ceiling", "off"), ((1, 12, 6), "Ceiling", "on"), ((1, 12, 6), "Convergent", "on"),
    ((1, 12, 6), "Floor", "off"), ((1, 12, 6), "Floor", "on"),
    ((1, 16, 4), "Floor", "off"), ((1, 16, 4), "Nearest", "off"), ((1, 16, 4), "Nearest", "on"),
    ((1, 16, 4), "Round", "off"), ((1, 16, 4), "Zero", "off"),
    ((1, 20, 10), "Floor", "off"), ((1, 20, 10), "Nearest", "off")])


def minmax_chain_keeps_running(types):
    """True when some step of the pairwise chain without the freshness condition (every later step whose running
    integer bits exceed the next input's keeps the running type) keeps it with a shorter fraction than the next
    input's, i.e. may round that input before comparing. Its keeps include every keep of minmax_chain_types, so
    where it is False the chain is an exact comparison under either form."""
    a = tuple(types[0])
    for k, b in enumerate(types[1:], 1):
        s = 1 if (a[0] or b[0]) else 0
        ia, ib = _int_bits(a[0], a[1], a[2], s), _int_bits(b[0], b[1], b[2], s)
        if k > 1 and ia > ib and a[2] < b[2]:
            return True
        if k > 1 and ia > ib:
            a = (s, ia + a[2], a[2])
        else:
            f = max(a[2], b[2])
            a = (s, max(ia, ib) + f, f)
    return False


def minmax_exact_span(types, out_t, words, rnd, sat):
    """True when a host MinMax lies in the recorded exact-chain span (above):
    answered by the exact comparison and one rounding into the output (_minmax_compare_type)."""
    if list(words) != MM3C_WORDS or not isinstance(out_t, tuple) or len(out_t) != 3:
        return False
    if (tuple(out_t), str(rnd), str(sat)) not in MM3X_TRIPLES:
        return False
    ts = [tuple(t) if isinstance(t, (tuple, list)) else t for t in types]
    if not 3 <= len(ts) <= 8 or any(not isinstance(t, tuple) or len(t) != 3 for t in ts):
        return False
    if any(t[0] != 1 or t[1] != 16 or not 0 <= t[2] <= 14 for t in ts):
        return False
    return not minmax_chain_keeps_running(ts)


# The all-signed host designs of the refused classes "an input with fewer fraction bits than the output" and "an input
# whose range exceeds the output" that Simulink ran (31 designs, 29 settings): answered by the chain above (every
# recorded step equal). The settings were recorded one by one, no axis crossed with another, so the span is the
# recorded tuples (input types in port order, output type, RndMeth as written, saturation, function), Intel x86-64
# words (8, 16, 32); everything else keeps the refusal.
MM3S_TUPLES = frozenset([
    (((1, 8, 7), (1, 12, 9), (1, 12, 2), (1, 16, 0)), (1, 32, 16), "Floor", "off", "min"),
    (((1, 8, 7), (1, 16, 8), (1, 12, 9)), (1, 32, 16), "Floor", "off", "max"),
    (((1, 8, 7), (1, 20, 12), (1, 24, 16)), (1, 24, 16), "Floor", "off", "max"),
    (((1, 8, 7), (1, 24, 16), (1, 20, 12)), (1, 24, 16), "Floor", "off", "max"),
    (((1, 12, 8), (1, 8, 2), (1, 12, 8)), (1, 12, 6), "Floor", "off", "min"),
    (((1, 12, 8), (1, 12, 8), (1, 8, 4)), (1, 12, 8), "Floor", "off", "min"),
    (((1, 12, 9), (1, 16, 0), (1, 12, 2), (1, 8, 7)), (1, 32, 16), "Floor", "off", "min"),
    (((1, 12, 9), (1, 16, 8), (1, 8, 7)), (1, 32, 16), "Floor", "off", "max"),
    (((1, 16, 0), (1, 12, 2), (1, 8, 7), (1, 12, 9)), (1, 32, 16), "Floor", "off", "min"),
    (((1, 16, 0), (1, 16, 0), (1, 16, 3), (1, 16, 4), (1, 16, 2)), (1, 8, 2), "Floor", "on", "min"),
    (((1, 16, 0), (1, 16, 2), (1, 16, 1), (1, 16, 3)), (1, 8, 2), "Round", "on", "min"),
    (((1, 16, 0), (1, 16, 8), (1, 24, 16), (1, 20, 12)), (1, 24, 8), "Floor", "off", "max"),
    (((1, 16, 2), (1, 16, 3), (1, 16, 2), (1, 16, 6), (1, 16, 6), (1, 16, 6), (1, 16, 3)), (1, 8, 2), "Zero", "on", "max"),
    (((1, 16, 2), (1, 16, 3), (1, 16, 4), (1, 16, 3), (1, 16, 2), (1, 16, 6)), (1, 8, 2), "Convergent", "on", "max"),
    (((1, 16, 2), (1, 16, 4), (1, 16, 4), (1, 16, 6), (1, 16, 3)), (1, 8, 2), "Zero", "on", "max"),
    (((1, 16, 2), (1, 16, 5), (1, 16, 10), (1, 16, 10)), (0, 16, 8), "Convergent", "off", "min"),
    (((1, 16, 3), (1, 16, 2), (1, 16, 4), (1, 16, 3), (1, 16, 2), (1, 16, 6)), (1, 8, 2), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 16, 2), (1, 16, 4), (1, 16, 3), (1, 16, 2), (1, 16, 6)), (1, 8, 2), "Convergent", "on", "max"),
    (((1, 16, 6), (1, 16, 3), (1, 16, 4), (1, 16, 3), (1, 16, 2), (1, 16, 6)), (1, 8, 2), "Convergent", "on", "max"),
    (((1, 16, 6), (1, 16, 6), (1, 16, 10)), (1, 12, 6), "Ceiling", "off", "min"),
    (((1, 16, 7), (1, 16, 9), (1, 16, 11)), (1, 20, 10), "Convergent", "off", "min"),
    (((1, 16, 8), (1, 12, 9), (1, 16, 0), (1, 20, 12)), (1, 20, 4), "Floor", "off", "min"),
    (((1, 16, 8), (1, 16, 6), (1, 16, 7), (1, 16, 10)), (1, 12, 6), "Round", "off", "max"),
    (((1, 16, 8), (1, 16, 8), (1, 16, 10), (1, 16, 12), (1, 16, 9), (1, 16, 9), (1, 16, 8), (1, 16, 9)), (0, 16, 8), "Round", "off", "max"),
    (((1, 16, 9), (1, 16, 7), (1, 16, 11), (1, 16, 14)), (1, 20, 10), "Zero", "on", "min"),
    (((1, 16, 9), (1, 16, 9), (1, 16, 10), (1, 16, 12), (1, 16, 9), (1, 16, 12), (1, 16, 10)), (0, 16, 8), "Convergent", "off", "max"),
    (((1, 20, 12), (1, 16, 8), (1, 12, 9), (1, 16, 0)), (1, 20, 4), "Floor", "off", "min"),
    (((1, 24, 16), (1, 16, 0), (1, 20, 12), (1, 16, 8)), (1, 24, 8), "Floor", "off", "max"),
    (((1, 24, 16), (1, 20, 12), (1, 16, 8), (1, 16, 0)), (1, 24, 8), "Floor", "off", "max"),
])


def minmax_signed_chain_span(types, out_t, words, rnd, sat, fn):
    """True when a host MinMax is one of the recorded all-signed settings MM3S_TUPLES (answered by
    minmax_chain_types)."""
    if list(words) != MM3C_WORDS or not isinstance(out_t, tuple) or len(out_t) != 3:
        return False
    if any(not isinstance(t, (tuple, list)) or len(t) != 3 for t in types):
        return False
    key = (tuple(tuple(t) for t in types), tuple(out_t), str(rnd), str(sat).strip(), str(fn))
    return key in MM3S_TUPLES


# Recorded settings with the first two inputs signed (a later input may be unsigned): where an input has the output's
# fraction Simulink compares exactly and rounds once into the output; otherwise it follows the chain above
# (minmax_host_types). That rule fits every recorded host design with 3+ inputs whose first two inputs are signed.
# Undetermined, so refused: an unsigned first or second input (some recordings fit neither the chain nor the exact
# comparison). The span opened here is the recorded settings below (input types in port order, output, RndMeth as
# written, saturation, function), Intel x86-64 words (8, 16, 32); no axis is widened.
MM3F_TUPLES = frozenset([
    (((1, 8, 0), (1, 12, 4), (1, 8, 0), (0, 8, 8)), (1, 24, 8), "Floor", "off", "min"),
    (((1, 8, 7), (1, 20, 12), (0, 8, 0), (1, 12, 2), (1, 24, 16)), (1, 24, 14), "Floor", "off", "max"),
    (((1, 12, 2), (1, 16, 8), (0, 8, 0)), (1, 16, 6), "Floor", "off", "min"),
    (((1, 12, 2), (1, 16, 8), (1, 20, 12), (0, 16, 4)), (1, 20, 7), "Floor", "off", "max"),
    (((1, 12, 2), (1, 24, 16), (0, 16, 4), (1, 12, 9)), (1, 32, 16), "Floor", "off", "min"),
    (((1, 12, 2), (1, 24, 16), (1, 12, 9), (0, 16, 4)), (1, 32, 16), "Floor", "off", "min"),
    (((1, 12, 6), (1, 16, 4), (0, 8, 0), (1, 16, 10)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 12, 6), (1, 16, 4), (0, 8, 0), (1, 16, 10), (1, 16, 8)), (1, 20, 8), "Nearest", "off", "min"),
    (((1, 12, 6), (1, 16, 4), (1, 16, 10), (0, 8, 0), (1, 16, 8)), (1, 20, 8), "Nearest", "off", "min"),
    (((1, 12, 6), (1, 16, 8), (1, 16, 4), (0, 8, 0)), (1, 16, 4), "Zero", "on", "max"),
    (((1, 12, 6), (1, 16, 8), (1, 16, 4), (1, 16, 10), (0, 16, 4)), (1, 16, 4), "Floor", "off", "min"),
    (((1, 12, 8), (1, 16, 4), (0, 12, 4), (1, 8, 2)), (1, 16, 4), "Floor", "off", "min"),
    (((1, 12, 9), (1, 16, 8), (1, 12, 2), (0, 8, 0)), (1, 16, 6), "Floor", "off", "min"),
    (((1, 12, 9), (1, 20, 12), (1, 8, 7), (0, 16, 4), (1, 24, 16)), (1, 32, 16), "Floor", "off", "min"),
    (((1, 12, 9), (1, 24, 16), (0, 8, 0), (1, 20, 12), (1, 16, 8)), (1, 24, 15), "Floor", "off", "max"),
    (((1, 12, 9), (1, 24, 16), (0, 16, 4), (1, 16, 8)), (1, 24, 11), "Floor", "off", "min"),
    (((1, 16, 0), (1, 16, 8), (0, 16, 4)), (1, 32, 16), "Floor", "off", "min"),
    (((1, 16, 0), (1, 24, 16), (0, 8, 0), (1, 16, 8), (0, 16, 4)), (1, 24, 8), "Floor", "off", "min"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10)), (1, 20, 8), "Convergent", "off", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10)), (1, 20, 8), "Nearest", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10)), (1, 20, 8), "Round", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (0, 8, 0)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (0, 8, 0)), (1, 32, 12), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (0, 8, 0)), (1, 32, 16), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (0, 8, 0)), (1, 32, 20), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 12, 6)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 4)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 4)), (1, 32, 12), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 4)), (1, 32, 16), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 4)), (1, 32, 20), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 6)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 8)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 8)), (1, 20, 8), "Nearest", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 8)), (1, 20, 8), "Round", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 8)), (1, 32, 12), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 8)), (1, 32, 16), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 8)), (1, 32, 20), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 10)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 12)), (1, 32, 12), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 12)), (1, 32, 16), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 8, 0), (1, 16, 10), (1, 16, 12)), (1, 32, 20), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (0, 16, 4), (1, 16, 8)), (1, 20, 8), "Zero", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 9, 0), (1, 16, 10)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 9, 0), (1, 16, 10), (1, 16, 8)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (0, 8, 0)), (1, 32, 12), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (0, 8, 0)), (1, 32, 16), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (0, 8, 0)), (1, 32, 20), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (1, 16, 4)), (1, 32, 12), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (1, 16, 4)), (1, 32, 16), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (1, 16, 4)), (1, 32, 20), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (1, 16, 8)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (1, 16, 8)), (1, 32, 12), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (1, 16, 8)), (1, 32, 16), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (1, 16, 8)), (1, 32, 20), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (1, 16, 12)), (1, 32, 12), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (1, 16, 12)), (1, 32, 16), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 0), (1, 16, 10), (1, 16, 12)), (1, 32, 20), "Floor", "on", "max"),
    (((1, 16, 4), (1, 12, 6), (1, 16, 8), (0, 16, 4)), (1, 20, 8), "Zero", "on", "max"),
    (((1, 16, 4), (1, 16, 4), (0, 8, 0), (1, 16, 4)), (1, 20, 8), "Convergent", "on", "max"),
    (((1, 16, 4), (1, 16, 4), (1, 16, 10), (0, 16, 4), (1, 16, 4)), (1, 20, 8), "Convergent", "off", "max"),
    (((1, 16, 4), (1, 16, 8), (0, 8, 0), (1, 16, 10), (1, 16, 8)), (1, 16, 8), "Convergent", "off", "max"),
    (((1, 16, 4), (1, 16, 8), (1, 16, 4), (1, 16, 8), (0, 10, 6)), (1, 16, 8), "Convergent", "off", "max"),
    (((1, 16, 4), (1, 16, 10), (0, 10, 6)), (1, 16, 8), "Nearest", "off", "min"),
    (((1, 16, 8), (1, 12, 6), (0, 8, 0), (1, 12, 6), (1, 12, 6)), (1, 16, 8), "Nearest", "off", "min"),
    (((1, 16, 8), (1, 12, 6), (1, 16, 4), (0, 10, 6)), (1, 16, 8), "Zero", "on", "max"),
    (((1, 16, 8), (1, 16, 4), (0, 10, 6), (1, 16, 4)), (1, 20, 8), "Convergent", "off", "max"),
    (((1, 16, 8), (1, 16, 8), (0, 8, 0), (1, 16, 4), (1, 16, 10)), (1, 16, 4), "Floor", "off", "min"),
    (((1, 16, 8), (1, 16, 10), (1, 16, 10), (0, 16, 4), (1, 16, 10)), (1, 16, 4), "Floor", "off", "min"),
    (((1, 16, 8), (1, 20, 12), (1, 24, 16), (0, 10, 6), (1, 12, 9)), (1, 32, 16), "Floor", "off", "min"),
    (((1, 16, 8), (1, 24, 16), (0, 16, 4), (1, 12, 9)), (1, 24, 11), "Floor", "off", "min"),
    (((1, 16, 10), (1, 16, 4), (0, 8, 0)), (1, 16, 8), "Floor", "on", "min"),
    (((1, 16, 10), (1, 16, 4), (1, 16, 8), (0, 8, 0)), (1, 20, 8), "Zero", "off", "max"),
    (((1, 16, 10), (1, 16, 8), (0, 8, 0), (1, 16, 4)), (1, 16, 4), "Convergent", "off", "max"),
    (((1, 20, 12), (1, 12, 2), (0, 10, 6), (1, 16, 0), (0, 16, 4)), (1, 20, 4), "Floor", "off", "min"),
    (((1, 20, 12), (1, 12, 9), (0, 10, 6), (1, 16, 8), (1, 24, 16)), (1, 32, 16), "Floor", "off", "min"),
    (((1, 20, 12), (1, 16, 8), (1, 12, 2), (0, 16, 4)), (1, 20, 7), "Floor", "off", "max"),
    (((1, 20, 12), (1, 16, 8), (1, 24, 16), (0, 10, 6), (1, 12, 9)), (1, 32, 16), "Floor", "off", "min"),
    (((1, 24, 16), (1, 16, 8), (0, 8, 0), (1, 12, 9), (1, 20, 12)), (1, 24, 15), "Floor", "off", "max"),
    (((1, 24, 16), (1, 20, 12), (1, 16, 8), (1, 12, 9), (0, 8, 0)), (1, 24, 15), "Floor", "off", "max"),
])


def minmax_host_types(types, out_t):
    """Step types of the host MinMax chain: when an input's fraction length equals the output's, every step uses the
    ideal type of all inputs (exact comparison, one rounding into the output); otherwise minmax_chain_types."""
    ts = [tuple(t) for t in types]
    if any(t[2] == out_t[2] for t in ts):
        return [minmax_ideal_type(ts)] * (len(ts) - 1)
    return minmax_chain_types(ts)


# Host MinMax with exactly three fixed-point inputs (native recordings, R2026b: grid BSM41G_1..2, the one-factor
# probes TRXM1 / TRXM2, the head-disagreement set TRXMD_1, the check sets TRXMC / TRXMK and every three-input recording
# of minmax3_*). With T1 = _minmax_compare_type(u1, u2), A = _minmax_compare_type(u1, u2, u3) and "wide" when the ideal
# common type of all three is wider than the long word:
#   keep -- u1 and u2 differ in type and T1, widened to the larger native container of T1 and u3 (fraction and sign
#           of T1), has strictly more integer bits than u3;
#   fm   -- an input has the output's fraction length.
# keep and (not fm, or wide with an unsigned input, or T1 is u2's own type and u1 has its fraction length): step 1 in
# T1, step 2 in the widened T1. Otherwise fm or wide: both steps in A. Otherwise step 1 in T1, step 2 in
# _minmax_compare_type(T1, u3). Each step casts both operands into its type (the block's rounding and saturation /
# wrap) and keeps the selected value there; the result is cast into the output.
def minmax3_chain(types, out_t, words):
    ts = [tuple(t) for t in types]
    t1 = _minmax_compare_type(ts[:2], out_t, words)
    b = ts[2]
    s = 1 if any(t[0] for t in ts) else 0
    wide = max(_int_bits(t[0], t[1], t[2], s) for t in ts) + max(t[2] for t in ts) > words[-1]
    fm = any(t[2] == out_t[2] for t in ts)
    a = _minmax_compare_type(ts, out_t, words)
    s2 = 1 if (t1[0] or b[0]) else 0
    if ts[0] != ts[1]:
        c1, cb = _native_container(t1[1], words), _native_container(b[1], words)
        aw = (t1[0], max(c1, cb), t1[2])
        if _int_bits(aw[0], aw[1], aw[2], s2) > _int_bits(b[0], b[1], b[2], s2) and (
                not fm or (wide and any(t[0] == 0 for t in ts)) or (t1 == ts[1] and ts[0][2] == t1[2])):
            return [t1, aw]
    if fm or wide:
        return [a, a]
    return [t1, _minmax_compare_type([t1, b], out_t, words)]


def minmax_pair_type(a, b):
    """ The host's working type of two MinMax inputs: signed if either is, the larger
    integer part, the larger fraction, the fraction cut where that needs more than 32 bits."""
    s = 1 if a[0] or b[0] else 0
    i = max(t[1] - t[0] - t[2] for t in (a, b))
    f = min(max(a[2], b[2]), 32 - s - i)
    return s, 32, f


def minmax_uus_chain(types):
    """ The two working types of a host MinMax with the signs unsigned, unsigned,
    signed: the running value stays UNSIGNED, the third input is cast into an unsigned 32-bit word; None in the cell
    that stays refused (the third input reaches at least as far as the first two and has fewer fraction bits)."""
    t1 = minmax_pair_type(types[0], types[1])
    reach = lambda t: t[1] - t[0] - t[2]
    i1, i3 = max(reach(types[0]), reach(types[1])), reach(types[2])
    if i3 >= i1 and types[2][2] < t1[2] or tuple(types[0]) == tuple(types[1]):
        return None   # (first two of one type: the one design of a recording with it differs; 39 of 39 others are right)
    return [t1, (0, 32, min(t1[2], 32 - max(i1, i3)))]


def minmax3_mode(types, out_t, words):
    """None where the three-input host MinMax rule (minmax3_chain) applies, else the reason the setting stays
    refused: host Intel words (8, 16, 32), every input and the output 2 .. 32 bits."""
    ts = [tuple(t) for t in types]
    if list(words) != MM3C_WORDS or len(ts) != 3 or not isinstance(out_t, tuple) or len(out_t) != 3:
        return "not the recorded host three-input span"
    if any(not isinstance(t, tuple) or len(t) != 3 or not 2 <= t[1] <= 32 for t in ts + [out_t]):
        return "a type outside 2 .. 32 bits"
    if _minmax_compare_type(ts[:2], out_t, words) != _minmax_compare_type(ts[:2], (1, 32, 1 << 10), words):
        # the first pair's comparison type is limited by the output's fraction (wider than the long word): one
        # recording (an unsigned third input) compares the third input in an unsigned type no form above gives
        return "the first pair's comparison type is limited by the output's fraction length (not determined)"
    return None


def minmax_frac_match_span(types, out_t, words, rnd, sat, fn):
    """True when a host MinMax is one of the recorded settings MM3F_TUPLES (answered by minmax_host_types)."""
    if list(words) != MM3C_WORDS or not isinstance(out_t, tuple) or len(out_t) != 3:
        return False
    if any(not isinstance(t, (tuple, list)) or len(t) != 3 for t in types):
        return False
    key = (tuple(tuple(t) for t in types), tuple(out_t), str(rnd), str(sat).strip(), str(fn))
    return key in MM3F_TUPLES


# The exact-comparison span (the gate's fallback "every input has at least the output's fraction bits and a range
# inside it", and minmax_exact_span) answers with the exact comparison. Where no input has the output's fraction the
# rule above says chain instead; the recorded designs of that span fit both. The two answers can differ only where the
# chain rounds to a grid coarser than the output's, or finer under a rounding other than Floor / Ceiling / Zero (those
# compose with the final cast and commute with the selection). There a run is answered only at the steps where both
# agree and stops at the first other step (UNSUPPORTED).
MM_COMPOSING = ("Floor", "Ceiling", "Zero")


def minmax_exact_unsure(types, out_t, rnd):
    """True when a host MinMax with 3+ inputs answered by the exact comparison has no input with the output's fraction
    and a chain step whose rounding can make the chain's answer differ (see above)."""
    ts = [tuple(t) for t in types]
    if len(ts) < 3 or not isinstance(out_t, tuple) or len(out_t) != 3:
        return False
    o = out_t[2]
    if any(t[2] == o for t in ts):
        return False   # decided: exact (minmax_host_types)
    a = ts[0]
    for b, t in zip(ts[1:], minmax_chain_types(ts)):
        if (t[2] < b[2] or t[2] < a[2]) and (t[2] < o or (t[2] > o and str(rnd) not in MM_COMPOSING)):
            return True
        a = t
    return False


def minmax_ideal_type(types):
    """The ideal common type of all inputs (exact comparison)."""
    s = 1 if any(t[0] for t in types) else 0
    f = max(t[2] for t in types)
    return (s, max(_int_bits(t[0], t[1], t[2], s) for t in types) + f, f)


MM_CHOICE_MSG = ("MinMax with %d inputs, no input with the output's fraction: the exact comparison with one rounding "
                 "and the pairwise chain with rounded intermediate types give different answers here (%d / %d stored "
                 "in the output type); the recordings of this setting do not decide between them -- move the inputs "
                 "off this value or record it")


def minmax_chain_eval(vals, fls, chain, fm, pick):
    """Run the pairwise chain on stored integers vals (fraction lengths fls); returns (value, fraction length)."""
    acc, af = vals[0], fls[0]
    for x, fx, t in zip(vals[1:], fls[1:], chain):
        acc = pick(_cast(acc, af, t[0], t[1], t[2], fm), _cast(x, fx, t[0], t[1], t[2], fm))
        af = t[2]
    return acc, af


def _blk_minmax(case):
    p = case["params"]
    words = _hw_words(case)
    vals = _ins(case)
    types = [(v[0], v[1], v[2]) for v in vals]
    ot = p["OutDataTypeStr"]
    out_t = parse_type(ot)
    if out_t is None:
        if ot == _SAME_FIRST:
            out_t = types[0]
        else:  # internal rule: widest input word (no padding), range of the widest-range input
            s = 1 if any(t[0] for t in types) else 0
            ib = max(_int_bits(t[0], t[1], t[2], s) for t in types)
            w = max(t[1] for t in types)
            out_t = (s, w, min(max(t[2] for t in types), w - ib))
    fm = _blk_fm(p)
    rnd, sat, fn = p.get("RndMeth", "Floor"), p.get("SaturateOnIntegerOverflow", "off"), p.get("Function")
    if p.get("_MM3_ALL") == "1":   # the three-input host rule, chosen by fxgraph_lib
        y, yf = minmax_chain_eval([v[3] for v in vals], [v[2] for v in vals], minmax3_chain(types, out_t, words), fm,
                                  min if fn == "min" else max)
        return _out(*out_t, _cast(y, yf, *out_t, fm))
    why = minmax_unresolved(types, out_t, words, fm["rm"]) or minmax_wide_unobserved(types, out_t, words) or \
        minmax_capped_wrap(types, out_t, words, fm["om"], str(rnd), fn) or \
        (None if words and minmax_frac_match_span(types, out_t, words, rnd, sat, fn) else minmax_mixed_sign_many(
            types, out_t, words, fm["rm"], not str(p.get("OutDataTypeStr", "Inherit")).strip().startswith("Inherit")))
    if why:
        raise ValueError(why)
    pick = min if fn == "min" else max
    coarse = bool(words) and coarse_minmax_type(types, out_t, words, p) is not None
    if words and (coarse or minmax_signed_chain_span(types, out_t, words, rnd, sat, fn)
                  or minmax_frac_match_span(types, out_t, words, rnd, sat, fn)):
        chain = minmax_coarse_types(types, out_t, words, p) if coarse else minmax_host_types(types, out_t)
        y, yf = minmax_chain_eval([v[3] for v in vals], [v[2] for v in vals], chain, fm, pick)
        s, w, f = out_t
        return _out(s, w, f, _cast(y, yf, s, w, f, fm))
    cs, cw, cf = _minmax_compare_type(types, out_t, words)
    xs = [_cast(n, f, cs, cw, cf, fm) for (_s, _w, f, n) in vals]
    mid = minmax_carry_span(types, out_t, words, str(rnd), fm["om"], fn)
    if mid:   # the recorded two-step span: this input goes through U (rounded, wrapped) into the comparison type
        k, u = mid
        xs[k] = _cast(_cast(vals[k][3], vals[k][2], u[0], u[1], u[2], fm), u[2], cs, cw, cf, fm)
    y = pick(xs)
    s, w, f = out_t
    r = _cast(y, cf, s, w, f, fm)
    if words and not mid and 3 <= len(types) <= 8 and minmax_exact_unsure(types, out_t, rnd):
        c, cf2 = minmax_chain_eval([v[3] for v in vals], [v[2] for v in vals], minmax_chain_types(types), fm, pick)
        c = _cast(c, cf2, s, w, f, fm)
        if c != r:
            raise LutUnrecorded(MM_CHOICE_MSG % (len(types), r, c))
    return _out(s, w, f, r)


# ---------------------------------------------------------------- blocks
_NAMED_INT = {"int8": (1, 8, 0), "uint8": (0, 8, 0), "int16": (1, 16, 0), "uint16": (0, 16, 0),
              "int32": (1, 32, 0), "uint32": (0, 32, 0)}
_FI_RE = None


def _named_type(text):
    """'fixdt(s,w,f)' / built-in integer name -> (s, w, f); 'double' / 'single' / 'boolean' as strings; else None."""
    text = text.strip()
    t = _parse_fixdt(text)
    if t is not None:
        return t
    if text in _NAMED_INT:
        return _NAMED_INT[text]
    if text in ("double", "single", "boolean"):
        return text
    return None


def _type_key(text):
    """A data-type parameter as a key: the (s, w, f) triple of any spelling of a fixed-point or built-in integer type,
    'double' / 'single' / 'boolean', else the text with its whitespace collapsed (Inherit rules, expressions)."""
    t = _named_type(str(text))
    return tuple(t) if isinstance(t, tuple) else " ".join(str(text).split())


def _frac_text(p, default=""):
    """FractionDataTypeStr as one canonical text: fixdt(s,w,f) for any spelling of a fixed-point type, else the text
    with its whitespace collapsed."""
    t = _type_key(p.get("FractionDataTypeStr", default))
    return "fixdt(%d,%d,%d)" % t if isinstance(t, tuple) and len(t) == 3 else t


def _num_text(v):
    """An exact rational as a short text: an integer, else its decimal when finite, else p/q."""
    v = Fraction(v)
    if v.denominator == 1:
        return str(v.numerator)
    d = v.denominator
    while d % 2 == 0:
        d //= 2
    while d % 5 == 0:
        d //= 5
    return str(Decimal(v.numerator) / Decimal(v.denominator)) if d == 1 else "%d/%d" % (v.numerator, v.denominator)


class FiLiteralError(ValueError):
    """A fi(...) literal refused at the entry: code BAD_PARAM (Simulink rejects it) or UNSUPPORTED."""
    def __init__(self, code, message):
        ValueError.__init__(self, message)
        self.code = code


def _parse_fi(text):
    """'fi(v,s,w,f)' -> (v, s, w, f) or None."""
    global _FI_RE
    if _FI_RE is None:
        _FI_RE = re.compile(r"^\s*fi\(\s*([^,]+?)\s*,\s*([01])\s*,\s*(\d+)\s*,\s*(-?\d+)\s*\)\s*$")
    m = _FI_RE.match(text)
    if not m:
        return None
    vt, s, w, f = m.group(1).strip(), int(m.group(2)), int(m.group(3)), int(m.group(4))
    if "_" in vt or re.search(r"0[oO]", vt):
        # MATLAB's number syntax has no digit separators and no 0o octal (Simulink rejects the value)
        raise FiLiteralError("BAD_PARAM", "fi value %r: not a MATLAB number (no '_' separators or 0o octal; Simulink "
                             "rejects the value)" % vt)
    if w < 1 or (s and w < 2):
        raise FiLiteralError("BAD_PARAM", "fi(%s, %d, %d, %d): word length %d is not valid for a %s type (Simulink "
                             "rejects it)" % (vt, s, w, f, w, "signed" if s else "unsigned"))
    if re.search(r"0[xXbB]", vt):
        lit = re.fullmatch(r"\s*(0[xX][0-9a-fA-F]+|0[bB][01]+)\s*", vt)
        if lit:
            exact = Fraction(int(lit.group(1), 0))
        else:
            r = matlab_int_expr(vt)   # MATLAB's integer-class arithmetic (0xFF+1 saturates in uint8, 0x00FF+1 is 256)
            exact = r[0] if r is not None else None
        if exact is None:
            raise FiLiteralError("UNSUPPORTED", "fi value %r: this hexadecimal / binary expression is outside the "
                                 "integer-class arithmetic the engine reproduces" % vt)
        if Fraction(float(exact)) != exact:
            raise FiLiteralError("UNSUPPORTED", "fi value %r is %s, which a double does not hold exactly; the engine "
                                 "reads fi values as doubles, so this value is not supported" % (vt, exact))
        return float(exact), s, w, f
    try:
        v = float(vt)
    except ValueError:
        v = _double_expr(vt)
        if v is None:
            raise
    return v, s, w, f


def _double_expr(text):
    """The double MATLAB computes for plain arithmetic with sqrt and pi (for example, fi(1/sqrt(2),1,16,15)): numbers,
    + - * /, parentheses, sqrt(..), pi -- each operation correctly rounded in IEEE double, as in MATLAB. None for
    anything else (powers included: MATLAB's ^ is not guaranteed to round like Python's)."""
    import ast
    import math
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError:
        return None

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            return float(n.value)
        if isinstance(n, ast.Name) and n.id == "pi":
            return math.pi
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = ev(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Div) and b == 0:
                raise ValueError
            return {ast.Add: a + b, ast.Sub: a - b, ast.Mult: a * b}.get(type(n.op)) if not \
                isinstance(n.op, ast.Div) else a / b
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "sqrt" and len(n.args) == 1 \
                and not n.keywords:
            v = ev(n.args[0])
            if v < 0:
                raise ValueError
            return math.sqrt(v)
        raise ValueError
    try:
        return ev(tree)
    except (ValueError, RecursionError):
        return None


def _fmt_double(x):
    """MATLAB double rendered with 17 significant digits, trailing zeros dropped (C %.17g)."""
    return "%.17g" % x


_NEAREST_SAT = {"rm": "Nearest", "om": "Saturate"}


def _blk_constant(case):
    p = case["params"]
    v = p["Value"].strip()
    if str(p.get("OutDataTypeStr", "")).strip() == "boolean":   # v != 0
        return {"bool": 1 if float(v) != 0 else 0}
    fiv = _parse_fi(v)
    ot = p.get("OutDataTypeStr", "Inherit: Inherit from 'Constant value'")
    if fiv is not None:
        fs, fw, ff = fiv[1:]
        fn = _quant_param(fiv[0], fs, fw, ff)  # fi() construction: nearest, saturate
    if ot.startswith("Inherit"):
        if fiv is not None:
            return _out(fs, fw, ff, fn)
        return {"cls": "double", "num": _fmt_double(float(v))}
    t = _named_type(ot)
    if t == "double":
        return {"cls": "double", "num": _fmt_double(fn * 2.0 ** -ff if fiv is not None else float(v))}
    s, w, f = t
    if fiv is not None:
        return _out(s, w, f, _cast(fn, ff, s, w, f, _NEAREST_SAT))
    return _out(s, w, f, _quant_param(float(v), s, w, f))


# Stateful blocks (Delay, Discrete FIR): recordings show one case per time step and the harness
# evaluates cases one at a time in file order, so inputs of earlier steps of the same module are kept
# here (keyed by op/batch/block; a module restarts at step 0). Cases of a module must arrive in step order.
_HIST = {}


def _history(case):
    key = (case["op"], case["batch"], case["block"])
    h = _HIST.get(key)
    if case["step"] == 0 or h is None:
        h = _HIST[key] = []
    if len(h) != case["step"]:
        raise ValueError("stateful block %s: step %d arrived after %d steps" % (key, case["step"], len(h)))
    h.append([(0, 1, 0, int(v["bool"])) if isinstance(v, dict) and "bool" in v else _decode(v) for v in case["ins"]])
    return h


def _blk_delay(case):
    p = case["params"]
    h = _history(case)
    L = int(p.get("DelayLength", "1")) if p["BlockType"] == "Delay" else 1
    s, w, f, _ = h[-1][0]
    k = case["step"]
    if k >= L:
        return _out(s, w, f, h[k - L][0][3])
    return _out(s, w, f, _quant_param(float(p["InitialCondition"]), s, w, f))


def _port_shift(n, k, d, bp, s, w):
    """Shift Arithmetic, shift amount k from the port (
    recordings: every recorded step). The shift is
    saturated to int16; the right-shift amount a (Right: k > 0; Left: -k for k > 0; Bidirectional: k) is combined with
    the binary-point shift as a - BinPtShiftNumber in 16-bit two's complement. Where that wraps (or is -32768, whose
    negation wraps) the direction follows the wrapped sign: >= 0 or -32768 shifts right, else left. The stored
    integer is then shifted by |a| (left: wrapped to the word; right: arithmetic)."""
    k = min(max(k, -32768), 32767)
    a = (k if k > 0 else 0) if d == "Right" else (-k if k > 0 else 0) if d == "Left" else k
    if a == 0:
        return n
    m = a - bp
    if not -32768 < m <= 32767:
        wm = ((m + 32768) & 0xFFFF) - 32768
        a = abs(a) if (wm >= 0 or wm == -32768) else -abs(a)
    if a > 0:
        return n >> min(a, w + 1)
    return _overflow(n << min(-a, w + 1), s, w, "Wrap")   # every bit is out beyond the word


def _blk_shift(case):
    """Shift Arithmetic: stored integer shifted (left: wrap to the word, right: arithmetic/floor);
    the binary point moves by BinPtShiftNumber (fl_out = fl_in - BinPtShiftNumber).
    Bidirectional: positive BitShiftNumber shifts right, negative shifts left."""
    p = case["params"]
    s, w, f, n = _ins(case)[0]
    d = p["BitShiftDirection"]
    if str(p.get("BitShiftNumberSource", "Dialog")) == "Input port":
        # recordings (10 designs, 10 / 10): the shift from port 2 each step; Left / Right shift by k > 0
        # and pass the value for k <= 0; Bidirectional: k > 0 right, k < 0 left
        k = _ins(case)[1][3]
        if k > 2147483647:
            # recordings (uint32 port): Simulink
            # computes every earlier step and stops at the first port value of 2^31 or more (ShiftNonIntParam)
            raise SimDiagnostic("the shift value %d from the port is not an integer between -2147483648 and 2147483647: "
                                "Simulink stops the simulation (ShiftNonIntParam)" % k)
        if str(p.get("DiagnosticForOORShift", "Warning")).strip() == "Error":   # whatever CheckOORBitShift says (native, a reader, B1)
            # recordings (14 stops, 6 in-range runs): the net shift must
            # be 0 .. 31 (Left / Right) or -31 .. 31 (Bidirectional), for every data and shift-port type recorded;
            # outside, Simulink stops at that step (Simulink:blocks:ShiftOutOfRange)
            lo_ = -31 if d == "Bidirectional" else 0
            if not lo_ <= k <= 31:
                raise SimDiagnostic("the net shift value %d is out of range (%d .. 31): Simulink stops the simulation "
                                    "(DiagnosticForOORShift 'Error', ShiftOutOfRange)" % (k, lo_))
        rng = str(p.get("_ShiftRange", "")).split()
        if p.get("_ShiftGeneral"):
            pass
        elif rng:   # the recorded shift range of this setting (engine/msh_domain.json)
            if not int(rng[0]) <= k <= int(rng[1]):
                raise LutUnrecorded("Shift Arithmetic: a shift of %d from the port is outside the range answered "
                                    "for this setting (%s .. %s: the shifts whose recorded results follow this rule)"
                                    % (k, rng[0], rng[1]))
        elif abs(k) > 7 or abs(k) >= w:   # recorded shifts are -7 .. 7
            raise LutUnrecorded("Shift Arithmetic: a shift of %d from the port on a %d-bit word is not recorded "
                                "(recorded: -7 .. 7); record a design with this shift to open it" % (k, w))
        if p.get("_ShiftGeneral"):
            v = _port_shift(n, k, d, int(p.get("BinPtShiftNumber", "0")), s, w)
        elif (d == "Left" and k > 0) or (d == "Bidirectional" and k < 0):
            v = _overflow(n << min(abs(k), w + 1), s, w, "Wrap")   # every bit is out beyond the word
        elif (d == "Right" and k > 0) or (d == "Bidirectional" and k > 0):
            v = n >> min(k, w + 1)
        else:
            v = n
        return _out(s, w, f - int(p.get("BinPtShiftNumber", "0")), v)
    k = int(p["BitShiftNumber"])
    if d == "Left" or (d == "Bidirectional" and k < 0):
        v = _overflow(n << abs(k), s, w, "Wrap")
    else:
        v = n >> abs(k)
    return _out(s, w, f - int(p["BinPtShiftNumber"]), v)


def _truth(v):
    """Logical value of an input record: boolean as given, numbers nonzero = true."""
    if "bool" in v:
        return 1 if int(v["bool"]) else 0
    return 1 if _decode(v)[3] != 0 else 0


def _blk_logic(case):
    op = case["params"]["Operator"]
    xs = [_truth(v) for v in case["ins"]]
    if op == "AND":
        r = all(xs)
    elif op == "OR":
        r = any(xs)
    elif op == "NAND":
        r = not all(xs)
    elif op == "NOR":
        r = not any(xs)
    elif op == "XOR":
        r = sum(xs) % 2 == 1
    elif op == "NXOR":
        r = sum(xs) % 2 == 0
    elif op == "NOT":
        r = not xs[0]
    else:
        raise ValueError("logical operator %r" % op)
    return _bool_or_named(case["params"].get("OutDataTypeStr", "boolean"), r)


def _const_value(text):
    """Numeric literal, a built-in integer cast such as 'int8(-21)', or fi(v, s, w, f) (its quantised value:
    nearest, saturating; recordings, Compare To Constant fi(3,1,16,0)) -> float."""
    import re
    fiv = _parse_fi(text)
    if fiv is not None:
        v = Fraction(_quant_param(fiv[0], *fiv[1:])) / Fraction(2) ** fiv[3]
        return float(v) if Fraction(float(v)) == v else v   # 54 bits and more: kept whole (native, a reader: c_u64)
    m = re.match(r"^\s*(u?int(?:8|16|32))\((.*)\)\s*$", text)
    if m:
        lo_hi = {"int8": (-128, 127), "uint8": (0, 255), "int16": (-32768, 32767), "uint16": (0, 65535),
                 "int32": (-2 ** 31, 2 ** 31 - 1), "uint32": (0, 2 ** 32 - 1)}[m.group(1)]
        r = Fraction(float(m.group(2)))
        mag = (abs(r.numerator) * 2 + r.denominator) // (2 * r.denominator)   # MATLAB: ties away from zero
        v = -mag if r < 0 else mag
        return float(max(lo_hi[0], min(lo_hi[1], v)))
    return float(text)


def _bool_or_named(out_text, r):
    """Logical result in the block's output type: 'boolean' -> {bool}, an integer type -> 0/1 in it."""
    t = _named_type(out_text)
    if t in (None, "boolean"):
        return {"bool": 1 if r else 0}
    if t == "double":
        return {"cls": "double", "num": "1" if r else "0"}
    s, w, f = t
    if f < 0:  # 1 is not representable; never observed (recordings only has boolean / uint8)
        raise ValueError("logical output type %s not supported" % out_text)
    return _out(s, w, f, (1 << f) if r else 0)


def _blk_cmpconst(case):
    """Compare To Constant: the constant is quantised to the input type (nearest, saturate) and the
    stored integers are compared."""
    p = case["params"]
    s, w, f, n = _ins(case)[0]
    c = _quant_param(_const_value(p["const"]), s, w, f)
    return _bool_or_named(p.get("OutDataTypeStr", "boolean"), _RELOPS[p["relop"]](n, c))


class SimDiagnostic(Exception):
    """A run-time condition on which Simulink stops the simulation with an error."""


def _switch_pick_type(types):
    """Switch / Multiport Switch output 'internal rule' (fitted to recordings): the data input with the
    greatest range (integer bits excluding the sign bit); among equal ranges the most precise one."""
    return max(types, key=lambda t: (t[1] - t[2] - t[0], t[2]))


def _bool_select(p, data, idx):
    """recordings (host and ASIC/FPGA alike): boolean data ports of Switch / Multiport Switch.
    All data ports boolean: the internal rule (and, for Switch, an explicit 'boolean') gives a boolean output that
    is the selected value. Boolean mixed with fixed point is recorded for one fixed-point type only, and boolean data
    into an explicit fixed-point output not at all: refused.
    recordings (70 designs, host and ASIC/FPGA): boolean data mixed
    with fixed-point data. Internal rule: the boolean counts as uint8 in _switch_pick_type (greatest integer range,
    then precision); when it wins the output is boolean (selected value != 0), else the fixed-point type (a boolean
    selected gives 0 / 1 cast into it). 'Inherit: Same as first input' (Switch): the first data port's type,
    boolean or not. Equal ranges between the boolean and a fixed-point type were recorded once only: refused."""
    ot = p["OutDataTypeStr"]
    if all("bool" in v for v in data):
        if ot not in (_INHERIT_RULE, "boolean", _SAME_FIRST):
            raise ValueError("boolean data ports into output type %s (not recorded)" % ot)
        return {"bool": 1 if int(data[idx]["bool"]) else 0}
    types = [(0, 8, 0) if "bool" in v else _decode(v)[:3] for v in data]
    if ot == _SAME_FIRST:
        win = 0
    elif ot == _INHERIT_RULE:
        keys = [(t[1] - t[2] - t[0], t[2]) for t in types]
        if keys.count(max(keys)) > 1:
            # a Switch with the boolean on u1 and a uint8-range type on u3 takes u3's type (as for fixed-point ties,
            # u3 first): recordings; the other way round
            # is not recorded
            if p.get("BlockType") == "Switch" or (len(data) == 2 and "bool" in data[0] and "bool" not in data[1]
                                                    and p.get("Criteria") is not None):
                win = 1
            else:
                raise ValueError("boolean and fixed-point data of equal range on a selection block (not recorded)")
        else:
            win = keys.index(max(keys))
    else:
        raise ValueError("boolean and fixed-point data ports into output type %s (not recorded)" % ot)
    v = data[idx]
    if "bool" in data[win]:
        return {"bool": int((int(v["bool"]) if "bool" in v else _decode(v)[3]) != 0)}
    s, w, f = types[win]
    if "bool" in v:
        return _out(s, w, f, _cast(1 if int(v["bool"]) else 0, 0, s, w, f, _blk_fm(p)))
    ds, dw, df, dn = _decode(v)
    return _out(s, w, f, _cast(dn, df, s, w, f, _blk_fm(p)))


def _blk_switch(case):
    p = case["params"]
    u1, u2, u3 = case["ins"]
    crit = p["Criteria"]
    if "bool" in u1 or "bool" in u3:
        if "bool" in u2:
            take = int(u2["bool"]) != 0
        elif crit == "u2 ~= 0":
            take = _decode(u2)[3] != 0
        else:
            # the threshold comparison does not depend on the data types
            s2, w2, f2, n2 = _decode(u2)
            q = _quant_param(float(p["Threshold"]), s2, w2, f2)
            take = n2 >= q if crit == "u2 >= Threshold" else n2 > q
        return _bool_select(p, [u1, u3], 0 if take else 1)
    t1, t3 = _decode(u1), _decode(u3)
    if "bool" in u2:
        take = int(u2["bool"]) != 0  # boolean control: passes u1 when true, whatever the criterion
    else:
        s2, w2, f2, n2 = _decode(u2)
        if crit == "u2 ~= 0":
            take = n2 != 0
        else:
            q = _quant_param(float(p["Threshold"]), s2, w2, f2)
            take = n2 >= q if crit == "u2 >= Threshold" else n2 > q
    ot = p["OutDataTypeStr"]
    if ot == _SAME_FIRST:
        t = t1[:3]
    elif ot == _INHERIT_RULE:
        # recordings (168 recorded tie blocks): equal range and fraction length but
        # different signedness (sfix(w+1) against ufix(w)) -- Simulink takes u3's type (a Multiport Switch keeps the
        # first data port); max() keeps the first of equals, so u3 goes first
        t = _switch_pick_type([t3[:3], t1[:3]])
    else:
        t = _named_type(ot)
    s, w, f = t
    src = t1 if take else t3
    return _out(s, w, f, _cast(src[3], src[2], s, w, f, _blk_fm(p)))


def _real_value(v):
    """Exact value of an input record: fixed point / integers as Fraction, double/single from the text."""
    if "bool" in v:
        return Fraction(int(v["bool"]))
    if "cls" in v and v["cls"] in ("double", "single"):
        return Fraction(float(v["num"]))
    s, w, f, n = _decode(v)
    return Fraction(n) / (Fraction(2) ** f)


def mps_indices(p):
    """The DataPortIndices of a Multiport Switch in 'Specify indices' order, as integers ({6,4,5} or [6 4 5])."""
    return [int(x) for x in str(p.get("DataPortIndices", "")).strip().strip("{}[]").replace(",", " ").replace(";", " ").split()]


def _blk_mpswitch(case):
    p = case["params"]
    ctrl, data = case["ins"][0], case["ins"][1:]
    spec = p["DataPortOrder"] == "Specify indices"
    n = int(p["Inputs"]) if not spec else len(mps_indices(p))
    extra = p["DataPortForDefault"] == "Additional data port"
    c = _real_value(ctrl)
    base = 0 if p["DataPortOrder"].startswith("Zero") else 1
    k = c - base  # 0-based data port
    if spec:
        # recordings (24 designs, 24 / 24 bit-exact): the port whose index equals the control, else the
        # default port (the last data port, or the additional one)
        ix = mps_indices(p)
        idx = ix.index(int(c)) if c.denominator == 1 and int(c) in ix else None
    else:
        idx = int(k) if (k.denominator == 1 and 0 <= k < n) else None
    if idx is not None:
        pass
    else:
        if (p.get("DiagnosticForDefault", "None") == "Error" or n == 1) and \
                not str(case.get("op", "")).startswith("probe:"):   # the engine's compile-time type probe (zeros)
            # Simulink stops here (MPSwitchControlInputOORIndexValue / ...RangeError)
            raise SimDiagnostic("Multiport Switch control %s is out of range of the %d data port(s): Simulink stops "
                                "with an error (DiagnosticForDefault Error, or a single data port)" % (c, n))
        idx = len(data) - 1  # last data port, or the additional default port
    if any("bool" in v for v in data):
        return _bool_select(p, data, idx)
    types = [_decode(v)[:3] for v in data]
    ot = p["OutDataTypeStr"]
    if ot == _INHERIT_RULE:
        t = _switch_pick_type(types)
    elif ot == _SAME_FIRST:
        t = types[0]
    else:
        t = _named_type(ot)
    s, w, f = t
    ds, dw, df, dn = _decode(data[idx])
    return _out(s, w, f, _cast(dn, df, s, w, f, _blk_fm(p)))


def _productn_type(ops, types, words):
    """Product/Divide output 'internal rule' (fitted to recordings): decided by the first two operands only (after the
    one-bit rule below).
    '**': full-precision product, padded to a native word if it fits one. One '/' among the first two:
    fl = fl(numerator) - fl(denominator), word = widest of the two padded to a native word.
    Single '/' (reciprocal): same signedness and word, fl = wl - fl_in - 1 - s."""
    if len(types) == 1:
        s, w, f = types[0]
        if ops == "/":
            return s, w, w - f - 1 - s
        return types[0]
    if set(ops) == {"*"}:
        # multiplications only: the ufix1 factors drop out, then the first two
        # remaining factors decide; with one left, its type; with none left, the general rule (uint8)
        rest = [t for t in types if tuple(t) != UFIX1]
        if len(rest) == 1:
            return tuple(rest[0])
        if rest:
            types = rest
    elif ops[0] == "*" and ops[1] == "*":
        # mixed operators: the first two operands by position, with the one-bit rule (U*A/B -> A)
        t = one_bit_product(types[0], types[1], words)
        if t is not None:
            return t
    (sa, wa, fa), (sb, wb, fb) = types[0], types[1]
    s = 1 if (sa or sb) else 0
    if ops[0] == "*" and ops[1] == "*":
        return s, _native_container(wa + wb, words), fa + fb
    if ops[0] == "*":  # a / b
        return s, _native_container(max(wa, wb), words), fa - fb
    if ops[1] == "*":  # b / a
        return s, _native_container(max(wa, wb), words), fb - fa
    raise ValueError("Product inputs %r: '//' not observed" % ops)


def _quant_fraction(x, s, w, f, fm):
    """Round an exact rational to (s, w, f) with the block's rounding and overflow."""
    num, den = x.numerator, x.denominator
    if f >= 0:
        num <<= f
    else:
        den <<= -f
    return _overflow(_round_quot(num, den, fm["rm"]), s, w, fm["om"])


PRODUCTN_STEPWISE = True  # True: every partial product/quotient is rounded to the output type


def _blk_productn(case):
    p = case["params"]
    words = _hw_words(case)
    vals = _ins(case)
    ops = str(p["Inputs"]).strip()
    if ops.isdigit():
        ops = "*" * int(ops)
    types = [v[:3] for v in vals]
    ot = p["OutDataTypeStr"]
    if ot == _INHERIT_RULE:
        t = _productn_type(ops, types, words)
    elif ot == _SAME_FIRST:
        t = types[0]
    else:
        t = _named_type(ot)
    s, w, f = t
    fm = _blk_fm(p)
    # 'Simplest' rounds a product down (Floor) but a quotient toward zero (observed in recordings)
    fmq = dict(fm, rm="Zero") if p.get("RndMeth") == "Simplest" else fm
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    exact = [Fraction(v[3]) / (Fraction(2) ** v[2]) for v in vals]

    def divide(a, b):
        if b == 0:  # observed (1618 recordings cases): saturates by the sign of the dividend
            return None
        return a / b

    if ops == "/*":  # computed as u2 / u1 (no intermediate reciprocal)
        q = divide(exact[1], exact[0])
        if q is None:
            _div0()
            return _out(s, w, f, lo if exact[1] < 0 else hi)
        return _out(s, w, f, _quant_fraction(q, s, w, f, fmq))
    acc = exact[0] if ops[0] == "*" else None
    last = fm
    # a zero divisor gives the output type's extreme -- max, or min
    # for a negative dividend (0 / 0 is max) -- as that step's value, and the chain goes on with it; it used to end the
    # whole product there (the later operands were ignored)
    if ops[0] == "/":
        acc = divide(Fraction(1), exact[0])
        if acc is None:
            _div0()   # counted like every other zero divisor (the C path counts it; native warns)
            acc = Fraction(hi) / (Fraction(2) ** f)
        last = fmq
        if PRODUCTN_STEPWISE and len(ops) > 1:
            acc = Fraction(_quant_fraction(acc, s, w, f, fmq)) / (Fraction(2) ** f)
    for i in range(1, len(ops)):
        if ops[i] == "*":
            acc = acc * exact[i]
            last = fm
        else:
            q = divide(acc, exact[i])
            if q is None:
                _div0()
            acc = (Fraction(lo if acc < 0 else hi) / (Fraction(2) ** f)) if q is None else q
            last = fmq
        if PRODUCTN_STEPWISE and i < len(ops) - 1:
            acc = Fraction(_quant_fraction(acc, s, w, f, last)) / (Fraction(2) ** f)
    return _out(s, w, f, _quant_fraction(acc, s, w, f, last))


def _blk_bool2arith(case):
    """Boolean (Relational Operator output) into an arithmetic block (fitted to recordings):
    Sum and division: the boolean is a uint8 0/1. Multiplication: the boolean selects (b ? x: 0) and the
    'internal rule' output type is the other operand's type. Gain: output = b ? gain: 0; an inherited
    parameter type is 32 bits, best precision, signed only for a negative gain; the inherited output
    type is the parameter type."""
    p = case["params"]
    a, b = case["ins"][0], case["ins"][1]
    r = _blk_relop({"ins": [a, b], "params": {"Operator": p["relop_Operator"]}})["bool"]
    ins = list(case["ins"][2:])
    ins.insert(int(p["bool_port"]) - 1, {"bool": r})
    tp = {k: v for k, v in p.items() if k not in ("target", "bool_port", "relop_Operator", "relop_OutDataTypeStr")}
    return _arith_with_bool(p["target"], dict(case, ins=ins, params=tp))


def _blk_booldiv(case):
    """Boolean (Relational Operator output) as a Product divisor."""
    p = case["params"]
    extra = ("relop_pattern", "other_operand")
    return _blk_bool2arith(dict(case, params=dict({k: v for k, v in p.items() if k not in extra}, target="Product")))


def _arith_with_bool(tgt, case):
    """Gain / Sum / Product / DTC ('DTC') whose inputs include exactly one boolean record {"bool": r};
    rules of _blk_bool2arith."""
    tp = case["params"]
    bi = [i for i, v in enumerate(case["ins"]) if "bool" in v]
    if len(bi) != 1 and not (tgt == "Sum" and bi):
        raise ValueError("exactly one boolean input supported")
    r = int(case["ins"][bi[0]]["bool"])
    rest = [v for v in case["ins"] if "bool" not in v]
    ins = list(case["ins"])
    for i in bi:   # a Sum may take several booleans: each counts as uint8 0 / 1 (native grid SUMB_1..3)
        ins[i] = {"cls": "uint8", "num": str(int(case["ins"][i]["bool"]))}
    sub = dict(case, ins=ins, params=tp)
    if tgt == "Gain":
        g = float(tp["Gain"])
        pt = _named_type(tp.get("ParamDataTypeStr", _INHERIT_RULE))
        if pt is None:
            pt = bool_gain_param_type(g, _asic(case.get("hw")),
                                      tp.get("OutDataTypeStr", _INHERIT_RULE) == _INHERIT_RULE)
        npar = _quant_param(g, *pt)
        ot = tp.get("OutDataTypeStr", _INHERIT_RULE)
        t = pt if ot == _INHERIT_RULE else _named_type(ot)
        s_, w_, f_ = t
        return _out(s_, w_, f_, _cast(npar if r else 0, pt[2], s_, w_, f_, _blk_fm(tp)))
    if tgt == "Sum":
        return _blk_sum(sub, len(ins))
    if tgt == "Product":
        ops = str(tp["Inputs"]).strip()
        if ops == "**":
            x = _decode(rest[0])
            ot = tp["OutDataTypeStr"]
            if ot == _INHERIT_RULE:
                t = x[:3]
            elif ot == _SAME_FIRST:
                t = _decode(ins[0])[:3]
            else:
                t = _named_type(ot)
            s_, w_, f_ = t
            return _out(s_, w_, f_, _cast(x[3] if r else 0, x[2], s_, w_, f_, _blk_fm(tp)))
        return _blk_productn(sub)
    if tgt == "DTC":
        t = _named_type(tp["OutDataTypeStr"])
        if t in ("double", "single"):
            return {"cls": t, "num": _fmt_double(float(r))}
        s_, w_, f_ = t
        sub["params"] = dict(tp, OutDataTypeStr="fixdt(%d,%d,%d)" % t)
        return _blk_dtc(sub)
    raise ValueError("bool2arith target %r" % tgt)


def _dfir_coefs(p):
    return [float(x) for x in p["Coefficients"].strip().strip("[]").replace(",", " ").split()]


DFIR_STATE_CAST = False  # True would pass delayed inputs through the state type (they are not)


def _dfir_types(p, xt, coefs, words):
    """Discrete FIR (direct form) data types (fitted to recordings).
    coef  'Same word length as input': input signedness and word, the best precision every coefficient fits;
    prod  internal rule: full precision, padded to a native word if it fits one; 'Same as input';
    accum internal rule: product signedness and fraction length, word rounded up to a multiple of 32;
          'Same as product output' / 'Same as input'; state 'Same as accumulator'; output
          'Same as accumulator' / 'Same as input'."""
    ct = _named_type(p["CoefDataTypeStr"])
    if not isinstance(ct, tuple):
        # best precision that every coefficient fits (signed ranges are asymmetric, so per coefficient);
        # coefficients an unsigned type cannot represent at all do not constrain it
        s, w = xt[0], xt[1]
        # the Gain parameter's rule, negative edge included (a coefficient -1.00001 on sfix16 is
        # sfix16_En14 in Simulink -- it must fit before rounding -- not En15)
        fls = [gain_param_fl(c, s, w, not words) for c in coefs if c != 0]
        fls = [f for f in fls if f != _BEST_PREC_FL_UNREPRESENTABLE]
        ct = (s, w, min(fls) if fls else w - s)
    pt = _named_type(p["ProductDataTypeStr"])
    if not isinstance(pt, tuple):
        if p["ProductDataTypeStr"] == "Inherit: Same as input":
            pt = xt
        else:   # one-bit factor rule as Gain / Product (ufix1 input, Simulink on host and ASIC)
            pt = one_bit_product(xt, ct, words) or \
                (1 if (xt[0] or ct[0]) else 0, _native_container(xt[1] + ct[1], words), xt[2] + ct[2])
    at = _named_type(p["AccumDataTypeStr"])
    if not isinstance(at, tuple):
        a = p["AccumDataTypeStr"]
        if a == "Inherit: Same as product output":
            at = pt
        elif a == "Inherit: Same as input":
            at = xt
        elif not words:   # ASIC/FPGA (direct form): product word + ceil(log2(taps)) guard bits
            at = (pt[0], pt[1] + (len(coefs) - 1).bit_length(), pt[2])
        else:
            at = (pt[0], -(-pt[1] // 32) * 32, pt[2])
    st = _named_type(p["StateDataTypeStr"])
    if not isinstance(st, tuple):
        st = at if p["StateDataTypeStr"] == "Inherit: Same as accumulator" else xt
    ot = _named_type(p["OutDataTypeStr"])
    if not isinstance(ot, tuple):
        ot = at if p["OutDataTypeStr"] == "Inherit: Same as accumulator" else xt
    return ct, pt, at, st, ot


def _dfir_initial_states(p, xt, ntaps):
    """Initial delay-line contents as stored integers of the INPUT type (quantised
    like a parameter -- nearest, saturate; not to the state type), most recent first. A scalar fills every
    state; otherwise exactly ntaps - 1 values."""
    vals = _vec(p.get("InitialStates", "0"))
    if len(vals) == 1:
        vals = vals * max(ntaps - 1, 0)
    if len(vals) != max(ntaps - 1, 0):
        raise ValueError("Discrete FIR: InitialStates needs 1 or %d values" % (ntaps - 1))
    return [_quant_param(v, *xt) for v in vals]


# Discrete FIR transposed / symmetric / antisymmetric structures
# Fitted (355 dev modules): transposed partial sums live in the ACCUMULATOR type (the State type parameter does
# not apply to them; 103/103 explicit modules only match this way); tap-sum internal rule = input word + 1, capped
# at 32 bits; symmetric product internal rule = input word + 1 + coefficient word (native container) at the tap-sum
# fraction length; accumulator internal rule as the direct form (product word rounded up to a multiple of 32).
# recordings (input 40 bits; recordings: 33 / 40 / 48 bits): the cap applies up to 32-bit
# inputs only -- a wider input gets a tap sum one bit wider (no cap)
DFIR2 = {"tap_w": lambda w: min(w + 1, 32) if w <= 32 else w + 1, "acc_rule": lambda pt, xt: (pt[0], -(-pt[1] // 32) * 32, pt[2]),
         "t_state": "acc", "t_init": "state", "t_z_to_acc": True, "s_order": "pairs_then_centre", "s_centre_tapsum": False,
         "s_line_cast": False}


_DFIR2_STATE = {}   # (op, batch, block) -> (last step, partial sums after it)


def _dfir2_types(p, xt, coefs, words):
    """Coefficient / product / accumulator / state / output types (direct-form rules for the inherited
    ones), plus the tap-sum type of the symmetric structures."""
    ct, pt, at, st, ot = _dfir_types(p, xt, coefs, words)
    tt = _named_type(p.get("TapSumDataTypeStr", "Inherit: Same as input"))
    if not isinstance(tt, tuple):
        if p.get("TapSumDataTypeStr") == "Inherit: Same as input":
            tt = xt
        else:   # internal rule: one more integer bit than the input
            tt = (xt[0], DFIR2["tap_w"](xt[1]), xt[2])
    sym = p.get("FilterStructure") in ("Direct form symmetric", "Direct form antisymmetric")
    if sym and p["ProductDataTypeStr"] == _INHERIT_RULE:
        # symmetric structures: full precision of the tap sum times the coefficient, at the tap sum's fraction
        # length. With an inherited tap sum the word is input word + 1 + coefficient word (
        # also where the tap sum itself is capped at 32 bits); recordings: with an
        # explicit tap-sum type it is the tap sum's word + coefficient word
        tw = tt[1] if isinstance(_named_type(p.get("TapSumDataTypeStr", "Inherit: Same as input")), tuple) \
            else xt[1] + 1
        pt = (1 if (tt[0] or ct[0]) else 0, _native_container(tw + ct[1], words), tt[2] + ct[2])
        at, st, ot = _dfir_inherit_rest(p, xt, pt, at, st, ot)
    elif sym and p["AccumDataTypeStr"] == _INHERIT_RULE:
        at, st, ot = _dfir_inherit_rest(p, xt, pt, None, st, ot)
    return ct, pt, at, st, ot, tt


def _dfir_inherit_rest(p, xt, pt, at, st, ot):
    """Accumulator / state / output types that follow the product type (inherited)."""
    a = p["AccumDataTypeStr"]
    if a == "Inherit: Same as product output":
        at = pt
    elif a == _INHERIT_RULE:
        at = DFIR2["acc_rule"](pt, xt)
    if p["StateDataTypeStr"] == "Inherit: Same as accumulator":
        st = at
    if p["OutDataTypeStr"] == "Inherit: Same as accumulator":
        ot = at
    return at, st, ot


def _blk_dfir2(case):
    p = case["params"]
    struct = p["FilterStructure"]
    if struct == "Direct form":
        return _blk_dfir(case)
    h = _history(case)
    words = _hw_words(case)
    xt = h[-1][0][:3]
    coefs = _dfir_coefs(p)
    N = len(coefs)
    ct, pt, at, st, ot, tt = _dfir2_types(p, xt, coefs, words)
    fm = _blk_fm(p)
    cq = [_quant_param(c, *ct) for c in coefs]

    def prod_acc(n, f, c):
        return _cast(_cast(n * c, f + ct[2], pt[0], pt[1], pt[2], fm), pt[2], at[0], at[1], at[2], fm)

    def add(a, b):
        return _overflow(a + b, at[0], at[1], fm["om"])
    if struct == "Direct form transposed":
        if DFIR2["t_state"] == "acc":
            st = at
        vals = _vec(p.get("InitialStates", "0"))
        if len(vals) == 1:
            vals = vals * max(N - 1, 0)
        if len(vals) != max(N - 1, 0):
            raise ValueError("Discrete FIR: InitialStates needs 1 or %d values" % (N - 1))
        if DFIR2["t_init"] == "state":
            z = [_quant_param(v, *st) for v in vals]
        else:
            z = [_cast(_quant_param(v, *xt), xt[2], st[0], st[1], st[2], fm) for v in vals]
        y = None
        key = (case["op"], case["batch"], case["block"])
        k0 = case["step"]
        first = 0
        memo = _DFIR2_STATE.get(key)
        if k0 > 0 and memo is not None and memo[0] == k0 - 1:   # carry the partial sums from the previous step
            z, first = memo[1], k0
        for step in range(first, k0 + 1):
            _, _, fx, nx = h[step][0]
            a = [prod_acc(nx, fx, c) for c in cq] if N > 1 else []   # (one coefficient: its product is formed below, once)
            zt = [_cast(v, st[2], at[0], at[1], at[2], fm) for v in z]
            if N > 1:
                y = _cast(add(a[0], zt[0]), at[2], ot[0], ot[1], ot[2], fm)
            else:   # one coefficient -- the product goes to the output without the accumulator type
                y = _cast(_cast(nx * cq[0], fx + ct[2], pt[0], pt[1], pt[2], fm), pt[2], ot[0], ot[1], ot[2], fm)
            nz = []
            for k in range(1, N):
                v = add(a[k], zt[k]) if k < N - 1 else a[k]
                nz.append(_cast(v, at[2], st[0], st[1], st[2], fm))
            z = nz
        _DFIR2_STATE[key] = (k0, z)
        return _out(ot[0], ot[1], ot[2], y)
    # symmetric / antisymmetric: delay line of inputs, tap sums of mirrored taps, one product per pair
    sign = 1 if struct == "Direct form symmetric" else -1
    init = _dfir_initial_states(p, xt, N)
    k0 = case["step"]

    def tap(k):
        if k0 - k >= 0:
            sx, wx, fx, nx = h[k0 - k][0]
        else:
            nx, fx = init[k - k0 - 1], xt[2]
        if k > 0 and DFIR2["s_line_cast"]:
            nx, fx = _cast(nx, fx, st[0], st[1], st[2], fm), st[2]
        return nx, fx
    terms = []
    for k in range(N // 2):
        (n1, f1), (n2, f2) = tap(k), tap(N - 1 - k)
        v1 = _cast(n1, f1, tt[0], tt[1], tt[2], fm)
        v2 = _cast(n2, f2, tt[0], tt[1], tt[2], fm)
        ts = _overflow(v1 + sign * v2, tt[0], tt[1], fm["om"])
        terms.append(prod_acc(ts, tt[2], cq[k]))
    if N % 2:
        nm, fmid = tap(N // 2)
        if DFIR2["s_centre_tapsum"]:
            nm, fmid = _cast(nm, fmid, tt[0], tt[1], tt[2], fm), tt[2]
        centre = prod_acc(nm, fmid, cq[N // 2])
        terms = [centre] + terms if DFIR2["s_order"] == "centre_first" else terms + [centre]
    acc = terms[0]
    for v in terms[1:]:
        acc = add(acc, v)
    return _out(ot[0], ot[1], ot[2], _cast(acc, at[2], ot[0], ot[1], ot[2], fm))


def _blk_dfir(case):
    p = case["params"]
    h = _history(case)
    words = _hw_words(case)
    x0 = h[-1][0]
    xt = x0[:3]
    coefs = _dfir_coefs(p)
    ct, pt, at, st, ot = _dfir_types(p, xt, coefs, words)
    fm = _blk_fm(p)
    cq = [_quant_param(c, *ct) for c in coefs]
    init = _dfir_initial_states(p, xt, len(cq))
    k0 = case["step"]
    acc = None
    for k, c in enumerate(cq):
        if k0 - k >= 0:
            sx, wx, fx, nx = h[k0 - k][0]
            if k > 0 and DFIR_STATE_CAST:
                nx = _cast(nx, fx, st[0], st[1], st[2], fm)
                fx = st[2]
        else:
            nx, fx = init[k - k0 - 1], xt[2]
        prod = _cast(nx * c, fx + ct[2], pt[0], pt[1], pt[2], fm)
        if len(cq) == 1:
            # with one coefficient Simulink casts the product straight
            # to the output -- the accumulator type is not applied
            return _out(ot[0], ot[1], ot[2], _cast(prod, pt[2], ot[0], ot[1], ot[2], fm))
        v = _cast(prod, pt[2], at[0], at[1], at[2], fm)
        acc = v if acc is None else _overflow(acc + v, at[0], at[1], fm["om"])
    return _out(ot[0], ot[1], ot[2], _cast(acc, at[2], ot[0], ot[1], ot[2], fm))


# ---------------------------------------------------------------- recorded configurations 
def _blk_counter(case):
    """Counter Limited: 0..uplimit then back to 0, smallest unsigned integer holding uplimit;
    Counter Free-Running: modulo 2^NumBits in ufix(NumBits)."""
    p = case["params"]
    k = case["step"]
    if "Limited" in p["library_block"]:
        up = int(p["uplimit"])
        # uplimit 2^32 .. 2^53 gives uint64 (both hardware); above 2^53 (not exactly a
        # double) is not recorded (was a StopIteration)
        if not 0 <= up <= (1 << 53):
            raise ValueError("Counter Limited: upper limit outside 0 .. 2^53 is not supported (not recorded)")
        w = next(x for x in (8, 16, 32, 64) if up < (1 << x))
        return _out(0, w, 0, k % (up + 1))
    n = int(p["NumBits"])
    return _out(0, n, 0, k % (1 << n))


def _blk_detect(case):
    """Detect Change / Increase / Decrease: u[k] against u[k-1]; at k = 0 against the initial value
    quantised to the input type (nearest, saturate). Output boolean or uint8 0/1."""
    p = case["params"]
    h = _history(case)
    s, w, f, n = h[-1][0]
    k = case["step"]
    prev = h[k - 1][0][3] if k > 0 else _quant_param(float(p["vinit"]), s, w, f)
    if "Increase" in p["library_block"]:
        r = n > prev
    elif "Decrease" in p["library_block"]:
        r = n < prev
    else:
        r = n != prev
    return _bool_or_named(p.get("OutDataTypeStr", "boolean"), r)


def _blk_signround(case):
    """Sign: -1/0/+1 as a signed integer of the input word length (fl 0; built-in integer inputs keep their
    class), saturating to the type. Rounding Function (R2026b accepts double/single and integers only):
    floor / ceil / fix / round (half away from zero) on the value, same class as the input."""
    import math
    p = case["params"]
    v = case["ins"][0]
    if p["BlockType"] == "Rounding":
        op = p["Operator"]
        if "cls" in v and v["cls"] in ("double", "single"):
            x = float(v["num"])
            r = {"floor": math.floor, "ceil": math.ceil, "fix": math.trunc,
                 "round": lambda t: math.copysign(math.floor(abs(t) + 0.5), t)}[op](x)
            r = float(r)
            if r == 0:
                r = math.copysign(0.0, x)  # MATLAB keeps the sign of zero (round(-0.11) -> -0)
            return {"cls": v["cls"], "num": _fmt_double(r)}
        s, w, f, n = _decode(v)
        return _out(s, w, f, n)  # integers are already integral
    if "cls" in v and v["cls"] in ("double", "single"):
        x = float(v["num"])
        return {"cls": v["cls"], "num": _fmt_double(float((x > 0) - (x < 0)))}
    s, w, f, n = _decode(v)
    sgn = (n > 0) - (n < 0)
    if "cls" in v and v["cls"].startswith("u"):
        return _out(0, w, 0, sgn)
    lo, hi = -(1 << (w - 1)), (1 << (w - 1)) - 1
    return _out(1, w, 0, max(lo, min(hi, sgn)))


class ParamUnrecorded(ValueError):
    """A parameter written in a valid MATLAB form whose effect here is not recorded (refused, UNSUPPORTED)."""


_INT_CLASSES = {"int8": (1, 8), "uint8": (0, 8), "int16": (1, 16), "uint16": (0, 16), "int32": (1, 32),
                "uint32": (0, 32), "int64": (1, 64), "uint64": (0, 64)}


def matlab_int_expr(text):
    """a numeric parameter in the MATLAB forms real models use -- decimal / 0x.. / 0b.. literals, + - *
    / ^ and parentheses, true / false, int8(..) .. uint64(..) casts (round half away, saturate), intmax / intmin('cls'),
    bitshift(a, k), bitcmp(x) of an integer class, pow2(k), hex2dec / bin2dec('..'), a trailing ';'. Returns
    (exact Fraction value, integer class name or None for double); None when the text is not of this form. Arithmetic
    with an integer-class operand rounds and saturates into that class, as MATLAB does; two different classes: None."""
    import re
    # the native expression lane, MATLAB eval semantics: trailing
    # white space (VT / FF included: '3\x0b' is 3) ends the statement harmlessly; a line break before or inside the
    # value outside brackets is a MATLAB error ('\n8', '-\n8': m_unexpected_sep; '2\n+1': m_missing_variable)
    text = str(text).rstrip(" \t\r\n\x0b\x0c")
    depth = 0
    for ch in text:
        if ch in "[(":
            depth += 1
        elif ch in "])":
            depth = max(depth - 1, 0)
        elif ch in "\r\n" and depth == 0:
            return None
    if any(ord(ch) > 126 or (ord(ch) < 32 and ch not in "\t\n\r") for ch in str(text)):
        return None   # non-ASCII / control whitespace is a MATLAB error (InvalidWhitespace)
    t = text.strip()
    while t.endswith(";"):
        t = t[:-1].strip()
    # ASCII digits only (other scripts' digits are not MATLAB numbers)
    tok_re = re.compile(r"\s*(?:(0[xX][0-9A-Fa-f]+|0[bB][01]+)|((?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?)|"
                        r"([A-Za-z_][A-Za-z0-9_]*)|('[^']*')|(\S))", re.A)
    toks, pos = [], 0
    while pos < len(t):
        m = tok_re.match(t, pos)
        if not m or m.end() == pos:
            return None
        pos = m.end()
        if m.group(1):
            digits = m.group(1)[2:]
            v = int(digits, 16 if m.group(1)[1] in "xX" else 2)
            # recordings (silent wrong): MATLAB gives a hex / binary literal the class of its digit count, leading
            # zeros included (0x00FF is uint16: 0x00FF+1-253 = 3; by value it was uint8 and saturated)
            bits = 4 * len(digits) if m.group(1)[1] in "xX" else len(digits)
            cls = next((c for c in ("uint8", "uint16", "uint32", "uint64") if bits <= _INT_CLASSES[c][1]), None)
            if cls == "uint64" and v >= 1 << 53:
                return None   # 64-bit values at or beyond 2^53: not modelled (as in cast)
            if cls is None:
                return None
            toks.append(("n", (Fraction(v), cls)))
        elif m.group(2):
            fv = float(m.group(2))
            if fv != fv or fv in (float("inf"), float("-inf")):
                return None   # '1e400' (inf in double) crashed here with INTERNAL
            toks.append(("n", (Fraction(fv), None)))
        elif m.group(3):
            toks.append(("id", m.group(3)))
        elif m.group(4):
            toks.append(("s", m.group(4)[1:-1]))
        elif m.group(5):
            toks.append(("op", m.group(5)))
    i = [0]

    def peek():
        return toks[i[0]] if i[0] < len(toks) else (None, None)

    def take(kind=None, val=None):
        k, v = peek()
        if (kind and k != kind) or (val is not None and v != val):
            raise ValueError
        i[0] += 1
        return v

    def cast(v, cls):
        if cls is None:
            return v
        sg, w = _INT_CLASSES[cls]
        if w == 64 and abs(v) >= 1 << 53:
            # recordings (int64(9007199254740993)*3): beyond 2^53 MATLAB's 64-bit integer literals and arithmetic do
            # not follow the double path; not modelled -- refused
            raise ValueError
        r = _round_quot(v.numerator, v.denominator, "Round")
        lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if sg else (0, (1 << w) - 1)
        return Fraction(max(lo, min(hi, r)))
    steps, last_bit = [], []

    def combine(a, b, fn, op=None):
        steps.append(op)
        (va, ca), (vb, cb) = a, b
        if "logical" in (ca, cb) and ({ca, cb} - {"logical", None}):
            # MATLAB rejects a logical combined with an integer class (true*int16(3))
            raise ValueError
        ca, cb = (None if ca == "logical" else ca), (None if cb == "logical" else cb)
        if ca and cb and ca != cb:
            raise ValueError
        c = ca or cb
        r = fn(va, vb)
        nonint = va.denominator != 1 or vb.denominator != 1
        if c is not None and nonint and (op in ("+", "-") or _INT_CLASSES[c][1] == 64):
            # recordings (silent wrong) / D2 / D5: + and - of an integer class with a non-integer double are not
            # double-then-round in MATLAB / Simulink (uint8(3)+(1.4-0.9) is 3, not 4: the sum is not rounded to a
            # double first), and 64-bit classes follow other rounding rules (int64(3)-(0.7-0.2) is 4; double ^ int64) -- refused
            raise ValueError
        if c is not None and INT_DOUBLE_ROUND and _INT_CLASSES[c][1] <= 32 and \
                (va.denominator != 1 or vb.denominator != 1 or r.denominator != 1):
            # MATLAB: integer-class arithmetic is computed in double, then rounded (half away) and saturated
            try:
                rd = fn(Fraction(float(va)), Fraction(float(vb)))
                rd = Fraction(float(rd))
            except (OverflowError, ZeroDivisionError):
                raise ValueError
            if cast(rd, c) != cast(r, c):   # the last bit of the double decides the rounding
                if op != "*":
                    raise ValueError
                last_bit.append(len(steps))
            return cast(rd, c), c
        if c is not None and INT_DOUBLE_ROUND and _INT_CLASSES[c][1] == 64 and va.denominator == 1 or \
                c is not None and INT_DOUBLE_ROUND and _INT_CLASSES[c][1] == 64 and vb.denominator == 1:
            # 64-bit classes: MATLAB keeps the double operand's exact value (int64(5)*0.3 = 1: 5 x 0.2999... rounds
            # to 1), so the exact rational is right; rounded half away and saturated
            return cast(r, c), c
        if c is not None and (va.denominator != 1 or vb.denominator != 1 or r.denominator != 1):
            # recordings (silent wrong): MATLAB computes integer-class arithmetic in double and rounds that
            # (0.3*int8(5) = 2; the exact rational gave 1) -- an integer class with a non-integer operand or result
            # is not modelled (refused), only exact integer arithmetic is
            raise ValueError
        if c is None and not _dyadic(r):
            # in double, 1/49*49 is 0.99999999999999989 (Simulink stops), not the exact rational 1;
            # an intermediate not exact in binary is left to the double evaluator (engine/fxnum.py)
            raise ValueError
        return cast(r, c), c

    def expr():
        v = term()
        while peek() in (("op", "+"), ("op", "-")):
            op = take()
            w_ = term()
            v = combine(v, w_, (lambda x, y: x + y) if op == "+" else (lambda x, y: x - y), op)
        return v

    def term():
        v = unary()
        while peek() in (("op", "*"), ("op", "/")):
            op = take()
            w_ = unary()
            if op == "/" and w_[0] == 0:
                raise ValueError
            v = combine(v, w_, (lambda x, y: x * y) if op == "*" else (lambda x, y: x / y), op)
        return v

    def unary():
        if peek() in (("op", "-"), ("op", "+")):
            op = take()
            v, c = unary()
            if c == "logical":   # a sign on a logical gives a double (+true, -true)
                c = None
            return (cast(-v, c), c) if op == "-" else (v, c)
        return power()

    def power():
        # recordings (silent wrongs): MATLAB's power chain, as recorded in recordings
        # (29,052 / 29,055 chains): unsigned exponents fold left (2^1^3 = 8); a signed exponent takes the rest of the
        # chain up to -- not including -- its final exponent, and inside that span a signed exponent takes the rest
        # of the span (2^-1^-1^3 = (2^-(1^-1))^3 = 0.125). Two signs on one exponent are not modelled (refused)
        v = atom()
        items = []
        while peek() == ("op", "^"):
            take()
            neg, nsign = False, 0
            while peek() in (("op", "-"), ("op", "+")):
                neg ^= take() == "-"
                nsign += 1
            if nsign > 1:
                raise ValueError
            items.append((nsign == 1, neg, atom()))

        def pw(x, e):
            if e[0].denominator != 1 or abs(e[0]) > 64:
                raise ValueError
            if (x[1] not in (None, "logical") or e[1] not in (None, "logical")) and e[0] < 0:
                # a negative power with an integer class on either side is a MATLAB error
                raise ValueError
            if 64 in (_INT_CLASSES.get(x[1], (0, 0))[1], _INT_CLASSES.get(e[1], (0, 0))[1]) and x[0].denominator != 1:
                raise ValueError   # double ^ int64 / uint64 -- MATLAB rounds the double power; refused
            return combine(x, e, lambda a_, b_: a_ ** int(b_), "^")

        def signed(e, neg):
            return (cast(-e[0], e[1]), e[1]) if neg else e

        def fold(x, its, end):
            i_ = 0
            while i_ < len(its):
                sg, neg, a = its[i_]
                if not sg or i_ >= end:
                    x = pw(x, signed(a, neg))
                    i_ += 1
                    continue
                operand = fold(a, its[i_ + 1:end], end - i_ - 1) if end > i_ + 1 else a
                x = pw(x, signed(operand, neg))
                i_ = end
            return x
        return fold(v, items, len(items) - 1)

    def atom():
        k, v = peek()
        if k == "n":
            take()
            return v
        if k == "op" and v == "(":
            take()
            r = expr()
            take("op", ")")
            return r
        if k == "id":
            take()
            if v in ("true", "false"):
                return Fraction(int(v == "true")), "logical"
            take("op", "(")
            if v in ("intmax", "intmin"):
                cls = take("s")
                take("op", ")")
                sg, w = _INT_CLASSES[cls]
                val = ((1 << (w - 1)) - 1 if sg else (1 << w) - 1) if v == "intmax" else (-(1 << (w - 1)) if sg else 0)
                return Fraction(val), cls
            if v in ("hex2dec", "bin2dec"):
                txt = take("s")
                take("op", ")")
                # recordings (silent wrong): the result is a double -- exact only below 2^53 (hex2dec of
                # '20000000000001' rounds to 2^53) -- and characters outside the digit set are an error
                if not re.match(r"^[0-9A-Fa-f]{1,16}$" if v == "hex2dec" else r"^[01]{1,64}$", txt):
                    raise ValueError   # (more than 16 / 64 digits is MATLAB's TooManyDigits)
                val = int(txt, 16 if v == "hex2dec" else 2)
                if val >= 1 << 53:
                    raise ValueError
                return Fraction(val), None
            args = [expr()]
            while peek() == ("op", ","):
                take()
                args.append(expr())
            take("op", ")")
            if v in _INT_CLASSES and len(args) == 1:
                return cast(args[0][0], v), v
            if v == "pow2" and args[0][1] not in (None, "logical"):
                raise ValueError   # pow2 of an integer class is a MATLAB error (mustBeFloat)
            if v == "bitshift" and args[0][1] in (None, "logical") and args[0][0] < 0:
                raise ValueError   # bitshift of a negative double is a MATLAB error
            if v in ("pow2", "bitshift") and any(x[1] == "logical" for x in args):
                raise ValueError   # a logical in bitshift / pow2 is a MATLAB error
            if v == "pow2" and len(args) == 1:
                k_ = args[0][0]
                if k_.denominator != 1 or not -1074 <= k_ <= 1023:
                    raise ValueError   # pow2 beyond the double range (Inf / 0 in MATLAB)
                return Fraction(2) ** int(k_), args[0][1]
            if v == "bitshift" and len(args) == 2 and args[1][0].denominator == 1 and args[0][0].denominator == 1:
                a_, c_ = args[0]
                if abs(args[1][0]) > 64:
                    raise ValueError   # the shift was built before any range check (GBs of memory)
                k_ = int(args[1][0])
                if c_ is None and not 0 <= a_ < 1 << 53:
                    raise ValueError   # bitshift of a double outside [0, 2^53) -- MATLAB errors past 2^64
                r_ = int(a_) << k_ if k_ >= 0 else int(a_) >> -k_
                if c_ in (None, "logical") and abs(r_) >= 1 << 53:
                    # recordings (silent wrong): MATLAB's bitshift of a double drops bits past 64 and loses
                    # exactness past 2^53 (bitshift(1,64) = 0); not modelled -- refused
                    raise ValueError
                if c_ not in (None, "logical"):
                    sg, w = _INT_CLASSES[c_]
                    r_ &= (1 << w) - 1   # MATLAB drops the bits shifted out of the class
                    if sg and r_ >> (w - 1):
                        r_ -= 1 << w
                return Fraction(r_), c_
            if v == "bitcmp" and len(args) == 1 and args[0][1] and not _INT_CLASSES[args[0][1]][0]:
                w = _INT_CLASSES[args[0][1]][1]
                r_ = ~int(args[0][0]) & ((1 << w) - 1)
                if w == 64 and r_ >= 1 << 53:
                    raise ValueError   # 64-bit values at or beyond 2^53: not modelled (as in cast)
                return Fraction(r_), args[0][1]
        raise ValueError
    try:
        r = expr()
        if i[0] != len(toks) or r[0] is None:
            return None
        if last_bit and last_bit != [len(steps)]:
            return None   # (a product at the end is the double's, recorded; before another step it is not)
        return r
    except (ValueError, KeyError, TypeError, ZeroDivisionError, OverflowError):
        return None


INT_DOUBLE_ROUND = True   # MATLAB computes in double for <= 32-bit classes (exact for 64-bit), 7,577 equal, 0 differ


def _dyadic(x):
    """x (a Fraction) is exactly a double (MATLAB rounds every double operation; 3*0.1 is not 3/10's double)."""
    try:
        return Fraction(float(x)) == x
    except OverflowError:
        return False


def bitmask_stored(p, s, w, f):
    """The Bitwise Operator mask as a stored-integer pattern of the input word (both mask modes)."""
    mv = _mask_value(p["BitMask"])
    typed = None
    if not isinstance(mv, Fraction):
        mv, typed = mv
    # recordings (120 designs): an integer-class mask acts by its value exactly as a plain
    # number does -- real-world scaling, rounding down, then modulo 2^wl (30 / 30 out-of-range and real-world ones)
    if p.get("BitMaskRealWorld", "").startswith("Real"):
        mv = mv * (Fraction(2) ** f)
    n = _round_quot(mv.numerator, mv.denominator, "Floor")
    return n & ((1 << w) - 1)


def _mask_value(text):
    """Bitwise Operator mask: decimal, hex2dec('..') or bin2dec('..') -> exact number."""
    import re
    t = text.strip()
    m = re.match(r"^bin2dec\('([01]+)'\)$", t)
    if m:
        v = Fraction(int(m.group(1), 2))
    else:
        mh = re.match(r"^hex2dec\('([0-9A-Fa-f]+)'\)$", t)
        if mh:
            v = Fraction(int(mh.group(1), 16))
        elif re.fullmatch(r"[-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?", t, re.A):
            v = Fraction(float(t))   # a plain decimal literal only ("1_0" was read as 10)
        else:
            r = matlab_int_expr(t)   # 0xFF, 0b1010, 2^4-1, uint8(200), intmax('uint16') ...
            if r is None:
                raise ValueError("Bitwise Operator BitMask %r: not a numeric MATLAB expression the engine evaluates "
                                 "(literals, + - * / ^, int casts, intmax / intmin, bitshift, bitcmp, pow2, hex2dec, "
                                 "bin2dec)" % (text,))
            if abs(r[0]) >= 2 ** 52:
                raise ValueError("Bitwise Operator BitMask %s: magnitude 2^52 or more cannot be set in Simulink" % t)
            return r
    if abs(v) >= 2 ** 52:
        # Simulink cannot set a mask of magnitude 2^52 or more
        # (mask initialisation fails); the engine answered modulo 2^wl
        raise ValueError("Bitwise Operator BitMask %s: magnitude 2^52 or more cannot be set in Simulink" % t)
    return v


def _blk_cmpzero(case):
    """Compare To Zero (30 designs): the input's value against 0 -- a boolean as 0 / 1 --
    output boolean or uint8."""
    p = case["params"]
    v = case["ins"][0]
    n = int(v["bool"]) if "bool" in v else _decode(v)[3]
    return _bool_or_named(p.get("OutDataTypeStr", "boolean"), _RELOPS[p["relop"]](n, 0))


def recorded_rsqrt_iterations(p, input_type, hw):
    """The exhaustive root-word recording covers these two fixed-point Newton settings (the supported ones)."""
    algorithms = {str(p[k]).strip() for k in ("AlgorithmType","SqrtAlgorithmType","RsqrtAlgorithmType") if k in p}
    steps = str(p.get("Iterations", "")).strip()
    if (p.get("Operator") == "rSqrt" and algorithms == {"Newton-Raphson"} and steps in ("3","4")
            and input_type == (0,16,12) and _named_type(p.get("OutDataTypeStr","")) == input_type
            and (hw or {}).get("ProdHWDeviceType","Intel->x86-64 (Windows64)") == "Intel->x86-64 (Windows64)"
            and p.get("IntermediateResultsDataTypeStr", _INHERIT_RULE) == _INHERIT_RULE
            and p.get("RndMeth","Floor") == "Floor" and p.get("SaturateOnIntegerOverflow","on") == "on"
            and p.get("OutputSignalType","auto") == "auto"):
        return int(steps)
    return None


def _blk_sqrt(case):
    """Sqrt, Operator sqrt, AlgorithmType Exact, explicit output type: the exact square root of
    the input's real value in the output's units, rounded by the block's RndMeth (Floor / Zero / Ceiling / Nearest,
    half up) and saturated into the output type; Nearest with an input finer than twice the output fraction rounds
    the input first (_sqrt_nearest_fine). A negative input stops the run at that step, as Simulink's
    simulation stops (fxpSqrt_negativeinputnotsupported: every one of the 13 recorded designs with a negative input,
    recordings)."""
    p = case["params"]
    s, w, f, n = _decode(case["ins"][0])
    os_, ow, of = _named_type(p["OutDataTypeStr"])
    if p.get("Operator") == "rSqrt":
        steps = recorded_rsqrt_iterations(p, (s,w,f), case.get("hw"))
        if steps is None:
            if "_RsqrtW" in p:
                return _blk_rsqrt_nr(case)
            raise LutUnrecorded("No verified Newton reciprocal-root rule for these settings.")
        # For three iterations the native word lies strictly below an exact lattice
        # boundary. Four iterations attain it. Both results saturate at the top word.
        numerator = (1 << (2 * of + f)) - int(steps == 3)
        word = min((1 << ow) - 1, math.isqrt(numerator // n)) if n else (1 << ow) - 1
        return _out(os_, ow, of, word)
    if n < 0:
        raise SimDiagnostic("Sqrt of a negative input (%g): Simulink stops the simulation here "
                            "(fxpSqrt_negativeinputnotsupported)" % (n / 2.0 ** f))
    sh = 2 * of - f   # y = sqrt(n * 2^-f) * 2^of = sqrt(n * 2^(2 of - f))
    rm = p.get("RndMeth", "Floor")
    if rm in ("Convergent", "Round") and sh < 0:
        raise LutUnrecorded("Sqrt with RndMeth %s and an input finer than twice the output fraction is not "
                            "recorded" % rm)
    if sh >= 0:
        top = (1 << (ow - os_)) - 1
        b = sh
        if not _asic(case.get("hw")) and str(p.get("IntermediateResultsDataTypeStr", _INHERIT_RULE)).strip() \
                == _INHERIT_RULE:
            cont = sqrt_operand_bits(w, ow)
            if cont != 32 and w + sh > 64:
                raise LutUnrecorded("Sqrt whose input alignment overflows a 64-bit operand is not recorded")
            b = sh if cont is None else max(0, min(sh, cont - w))
        k = _sqrt_aligned(n << b, sh - b, rm, top)
    else:
        # input finer than twice the output fraction: y = sqrt(n / 2^m); floor(sqrt(x)) = isqrt(floor(x)) for x >= 0
        # (recordings: Floor / Zero / Ceiling are the correctly rounded root)
        m = -sh
        if rm == "Nearest":
            k = _sqrt_nearest_fine(n, m, _asic(case.get("hw")))
        else:
            k = math.isqrt(n >> m)
            if rm == "Ceiling" and (k * k) << m != n:
                k += 1
    # the result saturates to the output type whatever SaturateOnIntegerOverflow says (recordings
    # with it off: 255 / 65535 where the root exceeds the type)
    return _out(os_, ow, of, _overflow(k, os_, ow, "Saturate"))


# Sqrt rSqrt / Newton-Raphson start-value constants per intermediate word length W (recordings with Iterations 0
# and 1): the start value is the quadratic y0(m) = a + m (b + c m) on the normalised input m in [1, 4), with c in
# units 2^-(W+3) and b in 2^-(W-1); a is in the intermediate's units 2^-(W-3) and depends on the rounding method
# (the constant is quantised with RndMeth). Only the recorded (W, RndMeth) pairs are listed; engine/fxgraph_lib.py
# gates the rest.
RSQRT_NR_C = {8: 102, 12: 1631, 16: 26103}
RSQRT_NR_B = {8: -51, 12: -814, 16: -13036}
RSQRT_NR_A = {(8, "Floor"): 42, (8, "Nearest"): 42, (12, "Floor"): 672, (12, "Zero"): 672,
              (16, "Floor"): 10754, (16, "Zero"): 10754, (16, "Nearest"): 10755, (16, "Ceiling"): 10755}


def rsqrt_nr_steps(n, f, wi, W, iters, rm):
    """Sqrt rSqrt with AlgorithmType Newton-Raphson on a positive stored integer n (input fraction f, word wi) with an
    intermediate word length W: returns (y, e) with 1/sqrt(x) = y * 2^-(W-3) * 2^-e. The input is normalised
    exactly, x = m * 4^e with m = M * 2^-(wi-2) in [1, 4); the start value y0 = a + rnd(m * (b + rnd(c * m))) in
    units 2^-(W-3) (Q); each iteration y <- y (3 - m y^2) / 2 as t1 = rnd_{Q-2}(m y), t2 = rnd_{Q-1}(t1 y),
    d = floor_{Q-2}(3 - t2) (always Floor), y = rnd_Q(y d / 2); rnd is the block's RndMeth. Follows the block's
    iteration step by step (every step reproduced on the recorded designs)."""
    k = wi - n.bit_length()           # the top bit at wi - 1 (or wi - 2 by the parity of the exponent)
    if (wi - 2 - k - f) % 2:
        k -= 1
    M = n << k if k >= 0 else n >> (-k)
    if k < 0 and (M << (-k)) != n:
        raise LutUnrecorded("Sqrt rSqrt Newton-Raphson: the normalised input loses a bit (not recorded)")
    e = (wi - 2 - k - f) // 2
    FM, Q = wi - 2, W - 3
    t = RSQRT_NR_B[W] + _round_div(RSQRT_NR_C[W] * M, 4 + FM, rm)
    y = RSQRT_NR_A[(W, rm)] + _round_div(t * M, 2 + FM, rm)
    for _ in range(iters):
        t1 = _round_div(M * y, FM + 2, rm)
        t2 = _round_div(t1 * y, Q - 1, rm)
        d = ((3 << (Q - 1)) - t2) >> 1
        y = _round_div(y * d, Q - 1, rm)
    return y, e


def _blk_rsqrt_nr(case):
    """Sqrt, Operator rSqrt, AlgorithmType Newton-Raphson (gated in engine/fxgraph_lib.py _rsqrt_nr_gate to the
    recorded span): rsqrt_nr_steps, then y * 2^-e into the output type with RndMeth and the block's overflow mode.
    x = 0 gives the output's maximum (SaturateOnIntegerOverflow on) or 0 (off, unsigned output); a negative input is
    not recorded and stops the run with a refusal."""
    p = case["params"]
    s, w, f, n = _decode(case["ins"][0])
    os_, ow, of = _named_type(p["OutDataTypeStr"])
    sat = str(p.get("SaturateOnIntegerOverflow", "on")) == "on"
    rm = p.get("RndMeth", "Floor")
    if n < 0:
        raise LutUnrecorded("Sqrt rSqrt Newton-Raphson of a negative input (%g) is not recorded" % (n / 2.0 ** f))
    if n == 0:
        if not sat and os_:
            raise LutUnrecorded("Sqrt rSqrt Newton-Raphson of 0 into a signed output with saturation off is not recorded")
        return _out(os_, ow, of, ((1 << (ow - os_)) - 1) if sat else 0)
    W = int(p["_RsqrtW"])
    y, e = rsqrt_nr_steps(n, f, w, W, int(str(p.get("Iterations", "3")).strip()), rm)
    k = _shift_round(y, W - 3 + e, of, rm)
    return _out(os_, ow, of, _overflow(k, os_, ow, "Saturate" if sat else "Wrap"))


def sqrt_operand_bits(w, ow):
    """Sqrt on Intel x86-64 with the internal-rule intermediate: the integer (32 or 64 bits; narrower operands are
    promoted to 32) that holds the wider of the input word and the squared output word; None above 64 bits.
    Recordings: sfix16_En8 -> ufix8_En6 (Ceiling) is the exactly rounded root, so 16-bit operands align in 32 bits."""
    return next((c for c in (32, 64) if max(w, 2 * ow) <= c), None)


def _sqrt_aligned(X, a, rm, top):
    """Root of the input X (stored integer already shifted left by what fits in the operand integer) when the squared
    output grid is still a bits finer than X (recordings, Intel x86-64, internal-rule intermediate, every recorded
    step): a candidate root y is squared and that square is brought to X's grid with the block's rounding (Floor and
    Zero floor, Ceiling ceil, Nearest and Round half up, Convergent half to even), Q(y). The root is the largest y
    with Q(y) <= X; when Q(y) != X, Ceiling takes y + 1 and Nearest / Round / Convergent take y + 1 only
    when Q(y + 1) is strictly closer to X than Q(y); a zero input gives 0. With a = 0 this is the exactly rounded
    root. A root above top is returned as it is (at most top + 1 when a > 0): the caller saturates it into the output
    type, so the run's diagnostics count that saturation."""
    if a == 0:
        k = math.isqrt(X)
        q = k * k
        if q != X and (rm == "Ceiling" or (rm in ("Nearest", "Round", "Convergent") and X >= q + k + 1)):
            k += 1
        return k
    if X == 0:
        return 0                                    # recordings: 0 for a zero input with every rounding
    half = 1 << (a - 1)
    if rm in ("Floor", "Zero", "Simplest"):
        k = math.isqrt(((X + 1) << a) - 1)          # floor(y^2 / 2^a) <= X
    elif rm == "Ceiling":
        k = math.isqrt(X << a)                      # ceil(y^2 / 2^a) <= X
    elif rm == "Convergent":
        lim = (2 * X + 1) * half                    # y^2 / 2^a = X + 1/2 rounds to X only for X even
        k = math.isqrt(lim if X % 2 == 0 else lim - 1)
    else:
        k = math.isqrt((2 * X + 1) * half - 1)      # half up: y^2 / 2^a < X + 1/2
    if k > top:
        return top + 1

    def Q(y):
        v, r = divmod(y * y, 1 << a)
        if r == 0 or rm in ("Floor", "Zero", "Simplest"):
            return v
        if rm == "Ceiling":
            return v + 1
        if r > half or (r == half and (rm != "Convergent" or v % 2 == 1)):
            return v + 1
        return v
    q = Q(k)
    if q == X or rm in ("Floor", "Zero", "Simplest"):
        return k
    if rm == "Ceiling":
        return k + 1
    return k + 1 if Q(k + 1) - X < X - q else k


def _sqrt_nearest_fine(n, m, asic):
    """Sqrt, RndMeth Nearest, an input with m more fraction bits than twice the output's (every recorded step): the
    input is first rounded to the nearest multiple of 2^-(2 x output fraction), then the integer root of that is
    rounded to nearest (an integer root is never half way). A prequantised value exactly half way goes up on the host
    (Intel x86-64) and down on ASIC / FPGA. 'Down' and 'to even' give the same root always (the root of q and q + 1
    differ only for q = k^2 + k, which is even), so the ASIC rule is determined."""
    q, r = divmod(n, 1 << m)
    if r > (1 << (m - 1)) or (r == (1 << (m - 1)) and not asic):
        q += 1
    k = math.isqrt(q)
    return k + 1 if q >= k * k + k + 1 else k


def _nl_param(p, k, s, w, f):
    """A Dead Zone / Rate Limiter / Wrap To Zero parameter in the input type: nearest, saturated
    (0.5 in ufix12 is 1, -0.25 in ufix12 is 0, both with a precision-loss warning; an
    overflow beyond one LSB is refused by the engine's parameter check first)."""
    return _quant_param(Fraction(_const_value(p[k])), s, w, f)


def _blk_deadzone(case):
    """Dead Zone: output type = input type; the
    Start / End of the dead zone quantised to it (nearest, ties up, saturated within one LSB); 0 where
    Start <= u <= End, u - End above, u - Start below, the exact difference then saturated
    (SaturateOnIntegerOverflow on) or wrapped (off) into the input type. A Start above 0 or an End below 0 makes the
    difference leave the type in both overflow modes; a Start above the End is not recorded."""
    p = case["params"]
    s, w, f, n = _decode(case["ins"][0])
    lo, up = _nl_param(p, "LowerValue", s, w, f), _nl_param(p, "UpperValue", s, w, f)
    if lo > up:   # the engine refuses it at compile time (fxgraph_lib _check_validated)
        raise ParamUnrecorded("Dead Zone LowerValue above UpperValue in the input type is not recorded")
    om = "Saturate" if str(p.get("SaturateOnIntegerOverflow", "on")).strip() == "on" else "Wrap"
    return _out(s, w, f, _overflow(n - up if n > up else n - lo if n < lo else 0, s, w, om))


def _blk_wraptozero(case):
    """Wrap To Zero: output type = input type; 0 where u > Threshold (quantised to
    the input type, as the mask's Switch threshold), else u."""
    p = case["params"]
    s, w, f, n = _decode(case["ins"][0])
    return _out(s, w, f, 0 if n > _nl_param(p, "Threshold", s, w, f) else n)


_RL_STATE = {}   # (op, batch, block) -> (step, previous output)


@_pure_cached
def _rate_limits(rise, fall, period, s, w, f):
    """Legacy graphs. Convert the same two dialog values once per type
    and period, without caching any samples or per-instance state."""
    t = Fraction(period)
    up = _quant_param(Fraction(_const_value(rise)) * t, s, w, f)
    down = -_quant_param(-Fraction(_const_value(fall)) * t, 0, w + 1, f)
    return up, down


def _blk_ratelimit(case):
    """Rate Limiter, sample period 1 or 2: output
    type = input type; the rising and falling slew limits times the period (Simulink's weighted limits) and the initial condition quantised to it; y = y_prev + R where
    u - y_prev > R, y_prev + F where u - y_prev < F, else u (exact differences; the results cannot overflow)."""
    p = case["params"]
    s, w, f, n = _decode(case["ins"][0])
    R, Fl = _rate_limits(p["RisingSlewLimit"], p["FallingSlewLimit"], str(p.get("_RlT", "1")), s, w, f)
    if R < 0 or Fl > 0:
        raise ParamUnrecorded("Rate Limiter with a negative rising or a positive falling slew limit (in the input "
                              "type) is not recorded")
    key = (case["op"], case["batch"], case["block"])
    k = case["step"]
    if k == 0 or key not in _RL_STATE:
        yp = _nl_param(p, "InitialCondition", s, w, f)
    else:
        k0, yp = _RL_STATE[key]
        if k0 != k - 1:
            raise ValueError("stateful block %s: step %d arrived after %d" % (key, k, k0))
    d = n - yp
    y = yp + R if d > R else yp + Fl if d < Fl else n
    _RL_STATE[key] = (k, y)
    return _out(s, w, f, y)


CORDIC_RED_WMIN = 16   # quadrant reduction word length max(w, 16), fraction max(w, 16) - 4 (dense scans)
# Edge recordings (18 models on the two undecided edges): only the word-length floor 16
# with the 3 pi / 2 threshold formed as pi + pi / 2 (each rounded at G bits) fits every step (36 / 36 legs); the floor 15
# (18 differ), 3 pi / 2 rounded on its own (6 differ) and the midpoint of pi and 2 pi (16 differ) are ruled out. The
# alternatives are kept as a list for a future undecided edge; none is left now.
CORDIC_RED_ALT = ()
CORDIC_RED_INT = (2, 3, 4, 5, 6)   # integer bits w - f with the reduction recorded (crossed with 8 .. 32 bits)


# NumberOfIterations answered: 1 .. min(11, w - 2) on 8 .. 32 bits; up to w - 1 with w - 3 / w - 4 fraction bits
# (recordings: w - 1 on 8 .. 32 bits, 12 .. 20 iterations, both fraction lengths); N = w
# only on the recorded (w, f) (16 on sfix16_En13 / En14, 21 on sfix21_En17)
CORDIC_N_EQ_W = {(16, 13), (16, 14), (21, 17)}


def cordic_iterations_ok(w, f, N):
    """True where CORDIC sin / cos with N iterations on a w-bit input with f fraction bits is recorded."""
    if not 8 <= w <= 32 or N < 1:
        return False
    if N <= min(11, w - 2):
        return True
    if w - f in (3, 4) and N <= w - 1:
        return True
    return N == w and (w, f) in CORDIC_N_EQ_W


def _cordic_reduce(n, w, f, wmin=CORDIC_RED_WMIN, t3="sum"):
    """Quadrant reduction of CORDIC sin / cos (dense recording scans: every one of 1.9 M
    points; every sparse recording). Works on fixdt(1, W, G), W = max(w, wmin), G = W - 4: the stored angle n (f
    fraction bits) floored to G bits where f > G (exact otherwise); pi / 2, pi and 2 pi rounded to nearest
    at G bits, each on its own (2 pi is not twice the rounded pi); 3 pi / 2 = the rounded pi + the rounded pi / 2
    (edge recordings). A > 3pi/2: A - 2pi; A < -3pi/2: A + 2pi; else
    A > pi/2: A - pi, negate; A < -pi/2: A + pi, negate (strict comparisons). Returns (z, negate) with z floored to
    w - 2 fraction bits, or None where no reduction applies (the angle is used as it is)."""
    G = max(w, wmin) - 4
    A = n >> (f - G) if f > G else n << (G - f)

    def q(c):
        v = Fraction(c) * Fraction(2) ** G
        return _round_quot(v.numerator, v.denominator, "Nearest")
    HP, PI, TP = q(math.pi / 2), q(math.pi), q(2 * math.pi)
    T3 = q(3 * math.pi / 2) if t3 == "ind" else PI + HP if t3 == "sum" else (TP + PI) // 2
    if A > T3:
        A, neg = A - TP, False
    elif A < -T3:
        A, neg = A + TP, False
    elif A > HP:
        A, neg = A - PI, True
    elif A < -HP:
        A, neg = A + PI, True
    else:
        return None
    fz = w - 2
    return (A << (fz - G) if fz >= G else A >> (G - fz)), neg


def _cordic_rotate(w, N, z):
    """Rotation CORDIC on w - 2 fraction bits: x0 = 1/K_N rounded to nearest, y0 = 0; arctangents rounded to
    nearest; >> a floor shift. Returns (x, y)."""
    fz = w - 2
    K = 1.0
    for i in range(N):
        K *= 1 / math.sqrt(1 + 2 ** (-2 * i))
    kv = Fraction(K) * Fraction(2) ** fz
    x, y = _round_quot(kv.numerator, kv.denominator, "Nearest"), 0
    for i in range(N):
        av = Fraction(math.atan(2.0 ** -i)) * Fraction(2) ** fz
        a = _round_quot(av.numerator, av.denominator, "Nearest")
        if z >= 0:
            x, y, z = x - (y >> i), y + (x >> i), z - a
        else:
            x, y, z = x + (y >> i), y - (x >> i), z + a
    return x, y


def _cordic_sincos(case):
    """Trigonometric Function sin / cos, ApproximationMethod CORDIC (sparse, random and dense
    recordings): output sfix(w, w-2). An angle outside [-2 pi, 2 pi]
    stops Simulink (CordicAngleOutOfRange). Beyond +-pi/2 the angle is reduced (_cordic_reduce); otherwise it is
    floored to w-2 fraction bits as it is. Then the rotation (_cordic_rotate); sin is y, cos is x, both negated where
    the reduction subtracted / added pi. A reduced step is refused where the input has other than 2 .. 6 integer bits
    (not recorded beyond +-pi/2) or where an alternative rule that fits the recordings as well answers differently
    (CORDIC_RED_ALT)."""
    p = case["params"]
    op = str(p.get("Operator", "sin"))
    s, w, f, n = _decode(case["ins"][0])
    N = int(str(p.get("NumberOfIterations", "11")).strip())
    fz = w - 2
    th = Fraction(n, 1) / Fraction(2) ** f
    if abs(th) > Fraction(2 * math.pi):
        raise SimDiagnostic("CORDIC input angle %s is outside [-2 pi, 2 pi] (Simulink:blocks:CordicAngleOutOfRange "
                            "stops the simulation)" % float(th))

    def answer(r):
        if r is None:
            zv = th * Fraction(2) ** fz
            z, neg = zv.numerator // zv.denominator, False
        else:
            z, neg = r
        x, y = _cordic_rotate(w, N, z)
        v = y if op == "sin" else x
        return -v if neg else v
    r = _cordic_reduce(n, w, f)
    v = answer(r)
    if r is not None and (s != 1 or w - f not in CORDIC_RED_INT):
        raise LutUnrecorded("CORDIC %s: the angle %s is beyond +-pi/2 on fixdt(%d, %d, %d); the quadrant reduction "
                            "is recorded for signed inputs with %d .. %d integer bits only -- record this input type"
                            % (op, float(th), s, w, f, CORDIC_RED_INT[0], CORDIC_RED_INT[-1]))
    for wm, t3 in CORDIC_RED_ALT:
        ra = _cordic_reduce(n, w, f, wm, t3)
        if (ra is not None or r is not None) and answer(ra) != v:
            raise LutUnrecorded("CORDIC %s: the angle %s is on a quadrant-reduction edge the recordings do not decide "
                                "(the reduction word length below 16 bits or the 3 pi / 2 threshold's rounding give "
                                "another answer here); move the angle by one step or record it" % (op, float(th)))
    return _out(1, w, fz, v)


def _blk_trig(case):
    """Trigonometric Function, Operator atan2, ApproximationMethod CORDIC (recordings
    888 of 912 steps bit-exact, the rest at 27 iterations on 28 bits, which the engine refuses). Output
    sfix(w, w-3) for two signed inputs of one type, sfix(w, w-2) for unsigned ones. On the x axis (y = 0) the exact
    values: 0 for x >= 0, pi rounded to nearest in the output type for x < 0. Otherwise a point with x < 0 is negated
    (both coordinates) and +pi (y >= 0) or -pi (y < 0) is added at the end; then a point with y < 0 is mirrored to
    y > 0 and the angle negated. Vectoring CORDIC on the stored integers, unbounded: i = 0 .. N-1, where y < 0:
    x -= y >> i, y += x >> i, z -= atan(2^-i); else x += y >> i, y -= x >> i, z += atan(2^-i); the arctangents rounded
    to nearest in the output type, >> an arithmetic (floor) shift. (Mirroring matters where y reaches 0 during the
    iterations: the next step then turns away from the original half plane.)"""
    p = case["params"]
    if str(p.get("ApproximationMethod")) == "CORDIC" and str(p.get("Operator", "sin")) in ("sin", "cos"):
        return _cordic_sincos(case)
    if str(p.get("Operator", "sin")) != "atan2" or str(p.get("ApproximationMethod")) != "CORDIC":
        raise ParamUnrecorded("Trigonometric Function: only atan2 / sin / cos with CORDIC are recorded bit-exactly")
    (s1, w, f1, y), (s2, w2, f2, x) = (_decode(v) for v in case["ins"])
    N = int(str(p.get("NumberOfIterations", "11")).strip())
    fz = w - 3 if s1 else w - 2
    pi_q = _round_quot(*Fraction(math.pi * 2 ** fz).as_integer_ratio(), "Nearest")
    if y == 0:
        return _out(1, w, fz, 0 if x >= 0 else pi_q)
    add = 0
    if x < 0:
        add = pi_q if y >= 0 else -pi_q
        x, y = -x, -y
    flip = y < 0
    if flip:
        y = -y
    z = 0
    for i in range(N):
        a = _round_quot(*Fraction(math.atan(2.0 ** -i) * 2 ** fz).as_integer_ratio(), "Nearest")
        if y < 0:
            x, y, z = x - (y >> i), y + (x >> i), z - a
        else:
            x, y, z = x + (y >> i), y - (x >> i), z + a
    return _out(1, w, fz, (-z if flip else z) + add)


def _dti_statefb(case, want_gain):
    """Discrete-Time Integrator whose state port feeds, through a Gain, its own external initial condition
    (24 + 24 designs bit-exact): s_k = the state before any reset at step k (0 at the
    start), ic_k = floor(g * s_k) wrapped into the output type (the Gain's output type, which must equal it); on a
    reset x_k = ic_k; y_k = x_k; x_{k+1} = x_k + floor(K u_k). Returns y (want_gain False) or the Gain's output ic."""
    p = case["params"]
    h = _history(case)
    s, w, f, _sl = _dti_type(p, h[0][0][:3])
    K, g = dti_gain(p), Fraction(str(p["_SFGain"]))
    mode = str(p.get("ExternalReset", "none"))

    def wrap(v):
        return _overflow_plain(v, s, w, "Wrap")
    x, rp = 0, 0
    for k in range(case["step"] + 1):
        us, uw, uf, un = h[k][0]
        sk = x
        v = g * sk
        ic = wrap(v.numerator // v.denominator)
        if mode != "none":
            r = h[k][1][3]
            hit = (rp <= 0 < r) if mode == "rising" else (rp > 0 >= r) if mode == "falling" else \
                (rp <= 0 < r or rp > 0 >= r) if mode == "either" else (r != 0 or rp != 0)
            if hit:
                x = ic
            rp = r
        if k == case["step"]:
            return _out(s, w, f, ic if want_gain else x)
        inc = K * Fraction(un) / (Fraction(2) ** uf) * (Fraction(2) ** f)
        x = wrap(x + inc.numerator // inc.denominator)


def _blk_dtistate(case):
    return _dti_statefb(case, False)


def _blk_dtistategain(case):
    return _dti_statefb(case, True)


def delayport_source(k, nk, lim, pdf, mode, rsts, last=None):
    """The port-length Delay at step k with run-time length nk: the step whose input is output, or None for the
    initial condition. nk is clamped into 0 .. lim, into 1 .. lim with
    PreventDirectFeedthrough 'on' (a length 0 or -1 reads
    the previous step's input). ExternalReset 'Rising' (a boolean reset): at a step where the
    reset changes from 0 the history is filled with the initial condition before the output, so a read from before
    the last such step gives the initial condition; rsts are the reset values of steps 0 .. k (or, when last is given,
    of steps k - 1 .. k: last is then the last step <= k where the reset changed from 0, computed by the caller)."""
    nk = min(max(nk, 1 if pdf else 0), lim)
    if mode == "Rising" and last is not None:
        rsts = ([0] * (k + 1 - len(rsts))) + list(rsts)   # only rsts[k - 1], rsts[k] are read below
    elif mode == "Rising":
        last = 0
        prev = 0
        for t, r in enumerate(rsts[:k + 1]):
            if r != 0 and prev == 0:
                last = t
            prev = r
    else:
        last = 0
    if mode == "Rising":
        if last == k and nk == 0 and rsts[k] != 0 and (k == 0 or rsts[k - 1] == 0):
            raise LutUnrecorded("Delay length 0 from the port at a reset step: not recorded (the recorded resets "
                                "met lengths 1 .. 4); record a design with this step to open it")
    elif mode not in ("None", "none"):
        raise LutUnrecorded("ExternalReset %r with the length from a port: only 'Rising' is recorded" % mode)
    return k - nk if k - nk >= last else None


_DLYEN_STATE = {}   # (op, batch, block) -> (step, state, held output, reset one / two steps earlier)
_DLYPORT_LAST = {}  # (op, batch, block) -> (step, last step where the reset changed from 0)


def delayport_ic_list(p):
    """The port-length Delay's dialog initial condition as a list of values when it is a row ('[1 2 3 4]'), else
    None (one scalar value)."""
    t = str(p.get("InitialCondition", "0")).strip()
    if not (t.startswith("[") and t.endswith("]")):
        return None
    parts = t[1:-1].replace(",", " ").split()
    if not parts or any(";" in x for x in parts):
        raise LutUnrecorded("InitialCondition %r with the length from a port: one row of values only" % t)
    return [float(_const_value(x)) for x in parts]


def delayport_ic_at(p, k, nk, s, w, f):
    """The dialog initial value a port-length Delay outputs at step k reading before the start with length nk, as a
    stored integer of (s, w, f). A row of m values (m = DelayLengthUpperLimit = 4): element k + 1 at length m
    -- every recorded pre-start read; at another length the element is not settled by the recordings (it could be
    element k + 1 or element m + k - nk + 1) and is refused."""
    row = delayport_ic_list(p)
    if row is None:
        return _quant_param(float(_const_value(p.get("InitialCondition", "0"))), s, w, f)
    if nk != len(row):
        raise LutUnrecorded("Delay length %d reads before the start with a row of %d initial values: which element "
                            "Simulink gives is recorded only at length %d" % (nk, len(row), len(row)))
    return _quant_param(row[k], s, w, f)


def delay_reset(mode, now, prev, before):
    """Delay and ResetPort see a crossing on arrival at zero. Do not count
    the immediate departure again. One more zero re-arms the detector."""
    if mode == "Level":
        return now != 0 or prev != 0
    if mode == "Level hold":
        return now != 0
    rise = prev < 0 <= now or (prev == 0 < now and before >= 0)
    fall = prev > 0 >= now or (prev == 0 > now and before <= 0)
    return (mode in ("Rising", "Either") and rise) or (mode in ("Falling", "Either") and fall)


def _blk_delayport(case):
    """Delay with the length or the initial condition from port 2 (20 designs bit-exact):
    output type = input type. Length from the port (uint8): y_k = u_{k - n_k}, the initial condition (0) before the
    start; n_k above DelayLengthUpperLimit is not recorded. Initial condition from the port: y_k = x0_0 for k < L
    (the port's value at the first step), then u_{k-L}."""
    p = case["params"]
    h = _history(case)
    k = case["step"]
    s, w, f, _ = h[k][0]
    enab = str(p.get("ShowEnablePort", "off")).strip() == "on"
    mode = str(p.get("ExternalReset", "None")).strip()
    if (enab or mode not in ("None", "none")) and str(p.get("DelayLengthSource", "Dialog")) != "Input port":
        # the Delay with an enable port and / or an external reset, dialog length and initial condition (the engine's
        # recordings; recorded
        # recordings -- every step equal):
        # - an enabled step (enable > 0; for a boolean / unsigned enable: nonzero) outputs the oldest state and shifts
        #   u in; a disabled step holds the previous output and the state. Before the first enabled step the held
        #   output is 0, not the initial condition;
        # - a reset acts on enabled steps (every step without an enable port), before the output: it fills the state
        #   with the initial condition, which is then output. Level: the reset is nonzero now or at the previous
        #   step; Level hold: nonzero now; Rising / Falling / Either: an edge of the reset's sign -- from negative to
        #   zero or positive, or from zero to positive unless the sample before that zero was negative (Falling
        #   mirrored), with zero before the start. The reset's history advances on every step, enabled or not.
        N = int(str(p.get("DelayLength", "2")).strip())
        if N < 1:
            # DelayLength 0 with an enable / reset port runs
            # in Simulink; its rule is not settled here -- refused, not a crash (the type probe hit an IndexError)
            raise LutUnrecorded("a Delay with an enable or external reset port and DelayLength %d is not supported" % N)
        ic = _quant_param(float(_const_value(p.get("InitialCondition", "0"))), s, w, f)
        ri = 2 if enab else 1
        key = (case["op"], case["batch"], case["block"])
        memo = _DLYEN_STATE.get(key)
        if k > 0 and memo is not None and memo[0] == k - 1:
            # the state after step k - 1 (this kernel used to replay every step from 0: quadratic in the run length)
            _, state, y, r1, r2 = memo
            state = list(state)
            t0 = k
        else:
            state = [ic] * N
            y = 0 if enab else ic
            r1 = r2 = 0   # the reset one and two steps earlier
            t0 = 0
        for t in range(t0, k + 1):
            en = (h[t][1][3] > 0) if enab else True
            rt = h[t][ri][3] if mode not in ("None", "none") else 0
            rst = delay_reset(mode, rt, r1, r2)
            if en:
                if rst:
                    state = [ic] * N
                y = state[0]
                state = state[1:] + [h[t][0][3]]
            r1, r2 = rt, r1
        _DLYEN_STATE[key] = (k, state, y, r1, r2)
        return _out(s, w, f, y)
    if str(p.get("DelayLengthSource", "Dialog")) == "Input port":
        nk = h[k][1][3]
        lim_t = str(p.get("DelayLengthUpperLimit", "100")).strip()
        if not lim_t.isdigit():
            raise LutUnrecorded("DelayLengthUpperLimit %r: only integer upper limits are recorded" % lim_t)
        lim = int(lim_t)
        # recorded lengths 0 .. 16 and 0 .. 32, limits up to 64, and limits 65 / 128 / 255 with a uint8 port (the
        # engine's gate admits them)
        cap = min(lim, 255)
        # a run-time length below 0 or above DelayLengthUpperLimit is clamped into
        # 0 .. limit (every such recorded step equal); it had been refused
        dg = str(p.get("DiagnosticForDelayLength", "None")).strip()
        if not 0 <= nk <= lim and dg != "None" and not (dg == "Warning" and p.get("_DlyWarn") == "clamp"):
            # (inside the span the engine's gate marks with _DlyWarn, 'Warning' gives the values of 'None' --
            # clamped -- and Simulink warns at every out-of-range step; the warning is reported by fxgraph's
            # simulink_warnings)
            # with DiagnosticForDelayLength 'Error' an
            # out-of-range length stops Simulink (ParameterDelayLengthIsLessThanLowerLimitOrLargerThanUpperLimit);
            # the clamp below is recorded with 'None' only (every design)
            if dg == "Error":
                raise SimDiagnostic("Delay length %d from the port is outside 0 .. %d: Simulink stops the simulation "
                                    "(DiagnosticForDelayLength 'Error', ParameterDelayLengthIsLessThanLowerLimitOr"
                                    "LargerThanUpperLimit)" % (nk, lim))
            raise LutUnrecorded("Delay length %d from the port is outside 0 .. %d with DiagnosticForDelayLength %r: "
                                "'Warning' is recorded only with a uint8 / int8 length port, DelayLengthUpperLimit 4 .. "
                                "16, InitialCondition 0, sfix16 data with a fraction of 0 .. 8, no initial-condition "
                                "port, PreventDirectFeedthrough off, no reset, outside feedback loops (on ASIC: uint8, "
                                "limit 4); here only 'None' (clamped) and 'Error' (stops) are recorded"
                                % (nk, lim, dg))
        pdf = str(p.get("PreventDirectFeedthrough", "off")).strip() == "on"
        mode = str(p.get("ExternalReset", "None")).strip()
        if pdf or mode not in ("None", "none"):
            # recordings (every step equal)
            if str(p.get("InitialConditionSource", "Dialog")) == "Input port" or lim > 64:
                raise LutUnrecorded("PreventDirectFeedthrough / ExternalReset with an initial condition from a port "
                                    "or DelayLengthUpperLimit above %d: not recorded" % 64)
            last_ = None
            if mode == "Rising":
                # the last step where the reset changed from 0, kept per block (was a scan of every step: quadratic)
                key = (case["op"], case["batch"], case["block"])
                memo = _DLYPORT_LAST.get(key)
                if k > 0 and memo is not None and memo[0] == k - 1:
                    last_ = memo[1]
                else:
                    last_ = 0
                    for t in range(k):
                        if h[t][2][3] != 0 and (t == 0 or h[t - 1][2][3] == 0):
                            last_ = t
                if h[k][2][3] != 0 and (k == 0 or h[k - 1][2][3] == 0):
                    last_ = k
                _DLYPORT_LAST[key] = (k, last_)
                rs_ = [h[t][2][3] for t in range(max(k - 1, 0), k + 1)]
            else:
                rs_ = [h[t][2][3] for t in range(k + 1)] if mode not in ("None", "none") else []
            src = delayport_source(k, nk, lim, pdf, mode, rs_, last=last_)
            return _out(s, w, f, h[src][0][3] if src is not None else
                        _quant_param(float(_const_value(p.get("InitialCondition", "0"))), s, w, f))
        nk = min(max(nk, 0), lim)
        if nk < 0 or nk > cap:
            raise LutUnrecorded("Delay length %d from the port is outside the recorded 0 .. %d (DelayLengthUpperLimit "
                                "%d); record a design with this length to open it" % (nk, cap, lim))
        if k - nk >= 0:
            return _out(s, w, f, h[k - nk][0][3])
        # before the start: the initial value -- port 3's value at the first step when it also comes from a port,
        # else the dialog value quantised to the output type (0.438 in sfix16_En8 is
        # 112; the earlier recordings had 0 only)
        if str(p.get("InitialConditionSource", "Dialog")) == "Input port":
            return _out(s, w, f, h[0][2][3])
        return _out(s, w, f, delayport_ic_at(p, k, nk, s, w, f))
    L = int(str(p["DelayLength"]).strip())
    return _out(s, w, f, h[k - L][0][3] if k >= L else h[0][1][3])


def _blk_bitwise(case):
    """Bitwise Operator on the stored integers' two's-complement bit patterns (word length of the inputs,
    output type = input type). Mask: 'Stored Integer' as given; 'Real World Value' scaled into the input's
    stored units (value * 2^fl). Both taken modulo 2^wl."""
    p = case["params"]
    vals = [_decode(v) for v in case["ins"]]
    s, w, f, _ = vals[0]
    m = (1 << w) - 1
    xs = [n & m for (_s, _w, _f, n) in vals]
    if p.get("UseBitMask") == "on":
        # a real-world mask that is not a whole number of LSBs is rounded down (160 recordings cases, fl < 0)
        xs.append(bitmask_stored(p, s, w, f))
    op = p["logicop"]
    acc = xs[0]
    if op in ("AND", "NAND"):
        for x in xs[1:]:
            acc &= x
    elif op in ("OR", "NOR"):
        for x in xs[1:]:
            acc |= x
    elif op in ("XOR",):
        for x in xs[1:]:
            acc ^= x
    if op in ("NAND", "NOR", "NOT"):
        acc = ~acc & m
    n = acc - (1 << w) if (s and acc >> (w - 1)) else acc
    return _out(s, w, f, n)


def _blk_extract(case):
    """Extract Bits: a bit field of the input's two's-complement pattern; the output keeps the input's
    signedness; 'Preserve fixed-point scaling' -> fl_out = fl_in - (index of the field's lowest bit),
    'Treat bit field as an integer' -> fl_out = 0. Upper and lower half are ceil(w/2) bits."""
    p = case["params"]
    s, w, f, n = _decode(case["ins"][0])
    lo, nb = _extract_field(p, s, w)
    # arithmetic shift: bits above the word are sign extension; a field starting below bit 0 (a negative index, or
    # more bits from the MSB than the word has) shifts the pattern up
    pat = n >> lo if lo >= 0 else n << -lo
    v = pat & ((1 << nb) - 1)
    if s and v >> (nb - 1):
        v -= 1 << nb
    fl = f - lo if p["outScalingMode"].startswith("Preserve") else 0
    return _out(s, nb, fl, v)


def _num_bits(p):
    """Extract Bits numBits: 0 acts as 1; a negative count is rejected by
    Simulink (ParameterValiditySignFinitenessErrorMessage, recordings ...; recorded a previous version)."""
    n = int(p["numBits"])
    if n < 0:
        raise ValueError("Extract Bits numBits %d: Simulink rejects a negative number of bits" % n)
    return max(n, 1)


def _index_vector(text):
    """Integer elements of a MATLAB row vector parameter written with expressions ('[1+1 2]', '[int8(1), 3];'), each
    element by matlab_int_expr; None when an element is not an integer or the text is not a plain row."""
    t = text.strip()
    while t.endswith(";"):
        t = t[:-1].strip()
    if t.startswith("[") and t.endswith("]"):
        t = t[1:-1]
    import re as _re
    if _re.search(r",\s*,", t):   # (a leading comma is valid MATLAB)
        return None   # a doubled / leading comma is a MATLAB syntax error
    elems, depth, cur = [], 0, ""
    for ch in t:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if depth == 0 and (ch in ", " or ch == "\t"):
            if cur.strip():
                elems.append(cur.strip())
            cur = ""
            continue
        cur += ch
    if cur.strip():
        elems.append(cur.strip())
    out = []
    for e in elems:
        while e.startswith("[") and e.endswith("]"):
            e = e[1:-1].strip()
        r = matlab_int_expr(e)
        if r is None or r[0].denominator != 1:
            return None
        out.append(int(r[0]))
    return out or None


def _extract_field(p, s, w):
    """(lowest bit index, number of bits) of the Extract Bits field for an input of signedness s, width w."""
    import re
    mode = p["bitsToExtract"]
    if mode == "Upper half":
        nb = -(-w // 2)
        lo = w - nb
    elif mode == "Lower half":
        nb = -(-w // 2)
        lo = 0
    elif mode == "Range starting with most significant bit":
        nb = _num_bits(p)   # numBits 0 acts as 1
        lo = w - nb                      # numBits > wl: lo < 0, the field extends below bit 0 (xl, 8 / 8)
    elif mode == "Range ending with least significant bit":
        nb = _num_bits(p)
        lo = 0
    elif mode != "Range of bits":
        # recordings: 'Range starting with least significant bit' (not a value of the block) was read as the
        # MSB range; Simulink warns at load, falls back to 'Upper half' and compiles another type
        raise ValueError("bitsToExtract %r is not one of 'Upper half', 'Lower half', 'Range starting with most "
                         "significant bit', 'Range ending with least significant bit', 'Range of bits'" % mode)
    else:
        # exactly "[a b]" with ASCII integers ("[x1 y7]", "[0:7]", other digits were read as numbers)
        m_ = re.fullmatch(r"\s*\[\s*(-?[0-9]+)\s*[ ,]\s*(-?[0-9]+)\s*\]\s*", str(p["bitIdxRange"]), re.A)
        # one index, '[n]' or 'n', is the range [n n] (types and values equal)
        m1 = re.fullmatch(r"\s*(\[\s*)?(-?[0-9]+)(?(1)\s*\])\s*", str(p["bitIdxRange"]), re.A)
        if not m_ and not m1:
            # recordings (36 / 36): MATLAB forms evaluate element by element -- '[1.0 2]', '[[1] 2]',
            # '[int8(1) 2]', '[1+1 2]', '[0x1 2]', '[1, 1+2]', '[2 3];', '[true 2]' (true is 1, false 0)
            v_ = _index_vector(str(p["bitIdxRange"]))
            if v_ is None or len(v_) not in (1, 2):
                raise ValueError("Extract Bits bitIdxRange %r: \"[a b]\" or one index \"[n]\" / \"n\" required"
                                 % (p["bitIdxRange"],))
            a, b = (v_[0], v_[-1])
        else:
            a, b = (int(m_.group(1)), int(m_.group(2))) if m_ else (int(m1.group(2)), int(m1.group(2)))
        if a > b:
            # and recordings (4 / 4):
            # Simulink does not reorder a descending range -- it extracts the single bit a
            b = a
        lo, hi = a, b
        nb = hi - lo + 1
    if nb < 1:
        raise ParamUnrecorded("Extract Bits field of %d bit(s) is not recorded" % nb)
    if s and nb == 1:
        # a signed field needs 2 bits: widened downwards when anchored at the MSB, else upwards
        # (sign-extending past the top of the word)
        nb = 2
        if mode in ("Upper half", "Range starting with most significant bit"):
            lo = max(lo - 1, 0)
    return lo, nb


def _prop_eval(expr, env):
    """Evaluate a Data Type Propagation parameter expression (names NumBits1/2, Slope1/2, IsSigned1/2,
    Bias1/2; max([..]), min([..]); + - * / and or; TRUE/FALSE). Restricted parser, no eval of Python."""
    import ast
    import re

    def vec(m):  # MATLAB vector [a b -c] / [a, b] -> Python list [a, b, -c]
        items = [x for x in re.split(r"[\s,]+", m.group(1).strip()) if x]
        return "[" + ", ".join(items) + "]"
    t = re.sub(r"\[([^\[\]]*)\]", vec, expr.strip())
    t = t.replace("TRUE", "True").replace("FALSE", "False")
    tree = ast.parse(t, mode="eval")

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, bool)):
            return Fraction(n.value) if not isinstance(n.value, bool) else n.value
        if isinstance(n, ast.Name) and n.id in env:
            return env[n.id]
        if isinstance(n, (ast.Tuple, ast.List)):
            return [ev(e) for e in n.elts]
        if isinstance(n, ast.BoolOp):
            vals = [bool(ev(v)) for v in n.values]
            return all(vals) if isinstance(n.op, ast.And) else any(vals)
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            ops = {ast.Add: lambda x, y: x + y, ast.Sub: lambda x, y: x - y, ast.Mult: lambda x, y: x * y,
                   ast.Div: lambda x, y: Fraction(x) / Fraction(y), ast.Pow: lambda x, y: Fraction(x) ** int(y)}
            return ops[type(n.op)](a, b)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -ev(n.operand)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            return not ev(n.operand)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("max", "min"):
            args = [ev(a) for a in n.args]
            if len(args) == 1 and isinstance(args[0], list):
                args = args[0]
            return (max if n.func.id == "max" else min)(args)
        raise ValueError("unsupported expression %r" % expr)
    return ev(tree)


def _ref_props(v):
    """(is signed, number of bits, slope) of a reference signal record."""
    s, w, f, _ = _decode(v)
    return bool(s), w, Fraction(2) ** (-f)


def _blk_dtprop(case):
    """Data Type Conversion with 'Inherit via back propagation' whose type comes from a Data Type Duplicate
    (= the other signal's type) or a Data Type Propagation block (signedness / word length / slope from the
    reference signals by the block's documented parameters, or best precision for given values)."""
    p = case["params"]
    src = case["ins"][0]
    if p["variant"] == "duplicate":
        t = _decode(case["ins"][1])[:3]
    else:
        (s1, n1, sl1), (s2, n2, sl2) = [_ref_props(v) for v in case["ins"][1:3]]
        env = {"IsSigned1": s1, "IsSigned2": s2, "NumBits1": Fraction(n1), "NumBits2": Fraction(n2),
               "Slope1": sl1, "Slope2": sl2, "Bias1": Fraction(0), "Bias2": Fraction(0)}
        sg = 1 if _prop_eval(p["ref_IsSigned"], env) else 0
        nb = _prop_eval(p["ref_NumBitsBase"], env) * _prop_eval(p["ref_NumBitsMult"], env) + \
            _prop_eval(p["ref_NumBitsAdd"], env)
        nb = max(int(nb), 2 if sg else 1)  # a signed type has at least 2 bits (computed 1 -> 2)
        if p["ref_PropScalingMode"].startswith("Obtain via best"):
            vals = _prop_eval(p["ref_ValuesUsedBestPrec"], {})
            vals = [Fraction(x) for x in (vals if isinstance(vals, list) else [vals])]
            fls = [_best_precision_fl(float(x), sg, nb) for x in vals if x != 0]
            fls = [f for f in fls if f != _BEST_PREC_FL_UNREPRESENTABLE]
            fl = min(fls)
        else:
            slope = _prop_eval(p["ref_SlopeBase"], env) * _prop_eval(p["ref_SlopeMult"], env) + \
                _prop_eval(p["ref_SlopeAdd"], env)
            slope = Fraction(slope)
            k = slope.denominator.bit_length() - 1 if slope.numerator == 1 else None
            if slope.numerator == 1 and slope.denominator == 1 << k:
                fl = k
            elif slope.denominator == 1 and slope.numerator & (slope.numerator - 1) == 0:
                fl = -(slope.numerator.bit_length() - 1)
            else:
                raise ValueError("non power-of-two slope %s" % slope)
        t = (sg, nb, fl)
    s, w, f = t
    x = _real_value(src)
    fm = _blk_fm(p)
    if p.get("RndMeth") == "Simplest" and "cls" in src and src["cls"] in ("double", "single"):
        fm = dict(fm, rm="Zero")  # 'Simplest' from floating point rounds toward zero
    return _out(s, w, f, _quant_fraction(x, s, w, f, fm))


def dti_gain(p):
    """The constant a Discrete-Time Integrator multiplies its input by each step (Forward Euler): gainval * T, T the
    sample period (the internal-rule output slope is the input slope times K*T; the engine
    passes T as _DtiT, absent = 1)."""
    T = Fraction(1) if str(p.get("IntegratorMethod", "")).startswith("Accumulation") else \
        Fraction(str(p.get("_DtiT", "1")))   # accumulation methods have no T
    return Fraction(float(p["gainval"])) * T


def dti_step(p):
    """The step constant as Simulink forms it for the type and the steps: dti_gain(p), except that a value that is not
    a power of two is K*T in double (recordings: 0.1 * 3 gives the slope 0.0625 * 0.30000000000000004,
    sfix8_Sp018750000000000003, and increments of exactly one stored input integer). A power of two is exact either
    way; the gates read dti_gain."""
    K = dti_gain(p)
    if K > 0 and (K.numerator & (K.numerator - 1) or K.denominator & (K.denominator - 1)):
        K = Fraction(float(p["gainval"]) * (1.0 if str(p.get("IntegratorMethod", "")).startswith("Accumulation")
                                            else float(Fraction(str(p.get("_DtiT", "1"))))))
    return K


def dti_method(p):
    """'FE', 'BE' or 'TR' (Integration or Accumulation: the same steps at T = 1)."""
    m = str(p.get("IntegratorMethod", "Integration: Forward Euler"))
    return "BE" if m.endswith("Backward Euler") else "TR" if m.endswith("Trapezoidal") else "FE"


def _dti_type(p, it):
    """Discrete-Time Integrator output/state type: explicit fixdt, or the internal rule = the input type with
    its slope multiplied by the step constant K*T (dti_gain). Returns (s, w, recorded fl, exact slope)."""
    K = dti_step(p)   # K*T in double when not a power of two
    t = _named_type(p["OutDataTypeStr"])
    if isinstance(t, tuple):
        s, w, f = t
        return s, w, f, Fraction(2) ** (-f)
    s, w, f = it
    if dti_method(p) == "TR":
        K = K / 2   # recordings (19 trapezoidal designs): one fraction bit more, the step K/2
    slope = K * Fraction(2) ** (-f)
    # recorded fraction length of a slope type: -floor(log2(slope)) (slope adjustment factor in [1, 2))
    e = slope.numerator.bit_length() - slope.denominator.bit_length()
    if Fraction(2) ** e > slope:
        e -= 1
    return s, w, -e, slope


DTI_IC_RM = "Nearest"


def slope_type_name(s, w, slope):
    """Simulink's compiled name of a fixed-point type with bias 0: sfix8_En4 / ufix16_E2 for a power-of-two slope,
    else <s|u>fix<w>_S<slope> with the slope written in the fewest of 15 / 17 significant digits that give back the
    double, '.' as 'p', a leading '0.' as 'p', an exponent sign '-' as 'n' (recordings:
    sfix8_Sp00625, ufix8_Sp09375, sfix24_S1p5, sfix32_S4p57763671875en5, sfix8_Sp0093750000000000014)."""
    slope = Fraction(slope)
    base = "%sfix%d" % ("s" if s else "u", w)
    if slope.numerator == 1 and slope.denominator & (slope.denominator - 1) == 0:
        k = slope.denominator.bit_length() - 1
        return base + ("_En%d" % k if k else "")
    if slope.denominator == 1 and slope.numerator & (slope.numerator - 1) == 0:
        return base + "_E%d" % (slope.numerator.bit_length() - 1)
    v = float(slope)
    t = "%.15g" % v
    if float(t) != v:
        t = "%.17g" % v
    if "e" in t:
        m, e = t.split("e")
        t = m + "e" + ("n%d" % -int(e) if int(e) < 0 else "%d" % int(e))
    if t.startswith("0."):
        t = t[1:]
    return base + "_S" + t.replace(".", "p")


def dti_word_gain(p, it):
    """The constant the steps use when the output type is written and K*T is not a power of two, as (N, F, W): N * 2^-F in the unit output LSB / input LSB,
    W the bits of its word. v = gainval * T, formed in double (gainval for Accumulation), halved for Trapezoidal, times 2^(f_out - f_in), is held with as many
    fraction bits F as the input has bits without its sign and goes to the nearest multiple of 2^-F. The product with the input's stored integer is exact and is
    rounded once by the block's rounding. Native: 209 designs with 2 <= W <= 32 (dti_be_trap_grid, the recordings / _CHECK_1).
    On the edge below a power of two (Native: PO1, 41 designs): a v that is all ones and a half in these bits keeps one fraction bit more; one that is
    rounded up to 2^32 needs a word that is not there: W = 33, and Simulink multiplies in double. The graph gate _dti_gain_inside keeps W in 2 .. 32
    (below, more bits are kept by a rule that is not known)."""
    v, frac = _dti_double(p, it), it[1] - (1 if it[0] else 0)
    top = v.numerator.bit_length() - v.denominator.bit_length() + 1   # v < 2^top
    if Fraction(2) ** (top - 1) > v:
        top -= 1
    if _dti_half(v, frac, top):
        frac += 1
    scaled, limit = v * Fraction(2) ** frac, Fraction(2) ** (frac + top)
    n = _round_quot(scaled.numerator, scaled.denominator, "Nearest")
    need = n if n == limit and 4 * scaled < 4 * n - 1 else 1 if n == limit else scaled   # (the largest number the word must hold)
    return n, frac, 33 if need > 0xffffffff else frac + top


def _dti_double(p, it):
    """gainval * T as Simulink forms it, in double, in the unit output LSB / input LSB"""
    t = Fraction(1) if str(p.get("IntegratorMethod", "")).startswith("Accumulation") else Fraction(str(p.get("_DtiT", "1")))
    c = Fraction(float(p["gainval"]) * float(t)) / (2 if dti_method(p) == "TR" else 1)
    if c <= 0:
        raise ValueError("Discrete-Time Integrator: a gain of 0 or below")
    return c * Fraction(2) ** (_dti_type(p, it)[2] - it[2])


def _dti_half(v, frac, top):
    return 2 * v * Fraction(2) ** frac == 2 * Fraction(2) ** (frac + top) - 1


def dti_on_the_carry(p, it):
    """v lies within one code below a power of two in the bits it is held with: compared with Simulink for host processors only"""
    v, frac = _dti_double(p, it), it[1] - (1 if it[0] else 0)
    top = v.numerator.bit_length() - v.denominator.bit_length() + 1
    if Fraction(2) ** (top - 1) > v:
        top -= 1
    return v != Fraction(2) ** (top - 1) and (Fraction(2) ** top - v) * Fraction(2) ** frac < 1


def dti_explicit_refusal(p, it):
    """Why an explicit Discrete-Time Integrator output type is not answered, or None. recordings: the gain quantisation
    rule is not determined -- except for a power-of-two gain, which every quantisation keeps exact. Recorded: 159
    power-of-two modules of recordings (all equal apart from four with saturation on, an output coarser
    than the input and Ceiling / Zero / Convergent rounding -- that shape stays refused) and the loops of
    recordings"""
    t = _named_type(p["OutDataTypeStr"])
    if not isinstance(t, tuple):
        return None
    K = dti_gain(p)
    if str(p.get("_DtiGain", "")) != "1" and (K <= 0 or K.numerator & (K.numerator - 1) or
                                              K.denominator & (K.denominator - 1)):
        return "an explicit output type with a gain that is not a power of two (the gain quantisation is not " \
               "determined)"
    if p.get("LimitOutput") == "on":
        try:
            ic, lo, hi = (float(p["InitialCondition"]), float(p["LowerSaturationLimit"]),
                          float(p["UpperSaturationLimit"]))
        except (KeyError, ValueError):
            ic = lo = hi = 0.0
        if ic < lo or ic > hi:   # cover the internal rule only
            return "an explicit output type with an initial condition outside the output limits (not recorded)"
    if p.get("SaturateOnIntegerOverflow") == "on" and t[2] < it[2] and \
            p.get("RndMeth", "Floor") not in ("Floor", "Nearest", "Round", "Simplest"):
        return "an explicit output type coarser than the input with saturation on and %s rounding (recorded " \
               "modules disagree)" % p.get("RndMeth")
    return None


def dti_explicit_euler(p, it, hw):
    """R2026b scalar S16.8 state/input, unit period and a half-step gain with wrap."""
    return (not _asic(hw) and it == (1, 16, 8) and _named_type(p["OutDataTypeStr"]) == it
            and str(p.get("IntegratorMethod", "")) in ("Integration: Forward Euler",
                "Integration: Backward Euler", "Accumulation: Backward Euler")
            and str(p.get("_DtiT", "1")) == "1" and dti_gain(p) == Fraction(1, 2)
            and p.get("RndMeth", "Floor") == "Floor" and p.get("LimitOutput", "off") == "off"
            and p.get("SaturateOnIntegerOverflow", "off") == "off"
            and p.get("ExternalReset", "none") in ("none", "rising", "level"))


# _blk_dti's state on entering one step of its loop, per (op, batch, block): (the history list, the block's settings, the
# step, the history entry before it, the state, the previous reset value). One simulation has one history list
# (_history starts a new one at step 0), so a state is never read in another simulation or block.
_DTI_MEMO = {}


def _dti_recall(case, h, sig, last):
    """(step, state, previous reset value) to go on from, or None = from step 0. Only for the same history list with
    the same entry before that step (an input that peek() dropped and that came again is another entry), the same
    settings, and a step not after `last`, the step whose overflows are counted: that one is always computed again."""
    m = _DTI_MEMO.get((case["op"], case["batch"], case["block"]))
    if m is None or m[0] is not h or m[1] != sig or m[2] > last or h[m[2] - 1] is not m[3]:
        return None
    return m[2], m[4], m[5]


def _dti_remember(case, h, sig, k, x, rp=0):
    if k > 0:
        _DTI_MEMO[(case["op"], case["batch"], case["block"])] = (h, sig, k, h[k - 1], x, rp)


def _blk_dti(case):
    """Discrete-Time Integrator, Forward Euler (integration or accumulation, T = 1): y[k] = x[k];
    x[k+1] = x[k] + round(K u[k] / slope) in the output type (block rounding / overflow); x[0] = IC
    quantised to the type; with LimitOutput the state is clamped to the quantised limits."""
    p = case["params"]
    h = _history(case)
    it = h[0][0][:3]
    s, w, frec, slope = _dti_type(p, it)
    fm = _blk_fm(p)
    # the internal rule steps by the constant its slope was formed with (dti_step: K*T in double when not a power of
    # two, so each increment is exactly the input's stored integer); an explicit type keeps dti_gain
    K = dti_gain(p) if isinstance(_named_type(p["OutDataTypeStr"]), tuple) else dti_step(p)
    word_gain = str(p.get("_DtiGain", "")) == "1"   # set by the graph gate _dti_gain_inside only
    if word_gain:
        gn_, gf_, _gw = dti_word_gain(p, it)
        K = gn_ * Fraction(2) ** (it[2] - frec - gf_) * (2 if dti_method(p) == "TR" else 1)
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)

    def q(x, rm, om):
        v = Fraction(x) / slope
        return _overflow_plain(_round_quot(v.numerator, v.denominator, rm), s, w, om)
    limit = p.get("LimitOutput") == "on"
    if limit:
        ul, ll = p["UpperSaturationLimit"], p["LowerSaturationLimit"]
        up = hi if ul.strip() in ("inf", "Inf") else q(float(ul), "Nearest", "Saturate")
        dn = lo if ll.strip() in ("-inf", "-Inf") else q(float(ll), "Nearest", "Saturate")

    def clamp(x):
        return max(dn, min(up, x)) if limit else x
    x = clamp(q(float(p["InitialCondition"]), DTI_IC_RM, "Saturate"))
    x0_int = x
    explicit = isinstance(_named_type(p["OutDataTypeStr"]), tuple)
    trial_gain = None
    if explicit and dti_explicit_refusal(p, it) is not None:
        if not os.environ.get("FXCORE_DTI_EXPLICIT_RECORD"):
            raise ValueError("Discrete-Time Integrator with an explicit output type: the gain quantisation is not "
                             "determined by the recorded data")
        # Historical recording-only approximation for configurations outside the accepted domain.
        us0, uw0, uf0, _ = h[0][0]
        G = frec + uw0 - uf0 - (1 if us0 else 0)
        gx = K * (Fraction(2) ** G)
        trial_gain = float(Fraction(_round_quot(gx.numerator, gx.denominator, "Nearest")) / (Fraction(2) ** G))
    meth = dti_method(p)
    # go on from the remembered state instead of from step 0 (never with the recording-only trial gain)
    sig = (repr(p), repr(case.get("hw"))) if trial_gain is None else None
    last = case["step"] - 1 if meth == "FE" else case["step"]   # the step whose overflows are this call's
    at = _dti_recall(case, h, sig, last) if sig else None
    opened = word_gain or str(p.get("_DtiOpen", "")) == "1"   # set by the graph gate _dti_pow2_inside only
    rmode = str(p.get("ExternalReset", "none"))
    ext = str(p.get("InitialConditionSource", "internal")) == "external"
    verified_backward = meth == "BE" and dti_explicit_euler(p, it, case.get("hw"))
    if (meth == "FE" or verified_backward or (meth == "BE" and not limit) or
            (meth == "TR" and (opened or not explicit) and not limit)) and \
            (rmode != "none" or ext):
        # recordings (25 designs, 25 / 25 bit-exact): Forward Euler with an external reset and /
        # or an external initial condition. The reset input (port 2 when present) triggers -- rising: from <= 0 to
        # > 0; falling: from > 0 to <= 0; either: both; level: non-zero, or a change from non-zero to zero; sampled
        # level: non-zero (the previous value starts at 0). On a trigger the state becomes the initial condition
        # (the external one at this step) before the output; then x += round(K u) as usual. The external initial
        # condition (the last port) is in the output type and sets the state at step 0.
        ri = 1 if rmode != "none" else None
        xi = (2 if ri else 1) if ext else None

        def trig(rp, r):
            if rmode == "rising":
                return rp <= 0 < r
            if rmode == "falling":
                return rp > 0 >= r
            if rmode == "either":
                return rp <= 0 < r or rp > 0 >= r
            if rmode == "level":
                return r != 0 or rp != 0
            return r != 0   # sampled level
        k0, x, rp = at or (0, None, 0)
        for k in range(k0, case["step"] + 1):
            if k == last and sig:
                _dti_remember(case, h, sig, k, x, rp)
            us, uw, uf, un = h[k][0]
            ic = h[k][xi][3] if ext else x0_int
            if x is None:
                x = h[0][xi][3] if ext else x0_int
            if ri is not None:
                r = h[k][ri][3]
                if trig(rp, r):
                    x = ic
                rp = r
            if k == case["step"] and meth == "FE":
                return _out(s, w, frec, x)
            if meth == "TR":
                # native grid DBE_1..4 (45 / 45 designs with a reset): after the trigger, y = x + h and x = y + h with
                # h = round(K/2 u / slope), as without a reset
                inc = K / 2 * Fraction(un) / (Fraction(2) ** uf) / slope
                ov = _overflow if k == case["step"] else _overflow_plain
                h_ = ov(_round_quot(inc.numerator, inc.denominator, fm["rm"]), s, w, fm["om"])
                y_ = ov(x + h_, s, w, fm["om"])
                if k == case["step"]:
                    if opened:   # the state update of this step: Simulink warns of an overflow there too
                        ov(y_ + h_, s, w, fm["om"])
                    return _out(s, w, frec, y_)
                x = ov(y_ + h_, s, w, fm["om"])
                continue
            inc = K * Fraction(un) / (Fraction(2) ** uf) / slope
            counted_step = case["step"] if meth == "BE" else case["step"] - 1
            ov = _overflow if k == counted_step else _overflow_plain
            x = ov(x + ov(_round_quot(inc.numerator, inc.denominator, fm["rm"]), s, w, fm["om"]), s, w, fm["om"])
        return _out(s, w, frec, x)
    if meth != "FE":
        # recordings (48 designs, 48 / 48 bit-exact): with h_k = round(K u_k / slope) (K/2 for
        # trapezoidal), Backward Euler x_k = clamp(x_{k-1} + h_k), y_k = x_k; Trapezoidal y_k = clamp(x_{k-1} + h_k),
        # x_k = clamp(y_k + h_k); x_{-1} = the initial condition
        if explicit and not verified_backward and not (opened and not limit):
            raise ValueError("Discrete-Time Integrator %s with an explicit output type is not recorded" % meth)
        Kh = K / 2 if meth == "TR" else K
        y = x
        k0, x, _rp = at or (0, x, 0)
        for k in range(k0, case["step"] + 1):
            if k == last and sig:
                _dti_remember(case, h, sig, k, x)
            us, uw, uf, un = h[k][0]
            inc = Kh * Fraction(un) / (Fraction(2) ** uf) / slope
            ov = _overflow if k == case["step"] else _overflow_plain
            inc_n = ov(_round_quot(inc.numerator, inc.denominator, fm["rm"]), s, w, fm["om"])
            if meth == "BE":
                x = y = clamp(ov(x + inc_n, s, w, fm["om"]))
            else:
                y = clamp(ov(x + inc_n, s, w, fm["om"]))
                x = clamp(ov(y + inc_n, s, w, fm["om"]))
        return _out(s, w, frec, y)
    # Convert input words to state units exactly until the block rounds the increment.
    increment_per_word = K / (Fraction(2) ** it[2]) / slope
    k0, x, _rp = at or (0, x, 0)
    for k in range(k0, case["step"]):
        if k == last and sig:
            _dti_remember(case, h, sig, k, x)
        us, uw, uf, un = h[k][0]
        if trial_gain is None:
            inc = un * increment_per_word
        else:
            inc = Fraction(trial_gain * math.ldexp(un, -uf)) / slope
        # the history up to the previous step is recomputed every step: only the newest update is this step's
        ov = _overflow if k == case["step"] - 1 else _overflow_plain
        inc_n = ov(_round_quot(inc.numerator, inc.denominator, fm["rm"]), s, w, fm["om"])
        x = clamp(ov(x + inc_n, s, w, fm["om"]))
    return _out(s, w, frec, x)


# ---------------------------------------------------------------- 1-D Lookup Table
def _vec(text):
    return [float(x) for x in str(text).strip().strip("[]").replace(",", " ").split()]


def _lut_type(text, default):
    if text.startswith("Inherit"):
        return default
    t = _named_type(text)
    return t


def lut_flat_fm(p, tt, fm):
    """Rounding of a table value taken as it is (Flat / Nearest) into the output type. recordings
: with a double table type, 'Simplest' rounds toward zero
    (table -1.7 into fixdt(1,16,0) gives -1); the other six modes and fixed-point table types are as the block says."""
    # (_blk_fm has already turned 'Simplest' into Floor: the block's own parameter is read here)
    if tt == "double" and p.get("RndMeth") == "Simplest" and p.get("InterpMethod") in ("Flat", "Nearest"):
        return dict(fm, rm="Zero")
    return fm


_SETUP_CACHE = {}   # the multirate path ran the table setup on every step


def _setup_key(name, p, types):
    return (name, tuple(sorted((k, v) for k, v in p.items() if isinstance(v, (str, int, float)))),
            tuple(tuple(t) if isinstance(t, (list, tuple)) else t for t in types))


def _memo_setup(name, fn, p, types):
    """A table block's setup (pure in its parameters and input types) computed once per (parameters, types) and
    handed out as fresh lists, so a caller that changes one cannot change the cached copy. 442 s -> fast for an
    HDL NCO's 4096-entry sine table on the multirate path (recorded)."""
    key = _setup_key(name, p, types)
    hit = _SETUP_CACHE.get(key)
    if hit is None:
        hit = fn(p, *types)
        if len(_SETUP_CACHE) > 512:
            _SETUP_CACHE.clear()
        _SETUP_CACHE[key] = hit
    def fresh(x):   # lists copied at every level (values are immutable Fractions / numbers)
        return [fresh(y) for y in x] if isinstance(x, list) else x
    return tuple(fresh(x) for x in hit)


def _lut_setup(p, it):
    """Quantised 1-D table: (breakpoints as Fractions, their type, table values as Fractions, output type,
    table type, raw breakpoints, raw table). it = input type (s, w, f)."""
    return _memo_setup("lut1d", _lut_setup_raw, p, (it,))


def _lut_setup_raw(p, it):
    table = _vec(p["Table"])
    if p["BreakpointsSpecification"] == "Even spacing":
        x0, dx = float(p["BreakpointsForDimension1FirstPoint"]), float(p["BreakpointsForDimension1Spacing"])
        bps = [x0 + k * dx for k in range(len(table))]
    else:
        bps = _vec(p["BreakpointsForDimension1"])
    if len(bps) != len(table) or len(table) < 2:
        raise ValueError("1-D Lookup Table: breakpoints and table need the same length (>= 2)")
    bt = _lut_type(p["BreakpointsForDimension1DataTypeStr"], tuple(it))
    ot = p["OutDataTypeStr"]
    if ot == _SAME_FIRST:
        out_t = tuple(it)
    elif ot.startswith("Inherit"):  # back propagation: the Outport's default (double) in the recordings
        out_t = "double"
    else:
        out_t = _named_type(ot)
    tt = _lut_type(p["TableDataTypeStr"], out_t)
    bq = [Fraction(_quant_param(b, *bt)) / (Fraction(2) ** bt[2]) for b in bps]
    if any(b1 <= b0 for b0, b1 in zip(bq, bq[1:])):
        raise ValueError("1-D Lookup Table: breakpoints must be strictly increasing in their data type %s" % (bt,))
    if tt == "double":
        tq = [Fraction(v) for v in table]
    else:
        tq = [Fraction(_quant_param(v, *tt)) / (Fraction(2) ** tt[2]) for v in table]
    return bq, bt, tq, out_t, tt, bps, table


LUT1D_TABLE_RM = None
LUT1D_DIFF_EXACT = True   # slope from the table values as stored (fixes 2 modules, breaks none; recordings)


_LUT_SPEED_DOMAIN = None


def _lut_speed_domain():
    """engine/lut_speed_domain.json: the exact (input type, TableDataTypeStr, OutDataTypeStr) tuples of recordings
    recordings where x86-64 Speed matched the Precision form on every recorded step."""
    global _LUT_SPEED_DOMAIN
    if _LUT_SPEED_DOMAIN is None:
        import json as _json
        import os as _os
        f = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "engine",
                          "lut_speed_domain.json")
        _LUT_SPEED_DOMAIN = {_json.dumps(t) for t in _json.load(open(f))} if _os.path.exists(f) else set()
    return _LUT_SPEED_DOMAIN


def lut1d_intermediate(p, out_t, tt, asic, in_t=None):
    """Intermediate type of the 1-D linear point-slope table as the arithmetic uses it.
    Explicit / 'Same as output': as written, on x86-64 widened to a native word 8/16/32 (recordings types
    350/350); ASIC/FPGA as written recordings. 'Inherit via internal rule' recordings, 116 of 118 modules,
    and the Fixed-Point Tool read-out; form first proposed by recordings): signed; with Wt, Ft the table type and
    F = 32 (UseLastTableValue on) or 31 (off): ASIC/FPGA Precision (Wt + 1 + F, Ft + F), ASIC/FPGA Speed (Wt + 1, Ft),
    x86-64 Precision (32, Ft + 31 - Wt). x86-64 Speed: the recorded rules below (K1, the signed 16- / 32-bit rule, the
    Precision-form tuples, rule IR), each on its recorded tuples only; an explicit fraction type with this rule is
    refused (not recorded)."""
    txt = str(p["IntermediateResultsDataTypeStr"])
    if "internal rule" not in txt:
        it = _lut_type(txt, out_t)
        if it != "double" and not asic:
            it = (it[0], _container32(it[1], (8, 16, 32)), it[2])
        return it
    if not str(p.get("FractionDataTypeStr", _INHERIT_RULE)).startswith("Inherit"):
        raise ValueError("intermediate type 'Inherit via internal rule' with an explicit fraction type is not recorded")
    if not isinstance(tt, tuple):
        raise ValueError("intermediate type 'Inherit via internal rule' with a double table type is not recorded")
    F = 32 if p.get("UseLastTableValue") == "on" else 31
    prio = p.get("InternalRulePriority", "Speed")
    if asic:
        return (1, tt[1] + 1 + F, tt[2] + F) if prio == "Precision" else (1, tt[1] + 1, tt[2])
    if prio == "Precision":
        if tt[1] > 32:
            # (recordings, A24-2d): a table word over 32 bits -- (32, Ft + 31 - Wt)
            # drops the table's low bits where Simulink stays exact; the rule there is not recorded
            raise ValueError("intermediate type 'Inherit via internal rule' on x86-64 with a table word of %d bits "
                             "(over 32) is not determined by the recorded data" % tt[1])
        return (1, 32, tt[2] + 31 - tt[1])
    import json as _json
    if lut1d_speed_exact_ok(p, in_t, tt, out_t):
        # recordings f2_W2a..h_ir with the earlier x86-64 Speed designs
        # (recordings sp, g235 ls, recordings I / S): a signed
        # input with a table of at most 15 bits keeps the slope product exact (F = Wt, so F + Wt + 1 <= 32; on signed inputs
        # the candidate rules coincide here), y0 + f * d is formed exactly and cast once into the
        # output -- an intermediate wide enough to hold it at the product's fraction Ft + Wt
        return (1, 64, tt[2] + tt[1])
    if lut1d_speed_signed_ok(p, in_t, tt):
        # recordings g235 ls_* , Speed paired with Precision) with
        # recordings I: x86-64 Speed with a signed 16- or 32-bit table takes the signed 32-bit
        # word with the table's fraction, one bit less where the table has 32 bits: fraction Ft + min(0, 31 - Wt)
        # (63 designs, Floor / Nearest / Zero, UseLastTableValue off / on: every step equal; the Precision form
        # (32, Ft + 31 - Wt) is 1 LSB off under Zero -- recordings
        return (1, 32, tt[2] + min(0, 31 - tt[1]))
    if in_t is not None and tt[1] <= 32 and p.get("UseLastTableValue", "off") == "off" and \
            str(p.get("RndMeth", "Floor")).strip() in ("Simplest", "Floor") and _json.dumps(
            [list(in_t), str(p.get("TableDataTypeStr", "")).strip(),
             str(p.get("OutDataTypeStr", "Inherit: Same as first input")).strip()]) in _lut_speed_domain():
        # recordings I (every input value of each recorded design): on x86-64 Speed takes the
        # Precision form for these exact tuples; elsewhere the recordings contradict every single form tried
        # (unsigned tables, an 8-bit table, sfix16_En10 into fixdt(1,20,14)) -- still refused there. UseLastTableValue
        # off only: the recording had it off; with it on the found 4 of 10 wrong.
        # RndMeth Simplest (the library default the recording ran with: dut_params) or Floor only: with Zero the
        # found 1-LSB differences recordings)
        return (1, 32, tt[2] + 31 - tt[1])
    if lut1d_speed_ir_ok(p, in_t, tt, out_t):
        # rule IR: with F the inherited fraction bits (Wt, raised to
        # 32 - max(Wt, C) with an unsigned input, lut1d_speed_ir_frac) a table of at most 15 bits keeps the slope
        # product exact (as K1 above); a 16-bit table takes the signed 32-bit word with the table's fraction, the
        # slope term of a falling segment of an unsigned table formed from the step's magnitude (lut1d_magnitude_slope)
        if tt[1] <= 15:
            return (1, 64, tt[2] + lut1d_speed_ir_frac(tt, in_t))
        return (1, 32, tt[2])
    if tt[0] == 0:
        # rule IR (above) fits every recorded unsigned-table design recordings B7 / B8, lut_remainders_
        # native sp_*, g235 ls_*, recordings lgI_*); no axis value was recorded crossed with the others,
        # so the tuples outside LUT1D_SPEED_IR stay refused
        raise ValueError("intermediate type 'Inherit via internal rule' with InternalRulePriority Speed on x86-64 and "
                         "an unsigned table type %s is answered for the recorded (input, table, output, RndMeth, "
                         "UseLastTableValue) tuples only; this one (input %s, output %s) is not recorded"
                         % (_tstr_short(tt), _tstr_short(in_t) if isinstance(in_t, tuple) else in_t,
                            _tstr_short(out_t) if isinstance(out_t, tuple) else out_t))
    raise ValueError("intermediate type 'Inherit via internal rule' with InternalRulePriority Speed on x86-64 is not "
                     "determined by the recorded data for table %s, output %s (recorded for signed 16-bit tables with "
                     "fraction 0, 8, 10..14, a 32-bit integer table (UseLastTableValue on: recorded tuples only) and the recorded "
                     "tuples of 8- to 15-bit tables)"
                     % (_tstr_short(tt), _tstr_short(out_t) if isinstance(out_t, tuple) else out_t))


# the recorded span of the x86-64 Speed rule for signed 16- / 32-bit tables recordings g235 ls_*,
# recordings I): inputs 8..16 bits, table fixdt(1,16,10..14) or fixdt(1,32,0), outputs as
# recorded, inherited breakpoint / fraction types, Clip, saturation off, Floor / Nearest / Zero
LUT1D_SPEED_SIGNED_OUTS = ("Inherit: Same as first input", "fixdt(1,16,8)", "fixdt(1,20,14)")
# recordings B1..B6, B9, B10 , every step equal to the same form): tables fixdt(1,16,8) /
# int16 crossed with outputs fixdt(1,16,12) / fixdt(1,32,16) (B1..B4), table and output fixdt(1,16,14) with an int16
# input under Nearest / Simplest (B5 / B6), unsigned inputs ufix16_En0 / ufix12_En4 (B9 / B10). Recorded with
# UseLastTableValue off only: the new table fractions and outputs are opened there only
LUT1D_SPEED_SIGNED_OUTS_ULT_OFF = ("fixdt(1,16,12)", "fixdt(1,32,16)", "fixdt(1,16,14)")
LUT1D_SPEED_SIGNED_FT16_ULT_OFF = (0, 8)


# the recorded (input, table, output, RndMeth, UseLastTableValue) tuples of the exact-product Speed rule (signed
# inputs, tables of 8..15 bits; every step of each equal to candidate K1): OPENINGS v2, only these
LUT1D_SPEED_EXACT = {
    ((1, 8, 4), (0, 8, 6), (1, 8, 4), 'Zero', 'off'),
    ((1, 8, 4), (0, 8, 6), (1, 16, 8), 'Floor', 'off'),
    ((1, 8, 4), (0, 8, 6), (1, 16, 8), 'Nearest', 'on'),
    ((1, 8, 4), (0, 8, 6), (1, 16, 8), 'Zero', 'off'),
    ((1, 8, 4), (0, 8, 6), (1, 20, 14), 'Nearest', 'off'),
    ((1, 8, 4), (0, 15, 13), (1, 32, 25), 'Floor', 'off'),
    ((1, 8, 4), (1, 8, 6), (1, 8, 4), 'Floor', 'on'),
    ((1, 8, 4), (1, 8, 6), (1, 8, 4), 'Simplest', 'off'),
    ((1, 8, 4), (1, 8, 6), (1, 16, 8), 'Floor', 'off'),
    ((1, 8, 4), (1, 8, 6), (1, 16, 8), 'Simplest', 'off'),
    ((1, 8, 4), (1, 8, 6), (1, 16, 8), 'Zero', 'off'),
    ((1, 8, 4), (1, 8, 6), (1, 20, 14), 'Simplest', 'off'),
    ((1, 8, 4), (1, 12, 8), (1, 16, 8), 'Floor', 'off'),
    ((1, 8, 4), (1, 12, 8), (1, 16, 8), 'Zero', 'off'),
    ((1, 8, 4), (1, 13, 11), (1, 16, 8), 'Nearest', 'off'),
    ((1, 8, 4), (1, 14, 12), (1, 16, 8), 'Nearest', 'off'),
    ((1, 8, 4), (1, 15, 13), (1, 32, 25), 'Zero', 'off'),
    ((1, 10, 8), (0, 8, 6), (1, 10, 8), 'Nearest', 'off'),
    ((1, 10, 8), (0, 8, 6), (1, 16, 8), 'Nearest', 'on'),
    ((1, 10, 8), (1, 8, 6), (1, 10, 8), 'Nearest', 'on'),
    ((1, 10, 8), (1, 8, 6), (1, 10, 8), 'Simplest', 'off'),
    ((1, 10, 8), (1, 8, 6), (1, 16, 8), 'Simplest', 'off'),
    ((1, 10, 8), (1, 8, 6), (1, 16, 8), 'Zero', 'off'),
    ((1, 10, 8), (1, 8, 6), (1, 20, 14), 'Floor', 'on'),
    ((1, 10, 8), (1, 8, 6), (1, 20, 14), 'Simplest', 'off'),
    ((1, 12, 6), (1, 8, 6), (1, 12, 6), 'Simplest', 'off'),
    ((1, 12, 6), (1, 8, 6), (1, 16, 8), 'Simplest', 'off'),
    ((1, 12, 6), (1, 8, 6), (1, 20, 14), 'Simplest', 'off'),
    ((1, 16, 8), (0, 8, 6), (1, 16, 8), 'Floor', 'off'),
    ((1, 16, 8), (0, 8, 6), (1, 16, 8), 'Nearest', 'on'),
    ((1, 16, 8), (0, 8, 6), (1, 16, 8), 'Zero', 'off'),
    ((1, 16, 8), (0, 8, 6), (1, 16, 8), 'Zero', 'on'),
    ((1, 16, 8), (1, 8, 6), (1, 16, 8), 'Floor', 'off'),
    ((1, 16, 8), (1, 8, 6), (1, 16, 8), 'Floor', 'on'),
    ((1, 16, 8), (1, 8, 6), (1, 16, 8), 'Simplest', 'off'),
    ((1, 16, 8), (1, 8, 6), (1, 16, 8), 'Zero', 'off'),
    ((1, 16, 8), (1, 8, 6), (1, 20, 14), 'Simplest', 'off'),
    ((1, 16, 8), (1, 12, 8), (1, 16, 8), 'Floor', 'off'),
    ((1, 16, 8), (1, 12, 8), (1, 16, 8), 'Zero', 'off'),
}


def lut1d_speed_exact_ok(p, in_t, tt, out_t):
    if not (isinstance(in_t, tuple) and isinstance(tt, tuple) and isinstance(out_t, tuple) and in_t[0] == 1):
        return False
    if (tuple(in_t), tuple(tt), tuple(out_t), str(p.get("RndMeth", "Floor")).strip(),
            str(p.get("UseLastTableValue", "off")).strip()) not in LUT1D_SPEED_EXACT:
        return False
    return str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "off" and \
        str(p.get("ExtrapMethod", "Clip")).strip() == "Clip" and \
        str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip() == _INHERIT_RULE and \
        str(p.get("BreakpointsForDimension1DataTypeStr", "Inherit: Same as corresponding input")).strip() == \
        "Inherit: Same as corresponding input"


# rule IR: the recorded (input, table, output, RndMeth, UseLastTableValue) tuples of x86-64 Speed with an internal-rule
# intermediate type outside K1 and the signed 16-bit rule (unsigned inputs, unsigned 16-bit tables;
# recordings B7 / B8, sp_02..27 inh, ls_*, lgI_*, f2_W2d / e / f / h_ir): every step of each equal to rule IR -- only
# these tuples
LUT1D_SPEED_IR = {
    ((0, 8, 4), (1, 8, 6), (1, 16, 8), 'Zero', 'off'),  # f2_W2e_ir
    ((0, 8, 4), (1, 8, 6), (1, 32, 18), 'Zero', 'off'),  # f2_W2f_ir
    ((0, 10, 10), (0, 8, 6), (0, 10, 10), 'Floor', 'off'),  # ls_06
    ((0, 10, 10), (0, 8, 6), (1, 16, 8), 'Floor', 'off'),  # sp_02
    ((0, 10, 10), (0, 8, 6), (1, 16, 8), 'Zero', 'off'),  # sp_03
    ((0, 10, 10), (0, 15, 13), (1, 32, 25), 'Floor', 'off'),  # f2_W2h_ir
    ((0, 10, 10), (0, 16, 8), (0, 10, 10), 'Simplest', 'off'),  # lgI_0_10_10_t0_16_8_0_S
    ((0, 10, 10), (0, 16, 8), (1, 16, 8), 'Floor', 'off'),  # ls_48 sp_08
    ((0, 10, 10), (0, 16, 8), (1, 16, 8), 'Simplest', 'off'),  # lgI_0_10_10_t0_16_8_1_S
    ((0, 10, 10), (0, 16, 8), (1, 16, 8), 'Zero', 'off'),  # sp_09
    ((0, 10, 10), (0, 16, 8), (1, 20, 14), 'Simplest', 'off'),  # lgI_0_10_10_t0_16_8_2_S
    ((0, 10, 10), (0, 16, 12), (0, 10, 10), 'Nearest', 'on'),  # ls_13
    ((0, 10, 10), (0, 16, 12), (1, 16, 8), 'Floor', 'off'),  # sp_14
    ((0, 10, 10), (0, 16, 12), (1, 16, 8), 'Zero', 'off'),  # sp_15
    ((0, 10, 10), (0, 16, 12), (1, 20, 14), 'Zero', 'on'),  # ls_41
    ((0, 10, 10), (1, 8, 6), (0, 10, 10), 'Simplest', 'off'),  # lgI_0_10_10_t1_8_6_0_S
    ((0, 10, 10), (1, 8, 6), (1, 16, 8), 'Floor', 'off'),  # sp_20
    ((0, 10, 10), (1, 8, 6), (1, 16, 8), 'Simplest', 'off'),  # lgI_0_10_10_t1_8_6_1_S
    ((0, 10, 10), (1, 8, 6), (1, 16, 8), 'Zero', 'off'),  # sp_21
    ((0, 10, 10), (1, 8, 6), (1, 20, 14), 'Nearest', 'on'),  # ls_31
    ((0, 10, 10), (1, 8, 6), (1, 20, 14), 'Simplest', 'off'),  # lgI_0_10_10_t1_8_6_2_S
    ((0, 10, 10), (1, 12, 8), (0, 10, 10), 'Nearest', 'off'),  # ls_34
    ((0, 10, 10), (1, 12, 8), (1, 16, 8), 'Floor', 'off'),  # sp_26
    ((0, 10, 10), (1, 12, 8), (1, 16, 8), 'Floor', 'on'),  # ls_03
    ((0, 10, 10), (1, 12, 8), (1, 16, 8), 'Zero', 'off'),  # sp_27
    ((0, 10, 10), (1, 12, 8), (1, 20, 14), 'Nearest', 'on'),  # ls_01
    ((0, 10, 10), (1, 15, 13), (1, 32, 25), 'Zero', 'off'),  # f2_W2d_ir
    ((1, 8, 4), (0, 16, 8), (1, 8, 4), 'Simplest', 'off'),  # lgI_1_8_4_t0_16_8_0_S
    ((1, 8, 4), (0, 16, 8), (1, 16, 8), 'Floor', 'off'),  # ls_18 sp_06
    ((1, 8, 4), (0, 16, 8), (1, 16, 8), 'Simplest', 'off'),  # lgI_1_8_4_t0_16_8_1_S
    ((1, 8, 4), (0, 16, 8), (1, 16, 8), 'Zero', 'off'),  # sp_07
    ((1, 8, 4), (0, 16, 8), (1, 20, 14), 'Simplest', 'off'),  # lgI_1_8_4_t0_16_8_2_S
    ((1, 8, 4), (0, 16, 12), (1, 16, 8), 'Floor', 'off'),  # sp_12
    ((1, 8, 4), (0, 16, 12), (1, 16, 8), 'Zero', 'off'),  # sp_13
    ((1, 8, 4), (0, 16, 12), (1, 20, 14), 'Floor', 'off'),  # ls_24
    ((1, 10, 8), (0, 16, 8), (1, 10, 8), 'Nearest', 'off'),  # ls_28
    ((1, 10, 8), (0, 16, 8), (1, 10, 8), 'Simplest', 'off'),  # lgI_1_10_8_t0_16_8_0_S
    ((1, 10, 8), (0, 16, 8), (1, 16, 8), 'Simplest', 'off'),  # lgI_1_10_8_t0_16_8_1_S
    ((1, 10, 8), (0, 16, 8), (1, 20, 14), 'Floor', 'on'),  # ls_33
    ((1, 10, 8), (0, 16, 8), (1, 20, 14), 'Simplest', 'off'),  # lgI_1_10_8_t0_16_8_2_S
    ((1, 10, 8), (0, 16, 12), (1, 20, 14), 'Floor', 'off'),  # ls_30
    ((1, 12, 6), (0, 16, 8), (1, 12, 6), 'Simplest', 'off'),  # lgI_1_12_6_t0_16_8_0_S
    ((1, 12, 6), (0, 16, 8), (1, 16, 8), 'Simplest', 'off'),  # lgI_1_12_6_t0_16_8_1_S
    ((1, 12, 6), (0, 16, 8), (1, 20, 14), 'Simplest', 'off'),  # lgI_1_12_6_t0_16_8_2_S
    ((1, 16, 8), (0, 16, 8), (1, 16, 8), 'Floor', 'off'),  # sp_10
    ((1, 16, 8), (0, 16, 8), (1, 16, 8), 'Simplest', 'off'),  # lgI_1_16_8_t0_16_8_0_S lgI_1_16_8_t0_16_8_1_S
    ((1, 16, 8), (0, 16, 8), (1, 16, 8), 'Zero', 'off'),  # sp_11
    ((1, 16, 8), (0, 16, 8), (1, 20, 14), 'Nearest', 'off'),  # ls_16
    ((1, 16, 8), (0, 16, 8), (1, 20, 14), 'Simplest', 'off'),  # lgI_1_16_8_t0_16_8_2_S
    ((1, 16, 8), (0, 16, 12), (1, 16, 8), 'Floor', 'off'),  # ls_00 sp_16
    ((1, 16, 8), (0, 16, 12), (1, 16, 8), 'Zero', 'off'),  # sp_17
    ((1, 16, 8), (0, 16, 12), (1, 16, 8), 'Zero', 'on'),  # ls_47
    ((1, 16, 8), (0, 16, 12), (1, 20, 14), 'Zero', 'off'),  # ls_20
    ((1, 16, 10), (0, 8, 0), (0, 8, 0), 'Floor', 'off'),  # B7
    ((1, 16, 10), (0, 16, 8), (0, 16, 8), 'Floor', 'off'),  # B8
    # recordings A1..A5 around B8, B0..B5 around the sp_02 types
    ((1, 16, 10), (0, 16, 8), (0, 16, 8), 'Nearest', 'off'),  # A1
    ((1, 16, 10), (0, 16, 8), (0, 16, 8), 'Floor', 'on'),  # A2
    ((1, 16, 10), (0, 16, 8), (0, 16, 8), 'Nearest', 'on'),  # A3
    ((1, 16, 10), (0, 16, 12), (0, 16, 8), 'Floor', 'off'),  # A4
    ((0, 16, 10), (0, 16, 12), (0, 16, 8), 'Floor', 'off'),  # A5
    ((0, 10, 10), (0, 8, 6), (1, 16, 8), 'Nearest', 'off'),  # B1
    ((0, 10, 10), (1, 12, 8), (1, 16, 8), 'Nearest', 'off'),  # B3
    ((0, 8, 4), (0, 8, 6), (1, 16, 8), 'Floor', 'off'),  # B4
    ((0, 8, 4), (0, 8, 6), (1, 16, 8), 'Floor', 'on'),  # B5
}
# The two 2 x 2 crossings once generalised here (A: RndMeth x UseLastTableValue around B8; B: table x RndMeth around
# sp_02) are kept as their recorded tuples only: a crossing on one (input, table, output) triple does not record the
# same crossing on another. Native recordings add the Nearest on / off tuples of sfix16_En8 / ufix16_En12 / sfix16_En8.
LUT1D_SPEED_IR |= {
    ((1, 16, 8), (0, 16, 12), (1, 16, 8), 'Nearest', 'on'),   # native recording rule_IR (3 words)
    ((1, 16, 8), (0, 16, 12), (1, 16, 8), 'Nearest', 'off'),  # native recording IR_nearest_off (3 words)
}


def _lut1d_speed_ir_span_ok(key):
    """ rule IR outside its recorded tuples: an unsigned table of 6
    to 31 bits (fraction 0 .. word), an input of 4 to 32 bits (fraction 0 .. word), an output fixdt of 4 to 32 bits
    (fraction 0 .. word + 8) or 'Same as first input', every RndMeth, UseLastTableValue on / off. Native: LUT1DIR_1 (512),
    the public 1-D sets (101), L1U (18), IRH (14), and unseen check of IR170 / IR170C (344 of 344). Out: an
    unsigned input of at most 8 bits with a table of at most 8 bits -- four native designs there (IRH_15 .. 18) fit
    no single fraction width; and tables of 20, 26 and 29 bits, for which there is no native record."""
    in_t, tt, out_t, rnd, ult = key
    if not (tt[0] == 0 and 6 <= tt[1] <= 31 and tt[1] not in (20, 26, 29) and 0 <= tt[2] <= tt[1]) or \
            not (4 <= in_t[1] <= 32 and 0 <= in_t[2] <= in_t[1]) or \
            (in_t[0] == 0 and in_t[1] <= 8 and tt[1] <= 8):
        return False
    if tuple(out_t) != tuple(in_t) and not (4 <= out_t[1] <= 32 and 0 <= out_t[2] <= out_t[1] + 8):
        return False
    return rnd in ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest") and ult in ("on", "off")


def _lut1d_speed_ir_key_ok(key):
    return key in LUT1D_SPEED_IR or _lut1d_speed_ir_span_ok(key)


def lut1d_speed_ir_ok(p, in_t, tt, out_t):
    if not (isinstance(in_t, tuple) and isinstance(tt, tuple) and isinstance(out_t, tuple)):
        return False
    if str(p.get("InternalRulePriority", "Speed")).strip() != "Speed" or \
            "internal rule" not in str(p.get("IntermediateResultsDataTypeStr", "")):
        return False
    if not _lut1d_speed_ir_key_ok((tuple(in_t), tuple(tt), tuple(out_t), str(p.get("RndMeth", "Floor")).strip(),
                                   str(p.get("UseLastTableValue", "off")).strip())):
        return False
    #
    return str(p.get("SaturateOnIntegerOverflow", "off")).strip() in (("off", "on") if tt[0] == 0 else ("off",)) and \
        str(p.get("ExtrapMethod", "Clip")).strip() == "Clip" and \
        str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip() == _INHERIT_RULE and \
        str(p.get("BreakpointsForDimension1DataTypeStr", "Inherit: Same as corresponding input")).strip() == \
        "Inherit: Same as corresponding input"


def lut1d_speed_ir_frac(tt, in_t):
    """Rule IR: the inherited fraction bits F -- Wt, with an unsigned input (the breakpoints inherit its type) raised
    to 32 - max(Wt, C), C the input's container width 8 / 16 / 32 (the floor of recordings; with
    F = Wt the unsigned-input designs of LUT1D_SPEED_IR with 8- to 15-bit tables miss steps)."""
    if in_t[0] == 0:
        C = 8 if in_t[1] <= 8 else 16 if in_t[1] <= 16 else 32
        # an 8-bit container with a table of 9 to 15 bits: one bit less (native LUT1DIR_1 r019 / r105 / r494,
        # IRH 10 of 10, and 36 of 36 unseen designs of IR170 / IR170C); no recorded tuple above is of this kind
        base = LUT1D_UNSIGNED_FLOOR_BASE - (1 if C == 8 and 9 <= tt[1] <= 15 else 0)
        return max(tt[1], base - max(tt[1], C))
    return tt[1]


# a 32-bit integer table with UseLastTableValue on recordings ls_15 / 29 / 43, recordings
# C1..C4): the same intermediate (1, 32, Ft - 1) and magnitude term, but the fraction keeps 31 bits (fixdt(0,31,31)),
# not 32 -- with 32 bits every one of the 7 misses 28..495 steps; 31 matches every step of all 7. No 2 x 2 crosses an
# axis there (RndMeth Floor x Zero only with table values, not types): the recorded (input, output, RndMeth) only
LUT1D_SPEED_32_ULT_ON = {
    ((1, 10, 8), "fixdt(1,20,14)", "Floor"),   # ls_15, C1, C3
    ((1, 10, 8), "fixdt(1,20,14)", "Zero"),    # C2, C4
    ((1, 10, 8), "Inherit: Same as first input", "Zero"),   # ls_29
    ((1, 8, 4), "fixdt(1,20,14)", "Nearest"),  # ls_43
}


def lut1d_speed_32_ult_on(p, in_t, tt):
    return isinstance(in_t, tuple) and isinstance(tt, tuple) and tuple(tt) == (1, 32, 0) and \
        str(p.get("UseLastTableValue", "off")).strip() == "on" and \
        "internal rule" in str(p.get("IntermediateResultsDataTypeStr", "")) and \
        str(p.get("InternalRulePriority", "Speed")).strip() == "Speed" and \
        (tuple(in_t), str(p.get("OutDataTypeStr", "Inherit: Same as first input")).strip(),
         str(p.get("RndMeth", "Floor")).strip()) in LUT1D_SPEED_32_ULT_ON


# the 66 public native designs (lut2d_grid, lut_unsigned_floor) the parent refuses, as
# (input, table, output, RndMeth, SaturateOnIntegerOverflow, UseLastTableValue): x86-64 Speed takes the intermediate
# (1, 32, Ft + min(0, 31 - Wt)) there. Nothing between or around them is taken
LUT1D_SPEED_SIGNED_RECORDED = frozenset([
    ((0, 6, 2), (1, 32, 16), (1, 32, 16), 'Zero', 'off', 'off'),
    ((0, 7, 0), (1, 16, 12), (1, 16, 12), 'Simplest', 'off', 'on'),
    ((0, 7, 7), (1, 16, 0), (1, 17, 13), 'Round', 'off', 'on'),
    ((0, 8, 0), (1, 16, 4), (1, 27, 4), 'Nearest', 'off', 'on'),
    ((0, 8, 0), (1, 32, 16), (1, 32, 16), 'Convergent', 'off', 'off'),
    ((0, 8, 2), (1, 16, 0), (0, 8, 2), 'Round', 'on', 'on'),
    ((0, 8, 4), (1, 16, 0), (1, 12, 13), 'Simplest', 'off', 'on'),
    ((0, 8, 4), (1, 16, 12), (0, 16, 0), 'Convergent', 'off', 'off'),
    ((0, 8, 4), (1, 16, 12), (1, 16, 4), 'Zero', 'on', 'off'),
    ((0, 8, 5), (1, 21, 17), (0, 27, 27), 'Floor', 'off', 'off'),
    ((0, 10, 3), (1, 16, 0), (1, 16, 0), 'Floor', 'on', 'on'),
    ((0, 10, 6), (1, 16, 14), (0, 10, 6), 'Convergent', 'off', 'off'),
    ((0, 10, 8), (1, 16, 0), (0, 16, 0), 'Nearest', 'on', 'off'),
    ((0, 10, 8), (1, 16, 0), (1, 12, 6), 'Convergent', 'on', 'off'),
    ((0, 10, 8), (1, 32, 16), (1, 32, 16), 'Zero', 'on', 'off'),
    ((0, 12, 6), (1, 16, 0), (0, 8, 0), 'Zero', 'off', 'off'),
    ((0, 15, 4), (1, 30, 0), (1, 8, 4), 'Round', 'off', 'off'),
    ((0, 16, 8), (1, 16, 0), (1, 12, 6), 'Round', 'off', 'off'),
    ((0, 16, 8), (1, 16, 8), (1, 8, 0), 'Floor', 'on', 'off'),
    ((0, 16, 8), (1, 16, 14), (0, 16, 8), 'Round', 'off', 'off'),
    ((0, 16, 10), (1, 16, 12), (1, 32, 16), 'Round', 'on', 'off'),
    ((0, 16, 12), (1, 16, 0), (1, 16, 4), 'Zero', 'on', 'off'),
    ((0, 16, 12), (1, 16, 8), (1, 32, 16), 'Simplest', 'on', 'off'),
    ((0, 17, 7), (1, 22, 3), (0, 17, 7), 'Nearest', 'off', 'off'),
    ((0, 18, 3), (1, 16, 8), (0, 26, 6), 'Round', 'off', 'on'),
    ((1, 8, 0), (1, 16, 0), (1, 16, 0), 'Convergent', 'off', 'off'),
    ((1, 8, 0), (1, 16, 8), (1, 16, 8), 'Round', 'off', 'off'),
    ((1, 8, 0), (1, 16, 12), (0, 30, 13), 'Round', 'on', 'on'),
    ((1, 8, 0), (1, 16, 12), (1, 16, 12), 'Simplest', 'off', 'on'),
    ((1, 8, 0), (1, 32, 20), (0, 32, 15), 'Floor', 'off', 'off'),
    ((1, 8, 1), (1, 16, 12), (0, 16, 12), 'Ceiling', 'off', 'on'),
    ((1, 8, 2), (1, 16, 12), (0, 8, 4), 'Zero', 'on', 'off'),
    ((1, 8, 4), (1, 22, 18), (1, 8, 0), 'Zero', 'on', 'off'),
    ((1, 10, 4), (1, 16, 4), (0, 32, 13), 'Floor', 'on', 'off'),
    ((1, 10, 4), (1, 16, 8), (1, 10, 4), 'Ceiling', 'off', 'off'),
    ((1, 10, 4), (1, 16, 8), (1, 16, 8), 'Convergent', 'off', 'off'),
    ((1, 11, 5), (1, 16, 8), (1, 16, 4), 'Zero', 'on', 'on'),
    ((1, 12, 5), (1, 20, 15), (0, 18, 13), 'Nearest', 'on', 'off'),
    ((1, 12, 6), (1, 16, 12), (0, 8, 0), 'Floor', 'on', 'off'),
    ((1, 12, 6), (1, 16, 12), (1, 16, 8), 'Ceiling', 'on', 'off'),
    ((1, 13, 7), (1, 16, 4), (1, 24, 15), 'Round', 'on', 'on'),
    ((1, 14, 2), (1, 16, 4), (1, 16, 4), 'Round', 'on', 'on'),
    ((1, 14, 7), (1, 16, 8), (0, 16, 0), 'Zero', 'on', 'off'),
    ((1, 16, 0), (1, 16, 0), (1, 16, 0), 'Floor', 'on', 'on'),
    ((1, 16, 0), (1, 16, 0), (1, 16, 0), 'Round', 'on', 'off'),
    ((1, 16, 0), (1, 16, 2), (1, 16, 4), 'Simplest', 'on', 'off'),
    ((1, 16, 4), (1, 16, 4), (1, 16, 4), 'Floor', 'off', 'off'),
    ((1, 16, 4), (1, 16, 4), (1, 16, 4), 'Simplest', 'off', 'off'),
    ((1, 16, 4), (1, 16, 4), (1, 16, 4), 'Simplest', 'on', 'off'),
    ((1, 16, 5), (1, 16, 5), (1, 16, 5), 'Floor', 'off', 'off'),
    ((1, 16, 8), (1, 16, 8), (0, 16, 8), 'Round', 'off', 'off'),
    ((1, 16, 8), (1, 16, 8), (1, 16, 8), 'Nearest', 'on', 'on'),
    ((1, 16, 8), (1, 16, 12), (0, 16, 8), 'Simplest', 'off', 'off'),
    ((1, 16, 8), (1, 16, 12), (1, 16, 8), 'Convergent', 'on', 'off'),
    ((1, 16, 8), (1, 16, 12), (1, 16, 8), 'Floor', 'on', 'off'),
    ((1, 16, 8), (1, 26, 24), (1, 16, 8), 'Convergent', 'off', 'off'),
    ((1, 16, 12), (1, 16, 8), (1, 16, 4), 'Zero', 'off', 'off'),
    ((1, 16, 12), (1, 16, 12), (1, 16, 12), 'Round', 'on', 'off'),
    ((1, 16, 14), (1, 16, 14), (1, 16, 14), 'Convergent', 'on', 'on'),
    ((1, 16, 14), (1, 16, 14), (1, 16, 14), 'Nearest', 'on', 'on'),
    ((1, 16, 14), (1, 17, 11), (0, 16, 12), 'Ceiling', 'off', 'off'),
    ((1, 17, 4), (1, 17, 4), (1, 17, 4), 'Zero', 'off', 'off'),
    ((1, 19, 14), (1, 32, 16), (1, 8, 0), 'Round', 'off', 'off'),
    ((1, 20, 0), (1, 25, 22), (1, 25, 22), 'Round', 'on', 'off'),
    ((1, 32, 16), (1, 16, 0), (0, 16, 0), 'Ceiling', 'on', 'off'),
    ((1, 32, 16), (1, 16, 12), (1, 12, 6), 'Nearest', 'off', 'off'),
])


def lut1d_speed_signed_ok(p, in_t, tt):
    """The signed-table domain of the x86-64 Speed rule: the recorded span below, or one of the 66 configurations above."""
    if _lut1d_speed_signed_span(p, in_t, tt):
        return True
    if not (isinstance(in_t, tuple) and isinstance(tt, tuple)):
        return False
    ots = str(p.get("OutDataTypeStr", "Inherit: Same as first input")).strip()
    ot = tuple(in_t) if ots == "Inherit: Same as first input" else _named_type(ots)
    return isinstance(ot, tuple) and \
        (tuple(in_t), tuple(tt), tuple(ot), str(p.get("RndMeth", "Floor")).strip(),
         str(p.get("SaturateOnIntegerOverflow", "off")).strip(),
         str(p.get("UseLastTableValue", "off")).strip()) in LUT1D_SPEED_SIGNED_RECORDED and \
        str(p.get("ExtrapMethod", "Clip")).strip() == "Clip" and \
        str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip() == _INHERIT_RULE and \
        str(p.get("BreakpointsForDimension1DataTypeStr", "Inherit: Same as corresponding input")).strip() == \
        "Inherit: Same as corresponding input"


def _lut1d_speed_signed_span(p, in_t, tt):
    if not (isinstance(in_t, tuple) and isinstance(tt, tuple) and tt[0] == 1):
        return False
    ult_off = str(p.get("UseLastTableValue", "off")).strip() == "off"
    if not ((tt[1] == 16 and (10 <= tt[2] <= 14 or (tt[2] in LUT1D_SPEED_SIGNED_FT16_ULT_OFF and ult_off))) or
            (tt[1] == 32 and tt[2] == 0 and (ult_off or lut1d_speed_32_ult_on(p, in_t, tt)))):
        return False
    if not (8 <= in_t[1] <= 16 and 0 <= in_t[2] <= in_t[1]):
        return False
    ots = str(p.get("OutDataTypeStr", "Inherit: Same as first input")).strip()
    return (ots in LUT1D_SPEED_SIGNED_OUTS or (ots in LUT1D_SPEED_SIGNED_OUTS_ULT_OFF and ult_off)) and \
        str(p.get("RndMeth", "Floor")).strip() in ("Floor", "Nearest", "Zero", "Simplest") and \
        str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "off" and \
        str(p.get("ExtrapMethod", "Clip")).strip() == "Clip" and \
        str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip() == _INHERIT_RULE and \
        str(p.get("BreakpointsForDimension1DataTypeStr", "Inherit: Same as corresponding input")).strip() == \
        "Inherit: Same as corresponding input"


LUT1D_UNSIGNED_FLOOR_BASE = 32   # recordings: P >= 32 - max(Wt, C) with unsigned breakpoints
# the recorded unsigned-table designs (inherited breakpoints) where the floor question arises: recordings
# sp_02 x32 and recordings lgU_0_8_4_b0 / lgU_0_12_6_b0 (P = F, every step equal)
LUT1D_UNSIGNED_TABLE_TUPLES = frozenset([
    ((0, 10, 10), (0, 8, 6), (1, 32, 6), (1, 16, 8), "Floor"),
    ((0, 8, 4), (0, 10, 8), (1, 32, 10), (1, 24, 10), "Simplest"),
    ((0, 12, 6), (0, 10, 8), (1, 32, 10), (1, 24, 10), "Simplest"),
])


# 1-D Lookup Tables of this combination (see lut1d_inherited_fraction) are not supported yet; the marker text is
# stable. Unset (None): such a configuration raises ValueError at once; set to a list by an entry point that refuses it
# only where the answer is given: the hit is appended as [where, message] and the computation goes on unchanged. A
# context variable: each call (thread / context) has its own record, nothing is shared between calls
LUT1D_UNSUPPORTED_MARK = "this combination is not supported yet"
LUT1D_UNSUPPORTED_HITS = contextvars.ContextVar("lut1d_unsupported_hits", default=None)

# A local plan for the per-sample 1-D lookup kernel (_blk_lut1d). Unset (None, the default): every sample sets up its
# table and resolves its inherited fraction type from scratch. Set to a block's own dict by the engine's per-step kernel
# of a 1-D Lookup Table whose table and breakpoints are dialog parameters (engine/fxgraph_lib.py _FxKernel: Python
# runs, Python diagnostics and the C diagnostics replay alike; emptied at every reset): the table setup and the
# inherited fraction type are then computed once and reused while the parameters, the input type, the intermediate /
# table / output / breakpoint types and the hardware stay the same, and computed again when any of them changes. Both
# are pure in those inputs. Every sample still runs its own interpolation, rounding, clipping, overflow callbacks and
# step refusals, and a deferred unsupported-lookup notification (LUT1D_UNSUPPORTED_HITS) is recorded again on every
# sample that records it. The plan also keeps whether its breakpoint list is strictly increasing Fractions, checked
# once per list: then each sample finds its interval by binary search (_lut1d_planned_interval, the same index as the
# linear scan), otherwise by the linear scan.
LUT1D_PLAN = contextvars.ContextVar("lut1d_plan", default=None)


# 1-D linear point-slope, inherited fraction type, ASIC/FPGA, intermediate type inherited Same as output and equal to the
# table type, saturation on, a step between neighbouring table values outside the intermediate type: the tuples
# (intermediate signed, InternalRulePriority, UseLastTableValue, RndMeth) the recordings separate from the candidate
# rules (golden lut_inh/blocks_lut_inh_asic_dev, asic_fpga/blocks_asic_lut1d_dev): the fraction type (word / fraction
# one or two bits off, 32-bit words with 30..32 fraction bits, unquantised) and the slope term (saturated to the
# intermediate type, or the falling term from the magnitude) are each contradicted by native rows of the same
# (signed, priority, UseLastTableValue) group. Unsigned intermediate types: the fraction type is separated for Speed
# with UseLastTableValue off (Ceiling / Floor / Simplest recorded); the slope term of a falling segment is not -- the
# recorded designs differ from the rule there (a review found 71 recorded steps that differ: every one is on a
# falling segment with a fraction above 0, every step elsewhere equals the rule), so such a step stops the run (lut1d_asic_sat_fall_stop).
# Also answered on their recorded tuples, every recorded word equal to the rule: (unsigned, Precision, on, Floor)
# (8301/8, 8902/8; the falling steps with a fraction above 0 stop as above -- 7 of those 71 steps) and (signed, Precision,
# off, Zero) (8311/1, 64 words); with a table type other than the intermediate type LUT1D_ASIC_SAT_TT_TUPLES (8319/5).
LUT1D_ASIC_SAT_STEP_TUPLES = {
    (1, "Precision", "on", "Ceiling"), (1, "Precision", "on", "Floor"), (1, "Precision", "on", "Round"),
    (1, "Precision", "off", "Zero"), (1, "Speed", "off", "Ceiling"), (1, "Speed", "off", "Zero"),
    (0, "Speed", "off", "Ceiling"), (0, "Speed", "off", "Floor"), (0, "Speed", "off", "Simplest"),
    (0, "Precision", "on", "Floor")}
# with saturation on and a table type other than the "Same as output" intermediate type: the recorded (table,
# intermediate, signed, priority, UseLastTableValue, rounding) tuples whose native rows all equal the rule
LUT1D_ASIC_SAT_TT_TUPLES = {((1, 19, 14), (1, 8, 8), 1, "Speed", "off", "Ceiling")}

LUT1D_ASIC_SAT_FALL_MSG = ("1-D Lookup Table on ASIC/FPGA with an inherited unsigned intermediate type %s, "
                           "SaturateOnIntegerOverflow on and a table step outside that type: the input lies on a "
                           "falling segment with a fraction above 0; the recorded designs show that Simulink does not "
                           "saturate the slope term to 0 there (recorded counterexamples) and its rule there is not determined by "
                           "the recorded data")


def lut1d_asic_sat_step_why(p, it, tt, asic):
    """The reason lut1d_inherited_fraction refuses a step-overflow table with saturation on and an inherited
    intermediate type on ASIC/FPGA (None: not refused here). Refused: an intermediate type other than Inherit: Same as
    output, a table type other than the intermediate type, words over 32 bits, and (signed, priority,
    UseLastTableValue, rounding) outside LUT1D_ASIC_SAT_STEP_TUPLES (e.g. Precision with UseLastTableValue off: no
    recorded row separates the fraction type there). Answered unsigned tuples stop at a falling segment with a
    fraction above 0 (lut1d_asic_sat_fall_stop)."""
    if not asic or not str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).startswith("Inherit"):
        return None
    if str(p.get("IntermediateResultsDataTypeStr")).strip() != "Inherit: Same as output":
        return "an intermediate type %r (recorded: Inherit: Same as output)" % p.get("IntermediateResultsDataTypeStr")
    key = (it[0], str(p.get("InternalRulePriority", "Speed")).strip(), str(p.get("UseLastTableValue", "off")).strip(),
           str(p.get("RndMeth", "Floor")).strip())
    if tuple(tt) != tuple(it) and (tuple(tt), tuple(it)) + key in LUT1D_ASIC_SAT_TT_TUPLES:
        return None
    if tuple(tt) != tuple(it) or it[1] > 32:
        return ("table type %s, intermediate type %s with %s rounding (recorded: the table type equal to the "
                "intermediate type, at most 32 bits, or the recorded tuples of another table type: %s)"
                % (_tstr_short(tt), _tstr_short(it), key[3],
                   "; ".join("table %s, intermediate %s, %s" % (_tstr_short(a), _tstr_short(b), r[3])
                             for a, b, *r in sorted(LUT1D_ASIC_SAT_TT_TUPLES))))
    if key not in LUT1D_ASIC_SAT_STEP_TUPLES:
        return ("(%s intermediate, InternalRulePriority %s, UseLastTableValue %s, %s rounding) (no recorded rows "
                "separate the rule there)" % (("signed" if key[0] else "unsigned",) + key[1:]))
    return None


def lut1d_asic_sat_fall_stop(p, tq, it, tt, asic):
    """True where a run must stop at a falling segment with a fraction above 0 (LutUnrecorded at that step; the C
    core hands such a step back to the Python path): ASIC/FPGA, an inherited unsigned intermediate type, a step
    between neighbouring table values outside it, SaturateOnIntegerOverflow on, a tuple lut1d_asic_sat_step_why
    answers. Every other step of such a table follows the rule (recorded designs equal there)."""
    if not (asic and isinstance(it, tuple) and isinstance(tt, tuple) and it[0] == 0
            and p.get("SaturateOnIntegerOverflow", "off") == "on"
            and str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).startswith("Inherit")
            and str(p.get("FractionDataTypeStr", _INHERIT_RULE)).startswith("Inherit")):
        return False
    hi = (Fraction(2) ** it[1] - 1) / (Fraction(2) ** it[2])
    if all(0 <= b - a <= hi for a, b in zip(tq, tq[1:])):
        return False
    return lut1d_asic_sat_step_why(p, it, tt, asic) is None


# The raised unsigned-breakpoint floor inside the classes a review found wrong (Fi < Ft, Wt > Wi, an 8-bit input with
# a 9..15-bit table): the recorded designs whose every word equals the floor rule -- (input, table, intermediate,
# output type, RndMeth, UseLastTableValue, saturation). None shares a tuple with the review's counterexamples
# (a test fi_frac_lt_table_frac, in8_table12, table_wl_gt_input_wl) or its residuals (residual_1 .. 5).
LUT1D_FLOOR_SETTLED_TUPLES = frozenset([
    ((0, 10, 8), (1, 16, 12), (1, 8, 0), (1, 8, 0), "Simplest", "off", "off"),   # l1_0079 (48 words)
    ((0, 8, 0), (1, 12, 6), (1, 8, 0), (1, 8, 0), "Nearest", "off", "off"),      # l1_0552
    ((0, 12, 6), (1, 12, 6), (1, 16, 4), (1, 16, 4), "Simplest", "off", "on"),   # l1_0737
    ((0, 8, 0), (1, 12, 2), (1, 16, 4), (1, 16, 4), "Floor", "off", "off"),      # lut_a24_unsigned_ult a1_u8_t12_floor
    ((0, 8, 0), (1, 12, 2), (1, 16, 4), (1, 16, 4), "Nearest", "off", "off"),    # a1_u8_t12_nearest (all 256 inputs)
    ((0, 8, 0), (1, 8, 1), (1, 16, 0), (1, 16, 0), "Nearest", "off", "off"),     # recorded probe lut_edge0
    ((0, 8, 0), (1, 9, 2), (1, 16, 2), (1, 16, 2), "Floor", "off", "off"),       # recorded probe lut_edge2
])
# floor-settled tuples whose recording does not tell the fraction length apart (lut_edge0: F = 8..32 fit; lut_edge2:
# F = 10..32): answered for the recorded table and breakpoints only
LUT1D_FLOOR_SETTLED_SCOPE = {
    ((0, 8, 0), (1, 8, 1), (1, 16, 0), (1, 16, 0), "Nearest", "off", "off"): ((-1.5, 3.5), (0.0, 251.0)),
    ((0, 8, 0), (1, 9, 2), (1, 16, 2), (1, 16, 2), "Floor", "off", "off"): ((-1.5, 3.5), (0.0, 251.0)),
}


# 1-D, unsigned breakpoints on the host, table and intermediate words of 29..31 bits together, input in an 8-bit
# container: the recorded tuples (input, table, intermediate, output, RndMeth, UseLastTableValue, saturation) and the
# fraction length F the recordings fix. Native recordings floor_span_w13 / w14 / w15 (16 designs each, 64 steps, every
# tie x * 2^F mod d observed): F = 15 is the only F in 8..34 that matches every word for all three table widths --
# neither the floor 32 - max(Wt, C) (19 / 18 / 17) nor Wt + Fi - Ft (12 / 13 / 14). Further recordings fit F = 20, 16
# and 13 on other type tuples. No rule over other types is derived from them: the band is answered on these tuples
# only, and this check comes before every shortcut of lut1d_inherited_fraction.
LUT1D_BAND_F = {
    # floor_span_w13 / w14 / w15 (16 tables x 64 steps each) and the single words floor_w13 / w14 / w15
    ((0, 8, 0), (1, 13, 1), (1, 16, 0), (1, 16, 0), "Nearest", "off", "off"): 15,
    ((0, 8, 0), (1, 14, 1), (1, 16, 0), (1, 16, 0), "Nearest", "off", "off"): 15,
    ((0, 8, 0), (1, 15, 1), (1, 16, 0), (1, 16, 0), "Nearest", "off", "off"): 15,
    # the same 14-bit tuple under Floor: a native recording of all 256 uint8 inputs (every F fits that table; the
    # Nearest twin's F is used)
    ((0, 8, 0), (1, 14, 1), (1, 16, 0), (1, 16, 0), "Floor", "off", "off"): 15,
    # native recordings of 252 inputs each: only F = 20 / 16 / 13 fit (8..34 scored)
    ((0, 8, 0), (1, 14, 1), (1, 16, 5), (1, 16, 5), "Nearest", "off", "off"): 20,
    ((0, 16, 0), (1, 14, 1), (1, 16, 3), (1, 16, 3), "Nearest", "off", "off"): 16,
    ((0, 17, 0), (1, 14, 1), (1, 16, 0), (1, 16, 0), "Nearest", "off", "off"): 13,
    # golden: a 22-bit unsigned input, table sfix13_En16, saturation on (32 rows, only F = 13 fits)
    ((0, 22, 2), (1, 13, 16), (1, 16, 16), (1, 13, 16), "Nearest", "off", "on"): 13,
    # native recording band_u16_t13_floor (10 tables x 3 Outports x 256 uint16 inputs): only F = 16 fits (0..34 scored)
    ((0, 16, 0), (1, 13, 4), (1, 16, 4), (1, 16, 4), "Floor", "off", "off"): 16,
    # native single-design recordings of a lookup grid: the answer fits F = Wt + Fi - Ft
    # on each (lookup101: only F = 24 fits; the other three tables give the same words for a range of F that includes it)
    ((0, 17, 0), (0, 15, 7), (0, 16, 11), (1, 8, 11), "Nearest", "off", "on"): 19,
    ((0, 20, 0), (1, 14, 7), (0, 16, 11), (1, 16, 14), "Round", "off", "on"): 18,
    ((0, 8, 0), (1, 15, 0), (0, 16, 11), (1, 24, 11), "Floor", "off", "on"): 26,
    ((0, 9, 0), (1, 14, 1), (0, 16, 11), (0, 32, 11), "Convergent", "off", "off"): 24,
}


# 1-D, unsigned breakpoints on the host, a 24-bit table: the recorded tuples (input, table, intermediate, output,
# RndMeth, UseLastTableValue, saturation) -- recordings A11 (Floor) and basic_fill bfL_005_bigstep (Simplest, as
# recorded) with fixdt(1,24,22), and native recordings with fixdt(1,24,21) and fixdt(1,24,12) under Floor (8 words
# each), the recorded lane designs below and two recorded designs with saturation on; other table scalings,
# roundings and settings are not recorded
# recorded 24-bit (input, table) pairs with their recorded breakpoint types; pairs not listed are recorded with the
# input's breakpoint type only
LUT1D_TABLE24_BP_OTHER = {
    # (input, table) -> every recorded breakpoint type (where listed, the input's own only if recorded)
    ((0, 12, 0), (1, 24, 20)): {(0, 16, 0)},   # blocks_lut_lps_dev row 262
    # lut_inherit_dense_native lgU_*_b1 / b2 / b3_t1_24_10 (each input with each of these breakpoint types, Speed and
    # Precision, every step equal)
    ((0, 8, 4), (1, 24, 10)): {(0, 8, 4), (0, 10, 8), (0, 16, 12), (0, 16, 8)},
    ((0, 10, 10), (1, 24, 10)): {(0, 10, 10), (0, 10, 8), (0, 16, 12), (0, 16, 8)},
    ((0, 12, 6), (1, 24, 10)): {(0, 12, 6), (0, 10, 8), (0, 16, 12), (0, 16, 8)},
    ((0, 16, 8), (1, 24, 10)): {(0, 10, 8), (0, 16, 12), (0, 16, 8)},
}


LUT1D_TABLE24_RECORDED = frozenset([
    ((0, 16, 8), (1, 24, 22), (1, 16, 4), (1, 16, 4), "Floor", "off", "off"),
    ((0, 16, 8), (1, 24, 22), (1, 16, 4), (1, 16, 4), "Simplest", "off", "off"),
    ((0, 16, 8), (1, 24, 21), (1, 16, 4), (1, 16, 4), "Floor", "off", "off"),   # native recording table24_scale
    ((0, 16, 8), (1, 24, 12), (1, 16, 4), (1, 16, 4), "Floor", "off", "off"),   # native recording (8 words)
    # native recordings table24_En12_* (8 words each): the same types under the other recorded rounding / ULT settings
    ((0, 16, 8), (1, 24, 12), (1, 16, 4), (1, 16, 4), "Floor", "on", "off"),
    ((0, 16, 8), (1, 24, 12), (1, 16, 4), (1, 16, 4), "Nearest", "off", "off"),
    ((0, 16, 8), (1, 24, 12), (1, 16, 4), (1, 16, 4), "Nearest", "on", "off"),
    ((0, 16, 8), (1, 24, 12), (1, 16, 4), (1, 16, 4), "Convergent", "off", "off"),
    ((0, 16, 8), (1, 24, 12), (1, 16, 4), (1, 16, 4), "Convergent", "on", "off"),
    ((0, 14, 3), (1, 24, 22), (1, 32, 22), (1, 24, 22), "Zero", "off", "on"),   # golden blocks_lut_lps_dev (types row 19)
    # golden lut_inherit_dense_native lgU_*_t1_24_10_S_host and lut_families_124 internal-rule sp_* designs (every
    # answered design equal)
    ((0, 10, 10), (1, 24, 10), (1, 32, 10), (1, 24, 10), "Simplest", "off", "off"),
    ((0, 12, 6), (1, 24, 10), (1, 32, 10), (1, 24, 10), "Simplest", "off", "off"),
    ((0, 16, 8), (1, 24, 10), (1, 32, 10), (1, 24, 10), "Simplest", "off", "off"),
    ((0, 8, 4), (1, 24, 10), (1, 32, 10), (1, 24, 10), "Simplest", "off", "off"),
    ((0, 10, 10), (1, 24, 22), (1, 32, 29), (0, 10, 10), "Simplest", "off", "off"),
    ((0, 10, 10), (1, 24, 22), (1, 32, 29), (1, 16, 8), "Simplest", "off", "off"),
    ((0, 10, 10), (1, 24, 22), (1, 32, 29), (1, 20, 14), "Simplest", "off", "off"),
    ((0, 12, 0), (1, 24, 20), (1, 32, 24), (1, 14, 10), "Convergent", "off", "on"),   # blocks_lut_lps_dev (row 262)
])


def _lut_text_values(text):
    """The numbers of a table / breakpoint parameter text as a tuple of floats (any spacing or separators); the
    whitespace-collapsed text where it is not a plain list of numbers."""
    t = str(text).strip()
    parts = re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", t)
    rest = re.sub(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|[\s,;\[\]]", "", t)
    return tuple(float(x) for x in parts) if parts and not rest else " ".join(t.split())


def _lut_effective_knots(p):
    """The breakpoints a 1-D table really uses: the explicit list, or first point + k * spacing for evenly spaced
    breakpoints (one per table value) -- so an inactive dialog field does not count."""
    tab = _lut_text_values(p.get("Table", ""))
    if str(p.get("BreakpointsSpecification", "Explicit values")).strip().startswith("Even") and isinstance(tab, tuple):
        f0, sp = _lut_text_values(p.get("BreakpointsForDimension1FirstPoint", "")), \
            _lut_text_values(p.get("BreakpointsForDimension1Spacing", ""))
        if isinstance(f0, tuple) and isinstance(sp, tuple) and len(f0) == 1 and len(sp) == 1:
            return tuple(f0[0] + k * sp[0] for k in range(len(tab)))
        return ("even", f0, sp)
    return _lut_text_values(p.get("BreakpointsForDimension1", ""))


_SINE_LUT33_TABLE = '[0.0 0.04907506383142334 0.09803190153560887 0.14675257180241463 0.1951197022697412 0.24301677228383256 0.2903283936077368 0.33694058840167623 0.38274106380564604 0.42761948246275017 0.4714677283315585 0.5141801671471203 0.5556539009031611 0.5957890157423928 0.6344888226577464 0.6716600904246603 0.7072132702032655 0.7410627112693846 0.7731268673546284 0.803328493098499 0.8315948301392296 0.8578577823950505 0.8820540801136141 0.9041254322943715 0.9240186671166967 0.9416858600354614 0.9570844492354608 0.970177338166555 0.9809329849125076 0.989325478178224 0.9953345997123314 0.9989458730147175 1.0001505982116865]'   # an exported sine table (33 values) as recorded


# band tuples whose only recording does not tell F apart (every F in a wide range gives the recorded words): answered for
# the recorded table and breakpoints only (lookup grid recordings 002 / 032 / 056)
LUT1D_BAND_F_TABLE = {
    ((0, 17, 0), (0, 15, 7), (0, 16, 11), (1, 8, 11), "Nearest", "off", "on"): (_lut_text_values('[191.1171875 163.75 182.3125]'), _lut_text_values('[0 58122 103035]')),   # grid lookup002
    ((0, 20, 0), (1, 14, 7), (0, 16, 11), (1, 16, 14), "Round", "off", "on"): (_lut_text_values('[33.6171875 35.625 20.3984375]'), _lut_text_values('[0 337012 884034]')),   # grid lookup032
    ((0, 8, 0), (1, 15, 0), (0, 16, 11), (1, 24, 11), "Floor", "off", "on"): (_lut_text_values('[-16171.0 14017.0 -3788.0]'), _lut_text_values('[1 129 191]')),   # grid lookup056
}


# the band with an explicit breakpoint type: ((band key), breakpoint type, BreakpointsSpecification, first point,
# spacing, table values) -> F. An exported model of this tuple (even-spaced ufix9_En0 breakpoints, a 10-bit unsigned input) passed Simulink's
# package check word for word on every sample; that table's answer is the same for every F from 3 to 39, so the
# recording fixes the answer, and F = 16 (Wt + Fi - Ft) is used
LUT1D_BAND_F_BP_EXPLICIT = {
    # the recorded design itself (first point, spacing and table as recorded): its recording does not tell F apart, so
    # another spacing or table on this tuple is not determined and stays refused
    (((0, 9, 0), (0, 15, 14), (0, 16, 15), (1, 16, 15), "Nearest", "off", "on"), (0, 9, 0), "Even spacing",
     (0.0,), (8.0,), _lut_text_values(_SINE_LUT33_TABLE)): 16,
}


# 1-D, a table value outside a narrower signed intermediate type, answered through the recorded step-overflow span
# (lut_step_overflow_recorded) outside the explicit / Same-as-output 8 / 16-bit rule: the recorded (ASIC/FPGA,
# table type, intermediate type) pairs -- 308 golden rows of five designs (every row equal), native recordings
# with a 33- and a 45-bit table (fixdt(1,33,3) / fixdt(1,45,3)) in sfix19_En7 (4 words each), 32 native models of
# a test, 34 designs
# of the native host sweep of a test and 10 golden lane designs
LUT1D_NARROW_IT_RECORDED = frozenset([
    (True, (1, 29, 9), (1, 27, 21)),
    (True, (0, 31, 8), (1, 24, 19)),
    (True, (1, 31, -2), (1, 17, 14)),
    (True, (1, 32, 11), (1, 26, 23)),
    (True, (0, 32, 22), (1, 22, 17)),
    (True, (1, 33, 3), (1, 19, 7)),   # native recording narrow_w33
    (True, (1, 45, 3), (1, 19, 7)),   # native recording narrow_w45
    # the host sweep of a test (900 designs; these pairs in 34 designs, every rounding recorded there)
    (False, (0, 16, 0), (1, 8, 0)),
    (False, (0, 16, 0), (1, 8, 4)),
    (False, (0, 16, 8), (1, 8, 0)),
    (False, (1, 16, 0), (1, 8, 0)),
    (False, (1, 16, 4), (1, 8, 0)),
    (False, (1, 16, 8), (1, 8, 0)),
    (False, (1, 32, 16), (1, 16, 8)),
    (False, (1, 32, 16), (1, 8, 0)),
    # golden lut_inherit_dense_native (lgU_0_8_4_b0_t1_24_10_P_host, lgS_*_SO) and basic_fill_native (bfL_*_bigstep)
    (False, (1, 24, 10), (1, 16, 12)),
    (False, (1, 32, 0), (1, 8, 4)),
    (False, (1, 32, 0), (1, 16, 8)),
    (False, (1, 32, 0), (1, 16, 6)),
    (False, (0, 16, 8), (1, 8, 4)),
    (False, (1, 16, 10), (1, 8, 7)),
    (False, (0, 10, 8), (1, 8, 7)),
    (False, (1, 18, 0), (1, 16, 4)),
    (False, (1, 16, 14), (1, 8, 7)),
    (False, (1, 16, 10), (1, 8, 4)),
    # not (False, (0, 32, 0), (1, 16, 4)): basic_fill_native bfL_019_bigstep differs from Simulink there
    # ASIC/FPGA versions of recorded gate rows (basic_fill bfL_159 / bfL_124, lut_inherit_dense lgU_*_t1_24_10_S_asic)
    (True, (1, 16, 10), (1, 8, 4)),
    (True, (1, 18, 0), (1, 8, 7)),
    (True, (1, 24, 10), (1, 16, 12)),
    (True, (0, 32, 0), (1, 16, 4)),   # basic_fill bfL_019_bigstep on ASIC/FPGA (its host version differs, above)
    # the native models of a test (each answered equal on every step)
    (False, (0, 17, 2), (1, 16, 2)),   # sweep_65
    (False, (0, 17, 10), (1, 16, 9)),   # sweep_89
    (False, (0, 19, 1), (1, 16, 2)),   # sweep_77
    (False, (0, 19, 8), (1, 16, 9)),   # sweep_49
    (False, (0, 19, 9), (1, 16, 6)),   # sweep_41
    (False, (0, 19, 9), (1, 16, 9)),   # sweep_29
    (False, (0, 23, 7), (1, 16, 6)),   # sweep_05
    (False, (0, 32, 5), (1, 16, 4)),   # sweep_61
    (False, (0, 32, 9), (1, 16, 6)),   # sweep_85
    (False, (0, 32, 9), (1, 16, 9)),   # sweep_25
    (False, (1, 16, 6), (1, 8, 4)),   # range_0_mixed_{off,on}_* (4 models)
    (False, (1, 19, 3), (1, 16, 2)),   # sweep_73
    (False, (1, 19, 8), (1, 16, 9)),   # sweep_13
    (False, (1, 23, 2), (1, 16, 2)),   # sweep_37
    (False, (1, 23, 7), (1, 16, 4)),   # sweep_17
    (False, (1, 23, 8), (1, 16, 9)),   # sweep_53
    (False, (1, 23, 9), (1, 16, 9)),   # sweep_01
    (True, (0, 19, 1), (1, 16, 2)),   # sweep_57
    (True, (0, 19, 5), (1, 16, 6)),   # sweep_09
    (True, (0, 23, 12), (1, 16, 9)),   # sweep_81
    (True, (0, 32, 1), (1, 16, 2)),   # sweep_69
    (True, (0, 32, 6), (1, 16, 6)),   # sweep_33, sweep_93
    (True, (1, 16, 6), (1, 8, 4)),   # range_1_mixed_{off,on}_* (4 models)
    (True, (1, 32, 8), (1, 16, 9)),   # sweep_21
])


# the full recorded keys of LUT1D_NARROW_IT_RECORDED: (ASIC/FPGA, table type, intermediate type,
# IntermediateResultsDataTypeStr as written, input type, breakpoint type, output type, RndMeth, UseLastTableValue,
# SaturateOnIntegerOverflow, InternalRulePriority as recorded) of every recorded design that reaches the pair-table admission, each answered equal to
# Simulink on every step (sources per key: gate golden rows, a test, the 900-design host sweep of
# a test, golden lane designs, native recordings). A pair alone does not admit a design: one rounding
# or setting does not record the others.
LUT1D_NARROW_IT_KEYS = frozenset((k_[0], k_[1], k_[2], _type_key(k_[3])) + tuple(k_[4:]) for k_ in [
    # basic_fill_native bfL_040 / 110 / 131 / 173 _bigstep (512 recorded steps each, every step equal; Simplest, ULT off, Speed)
    (False, (0, 10, 8), (1, 8, 7), 'Inherit: Same as output', (1, 16, 3), (1, 16, 3), (1, 8, 7), 'Simplest', 'off', 'off', 'Speed'),
    (False, (1, 16, 10), (1, 8, 7), 'Inherit: Same as output', (1, 14, 12), (1, 14, 12), (1, 8, 7), 'Simplest', 'off', 'off', 'Speed'),
    (False, (1, 16, 14), (1, 8, 7), 'Inherit: Same as output', (1, 14, 12), (1, 14, 12), (1, 8, 7), 'Simplest', 'off', 'off', 'Speed'),
    (False, (1, 18, 0), (1, 16, 4), 'Inherit: Same as output', (1, 10, 8), (1, 10, 8), (1, 16, 4), 'Simplest', 'off', 'off', 'Speed'),
    (False, (0, 16, 0), (1, 8, 0), 'int8', (1, 10, 4), (1, 10, 4), (1, 16, 4), 'Nearest', 'off', 'on', 'Precision'),   # lut_unsigned_floor 1
    (False, (0, 16, 0), (1, 8, 0), 'int8', (1, 10, 4), (1, 10, 4), (1, 16, 4), 'Round', 'off', 'on', 'Speed'),   # lut_unsigned_floor 1
    (False, (0, 16, 0), (1, 8, 0), 'int8', (1, 12, 6), (1, 12, 6), (1, 12, 6), 'Simplest', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (0, 16, 0), (1, 8, 0), 'int8', (1, 12, 6), (1, 12, 6), (1, 16, 8), 'Zero', 'off', 'on', 'Precision'),   # lut_unsigned_floor 1
    (False, (0, 16, 0), (1, 8, 0), 'int8', (1, 14, 7), (1, 14, 7), (1, 14, 7), 'Zero', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (0, 16, 0), (1, 8, 0), 'int8', (1, 32, 16), (1, 32, 16), (1, 32, 16), 'Zero', 'off', 'on', 'Speed'),   # lut_unsigned_floor 1
    (False, (0, 16, 0), (1, 8, 0), 'int8', (1, 8, 4), (1, 8, 4), (1, 32, 16), 'Ceiling', 'off', 'on', 'Precision'),   # lut_unsigned_floor 1
    (False, (0, 16, 0), (1, 8, 4), 'Inherit: Same as output', (1, 8, 4), (1, 8, 4), (1, 8, 4), 'Floor', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (0, 16, 8), (1, 8, 0), 'int8', (0, 16, 12), (0, 16, 12), (0, 8, 0), 'Simplest', 'off', 'off', 'Precision'),   # lut_unsigned_floor 1
    (False, (0, 16, 8), (1, 8, 0), 'int8', (1, 10, 4), (1, 10, 4), (1, 32, 16), 'Convergent', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (0, 16, 8), (1, 8, 0), 'int8', (1, 14, 7), (1, 14, 7), (0, 16, 8), 'Simplest', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (0, 16, 8), (1, 8, 0), 'int8', (1, 16, 0), (1, 16, 0), (1, 32, 16), 'Convergent', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (0, 16, 8), (1, 8, 0), 'int8', (1, 16, 12), (1, 16, 12), (0, 16, 0), 'Ceiling', 'off', 'on', 'Speed'),   # lut_unsigned_floor 1
    (False, (0, 16, 8), (1, 8, 0), 'int8', (1, 32, 16), (1, 32, 16), (1, 16, 4), 'Nearest', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (0, 16, 8), (1, 8, 0), 'int8', (1, 8, 4), (1, 8, 4), (1, 16, 4), 'Simplest', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (0, 16, 8), (1, 8, 4), 'Inherit: Same as output', (1, 8, 4), (1, 8, 4), (1, 8, 4), 'Simplest', 'off', 'off', 'Speed'),   # lane 1
    (False, (0, 17, 10), (1, 16, 9), 'fixdt(1,16,9)', (1, 8, 4), (1, 8, 4), (1, 20, 10), 'Nearest', 'off', 'on', 'Precision'),   # basic_tables 2
    (False, (0, 17, 2), (1, 16, 2), 'fixdt(1,16,2)', (1, 8, 4), (1, 8, 4), (1, 20, 3), 'Ceiling', 'on', 'off', 'Speed'),   # basic_tables 2
    (False, (0, 19, 1), (1, 16, 2), 'fixdt(1,16,2)', (1, 8, 4), (1, 8, 4), (1, 20, 3), 'Convergent', 'on', 'on', 'Precision'),   # basic_tables 2
    (False, (0, 19, 8), (1, 16, 9), 'fixdt(1,16,9)', (1, 8, 4), (1, 8, 4), (1, 20, 10), 'Nearest', 'off', 'off', 'Precision'),   # basic_tables 2
    (False, (0, 19, 9), (1, 16, 6), 'fixdt(1,16,6)', (1, 8, 4), (1, 8, 4), (1, 20, 7), 'Round', 'off', 'on', 'Precision'),   # basic_tables 2
    (False, (0, 19, 9), (1, 16, 9), 'fixdt(1,16,9)', (1, 8, 4), (1, 8, 4), (1, 20, 10), 'Floor', 'off', 'on', 'Precision'),   # basic_tables 2
    (False, (0, 23, 7), (1, 16, 6), 'fixdt(1,16,6)', (1, 8, 4), (1, 8, 4), (1, 20, 7), 'Simplest', 'off', 'on', 'Precision'),   # basic_tables 2
    (False, (0, 32, 5), (1, 16, 4), 'fixdt(1,16,4)', (1, 8, 4), (1, 8, 4), (1, 20, 5), 'Zero', 'off', 'off', 'Precision'),   # basic_tables 2
    (False, (0, 32, 9), (1, 16, 6), 'fixdt(1,16,6)', (1, 8, 4), (1, 8, 4), (1, 20, 7), 'Zero', 'off', 'on', 'Speed'),   # basic_tables 2
    (False, (0, 32, 9), (1, 16, 9), 'fixdt(1,16,9)', (1, 8, 4), (1, 8, 4), (1, 20, 10), 'Ceiling', 'on', 'off', 'Precision'),   # basic_tables 2
    (False, (1, 16, 0), (1, 8, 0), 'int8', (1, 10, 4), (1, 10, 4), (1, 16, 0), 'Round', 'off', 'on', 'Speed'),   # lut_unsigned_floor 1
    (False, (1, 16, 0), (1, 8, 0), 'int8', (1, 12, 6), (1, 12, 6), (1, 16, 0), 'Nearest', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (1, 16, 0), (1, 8, 0), 'int8', (1, 16, 0), (1, 16, 0), (1, 8, 0), 'Ceiling', 'off', 'off', 'Precision'),   # lut_unsigned_floor 1
    (False, (1, 16, 0), (1, 8, 0), 'int8', (1, 16, 12), (1, 16, 12), (0, 8, 0), 'Simplest', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (1, 16, 0), (1, 8, 0), 'int8', (1, 16, 12), (1, 16, 12), (1, 16, 0), 'Floor', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (1, 16, 0), (1, 8, 0), 'int8', (1, 32, 16), (1, 32, 16), (0, 16, 8), 'Nearest', 'off', 'on', 'Precision'),   # lut_unsigned_floor 1
    (False, (1, 16, 0), (1, 8, 0), 'int8', (1, 8, 4), (1, 8, 4), (1, 16, 4), 'Convergent', 'off', 'off', 'Precision'),   # lut_unsigned_floor 1
    (False, (1, 16, 0), (1, 8, 0), 'int8', (1, 8, 4), (1, 8, 4), (1, 32, 16), 'Convergent', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (1, 16, 10), (1, 8, 4), 'Inherit: Same as output', (1, 8, 4), (1, 8, 4), (1, 8, 4), 'Simplest', 'off', 'off', 'Speed'),   # pin 1
    (False, (1, 16, 4), (1, 8, 0), 'int8', (0, 12, 6), (0, 12, 6), (1, 16, 4), 'Ceiling', 'off', 'off', 'Precision'),   # lut_unsigned_floor 1
    (False, (1, 16, 6), (1, 8, 4), 'fixdt(1,8,4)', (1, 8, 4), (1, 8, 4), (1, 16, 6), 'Floor', 'off', 'off', 'Precision'),   # basic_tables 2
    (False, (1, 16, 6), (1, 8, 4), 'fixdt(1,8,4)', (1, 8, 4), (1, 8, 4), (1, 16, 6), 'Floor', 'off', 'on', 'Precision'),   # basic_tables 2
    (False, (1, 16, 6), (1, 8, 4), 'fixdt(1,8,4)', (1, 8, 4), (1, 8, 4), (1, 16, 6), 'Nearest', 'off', 'off', 'Precision'),   # basic_tables 2
    (False, (1, 16, 6), (1, 8, 4), 'fixdt(1,8,4)', (1, 8, 4), (1, 8, 4), (1, 16, 6), 'Zero', 'off', 'on', 'Precision'),   # basic_tables 2
    (False, (1, 16, 8), (1, 8, 0), 'int8', (0, 16, 8), (0, 16, 8), (0, 16, 0), 'Zero', 'off', 'on', 'Precision'),   # lut_unsigned_floor 1
    (False, (1, 16, 8), (1, 8, 0), 'int8', (0, 8, 0), (0, 8, 0), (0, 16, 0), 'Convergent', 'off', 'off', 'Precision'),   # lut_unsigned_floor 1
    (False, (1, 16, 8), (1, 8, 0), 'int8', (1, 14, 7), (1, 14, 7), (1, 14, 7), 'Convergent', 'off', 'on', 'Speed'),   # lut_unsigned_floor 1
    (False, (1, 16, 8), (1, 8, 0), 'int8', (1, 16, 12), (1, 16, 12), (1, 16, 4), 'Ceiling', 'off', 'on', 'Speed'),   # lut_unsigned_floor 1
    (False, (1, 16, 8), (1, 8, 0), 'int8', (1, 16, 8), (1, 16, 8), (0, 16, 8), 'Zero', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (1, 16, 8), (1, 8, 0), 'int8', (1, 16, 8), (1, 16, 8), (0, 8, 0), 'Round', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (False, (1, 16, 8), (1, 8, 0), 'int8', (1, 32, 16), (1, 32, 16), (1, 32, 16), 'Zero', 'off', 'off', 'Precision'),   # lut_unsigned_floor 1
    (False, (1, 19, 3), (1, 16, 2), 'fixdt(1,16,2)', (1, 8, 4), (1, 8, 4), (1, 20, 3), 'Convergent', 'on', 'on', 'Speed'),   # basic_tables 2
    (False, (1, 19, 8), (1, 16, 9), 'fixdt(1,16,9)', (1, 8, 4), (1, 8, 4), (1, 20, 10), 'Convergent', 'off', 'off', 'Speed'),   # basic_tables 2
    (False, (1, 23, 2), (1, 16, 2), 'fixdt(1,16,2)', (1, 8, 4), (1, 8, 4), (1, 20, 3), 'Round', 'off', 'on', 'Speed'),   # basic_tables 2
    (False, (1, 23, 7), (1, 16, 4), 'fixdt(1,16,4)', (1, 8, 4), (1, 8, 4), (1, 20, 5), 'Zero', 'off', 'on', 'Speed'),   # basic_tables 2
    (False, (1, 23, 8), (1, 16, 9), 'fixdt(1,16,9)', (1, 8, 4), (1, 8, 4), (1, 20, 10), 'Floor', 'off', 'off', 'Precision'),   # basic_tables 2
    (False, (1, 23, 9), (1, 16, 9), 'fixdt(1,16,9)', (1, 8, 4), (1, 8, 4), (1, 20, 10), 'Floor', 'on', 'off', 'Speed'),   # basic_tables 2
    (False, (1, 24, 10), (1, 16, 12), 'Inherit: Same as output', (0, 8, 4), (0, 16, 12), (1, 16, 12), 'Simplest', 'off', 'off', 'Precision'),   # lane lut_inherit_dense_native lgU_0_8_4_b3_t1_24_10_P_host (Precision, every step equal)
    (False, (1, 24, 10), (1, 16, 12), 'Inherit: Same as output', (0, 8, 4), (0, 8, 4), (1, 16, 12), 'Simplest', 'off', 'off', 'Precision'),   # pin 1
    (False, (1, 32, 0), (1, 16, 6), 'Inherit: Same as output', (1, 12, 6), (1, 12, 6), (1, 12, 6), 'Simplest', 'off', 'off', 'Speed'),   # lane 1
    (False, (1, 32, 0), (1, 16, 8), 'Inherit: Same as output', (1, 16, 8), (1, 16, 8), (1, 16, 8), 'Simplest', 'off', 'off', 'Speed'),   # lane 1
    (False, (1, 32, 0), (1, 8, 4), 'Inherit: Same as output', (1, 8, 4), (1, 8, 4), (1, 8, 4), 'Simplest', 'off', 'off', 'Speed'),   # lane 1
    (False, (1, 32, 16), (1, 16, 8), 'fixdt(1,16,8)', (1, 32, 16), (1, 32, 16), (1, 32, 16), 'Round', 'off', 'on', 'Speed'),   # lut_unsigned_floor 1
    (False, (1, 32, 16), (1, 8, 0), 'int8', (1, 16, 0), (1, 16, 0), (1, 32, 16), 'Floor', 'off', 'off', 'Speed'),   # lut_unsigned_floor 1
    (True, (0, 19, 1), (1, 16, 2), 'fixdt(1,16,2)', (1, 8, 4), (1, 8, 4), (1, 20, 3), 'Zero', 'off', 'off', 'Precision'),   # basic_tables 2
    (True, (0, 19, 5), (1, 16, 6), 'fixdt(1,16,6)', (1, 8, 4), (1, 8, 4), (1, 20, 7), 'Nearest', 'on', 'on', 'Speed'),   # basic_tables 2
    (True, (0, 23, 12), (1, 16, 9), 'fixdt(1,16,9)', (1, 8, 4), (1, 8, 4), (1, 20, 10), 'Ceiling', 'on', 'on', 'Speed'),   # basic_tables 2
    (True, (0, 31, 8), (1, 24, 19), 'fixdt(1,24,19)', (0, 31, 8), (0, 31, 8), (0, 31, 8), 'Zero', 'off', 'off', 'Speed'),   # golden 64
    (True, (0, 32, 0), (1, 16, 4), 'Inherit: Same as output', (1, 8, 4), (1, 8, 4), (1, 16, 4), 'Convergent', 'off', 'off', 'Speed'),   # pin 1
    (True, (0, 32, 0), (1, 16, 4), 'Inherit: Same as output', (1, 8, 4), (1, 8, 4), (1, 16, 4), 'Simplest', 'off', 'off', 'Speed'),   # pin 2
    (True, (0, 32, 1), (1, 16, 2), 'fixdt(1,16,2)', (1, 8, 4), (1, 8, 4), (1, 20, 3), 'Simplest', 'on', 'off', 'Speed'),   # basic_tables 2
    (True, (0, 32, 22), (1, 22, 17), 'fixdt(1,22,17)', (0, 32, 22), (0, 32, 22), (0, 32, 22), 'Zero', 'on', 'on', 'Speed'),   # golden 59
    (True, (0, 32, 6), (1, 16, 6), 'fixdt(1,16,6)', (1, 8, 4), (1, 8, 4), (1, 20, 7), 'Nearest', 'on', 'on', 'Precision'),   # basic_tables 2
    (True, (0, 32, 6), (1, 16, 6), 'fixdt(1,16,6)', (1, 8, 4), (1, 8, 4), (1, 20, 7), 'Round', 'on', 'on', 'Speed'),   # basic_tables 2
    (True, (1, 16, 10), (1, 8, 4), 'Inherit: Same as output', (1, 8, 4), (1, 8, 4), (1, 8, 4), 'Simplest', 'off', 'off', 'Speed'),   # pin 1
    (True, (1, 16, 6), (1, 8, 4), 'fixdt(1,8,4)', (1, 8, 4), (1, 8, 4), (1, 16, 6), 'Floor', 'off', 'off', 'Precision'),   # basic_tables 2
    (True, (1, 16, 6), (1, 8, 4), 'fixdt(1,8,4)', (1, 8, 4), (1, 8, 4), (1, 16, 6), 'Floor', 'off', 'on', 'Precision'),   # basic_tables 2
    (True, (1, 16, 6), (1, 8, 4), 'fixdt(1,8,4)', (1, 8, 4), (1, 8, 4), (1, 16, 6), 'Nearest', 'off', 'off', 'Precision'),   # basic_tables 2
    (True, (1, 16, 6), (1, 8, 4), 'fixdt(1,8,4)', (1, 8, 4), (1, 8, 4), (1, 16, 6), 'Zero', 'off', 'on', 'Precision'),   # basic_tables 2
    (True, (1, 18, 0), (1, 8, 7), 'Inherit: Same as output', (0, 10, 10), (0, 10, 10), (1, 8, 7), 'Simplest', 'off', 'off', 'Speed'),   # pin 1
    (True, (1, 24, 10), (1, 16, 12), 'Inherit: Same as output', (0, 10, 10), (0, 16, 12), (1, 16, 12), 'Simplest', 'off', 'off', 'Speed'),   # pin 1
    (True, (1, 24, 10), (1, 16, 12), 'Inherit: Same as output', (0, 12, 6), (0, 12, 6), (1, 16, 12), 'Simplest', 'off', 'off', 'Speed'),   # pin 1
    (True, (1, 24, 10), (1, 16, 12), 'Inherit: Same as output', (0, 16, 8), (0, 16, 8), (1, 16, 12), 'Simplest', 'off', 'off', 'Speed'),   # pin 1
    (True, (1, 24, 10), (1, 16, 12), 'Inherit: Same as output', (0, 8, 4), (0, 16, 12), (1, 16, 12), 'Simplest', 'off', 'off', 'Speed'),   # pin 1
    (True, (1, 24, 10), (1, 16, 12), 'Inherit: Same as output', (0, 8, 4), (0, 8, 4), (1, 16, 12), 'Simplest', 'off', 'off', 'Speed'),   # pin 1
    (True, (1, 29, 9), (1, 27, 21), 'fixdt(1,27,21)', (1, 29, 9), (1, 29, 9), (1, 29, 9), 'Convergent', 'off', 'off', 'Precision'),   # golden 64
    (True, (1, 31, -2), (1, 17, 14), 'fixdt(1,17,14)', (1, 31, -2), (1, 32, -2), (1, 31, -2), 'Floor', 'on', 'on', 'Precision'),   # golden 61
    (True, (1, 32, 11), (1, 26, 23), 'fixdt(1,26,23)', (1, 32, 11), (1, 32, 11), (1, 32, 11), 'Floor', 'on', 'on', 'Speed'),   # golden 60
    (True, (1, 32, 8), (1, 16, 9), 'fixdt(1,16,9)', (1, 8, 4), (1, 8, 4), (1, 20, 10), 'Nearest', 'on', 'off', 'Precision'),   # basic_tables 2
    (True, (1, 33, 3), (1, 19, 7), 'fixdt(1,19,7)', (1, 16, 0), (1, 16, 0), (1, 24, 7), 'Floor', 'off', 'off', 'Speed'),   # pin 1
    (True, (1, 45, 3), (1, 19, 7), 'fixdt(1,19,7)', (1, 16, 0), (1, 16, 0), (1, 24, 7), 'Floor', 'off', 'off', 'Speed'),   # pin 1, recording 1
])


def lut1d_narrow_it_key(p, tt, it, in_t, bt, out_t, asic):
    """The full key of LUT1D_NARROW_IT_KEYS for a 1-D table: hardware, the three types, the intermediate setting as
    written, the input / breakpoint / output types, rounding, UseLastTableValue and saturation."""
    def t_(x):
        return tuple(x) if isinstance(x, (tuple, list)) else str(x)
    return (bool(asic), t_(tt), t_(it), _type_key(p.get("IntermediateResultsDataTypeStr", "")), t_(in_t), t_(bt), t_(out_t),
            str(p.get("RndMeth", "Floor")), str(p.get("UseLastTableValue", "off")),
            str(p.get("SaturateOnIntegerOverflow", "off")), str(p.get("InternalRulePriority", "Speed")).strip())


SHORT_FRACTION = "Simulink keeps more fraction bits than"


def lut1d_short_fraction(p, in_t, tt, it, asic, bt=None):
    """ True for a 1-D linear point-slope table on the host whose inherited fraction (Speed, the intermediate
    type not by the internal rule) this engine would take as F = Wt + Fi - Ft although Simulink keeps more bits:
    unsigned breakpoints of at most 8 bits, F >= 16, and F below 32 minus the intermediate's container plus Fi - Ft (at
    most 24). Recorded: EXPLORATION_NARROW_1/h13, H13_EDGE_1 a00 and c00
    (tables of 12 bits, sfix10_En11: 8 to 10 of 32 words off by one); every other answered design of H13_EDGE_1 is right."""
    b = tuple(bt or in_t or ())
    if asic or len(b) != 3 or b[0] or max(b[1], (in_t or b)[1]) > 8 or not isinstance(tt, tuple) or not isinstance(it, tuple) or \
            "internal rule" in str(p.get("IntermediateResultsDataTypeStr", "")) or \
            not str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip().startswith("Inherit") or \
            str(p.get("InternalRulePriority", "Speed")).strip() != "Speed":
        return False
    c = 8 if it[1] <= 8 else 16 if it[1] <= 16 else 32 if it[1] <= 32 else 64
    F = tt[1] + it[2] - tt[2]
    return 16 <= F < min(24, 32 - c + it[2] - tt[2])


def lut1d_inherited_fraction(p, tq, it, out_t, tt, asic=False, bt=None, in_t=None):
    """FractionDataTypeStr = 'Inherit: Inherit via internal rule' of the 1-D linear point-slope table
    (recordings. Where the data decide it
    -- every table value and every step between neighbouring table values representable in the intermediate type
    (lut1d_intermediate) -- the fraction is unsigned with F fraction bits:
      Precision: F = 32 with UseLastTableValue on, 31 with it off (word 32);
      Speed:     F = max(0, Wt + Fi - Ft) (table word / fraction Wt, Ft; intermediate fraction Fi), word F + 1 with
                 UseLastTableValue off (1 must be representable), max(1, F) with it on; on x86-64 the word is at
                 most 32 bits (ASIC/FPGA: no limit seen); with the internal intermediate rule Fi = Ft.
    recordings: bit-exact where computed, the rest refused; the one development counterexample (recordings
    8009/24, Speed + Ceiling on x86-64) put that class in the refused range.
    The F rule was first proposed by an independent derivation and then checked here against
    the recorded outputs. Elsewhere a ValueError names the condition."""
    internal = "internal rule" in str(p.get("IntermediateResultsDataTypeStr", ""))
    if it == "double" or out_t == "double" or not isinstance(tt, tuple):
        raise ValueError("inherited fraction type with a double intermediate, table or output type is not recorded")
    lo = (-(Fraction(2) ** (it[1] - 1)) if it[0] else Fraction(0)) / (Fraction(2) ** it[2])
    hi = (Fraction(2) ** (it[1] - it[0]) - 1) / (Fraction(2) ** it[2])
    over_ok = lut_step_overflow_recorded(1, it, tt, p, asic, True, bt, out_t)   #
    if lut_ufall_cast_recorded(p, in_t, tt, it, out_t, asic):
        # cell CAST (LUT_UFALL_CAST): the falling step (and, with a signed table, a negative table value) is cast
        # into the unsigned intermediate type; the fraction keeps the Speed rule F = Wt + Fi - Ft
        F = max(0, tt[1] + it[2] - tt[2])
        if not asic and isinstance(bt, tuple) and bt[0] == 0:
            # recordings A / B on the host with an unsigned breakpoint type
            # (the input's: ufix12_En6, ufix10_En4, both in a 16-bit container) a table word under 16 bits counts
            # as 16, F = max(Wt, 16) + Fi - Ft: the 84 designs with 8- / 12-bit tables are equal with 16 bits only
            # (8, 10, 12, 14, 15, 17 scored: none fits all), the 24 with table sfix16_En10 in ufix16_En8 with 14
            # bits only (12..20 scored) -- so the floor 32 - max(Wt, C) of the signed-intermediate cells (16 there)
            # does not hold here. "Under 16 bits: at least 16" fits the same designs; the two differ only for a
            # table under 16 bits with Fi != Ft, which no span holds (there recordings ll1_bp05_new,
            # sfix12_En4 in ufix16_En8, needs the plain 16, not 20; and ll2_ptie_new, ufix12_En4 in ufix16_En4 with
            # ufix12_En4 breakpoints and a ufix16_En8 input, the plain 12 -- both kept per tuple: LUT_UFALL_CAST_F).
            # ASIC/FPGA: plain (group C1, ufix12_En6, F = 8)
            if not 8 < in_t[1] <= 16 or tt[1] > 16:
                raise ValueError("inherited fraction type of a falling table on an unsigned intermediate type with an "
                                 "unsigned breakpoint type: recorded with inputs in a 16-bit container and tables "
                                 "up to 16 bits only")
            F = max(0, max(tt[1], 16) + it[2] - tt[2])
        pin = lut_ufall_cast_pinned_f(p, in_t, tt, it, out_t, asic)
        if pin is not None:
            F = pin   # LUT_UFALL_CAST_F: a single tuple whose recordings fix F recordings
        return "fixdt(0,%d,%d)" % ((max(1, F), F) if p.get("UseLastTableValue") == "on" else (F + 1, F))
    if tt[1] > it[1] and any(v < lo or v > hi for v in tq):
        # Parameter storage is in the table type. The narrower intermediate casts
        # the starting ordinate separately from the rounded slope term. Native
        # host and ASIC traces cover signed intermediates and representable steps.
        # With an oversized step, the two conversions do not determine the result.
        # main's recorded step-overflow span (lut_step_overflow_recorded, 15fa908: 1-D signed intermediate types with
        # an inherited fraction, any hardware; the host saturating same-type cell excluded) is answered with the same
        # arithmetic, also with steps outside the intermediate type (main's golden, e.g. ASIC/FPGA sfix17..27
        # intermediates; the 276 native lookup models and the 235-route lookup sweep show no answered difference there)
        # that wider span is answered only on the recorded (hardware, table type, intermediate type) pairs
        # LUT1D_NARROW_IT_RECORDED; on ASIC/FPGA a recorded pair is answered also where the step-overflow span is
        # closed (recorded 'Same as output' designs narrower than the table, saturation off, equal to Simulink)
        if (internal or not it[0] or it[1] not in (8, 16) or tt[1] > 32
                or any(not lo <= b - a <= hi for a, b in zip(tq, tq[1:]))) and \
                not ((over_ok or asic) and (bool(asic), tuple(tt), tuple(it)) in LUT1D_NARROW_IT_RECORDED
                     and lut1d_narrow_it_key(p, tt, it, in_t, bt, out_t, asic) in LUT1D_NARROW_IT_KEYS):
            k_ = lut1d_narrow_it_key(p, tt, it, in_t, bt, out_t, asic)
            pri_ = sorted({r_[10] for r_ in LUT1D_NARROW_IT_KEYS if r_[:10] == k_[:10]})
            raise ValueError("inherited fraction type: a table value lies outside a narrower "
                             "intermediate type %s; answered either with an explicit or same-as-output signed "
                             "8/16-bit intermediate, a table of at most 32 bits and representable neighbouring "
                             "differences, or on %d recorded designs (hardware, table / intermediate / input / "
                             "breakpoint / output types, rounding, UseLastTableValue, saturation, "
                             "InternalRulePriority) -- %s" % (_tstr_short(it), len(LUT1D_NARROW_IT_KEYS),
                                 "this combination is recorded with InternalRulePriority %s only, not %s"
                                 % (" / ".join(pri_), k_[10]) if pri_ else
                                 "not with table %s, rounding %s, InternalRulePriority %s here"
                                 % (_tstr_short(tt), p.get("RndMeth", "Floor"), k_[10])))
    ult = p.get("UseLastTableValue") == "on"
    if lut_host_ufall32_recorded(p, in_t, tt, it, out_t, asic) and \
            any(tq[j + 1] < tq[j] for j in range(len(tq) - 1)):
        # cell HOST32 (LUT_HOST_UFALL32): the falling steps use the magnitude term; the rising steps must still fit
        if not all(tq[j + 1] - tq[j] <= hi for j in range(len(tq) - 1)):
            raise ValueError("inherited fraction type: a rising step lies outside the intermediate type %s"
                             % _tstr_short(it))
        return "fixdt(0,32,32)" if ult else "fixdt(0,32,31)"
    if not asic and tuple(it) == tuple(tt) and it[0] == 0 and it[1] in (8, 16) and \
            any(tq[j + 1] < tq[j] for j in range(len(tq) - 1)):
        # recordings (19 models, 16-bit inputs): a falling table whose table type is the
        # unsigned intermediate type rounds the fraction to 2^-16 (the falling term uses the step's magnitude,
        # lut1d_magnitude_slope); the rising steps must still fit. Speed priority only (the recorded default)
        if not all(tq[j + 1] - tq[j] <= hi for j in range(len(tq) - 1)):
            raise ValueError("inherited fraction type: a rising step lies outside the intermediate type %s"
                             % _tstr_short(it))
        if p.get("InternalRulePriority", "Speed") != "Speed":
            raise ValueError("inherited fraction type of a falling unsigned table: recorded with InternalRulePriority "
                             "Speed only")
        if lut_host_ufall8_recorded(p, in_t, tt, it, out_t, asic):
            # cell HOST8 (LUT_HOST_UFALL8): with a signed breakpoint type the 8-bit table keeps the Speed rule's
            # F = Wt + Fi - Ft = 8 (D7 / D8, lu_000 ..., fd_06 / 07, sp_00 / 01 fit F = 8 only)
            return "fixdt(0,8,8)" if ult else "fixdt(0,9,8)"
        return "fixdt(0,16,16)" if ult else "fixdt(0,17,16)"
    asic_why = None
    if not all(lo <= tq[j + 1] - tq[j] <= hi for j in range(len(tq) - 1)) and \
            p.get("SaturateOnIntegerOverflow", "off") == "on":
        asic_why = lut1d_asic_sat_step_why(p, it, tt, asic)
    if asic_why:
        raise ValueError("inherited fraction type on ASIC/FPGA: a step between neighbouring table values lies outside "
                         "the intermediate type %s with SaturateOnIntegerOverflow on and %s; this case is not "
                         "determined by the recorded data" % (_tstr_short(it), asic_why))
    if not all(lo <= tq[j + 1] - tq[j] <= hi for j in range(len(tq) - 1)) and \
            it[0] == 1 and not over_ok and p.get("SaturateOnIntegerOverflow", "off") == "on":
        # main's recorded step-overflow span (lut_step_overflow_recorded) opens signed-intermediate cells elsewhere;
        # ASIC/FPGA saturation is handled per step above
        # a native sweep (900 1-D designs): a step outside the intermediate type follows the rule below, except with
        # a signed intermediate type and saturation on (8 of the recorded designs differ) outside main's recorded
        # step-overflow span (lut_step_overflow_recorded)
        raise ValueError("inherited fraction type: a step between neighbouring table values lies outside the signed "
                         "intermediate type %s with SaturateOnIntegerOverflow on; this case is not determined by the "
                         "recorded data" % _tstr_short(it))
    prio = p.get("InternalRulePriority", "Speed")
    if prio == "Precision":
        return "fixdt(0,32,32)" if ult else "fixdt(0,32,31)"
    if prio != "Speed":
        raise ValueError("InternalRulePriority %r not recorded" % prio)
    if internal and not asic and isinstance(in_t, tuple) and lut1d_speed_ir_ok(p, tuple(in_t), tt, out_t):
        F = lut1d_speed_ir_frac(tt, tuple(in_t))   # rule IR (recorded tuples only)
        return "fixdt(0,%d,%d)" % ((max(1, F), F) if ult else (F + 1, F))
    if not asic and p.get("RndMeth") == "Ceiling" and not (isinstance(bt, tuple) and bt[0] == 1):
        # signed breakpoint types: recordings records Ceiling with P = Wt + Fi - Ft (14 models,
        # sfix16_En8 and fixdt(1,32,32) breakpoints); the counterexample below has an unsigned input
        # recordings (re-recorded): the rule gives F = 10 where Simulink needs F >= 11, and no tested
        # variant explains it without breaking matching modules; the class with that counterexample is refused
        raise ValueError("inherited fraction type with InternalRulePriority Speed and Ceiling rounding on x86-64 is "
                         "not determined by the recorded data (1 of 26 development modules contradicts the rule)")
    if not internal and tt[1] + it[2] - tt[2] < 0:
        # this rule leaves no fraction bit there, Simulink keeps some (EXPLORATION_SAMEOUT_2)
        raise ValueError("inherited fraction type with InternalRulePriority Speed: with table %s and intermediate %s "
                         "Wt + Fi - Ft = %d is negative; not supported"
                         % (_tstr_short(tt), _tstr_short(it), tt[1] + it[2] - tt[2]))
    F = max(0, tt[1] + (tt[2] if internal else it[2]) - tt[2])   # internal intermediate rule: Fi = Ft
    if not asic and isinstance(bt, tuple) and bt[0] == 0:
        # recordings (, 50 models): with an unsigned breakpoint type Simulink's fraction
        # precision has a floor, P = max(Wt + Fi - Ft, 32 - max(Wt, C)), C the input's container width (8 / 16 / 32;
        # the breakpoints inherit the input's type there). Where the floor does not raise F and F >= 16 the earlier
        # rule holds (exhaustive Simulink checks, recordings;
        # a raised P is answered only in the recorded scope
        cw = (in_t or bt)[1]   # the input's container width (the breakpoint type where the input is not given)
        C = 8 if cw <= 8 else 16 if cw <= 16 else 32
        P = max(F, LUT1D_UNSIGNED_FLOOR_BASE - max(tt[1], C))
        if cw <= 16 and not internal:
            # the intermediate word leaves only what its own container spares of 32 bits, moved by Fi - Ft
            # (engine/fxirule.raised_floor, the same rule; a test)
            ci = 8 if it[1] <= 8 else 16 if it[1] <= 16 else 32
            P = max(F, min(P, 32 - ci + it[2] - tt[2]))
        same_in_ = str(p.get("BreakpointsForDimension1DataTypeStr", "Inherit: Same as corresponding input")) \
            .startswith("Inherit: Same as corresponding input")
        band = 28 < tt[1] + it[1] < 32
        if band:
            # table and intermediate words of 29..31 bits together: neither the floor nor Wt + Fi - Ft holds there
            # (recorded tuples fit F = 13 / 15 / 16 / 20); only the recorded tuples LUT1D_BAND_F, with their F
            band_key = (tuple(in_t or bt), tuple(tt), tuple(it), tuple(out_t), str(p.get("RndMeth", "Floor")),
                        "on" if ult else "off", str(p.get("SaturateOnIntegerOverflow", "off")))
            bpx_key = (band_key, _type_key(p.get("BreakpointsForDimension1DataTypeStr", "")),
                       " ".join(str(p.get("BreakpointsSpecification", "Explicit values")).split()),
                       _lut_text_values(p.get("BreakpointsForDimension1FirstPoint", "")),
                       _lut_text_values(p.get("BreakpointsForDimension1Spacing", "")),
                       _lut_text_values(p.get("Table", "")))
            if not same_in_ and bpx_key in LUT1D_BAND_F_BP_EXPLICIT:
                band_f = LUT1D_BAND_F_BP_EXPLICIT[bpx_key]
            elif not same_in_ and any(k_[0] == bpx_key[0] and k_[1] == bpx_key[1] for k_ in LUT1D_BAND_F_BP_EXPLICIT):
                rec_ = next(k_ for k_ in LUT1D_BAND_F_BP_EXPLICIT if k_[0] == bpx_key[0] and k_[1] == bpx_key[1])
                raise ValueError("inherited fraction type with InternalRulePriority Speed on x86-64 and an unsigned "
                                 "breakpoint type %s: these types are recorded in one design only (%s breakpoints, "
                                 "first point %s, spacing %s, its own table), whose words fit every fraction length "
                                 "from 3 to 39; with %s here the fraction length is not determined"
                                 % (_tstr_short(bt), rec_[2], rec_[3][0], rec_[4][0], ", ".join(
                                     n_ for n_, j_ in (("another breakpoint specification", 2), ("another first point", 3),
                                                       ("another spacing", 4), ("another table", 5))
                                     if bpx_key[j_] != rec_[j_]) or "these settings"))
            elif not same_in_ or band_key not in LUT1D_BAND_F:
                raise ValueError("inherited fraction type with InternalRulePriority Speed on x86-64 and an "
                                 "unsigned breakpoint type %s: a %d-bit table with a %d-bit intermediate type "
                                 "(together 29..31 bits) is answered only on %d recorded type tuples, where the "
                                 "recordings fix the fraction length (neither the floor 32 - max(Wt, C) nor "
                                 "Wt + Fi - Ft holds there); not recorded with table %s, intermediate %s, output %s, "
                                 "rounding %s" % (_tstr_short(bt), tt[1], it[1], len(LUT1D_BAND_F), _tstr_short(tt),
                                                  _tstr_short(it), _tstr_short(out_t), p.get("RndMeth", "Floor")))
            elif band_key in LUT1D_BAND_F_TABLE and \
                    (_lut_text_values(p.get("Table", "")), _lut_effective_knots(p)) != LUT1D_BAND_F_TABLE[band_key]:
                raise ValueError("inherited fraction type with InternalRulePriority Speed on x86-64 and an unsigned "
                                 "breakpoint type %s: the band tuple is recorded with one table only, whose words do "
                                 "not tell the fraction length apart; another table or breakpoints on it are not "
                                 "determined" % _tstr_short(bt))
            else:
                band_f = LUT1D_BAND_F[band_key]
            F = P = band_f
        elif tt[1] == 24 and tt[0] == 1 and \
                ((tuple(in_t or bt), tuple(tt), tuple(it), tuple(out_t), str(p.get("RndMeth", "Floor")),
                  "on" if ult else "off", str(p.get("SaturateOnIntegerOverflow", "off"))) not in LUT1D_TABLE24_RECORDED
                 or (in_t is not None and
                     tuple(bt) not in LUT1D_TABLE24_BP_OTHER.get((tuple(in_t), tuple(tt)), {tuple(in_t)}))):
            # (the recorded 24-bit designs take the breakpoint type from the input: another breakpoint type is not
            # recorded with them)
            # a signed 24-bit table: the recorded tuples only, also where the shortcut below would apply (one table
            # scaling under one rounding and setting does not record the others)
            t24_key_ = (tuple(in_t or bt), tuple(tt), tuple(it), tuple(out_t), str(p.get("RndMeth", "Floor")),
                        "on" if ult else "off", str(p.get("SaturateOnIntegerOverflow", "off")))
            if t24_key_ in LUT1D_TABLE24_RECORDED:   # the tuple is recorded: the breakpoint type is what differs
                bp_rec_ = sorted(LUT1D_TABLE24_BP_OTHER.get((tuple(in_t), tuple(tt)), {tuple(in_t)}))
                raise ValueError("inherited fraction type with InternalRulePriority Speed on x86-64: a signed 24-bit "
                                 "table %s with intermediate %s, output %s, %s, UseLastTableValue %s and saturation %s "
                                 "is recorded, but not with breakpoint type %s (recorded: %s)"
                                 % (_tstr_short(tt), _tstr_short(it), _tstr_short(out_t), p.get("RndMeth", "Floor"),
                                    "on" if ult else "off", p.get("SaturateOnIntegerOverflow", "off"),
                                    _tstr_short(bt), " / ".join(_tstr_short(b_) for b_ in bp_rec_)))
            raise ValueError("inherited fraction type with InternalRulePriority Speed on x86-64 and an unsigned "
                             "breakpoint type %s: a signed 24-bit table %s is answered only on %d recorded tuples of "
                             "input, table, intermediate, output, rounding, UseLastTableValue and saturation; not "
                             "recorded with input %s, intermediate %s, output %s, %s, UseLastTableValue %s, "
                             "saturation %s"
                             % (_tstr_short(bt), _tstr_short(tt), len(LUT1D_TABLE24_RECORDED),
                                _tstr_short(tuple(in_t or bt)), _tstr_short(it),
                                _tstr_short(out_t), p.get("RndMeth", "Floor"), "on" if ult else "off",
                                p.get("SaturateOnIntegerOverflow", "off")))
        if not band and P == F and lut1d_short_fraction(p, in_t, tt, it, asic, bt):
            raise ValueError("inherited fraction type with InternalRulePriority Speed on x86-64 and an unsigned "
                             "breakpoint type %s of at most 8 bits: with table %s and intermediate %s %s "
                             "Wt + Fi - Ft = %d; not supported"
                             % (_tstr_short(bt), _tstr_short(tt), _tstr_short(it), SHORT_FRACTION, F))
        if not band and not (P == F and F >= 16):
            rnd = p.get("RndMeth", "Floor")
            same_in = str(p.get("BreakpointsForDimension1DataTypeStr", "Inherit: Same as corresponding input")) \
                .startswith("Inherit: Same as corresponding input")
            why = None
            if not same_in:
                why = "an explicit unsigned breakpoint type (recorded: breakpoints inheriting the input type)"
            elif bt[1] > 24:
                why = "a %d-bit input (recorded up to 24 bits)" % bt[1]
            elif not 8 <= tt[1] <= 16:
                why = "a %d-bit table (recorded 8..16)" % tt[1]
            elif (p.get("RndMeth", "Floor") not in ("Floor", "Nearest") or tuple(it) != tuple(out_t)) and bt[1] > 16:
                # a native sweep (900 designs): every rounding and an intermediate type other than the output are
                # recorded with inputs of 8 to 16 bits
                why = "rounding %s / intermediate %s with a %d-bit input (recorded: 8 to 16 bits)" \
                    % (p.get("RndMeth"), _tstr_short(it), bt[1])
            # main (rule IR port, f5a21c3) records further cells; a scope refusal above stands only where
            # main's recorded scope does not cover the cell either (main_why None = recorded on main)
            main_why = None
            if why and same_in and bt[1] <= 24:
                if not (8 <= tt[1] <= 16 or (tuple(in_t or bt), tuple(tt), tuple(it), tuple(out_t), rnd,
                                              "on" if ult else "off", str(p.get("SaturateOnIntegerOverflow", "off")))
                        in LUT1D_TABLE24_RECORDED):
                    main_why = "a %d-bit table %s (recorded 8..16; 24 bits only on the %d recorded tuples of input, " \
                          "table, intermediate = output, rounding and UseLastTableValue)" \
                        % (tt[1], _tstr_short(tt), len(LUT1D_TABLE24_RECORDED))
                elif tt[0] == 0 and (tuple(in_t or bt), tuple(tt), tuple(it), tuple(out_t), rnd) not in \
                        LUT1D_UNSIGNED_TABLE_TUPLES:
                    # an unsigned table where F < 16 or the floor would raise F: recorded (inherited breakpoints) on the
                    # tuples below only, every step equal without the floor; the floor itself is contradicted there
                    # recordings lgU, explicit breakpoints) -- elsewhere not determined
                    main_why = "an unsigned table %s (recorded on %d tuples of input, table, intermediate, output and " \
                          "rounding only)" % (_tstr_short(tt), len(LUT1D_UNSIGNED_TABLE_TUPLES))
                elif rnd not in ("Floor", "Nearest", "Simplest"):
                    # of 6ccde1549 recordings LAin10, silent wrong): the one Zero
                    # tuple that was admitted here (ufix8_En4, table fixdt(1,8,6), output = intermediate fixdt(1,16,8) /
                    # fixdt(1,32,18); recordings f2_W2e / f2_W2f equal) differs with another table and
                    # stimulus -- Zero is not determined by the type tuple; refused. Simplest: recordings
                    # A1 / A3 against their Floor twins A2 / A4
                    main_why = "rounding %s (recorded Floor / Nearest / Simplest)" % rnd
                elif tt[0] == 1 and tuple(it) != tuple(out_t) and rnd not in ("Floor", "Nearest"):
                    # recordings A5..A8: intermediate fixdt(1,16,10) / fixdt(1,32,16) x Floor / Nearest
                    main_why = "an intermediate type other than the output type under %s (recorded: Floor / Nearest)" % rnd
                if main_why is None and not (
                        it[0] == 0 and tuple(it) != tuple(tt) and
                        (any(tq[j + 1] < tq[j] for j in range(len(tq) - 1)) or not all(lo <= v <= hi for v in tq))):
                    # main records the cell; an unsigned intermediate type other than the table type with a falling
                    # table or a table value outside it is answered on main only on its recorded CAST spans
                    # (lut_ufall_cast_recorded, returned above), so the scope refusal stands there
                    why = None
            if why:
                raise ValueError("inherited fraction type with InternalRulePriority Speed on x86-64 and an unsigned "
                                 "breakpoint type %s: Wt + Fi - Ft = %d, floor 32 - max(Wt, C) = %d; not recorded "
                                 "with %s"
                                 % (_tstr_short(bt), F, 32 - max(tt[1], C), why))
            # The floor holds only while the table and intermediate words together take at most 28 bits; from 32
            # bits on the fraction keeps Wt + Fi - Ft bits (R2026b host: a native sweep of 900 designs with 8- / 12- / 16-bit
            # tables and 8- / 16- / 32-bit intermediate types, every design equal under this rule and 20 / 21 wrong
            # under either the floor or no floor alone; the earlier signed-table / int16 recordings are the 16 + 16
            # case). 29 to 31 bits are handled above (LUT1D_BAND_F).
            if tt[1] + it[1] <= 28:
                fi_ = tt[2] if internal else it[2]
                if P > F and (fi_ < tt[2] or tt[1] > it[1] or (cw <= 8 and 9 <= tt[1] <= 15)):
                    # where the floor raises the precision, a recorded review (2,063 native designs) finds the floor
                    # wrong with an intermediate fraction coarser than the table's (120 of 191), a table word over the
                    # intermediate word (2 of 220) and 8-bit inputs with a 9- to 15-bit table (14 of 58): refused
                    # answered on the recorded tuples LUT1D_FLOOR_SETTLED_TUPLES only (every word equal with the floor)
                    fkey_ = (tuple(in_t or bt), tuple(tt), tuple(it), tuple(out_t), str(p.get("RndMeth", "Floor")),
                             str(p.get("UseLastTableValue", "off")), str(p.get("SaturateOnIntegerOverflow", "off")))
                    if fkey_ in LUT1D_FLOOR_SETTLED_SCOPE and \
                            (_lut_text_values(p.get("Table", "")), _lut_effective_knots(p)) != LUT1D_FLOOR_SETTLED_SCOPE[fkey_]:
                        raise ValueError("inherited fraction type with InternalRulePriority Speed on x86-64 and an "
                                         "unsigned breakpoint type %s: this tuple is recorded with one table and "
                                         "breakpoints only, whose words fit a range of fraction lengths; another table "
                                         "or breakpoints on it are not determined" % _tstr_short(bt))
                    if fkey_ not in LUT1D_FLOOR_SETTLED_TUPLES:
                        raise ValueError("inherited fraction type with InternalRulePriority Speed on x86-64 and an "
                                         "unsigned breakpoint type %s: the raised precision floor is not settled with a "
                                         "%s table and a %s intermediate type and a %d-bit input"
                                         % (_tstr_short(bt), _tstr_short(tt), _tstr_short(it), cw))
                F = P
        if p.get("RndMeth", "Floor") != "Floor" and isinstance(tt, tuple) and tt[0] == 0 and not ult and \
                isinstance(it, tuple) and it[0] == 1 and \
                not str(p.get("TableDataTypeStr", "")).startswith("Inherit: Same as output"):
            # unsigned breakpoint type, an explicit unsigned table, signed intermediate type, rounding other than
            # Floor: designs of recorded type tuples came out one LSB off on a few steps with other tables and inputs
            # (all with an explicit table type); with the table inheriting the output type 44 recorded designs of this
            # shape follow the rule (Nearest)
            msg_ = ("inherited fraction type with InternalRulePriority Speed on x86-64, an unsigned breakpoint type "
                    "%s, an unsigned table %s, a signed intermediate type, rounding %s and UseLastTableValue off: "
                    + LUT1D_UNSUPPORTED_MARK) % (_tstr_short(bt), _tstr_short(tt), p.get("RndMeth"))
            hits_ = LUT1D_UNSUPPORTED_HITS.get()
            if hits_ is None:
                raise ValueError(msg_)
            hits_.append([None, msg_])
    if not asic:   # x86-64: the fraction word is at most 32 bits (recordings 3003/8, 3013/13 fit only F = 31)
        # rule IR, 32-bit table with UseLastTableValue on: 31 bits (lut1d_speed_32_ult_on)
        F = min(F, 31 if (internal and ult and lut1d_speed_32_ult_on(p, in_t, tt)) else 32 if ult else 31)
    return "fixdt(0,%d,%d)" % ((max(1, F), F) if ult else (F + 1, F))


class LutUnrecorded(ValueError):
    """A run reaches a lookup event whose Simulink behaviour is not recorded (the run stops there, naming the step)."""


LUT_ROUND1_MSG = ("1-D Lookup Table, UseLastTableValue on: the interpolation fraction rounds to 1 here; whether "
                  "Simulink then saturates it below 1 or takes the next table value is recorded on the host for "
                  "inherited fraction words up to 32 bits (Nearest / Round / Ceiling / Convergent) and on ASIC / "
                  "FPGA for those up to 32 bits, not %s. Use "
                  "Floor rounding (the fraction never rounds up) or UseLastTableValue off")


def lut1d_frac_carry(p, ff=None, bt=None, asic=False):
    """What a fraction that rounds to 1 does: True = the next table value (carry), False = saturates below 1,
    "refuse" = not recorded: the run stops at the first step where it happens (LutUnrecorded / the C core's
    E UNRECORDED) -- a static refusal would also refuse the many tables that never round a fraction to 1.
    Inherited fraction types only. UseLastTableValue off: carry. On: see the rule below (explicit or
    even spacing makes no difference); Convergent / Simplest outside the saturating words, host words over 32 and
    ASIC words over 32 are not recorded. Floor / Zero
    never round a fraction in [0, 1) up to 1; Round is Nearest for a fraction >= 0."""
    if not LUT1D_FRAC_CARRY:
        return False
    if not str(p.get("FractionDataTypeStr", _INHERIT_RULE)).startswith("Inherit"):
        # an explicit fraction type with UseLastTableValue on: a fraction rounding up to 1 was recorded taking the next
        # table value although the type cannot hold 1 (a test, fixdt(0,6,6), Ceiling; the
        # engine saturated it below 1 -- wrong); one design does not settle the rule, so the run stops there
        if p.get("UseLastTableValue") == "on" and p.get("RndMeth", "Floor") in ("Nearest", "Round", "Ceiling",
                                                                               "Convergent") and ff is not None:
            ft_ = _parse_fixdt(str(p.get("FractionDataTypeStr")))
            if ft_ is None or ft_[1] - ft_[0] - ft_[2] < 1:   # the type cannot hold 1
                return "refuse"
        return False
    if p.get("UseLastTableValue") != "on":
        return True
    rm = p.get("RndMeth", "Floor")
    if rm in ("Floor", "Zero") or ff is None:
        return False
    if rm == "Convergent":
        # the Convergent grid (a test 241 designs, host and ASIC, fraction words 4..31
        # and 32, inherited fraction types, tables 4..31 bits): a fraction rounding to 1 under Convergent does what it
        # does under Nearest / Round / Ceiling -- every design equal with that rule
        rm = "Nearest"
    # recordings (F = 4..24, Nearest / Round, explicit and
    # even spacing alike) with recordings (F = 4..32 and 64, Nearest /
    # Round / Ceiling, host and ASIC): on the host a fraction word of 8, 16 or 32 saturates (32) and
    # every other word up to 31 carries; ASIC / FPGA saturates for every word up to 32 (64 not distinguishable)
    if asic and rm == "Convergent" and (ff, tuple(bt) if isinstance(bt, (tuple, list)) else bt) in \
            LUT1D_ASIC_CONVERGENT_SAT:
        return False   # recordings (cross group C1): Convergent saturates on the recorded (word, breakpoint) pairs
    if asic:
        return False if rm in ("Nearest", "Round", "Ceiling") and ff <= 32 else "refuse"
    if ff in (8, 16, 32):
        return False if rm in ("Nearest", "Round", "Ceiling", "Convergent") else "refuse"
    if ff <= 31 and rm in ("Nearest", "Round", "Ceiling"):
        return True
    return "refuse"


def lut1d_round1_why(p, ff, bt, asic):
    rm = p.get("RndMeth", "Floor")
    if not str(p.get("FractionDataTypeStr", _INHERIT_RULE)).startswith("Inherit"):
        return "with an explicit fraction type that cannot hold 1"
    return ("on ASIC / FPGA" if asic else "with rounding %s" % rm if rm not in ("Nearest", "Round", "Ceiling") else
            "with a %d-bit fraction and breakpoint type %s" % (ff, _tstr_short(bt) if isinstance(bt, tuple) else bt))


# A fraction (interpolation weight) below 1 that rounds to 1 in the lookup variants other than the 1-D linear
# point-slope table (that one: lut1d_frac_carry): the n-D Lookup Table (2-D table, 3 / 4 dimensions, every linear
# kernel), 1-D Linear Lagrange and the Prelookup fraction. Simulink's answer at such a step is settled only for the
# classes below (native grids, a test); elsewhere the run stops at the first such step.
# Class key: (kernel, UseLastTableValue on, explicit fraction type, ASIC / FPGA). Open = every recorded design with
# such a step equal to the kernel's own handling (native grids LROA_1..3, LROB_1..3, LROC_1..2, the recordings,
# and the earlier grids' designs that reach such a step: lut_nd3_*, lut2d_grid, lut1d_lagrange*, lut_receipt_pins):
#   2-D table: UseLastTableValue off (explicit fraction types that hold 1; inherited on ASIC / FPGA), and ASIC / FPGA
#     with it on. Host, UseLastTableValue on, explicit fraction type: 7 of 25 recorded designs differ (the engine
#     saturated the fraction below 1, Simulink often takes the next table value) -- stopped; host with an inherited
#     fraction type: no recorded design reaches such a step -- stopped.
#   n-D dimension rule (internal-rule intermediate) and the 'Same as output' 3-D rule: every setting equal.
#   n-D explicit / 'Same as output' intermediate (host): UseLastTableValue off equal; on: 3 of 5 differ -- stopped.
#   n-D 32-bit intermediate (ASIC / FPGA): no recorded design reaches such a step -- stopped.
#   1-D Linear Lagrange (host, inherited fraction): equal (the weight becomes 1).
LUT_ROUND1_OPEN = frozenset(
    [("lut2d", False, True, False), ("lut2d", False, True, True), ("lut2d", False, False, True),
     ("lut2d", True, True, True), ("lut2d", True, False, True)] +
    [(k_, u_, False, a_) for k_ in ("lutnd", "lutnd_s") for u_ in (False, True) for a_ in (False, True)] +
    [("lutnd_e", False, False, False), ("lagrange", False, False, False), ("lagrange", True, False, False)])

LUT_ROUND1_KINDS = {"lut2d": "2-D Lookup Table, linear point-slope", "lutnd": "n-D Lookup Table, linear point-slope",
                    "lutnd_e": "n-D Lookup Table, linear point-slope (explicit / 'Same as output' intermediate)",
                    "lutnd_w": "n-D Lookup Table, linear point-slope (32-bit intermediate)",
                    "lutnd_s": "n-D Lookup Table, linear point-slope ('Same as output' intermediate)",
                    "lagrange": "1-D Lookup Table, Linear Lagrange"}

LUT_ROUND1_VAR_MSG = ("%s: the interpolation fraction of dimension %d is below 1 but rounds to 1 in its %d fraction "
                      "bits (RndMeth %s, UseLastTableValue %s, %s fraction type, %s); whether Simulink then takes the "
                      "next table value or keeps the fraction below 1 is not recorded for this setting. Use Floor or "
                      "Zero rounding (a fraction below 1 then never rounds up to 1), or a coarser input")


def lut_round1_class(kind, p, asic):
    """The class key of lut_round1_event (p: the block's parameters as written)."""
    ult = str(p.get("UseLastTableValue", p.get("UseLastBreakpoint", "off"))).strip() == "on"
    frac_txt = str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip()
    return (kind, ult, not frac_txt.startswith("Inherit"), bool(asic))


def lut_round1_event(kind, p, asic, F, d):
    """A fraction of dimension d (0-based) below 1 rounded to 1 in F fraction bits: return when the class is recorded
    equal to the kernel's own handling, else stop the run at this step (LutUnrecorded)."""
    key = lut_round1_class(kind, p, asic)
    if key in LUT_ROUND1_OPEN:
        return
    raise LutUnrecorded(LUT_ROUND1_VAR_MSG % (LUT_ROUND1_KINDS[kind], d + 1, F, p.get("RndMeth", "Floor"),
                                              "on" if key[1] else "off", "an explicit" if key[2] else "an inherited",
                                              "ASIC / FPGA" if asic else "x86-64 host"))


def lut_round1_rounds_up(f_, F, rm):
    """True where the exact fraction f_ (0 <= f_ < 1) rounds to 1 in F fraction bits under rm."""
    if f_ >= 1 or F < 0:
        return False
    return _round_quot(f_.numerator << F, f_.denominator, "Floor" if rm == "Simplest" else rm) >= (1 << F)


def lut1d_fraction_by_gap(ft, inherited, gap, p, tq, in_signed, asic, it_w=None):
    """The fraction type actually used when the input is finer than the breakpoints (gap = input fraction length -
    breakpoint fraction length). ft is the fraction type the block would use otherwise (explicit, or
    lut1d_inherited_fraction's), F its fraction length. Recorded (F = 8, gaps 7..16;
    recordings: F = 12 / 15, gaps 7..16; recordings: F = 16 / 17, gaps
    8 / 9): the fraction is rounded to 2^-P with P = max(F, gap) for gap <= 15 and P = F at gap 16. Answered:
      gap <= 0, or gap <= 7 and <= F: F (unchanged; the earlier recordings);
      8 <= gap <= 16 and (gap < F or gap = 16): F -- host, inherited fraction type, Floor; signed inputs on rising
                                      tables, unsigned inputs at gaps 8 / 9 (recorded packages, rising
                                      and falling);
      8 <= gap <= 15 and gap >= F:    P = gap -- host, signed input, Floor / Nearest, inherited, rising table;
      P = gap holds only for an intermediate word of at most 16
      bits; above 16 (17 / 24 / 32 seen) Simulink keeps P = F at gaps 8..15 (9 blocks fitted, 49 block-settings in
      recordings, Floor and Nearest) -- answered as F there (signed input, rising table); an unknown
      intermediate word (it_w None) is refused where the two differ;
      anything else refused (ValueError naming the condition)."""
    fs, fw, ff = _named_type(ft)
    if gap <= 0 or (gap <= 7 and gap <= ff):
        return ft
    rm = p.get("RndMeth", "Floor")
    falling = any(b < a for a, b in zip(tq, tq[1:]))
    wide_it = it_w is not None and it_w > 16
    keep = gap < ff or gap == 16 or wide_it
    why = None
    if it_w is None and not (gap < ff or gap == 16):
        why = "with an unknown intermediate word (P = gap holds only up to 16 bits)"
    if why:
        pass
    elif gap > 16:
        why = "outside the recorded gaps (up to 16)"
    elif gap <= 7:
        why = "below 8 but above the fraction type's %d bits (not recorded)" % ff
    elif not inherited:
        why = "with an explicit fraction type (recorded with the inherited fraction type only)"
    elif asic:
        why = "on ASIC / FPGA (recorded on the host only)"
    elif keep and wide_it and not (gap < ff or gap == 16):
        if not in_signed:
            why = "with an unsigned input and an intermediate word over 16 bits (signed inputs only)"
        elif rm not in ("Floor", "Nearest"):
            why = "with rounding %s and an intermediate word over 16 bits (Floor / Nearest)" % rm
        elif falling:
            why = "on a table with a falling segment (rising tables only)"
    elif keep:
        if rm != "Floor":
            why = "with rounding %s below the fraction type's precision (recorded with Floor only)" % rm
        elif not in_signed and gap not in (8, 9):
            why = "with an unsigned input at gap %d (recorded for unsigned inputs at gaps 8 / 9 only)" % gap
        elif in_signed and falling:
            why = "on a table with a falling segment (recorded on rising tables only for signed inputs)"
    else:
        if not in_signed:
            why = "with an unsigned input (recorded with signed inputs only)"
        elif rm not in ("Floor", "Nearest"):
            why = "with rounding %s (recorded with Floor and Nearest only)" % rm
        elif falling:
            why = "on a table with a falling segment (recorded on rising tables only)"
    if why:
        # testing: say what is answered and how to get there -- every shape answers a gap of at most
        # min(7, F) bits; the wider gaps only in the recorded host / inherited-fraction shapes
        lim = min(7, ff)
        raise ValueError("the input has %d fraction bits more than the breakpoints, and Simulink's interpolation "
                         'fraction for that gap is not recorded %s'
                         '. Answered in every shape: a gap of at most %d bits '
                         "(7, and not above the fraction type's %d bits) -- give the breakpoints %d more fraction "
                         "bits, or convert the input to %d fewer, before the table"
                         % (gap, why, lim, ff, gap - lim, gap - lim))
    if keep:
        return ft
    return "fixdt(0,%d,%d)" % ((gap, gap) if p.get("UseLastTableValue") == "on" else (gap + 1, gap))


def lut2d_gaps(p, its):
    """Input fraction length minus breakpoint fraction length, per dimension of a 2-D table."""
    out = []
    for k in (1, 2):
        b = _lut_type(str(p.get("BreakpointsForDimension%dDataTypeStr" % k, "Inherit: Same as corresponding input")),
                      tuple(its[k - 1]))
        out.append(its[k - 1][2] - b[2] if isinstance(b, tuple) else 0)
    return out


def lut2d_fraction_gap_ok(ft, gaps):
    """2-D: only the gaps where the fraction type's precision is used unchanged (gap <= 7 and <= its fraction length);
    there is one 2-D model (gap 12, P = 12) -- too little to tell the 1-D rules apart."""
    ff = _named_type(ft)[2]
    for k, g in enumerate(gaps):
        if not (g <= 7 and g <= ff):
            raise ValueError("input %d has %d fraction bits more than its breakpoints; Simulink's fraction precision "
                             "for that gap is not determined for 2-D tables (there is one "
                             "2-D model)" % (k + 1, g))
    return ft


def _tstr_short(t):
    return "%sfix%d_En%d" % ("s" if t[0] else "u", t[1], t[2])


def lut_linear_types_recorded(p):
    """Linear interpolation: the intermediate and fraction type forms the recorded data cover; a ValueError names any
    other (signed explicit fraction types reached the compiler; no recordings module has one, and the
    earlier signed-saturation arithmetic for them was never checked against Simulink).
      intermediate: explicit fixdt / integer name, 'Inherit: Same as output', 'Inherit: Inherit via internal rule';
      fraction:     the inherited rule, or an explicit unsigned fixdt / unsigned integer name."""
    itxt = str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output"))
    if itxt not in ("Inherit: Same as output", _INHERIT_RULE) and not isinstance(_named_type(itxt), tuple):
        raise ValueError("intermediate type %r is not one of the recorded forms (explicit fixdt, 'Inherit: Same as "
                         "output', 'Inherit: Inherit via internal rule')" % itxt)
    ftxt = str(p.get("FractionDataTypeStr", _INHERIT_RULE))
    if ftxt != _INHERIT_RULE:
        ft = _named_type(ftxt)
        if not isinstance(ft, tuple) or ft[0] != 0:
            raise ValueError("fraction type %r: only the inherited rule or an unsigned fixed-point type is recorded "
                             "(no recordings module has a signed or non-fixed-point fraction type)" % ftxt)


LUT1D_ASIC_CONVERGENT_SAT = frozenset([(8, (0, 12, 6)), (8, (1, 12, 6))])


LUT1D_FRAC_CARRY = True   # a fraction that rounds to 1 is 1 (inherited fraction type)


# The cells recorded with a step outside the intermediate type, each locked to the recorded values of the axes the
# request did not cross: 1-D, x86-64, saturation on, signed table = intermediate type, inherited fraction, Speed
# (word x rounding crossed): the recorded (word, rounding) pairs
# main recorded the (word, rounding) pairs 8 / 16 / 24 x Floor / Nearest here (R2_A1..A6: output = table =
# intermediate type, every word equal); with an output type other than the intermediate type (recorded: int16,
# Nearest -- l1_0372, l1_0164 and native recordings) the slope term saturates to the intermediate type
# (lut_so_host_same_sat_out_ok / lut_so_host_same_sat_narrow_term)
LUT_SO_HOST_SAME_SAT = frozenset((w, r) for w in (8, 16, 24) for r in ("Floor", "Nearest"))
# 1-D explicit fraction type (hardware x saturation crossed): (fraction, intermediate sign / word, table
# sign / word, rounding)
LUT_SO_1D_EXPLICIT = frozenset([("fixdt(0,16,15)", (1, 32), (1, 16), "Nearest")])

# 2-D, fraction type fixdt(0,16,15): (intermediate sign, word, table sign, word, intermediate = table, ASIC/FPGA,
# saturation) -> recorded roundings (None: every rounding, a class of 5 recorded designs)
LUT_SO_2D = {
    (0, 16, 0, 32, False, True, "on"): None,
    (0, 16, 0, 32, False, True, "off"): ("Ceiling",),
    (0, 8, 0, 32, False, True, "on"): ("Ceiling",),
    (0, 16, 0, 32, False, False, "on"): ("Ceiling",),
    (1, 16, 1, 16, True, False, "off"): ("Floor",),
    (1, 16, 1, 16, True, True, "on"): ("Floor",),
    (1, 12, 1, 16, False, False, "on"): ("Floor",),
    (1, 12, 1, 16, False, True, "off"): ("Floor",),
}
# 2-D inherited fraction type, InternalRulePriority Speed, ASIC/FPGA, saturation on, explicit unsigned 16-bit
# intermediate, unsigned 32-bit table, Wt + Fi - Ft > Wi: F = Wt + Fi - Ft, here 32..35. The recorded tuples (input
# type of both dimensions, table type, intermediate type, output type, rounding, UseLastTableValue): inputs
# ufix10_En10 / ufix12_En12 x Ceiling / Nearest crossed (Floor: ufix10_En10 only), the wider class with a 16-bit
# input locked to its five recorded (fraction, UseLastTableValue) pairs. A table fraction below the intermediate
# fraction (Wt + Fi - Ft = 33 / 34 / 35): the recordings fit only F = Wt + Fi - Ft (F = 32 differs on each); locked to
# the recorded (input, table) pairs under Ceiling -- other roundings, inputs, table fractions stay refused.
LUT2D_SPEED_ASIC_WIDE = frozenset(
    # inputs x Ceiling / Nearest recorded as a full 2 x 2; Floor recorded with ufix10_En10 only -- ufix12_En12 under
    # Floor is not recorded and stays refused
    [((0, w, w), (0, 32, 4), (0, 16, 4), (0, 32, 4), r, "off") for w in (10, 12) for r in ("Ceiling", "Nearest")] +
    [((0, 10, 10), (0, 32, 4), (0, 16, 4), (0, 32, 4), "Floor", "off")] +
    [((0, 16, 8), (0, 32, f), (0, 16, f), (0, 32, f), "Ceiling", u)
     for f, u in ((0, "off"), (2, "off"), (4, "on"), (8, "off"), (8, "on"))] +
    # Wt + Fi - Ft = 33..35, Ceiling only: ufix12_En12 with table fixdt(0,32,3) / (0,32,2) / (0,32,1), ufix10_En10
    # with fixdt(0,32,2)
    [((0, w, w), (0, 32, ft), (0, 16, 4), (0, 32, 4), "Ceiling", "off")
     for w, ft in ((12, 3), (12, 2), (12, 1), (10, 2))])


def lut2d_speed_asic_wide_types(p, it, tt, asic):
    """The type-level part of LUT2D_SPEED_ASIC_WIDE (what the step-overflow and falling-segment gates can see):
    ASIC/FPGA, Speed, saturation on, Linear point-slope with Clip, an explicit intermediate type, inherited fraction
    type, and a recorded (table, intermediate) pair."""
    return bool(asic) and isinstance(it, tuple) and isinstance(tt, tuple) and \
        str(p.get("InternalRulePriority", "Speed")).strip() == "Speed" and \
        str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "on" and \
        str(p.get("InterpMethod", "")).strip() == "Linear point-slope" and \
        str(p.get("ExtrapMethod", "Clip")).strip() == "Clip" and \
        str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip().startswith("Inherit") and \
        not str(p.get("IntermediateResultsDataTypeStr", "")).strip().startswith("Inherit") and \
        any(tuple(tt) == k[1] and tuple(it) == k[2] for k in LUT2D_SPEED_ASIC_WIDE)


def lut2d_speed_asic_wide_recorded(p, it, tt, out_t, ins, asic):
    """True on the recorded tuples LUT2D_SPEED_ASIC_WIDE (both input types, the table / intermediate / output types,
    rounding, UseLastTableValue; Binary search, breakpoints of the input's type, no full-precision option)."""
    if not lut2d_speed_asic_wide_types(p, it, tt, asic) or not ins or len(ins) < 2 or \
            tuple(ins[0]) != tuple(ins[1]) or not isinstance(out_t, tuple):
        return False
    if str(p.get("ApplyFullPrecisionForLinearInterpolation", "off")).strip() == "on" or \
            any(str(p.get("BreakpointsForDimension%d%s" % (k, "DataTypeStr"), "Inherit: Same as corresponding input")).strip()
                != "Inherit: Same as corresponding input" for k in (1, 2)):
        return False
    key = (tuple(ins[0]), tuple(tt), tuple(it), tuple(out_t), str(p.get("RndMeth", "Floor")).strip(),
           "on" if str(p.get("UseLastTableValue", "off")).strip() == "on" else "off")
    return key in LUT2D_SPEED_ASIC_WIDE


# LUT_SO_2D cells recorded with inputs wider than 16 bits: the full recorded tuples (host; table, intermediate, output
# type, RndMeth, UseLastTableValue, saturation, both input types; fraction type fixdt(0,16,15)), native recordings of 4
# words each
LUT_SO_2D_WIDE_INS = frozenset([
    ((1, 16, 0), (1, 16, 0), (1, 16, 0), "Floor", "off", "off", (1, 24, 9), (1, 24, 9)),
    ((1, 16, 0), (1, 16, 0), (1, 16, 0), "Floor", "off", "off", (1, 25, 9), (1, 25, 9)),
    ((1, 16, 0), (1, 16, 0), (0, 8, 0), "Floor", "off", "off", (1, 25, 9), (1, 25, 9)),    # output uint8
    ((1, 16, 1), (1, 16, 1), (1, 16, 0), "Floor", "off", "off", (1, 25, 9), (1, 25, 9)),   # table = intermediate sfix16_En1
])


def lut_step_overflow_recorded(dims, it, tt, p, asic, inherited, bt=None, out_t=None, ins=None):
    """A linear point-slope table with a table value or a step between neighbouring table values outside the
    intermediate type: True on the span the recordings answer, where the engine's arithmetic holds with the step
    taken exactly (1-D recordings bit-exact on every recorded design).
      1-D, inherited fraction type, signed intermediate: any table relation, hardware, rounding, saturation -- except
          saturation on with table type = intermediate type on the host: there the 32-bit (magnitude) case, and with
          InternalRulePriority Speed the recorded (word, rounding) pairs LUT_SO_HOST_SAME_SAT;
      1-D, explicit fraction type: the recorded tuples LUT_SO_1D_EXPLICIT, either hardware, saturation on / off;
      1-D, inherited fraction type, unsigned intermediate = table type, saturation off: ASIC/FPGA, or the host with a
          32-bit table (the magnitude term; 8 / 16 bits on the host keep their own rising-step check);
      2-D: only the recorded cells LUT_SO_2D (fraction type fixdt(0,16,15), both input types (ins) of 8..16 bits, or
          the full recorded tuples of LUT_SO_2D_WIDE_INS for wider inputs; the cells recorded
          by one design with their recorded rounding and UseLastTableValue off); the inherited fraction type on the
          (table, intermediate) pairs of LUT2D_SPEED_ASIC_WIDE (the rest of the tuple is checked by
          lut2d_inherited_fraction).
    On the host an unsigned breakpoint type under InternalRulePriority Speed (the fraction floor of
    lut1d_inherited_fraction) is not recorded with such a step (one recorded design differs with any slope rule)
    and stays refused. Everything else stays refused (an unsigned intermediate that is not the table type in 1-D;
    other 2-D cells; n-D tables)."""
    if not (isinstance(it, tuple) and isinstance(tt, tuple)) or \
            str(p.get("InterpMethod", "")).strip() != "Linear point-slope" or \
            str(p.get("ExtrapMethod", "Clip")).strip() != "Clip":
        return False
    sat = str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "on"
    same = tuple(it) == tuple(tt)
    rnd = str(p.get("RndMeth", "Floor")).strip()
    if dims == 2:
        if inherited and lut2d_speed_asic_wide_types(p, it, tt, asic):
            return True   # LUT2D_SPEED_ASIC_WIDE; the full tuple is checked by lut2d_inherited_fraction
        if _frac_text(p) != "fixdt(0,16,15)":
            return False
        cell = (it[0], it[1], tt[0], tt[1], same, bool(asic), "on" if sat else "off")
        rnds = LUT_SO_2D.get(cell, False)
        if not (rnds is None or (rnds is not False and rnd in rnds and
                                 str(p.get("UseLastTableValue", "off")).strip() == "off")):
            return False
        ins2 = [tuple(t) for t in (ins or ())[:2] if isinstance(t, (tuple, list))]
        if len(ins2) != 2:
            return False   # the input types decide (recorded with 8..16-bit inputs)
        if all(8 <= t[1] <= 16 for t in ins2):
            return True
        return not asic and isinstance(out_t, (tuple, list)) and \
            (tuple(tt), tuple(it), tuple(out_t), rnd, str(p.get("UseLastTableValue", "off")).strip(),
             "on" if sat else "off", ins2[0], ins2[1]) in LUT_SO_2D_WIDE_INS
    if dims != 1:
        return False
    if not inherited:
        ftxt = _frac_text(p)
        return it[0] == 1 and not same and (ftxt, tuple(it[:2]), tuple(tt[:2]), rnd) in LUT_SO_1D_EXPLICIT
    if not asic and isinstance(bt, tuple) and bt[0] == 0 and \
            str(p.get("InternalRulePriority", "Speed")).strip() == "Speed":
        return False
    mag = lut1d_magnitude_slope(tt, it, asic)
    explicit_it = not str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip().startswith("Inherit")
    host_same_sat = sat and same and not asic and not mag and \
        str(p.get("InternalRulePriority", "Speed")).strip() == "Speed" and (it[1], rnd) in LUT_SO_HOST_SAME_SAT
    if it[0] == 1 and dims == 1 and (
            (explicit_it and same and sat and not host_same_sat) or
            (asic and not explicit_it and it[1] < tt[1] and not sat) or
            (asic and explicit_it and it[1] > tt[1] and sat and isinstance(bt, tuple) and bt[0] == 1)):
        # cells with no native-answered design: an explicit signed intermediate type equal to the table type with
        # saturation on outside the host cell LUT_SO_HOST_SAME_SAT (any hardware; recorded on the host for 8 / 16 / 24
        # bits x Floor / Nearest, Speed: R2_A1..A6),
        # ASIC/FPGA "Same as output" narrower than the table with saturation off, and ASIC/FPGA explicit wider
        # intermediate with saturation on and signed breakpoints
        return False
    if it[0] == 1:
        if sat and same and not asic and not mag:
            return str(p.get("InternalRulePriority", "Speed")).strip() == "Speed" and \
                (it[1], rnd) in LUT_SO_HOST_SAME_SAT and lut_so_host_same_sat_out_ok(it, out_t, p)
        return True
    return same and not sat and (asic or tt[1] == 32)


def lut_so_host_same_sat_out_ok(it, out_t, p=None):
    """The output side of the host cell LUT_SO_HOST_SAME_SAT. Output type = intermediate type: every recorded word
    equal (golden lut_nd3_stepoverflow_native R2_A1..A6; a [-32768 32767] int16 table at 1/4, 2/4, 3/4). Another output
    type: recorded with the int16 intermediate under Nearest only (l1_0372 signed, l1_0164 unsigned, and the
    native recordings of the [-32768 32767] table into ufix16_En8 / sfix16_En8 and of l1_0372's table into ufix16_En8),
    where the slope term f * (y1 - y0) saturates to the intermediate type (lut_so_host_same_sat_narrow_term); other
    words / roundings with an output other than the intermediate type, and unresolved output types, are refused."""
    if not isinstance(out_t, tuple):
        return False
    if tuple(out_t) == tuple(it):
        return True
    return p is not None and it[1] == 16 and str(p.get("RndMeth", "Floor")).strip() == "Nearest"


def lut_so_host_same_sat_narrow_term(p, it, tt, out_t, asic):
    """True in the host cell LUT_SO_HOST_SAME_SAT with an output type other than the intermediate type: the slope term
    f * (y1 - y0) is rounded and saturated to the intermediate type before y0 is added (native: the int16 table
    [-32768 32767] at 3/4 gives -1 before the output cast -- 0 in ufix16_En8, -1.0 in sfix16_En8 -- where the unsaturated
    term gives 16383; l1_0372's six differing steps give -1.0 likewise; with output = intermediate the unsaturated term
    holds: 16383, lut1d_wide_term). Steps whose term fits the intermediate type are the same under both forms."""
    if asic or not (isinstance(it, tuple) and isinstance(tt, tuple) and isinstance(out_t, tuple)):
        return False
    return (it[0] == 1 and tuple(it) == tuple(tt) and tuple(out_t) != tuple(it)
            and str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "on"
            and str(p.get("InternalRulePriority", "Speed")).strip() == "Speed"
            and (it[1], str(p.get("RndMeth", "Floor")).strip()) in LUT_SO_HOST_SAME_SAT
            and not lut1d_magnitude_slope(tt, it, asic))


# The cell "ASIC/FPGA, unsigned table type = intermediate type, a falling segment, saturation off" of the linear
# point-slope table (): the slope term of a falling step
# is cast into the unsigned intermediate type (wrapped), and Simulink's result is recorded only on the spans below.
# Each entry is a block of recorded values: a tuple is answered when every field lies in the entry's set -- a set
# with more than one value only where the recording crossed it with the entry's other sets (full products); the
# other axes stay at their recorded values; bps None: every breakpoint type is its input's type. Common to all: output type = table type = intermediate type, saturation
# off, Clip, InternalRulePriority Speed. Fields: dimensions, input types, breakpoint types, table type, rounding,
# (UseLastTableValue, FractionDataTypeStr).
_INH = "Inherit: Inherit via internal rule"
_U8E2, _U16E8, _U32E16 = (0, 8, 2), (0, 16, 8), (0, 32, 16)
_S16E8 = (1, 16, 8)
_RND5 = ("Floor", "Ceiling", "Nearest", "Zero", "Simplest")
LUT_ASIC_UFALL = [
    # recordings a4 slopemap slope1d_asic_off_Flo_a / _b: table x fraction type crossed
    dict(dims={1}, ins={(_S16E8,)}, bps={(_S16E8,)}, tt={_U8E2, _U16E8, _U32E16}, rnd={"Floor"},
         uf={("off", "fixdt(0,8,7)"), ("off", "fixdt(0,16,15)"), ("off", "fixdt(0,32,31)")}),
    # a4 slopemap slope2d_asic_off_Flo: the 2-D table, table x fraction type crossed
    dict(dims={2}, ins={(_S16E8, _S16E8)}, bps={(_S16E8, _S16E8)}, tt={_U8E2, _U16E8}, rnd={"Floor"},
         uf={("off", "fixdt(0,8,7)"), ("off", "fixdt(0,16,15)"), ("off", "fixdt(0,32,31)")}),
    # a4 itrange itrange_unsigned_so_asic: table x rounding x (UseLastTableValue, fraction) crossed; the fraction type
    # was recorded paired with UseLastTableValue (fixdt(0,16,15) off, fixdt(0,16,16) on), not crossed with it
    dict(dims={1}, ins={(_S16E8,)}, bps={(_S16E8,)}, tt={(0, 8, 0), (0, 12, 4), _U16E8},
         rnd={"Floor", "Nearest", "Zero"}, uf={("off", "fixdt(0,16,15)"), ("on", "fixdt(0,16,16)")}),
    # a4 itrange itrange_2d_asic: the 2-D table, rounding x (UseLastTableValue, fraction) crossed
    dict(dims={2}, ins={(_S16E8, _S16E8)}, bps={(_S16E8, _S16E8)}, tt={(0, 8, 0)}, rnd={"Floor", "Nearest"},
         uf={("off", "fixdt(0,16,15)"), ("on", "fixdt(0,16,16)")}),
] + [
    # recordings lu_013 / 037 / 061 / 085 / 109: fraction type fixdt(0,16,15), input ufix12_En6,
    # Ceiling; table x UseLastTableValue not crossed -- the recorded pairs
    dict(dims={1}, ins={((0, 12, 6),)}, bps={((0, 12, 6),)}, tt={t_}, rnd={"Ceiling"}, uf={(u_, "fixdt(0,16,15)")})
    for t_, u_ in (((0, 16, 0), "off"), ((0, 16, 4), "on"), ((0, 16, 4), "off"), ((0, 16, 2), "off"),
                   ((0, 16, 8), "on"))
] + [
    # lu_001 / 025 / 049 / 073 / 097: inherited fraction type, input ufix8_En4, Ceiling; the recorded pairs
    dict(dims={1}, ins={((0, 8, 4),)}, bps={((0, 8, 4),)}, tt={t_}, rnd={"Ceiling"}, uf={(u_, _INH)})
    for t_, u_ in (((0, 16, 4), "off"), ((0, 16, 8), "on"), ((0, 16, 2), "off"), ((0, 16, 0), "on"))
] + [
    # the ASIC development modules (inherited fraction type): recordings blocks_asic_lut1d_dev 6302/20,
    # recordings blocks_lut_inh_asic_dev 8310/2 and 8316/2
    dict(dims={1}, ins={((1, 20, -1),)}, bps={((1, 20, -1),)}, tt={(0, 9, 13)}, rnd={"Simplest"}, uf={("off", _INH)}),
    dict(dims={1}, ins={((0, 19, -3),)}, bps={((0, 26, 1),)}, tt={(0, 19, -3)}, rnd={"Simplest"}, uf={("off", _INH)}),
    dict(dims={1}, ins={((0, 12, -1),)}, bps={((0, 17, 1),)}, tt={(0, 12, -1)}, rnd={"Nearest"}, uf={("off", _INH)}),
] + [
    # recordings (, 418 models, all bit-exact with the wrapped slope term; every
    # table has rising steps and falling steps above and below half the type's range; breakpoints of the input's
    # type). Each entry is the full product the package recorded, so every tuple below is a recorded one.
    # A (160): inherited fraction type, input x rounding x table x UseLastTableValue
    dict(dims={1}, ins={(_S16E8,), ((0, 8, 4),), ((1, 12, 6),), (_U16E8,)}, bps=None,
         tt={_U16E8, (0, 16, 4), _U8E2, _U32E16}, rnd=set(_RND5), uf={("off", _INH), ("on", _INH)}),
    # B (210): explicit fraction type, input x rounding x table x (UseLastTableValue, fraction);
    # fixdt(0,16,16) was recorded with UseLastTableValue on only
    dict(dims={1}, ins={(_S16E8,), ((1, 12, 6),), ((0, 12, 6),)}, bps=None, tt={_U16E8, _U32E16}, rnd=set(_RND5),
         uf={(u_, f_) for u_ in ("off", "on") for f_ in ("fixdt(0,8,7)", "fixdt(0,16,15)", "fixdt(0,32,31)")} |
            {("on", "fixdt(0,16,16)")}),
    # C (48): the 2-D table, input pair x table x rounding x fraction (fixdt(0,16,15) / inherited) x
    # UseLastTableValue; the inherited fraction there is F = intermediate word (lut2d_inherited_fraction)
    dict(dims={2}, ins={(_S16E8, _S16E8), ((0, 8, 4), (0, 8, 4))}, bps=None, tt={_U16E8, (0, 8, 0)},
         rnd={"Floor", "Nearest", "Zero"},
         uf={(u_, f_) for u_ in ("off", "on") for f_ in ("fixdt(0,16,15)", _INH)}),
]


def lut_asic_ufall_cell(dims, p, it, tt, asic, falling):
    """True when a linear point-slope table lies in the ASIC/FPGA unsigned table = intermediate falling cell with
    saturation off (the caller refuses saturation on separately: )."""
    return bool(asic and falling and isinstance(it, tuple) and isinstance(tt, tuple) and it[0] == 0 and
                tuple(it) == tuple(tt) and str(p.get("InterpMethod", "")).strip() == "Linear point-slope" and
                str(p.get("SaturateOnIntegerOverflow", "off")).strip() != "on")


def lut_asic_ufall_recorded(dims, p, it, tt, out_t, ins, bts):
    """The recorded span of the cell above (LUT_ASIC_UFALL); ins / bts: the input and breakpoint types per
    dimension. Returns None when recorded, else the reason (one line)."""
    if not (isinstance(out_t, tuple) and tuple(out_t) == tuple(tt) == tuple(it)):
        return "an output type %s other than the table / intermediate type (recorded: all three equal)" % \
            (_tstr_short(out_t) if isinstance(out_t, tuple) else out_t)
    if str(p.get("ExtrapMethod", "Clip")).strip() != "Clip" or \
            str(p.get("InternalRulePriority", "Speed")).strip() != "Speed":
        return "ExtrapMethod / InternalRulePriority other than Clip / Speed (recorded: those only)"
    if any(not isinstance(t_, (tuple, list)) for t_ in list(ins) + list(bts)):
        return "a non-fixed-point input or breakpoint type"
    key = dict(dims=dims, ins=tuple(tuple(t_) for t_ in ins), bps=tuple(tuple(t_) for t_ in bts), tt=tuple(tt),
               rnd=str(p.get("RndMeth", "Floor")).strip(),
               uf=(str(p.get("UseLastTableValue", "off")).strip(),
                   _frac_text(p, _INHERIT_RULE)))
    if any(all((key["bps"] == key["ins"]) if e[k] is None else (key[k] in e[k]) for k in key)
           for e in LUT_ASIC_UFALL):
        return None
    return "table %s, inputs %s, breakpoints %s, %s, UseLastTableValue %s, fraction type %s is not a recorded " \
        "combination" % (_tstr_short(tt), "/".join(_tstr_short(t_) for t_ in key["ins"]),
                         "/".join(_tstr_short(t_) for t_ in key["bps"]), key["rnd"], key["uf"][0], key["uf"][1])

# Three cells of the 1-D linear point-slope table with a falling segment on an unsigned intermediate type
# (;, then the crosses
# recordings, 1,928 models, every cell with two table shapes):
#  CAST -- the unsigned intermediate type is NOT the table type (either hardware), inherited fraction type: the
#     slope term R(f * (y1 - y0)) is cast into the intermediate type with the block's overflow mode (wrapped;
#     saturation on: a negative term becomes 0) and added to y0 there; the fraction has F = Wt + Fi - Ft bits (the
#     Speed rule of lut1d_inherited_fraction); on the host with an unsigned breakpoint type (16-bit container) a
#     table word under 16 bits counts as 16, F = max(Wt, 16) + Fi - Ft (cross groups A / B: 84 designs fit 16
#     bits only, 24 with a 16-bit table 14 bits only).
#     Earlier recordings 21 of 21 bit-exact (recordings lu_* 20, recordings
#     bp_03); cross groups A 320, B 216, C1 92 of 96 (4 stop at a fraction that rounds to 1 under
#     Convergent with UseLastTableValue on, lut1d_frac_carry), C2 32: all equal.
#  HOST8 -- x86-64, table type = intermediate type, unsigned 8 bits, a SIGNED breakpoint type, inherited fraction
#     type: the magnitude term (lut1d_magnitude_slope) with F = Wt + Fi - Ft = 8 fraction bits -- not the 16 of the
#     unsigned-input designs (recordings). 13 of 13 earlier designs (recordings
#     D7 / D8, lu_000 / 024 / 048 / 072 / 096, recordings fd_00 / 01 / 06 / 07, sp_00 / sp_01
#     xcont) and cross groups D1 320, D2 24, D3 24 (signed 16-bit inputs: the same rule) bit-exact.
#  EXPLICIT (F32) -- x86-64, table type = intermediate type = output type, unsigned 8 / 16 bits, an explicit
#     unsigned fraction type fixdt(0,Wf,Ff): the signed term (cast into the intermediate type) where Ff + Wt > 32,
#     the magnitude term where Ff + Wt <= 32 (Wt the table word). Cross group E, 896 of 896 bit-exact: fixdt(0,32,31)
#     and fixdt(0,32,30) signed with both table words, fixdt(0,24,23) signed with 16-bit and magnitude with 8-bit
#     tables, fixdt(0,17,16) / fixdt(0,16,15) / fixdt(0,8,7) magnitude (the other term misses every Floor /
#     Simplest design of its cell; Zero cannot tell them apart).
# Each cell is answered on its recorded spans only: an entry is a full product the recording crossed (every tuple
# of the product recorded, with two table shapes); the tuples recorded singly stay tuples. Common to all: Clip,
# InternalRulePriority Speed; in the spans the breakpoints have the input's type.
_F, _T = False, True
_OFFON = frozenset(["off", "on"])
# CAST spans: hardware, inputs, (table, intermediate, output) triples, roundings, saturation, UseLastTableValue,
# skipped (triple, rounding, UseLastTableValue) cells
LUT_UFALL_CAST_SPANS = (
    # cross group A (host, saturation off, output = table type)
    dict(asic=_F, ins=frozenset([(1, 12, 6), (1, 8, 4), (1, 16, 8), (0, 12, 6)]),
         types=frozenset([((0, 8, 2), (0, 16, 2), (0, 8, 2)), ((0, 8, 4), (0, 16, 4), (0, 8, 4)),
                          ((0, 12, 4), (0, 16, 4), (0, 12, 4)), ((0, 16, 4), (0, 32, 4), (0, 16, 4))]),
         rnd=frozenset(["Floor", "Nearest", "Zero", "Simplest", "Ceiling"]), sat=frozenset(["off"]), ult=_OFFON,
         skip=frozenset()),
    # cross group B (host, a signed table; the third triple: output = intermediate type)
    dict(asic=_F, ins=frozenset([(1, 10, 8), (1, 12, 6), (0, 10, 4)]),
         types=frozenset([((1, 16, 4), (0, 16, 4), (1, 16, 4)), ((1, 8, 4), (0, 8, 4), (1, 8, 4)),
                          ((1, 16, 10), (0, 16, 8), (0, 16, 8))]),
         rnd=frozenset(["Floor", "Nearest", "Simplest"]), sat=_OFFON, ult=_OFFON, skip=frozenset()),
    # cross group C1 (ASIC/FPGA, saturation off, output = table type); the cell (ufix8_En4 in ufix16_En4, Convergent,
    # UseLastTableValue on) whose four designs reach a fraction that rounds to 1 is answered since: the
    # fraction saturates below 1 there (lut1d_frac_carry, LUT1D_ASIC_CONVERGENT_SAT)
    dict(asic=_T, ins=frozenset([(0, 12, 6), (1, 12, 6)]),
         types=frozenset([((0, 16, 4), (0, 32, 4), (0, 16, 4)), ((0, 16, 2), (0, 32, 2), (0, 16, 2)),
                          ((0, 8, 4), (0, 16, 4), (0, 8, 4))]),
         rnd=frozenset(["Floor", "Nearest", "Zero", "Convergent"]), sat=frozenset(["off"]), ult=_OFFON,
         skip=frozenset()),
    # cross group C2 (ASIC/FPGA, a signed 8-bit table, saturation on)
    dict(asic=_T, ins=frozenset([(0, 8, 4), (1, 8, 4)]),
         types=frozenset([((1, 8, 0), (0, 8, 0), (1, 8, 0)), ((1, 8, 4), (0, 8, 4), (1, 8, 4))]),
         rnd=frozenset(["Floor", "Zero"]), sat=frozenset(["on"]), ult=_OFFON, skip=frozenset()),
)
# CAST tuples recorded singly (hardware, input, breakpoint type, table, intermediate, output, rounding, saturation,
# UseLastTableValue). Two host tuples with unsigned breakpoints were withdrawn on (one recording each did
# not fix the fraction length) and are answered again since recordings  re-recorded
# them with new breakpoints / tables: the fraction length F is then fixed per tuple (LUT_UFALL_CAST_F below)
LUT_UFALL_CAST = frozenset([
    # lu_*_i16_narrower_falling (host, Simplest, table uint8 in a uint16 intermediate)
    (_F, (1, 12, 6), (1, 12, 6), (0, 8, 0), (0, 16, 0), (0, 8, 0), "Simplest", "off", "off"),
    (_F, (1, 12, 6), (1, 12, 6), (0, 8, 0), (0, 16, 0), (0, 8, 0), "Simplest", "off", "on"),
    # lu_*_i16_signed_fullscale (host, saturation on, int16 in a uint16 intermediate)
    (_F, (1, 10, 8), (1, 10, 8), (1, 16, 0), (0, 16, 0), (1, 16, 0), "Simplest", "on", "off"),
    # lu_*_i32_narrower_risefall (ASIC/FPGA, Convergent, table ufix16_En16 in a 32-bit intermediate)
    (_T, (0, 12, 6), (0, 12, 6), (0, 16, 16), (0, 32, 16), (0, 16, 16), "Convergent", "off", "off"),
    # lu_006 / 030 / 054 / 078 / 102 _1d_i8_wider_fullscale
    # (host, input sfix16_En8, a 16-bit table in an 8-bit intermediate, Floor, saturation on): every step equal with
    # the cast term and F = Wt + Fi - Ft = 16 (the recordings fit any F >= 15; every rule of this cell -- the Speed
    # rule, the host's unsigned-breakpoint floor max(Wt, 16) + Fi - Ft, which does not apply to these signed
    # breakpoints -- gives 16, none fewer)
    (_F, (1, 16, 8), (1, 16, 8), (0, 16, 2), (0, 8, 2), (0, 16, 2), "Floor", "on", "off"),   # lu_006 / 054
    (_F, (1, 16, 8), (1, 16, 8), (0, 16, 2), (0, 8, 2), (0, 16, 2), "Floor", "on", "on"),    # lu_078
    (_F, (1, 16, 8), (1, 16, 8), (0, 16, 0), (0, 8, 0), (0, 16, 0), "Floor", "on", "on"),    # lu_030
    (_F, (1, 16, 8), (1, 16, 8), (0, 16, 4), (0, 8, 4), (0, 16, 4), "Floor", "on", "off"),   # lu_102
    # recordings bp_05_out16_8 + recordings ll1_bp05_new (F = 16, below)
    (_F, (0, 10, 4), (0, 10, 4), (1, 12, 4), (0, 16, 8), (0, 16, 8), "Simplest", "off", "off"),
    # recordings ptie_lut1d_bp_tab_fixedin_u12_4_k37_Floor + recordings ll2_ptie_new (F = 12)
    (_F, (0, 16, 8), (0, 12, 4), (0, 12, 4), (0, 16, 4), (0, 12, 4), "Floor", "off", "off"),
])
# The fraction length of the two host tuples above with an unsigned breakpoint type, fixed by their recordings
# (recordings; F scanned 4..33 with the cast term): ll1_bp05_new is equal with F = 16
# only, ll2_ptie_new with F = 12 only (the earlier designs: 9..20 and 6..20). Both are the plain Speed rule
# Wt + Fi - Ft, not the cross groups' max(Wt, 16) + Fi - Ft (20 and 16 here: both differ). No one rule written so
# far fits these two and cross groups A / B together (A's ufix12_En4 table in ufix16_En4 with ufix12_En6 breakpoints
# needs 16, ptie's same table / intermediate pair with ufix12_En4 breakpoints and a ufix16_En8 input needs 12), so
# the value is kept per recorded tuple
LUT_UFALL_CAST_F = {
    (_F, (0, 10, 4), (0, 10, 4), (1, 12, 4), (0, 16, 8), (0, 16, 8), "Simplest", "off", "off"): 16,
    (_F, (0, 16, 8), (0, 12, 4), (0, 12, 4), (0, 16, 4), (0, 12, 4), "Floor", "off", "off"): 12,
}
# HOST32 tuples (lu_008 / 032 / 056 / 080 / 104 _1d_i32_wider_falling, host):
# table = intermediate = output type, unsigned 32 bits, a signed breakpoint type (the input's), inherited fraction
# type, saturation on. The magnitude term of a 32-bit table (lut1d_magnitude_slope) with the Speed rule's fraction
# F = Wt + Fi - Ft = 32 under the host's 32-bit word cap: fixdt(0,32,31) with UseLastTableValue off, fixdt(0,32,32)
# with it on (each fits its designs only: 31 misses the 'on' designs, 32 the 'off' ones; F 6..30 miss all five).
# No axis was crossed: (input, table, rounding, saturation, UseLastTableValue) as recorded
LUT_HOST_UFALL32 = frozenset([
    ((1, 8, 4), (0, 32, 2), "Nearest", "on", "off"),    # lu_008
    ((1, 8, 4), (0, 32, 16), "Nearest", "on", "on"),    # lu_032
    ((1, 8, 4), (0, 32, 16), "Nearest", "on", "off"),   # lu_056 / 104
    ((1, 8, 4), (0, 32, 0), "Nearest", "on", "on"),     # lu_080
])
# HOST8 spans: inputs (= breakpoint types), tables (= intermediate types), output (None: the table type),
# roundings, UseLastTableValue; saturation off
LUT_HOST_UFALL8 = (
    # cross group D1; with recordings D7 / D8, lu_000 / 024 / 048 / 072 / 096, fd_00 / 01 / 06 / 07
    dict(ins=frozenset([(1, 8, 4), (1, 12, 4), (1, 12, 6), (1, 10, 8)]),
         tt=frozenset([(0, 8, 0), (0, 8, 2), (0, 8, 4), (0, 8, 6)]), out=None,
         rnd=frozenset(["Floor", "Nearest", "Zero", "Simplest", "Ceiling"]), ult=_OFFON),
    # cross group D2 (output fixdt(1,16,8)); with recordings sp_00 / sp_01 xcont
    dict(ins=frozenset([(1, 8, 4), (1, 12, 6)]), tt=frozenset([(0, 8, 2), (0, 8, 6)]), out=(1, 16, 8),
         rnd=frozenset(["Floor", "Nearest", "Zero"]), ult=frozenset(["off"])),
    # cross group D3 (signed 16-bit inputs)
    dict(ins=frozenset([(1, 16, 8), (1, 16, 4), (1, 16, 0)]), tt=frozenset([(0, 8, 0), (0, 8, 2)]), out=None,
         rnd=frozenset(["Floor", "Nearest"]), ult=frozenset(["off"])),
    # recordings group 4 : input sfix16_En8, tables ufix8_En4 / ufix8_En6, output = the
    # table type or fixdt(1,16,8), Floor / Zero / Nearest, two table shapes -- 24 of 24 equal with F = 8 only (6..17
    # scanned); with recordings sp_04 / sp_05 xcont. Only sfix16_En8 was crossed with these tables
    dict(ins=frozenset([(1, 16, 8)]), tt=frozenset([(0, 8, 4), (0, 8, 6)]), out=None,
         rnd=frozenset(["Floor", "Nearest", "Zero"]), ult=frozenset(["off"])),
    dict(ins=frozenset([(1, 16, 8)]), tt=frozenset([(0, 8, 4), (0, 8, 6)]), out=(1, 16, 8),
         rnd=frozenset(["Floor", "Nearest", "Zero"]), ult=frozenset(["off"])),
)
# EXPLICIT span (cross group E; with recordings fd_04 / 05 / 10 / 11 / 16 / 17 / 22 / 23): inputs
# (= breakpoint types), tables (= intermediate = output types), roundings, (UseLastTableValue, fraction type)
LUT_HOST_UFALL_F32 = dict(
    ins=frozenset([(1, 8, 4), (1, 12, 6), (1, 16, 8), (0, 12, 6)]),
    tt=frozenset([(0, 8, 2), (0, 8, 0), (0, 16, 4), (0, 16, 0)]),
    rnd=frozenset(["Floor", "Nearest", "Zero", "Simplest"]),
    fracs=frozenset([("off", (0, 32, 31)), ("on", (0, 32, 31)), ("off", (0, 32, 30)), ("off", (0, 24, 23)),
                     ("off", (0, 17, 16)), ("off", (0, 16, 15)), ("off", (0, 8, 7))]))


def _lut_ufall_common(p, in_t, tt, it, out_t):
    """The fields the three cells above share, or None: (breakpoint type, rounding, saturation, UseLastTableValue,
    fraction type string)."""
    if not (isinstance(in_t, tuple) and isinstance(tt, tuple) and isinstance(it, tuple) and isinstance(out_t, tuple)):
        return None
    if str(p.get("InterpMethod", "")).strip() != "Linear point-slope" or \
            str(p.get("ExtrapMethod", "Clip")).strip() != "Clip" or \
            str(p.get("InternalRulePriority", "Speed")).strip() != "Speed" or it[0] != 0:
        return None
    try:
        bt = _lut_type(str(p.get("BreakpointsForDimension1DataTypeStr", "Inherit: Same as corresponding input")),
                       tuple(in_t))
    except (ValueError, KeyError):
        return None
    if not isinstance(bt, tuple):
        return None
    return (tuple(bt), str(p.get("RndMeth", "Floor")).strip(),
            str(p.get("SaturateOnIntegerOverflow", "off")).strip(), str(p.get("UseLastTableValue", "off")).strip(),
            _frac_text(p, _INHERIT_RULE))


def lut_ufall_cast_recorded(p, in_t, tt, it, out_t, asic):
    """Cell CAST above: a recorded span or tuple with an unsigned intermediate type other than the table type."""
    c = _lut_ufall_common(p, in_t, tt, it, out_t)
    if c is None or tuple(it) == tuple(tt) or not c[4].startswith("Inherit"):
        return False
    if (bool(asic), tuple(in_t), c[0], tuple(tt), tuple(it), tuple(out_t), c[1], c[2], c[3]) in LUT_UFALL_CAST:
        return True
    tri = (tuple(tt), tuple(it), tuple(out_t))
    return c[0] == tuple(in_t) and any(
        e["asic"] == bool(asic) and tuple(in_t) in e["ins"] and tri in e["types"] and c[1] in e["rnd"] and
        c[2] in e["sat"] and c[3] in e["ult"] and (tri, c[1], c[3]) not in e["skip"] for e in LUT_UFALL_CAST_SPANS)


def lut_ufall_cast_pinned_f(p, in_t, tt, it, out_t, asic):
    """The fraction length LUT_UFALL_CAST_F fixes for a recorded CAST tuple, or None."""
    c = _lut_ufall_common(p, in_t, tt, it, out_t)
    if c is None or not c[4].startswith("Inherit"):
        return None
    return LUT_UFALL_CAST_F.get((bool(asic), tuple(in_t), c[0], tuple(tt), tuple(it), tuple(out_t), c[1], c[2], c[3]))


def lut_host_ufall8_recorded(p, in_t, tt, it, out_t, asic):
    """Cell HOST8 above: a recorded span of the host's unsigned 8-bit table = intermediate cell with a signed
    breakpoint type (the input's)."""
    c = _lut_ufall_common(p, in_t, tt, it, out_t)
    if c is None or asic or tuple(it) != tuple(tt) or not c[4].startswith("Inherit") or c[2] != "off" or \
            c[0] != tuple(in_t):
        return False
    return any(tuple(in_t) in e["ins"] and tuple(tt) in e["tt"] and
               tuple(out_t) == (tuple(tt) if e["out"] is None else e["out"]) and c[1] in e["rnd"] and c[3] in e["ult"]
               for e in LUT_HOST_UFALL8)


def lut_host_ufall32_recorded(p, in_t, tt, it, out_t, asic):
    """Cell HOST32 (LUT_HOST_UFALL32): the host's unsigned 32-bit table = intermediate = output type, a signed
    breakpoint type (the input's), an inherited fraction type, on the recorded tuples."""
    c = _lut_ufall_common(p, in_t, tt, it, out_t)
    if c is None or asic or not (tuple(it) == tuple(tt) == tuple(out_t)) or tt[0] != 0 or tt[1] != 32 or \
            c[0] != tuple(in_t) or c[0][0] != 1 or not c[4].startswith("Inherit"):
        return False
    return (tuple(in_t), tuple(tt), c[1], c[2], c[3]) in LUT_HOST_UFALL32


def lut_host_ufall_explicit_recorded(p, in_t, tt, it, out_t, asic):
    """Cell EXPLICIT above: the host's unsigned table = intermediate = output type with a recorded explicit
    fraction type; the fraction type (signed, word, fraction length) or None."""
    c = _lut_ufall_common(p, in_t, tt, it, out_t)
    e = LUT_HOST_UFALL_F32
    if c is None or asic or not (tuple(it) == tuple(tt) == tuple(out_t)) or c[0] != tuple(in_t) or c[2] != "off" or \
            c[4].startswith("Inherit") or tuple(in_t) not in e["ins"] or tuple(tt) not in e["tt"] or \
            c[1] not in e["rnd"]:
        return None
    try:
        ft = _named_type(c[4])
    except (ValueError, KeyError):
        return None
    return tuple(ft) if isinstance(ft, tuple) and (c[3], tuple(ft)) in e["fracs"] else None


def lut_host_ufall_f32_recorded(p, in_t, tt, it, out_t, asic):
    """Cell EXPLICIT above where the slope term is the signed one: the fraction length plus the table word exceeds
    32 bits (the recorded 32-bit fraction types, and fixdt(0,24,23) with a 16-bit table)."""
    ft = lut_host_ufall_explicit_recorded(p, in_t, tt, it, out_t, asic)
    return bool(ft is not None and ft[2] + tt[1] > 32)


def lut2d_magnitude_first(tt, asic):
    """2-D Linear on x86-64 with a 32-bit table type (the recorded ufix32_En4 table, ufix16_En4
    intermediate, Ceiling, saturation on): the falling slope terms along dimension 1, formed from two 32-bit
    table values, use the magnitude, y0 - round(f * (y0 - y1)), as the 1-D table does (lut1d_magnitude_slope); the
    step along dimension 2 is between two intermediate values and is cast into the intermediate type as before (the
    signed / magnitude form on both dimensions differs on 297 / 244 of 536 steps). Elsewhere (ASIC/FPGA, other table
    words) the signed term. Only the cells the step-overflow and falling-segment gates let through reach it."""
    return (not asic) and isinstance(tt, tuple) and tt[1] == 32


def lut1d_wide_term(p, it, tt):
    """Saturation on with a signed intermediate type that is the table type: Simulink rounds the slope term f * (y1 - y0)
    to the intermediate LSB without saturating it; only the sum y0 + term saturates (development
    recordings on ASIC/FPGA and the host, magnitude term; saturating the term misses 6 of 7). Where every step fits the intermediate type the term
    fits too and both forms agree."""
    return isinstance(it, tuple) and isinstance(tt, tuple) and it[0] == 1 and tuple(it) == tuple(tt) and \
        str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "on"


def _scaled(x, f):
    """(numerator, denominator) of x * 2^f."""
    x = Fraction(x)
    return (x.numerator << f, x.denominator) if f >= 0 else (x.numerator, x.denominator << -f)


def lut1d_magnitude_slope(tt, it, asic, p=None, in_t=None, out_t=None):
    """recordings: on the host, with a 32-bit table type, Simulink forms
    the slope term of a falling segment from the magnitude, y0 - round(f * (y0 - y1)) -- the signed difference of two
    32-bit values does not fit the long word. ASIC/FPGA (no native words) uses the signed term (516 / 516 tables)."""
    # recordings , 19 models, 968659 steps): also an unsigned 8 / 16-bit table type that is
    # the intermediate type (the library-default shape of a falling table): y0 - R(f * |y1 - y0|), f rounded first
    # rule IR (lut1d_speed_ir_ok): an unsigned 16-bit table under x86-64 Speed with the internal intermediate rule
    # recordings sp_06..17, g235 ls_00 / 13 / 16 ..., recordings B8: the signed term misses
    # every Floor design, the magnitude term matches every step)
    if (not asic) and p is not None and isinstance(tt, tuple) and tt[0] == 0 and tt[1] == 16 and \
            isinstance(in_t, tuple) and lut1d_speed_ir_ok(p, tuple(in_t), tt, out_t):
        return True
    if p is not None and lut_host_ufall_f32_recorded(p, in_t, tt, it, out_t, asic):
        return False   # the explicit 32-bit fraction type: the signed term (cell F32 above)
    return (not asic) and isinstance(tt, tuple) and (tt[1] == 32 or (
        tt[0] == 0 and tt[1] in (8, 16) and isinstance(it, tuple) and tuple(it) == tuple(tt)))


def _lut1d_plan_params(p):
    """The block parameters as a LUT1D_PLAN key: every value compared together with its type. None (no plan for this
    sample) where a value is not a str / int / bool / None."""
    key = []
    for k, v in p.items():
        if v is not None and type(v) not in (str, int, bool):
            return None
        key.append((k, type(v), v))
    return tuple(key)


def _lut1d_planned_setup(plan, pkey, p, in_t):
    """_lut_setup(p, in_t) through the plan: kept while the parameters and the input type stay the same. The samples
    share the kept lists read-only (_blk_lut1d and every function it calls only read them)."""
    key = (pkey, in_t)
    slot = plan.get("setup")
    if slot is None or slot[0] != key:
        slot = plan["setup"] = (key, _lut_setup(p, in_t))
    return slot[1]


def _lut1d_planned_fraction(plan, pkey, p, tq, it, out_t, tt, asic, bt, in_t):
    """lut1d_inherited_fraction through the plan: kept while the parameters, the table (the plan's own setup), the
    types and the hardware stay the same. A call that recorded deferred unsupported-lookup notifications records the
    same ones again on every reuse; where none can be recorded (LUT1D_UNSUPPORTED_HITS unset) such a call runs again
    (and raises). A call that raises is not kept."""
    key = (pkey, it, out_t, tt, asic, bt, in_t)
    slot = plan.get("fraction")
    hits = LUT1D_UNSUPPORTED_HITS.get()
    if slot is not None and slot[0] == key and slot[1] is tq and (hits is not None or not slot[3]):
        for h in slot[3]:
            hits.append(list(h))
        return slot[2]
    n0 = len(hits) if hits is not None else 0
    ft = lut1d_inherited_fraction(p, tq, it, out_t, tt, asic, bt, in_t)
    plan["fraction"] = (key, tq, ft, [list(h) for h in hits[n0:]] if hits is not None else [])
    return ft


def _lut_strict_fractions(bq):
    """True where bq has at least two entries, every entry is a Fraction and each is above the one before: the
    precondition under which _lut1d_planned_interval's binary search returns the linear scan's index."""
    return len(bq) >= 2 and all(type(b) is Fraction for b in bq) and all(b0 < b1 for b0, b1 in zip(bq, bq[1:]))


def _lut1d_planned_interval(plan, bq, uu, last):
    """The interval index k of the clipped input uu that _blk_lut1d's linear scan finds
    (k = 0; while k < last - 1 and uu >= bq[k + 1]: k += 1), through the plan. With Fractions (a total order, where
    not uu < b is exactly uu >= b) and strictly increasing breakpoints, uu >= bq[j] holds for j = 1 .. m - 1 and fails
    for j = m .. last - 1 (some m in 1 .. last), so the scan stops at k = m - 1; bisect_right(bq, uu, 1, last)
    returns that m. Equal values (uu on a breakpoint) take the breakpoint's own interval as the scan does; below
    bq[1] k = 0, at or above bq[last - 1] k = last - 1. The precondition is checked once per breakpoint list
    (the plan keeps the list it checked and the verdict); where it fails, or uu is not a Fraction, the linear scan
    runs as before."""
    slot = plan.get("interval")
    if slot is None or slot[0] is not bq:
        slot = plan["interval"] = (bq, _lut_strict_fractions(bq))
    if slot[1] and type(uu) is Fraction:
        return bisect_right(bq, uu, 1, last) - 1
    k = 0
    while k < last - 1 and uu >= bq[k + 1]:
        k += 1
    return k


LUT1D_LAGRANGE_SPAN = ("x86-64 host; input fixdt of 8..16 bits with the breakpoints inheriting its type, given as "
                       "explicit values; table fixdt or 'Inherit: Same as output' with at most 32 bits, at most 31 "
                       "fraction bits and Ft + 32 - Wt >= 4; explicit fixdt output of at most 32 bits; IntermediateResultsDataTypeStr "
                       "explicit fixdt, 'Inherit: Same as output' or 'Inherit: Inherit via internal rule'; "
                       "FractionDataTypeStr inherited; InternalRulePriority Speed; ExtrapMethod Clip; every RndMeth, "
                       "saturation on / off, UseLastTableValue on / off")


def lut1d_lagrange_why(p, in_t, asic):
    """None when a 1-D Linear Lagrange table lies in the span the native grids record (LUT1D_LAGRANGE_SPAN, native
    grids LAG_1..2 / the recordings), else the reason it is refused."""
    if asic:
        if lut1d_lagrange_asic(p, in_t):
            return None
        return "ASIC/FPGA hardware is not recorded for Linear Lagrange (x86-64 only)"
    if not (isinstance(in_t, tuple) and len(in_t) == 3 and (8 <= in_t[1] <= 16 or lut1d_lagrange_wide(p, in_t))):
        return "input type %s: recorded with fixed-point inputs of 8..16 bits only" % (in_t,)
    if str(p.get("BreakpointsSpecification", "Explicit values")).strip() != "Explicit values":
        return "BreakpointsSpecification %r: recorded with explicit values only" % p.get("BreakpointsSpecification")
    if str(p.get("BreakpointsForDimension1DataTypeStr", "")).strip() != "Inherit: Same as corresponding input":
        return "breakpoint type %r: recorded with 'Inherit: Same as corresponding input' only" % \
            p.get("BreakpointsForDimension1DataTypeStr")
    if not str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip() == _INHERIT_RULE:
        return "an explicit FractionDataTypeStr is not recorded (inherited only)"
    if str(p.get("InternalRulePriority", "Speed")).strip() != "Speed":
        return "InternalRulePriority %r: recorded with Speed only" % p.get("InternalRulePriority")
    if str(p.get("ExtrapMethod", "Clip")).strip() != "Clip":
        return "ExtrapMethod %r: Clip only" % p.get("ExtrapMethod")
    out_t = _named_type(str(p.get("OutDataTypeStr", "")))
    if str(p.get("OutDataTypeStr", "")).startswith("Inherit") or not isinstance(out_t, tuple):
        return "output type %r: recorded with an explicit fixdt output only" % p.get("OutDataTypeStr")
    if out_t[1] > 32:
        return "output type %s: recorded with outputs of at most 32 bits (a wider output changes the weight " \
               "precision)" % _tstr_short(out_t)
    ttxt = str(p.get("TableDataTypeStr", "Inherit: Same as output")).strip()
    tt = out_t if ttxt == "Inherit: Same as output" else _named_type(ttxt)
    if not isinstance(tt, tuple):
        return "table type %r: recorded with fixdt or 'Inherit: Same as output' only" % ttxt
    if tt[1] > 32 or tt[2] > 31 or tt[2] + 32 - tt[1] < 4:
        return ("table type %s: recorded with at most 32 bits, at most 31 fraction bits and at most 28 integer bits "
                "(fraction length Ft + 32 - Wt >= 4)" % _tstr_short(tt))
    itxt = str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip()
    if itxt not in ("Inherit: Same as output", _INHERIT_RULE) and not isinstance(_named_type(itxt), tuple):
        return "intermediate type %r: recorded with explicit fixdt, 'Inherit: Same as output' or 'Inherit: " \
               "Inherit via internal rule' only" % itxt
    return None


def lut1d_lagrange_wide(p, in_t):
    """ An input outside the grids' 8 .. 16 bits that the same steps answer: 3 .. 7 and 17 .. 31 bits (32 bits wait for a
    separate set of their own), but not an
    unsigned 32-bit table with more than 24 fraction bits (its one native record differs). Host only, by types."""
    if not (isinstance(in_t, tuple) and len(in_t) == 3 and 3 <= in_t[1] <= 32) or 8 <= in_t[1] <= 16:
        return False
    text = str(p.get("TableDataTypeStr", "Inherit: Same as output")).strip()
    tt = _named_type(str(p.get("OutDataTypeStr", "")) if text == "Inherit: Same as output" else text)
    return isinstance(tt, tuple) and not (tt[0] == 0 and tt[1] == 32 and tt[2] > 24)


def lut1d_lagrange_asic(p, in_t):
    """ True for the ASIC / FPGA tables that ref/fxlagasic.py answers: input 4 .. 32 bits and breakpoints of its
    type, given as explicit values; output fixdt of at most 64 bits, written; table fixdt of at most 32 bits, written or
    'Inherit: Same as output'; fraction type inherited, Speed, Clip. By types and settings; no value decides."""
    fixed = lambda t, w: isinstance(t, tuple) and len(t) == 3 and t[1] <= w and 0 <= t[2] <= t[1]
    if not fixed(in_t, 32) or in_t[1] < 4:
        return False
    for k, v, want in (("BreakpointsSpecification", "Explicit values", "Explicit values"),
                       ("BreakpointsForDimension1DataTypeStr", "", "Inherit: Same as corresponding input"),
                       ("FractionDataTypeStr", _INHERIT_RULE, _INHERIT_RULE), ("InternalRulePriority", "Speed", "Speed"),
                       ("ExtrapMethod", "Clip", "Clip")):
        if str(p.get(k, v)).strip() != want:
            return False
    out_t = _named_type(str(p.get("OutDataTypeStr", "")))
    if str(p.get("OutDataTypeStr", "")).startswith("Inherit") or not fixed(out_t, 64):
        return False
    text = str(p.get("TableDataTypeStr", "Inherit: Same as output")).strip()
    inter = str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip()
    return fixed(out_t if text == "Inherit: Same as output" else _named_type(text), 32) and (
        inter in ("Inherit: Same as output", _INHERIT_RULE) or isinstance(_named_type(inter), tuple))


def _lut1d_lagrange(bq, tq, tt, out_t, fm, uu, k, p=None):
    """1-D Linear Lagrange on the host (native grids LAG_1..2, the recordings; every recorded design in the
    span equal): with the table type (st, Wt, Ft) the weights and the products carry F = Ft + 32 - Wt fraction bits:
      f  = (u - bp[k]) / (bp[k+1] - bp[k]) rounded to 2^-F with the block's rounding (at most 1), g = 1 - f;
      y  = R(g * T[k]) + R(f * T[k+1]), each product rounded to 2^-F with the block's rounding, the sum exact;
      the sum cast into the output type with the block's rounding and overflow.
    The intermediate type does not enter (explicit, 'Same as output' and the internal rule give the same words)."""
    F = tt[2] + 32 - tt[1]
    frac = (uu - bq[k]) / (bq[k + 1] - bq[k])
    sc = Fraction(2) ** F
    fq = min(Fraction(_round_quot((frac * sc).numerator, (frac * sc).denominator, fm["rm"])) / sc, Fraction(1))
    if p is not None and frac < 1 and fq >= 1:
        lut_round1_event("lagrange", p, False, F, 0)
    gq = 1 - fq

    if tt[2] >= tt[1]:   # the products stay exact
        return gq * tq[k] + fq * tq[k + 1]

    def rp(x):
        x = x * sc
        return Fraction(_round_quot(x.numerator, x.denominator, fm["rm"])) / sc
    return rp(gq * tq[k]) + rp(fq * tq[k + 1])


def _blk_lut1d(case):
    p = case["params"]
    s, w, f, n = _ins(case)[0]
    plan = LUT1D_PLAN.get()
    pkey = _lut1d_plan_params(p) if plan is not None else None
    if pkey is None:
        bq, bt, tq, out_t, tt, _bps, _table = _lut_setup(p, (s, w, f))
    else:
        bq, bt, tq, out_t, tt, _bps, _table = _lut1d_planned_setup(plan, pkey, p, (s, w, f))
    fm = _blk_fm(p)
    u = Fraction(n) / (Fraction(2) ** f)
    meth = p["InterpMethod"]
    last = len(bq) - 1
    if meth == "Linear point-slope" and p["ExtrapMethod"] != "Clip":
        raise ValueError("linear extrapolation with linear interpolation not recorded")
    if meth == "Linear point-slope":
        lut_linear_types_recorded(p)
    uu = min(max(u, bq[0]), bq[last])  # Clip (Flat / Nearest: 'Linear' extrapolation behaves the same)
    if pkey is not None:   # the plan's own breakpoint list: the same interval, by binary search where proven equal
        k = _lut1d_planned_interval(plan, bq, uu, last)
    else:
        k = 0
        while k < last - 1 and uu >= bq[k + 1]:
            k += 1
    if meth == "Linear Lagrange":
        why = lut1d_lagrange_why(p, (s, w, f), _asic(case.get("hw")))
        if why:
            raise LutUnrecorded("1-D Lookup Table, Linear Lagrange: " + why)
        if _asic(case.get("hw")):
            import fxlagasic
            return _out(*out_t, fxlagasic.word(
                tt, out_t, int(uu * Fraction(2) ** f), tuple(int(b * Fraction(2) ** f) for b in bq[k:k + 2]),
                tuple(int(v * Fraction(2) ** tt[2]) for v in tq[k:k + 2]), u >= bq[last], fm["rm"], fm["om"] == "Saturate",
                p.get("UseLastTableValue") == "on"))
        y = _lut1d_lagrange(bq, tq, tt, out_t, fm, uu, k, p)
    elif meth == "Flat":
        y = tq[k + 1] if uu >= bq[k + 1] else tq[k]
    elif meth == "Nearest":
        y = tq[k + 1] if (uu - bq[k]) >= (bq[k + 1] - uu) else tq[k]
    else:  # point-slope in the intermediate type: y0 + round(frac * (y1 - y0)), then round the sum
        it = lut1d_intermediate(p, out_t, tt, _asic(case.get("hw")), (s, w, f))
        frac = (uu - bq[k]) / (bq[k + 1] - bq[k])
        def qi(x):
            return Fraction(_quant_fraction(x, it[0], it[1], it[2], fm)) / (Fraction(2) ** it[2])

        def qs(x):   # the slope term frac * (y1 - y0): signed, one bit wider than an unsigned intermediate type
            return Fraction(_quant_fraction(x, 1, it[1] + (0 if it[0] else 1), it[2], fm)) / (Fraction(2) ** it[2])

        def qw(x):   # the slope term rounded to the intermediate LSB, not saturated (lut1d_wide_term)
            return Fraction(_round_quot(*_scaled(x, it[2]), fm["rm"])) / (Fraction(2) ** it[2])
        wide = lut1d_wide_term(p, it, tt)

        def qt(x):   # table value into the intermediate type (rounding: LUT1D_TABLE_RM, None = the block's)
            f2 = fm if LUT1D_TABLE_RM is None else dict(fm, rm=LUT1D_TABLE_RM)
            return Fraction(_quant_fraction(x, it[0], it[1], it[2], f2)) / (Fraction(2) ** it[2])
        ft = p.get("FractionDataTypeStr", _INHERIT_RULE)
        if it == "double":  # all in double: frac first, then y0 + frac * (y1 - y0)
            fd = float(uu - bq[k]) / float(bq[k + 1] - bq[k])
            y = Fraction(float(tq[k]) + fd * (float(tq[k + 1]) - float(tq[k])))
        elif p.get("UseLastTableValue") == "on" and uu >= bq[last]:
            y = qi(tq[last])  # at / beyond the last breakpoint the last table value itself
        else:
            inh_ = str(ft).startswith("Inherit")
            if inh_ and pkey is not None:
                ft = _lut1d_planned_fraction(plan, pkey, p, tq, it, out_t, tt, _asic(case.get("hw")), bt, (s, w, f))
            elif inh_:
                ft = lut1d_inherited_fraction(p, tq, it, out_t, tt, _asic(case.get("hw")), bt, (s, w, f))  # ValueError outside
            ft = lut1d_fraction_by_gap(ft, inh_, f - bt[2], p, tq, bool(s), _asic(case.get("hw")),
                                       it[1] if isinstance(it, tuple) else None)
            if True:  # the fraction type: quantised with the block's rounding
                fs, fw, ff = _named_type(ft)
                if p.get("UseLastTableValue") == "on" and not _asic(case.get("hw")) and \
                        str(p.get("IntermediateResultsDataTypeStr", "")).strip() == _INHERIT_RULE and \
                        str(p.get("InternalRulePriority", "Speed")).strip() == "Speed":
                    LUT_PRESS_CAST[0] = "pressed_fractions" if ff in (8, 16) else "pressed_fractions_silent"
                try:
                    fq = _quant_fraction(frac, fs, fw, ff, {"rm": fm["rm"], "om": "Saturate"})
                finally:
                    LUT_PRESS_CAST[0] = None
                mode_ = lut1d_frac_carry(p, ff, bt, _asic(case.get("hw")))
                if mode_ and _round_quot((frac * (Fraction(2) ** ff)).numerator,
                                         (frac * (Fraction(2) ** ff)).denominator, fm["rm"]) >= (1 << ff):
                    if mode_ == "refuse":
                        raise LutUnrecorded(LUT_ROUND1_MSG % lut1d_round1_why(p, ff, bt, _asic(case.get("hw"))))
                    # an input one LSB below
                    # a breakpoint rounds the fraction to 1 -- Simulink then gives the next table value (y1), the
                    # engine had saturated the fraction to the largest value below 1
                    fq = 1 << ff
                frac = Fraction(fq) / (Fraction(2) ** ff)
            if tq[k + 1] < tq[k] and frac > 0 and inh_ and \
                    lut1d_asic_sat_fall_stop(p, tq, it, tt, _asic(case.get("hw"))):
                # a falling segment with a fraction above 0 (recorded counterexamples): the run stops at this step
                raise LutUnrecorded(LUT1D_ASIC_SAT_FALL_MSG % _tstr_short(it))
            if LUT1D_DIFF_EXACT:   # slope from the table values as stored (table type), then the product rounded
                y0 = qt(tq[k])
                dstep = tq[k + 1] - tq[k]
                if dstep < 0 and lut1d_magnitude_slope(tt, it, _asic(case.get("hw")), p, (s, w, f), out_t):
                    y = qi(y0 - (qw(frac * (-dstep)) if wide else qs(frac * (-dstep))))
                elif dstep < 0 and isinstance(it, tuple) and it[0] == 0:
                    # with an unsigned intermediate type that
                    # is not the table type (or on ASIC / FPGA), the slope term of a falling segment is cast into the
                    # intermediate type itself with the block's overflow mode -- wrapped, or 0 with saturation on
                    # -- then added to y0
                    y = qi(y0 + qi(frac * dstep))
                elif wide and not lut_so_host_same_sat_narrow_term(p, it, tt, out_t, _asic(case.get("hw"))):
                    y = qi(y0 + qw(frac * dstep))
                else:   # (the host same-type saturating cell with another output type: the term saturates)
                    y = qi(y0 + qs(frac * dstep))
            else:
                y0, y1 = qt(tq[k]), qt(tq[k + 1])
                y = qi(y0 + qs(frac * (y1 - y0)))
    if out_t == "double":
        return {"cls": "double", "num": _fmt_double(float(y))}
    os_, ow, of = out_t
    # under the Speed internal rule Simulink warns when the result leaves the output type: 214 of 214 public
    # designs with a wrap or saturation there
    if meth == "Linear point-slope" and not _asic(case.get("hw")) and \
            str(p.get("IntermediateResultsDataTypeStr", "")).strip() == _INHERIT_RULE and \
            str(p.get("InternalRulePriority", "Speed")).strip() == "Speed":
        LUT_OUTPUT_CAST[0] = True
        try:
            return _out(os_, ow, of, _quant_fraction(y, os_, ow, of, lut_flat_fm(p, tt, fm)))
        finally:
            LUT_OUTPUT_CAST[0] = False
    return _out(os_, ow, of, _quant_fraction(y, os_, ow, of, lut_flat_fm(p, tt, fm)))
    return _out(os_, ow, of, _quant_fraction(y, os_, ow, of, lut_flat_fm(p, tt, fm)))


def _mat(text):
    rows = [r for r in str(text).strip().strip("[]").split(";")]
    return [[float(x) for x in r.replace(",", " ").split()] for r in rows if r.strip()]


ORDER_2D = "dim1_first"
# inherited fraction type of 2-D linear interpolation: lut2d_inherited_fraction; the earlier
# guess "unsigned, intermediate word, one integer bit" (1747 / 1760 steps of recordings) is superseded


LUT2D_DIFF_EXACT = True


def _lut2d_setup(p, its):
    """2-D Lookup Table: (quantised breakpoints per dimension, table quantised to the table type, output type)
    for input types its = [(s, w, f), (s, w, f)]."""
    return _memo_setup("lut2d", lambda p_, its_: _lut2d_setup_raw(p_, list(its_)), p, (tuple(tuple(t) for t in its),))


def _lut2d_setup_raw(p, its):
    table = _mat(p["Table"])
    out_t_txt = p["OutDataTypeStr"]
    if out_t_txt == _SAME_FIRST:
        out_t = tuple(its[0])
    elif out_t_txt.startswith("Inherit"):
        out_t = "double"
    else:
        out_t = _named_type(out_t_txt)
    tt = _lut_type(p["TableDataTypeStr"], out_t)
    bqs = []
    for dim in (1, 2):
        if p["BreakpointsSpecification"] == "Even spacing":
            x0 = float(p["BreakpointsForDimension%dFirstPoint" % dim])
            dx = float(p["BreakpointsForDimension%dSpacing" % dim])
            cnt = len(table) if dim == 1 else len(table[0])
            bps = [x0 + k * dx for k in range(cnt)]
        else:
            bps = _vec(p["BreakpointsForDimension%d" % dim])
        bt = _lut_type(p["BreakpointsForDimension%dDataTypeStr" % dim], tuple(its[dim - 1]))
        bq = [Fraction(_quant_param(b, *bt)) / (Fraction(2) ** bt[2]) for b in bps]
        if any(b1 <= b0 for b0, b1 in zip(bq, bq[1:])):   # require strictly increasing quantized breakpoints
            raise ValueError("2-D Lookup Table: breakpoints of dimension %d must be strictly increasing in their "
                             "data type %s" % (dim, bt))
        bqs.append(bq)
    if len(bqs[0]) != len(table) or any(len(r) != len(bqs[1]) for r in table):
        raise ValueError("2-D Lookup Table: table size does not match the breakpoints")
    tq = [[Fraction(v) if tt == "double" else Fraction(_quant_param(v, *tt)) / (Fraction(2) ** tt[2]) for v in r]
          for r in table]
    return bqs, tq, out_t


def _lut2d_itype(p, out_t, asic=False):
    """Intermediate type of a linear 2-D table. Internal rule (recordings.types, 113 linear modules):
    Precision -> 32 bits with one more integer bit than the output; Speed -> 16 bits with one more integer bit
    when that fits, else the output type when it fits 16 bits, else 32 bits with the output's fraction length."""
    itxt = p["IntermediateResultsDataTypeStr"]
    if itxt == _INHERIT_RULE and out_t != "double" and not asic and \
            p.get("InternalRulePriority", "Speed") == "Precision":
        # the audited class (recordings is Precision; the Speed rule below is the recorded one)
        tt_ = _lut_type(p["TableDataTypeStr"], out_t)
        if tt_ != out_t or (isinstance(tt_, tuple) and tt_[1] > 32):
            # on x86-64 Simulink follows the table type here,
            # not the output type this rule uses (int16 table, int32 output: -12345 vs -12346), and a table word
            # over 32 bits keeps the table exact; only table type = output type of at most 32 bits is answered
            raise ValueError("2-D intermediate type 'Inherit via internal rule' on x86-64 with a table type %s other "
                             'than the output type or wider than 32 bits is not determined by the recorded data'
                             "" % (tt_,))
    if itxt == _INHERIT_RULE and out_t != "double":
        if not str(p.get("FractionDataTypeStr", _INHERIT_RULE)).startswith("Inherit"):
            # recordings (4 of 48 tables differ; ASIC 13 of 48): the
            # internal-rule intermediate type with an explicit fraction type is not what this rule gives -- refused,
            # as the 1-D table refuses the same class
            raise ValueError("2-D intermediate type 'Inherit via internal rule' with an explicit fraction type is not "
                             "determined by the recorded data")
        os0, ow0, of0 = out_t
        oi = ow0 - of0
        if p.get("InternalRulePriority", "Speed") == "Precision":
            return (1, 32, 32 - oi - 1)
        if ow0 + 1 <= 16:
            return (1, 16, 16 - oi - 1)
        if ow0 <= 16:
            return out_t
        return (1, 32, of0)
    it = _lut_type(itxt, out_t)
    if it != "double" and not asic:   # ASIC/FPGA: the word as written (as 1-D)
        it = (it[0], _container32(it[1], (8, 16, 32)), it[2])
    return it


# x86-64, InternalRulePriority Speed (rule H, a recording): the axis values of the recorded
# designs that H answers bit for bit on engine python and auto (113 recorded host-Speed 2-D designs); outside these
# axis values the design is refused.
_L2H_INS = frozenset([
    (0, 8, 0), (0, 8, 6), (0, 10, -4), (0, 10, 2), (0, 11, 3), (0, 11, 5), (0, 11, 8), (0, 12, 0), (0, 13, 3),
    (0, 13, 5), (0, 13, 8), (0, 15, 4), (0, 15, 6), (0, 16, 0), (0, 16, 8), (0, 16, 11), (0, 16, 16), (0, 16, 17),
    (0, 18, 3), (0, 18, 5), (0, 18, 10), (0, 18, 15), (0, 19, 1), (0, 19, 2), (0, 20, 7), (0, 22, 12), (0, 22, 22),
    (0, 24, 8), (0, 26, -2), (0, 29, -1), (0, 30, 20), (0, 32, 2), (0, 32, 33), (1, 8, 0), (1, 8, 2), (1, 8, 3),
    (1, 8, 4), (1, 8, 5), (1, 8, 6), (1, 8, 9), (1, 8, 10), (1, 8, 12), (1, 9, 0), (1, 9, 2), (1, 9, 5), (1, 9, 8),
    (1, 10, 1), (1, 10, 2), (1, 10, 4), (1, 10, 8), (1, 11, 0), (1, 11, 2), (1, 11, 6), (1, 11, 7), (1, 11, 8),
    (1, 12, 4), (1, 12, 8), (1, 12, 9), (1, 13, 13), (1, 13, 17), (1, 14, 8), (1, 14, 11), (1, 15, 1), (1, 15, 4),
    (1, 15, 6), (1, 15, 8), (1, 15, 10), (1, 15, 11), (1, 15, 17), (1, 16, 0), (1, 16, 1), (1, 16, 6), (1, 16, 8),
    (1, 16, 12), (1, 17, 1), (1, 17, 2), (1, 17, 5), (1, 17, 7), (1, 17, 10), (1, 17, 14), (1, 17, 15), (1, 18, 8),
    (1, 18, 11), (1, 18, 13), (1, 18, 15), (1, 19, 4), (1, 19, 7), (1, 19, 9), (1, 20, 3), (1, 20, 7), (1, 20, 8),
    (1, 20, 16), (1, 21, 2), (1, 21, 15), (1, 22, 17), (1, 22, 26), (1, 24, 9), (1, 25, 8), (1, 25, 14),
    (1, 26, -3), (1, 26, 3), (1, 26, 10), (1, 27, 20), (1, 28, -4), (1, 28, -1), (1, 28, 21), (1, 29, 15),
    (1, 29, 19), (1, 30, 27), (1, 32, 12),])
_L2H_TABLE = frozenset([
    (0, 12, 4), (0, 16, 0), (0, 16, 8), (1, 8, 0), (1, 8, 2), (1, 8, 4), (1, 8, 6), (1, 8, 9), (1, 9, 5), (1, 9, 7),
    (1, 10, 8), (1, 11, 0), (1, 11, 4), (1, 11, 5), (1, 11, 9), (1, 12, 4), (1, 12, 6), (1, 12, 10), (1, 13, 7),
    (1, 13, 9), (1, 13, 11), (1, 14, 7), (1, 14, 12), (1, 15, 4), (1, 15, 8), (1, 15, 10), (1, 15, 13), (1, 16, 0),
    (1, 16, 1), (1, 16, 8), (1, 16, 9), (1, 16, 12), (1, 17, 13), (1, 17, 15), (1, 18, 12), (1, 18, 16),
    (1, 20, 14), (1, 20, 15), (1, 20, 17), (1, 20, 18), (1, 21, 17), (1, 21, 19), (1, 22, 16), (1, 22, 19),
    (1, 22, 26), (1, 23, 17), (1, 23, 18), (1, 23, 21), (1, 24, 19), (1, 24, 22), (1, 26, 10), (1, 30, 27),
    (1, 32, 16),])
_L2H_INTERMEDIATE = frozenset([
    (1, 16, 8), (1, 16, 13), (1, 17, 9), (1, 19, 11), (1, 19, 13), (1, 19, 14), (1, 19, 15), (1, 20, 14),
    (1, 20, 17), (1, 22, 15), (1, 22, 17), (1, 23, 17), (1, 23, 20), (1, 24, 17), (1, 27, 24), (1, 30, 22),
    (1, 30, 27), (1, 32, 22),])
_L2H_OUT = frozenset([
    (0, 12, 4), (0, 16, 0), (0, 16, 8), (1, 8, 0), (1, 8, 2), (1, 8, 4), (1, 8, 6), (1, 8, 9), (1, 9, 4), (1, 9, 5),
    (1, 9, 7), (1, 10, 8), (1, 11, 0), (1, 11, 4), (1, 11, 5), (1, 11, 9), (1, 12, 4), (1, 12, 6), (1, 12, 10),
    (1, 13, 7), (1, 13, 11), (1, 13, 13), (1, 14, 8), (1, 14, 12), (1, 15, 4), (1, 15, 8), (1, 15, 11), (1, 15, 13),
    (1, 16, 0), (1, 16, 1), (1, 16, 8), (1, 16, 9), (1, 16, 12), (1, 17, 13), (1, 17, 15), (1, 18, 12), (1, 18, 16),
    (1, 19, 17), (1, 20, 14), (1, 20, 15), (1, 20, 17), (1, 20, 18), (1, 21, 17), (1, 21, 19), (1, 22, 16),
    (1, 22, 20), (1, 22, 26), (1, 23, 17), (1, 23, 20), (1, 23, 21), (1, 24, 19), (1, 24, 22), (1, 26, 10),
    (1, 30, 27), (1, 32, 16),])
_L2H_RND = frozenset(["Ceiling", "Convergent", "Floor", "Nearest", "Round", "Simplest", "Zero"])
# the joint tuples (input 1, input 2, table, intermediate -- a type, 'ir' for the internal rule or 'same' for
# 'Inherit: Same as output' --, output, RndMeth, UseLastTableValue, SaturateOnIntegerOverflow) of the same recorded
# designs (79), plus native recordings of four more: rule H is answered only on one of these tuples (the axis sets
# alone admit combinations no recording holds, and so does a type tuple alone with another rounding or setting)
# joint rule-H tuples whose recordings all take each breakpoint type from the input (the param-tie lut2d rows and
# nd2_linear_clip, sfix16_En8 breakpoints on sfix16_En8 inputs): another breakpoint type is not recorded with them
_L2H_BP_AS_INPUT = frozenset([
    ((1, 16, 8), (1, 16, 8), (1, 16, 8), 'same', (1, 16, 8), 'Floor', 'off', 'off'),
    ((1, 16, 8), (1, 16, 8), (1, 16, 8), 'same', (1, 16, 8), 'Zero', 'off', 'off'),
    ((1, 16, 8), (1, 16, 8), (1, 16, 8), (1, 16, 8), (1, 16, 8), 'Simplest', 'off', 'off'),
])


_L2H_JOINT = frozenset([
    ((0, 10, -4), (0, 10, -4), (1, 23, 17), 'ir', (1, 23, 17), 'Simplest', 'on', 'off'),
    ((0, 11, 3), (1, 11, 8), (1, 24, 22), 'same', (1, 24, 22), 'Floor', 'off', 'off'),
    ((0, 12, 0), (0, 20, 7), (1, 20, 17), 'same', (1, 20, 17), 'Round', 'off', 'on'),
    ((0, 12, 0), (1, 11, 7), (1, 17, 13), 'same', (1, 17, 13), 'Round', 'off', 'on'),
    ((0, 13, 8), (1, 28, -1), (1, 15, 8), (1, 30, 22), (1, 15, 8), 'Nearest', 'on', 'on'),
    ((0, 16, 0), (0, 16, 0), (0, 16, 0), 'same', (0, 16, 0), 'Simplest', 'off', 'off'),
    ((0, 16, 16), (0, 24, 8), (1, 11, 9), 'same', (1, 11, 9), 'Floor', 'off', 'off'),
    ((0, 16, 17), (0, 16, 17), (1, 13, 11), (1, 20, 17), (1, 13, 11), 'Zero', 'on', 'off'),
    ((0, 16, 8), (0, 16, 8), (0, 16, 8), 'same', (0, 16, 8), 'Simplest', 'off', 'off'),
    ((0, 16, 8), (0, 16, 8), (0, 16, 8), 'same', (0, 16, 8), 'Simplest', 'on', 'off'),
    ((0, 18, 10), (0, 18, 10), (1, 21, 17), 'same', (1, 21, 17), 'Zero', 'on', 'off'),
    ((0, 18, 15), (1, 17, 5), (1, 12, 6), 'ir', (1, 12, 6), 'Convergent', 'off', 'on'),
    ((0, 18, 3), (0, 11, 8), (1, 20, 15), 'same', (1, 20, 15), 'Ceiling', 'off', 'on'),
    ((0, 18, 5), (1, 26, 3), (1, 24, 19), 'same', (1, 24, 19), 'Zero', 'on', 'on'),
    ((0, 22, 12), (1, 22, 17), (1, 9, 5), (1, 22, 17), (1, 9, 5), 'Nearest', 'on', 'on'),
    ((0, 29, -1), (0, 26, -2), (1, 22, 16), (1, 24, 17), (1, 14, 8), 'Zero', 'on', 'on'),
    ((0, 32, 33), (0, 10, 2), (1, 18, 16), (1, 23, 20), (1, 13, 11), 'Ceiling', 'on', 'off'),
    ((0, 8, 6), (1, 17, 7), (1, 17, 15), 'ir', (1, 17, 15), 'Zero', 'off', 'on'),
    ((1, 10, 1), (1, 18, 11), (1, 13, 7), 'ir', (1, 13, 7), 'Floor', 'off', 'off'),
    ((1, 10, 2), (0, 19, 1), (1, 23, 21), 'same', (1, 23, 21), 'Zero', 'off', 'on'),
    ((1, 10, 8), (1, 10, 8), (1, 10, 8), 'same', (1, 10, 8), 'Zero', 'on', 'on'),
    ((1, 11, 0), (1, 26, -3), (1, 11, 0), 'ir', (1, 11, 0), 'Floor', 'on', 'on'),
    ((1, 11, 2), (1, 14, 11), (1, 23, 21), 'ir', (1, 23, 21), 'Ceiling', 'off', 'on'),
    ((1, 11, 6), (0, 19, 2), (1, 8, 6), 'ir', (1, 8, 6), 'Simplest', 'off', 'on'),
    ((1, 12, 4), (1, 12, 4), (0, 12, 4), 'same', (0, 12, 4), 'Simplest', 'off', 'off'),
    ((1, 12, 4), (1, 12, 4), (1, 12, 4), 'ir', (1, 12, 4), 'Simplest', 'off', 'off'),
    ((1, 12, 4), (1, 12, 4), (1, 12, 4), 'same', (1, 12, 4), 'Simplest', 'off', 'off'),
    ((1, 12, 8), (0, 11, 5), (1, 10, 8), 'ir', (1, 10, 8), 'Round', 'off', 'off'),
    ((1, 12, 9), (0, 16, 11), (1, 13, 11), 'ir', (1, 13, 11), 'Simplest', 'off', 'off'),
    ((1, 12, 9), (1, 8, 12), (1, 13, 9), (1, 19, 14), (1, 15, 11), 'Simplest', 'off', 'off'),
    ((1, 13, 13), (1, 29, 19), (1, 14, 7), (1, 17, 9), (1, 13, 13), 'Zero', 'off', 'off'),
    ((1, 13, 17), (1, 8, 10), (1, 12, 10), (1, 27, 24), (1, 12, 10), 'Ceiling', 'on', 'off'),
    ((1, 14, 8), (1, 15, 1), (1, 18, 16), 'same', (1, 18, 16), 'Ceiling', 'off', 'on'),
    ((1, 15, 11), (0, 15, 6), (1, 11, 9), 'same', (1, 11, 9), 'Convergent', 'off', 'off'),
    ((1, 15, 4), (0, 15, 4), (1, 15, 4), 'ir', (1, 15, 4), 'Convergent', 'off', 'off'),
    ((1, 15, 8), (1, 20, 16), (1, 15, 8), 'same', (1, 15, 8), 'Zero', 'off', 'on'),
    ((1, 16, 0), (1, 16, 0), (1, 16, 0), 'ir', (1, 16, 0), 'Simplest', 'off', 'off'),
    ((1, 16, 0), (1, 16, 0), (1, 16, 0), 'same', (1, 16, 0), 'Floor', 'off', 'off'),
    ((1, 16, 0), (1, 16, 0), (1, 16, 0), 'same', (1, 16, 0), 'Nearest', 'off', 'off'),
    ((1, 16, 0), (1, 16, 0), (1, 16, 0), 'same', (1, 16, 0), 'Simplest', 'off', 'off'),
    ((1, 16, 1), (1, 15, 6), (1, 18, 16), 'same', (1, 18, 16), 'Nearest', 'off', 'off'),
    ((1, 16, 1), (1, 8, 3), (1, 16, 1), 'same', (1, 16, 1), 'Convergent', 'off', 'off'),
    ((1, 16, 12), (1, 20, 7), (1, 16, 12), 'same', (1, 16, 12), 'Zero', 'off', 'off'),
    ((1, 16, 6), (0, 30, 20), (1, 8, 4), 'ir', (1, 8, 4), 'Simplest', 'off', 'on'),
    ((1, 16, 8), (0, 8, 0), (1, 16, 8), 'same', (1, 16, 8), 'Simplest', 'off', 'off'),
    ((1, 16, 8), (1, 16, 8), (0, 16, 8), (1, 32, 22), (0, 16, 8), 'Floor', 'off', 'off'),
    ((1, 16, 8), (1, 16, 8), (0, 16, 8), (1, 32, 22), (0, 16, 8), 'Nearest', 'off', 'off'),
    ((1, 16, 8), (1, 16, 8), (1, 16, 8), 'same', (1, 16, 8), 'Simplest', 'off', 'off'),
    ((1, 16, 8), (1, 16, 8), (1, 32, 16), 'same', (1, 32, 16), 'Simplest', 'off', 'off'),
    ((1, 16, 8), (1, 16, 8), (1, 32, 16), 'same', (1, 32, 16), 'Simplest', 'on', 'off'),
    ((1, 16, 8), (1, 16, 8), (1, 8, 0), 'ir', (1, 8, 0), 'Floor', 'off', 'off'),   # native recording H_limit (4 words)
    ((1, 16, 8), (1, 16, 8), (1, 16, 8), (1, 16, 8), (1, 16, 8), 'Simplest', 'off', 'off'),   # recorded nd2_linear_clip (2-D)
    ((1, 16, 8), (1, 16, 8), (1, 16, 8), 'same', (1, 16, 8), 'Floor', 'off', 'off'),   # recorded param-tie lut2d
    ((1, 16, 8), (1, 16, 8), (1, 16, 8), 'same', (1, 16, 8), 'Zero', 'off', 'off'),    # recorded param-tie lut2d
    ((1, 17, 1), (1, 17, 1), (0, 16, 0), (1, 16, 13), (1, 20, 17), 'Convergent', 'on', 'off'),   # native recording H_En17_convergent_on (6 words)
    ((1, 17, 1), (1, 17, 1), (0, 16, 0), (1, 16, 13), (1, 20, 17), 'Floor', 'off', 'off'),   # native recording rule_H (6 words)
    ((1, 17, 1), (1, 17, 1), (0, 16, 0), (1, 16, 13), (1, 20, 18), 'Floor', 'off', 'off'),   # native recording H_cross (6 words)
    ((1, 17, 1), (1, 17, 1), (1, 20, 18), (1, 16, 13), (1, 20, 18), 'Simplest', 'on', 'on'),
    ((1, 17, 14), (1, 17, 15), (1, 23, 21), 'ir', (1, 23, 21), 'Nearest', 'off', 'off'),
    ((1, 17, 2), (0, 13, 3), (1, 17, 13), 'ir', (1, 17, 13), 'Simplest', 'off', 'off'),
    ((1, 18, 15), (1, 15, 10), (1, 12, 10), 'ir', (1, 12, 10), 'Zero', 'off', 'on'),
    ((1, 18, 8), (1, 10, 4), (1, 15, 13), 'same', (1, 15, 13), 'Simplest', 'off', 'off'),
    ((1, 18, 8), (1, 9, 0), (1, 11, 5), 'ir', (1, 11, 5), 'Round', 'off', 'on'),
    ((1, 19, 4), (1, 15, 17), (1, 18, 12), (1, 22, 15), (1, 18, 12), 'Convergent', 'on', 'on'),
    ((1, 19, 4), (1, 18, 13), (1, 20, 14), 'ir', (1, 20, 14), 'Round', 'off', 'on'),
    ((1, 19, 7), (1, 10, 4), (1, 14, 12), 'ir', (1, 14, 12), 'Nearest', 'off', 'on'),
    ((1, 20, 16), (1, 9, 5), (1, 13, 7), 'ir', (1, 13, 7), 'Zero', 'off', 'off'),
    ((1, 20, 3), (0, 22, 22), (1, 15, 13), 'ir', (1, 15, 13), 'Ceiling', 'on', 'off'),
    ((1, 20, 8), (1, 21, 2), (1, 11, 4), (1, 19, 11), (1, 11, 4), 'Zero', 'on', 'off'),
    ((1, 20, 8), (1, 32, 12), (1, 22, 16), 'same', (1, 22, 16), 'Simplest', 'on', 'on'),
    ((1, 21, 15), (0, 13, 5), (1, 9, 7), 'same', (1, 9, 7), 'Floor', 'on', 'off'),
    ((1, 22, 26), (1, 22, 26), (1, 22, 26), (1, 19, 14), (1, 22, 26), 'Zero', 'on', 'on'),
    ((1, 24, 9), (1, 24, 9), (1, 13, 11), (1, 30, 27), (1, 19, 17), 'Zero', 'on', 'off'),
    ((1, 25, 14), (1, 27, 20), (1, 16, 9), 'ir', (1, 16, 9), 'Floor', 'off', 'off'),
    ((1, 25, 8), (1, 9, 2), (1, 15, 10), (1, 20, 14), (1, 9, 4), 'Convergent', 'on', 'on'),
    ((1, 26, 10), (1, 8, 6), (1, 26, 10), 'same', (1, 26, 10), 'Simplest', 'on', 'off'),
    ((1, 28, -4), (0, 32, 2), (1, 10, 8), (1, 30, 27), (1, 22, 20), 'Simplest', 'off', 'off'),
    ((1, 29, 15), (1, 29, 15), (1, 21, 19), 'ir', (1, 21, 19), 'Simplest', 'on', 'off'),
    ((1, 30, 27), (1, 28, 21), (1, 30, 27), 'same', (1, 30, 27), 'Nearest', 'on', 'on'),
    ((1, 8, 0), (1, 8, 0), (1, 8, 0), 'same', (1, 8, 0), 'Simplest', 'off', 'off'),
    ((1, 8, 2), (1, 8, 2), (1, 8, 2), 'same', (1, 8, 2), 'Simplest', 'off', 'off'),
    ((1, 8, 4), (1, 17, 10), (1, 8, 4), 'ir', (1, 8, 4), 'Nearest', 'off', 'on'),
    ((1, 8, 4), (1, 8, 4), (1, 8, 6), (1, 16, 8), (1, 32, 16), 'Zero', 'off', 'off'),
    ((1, 8, 5), (1, 19, 9), (1, 23, 18), (1, 23, 17), (1, 20, 15), 'Round', 'on', 'on'),
    ((1, 8, 9), (1, 8, 9), (1, 8, 9), (1, 19, 13), (1, 8, 9), 'Floor', 'on', 'on'),
    ((1, 9, 8), (1, 9, 8), (1, 22, 19), (1, 19, 15), (1, 23, 20), 'Floor', 'on', 'on'),
])


# uint8 x uint8 inputs: recording E3 (uint8 table and output, internal-rule intermediate, Simplest, UseLastTableValue
# off) fits F = 16 only (F 8..33 scored: every other value differs), not rule H's F = Wt = 8. A later recording set
# recorded the uint8 table = output tuple with the intermediate setting {internal rule, 'Same as output'}
# (both resolve to uint8) crossed with {Simplest, Floor, Nearest}: all six fit F = 16 (A1 / A6 >= 9, A7 even >= 10,
# E3 / Floor / Nearest >= 15; earlier A1 / A6 / A7 >= 12, 11 / 12), none of them fixes another value, and their
# resolved types are E3's -- answered with F = 16 on that 2 x 3 product. G2 (an sfix8_En4 table and output) fits every
# F >= 15 (earlier >= 13) and no recording of its types fixes F: refused. Key: (input types, table type,
# intermediate setting, output type, rounding, UseLastTableValue)
LUT2D_SPEED_U8 = frozenset(
    ((0, 8, 0), (0, 8, 0), (0, 8, 0), _set, (0, 8, 0), _rnd, "off")
    for _set in (_INHERIT_RULE, "Inherit: Same as output") for _rnd in ("Simplest", "Floor", "Nearest"))


def lut2d_speed_u8_tuple(p, tt, out_t, ins, ult):
    """True on the recorded LUT2D_SPEED_U8 tuples (breakpoints inheriting the inputs' types)."""
    if not (isinstance(tt, tuple) and isinstance(out_t, tuple)) or len(ins) < 2 or \
            any(not isinstance(t, (tuple, list)) for t in ins[:2]):
        return False
    if any(str(p.get("BreakpointsForDimension%d" % k + "DataTypeStr", "Inherit: Same as corresponding input")).strip()
           != "Inherit: Same as corresponding input" for k in (1, 2)):
        return False
    key = (tuple(ins[0]), tuple(ins[1]), tuple(tt), str(p.get("IntermediateResultsDataTypeStr", "")).strip(),
           tuple(out_t), str(p.get("RndMeth", "Simplest")).strip(), "on" if ult else "off")
    return key in LUT2D_SPEED_U8


def lut2d_speed_host_rule(p, tt, out_t, ins, ult):
    """Rule H without the axis sets:
    (F, axis values) or a ValueError for the classes the recordings contradict or leave undecided."""
    where = "2-D inherited fraction type with InternalRulePriority Speed on x86-64"
    if ins is None:
        raise ValueError("%s: the input types are needed to place the design in the recorded span" % where)
    itxt = str(p["IntermediateResultsDataTypeStr"]).strip()
    kind = "ir" if itxt == _INHERIT_RULE else "same" if itxt == "Inherit: Same as output" else \
        "explicit" if not itxt.startswith("Inherit") else None
    if kind is None:
        raise ValueError("%s: intermediate setting %r is not recorded" % (where, itxt))
    wi = tuple(out_t) if kind == "same" else _named_type(itxt) if kind == "explicit" else None
    ins = [tuple(t) for t in ins[:2]]
    if kind == "ir" and tuple(tt) != tuple(out_t):
        raise ValueError("%s: internal-rule intermediate with a table type %s other than the output type %s -- the 4 "
                         "recorded designs of this class match no fraction type" % (where, _tstr_short(tt),
                                                                                    _tstr_short(out_t)))
    if all(t[0] == 0 for t in ins) and any(t[1] <= 8 for t in ins):
        # recordings A1 / A6 / A7 / E3 / G2: uint8 x uint8 inputs differ from F = Wi / Wt in 484 to
        # 1079 steps (8-bit tables; F = 16 matches all five there, but 8401/4 and 8412/2 rule a fixed 16 out)
        # (the uint8 table = output tuples of LUT2D_SPEED_U8, F = 16, are answered before this rule)
        raise ValueError("%s: an unsigned input of at most 8 bits with another unsigned input (%s x %s) -- the "
                         "recorded uint8 x uint8 designs differ from this rule" % (where, _tstr_short(ins[0]),
                                                                                  _tstr_short(ins[1])))
    if out_t[2] < 0:
        raise ValueError("%s: an output type %s with a negative fraction length is not recorded where the fraction "
                         "type matters" % (where, _tstr_short(out_t)))
    if kind == "same" and tuple(tt) != tuple(out_t):
        # recorded counterexamples F1 / F2: 'Same as output' with a table type other than the output
        # type gives 1-LSB differences on the host -- with Wt + Fo - Ft > Wo (F1: fixdt(1,13,7) into fixdt(1,24,19))
        # and also where it is not (F2: fixdt(1,8,4) into fixdt(1,8,2); fixdt(1,15,13) into fixdt(1,11,9) with
        # UseLastTableValue on and a clipped input). The fraction rule there is not determined by the recordings
        raise ValueError("%s: intermediate 'Inherit: Same as output' with a table type %s other than the output type "
                         "%s is not determined by the recorded data (recorded 1-LSB differences)"
                         % (where, _tstr_short(tt), _tstr_short(out_t)))
    if kind != "ir" and wi[1] > 32:
        raise ValueError("%s: an intermediate word of %d bits (over 32) is not recorded on this hardware"
                         % (where, wi[1]))
    if kind == "ir" and tt[0] == 0 and tt[1] < 17:
        raise ValueError("%s: internal-rule intermediate with an unsigned table type %s under 17 bits is not "
                         "recorded where the fraction type matters" % (where, _tstr_short(tt)))
    rnd = p.get("RndMeth", "Simplest")
    F = tt[1] if kind == "ir" else wi[1]
    if kind == "explicit":   # (an intermediate finer than the table keeps the bits of the difference; a test)
        F = max(F, tt[1] + wi[2] - tt[2])
    F = min(F, 32 if ult else 31)   # recordings C1 (32-bit, off: F = 31, not 32) and C2 (on: F = 32)
    return F, dict(ins=ins, tt=tuple(tt), wi=wi if kind == "explicit" else kind, out=tuple(out_t), rnd=rnd)


def _lut2d_speed_host(p, tq, tt, out_t, ins, ult, sets=True):
    """Rule H: the 2-D fraction type under InternalRulePriority Speed on x86-64, on the recorded span only. Both
    dimensions: unsigned, F fraction bits, word F + 1 (UseLastTableValue off) or F (on), F at most 31 / 32;
    F = the written intermediate word (explicit type, or the output word under 'Same as output'); internal-rule
    intermediate with table type = output type: F = table word. ValueError (naming the axis) outside the span;
    sets=False leaves out the axis sets."""
    where = "2-D inherited fraction type with InternalRulePriority Speed on x86-64"
    if sets and ins is not None and lut2d_speed_u8_tuple(p, tt, out_t, ins, ult):
        # 'Same as output' keeps 24 fraction bits, the internal rule 16: 47 and 23 recorded tables, each of which only the one
        # length fits (a test); the six recordings above fit both
        same_ = str(p.get("IntermediateResultsDataTypeStr", "")).strip() == "Inherit: Same as output"
        return "fixdt(0,25,24)" if same_ else "fixdt(0,17,16)"   # (the table, a uint8 one, cannot leave its type)
    F, ax = lut2d_speed_host_rule(p, tt, out_t, ins, ult)
    lo, hi = (-(1 << (tt[1] - 1)), (1 << (tt[1] - 1)) - 1) if tt[0] else (0, (1 << tt[1]) - 1)
    if any(not lo - 1 < Fraction(v) * Fraction(2) ** tt[2] <= hi + 1 for r in _mat(p["Table"]) for v in r):
        # a table saturated into its type (Simulink's default diagnostics stop on it) matches no fraction type in the
        # recordings; the same table with default diagnostics is a Simulink error
        raise ValueError("%s: a table value outside the table type %s is not determined by the recorded data"
                         % (where, _tstr_short(tt)))
    steps = [tq[i + 1][j] - tq[i][j] for i in range(len(tq) - 1) for j in range(len(tq[0]))] + \
            [tq[i][j + 1] - tq[i][j] for i in range(len(tq)) for j in range(len(tq[0]) - 1)]
    wl_ = tt[1] if ax["wi"] == "ir" else (ax["out"] if ax["wi"] == "same" else ax["wi"])[1]
    if wl_ == 32 and any(v < 0 for v in steps) and ax["rnd"] in ("Floor", "Ceiling", "Simplest", "Nearest"):
        # (as the engine's a review gate) a falling segment with a 32-bit intermediate type under
        # these roundings is not determined (one recording differs); recordings C1 / C2 / D1 /
        # D2 rise only
        raise ValueError("%s: a falling segment with a 32-bit intermediate type under %s rounding is not "
                         "determined by the recorded data" % (where, ax["rnd"]))
    if not sets:
        return "fixdt(0,%d,%d)" % ((F, F) if ult else (F + 1, F))
    for k, t in enumerate(ax["ins"]):
        if t not in _L2H_INS:
            raise ValueError("%s: input type %s (dimension %d) is not in the recorded span" % (where, _tstr_short(t),
                                                                                              k + 1))
    for name, t, dom in (("table type", ax["tt"], _L2H_TABLE), ("output type", ax["out"], _L2H_OUT)) + \
            ((("intermediate type", ax["wi"], _L2H_INTERMEDIATE),) if isinstance(ax["wi"], tuple) else ()):
        if t not in dom:
            raise ValueError("%s: %s %s is not in the recorded span" % (where, name, _tstr_short(t)))
    if ax["rnd"] not in _L2H_RND:
        raise ValueError("%s: RndMeth %r is not recorded" % (where, ax["rnd"]))
    sat_ = str(p.get("SaturateOnIntegerOverflow", "off")).strip() or "off"
    jkey_ = (ax["ins"][0], ax["ins"][1], ax["tt"], ax["wi"], ax["out"], ax["rnd"], "on" if ult else "off", sat_)
    for k in (0, 1) if jkey_ in _L2H_BP_AS_INPUT else ():
        # these recorded rule-H designs take each breakpoint type from its input (inherited or written as that type)
        bt_text = str(p.get("BreakpointsForDimension%dDataTypeStr" % (k + 1), "Inherit: Same as corresponding input"))
        bt_k = ax["ins"][k] if bt_text.strip().startswith("Inherit") else _named_type(bt_text)
        if bt_k != ax["ins"][k]:
            raise ValueError("%s: breakpoint type %s on dimension %d differs from that input's type %s; the recorded "
                             "designs use each input's type for its breakpoints" % (
                                 where, _tstr_short(bt_k) if isinstance(bt_k, tuple) else bt_text, k + 1,
                                 _tstr_short(ax["ins"][k])))
    if (ax["ins"][0], ax["ins"][1], ax["tt"], ax["wi"], ax["out"], ax["rnd"], "on" if ult else "off", sat_) \
            not in _L2H_JOINT:
        raise ValueError("%s: the combination inputs %s x %s, table %s, intermediate %s, output %s, RndMeth %s, "
                         "UseLastTableValue %s, SaturateOnIntegerOverflow %s is not recorded together (each value is "
                         "recorded, but only in other combinations)"
                         % (where, _tstr_short(ax["ins"][0]), _tstr_short(ax["ins"][1]), _tstr_short(ax["tt"]),
                            _tstr_short(ax["wi"]) if isinstance(ax["wi"], tuple) else ax["wi"],
                            _tstr_short(ax["out"]), ax["rnd"], "on" if ult else "off", sat_))
    # falling / rising: the recorded tables have segments of both signs, each evaluated with the same F; a table
    # with segments of one sign only uses a subset of them (recordings C1 / C2 / D1 / D2 rise only)
    return "fixdt(0,%d,%d)" % ((F, F) if ult else (F + 1, F))

def lut2d_exact_fractions(p, ins):
    """Whether both inputs have one unsigned type of at most 8 bits and every gap between neighbouring breakpoints, as they stand in that type, is a power
    of two: the fraction is then exact in the input's own fraction bits, and the length Simulink chooses for it, which no recording fixes in general (a
    fixed one is ruled out by two), changes nothing."""
    if not ins or len(ins) < 2 or any(not isinstance(t, (tuple, list)) for t in ins[:2]) or tuple(ins[0]) != tuple(ins[1]) or ins[0][0] or ins[0][1] > 8:
        return False
    if any(str(p.get("BreakpointsForDimension%dDataTypeStr" % k, "Inherit: Same as corresponding input")).strip() != "Inherit: Same as corresponding input" for k in (1, 2)):
        return False
    for k in (1, 2):
        q = [_quant_param(float(v), *ins[0]) for v in _vec(p["BreakpointsForDimension%d" % k])]
        if any(b <= a or (b - a) & (b - a - 1) for a, b in zip(q, q[1:])):
            return False
    return True


def lut2d_inherited_fraction(p, tq, it, asic, out_t, ins=None):
    """FractionDataTypeStr = 'Inherit: Inherit via internal rule' of the 2-D linear table, both dimensions
: where the data decide it -- InternalRulePriority Precision, every table
    value and every step between neighbouring table values along either dimension representable in the intermediate
    type, and an intermediate type that is explicit / 'Same as output', or the internal rule on x86-64 -- the
    fraction is fixdt(0,32,32) with UseLastTableValue on, fixdt(0,32,31) with it off (77 of 77
    modules; recordings: 28 of 28). Speed: on ASIC/FPGA only, explicit /
    'Same as output' intermediate (Wi, Fi) as written, same table-range condition, and Wt + Fi - Ft <= Wi: F = Wi
    fraction bits, word F (UseLastTableValue on) or F + 1 (29 of 29; recordings 3 more);
    Wt + Fi - Ft > Wi: F = Wt + Fi - Ft on the recorded tuples LUT2D_SPEED_ASIC_WIDE only (there also with a table value or
    step outside the intermediate type). An unsigned table = intermediate type with a falling step (always "outside"
    an unsigned type), saturation off: F = Wi on the recorded tuples of LUT_ASIC_UFALL (24 of 24; F - 1 and F + 1
    differ on all 24). ins = the input types of both dimensions.
    Speed on x86-64: rule H on the recorded span (_lut2d_speed_host).
    Elsewhere a ValueError names the condition."""
    prio = p.get("InternalRulePriority", "Speed")
    if prio not in ("Precision", "Speed"):
        raise ValueError("InternalRulePriority %r not recorded" % prio)
    if it == "double":
        raise ValueError("2-D inherited fraction type with a double intermediate type is not recorded")
    tt = _lut_type(p["TableDataTypeStr"], out_t)
    if out_t == "double" or not isinstance(tt, tuple):
        # no recordings module has a double table or output with a fixed-point intermediate type (1-D refuses
        # the same class)
        raise ValueError("2-D inherited fraction type with a double table or output type is not recorded")
    if asic and str(p["IntermediateResultsDataTypeStr"]) == _INHERIT_RULE:
        raise ValueError("2-D inherited fraction type with the internal intermediate rule on ASIC/FPGA is not "
                         "determined by the recorded data (%s)" % ("12 of 14 modules" if prio == "Precision" else
                                                                    "Speed: not recorded within the table range"))
    lo = (-(Fraction(2) ** (it[1] - 1)) if it[0] else Fraction(0)) / (Fraction(2) ** it[2])
    hi = (Fraction(2) ** (it[1] - it[0]) - 1) / (Fraction(2) ** it[2])
    vals = [v for row in tq for v in row]
    steps = [tq[i + 1][j] - tq[i][j] for i in range(len(tq) - 1) for j in range(len(tq[0]))] + \
            [tq[i][j + 1] - tq[i][j] for i in range(len(tq)) for j in range(len(tq[0]) - 1)]
    wide = prio == "Speed" and asic and lut2d_speed_asic_wide_recorded(p, it, tt, out_t, ins, asic)
    # an unsigned table = intermediate type with a falling step (every falling step is "outside" an unsigned type) on
    # the recorded tuples of LUT_ASIC_UFALL -- 24 of 24 bit-exact with F = Wi
    ufall = bool(prio == "Speed" and asic and ins and len(ins) >= 2 and steps and min(steps) < 0 and
                 lut_asic_ufall_cell(2, p, it, tt, asic, True) and
                 lut_asic_ufall_recorded(2, p, it, tt, out_t, [tuple(t_[:3]) for t_ in ins[:2]], [
                     _lut_type(p.get("BreakpointsForDimension%dDataTypeStr" % d_,
                                     "Inherit: Same as corresponding input"), tuple(ins[d_ - 1][:3]))
                     for d_ in (1, 2)]) is None)
    if not wide and not ufall and not all(lo <= v <= hi for v in vals + steps):
        raise ValueError("2-D inherited fraction type: a table value or a step between neighbouring table values lies "
                         "outside the intermediate type %s; this case is not determined by the recorded data"
                         % _tstr_short(it))
    ult = p.get("UseLastTableValue") == "on"
    if prio == "Speed" and not asic:
        if not ult and lut2d_exact_fractions(p, ins) and (str(p["IntermediateResultsDataTypeStr"]) != _INHERIT_RULE or tuple(tt) == tuple(out_t)):
            return "fixdt(0,17,16)"   # (any word of the input's fraction bits or more gives the same)
        return _lut2d_speed_host(p, tq, tt, out_t, ins, ult)
    if prio == "Speed":
        # ASIC/FPGA, explicit / 'Same as output' intermediate (Wi, Fi) as written: F = Wi fraction bits in both
        # dimensions (29 of 29 such modules; 5 of them contradict the 1-D form Wt + Fi - Ft,
        # which is smaller there). Where Wt + Fi - Ft > Wi: F = Wt + Fi - Ft on the recorded tuples LUT2D_SPEED_ASIC_WIDE
        # only (Wt + Fi - Ft = 32..35 there, no 32 cap); elsewhere refused.
        F, F1d = it[1], tt[1] + it[2] - tt[2]
        if F1d > F and wide:
            # LUT2D_SPEED_ASIC_WIDE: F = Wt + Fi - Ft (the 1-D form; 32..35 on the recorded tuples). One recording
            # fits F = 32 only (31: 4 steps differ, 33: 4, 34: 6, 40: 7); the 12 other recordings of the span fit
            # every F >= 24
            return "fixdt(0,%d,%d)" % ((F1d, F1d) if ult else (F1d + 1, F1d))
        if F1d > F:
            raise ValueError("2-D inherited fraction type with InternalRulePriority Speed: table word + intermediate "
                             "fraction - table fraction (%d) exceeds the intermediate word (%d); not determined by "
                             "the recorded data outside the recorded tuples (ufix32 table, ufix16 intermediate with the "
                             "table's fraction)" % (F1d, F))
        return "fixdt(0,%d,%d)" % ((F, F) if ult else (F + 1, F))
    if not asic and str(p["IntermediateResultsDataTypeStr"]) != _INHERIT_RULE and ins:
        same = str(p["IntermediateResultsDataTypeStr"]).startswith("Inherit")
        if any(t[1] > 24 and (t[0] or same) for t in ins[:2] if isinstance(t, (tuple, list))) or same and tt[1] + it[2] - tt[2] > 31:
            raise ValueError("2-D inherited fraction type with InternalRulePriority Precision on x86-64, an input of more than 24 bits or "
                             "table word + intermediate fraction - table fraction above 31: Simulink was recorded with other words there")
    return "fixdt(0,32,32)" if ult else "fixdt(0,32,31)"


def _lut2d_as_nd(p):
    """The parameters of a 2-D Lookup Table written as an n-D table of two dimensions (the matrix in column order)."""
    q = {k: v for k, v in p.items() if k != "_ND2"}
    rows = [r.split() for r in str(p["Table"]).strip()[1:-1].split(";")]
    n1, n2 = len(rows), len(rows[0])
    q["Table"] = "reshape([%s], [%d %d])" % (" ".join(rows[r][c] for c in range(n2) for r in range(n1)), n1, n2)
    q["NumberOfTableDimensions"] = "2"
    q.setdefault("UseLastTableValue", "off")
    return q


def _blk_lut2d(case):
    if case["params"].get("_ND2"):
        # the native grid span of the 2-D table (engine gate _lut2d_nd_grid): the n-D dimension-by-dimension rule
        return _blk_lutnd_dims(dict(case, params=_lut2d_as_nd(case["params"])))
    """2-D Lookup Table: table rows follow dimension 1, columns dimension 2.
    Flat / Nearest pick an index per dimension like the 1-D table; Linear point-slope interpolates along
    dimension 1 at the two neighbouring columns, then along dimension 2, every step in the intermediate type."""
    p = case["params"]
    ins = _ins(case)
    bqs, tq, out_t = _lut2d_setup(p, [x[:3] for x in ins])
    us = [Fraction(n) / (Fraction(2) ** f) for s, w, f, n in ins[:2]]
    fm = _blk_fm(p)
    meth = p["InterpMethod"]
    idx, clipped = [], []
    for bq, u in zip(bqs, us):
        last = len(bq) - 1
        uu = min(max(u, bq[0]), bq[last])
        k = 0
        while k < last - 1 and uu >= bq[k + 1]:
            k += 1
        idx.append(k)
        clipped.append(uu)

    def pick(dim):
        k, uu, bq = idx[dim], clipped[dim], bqs[dim]
        if meth == "Flat":
            return k + 1 if uu >= bq[k + 1] else k
        return k + 1 if (uu - bq[k]) >= (bq[k + 1] - uu) else k
    if meth in ("Flat", "Nearest"):
        y = tq[pick(0)][pick(1)]
    else:
        lut_linear_types_recorded(p)
        it = _lut2d_itype(p, out_t, _asic(case.get("hw")))
        tt_ = _lut_type(p["TableDataTypeStr"], out_t)

        def qi(x):
            return Fraction(_quant_fraction(x, it[0], it[1], it[2], fm)) / (Fraction(2) ** it[2])
        ft = p.get("FractionDataTypeStr", _INHERIT_RULE)
        if str(ft).startswith("Inherit"):
            ft = lut2d_inherited_fraction(p, tq, it, _asic(case.get("hw")), out_t, [x[:3] for x in ins[:2]])   # ValueError outside the envelope
        lut2d_fraction_gap_ok(ft, lut2d_gaps(p, [tuple(x[:3]) for x in _ins(case)[:2]]))   

        def fr(dim):
            k, uu, bq = idx[dim], clipped[dim], bqs[dim]
            f_ = (uu - bq[k]) / (bq[k + 1] - bq[k])
            if not str(ft).startswith("Inherit"):
                fs, fw, ff = _named_type(ft)
                if lut_round1_rounds_up(f_, ff, fm["rm"]):
                    lut_round1_event("lut2d", p, _asic(case.get("hw")), ff, dim)
                f_ = Fraction(_quant_fraction(f_, fs, fw, ff, {"rm": fm["rm"], "om": "Saturate"})) / (Fraction(2) ** ff)
            return f_

        tt2 = _lut_type(p["TableDataTypeStr"], out_t)
        wide2 = lut1d_wide_term(p, it, tt2)   # saturation on, signed table = intermediate: the term not saturated
        mag2 = lut2d_magnitude_first(tt2, _asic(case.get("hw")))

        def qw(x):   # rounded to the intermediate LSB, not saturated
            return Fraction(_round_quot(*_scaled(x, it[2]), fm["rm"])) / (Fraction(2) ** it[2])

        def lin(y0, y1, f_, first=True):
            if LUT2D_DIFF_EXACT:   # the slope from the values as they are (table type / intermediate), product rounded
                if first and mag2 and y1 < y0:
                    return qi(qi(y0) - qw(f_ * (y0 - y1)))
                return qi(qi(y0) + (qw(f_ * (y1 - y0)) if wide2 else qi(f_ * (y1 - y0))))
            y0, y1 = qi(y0), qi(y1)
            return qi(y0 + qi(f_ * (y1 - y0)))
        k1, k2 = idx
        f1, f2 = fr(0), fr(1)
        # UseLastTableValue: at / beyond the last breakpoint of a dimension that dimension uses the last index
        # with a zero fraction (the fraction type cannot hold 1)
        if p.get("UseLastTableValue") == "on":
            if clipped[0] >= bqs[0][-1]:
                k1, f1 = len(bqs[0]) - 1, Fraction(0)
            if clipped[1] >= bqs[1][-1]:
                k2, f2 = len(bqs[1]) - 1, Fraction(0)
        n1, n2 = min(k1 + 1, len(bqs[0]) - 1), min(k2 + 1, len(bqs[1]) - 1)
        if ORDER_2D == "dim1_first":
            a = lin(tq[k1][k2], tq[n1][k2], f1)
            b = lin(tq[k1][n2], tq[n1][n2], f1)
            y = lin(a, b, f2, False)
        else:
            a = lin(tq[k1][k2], tq[k1][n2], f2)
            b = lin(tq[n1][k2], tq[n1][n2], f2)
            y = lin(a, b, f1, False)
    if out_t == "double":
        return {"cls": "double", "num": _fmt_double(float(y))}
    os_, ow, of = out_t
    return _out(os_, ow, of, _quant_fraction(y, os_, ow, of, lut_flat_fm(p, _lut_type(p["TableDataTypeStr"], out_t), fm)))


def _blk_sat_x(case):
    """Saturation with an explicit output type: the input is cast to the output type
    (block rounding, saturating), then clamped to the limits quantised to the output type (nearest, saturate)."""
    p = case["params"]
    s, w, f, n = _ins(case)[0]
    os_, ow, of = _named_type(p["OutDataTypeStr"])
    fm = _blk_fm(p)
    v = _cast(n, f, os_, ow, of, {"rm": fm["rm"], "om": "Saturate"})
    hi = _quant_param(float(p["UpperLimit"]), os_, ow, of)
    lo = _quant_param(float(p["LowerLimit"]), os_, ow, of)
    return _out(os_, ow, of, min(max(v, lo), hi))


def _blk_abs_x(case):
    """Abs with an explicit output type: |u| exactly, then cast to the output type
    with the block's rounding and overflow mode."""
    p = case["params"]
    s, w, f, n = _ins(case)[0]
    os_, ow, of = _named_type(p["OutDataTypeStr"])
    return _out(os_, ow, of, _cast(abs(n), f, os_, ow, of, _blk_fm(p)))


_RESHAPE_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _reshape_rows(body):
    """A rectangular matrix of finite real literals, with MATLAB row boundaries."""
    if re.search(r",[ \t]*,", body):
        raise ValueError("Simulink:Parameters:InvParamSetting: empty element between commas")
    rows = []
    for line in re.split(r";|\r\n|[\r\n]", body):
        if not line.strip(" \t"):
            continue
        words = re.split(r"(?:[ \t]*,[ \t]*|[ \t]+)", line.strip(" \t"))
        for word in words:
            if re.fullmatch(r"[0-9.eE_+\-]*[0-9]_[0-9][0-9.eE_+\-]*", word):
                raise ValueError("Simulink:Parameters:InvParamSetting: MATLAB:m_illegal_character in numeric literal")
            if not _RESHAPE_NUMBER.fullmatch(word) or not math.isfinite(float(word)):
                raise ValueError("an n-D table is written as a rectangular matrix of finite numeric literals")
        if rows and len(words) != len(rows[0]):
            raise ValueError("Simulink:Parameters:InvParamSetting: unequal matrix row lengths")
        rows.append(words)
    if not rows:
        raise ValueError("empty reshape argument")
    return rows


def lutnd_reshape(text):
    """Read the source matrix in MATLAB column order and the size vector without truncation."""
    match = re.fullmatch(r"\s*reshape\(\s*\[([^\[\]]*)\]\s*,\s*\[([^\[\]]*)\]\s*\)\s*", str(text))
    if not match:
        raise ValueError("an n-D table is written as reshape([values], [n1 n2 ...])")
    rows = _reshape_rows(match[1])
    dims = _reshape_rows(match[2])
    if len(dims) != 1:
        raise ValueError("an n-D table is written as reshape(values, [sizes]) with a row of dimensions")
    sizes = [float(word) for row in dims for word in row]
    if any(not d.is_integer() or d < 0 for d in sizes):
        raise ValueError("Simulink:Parameters:InvParamSetting: reshape dimensions must be nonnegative integers")
    shape = [int(d) for d in sizes]
    if math.prod(shape) != len(rows) * len(rows[0]):
        raise ValueError("reshape source and destination have different numbers of elements")
    return [word for column in zip(*rows) for word in column], shape


def table_tokens(text):
    """The numeric literals of a table as written (reshape([...], [...]), a matrix or a vector), in written order."""
    v = str(text).strip()
    m = re.match(r"^reshape\s*\(\s*\[(.*?)\]", v)
    body = m.group(1) if m else v.strip("[]")
    return [w for w in re.split(r"[\s,;]+", body) if w]


def table_reading(tok, block):
    """How this engine's table reader takes one literal: the n-D Lookup Table readers (lutnd_table for fixed-point
    tables, the float path for double / single tables) take every literal as its nearest binary64 double, as MATLAB
    does; the Interpolation Using Prelookup reader (fxprelookup) keeps the literal as written. None for no numeric
    literal."""
    try:
        if block == "LookupND":
            return Fraction(float(tok))
        return Fraction(tok)
    except (ValueError, ZeroDivisionError, OverflowError):
        return None


def table_readings(text, block):
    """Every table literal whose reading by this block's table reader (table_reading) differs from MATLAB's binary64
    value of it: [(position, literal, reading, binary64 value)]. Two spellings of one double compare by the literal
    itself: 1.000042438507080078125 is that double and is not listed."""
    out = []
    for pos, tok in enumerate(table_tokens(text)):
        a = table_reading(tok, block)
        if a is None:
            continue   # not a numeric literal: the readers refuse it themselves
        try:
            f = float(tok)
        except ValueError:
            f = float(Fraction(tok))
        if f != f or f in (float("inf"), float("-inf")):
            continue
        binary = Fraction.from_float(f)
        if a != binary:
            out.append((pos + 1, tok, a, binary))
    return out


def _exact_decimal(v):
    """A rational with a finite decimal expansion (every double has one) written out exactly; p/q otherwise."""
    v = Fraction(v)
    if not _finite(v):
        return "%d/%d" % (v.numerator, v.denominator)
    n = 0
    while (v * 10 ** n).denominator != 1:
        n += 1
    q = int(v * 10 ** n)
    digits = str(abs(q)).rjust(n + 1, "0")
    return ("-" if q < 0 else "") + (digits[:-n] + "." + digits[-n:] if n else digits)


def table_binary_text(text, block):
    """The same table with each literal whose readings differ from its double written as that double, exactly."""
    bad = {pos for pos, _, _, _ in table_readings(text, block)}
    if not bad:
        return text
    v = str(text)
    m = re.match(r"^(\s*reshape\s*\(\s*\[)(.*?)(\].*)$", v, re.S) or re.match(r"^(\s*\[?)(.*?)(\]?\s*)$", v, re.S)
    head, body, tail = m.groups()
    parts = re.split(r"([\s,;]+)", body)
    k = 0
    for i, w in enumerate(parts):
        if w and not re.fullmatch(r"[\s,;]+", w):
            k += 1
            if k in bad:
                parts[i] = str(Decimal(float(w) if not re.search(r"/", w) else float(Fraction(w))))
    return head + "".join(parts) + tail


def table_single_ties(text, block):
    """n-D Lookup Table literals whose exact decimal and nearest binary64 double round to different binary32 words:
    [(position, literal, decimal, double, binary32 word of the decimal, binary32 word of the double)]. The engine
    stores the double's word (as MATLAB parses the literal); how Simulink stores such a literal in a single table is
    not recorded."""
    if block != "LookupND":
        return []
    out = []
    for pos, tok in enumerate(table_tokens(text)):
        try:
            dec = Fraction(tok)
            f = float(tok)
        except (ValueError, ZeroDivisionError, OverflowError):
            continue
        if f != f or f in (float("inf"), float("-inf")):
            continue
        binary = Fraction(f)
        # a zero keeps its sign: -1e-400 is the double -0.0, and a written -0 is negative too (Fraction drops it)
        neg_b = math.copysign(1.0, f) < 0
        neg_d = dec < 0 or (dec == 0 and tok.strip().startswith("-"))
        if dec != binary or (dec == 0 and neg_d != neg_b):
            wd, wb = _binary32_word(dec, neg_d), _binary32_word(binary, neg_b)
            if wd != wb:
                out.append((pos + 1, tok, dec, ("-0" if neg_b and f == 0 else binary), wd, wb))
    return out


def _binary32_word(q, neg=None):
    """The IEEE binary32 word (8 hex digits) nearest to the rational q (round half to even; overflow to infinity).
    neg: the sign where q is 0 or rounds to 0 (default: q < 0)."""
    q = Fraction(q)
    sign = 0x80000000 if (q < 0 if neg is None else neg) else 0
    a = abs(q)
    if a == 0:
        return "%08x" % sign
    e = a.numerator.bit_length() - a.denominator.bit_length()
    if Fraction(2) ** e > a:
        e -= 1
    e = max(e, -126)
    m = a / Fraction(2) ** (e - 23)   # significand scaled to 24 bits (subnormal: fewer)
    n, r = divmod(m.numerator, m.denominator)
    if 2 * r > m.denominator or (2 * r == m.denominator and n % 2):
        n += 1
    if n >= 1 << 24:
        n >>= 1
        e += 1
    if e > 127:
        return "%08x" % (sign | 0x7f800000)
    if n < 1 << 23:   # subnormal
        return "%08x" % (sign | n)
    return "%08x" % (sign | ((e + 127) << 23) | (n - (1 << 23)))


def table_single_tie_reason(tie):
    pos, tok, dec, binary, wd, wb = tie
    return ("table value %d (%s) is read here, as MATLAB reads it, as the double %s, which single stores as %s; its "
            "exact decimal value lies on the other side of a binary32 rounding midpoint (%s), and how Simulink stores "
            "such a literal in a single table is not recorded; write the value as that double"
            % (pos, tok, binary if isinstance(binary, str) else _exact_decimal(binary), wb, wd))


def table_not_double_reason(text, block):
    """The strict form, for callers that do not compare the stored words: any literal this block's reader takes as
    another value than Simulink's double is refused, with the two values; an n-D table literal whose decimal and
    double round to different binary32 words is refused as well (the table type is not known here)."""
    bad = table_readings(text, block)
    if not bad:
        ties = table_single_ties(text, block)
        return table_single_tie_reason(ties[0]) + " (where the table type is single)" if ties else None
    pos, tok, a, binary = bad[0]
    return ("table value %d (%s) is read here as the decimal %s, while Simulink uses its nearest double %s; write the "
            "value as that double (for example 0.125 or 0.0625)" % (pos, tok, _exact_decimal(a), _exact_decimal(binary)))


def _finite(v):
    d = Fraction(v).denominator
    while d % 2 == 0:
        d //= 2
    while d % 5 == 0:
        d //= 5
    return d == 1


def lutnd_table(text):
    """Index a reshape table in MATLAB dimension order for fixed-point computation."""
    words, shape = lutnd_reshape(text)
    if any(d < 2 for d in shape):
        raise ValueError("an n-D table is written as reshape([values], [n1 n2 ...]) with every dimension at least 2")
    # every literal is a MATLAB double first (binary64), as the recordings show: an exact decimal and its
    # binary64 value can quantise to different sides of a table-type LSB tie
    vals = []
    for word in words:
        try:
            vals.append(Fraction(float(word)))
        except (OverflowError, ValueError):
            raise ValueError("an n-D table value must be a finite number, got %r" % word)
    table = {}
    for lin, v in enumerate(vals):
        idx, r = [], lin
        for d in shape:
            idx.append(r % d)
            r //= d
        table[tuple(idx)] = v
    return table, shape


def lutnd_magnitude(tt, it):
    """The falling term from the magnitude (as the 1-D rule lut1d_magnitude_slope): an unsigned 8 / 16-bit table type
    that is the intermediate type (0 of 1240 steps wrong with it, 175 without)."""
    return isinstance(tt, tuple) and tt[0] == 0 and tt[1] in (8, 16) and tuple(it) == tuple(tt)


def _blk_lutnd_v1(case):
    """n-D Lookup Table, 3 or 4 dimensions (host, InternalRulePriority
    Speed, inherited intermediate / fraction types, Clip; 74,936 steps equal). Breakpoints and table quantised to their
    types (nearest); Flat / Nearest take a table value per dimension as the 1-D table and cast it to the output (floor);
    Linear point-slope interpolates dimension 1 first, then 2, ...: every step y0 + floor(f * (y1 - y0)) in the
    intermediate type (= the output type), floor and wrap, f floored to F fraction bits -- F = the intermediate word,
    16 where the falling term comes from the magnitude (lutnd_magnitude: y0 - floor(f * (y0 - y1)))."""
    p = case["params"]
    ins = _ins(case)
    dims = int(str(p["NumberOfTableDimensions"]).strip())
    its_ = [x[:3] for x in ins[:dims]]
    ot_txt = str(p.get("OutDataTypeStr", _SAME_FIRST))
    out_t = tuple(its_[0]) if ot_txt == _SAME_FIRST else _named_type(ot_txt)
    tt = _lut_type(str(p.get("TableDataTypeStr", "Inherit: Same as output")), out_t)
    table, shape = lutnd_table(p["Table"])
    if len(shape) != dims:
        raise ValueError("the table has %d dimensions, NumberOfTableDimensions is %d" % (len(shape), dims))

    def qv(v, t):
        return Fraction(_quant_param(v, *t)) / (Fraction(2) ** t[2])
    bqs = []
    for d in range(1, dims + 1):
        bt = _lut_type(str(p.get("BreakpointsForDimension%dDataTypeStr" % d, "Inherit: Same as corresponding input")),
                       tuple(its_[d - 1]))
        bq = [qv(b, bt) for b in _vec(p["BreakpointsForDimension%d" % d])]
        if len(bq) != shape[d - 1] or any(b1 <= b0 for b0, b1 in zip(bq, bq[1:])):
            raise ValueError("n-D Lookup Table: breakpoints of dimension %d must be strictly increasing and match the "
                             "table size %d" % (d, shape[d - 1]))
        bqs.append(bq)
    tq = {k: qv(v, tt) for k, v in table.items()}
    s_, w_, f_ = out_t

    def wrap_floor(v, t):
        s, w, f = t
        n = (v * (Fraction(2) ** f)).__floor__()
        n &= (1 << w) - 1
        if s and n >= 1 << (w - 1):
            n -= 1 << w
        return Fraction(n) / (Fraction(2) ** f)
    us = [Fraction(n) / (Fraction(2) ** f) for s, w, f, n in ins[:dims]]
    loc = []
    for u, bq in zip(us, bqs):
        last = len(bq) - 1
        uu = min(max(u, bq[0]), bq[last])
        k = 0
        while k < last - 1 and uu >= bq[k + 1]:
            k += 1
        loc.append((k, uu))
    meth = p["InterpMethod"]
    if meth in ("Flat", "Nearest"):
        idx = []
        for (k, uu), bq in zip(loc, bqs):
            if meth == "Flat":
                idx.append(k + 1 if uu >= bq[k + 1] else k)
            else:
                idx.append(k + 1 if (uu - bq[k]) >= (bq[k + 1] - uu) else k)
        v = tq[tuple(idx)] * (Fraction(2) ** f_)
        return _out(s_, w_, f_, _overflow(v.__floor__(), s_, w_, "Wrap"))
    it = out_t
    mag = lutnd_magnitude(tt, it)
    F = 16 if mag else it[1]
    fs = [Fraction(((uu - bq[k]) / (bq[k + 1] - bq[k]) * (Fraction(2) ** F)).__floor__()) / (Fraction(2) ** F)
          for (k, uu), bq in zip(loc, bqs)]
    ks = [k for k, _ in loc]

    def rec(d, base):   # dimension dims-1 at the top: dimension 1 is interpolated first
        if d < 0:
            return tq[tuple(base)]
        b0, b1 = list(base), list(base)
        b0[d], b1[d] = ks[d], min(ks[d] + 1, len(bqs[d]) - 1)
        y0, y1 = wrap_floor(rec(d - 1, b0), it), wrap_floor(rec(d - 1, b1), it)
        if mag and y1 < y0:
            return wrap_floor(y0 - wrap_floor(fs[d] * (y0 - y1), it), it)
        return wrap_floor(y0 + wrap_floor(fs[d] * (y1 - y0), it), it)
    y = wrap_floor(rec(dims - 1, [0] * dims), out_t)
    return _out(s_, w_, f_, int(y * (Fraction(2) ** f_)))


def lutnd_setup(p, its):
    """n-D Lookup Table: (breakpoints per dimension quantised to their types, the table {index: value} quantised to
    the table type, its shape, the output type, the table type)."""
    dims = int(str(p["NumberOfTableDimensions"]).strip())
    ot_txt = str(p.get("OutDataTypeStr", _SAME_FIRST))
    if ot_txt == _SAME_FIRST:
        out_t = tuple(its[0])
    elif ot_txt.startswith("Inherit"):
        out_t = "double"
    else:
        out_t = _named_type(ot_txt)
    tt = _lut_type(str(p.get("TableDataTypeStr", "Inherit: Same as output")), out_t)
    table, shape = lutnd_table(p["Table"])
    if len(shape) != dims:
        raise ValueError("the table has %d dimensions, NumberOfTableDimensions is %d" % (len(shape), dims))
    bqs = []
    for d in range(1, dims + 1):
        bt = _lut_type(str(p.get("BreakpointsForDimension%dDataTypeStr" % d, "Inherit: Same as corresponding input")),
                       tuple(its[d - 1]))
        bq = [Fraction(_quant_param(b, *bt)) / (Fraction(2) ** bt[2]) for b in _vec(p["BreakpointsForDimension%d" % d])]
        if len(bq) != shape[d - 1] or any(b1 <= b0 for b0, b1 in zip(bq, bq[1:])):
            raise ValueError("n-D Lookup Table: breakpoints of dimension %d must be strictly increasing and match the "
                             "table size %d" % (d, shape[d - 1]))
        bqs.append(bq)
    tq = {k: (Fraction(v) if tt == "double" else Fraction(_quant_param(v, *tt)) / (Fraction(2) ** tt[2]))
          for k, v in table.items()}
    return bqs, tq, shape, out_t, tt


def _lutnd_same_setup(p, xt, asic=False):
    """Stored words for a 3-D point-slope table with the intermediate type set to the output. Host: the fraction width
    below. ASIC / FPGA: the fraction
    has max(Wt + Fo - Ft, Wo) bits - the table word moved to the output fraction, at least the output word."""
    bqs, values, _, ot, tt = lutnd_setup(p, [xt] * 3)
    axes = tuple(tuple(int(v * (1 << xt[2])) for v in axis) for axis in bqs)
    words = {k: int(v * (1 << tt[2])) for k, v in values.items()}
    # An inherited unsigned fraction uses the output word on signed inputs. On unsigned
    # inputs the host division also supplies at least 32 minus the larger native word.
    in_word = _native_container(xt[1], (8, 16, 32))
    out_word = _native_container(ot[1], (8, 16, 32))
    bits = ot[1] if xt[0] else max(ot[1], 32 - max(out_word, in_word))
    if asic:
        bits = max(tt[1] + ot[2] - tt[2], ot[1])
    last = p.get("UseLastTableValue") == "on"
    return axes, words, ot, tt, min(bits, 32 if last else 31), last


def _blk_lutnd_same(case):
    ins = _ins(case)
    p = case["params"]
    asic = _asic(case.get("hw"))
    axes, table, ot, tt, bits, last = _memo_setup("lutnd_same", _lutnd_same_setup, p, (ins[0][:3], asic))
    fm = _blk_fm(p)
    rm, om = fm["rm"], fm["om"]
    unit = 1 << bits
    bounds, fracs = [], []
    for axis, (_, _, _, x) in zip(axes, ins):
        x = min(max(x, axis[0]), axis[-1])
        k = min(bisect_right(axis, x) - 1, len(axis) - 2)
        if last and x == axis[-1]:
            bounds.append((k + 1, k + 1))
            fracs.append(0)
        else:
            f = _round_quot((x - axis[k]) * unit, axis[k + 1] - axis[k], rm)
            if x < axis[k + 1] and f >= unit:
                lut_round1_event("lutnd_s", p, asic, bits, len(fracs))
                if last and lut_limit_reported(asic, 3, bits, ot[1], True):
                    _lut_fraction_limited()
            bounds.append((k, k + 1))
            # UseLastTableValue on: a fraction that rounds to one inside the last interval stays one LSB below - on the
            # host for the container widths, on ASIC / FPGA for every width (the recordings)
            fracs.append(min(f, unit - 1) if last and (bits in (8, 16, 32) or asic) else f)

    sign, width, frac = ot
    def blend(a, b, d):
        source_frac = tt[2] if d == 0 else frac
        base = _cast(a, source_frac, sign, width, frac, fm)
        delta = b - a
        magnitude = lutnd_magnitude(tt, ot) or (d > 0 and width == 32)
        product = fracs[d] * (abs(delta) if magnitude else delta)
        step = _shift_round(product, bits + source_frac, frac, rm)
        if width < 32 and (tt != ot or (not sign and width == 12)):
            step = _overflow(step, sign, width, om)
        return _overflow(base - step if magnitude and delta < 0 else base + step, sign, width, om)

    # The first table dimension is contiguous in Simulink's stored array.
    i0, i1 = bounds[0]
    rows = [blend(table[i0, j, k], table[i1, j, k], 0) for k in bounds[2] for j in bounds[1]]
    y = blend(blend(rows[0], rows[1], 1), blend(rows[2], rows[3], 1), 2)
    return _out(sign, width, frac, y)


def _marked_cast(convert, warns, silent):
    """ convert with an overflow counted in it marked: one Simulink warns of (LUT_OUTPUT_CAST),
    or a wrap it does not warn of (LUT_SILENT_CAST)."""
    LUT_OUTPUT_CAST[0], LUT_SILENT_CAST[0] = warns, silent and not warns
    try:
        return convert()
    finally:
        LUT_OUTPUT_CAST[0], LUT_SILENT_CAST[0] = False, False


def _lutnd_same_asic_setup(p, xt):
    bqs, values, _, ot, tt = lutnd_setup(p, [xt] * 3)
    stored = lambda v, f: int(v * Fraction(2) ** f)   # (a fraction length may be negative)
    return tuple(tuple(stored(v, xt[2]) for v in axis) for axis in bqs), {k: stored(v, tt[2]) for k, v in values.items()}, \
        ot, tt, max(tt[1] + ot[2] - tt[2], ot[1]), p.get("UseLastTableValue") == "on"


def _blk_lutnd_same_asic(case):
    """3-D linear point-slope on ASIC / FPGA with the intermediate type 'Same as output' for the types _blk_lutnd_same is
    not equal to Simulink on: unsigned outputs, signed 32-bit outputs, negative fraction lengths and fractions over 31
    bits. The fraction
    has max(Wt + Fo - Ft, Wo) bits without a limit; dimension 1 first; y0 is cast into the output type; the slope term
    is the exact product of the fraction and the signed difference, rounded to the output fraction and, unless table
    and output type are the same, cast into the output type; so is the sum. All integers are exact here."""
    ins, p = _ins(case), case["params"]
    axes, table, (sign, width, frac), tt, bits, last = _memo_setup("lutnd_same_asic", _lutnd_same_asic_setup, p,
                                                                   (ins[0][:3],))
    fm = _blk_fm(p)
    rm, om, unit = fm["rm"], fm["om"], 1 << bits
    bounds, fracs = [], []
    for axis, (_, _, _, x) in zip(axes, ins):
        x = min(max(x, axis[0]), axis[-1])
        k = min(bisect_right(axis, x) - 1, len(axis) - 2)
        if last and x == axis[-1]:
            bounds.append((k + 1, k + 1))
            fracs.append(0)
        else:
            f = _round_quot((x - axis[k]) * unit, axis[k + 1] - axis[k], rm)
            if x < axis[k + 1] and f >= unit:
                lut_round1_event("lutnd_s", p, True, bits, len(fracs))
                if last:
                    _lut_fraction_limited()   # Simulink warns of it, whatever the overflow setting (S00299, S00642)
            bounds.append((k, k + 1))
            fracs.append(min(f, unit - 1) if last else f)
    same = tuple(tt) == (sign, width, frac)
    # which overflow Simulink warns of: with saturation on any conversion; wrapping, only
    # the start value of dimension 1 and only with UseLastTableValue on
    saturate = om == "Saturate"

    def blend(a, b, d):
        source_frac = tt[2] if d == 0 else frac
        base = _marked_cast(lambda: _cast(a, source_frac, sign, width, frac, fm), saturate or (last and d == 0), True)
        step = _shift_round(fracs[d] * (b - a), bits + source_frac, frac, rm)
        if not same:
            term = step
            step = _marked_cast(lambda: _overflow(term, sign, width, om), saturate, True)
        return _marked_cast(lambda: _overflow(base + step, sign, width, om), saturate, True)

    i0, i1 = bounds[0]
    rows = [blend(table[i0, j, k], table[i1, j, k], 0) for k in bounds[2] for j in bounds[1]]
    y = blend(blend(rows[0], rows[1], 1), blend(rows[2], rows[3], 1), 2)
    return _out(sign, width, frac, y)


def _blk_lutnd(case):
    """n-D Lookup Table: the dimension-by-dimension rule (_blk_lutnd_dims) where the engine's gate chose it
    (_NDRule 'dims', recordings), else the earlier rule of recordings"""
    if case["params"].get("_NDRule") == "same_output_asic":
        return _blk_lutnd_same_asic(case)
    if case["params"].get("_NDRule") == "same_output":
        return _blk_lutnd_same(case)
    if case["params"].get("_NDRule") == "dims":
        return _blk_lutnd_dims(case)
    if case["params"].get("_NDRule") == "same_output_host":
        return _blk_lutnd_same_host(case)
    return _blk_lutnd_v1(case)


def _lutnd_same_host_setup(p, xt, *more):
    """Stored integers and the fraction width F of _blk_lutnd_same_host. xt, *more: the three input types, or their one
    type; with different ones every breakpoint list is in its own input's type. F is the table word at the output's fraction, at
    least the output word; with unsigned breakpoints also at least what the division and the product leave of 32 bits:
    min(32 - input container, 32 - output container - (table fraction - output fraction, if positive))."""
    xts = [xt] * 3 if not more else [xt, *more]
    bqs, values, _shape, ot, tt = lutnd_setup(p, xts)
    axes = tuple(tuple(int(v * (Fraction(2) ** t[2])) for v in axis) for axis, t in zip(bqs, xts))
    words = {k: int(v * (Fraction(2) ** tt[2])) for k, v in values.items()}
    finer = tt[2] - ot[2]
    bits = max(0, tt[1] - finer, ot[1])
    if not any(t[0] for t in xts):   # (every input unsigned; the widest input's container)
        bits = max(bits, min(32 - _native_container(max(t[1] for t in xts), (8, 16, 32)),
                             32 - _native_container(ot[1], (8, 16, 32)) - max(0, finer)))
    last = str(p.get("UseLastTableValue", "off")).strip() == "on"
    return axes, words, ot, tt, min(bits, 32 if last else 31), last


def lutnd_same_host_limits(bits, last):
    """Whether _blk_lutnd_same_host keeps a fraction below 1 that rounds to 1 one LSB below 1."""
    return bool(last and bits in (8, 16, 32))


def lutnd_same_host_limit_reported(bits, ot):
    """Whether Simulink reports that as a saturation: recorded where the fraction has the output's own word."""
    return bits == ot[1] and bits in (8, 16)


def _blk_lutnd_same_host(case):
    """ 3-D linear point-slope on the x86-64 host, intermediate type
    'Same as output', three inputs of one type, inherited breakpoint types: the rule froze in (native: 426
    public designs the earlier forms refuse, 142 of them held back while the rule was sought). Dimension 1 first; each
    step: start + round(f * difference) in the output's container word, the last result into the output type.
      In dimensions 2 and 3 the difference of two intermediate values wraps in the SIGNED container, whatever the
      overflow setting, unless the output word is itself 8, 16 or 32 bits; Simulink gives no warning of that wrap.
    Warnings (native logs of 332 of these designs, all equal): saturating, any conversion that leaves its type; wrapping,
    the start value of dimension 1 where UseLastTableValue takes the last table value itself, and the last result leaving an output word that is not
    8 / 16 / 32 bits. Not evaluated: an output word of 32 bits, and a 32-bit table whose values fall by 2^31 or more."""
    ins, p = _ins(case), case["params"]
    axes, table, ot, tt, bits, last = _memo_setup("lutnd_same_host", _lutnd_same_host_setup, p,
                                                   tuple(tuple(i[:3]) for i in ins[:3]))
    fm = _blk_fm(p)
    rm, om = fm["rm"], fm["om"]
    sign, width, frac = ot
    box = _native_container(width, (8, 16, 32))
    native, one_type = box == width, tuple(tt) == tuple(ot)
    unit, limits = 1 << bits, lutnd_same_host_limits(bits, last)
    term_word = box + (1 if sign == 0 or one_type else 0)
    small_unsigned = tt[0] == 0 and tt[1] in (8, 16) and one_type
    magnitude = (tt[1] == 32 or small_unsigned, width == 32 or small_unsigned)
    saturates, judged = om == "Saturate", width != 32

    def fit(n, s, w, warns):   # warns "start": not settled, see step
        LUT_OUTPUT_CAST[0] = judged and warns is True
        LUT_SILENT_CAST[0] = judged and (warns if warns == "start" else not warns)
        try:
            return _overflow(n, s, w, om)
        finally:
            LUT_OUTPUT_CAST[0], LUT_SILENT_CAST[0] = False, False

    bounds, fracs = [], []
    for axis, (_s, _w, _f, x) in zip(axes, ins):
        x = min(max(x, axis[0]), axis[-1])
        k = min(bisect_right(axis, x) - 1, len(axis) - 2)
        if last and x == axis[-1]:
            bounds.append((k + 1, k + 1))
            fracs.append(0)
            continue
        f = _round_quot((x - axis[k]) * unit, axis[k + 1] - axis[k], rm)
        if limits and f >= unit:
            f = unit - 1
            if lutnd_same_host_limit_reported(bits, ot):
                _lut_fraction_limited()
        bounds.append((k, k + 1))
        fracs.append(f)

    def step(y0, y1, d):
        delta, source = y1 - y0, tt[2] if d == 0 else frac
        if d == 0:
            if tt[1] == 32 and delta <= -(1 << 31) and not saturates:
                _overflow(delta, 1, 32, "Wrap")   # counted, not marked: whether Simulink warns here is not settled
            # wrapping, last value on: Simulink warns where dimension 1 takes the last table value itself (94 designs); of an
            # overflow elsewhere only there is one silent design: counted apart
            at_last = bounds[0][0] == len(axes[0]) - 1
            y0 = fit(_shift_round(y0, source, frac, rm), sign, box, saturates or (last and (at_last or "start")))
        elif not native:
            delta = _wrap_signed(delta, box)
        if delta < 0 and magnitude[d > 0]:
            term = _shift_round(fracs[d] * -delta, bits + source, frac, rm)
            if width == 32 and max(term, -delta) >= 1 << 31:
                _overflow(1 << 31, 1, 32, "Wrap")   # as above (SAMEOUT_1 r26: such a fall, and native is silent)
            return fit(y0 - fit(term, 1, term_word, saturates), sign, box, saturates)
        term = _shift_round(fracs[d] * delta, bits + source, frac, rm)
        if delta < 0 and sign == 0:
            return fit(y0 + fit(term, 0, box, saturates), sign, box, saturates)
        return fit(y0 + fit(term, 1, term_word, saturates), sign, box, saturates)

    i0, i1 = bounds[0]
    rows = [step(table[i0, j, k], table[i1, j, k], 0) for k in bounds[2] for j in bounds[1]]
    y = step(step(rows[0], rows[1], 1), step(rows[2], rows[3], 1), 2)
    return _out(sign, width, frac, fit(y, sign, width, True))


def _wrap_signed(n, w):
    """n modulo 2^w as a signed w-bit integer: a difference of two values in a w-bit word, no overflow event."""
    n &= (1 << w) - 1
    return n - (1 << w) if n >> (w - 1) else n


LUTND_U_FALL_MSG = ("n-D Lookup Table (internal-rule linear interpolation, unsigned table type %s, x86-64 host): the "
                    "input interpolates a falling pair of values in dimension %d with a fraction above 0; recorded "
                    "designs differ from this engine's rule there: not answered")


# main an earlier version n-D kernels for the recorded tuples main answers and this rule did not: a double table (internal-rule
# or fixed-point intermediate) and a 32-bit explicit / Same-as-output intermediate on ASIC/FPGA. Reached only on the
# graph gate's main-recorded tuples (fxgraph_lib Design._lutnd_main_recorded).
def _lutnd_fractions(p, ks, cl, bqs, dims, frac):
    """Per-dimension interval, fraction (frac(exact fraction)) and the UseLastTableValue override."""
    fs = []
    for d in range(dims):
        k, uu, bq = ks[d], cl[d], bqs[d]
        fs.append(frac((uu - bq[k]) / (bq[k + 1] - bq[k])))
    kk = list(ks)
    if p.get("UseLastTableValue") == "on":
        for d in range(dims):
            if cl[d] >= bqs[d][-1]:
                kk[d], fs[d] = len(bqs[d]) - 1, frac(Fraction(0))
    return kk, fs


def _lutnd_double_linear(p, ks, cl, bqs, tq, dims):
    """n-D Linear with a double table and the internal-rule intermediate type (main an earlier version; a recording
    lut_g1235_native l3_007 / 031 / 055 / 071 / 095): every step in IEEE double -- the fraction (u - b_k) / (b_k+1 -
    b_k) of each dimension, y0 + f * (y1 - y0) with dimension 1 first -- and the result cast into the output type
    with the block's rounding and overflow (by the caller)."""
    kk, fs = _lutnd_fractions(p, ks, cl, bqs, dims, lambda f_: f_)
    fs = [0.0 if kk[d] != ks[d] else (float(cl[d]) - float(bqs[d][ks[d]])) /
          (float(bqs[d][ks[d] + 1]) - float(bqs[d][ks[d]])) for d in range(dims)]

    def rec(d, base):
        if d < 0:
            return float(tq[tuple(base)])
        b0, b1 = list(base), list(base)
        b0[d], b1[d] = kk[d], min(kk[d] + 1, len(bqs[d]) - 1)
        y0, y1 = rec(d - 1, b0), rec(d - 1, b1)
        return y0 + fs[d] * (y1 - y0)
    return Fraction(rec(dims - 1, [0] * dims))


def _lutnd_fraction_bits_wide(t, asic):
    """Fraction bits of one dimension's fraction with a 32-bit intermediate type (a recording;
    a recording R1_P2, a recording l3_021 / 045 / 069 / 022): 31 for a signed 16-bit
    input on the host, else 32 (recorded: unsigned 8 / 16-bit and signed 8-bit inputs on the host, a signed 16-bit
    input on ASIC)."""
    return 31 if (t[0] == 1 and t[1] == 16 and not asic) else 32


def _lutnd_wide_linear(p, it, its, asic, ks, cl, bqs, tq, fm, dims):
    """n-D Linear with a 32-bit intermediate type ('Same as output' with a 32-bit output, or an explicit fixdt(1,32,16))
    and a fixed-point table (main an earlier version; a recording R1_P1..P5, a recording
    lut_g1235_native l3_014 / 020 / 021 / 022 / 036 / 038 / 044 / 045 / 046 / 060 / 061 / 062 / 068 / 069 / 077 / 078,
    a recording f4_l3_036 / 044 / 068): the fraction of dimension d rounded by the block's RndMeth
    (Simplest: Floor) into _lutnd_fraction_bits_wide bits; corners at the table's own precision; dimension 1 first,
    each step qi(qi(y0) + s(f * (y1 - y0))) with s rounding onto the intermediate's grid (block rounding and overflow,
    no word limit). On the host the steps of dimensions 2, 3, ... round the slope term as a magnitude (y0 - s(f *
    |y1 - y0|) on a falling step: toward zero under Floor); dimension 1, and every dimension on ASIC, signed."""
    Fs = [_lutnd_fraction_bits_wide(t, asic) for t in its]
    fs = []
    for d in range(dims):
        k, uu, bq = ks[d], cl[d], bqs[d]
        f_ = (uu - bq[k]) / (bq[k + 1] - bq[k])
        fs.append(Fraction(_quant_fraction(f_, 0, Fs[d] + 1, Fs[d], {"rm": fm["rm"], "om": "Saturate"})) /
                  (Fraction(2) ** Fs[d]))
        if f_ < 1 and fs[-1] >= 1:
            lut_round1_event("lutnd_w", p, asic, Fs[d], d)
    kk = list(ks)
    if p.get("UseLastTableValue") == "on":
        for d in range(dims):
            if cl[d] >= bqs[d][-1]:
                kk[d], fs[d] = len(bqs[d]) - 1, Fraction(0)

    def qi(x):
        return Fraction(_quant_fraction(x, it[0], it[1], it[2], fm)) / (Fraction(2) ** it[2])

    def slope(x):
        return Fraction(_quant_fraction(x, it[0], it[1] + 64, it[2], fm)) / (Fraction(2) ** it[2])

    def rec(d, base):
        if d < 0:
            return tq[tuple(base)]
        b0, b1 = list(base), list(base)
        b0[d], b1[d] = kk[d], min(kk[d] + 1, len(bqs[d]) - 1)
        y0, y1 = rec(d - 1, b0), rec(d - 1, b1)
        if d > 0 and not asic:
            m_ = slope(fs[d] * abs(y1 - y0))
            return qi(qi(y0) + (-m_ if y1 < y0 else m_))
        return qi(qi(y0) + slope(fs[d] * (y1 - y0)))
    return rec(dims - 1, [0] * dims)


def _lutnd_double_fixed_it_linear(p, it, ks, cl, bqs, tq, fm, dims):
    """n-D Linear with a double table and a fixed-point intermediate type ('Same as output', or an explicit
    fixdt(1,32,16)) (main an earlier version; a recording R1_Q1..Q3, a recording
    lut_g1235_native l3_015 / 023 / 039 / 047 / 063 / 079 / 087): the fraction of each dimension in IEEE double
    ((u - b_k) / (b_k+1 - b_k)), the slope term f * (y1 - y0) in double (corners: the table's double values; later
    dimensions: the intermediate values), cast onto the intermediate's grid with the block's rounding and overflow but
    no word limit; each step qi(qi(y0) + slope), qi casting into the intermediate with the block's rounding and
    overflow; dimension 1 first, every step signed."""
    kk, _fs = _lutnd_fractions(p, ks, cl, bqs, dims, lambda f_: f_)
    fs = [0.0 if kk[d] != ks[d] else (float(cl[d]) - float(bqs[d][ks[d]])) /
          (float(bqs[d][ks[d] + 1]) - float(bqs[d][ks[d]])) for d in range(dims)]

    def qi(x):
        return Fraction(_quant_fraction(x, it[0], it[1], it[2], fm)) / (Fraction(2) ** it[2])

    def rec(d, base):
        if d < 0:
            return tq[tuple(base)]
        b0, b1 = list(base), list(base)
        b0[d], b1[d] = kk[d], min(kk[d] + 1, len(bqs[d]) - 1)
        y0, y1 = rec(d - 1, b0), rec(d - 1, b1)
        s_ = Fraction(fs[d] * (float(y1) - float(y0)))
        return qi(qi(y0) + Fraction(_quant_fraction(s_, it[0], it[1] + 64, it[2], fm)) / (Fraction(2) ** it[2]))
    return rec(dims - 1, [0] * dims)


def _lutnd_fixed_it(p, out_t):
    """The fixed-point intermediate type of an n-D Linear table read by _lutnd_wide_linear /
    _lutnd_double_fixed_it_linear: the output type for 'Same as output', an explicit fixdt, else None."""
    irs = str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip()
    if irs == "Inherit: Same as output":
        return tuple(out_t)
    if irs.startswith("Inherit") or irs == "double":
        return None
    try:
        return _named_type(irs)
    except (ValueError, KeyError):
        return None


def lutnd_w32_host(tt, asic):
    """3-D internal-rule linear interpolation with a signed 32-bit table on the host (public
    recordings lut_nd3_grid: 30 designs, the dimension kernel 11 equal; with this form 30): the intermediate type is
    (1, 32, Ft - 1), the fraction has 31 bits and a falling step is formed from its magnitude -- the three parts of the
    recorded 1-D signed 32-bit rule. The span is gated by engine/fxgraph_lib.py _lutnd_w32_outside."""
    return (not asic) and isinstance(tt, tuple) and tt[0] == 1 and tt[1] == 32


# True while the internal-rule linear n-D Lookup Table converts its result into the output type: the engine's
# run_diagnostics marks the overflow it counts there. Simulink warns of that overflow (one message, Wrap or Saturate as
# the block is set) in every recorded 2-D / 3-D design; overflows of the other forms' steps do not all warn.
LUT_OUTPUT_CAST = [False]
# True while a 3-D 'Same as output' table on the host makes a conversion that wraps
# without a Simulink warning
LUT_SILENT_CAST = [False]
# set while a 1-D table under the Speed internal rule rounds its fraction with UseLastTableValue on: one that
# rounds to 1 is kept below 1. Simulink reports a saturation where the fraction fills a container (8 or 16 bits: 18 of 18
# native designs, whatever the overflow setting) and nothing at other widths (92 of 92)
LUT_PRESS_CAST = [None]


def _blk_lutnd_dims(case):
    """n-D Lookup Table, dimension by dimension (
    every step of the 100 recorded designs Simulink runs). Breakpoints quantised to their (inherited) types and the
    table to the table type, nearest with ties toward +inf. Flat / Nearest pick an index per dimension and cast the
    table value into the output (block rounding and overflow, lut_flat_fm). Linear point-slope (internal-rule
    intermediate, fixed-point table): intermediate type (1, 32, Ft + min(0, 31 - Wt)) from the table type (Wt, Ft);
    the fraction of each dimension rounded by the block's RndMeth (Simplest: Floor) into Wt fraction bits; dimension
    1 interpolated first, each step qi(qi(y0) + qi(f * (y1 - y0))) in the intermediate type with the block's rounding
    and overflow; UseLastTableValue on: at or above the last breakpoint of a dimension that dimension takes the last
    index with fraction 0. Other linear forms are refused by the gate (not in this kernel's recorded span)."""
    p = case["params"]
    ins = _ins(case)
    asic = _asic(case.get("hw"))
    dims = int(str(p["NumberOfTableDimensions"]).strip())
    its_ = [tuple(x[:3]) for x in ins[:dims]]
    bqs, tq, shape, out_t, tt = lutnd_setup(p, its_)
    fm = _blk_fm(p)
    us = [Fraction(n) / (Fraction(2) ** f) for s, w, f, n in ins[:dims]]
    meth = p["InterpMethod"]
    ks, cl = [], []
    for bq, u in zip(bqs, us):
        last = len(bq) - 1
        uu = min(max(u, bq[0]), bq[last])
        k = 0
        while k < last - 1 and uu >= bq[k + 1]:
            k += 1
        ks.append(k)
        cl.append(uu)
    if meth in ("Flat", "Nearest"):
        idx = []
        for k, uu, bq in zip(ks, cl, bqs):
            if meth == "Flat":
                idx.append(k + 1 if uu >= bq[k + 1] else k)
            else:
                idx.append(k + 1 if (uu - bq[k]) >= (bq[k + 1] - uu) else k)
        y = tq[tuple(idx)]
    elif tt == "double" and str(p.get("FractionDataTypeStr", _INHERIT_RULE)) == _INHERIT_RULE and \
            str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")) == _INHERIT_RULE:
        y = _lutnd_double_linear(p, ks, cl, bqs, tq, dims)   # main's recorded double-table tuples
    elif tt == "double" and str(p.get("FractionDataTypeStr", _INHERIT_RULE)) == _INHERIT_RULE and \
            isinstance(out_t, tuple) and _lutnd_fixed_it(p, out_t) is not None:
        y = _lutnd_double_fixed_it_linear(p, _lutnd_fixed_it(p, out_t), ks, cl, bqs, tq, fm, dims)
    elif asic and isinstance(tt, tuple) and isinstance(out_t, tuple) and \
            str(p.get("FractionDataTypeStr", _INHERIT_RULE)) == _INHERIT_RULE and \
            _lutnd_fixed_it(p, out_t) is not None and _lutnd_fixed_it(p, out_t)[1] == 32:
        # ASIC/FPGA, a 32-bit explicit / 'Same as output' intermediate: main's recorded tuples (l3_045 / 046 / 060 / 077)
        y = _lutnd_wide_linear(p, _lutnd_fixed_it(p, out_t), its_, True, ks, cl, bqs, tq, fm, dims)
    else:
        if not isinstance(tt, tuple) or not str(p.get("FractionDataTypeStr", _INHERIT_RULE)).startswith("Inherit"):
            raise ValueError("n-D linear interpolation is answered with an inherited fraction type and a fixed-point "
                             "table only")
        if str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")) != _INHERIT_RULE:
            itx = str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output"))
            itd = out_t if itx == "Inherit: Same as output" else _named_type(itx)
            if asic or not isinstance(itd, tuple):
                raise ValueError("n-D linear interpolation with an explicit / 'Same as output' intermediate type is "
                                 "recorded on the x86-64 host with a fixed-point intermediate type only")
            return _lutnd_dims_linear_e(p, ins, dims, its_, bqs, tq, out_t, tt, itd, fm, ks, cl)
        # internal-rule intermediate: ASIC / FPGA one integer bit over the signed table type; the host a signed 32-bit
        # intermediate with extra fraction bits for tables narrower than 15 bits
        extra_fraction = 0 if asic else max(0, 15 - tt[1])
        it = (1, tt[1] + 1 if asic else 32, tt[2] + extra_fraction)
        # an unsigned input wider than 16 bits gives F = Wt
        F = tt[1] if asic or any(t[0] or t[1] > 16 for t in its_) else max(16, tt[1])
        w32 = lutnd_w32_host(tt, asic)
        if w32:
            # the 1-D signed 32-bit rule: intermediate (1, 32, Ft + min(0, 31 - Wt)) and a 31-bit fraction
            it, F = (1, 32, tt[2] - 1), 31
        last_value = p.get("UseLastTableValue") == "on"
        # with the last value selected separately, a full-width unsigned fraction cannot round up to one inside the
        # final interval
        limit_fraction = last_value and (asic or F in (8, 16, 32))

        def qi(x):
            return Fraction(_quant_fraction(x, it[0], it[1], it[2], fm)) / (Fraction(2) ** it[2])
        fs = []
        for d in range(dims):
            k, uu, bq = ks[d], cl[d], bqs[d]
            f_ = (uu - bq[k]) / (bq[k + 1] - bq[k])
            word = _round_quot(f_.numerator << F, f_.denominator, fm["rm"])
            if f_ < 1 and word >= (1 << F):
                lut_round1_event("lutnd", p, asic, F, d)
                if limit_fraction and lut_limit_reported(asic, dims, F, tt[1]):
                    _lut_fraction_limited()
            if limit_fraction:
                word = min(word, (1 << F) - 1)
            fs.append(Fraction(word, 1 << F))
        kk = list(ks)
        if last_value:
            for d in range(dims):
                if cl[d] >= bqs[d][-1]:
                    kk[d], fs[d] = len(bqs[d]) - 1, Fraction(0)

        # an unsigned table on the host: a falling pair interpolated with a fraction above 0 stops the run (recorded
        # counterexamples: 21 of 31 host designs differ, widths not given; every recorded difference is on such a step;
        # rising / flat pairs, fraction 0 and ASIC / FPGA are equal to this rule; 32-bit host tables are refused)
        # three inputs of one type: the signed slope term with the fraction width above holds
        # on falling pairs too
        # so with three inputs of different types: 74 unsigned narrow host tables of LUT3MIX_1 / _CHECK_1 and others
        u_fall = not asic and tt[0] == 0 and tt[1] < 16 and dims != 3

        def rec(d, base):   # dimension 1 interpolated first
            if d < 0:
                return tq[tuple(base)]
            b0, b1 = list(base), list(base)
            b0[d], b1[d] = kk[d], min(kk[d] + 1, len(bqs[d]) - 1)
            y0, y1 = rec(d - 1, b0), rec(d - 1, b1)
            if (tt[0] == 0 and tt[1] >= 16 and not asic and not (dims == 3 and 17 <= tt[1] <= 31)) or w32:
                #
                # (w32: a signed 32-bit host table forms a falling step from its magnitude, as the recorded explicit-
                # intermediate 3-D path does with a 32-bit word)
                # an unsigned table on the host (main's recordings l3_* / mincex; the graph opens fixdt(0,16,12) only;
                # on ASIC / FPGA the magnitude term is wrong on recorded steps, so it is not used there): the slope
                # term is rounded as a magnitude, y0 - R(f * |y1 - y0|) on a falling step (the 1-D unsigned-table rule)
                m_ = qi(fs[d] * abs(y1 - y0))
                return qi(qi(y0) + (-m_ if y1 < y0 else m_))
            if u_fall and fs[d] > 0 and y1 < y0:
                raise LutUnrecorded(LUTND_U_FALL_MSG % (_tstr_short(tt), d + 1))
            return qi(qi(y0) + qi(fs[d] * (y1 - y0)))
        y = rec(dims - 1, [0] * dims)
        if out_t != "double" and dims in (2, 3):
            LUT_OUTPUT_CAST[0] = True   # an overflow counted now is the result leaving the output type
            try:
                return _out(*out_t, _quant_fraction(y, *out_t, lut_flat_fm(p, tt, fm)))
            finally:
                LUT_OUTPUT_CAST[0] = False
    if out_t == "double":
        return {"cls": "double", "num": _fmt_double(float(y))}
    os_, ow, of = out_t
    return _out(os_, ow, of, _quant_fraction(y, os_, ow, of, lut_flat_fm(p, tt, fm)))


def _lut_falling_term_wrapped():
    """Called where the falling slope term of a host lookup, formed as a magnitude, leaves the signed 32-bit intermediate
    type (no-op; the engine's run_diagnostics counts it): the result is right either way (the term is subtracted modulo
    2^32), and Simulink reports a wrap, whatever the block's overflow setting."""


def _lutnd_dims_linear_e(p, ins, dims, its_, bqs, tq, out_t, tt, itd, fm, ks, cl):
    """3-D linear point-slope with an explicit / 'Same as output' intermediate type itd = (Si, Wi, Fi), x86-64, Speed,
    inherited fraction type (a native sweep of 600 3-D designs: every answered design equal):
      fraction: one precision for all dimensions, F = max(Wt + Fi - Ft, Wi); when every breakpoint type is unsigned
        and Wt + Wi <= 28, at least 32 - max(Wt, Wc, C) (Wc the intermediate container, C the inputs' container);
        at most 31 (32 with UseLastTableValue on); rounded by the block's rounding, a fraction that rounds to 1 is 1;
      dimension 1: y0 = table value cast into the intermediate type, step = the exact difference of the two table
        values; later dimensions: y0 and the step from the intermediate results;
      slope term R(f * step) with the block's rounding and overflow in a signed type of the intermediate fraction:
        one bit wider than the intermediate type when it is unsigned or equals the table type, else its word;
      falling step: from the magnitude, y0 - R(f * |step|), in dimension 1 when the table word is 32 bits, in later
        dimensions when the intermediate word is 32 bits, in every dimension when the table type is the unsigned
        8- / 16-bit intermediate type; otherwise with an unsigned intermediate type the falling slope term is cast
        into the intermediate type itself;
      each sum is cast into the intermediate type (container word 8 / 16 / 32).
    Refused: a table value outside the intermediate type whose word is not 8 / 16 / 32 bits (10 of 17 differ)."""
    itd = tuple(itd)
    if itd[1] not in (8, 16, 32):
        lo = (-(Fraction(2) ** (itd[1] - 1)) if itd[0] else Fraction(0)) / (Fraction(2) ** itd[2])
        hi = (Fraction(2) ** (itd[1] - itd[0]) - 1) / (Fraction(2) ** itd[2])
        if not all(lo <= v <= hi for v in tq.values()):
            raise ValueError("n-D linear interpolation: a table value lies outside the intermediate type %s whose "
                             "word is not 8, 16 or 32 bits (not settled by the recordings)" % (itd,))
    it = (itd[0], _container32(itd[1], (8, 16, 32)), itd[2])
    ult = p.get("UseLastTableValue") == "on"
    bts = [_lut_type(str(p.get("BreakpointsForDimension%dDataTypeStr" % d, "Inherit: Same as corresponding input")),
                     tuple(its_[d - 1])) for d in range(1, dims + 1)]
    F = max(0, tt[1] + itd[2] - tt[2], itd[1])
    if all(isinstance(bt, tuple) and bt[0] == 0 for bt in bts) and tt[1] + itd[1] <= 28:
        cw = max(t[1] for t in its_)
        C = 8 if cw <= 8 else 16 if cw <= 16 else 32
        F = max(F, 32 - max(tt[1], it[1], C))
    F = min(F, 32 if ult else 31)
    fs = []
    for d in range(dims):
        k, uu, bq = ks[d], cl[d], bqs[d]
        f_ = (uu - bq[k]) / (bq[k + 1] - bq[k]) * (Fraction(2) ** F)
        fs.append(Fraction(_round_quot(f_.numerator, f_.denominator, fm["rm"])) / (Fraction(2) ** F))
        if f_ < (1 << F) and fs[-1] >= 1:
            lut_round1_event("lutnd_e", p, False, F, d)
    kk = list(ks)
    if ult:
        for d in range(dims):
            if cl[d] >= bqs[d][-1]:
                kk[d], fs[d] = len(bqs[d]) - 1, Fraction(0)
    same = tuple(tt) == itd
    st = (1, it[1] + (1 if (it[0] == 0 or same) else 0), it[2])
    umag = tt[0] == 0 and tt[1] in (8, 16) and same
    mag1 = tt[1] == 32 or umag
    mag2 = itd[1] == 32 or umag

    # which overflow Simulink warns of, in the span the narrow signed-input form was
    # recorded in: with
    # saturation on any conversion; wrapping, only the start value of dimension 1 and only with UseLastTableValue on. A
    # 32-bit table that wraps can also warn of its falling step (one design, S00246's form): left not evaluated
    narrow = itd == tuple(out_t) and itd[1] < 16 and all(t[0] == 1 for t in its_[:dims])
    saturate = str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "on"

    def marked(convert, start=False):
        warns = narrow and (saturate or (start and ult))
        LUT_OUTPUT_CAST[0], LUT_SILENT_CAST[0] = warns, narrow and not warns and tt[1] != 32
        try:
            return convert()
        finally:
            LUT_OUTPUT_CAST[0], LUT_SILENT_CAST[0] = False, False

    def q(x, t, start=False):
        return Fraction(marked(lambda: _quant_fraction(x, t[0], t[1], t[2], fm), start)) / (Fraction(2) ** t[2])

    # recorded for 2-D and 3-D tables, 'Same as output', table type = output type of 32 bits, signed: a wrap is reported
    # exactly when a falling term leaves the type (20 designs), not for a rising term alone (6 designs)
    falling_wraps = same and it[:2] == (1, 32) and dims in (2, 3) and \
        str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip() == "Inherit: Same as output"

    def rec(d, base):   # dimension 1 interpolated first
        if d < 0:
            return tq[tuple(base)]
        b0, b1 = list(base), list(base)
        b0[d], b1[d] = kk[d], min(kk[d] + 1, len(bqs[d]) - 1)
        y0, y1 = rec(d - 1, b0), rec(d - 1, b1)
        step = y1 - y0
        if d == 0:
            y0 = q(y0, it, True)
        if step < 0 and falling_wraps and _quant_fraction(fs[d] * (-step), 1, 64, it[2], fm) >= 1 << 31:
            _lut_falling_term_wrapped()
        if step < 0 and (mag1 if d == 0 else mag2):
            return q(y0 - q(fs[d] * (-step), st), it)
        if step < 0 and it[0] == 0:
            return q(y0 + q(fs[d] * step, it), it)
        return q(y0 + q(fs[d] * step, st), it)
    y = rec(dims - 1, [0] * dims)
    os_, ow, of = out_t
    if narrow and saturate:
        return _out(os_, ow, of, marked(lambda: _quant_fraction(y, os_, ow, of, lut_flat_fm(p, tt, fm))))
    return _out(os_, ow, of, _quant_fraction(y, os_, ow, of, lut_flat_fm(p, tt, fm)))


def prelookup_fraction_type(p, xt, asic):
    """The fraction output type: an explicit fixdt, or the internal rule (the library default) -- 32 bits on the host,
    the input's word on ASIC / FPGA, unsigned and all fraction (ufix32_En31 on the host;
    ufix8_En7 / ufix16_En15 / ufix32_En31 for 8 / 16 / 32-bit inputs on ASIC)."""
    txt = str(p.get("FractionDataTypeStr", "fixdt(0,32,31)")).strip()
    if txt == _INHERIT_RULE:
        w = xt[1] if asic else 32
        if w not in (8, 16, 32):
            raise ValueError("Prelookup: the inherited fraction type for a %d-bit input is not recorded" % w)
        return (0, w, w - 1)
    return _named_type(txt)


def _prelookup_setup(p, xt, asic=False):
    bt = _lut_type(str(p.get("BreakpointDataTypeStr", "Inherit: Same as input")), tuple(xt))
    bq = [Fraction(_quant_param(b, *bt)) / (Fraction(2) ** bt[2]) for b in _vec(p["BreakpointsData"])]
    if len(bq) < 2 or any(b1 <= b0 for b0, b1 in zip(bq, bq[1:])):
        raise ValueError("Prelookup: breakpoints must be at least two and strictly increasing in their type %s" % (bt,))
    ft = prelookup_fraction_type(p, xt, asic)
    return bq, ft


def _prelookup_kf(case):
    """Prelookup, Clip (every k / f equal):
    breakpoints rounded to nearest into their type; k = the interval of the clipped input (0 .. n-2), f = (u - b_k) /
    (b_k+1 - b_k) floored into the fraction type (1 at the top end)."""
    p = case["params"]
    s, w, f, n = _ins(case)[0]
    bq, ft = _prelookup_setup(p, (s, w, f), _asic(case.get("hw")))
    u = Fraction(n) / (Fraction(2) ** f)
    last = len(bq) - 1
    uu = min(max(u, bq[0]), bq[last])
    k = 0
    while k < last - 1 and uu >= bq[k + 1]:
        k += 1
    fr = (uu - bq[k]) / (bq[k + 1] - bq[k])
    return k, (fr * (Fraction(2) ** ft[2])).__floor__(), ft


def _blk_prelookup_k(case):
    k, _fn, _ft = _prelookup_kf(case)
    return _out(0, 32, 0, k)


def _blk_prelookup_f(case):
    _k, fn, ft = _prelookup_kf(case)
    return _out(ft[0], ft[1], ft[2], fn)


def interp_pl_itype(tt, ft):
    """Intermediate type of Interpolation Using Prelookup, linear, 'Inherit via internal rule', Speed
    (56 of 60 models, every step): the table type itself when the fraction type is a
    32-bit word; otherwise 16 bits with one integer bit more than the table, 32 bits when the table word does not fit
    that (table word + 1 > 16). A 16-bit table with a 16 / 8-bit fraction is not settled (recordings s16En10 takes
    the table type, recordings tu16En8 fits neither): the engine refuses it."""
    if ft[1] == 32 or (tt[1] == 16 and ft[1] in (16, 8)):
        # (a 16-bit table with a 16 / 8-bit fraction: the table type -- recordings on ASIC, every
        # recorded design of both table / output pairs, and recordings s16En10. recordings
        # tu16En8 on the host fits neither rule, so the accept predicate opens this only for the recorded ASIC pairs)
        return tuple(tt)
    if tt[0] and tt[1] == 16:
        # recordings (ASIC / FPGA: fractions ufix16_En15 / ufix8_En7, tables sfix16_En8 / int16 -- 48 models,
        # every step on the table's grid) and recordings s16En10: a signed 16-bit table interpolates in the table
        # type (recordings ts16En8 fits it too); an unsigned 16-bit table fits neither (refused)
        return tuple(tt)
    ti = tt[1] - tt[2]
    return (1, 16, 16 - ti - 1) if tt[1] + 1 <= 16 else (1, 32, 32 - ti - 1)


def _blk_interp_pl(case):
    """Interpolation Using Prelookup, 1 / 2 dimensions, Clip: inputs k1, f1, k2, f2 ...; Flat / Nearest take the table
    value at k (+1 where f = 1, or f >= 1/2 for Nearest) and cast it to the output (floor); Linear point-slope
    interpolates dimension 1 first, every step y0 + floor(f (y1 - y0)) in interp_pl_itype with wrap, then floor into
    the output type."""
    p = case["params"]
    ins = _ins(case)
    dims = int(str(p["NumberOfTableDimensions"]).strip())
    out_t = _named_type(str(p["OutDataTypeStr"]))
    tt = _lut_type(str(p.get("TableDataTypeStr", "Inherit: Same as output")), out_t)
    if dims == 1:
        vals = _vec(p["Table"])
        table, shape = {(i,): Fraction(str(v)) for i, v in enumerate(vals)}, [len(vals)]
    else:
        table, shape = lutnd_table(p["Table"])
    tq = {k: Fraction(_quant_param(v, *tt)) / (Fraction(2) ** tt[2]) for k, v in table.items()}
    ks, fs, ft, wide = [], [], None, None
    for d in range(dims):
        ks.append(min(max(int(ins[2 * d][3]), 0), shape[d] - 2))
        fs_, fw_, ff_, fn_ = ins[2 * d + 1]
        ft = (fs_, fw_, ff_)
        wide = ft if wide is None or fw_ > wide[1] else wide   # the widest fraction decides the type
        fs.append(Fraction(fn_) / (Fraction(2) ** ff_))

    def wrap_floor(v, t):
        s, w, f = t
        n = (v * (Fraction(2) ** f)).__floor__()
        n &= (1 << w) - 1
        if s and n >= 1 << (w - 1):
            n -= 1 << w
        return Fraction(n) / (Fraction(2) ** f)
    s_, w_, f_ = out_t
    meth = p.get("InterpMethod", "Linear point-slope")
    if meth in ("Flat", "Nearest"):
        idx = [k + (1 if (f >= 1 or (meth == "Nearest" and f >= Fraction(1, 2))) else 0) for k, f in zip(ks, fs)]
        v = tq[tuple(min(i, shape[d] - 1) for d, i in enumerate(idx))]
        return _out(s_, w_, f_, int(wrap_floor(v, out_t) * (Fraction(2) ** f_)))
    it = interp_pl_itype(tt, wide)
    host_asic = _asic(case.get("hw"))

    def rec(d, base):
        if d < 0:
            return tq[tuple(base)]
        b0, b1 = list(base), list(base)
        b0[d], b1[d] = ks[d], min(ks[d] + 1, shape[d] - 1)
        y0, y1 = wrap_floor(rec(d - 1, b0), it), wrap_floor(rec(d - 1, b1), it)
        if not it[0] and y1 < y0 and wide[1] < 32 and not host_asic:
            # recordings (host, an unsigned 16-bit table, a 16 / 8-bit fraction): on a falling
            # segment Simulink takes y0 - floor(f (y0 - y1)), 1 LSB above y0 + floor(f (y1 - y0)). With a 32-bit
            # fraction and on ASIC the recordings take the latter
            return wrap_floor(y0 - wrap_floor(fs[d] * (y0 - y1), it), it)
        return wrap_floor(y0 + wrap_floor(fs[d] * (y1 - y0), it), it)
    y = wrap_floor(rec(dims - 1, [0] * dims), out_t)
    return _out(s_, w_, f_, int(y * (Fraction(2) ** f_)))


_BLOCKS = {
    "blk_prelookup_k": _blk_prelookup_k,
    "blk_prelookup_f": _blk_prelookup_f,
    "blk_interp_pl": _blk_interp_pl,
    "blk_lutnd": _blk_lutnd,
    "blk_minmax": _blk_minmax,
    "blk_product2": _blk_product2,
    "blk_saturation": _blk_saturation,
    "blk_relop": _blk_relop,
    "blk_abs": _blk_abs,
    "blk_uminus": _blk_uminus,
    "blk_gain": _blk_gain,
    "blk_dtc": _blk_dtc,
    "blk_sum2": lambda c: _blk_sum(c, 2),
    "blk_sum3": lambda c: _blk_sum(c, 3),
    "blk_sum4": lambda c: _blk_sum(c, 4),
    "blk_constant": _blk_constant,
    "blk_minmaxw": _blk_minmax,                                  # targeted wide-type recordings
    "blk_sumacc": lambda c: _blk_sum(c, len(c["ins"])),
    "blk_sumacc_t6": lambda c: _blk_sum(c, len(c["ins"])),
    "blk_minmaxw_t6": lambda c: _blk_minmax(c),
    "blk_delay": _blk_delay,
    "blk_shift": _blk_shift,
    "blk_logic": _blk_logic,
    "blk_cmpconst": _blk_cmpconst,
    "blk_switch": _blk_switch,
    "blk_sqrt": _blk_sqrt,
    "blk_cmpzero": _blk_cmpzero,
    "blk_deadzone": _blk_deadzone,
    "blk_wraptozero": _blk_wraptozero,
    "blk_ratelimit": _blk_ratelimit,
    "blk_trig": _blk_trig,
    "blk_delayport": _blk_delayport,
    "blk_dtistate": _blk_dtistate,
    "blk_dtistategain": _blk_dtistategain,
    "blk_mpswitch": _blk_mpswitch,
    "blk_productn": _blk_productn,
    "blk_bool2arith": _blk_bool2arith,
    "blk_booldiv": _blk_booldiv,
    "blk_lut1d": _blk_lut1d,
    "blk_lut_lps": _blk_lut1d,
    "blk_lut_inh": _blk_lut1d,
    "blk_lut2d": _blk_lut2d,
    "blk_lut2d_inh": _blk_lut2d,
    "blk_sat_x": _blk_sat_x,
    "blk_abs_x": _blk_abs_x,
    "blk_dfir": _blk_dfir,
    "blk_dfir2": _blk_dfir2,
    "blk_counter": _blk_counter,
    "blk_detect": _blk_detect,
    "blk_signround": _blk_signround,
    "blk_bitwise": _blk_bitwise,
    "blk_extract": _blk_extract,
    "blk_dtprop": _blk_dtprop,
    "blk_dti": _blk_dti,
}


def eval_case(case):
    op = case["op"]
    if op in _BLOCKS:
        return _BLOCKS[op](case)
    fm = case["fm"]
    if op == "sum":
        return _vsum(case)
    if op == "dot":
        return _dot(case)
    if op == "divide":
        return _divide(case)
    if op == "cmp":
        return _cmp(case)
    if op == "bitshift":
        return _bitshift(case)
    if op == "abs":
        return _abs(case)
    if op == "quantize":
        t = case["t"]
        if t["s"] and t["wl"] == 1:
            return {"err": ERR_MINWL}
        x = _x_to_fraction(case["x"])
        scaled = x * (Fraction(2) ** t["fl"])
        # exact rounding on a rational: scale by 2**k to get an integer, then round
        num, den = scaled.numerator, scaled.denominator
        sh = den.bit_length() - 1  # den is a power of two
        n = _round_div(num, sh, fm["rm"]) if sh > 0 else num
        n = _overflow(n, t["s"], t["wl"], fm["om"])
        return _out(t["s"], t["wl"], t["fl"], n)
    if op == "cast":
        t = case["t"]
        if t["s"] and t["wl"] == 1:
            return {"err": ERR_MINWL}
        sa, wa, fa, na = _decode(case["a"])
        return _out(t["s"], t["wl"], t["fl"], _cast(na, fa, t["s"], t["wl"], t["fl"], fm))
    if op == "add":
        return _add_sub(case, False)
    if op == "sub":
        return _add_sub(case, True)
    if op == "mul":
        return _mul(case)
    if op == "neg":
        sa, wa, fa, na = _decode(case["a"])
        return _out(sa, wa, fa, _cast(-na, fa, sa, wa, fa, fm))
    raise ValueError(op)


def _tname(t):
    return "%sfix%d_En%d" % ("s" if t[0] else "u", t[1], t[2])
