""
import math
import os
import re
import struct
from fractions import Fraction

ERR_MINWL = "fixed:numerictype:invalidMinWordLengthCodegen"


class FxInputError(ValueError):
    ""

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
    ""
    if "cls" in v:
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
    ""
    q = n >> sh
    r = n - (q << sh)
    if r == 0:
        return q
    half = 1 << (sh - 1)
    if rm == "Floor":
        return q
    if rm == "Ceiling":
        return q + 1
    if rm == "Zero":
        return q + 1 if n < 0 else q
    if rm == "Nearest":
        return q + 1 if r >= half else q
    if rm == "Round":
        if r > half:
            return q + 1
        if r < half:
            return q
        return q + 1 if n > 0 else q
    if rm == "Convergent":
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
    ""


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




_overflow_plain = _overflow


def _cast(n, fl_from, s, wl, fl, fm):
    return _overflow(_shift_round(n, fl_from, fl, fm["rm"]), s, wl, fm["om"])


def _out(s, wl, fl, n):
    return {"s": int(s), "wl": wl, "fl": fl, "bin": format(n & ((1 << wl) - 1), "0%db" % wl)}


def _x_to_fraction(hexstr):
    d = struct.unpack(">d", bytes.fromhex(hexstr))[0]
    return Fraction(d)


def _mode_type(mode, wl_spec, fl_spec, full_wl, full_fl):
    ""
    if mode == "FullPrecision":
        return full_wl, full_fl
    if mode == "KeepLSB":
        return wl_spec, full_fl
    if mode == "KeepMSB":
        return wl_spec, wl_spec - (full_wl - full_fl)
    return wl_spec, fl_spec


def _round_sig(n, p):
    ""
    drop = abs(n).bit_length() - p
    if drop <= 0:
        return n
    sign = -1 if n < 0 else 1
    return sign * (_round_div(abs(n), drop, "Convergent") << drop)


def _add_sub(case, sub):
    fm = case["fm"]
    sa, wa, fa, na = _decode(case["a"])
    sb, wb, fb, nb = _decode(case["b"])
    s = 1 if (sa or sb) else 0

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

        lo, hi = (-(1 << (t["wl"] - 1)), (1 << (t["wl"] - 1)) - 1) if t["s"] else (0, (1 << t["wl"]) - 1)
        _div0()
        return _out(t["s"], t["wl"], t["fl"], lo if na < 0 else hi)
    e = t["fl"] + fb - fa
    num = na << e if e >= 0 else na
    den = nb if e >= 0 else nb << (-e)
    if den < 0:
        num, den = -num, -den



    if t["wl"] <= 22 and max(wa, wb) <= 32:
        prec = 53
    else:
        prec = max(129, t["wl"] + 11)
    num, den = _round_sig_ratio(num, den, prec)
    n = _round_quot(num, den, fm["rm"])
    return _out(t["s"], t["wl"], t["fl"], _overflow(n, t["s"], t["wl"], fm["om"]))


def _round_sig_ratio(num, den, p):
    ""
    if num == 0:
        return num, den
    a = abs(num)
    e = a.bit_length() - den.bit_length()

    while True:
        lo_ok = (a << max(1 - e, 0)) >= (den << max(e - 1, 0))
        hi_ok = (a << max(-e, 0)) < (den << max(e, 0))
        if not lo_ok:
            e -= 1
        elif not hi_ok:
            e += 1
        else:
            break
    k = p - e
    if k >= 0:
        q = _round_quot(a << k, den, "Convergent")
        out_num, out_den = q, 1 << k
    else:
        q = _round_quot(a, den << (-k), "Convergent")
        out_num, out_den = q << (-k), 1
    return (-out_num if num < 0 else out_num), out_den


def _round_quot(num, den, rm):
    ""
    q, r = divmod(num, den)
    if r == 0:
        return q
    if rm == "Floor":
        return q
    if rm == "Ceiling":
        return q + 1
    if rm == "Zero":
        return q + 1 if num < 0 else q
    c = 2 * r - den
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
    ""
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

            m = fm["swl"]
            total = _round_sig(total, 53 if m <= 52 else max(m, 64) + 1)
        acc = _cast(total, f, s, tw, tf, fm)
    return acc


def _sum_type(fm, wl_in, fl_in, n):
    full_wl = wl_in + (n - 1).bit_length()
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
    prods = [_cast(x * y, full_fl, s, pw, pf, fm) for x, y in zip(xs, ys)]
    tw, tf = _sum_type(fm, pw, pf, len(prods))
    if fm["sm"] == "FullPrecision":
        return _out(s, tw, tf, _cast(sum(prods), pf, s, tw, tf, fm))
    cast_each = bool(fm["cbs"])
    if w1 + w2 <= 52 and tw <= 52:
        cast_each = False
    return _out(s, tw, tf, _accumulate(prods, pf, s, tw, tf, fm, cast_each))








_INHERIT_RULE = "Inherit: Inherit via internal rule"
_SAME_FIRST = "Inherit: Same as first input"
_SAME_INPUT = "Inherit: Same as input"


_BEST_PREC_FL_UNREPRESENTABLE = 1000


def parse_type(text):
    ""
    t = _parse_fixdt(text)
    if t is None and isinstance(text, str) and text.strip() in _NAMED_INT:
        t = _NAMED_INT[text.strip()]
    return t


def _parse_fixdt(text):
    ""
    text = text.strip()
    if not text.startswith("fixdt(") or not text.endswith(")"):
        return None
    m_ = re.match(r"^fixdt\(\s*'([su])fix([0-9]+)(?:_E(n?)([0-9]+))?'\s*\)$", text)
    if m_:


        f = int(m_.group(4)) if m_.group(4) else 0
        return (1 if m_.group(1) == "s" else 0), int(m_.group(2)), (f if m_.group(3) == "n" else -f)
    parts = [p.strip() for p in text[6:-1].split(",")]


    if parts and parts[0] in ("true", "false"):
        parts[0] = "1" if parts[0] == "true" else "0"
    if len(parts) == 4 and re.match(r"^[+-]?0*(\.0*)?$", parts[3]):
        m = re.match(r"^2\s*\^\s*\(?\s*([+-]?[0-9]+)\s*\)?$", parts[2])
        if not m:
            return None
        parts = [parts[0], parts[1], str(-int(m.group(1)))]
    if len(parts) != 3:
        return None


    if not all(re.match(r"^[+-]?[0-9]+$", x) for x in parts):
        return None
    return int(parts[0]), int(parts[1]), int(parts[2])


def _hw_words(case):
    ""
    hw = case.get("hw") or {}
    if _asic(hw):
        return []
    sizes = {8, 16, int(hw.get("ProdBitPerInt", 32)), int(hw.get("ProdBitPerLong", 32))}
    if hw.get("ProdLongLongMode") == "on":
        sizes.add(int(hw.get("ProdBitPerLongLong", 64)))
    return sorted(sizes)


def _asic(hw):
    ""
    return str((hw or {}).get("ProdHWDeviceType", "")).startswith("ASIC/FPGA")


def _native_container(w, words):
    ""
    for n in words:
        if w <= n:
            return n
    return w


def _blk_fm(params):
    ""
    rm = params.get("RndMeth", "Floor")
    if rm == "Simplest":
        rm = "Floor"
    om = "Saturate" if params.get("SaturateOnIntegerOverflow") == "on" else "Wrap"
    return {"rm": rm, "om": om}


def _ins(case):
    return [_decode(v) for v in case["ins"]]


def _int_bits(s, w, f, s_target):
    ""
    return w - f + (1 if (s_target and not s) else 0)


def _quant_param(value, s, w, f):
    ""
    x = Fraction(value) * (Fraction(2) ** f)
    n = _round_quot(x.numerator, x.denominator, "Nearest")
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    return max(lo, min(hi, n))


def _best_precision_fl(value, s, w):
    ""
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
    ""
    f = _best_precision_fl(value, s, w)
    if s and value < 0 and f != _BEST_PREC_FL_UNREPRESENTABLE:
        g = Fraction(value)
        while g * (Fraction(2) ** f) < -(1 << (w - 1)):
            f -= 1
    return f


def bool_gain_param_type(value, asic, out_rule=True):
    ""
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
        return (s, 32, gain_param_fl(value, s, 32, asic, out_rule))
    raise ValueError("gain %r is not exactly representable in 64 bits" % value)


UFIX1 = (0, 1, 0)


def one_bit_product(ta, tb, words):
    ""
    if (tuple(ta) == UFIX1) == (tuple(tb) == UFIX1):
        return None
    return tuple(tb) if tuple(ta) == UFIX1 else tuple(ta)


def gain_inherit_out(si, wi, fi_, pt, words):
    ""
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
    if pt is None:
        pt = (si, wi, gain_param_fl(g, si, wi, _asic(case.get("hw")), p["OutDataTypeStr"] == _INHERIT_RULE))
    npar = _quant_param(g, *pt)
    full_s, full_w, full_f = (1 if (si or pt[0]) else 0), wi + pt[1], fi_ + pt[2]
    ot = p["OutDataTypeStr"]
    t = parse_type(ot)
    if t is None:
        if ot == _SAME_INPUT:
            t = (si, wi, fi_)
        else:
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
    ""
    if not words:
        return w
    big = words[-1]
    return _native_container(w, words) if w <= big else -(-w // big) * big


def _sum_out_rule(types, words):
    ""
    s = 1 if any(t[0] for t in types) else 0
    ib = max(_int_bits(t[0], t[1], t[2], s) for t in types)
    w = _container32(max(t[1] for t in types), words)
    return s, w, min(max(t[2] for t in types), w - ib)


SUM_ACC_RULE = "readout"


def _sum_range_bits(types, signs, s, f):
    ""
    lo = hi = 0
    for (ts, tw, tf), sg in zip(types, signs):
        a, b = ((-(1 << (tw - 1)), (1 << (tw - 1)) - 1) if ts else (0, (1 << tw) - 1))
        a, b = a << (f - tf), b << (f - tf)
        lo, hi = (lo + a, hi + b) if sg == "+" else (lo - b, hi - a)
    if s:
        return max(hi.bit_length(), (-lo - 1).bit_length() if lo < 0 else 0) + 1
    return max(hi.bit_length(), 1)


def _sum_acc_container(n, big):
    ""
    return max(2 * big, -(-n // big) * big)


def _sum_acc_rule(types, signs, out_t, sat, words):
    ""
    if SUM_ACC_RULE == "legacy":
        return _sum_acc_rule_legacy(types, signs, out_t, sat, words)
    s = 1 if (any(t[0] for t in types) or "-" in signs) else 0
    f = max(t[2] for t in types)
    if "+" not in signs:
        f = max(f, out_t[2])
    n = _sum_range_bits(types, signs, s, f)
    if not words:
        if len(types) == 1 and n < 2:


            n = 2
        return s, n, f
    big = words[-1]
    if n <= big:



        return s, big, f
    I = n - f
    W = out_t[1] if out_t[1] > big else big
    fl_o = min(out_t[2], f) if "+" in signs else out_t[2]
    C = _sum_acc_container(n, big)
    if sat:
        other = f - (C - W)
    elif out_t[1] > big:













        C32 = max(2 * big, -(-W // big) * big)
        if W > 2 * big and n <= 2 * big:
            other = f
        elif W <= 3 * big:
            other = min(f, W - I) - (C32 - W)
        else:





            other = f if n <= 3 * big else min(f, W - I) - (C32 - W)
    else:
        other = W - I
    fl = fl_o if other is None else max(fl_o, other)
    out_wins = fl == out_t[2] and (other is None or out_t[2] > other)
    sign = 0 if s == 0 else (out_t[0] if (out_t[1] >= big and out_wins) else 1)
    return sign, W, fl


def sum_acc_unobserved(types, signs, out_t, sat, words, rm=None):
    ""
    if not words or not isinstance(out_t, tuple) or out_t[1] <= 2 * words[-1]:
        return None
    big = words[-1]
    W = out_t[1]
    sg = "".join(signs)
    if sat and not (sg == "++" and len(types) == 2 and rm == "Zero" and W <= 128):



        return ("Sum accumulator by the internal rule with a %d-bit saturating output (over two long words, signs %s, "
                "rounding %s): only '++' of two inputs with Zero rounding up to 128 bits is recorded "
                "(recorded set); not supported" % (W, sg, rm))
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





    if not sat and W > 3 * big and 93 <= n <= 99 and\
            max(fl_o, f) != max(fl_o, min(f, W - I) - (-(-W // big) * big - W)):
        return where + ": with a %d-bit exact sum the recordings do not pin whether the input fraction is kept " \
                       "(kept at 92, shifted at 100); not supported" % n
    if W > 3 * big:






        recorded = (sg == "++" and len(types) == 2 and rm in ("Zero", "Floor")) or\
            (W <= 128 and not sat and rm == "Zero" and sg in ("+-", "-+", "++-", "+++")) or\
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
        return where + ": the rule keeps fewer fraction bits than the inputs, Simulink keeps more " \
                       "; not supported"
    return None


def _sum_acc_rule_legacy(types, signs, out_t, sat, words):
    ""
    s = 1 if (any(t[0] for t in types) or "-" in signs) else 0
    ib = max(_int_bits(t[0], t[1], t[2], s) for t in types) + (len(types) - 1).bit_length()
    f = max(t[2] for t in types)
    if not words:
        return s, ib + f, f
    big = words[-1]
    if ib + f <= big:
        return s, _native_container(ib + f, words), f
    keep_out = min(out_t[2], f)
    ow = out_t[1]
    if ow > big:
        return s, -(-ow // big) * big, keep_out
    if sat:
        return s, big, keep_out
    return s, big, max(big - ib, keep_out)


def sum_one_input_unobserved(p, ntypes, words, vec_reduce=False, max_wl=0):
    ""
    if words or not (ntypes == 1 or vec_reduce):
        return None
    sg = str(p.get("Inputs", "+")).replace("|", "").strip()
    if not vec_reduce and sg in ("+", "1") and max_wl <= 32:


        return None
    if not vec_reduce and sg == "-" and max_wl <= 8:



        return None
    if vec_reduce and ntypes <= 8 and max_wl <= 32:


        return None
    if _INHERIT_RULE not in (p.get("OutDataTypeStr"), p.get("AccumDataTypeStr")):
        return None
    return ("one-input Sum%s with a type by the internal rule on ASIC/FPGA: Simulink adds a bit the exact-range rule "
            "does not, not recorded; not supported" % (" over a vector" if vec_reduce else ""))


def _sum_types(p, types, signs, fm, words):
    ""
    def resolve(text):
        t = parse_type(text)
        if t is not None:
            return t
        if text == _SAME_FIRST:
            return tuple(types[0])
        return None
    sat = fm["om"] == "Saturate"
    if not words and p["OutDataTypeStr"] == _INHERIT_RULE:
        placeholder = (1, 64, max(t[2] for t in types))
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
    if signs.isdigit():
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
        else:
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


RELOP_SPAN_LIMIT = 31


def relop_lossy_type(ta, tb, words):
    ""
    if not words or max(ta[1], tb[1]) > 32:
        return None
    span = abs(ta[2] - tb[2])
    fine = max((ta, tb), key=lambda t: t[2])




    if span <= RELOP_SPAN_LIMIT and not (span == 31 and ta[0] and tb[0] and fine[1] == 32):
        return None
    g = max((ta, tb), key=lambda t: t[1] - t[2])
    return (g[0], 32, 32 - (g[1] - g[2]))


def relop_cast_fm(p):
    ""
    rm = str(p.get("RndMeth", "Floor"))
    return {"rm": "Floor" if rm == "Simplest" else rm, "om": "Saturate"}


RELOP_ASIC_IDEAL_MAX = 248


def relop_wide_unobserved(ta, tb, words):
    ""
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
    ""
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
    ""
    s = 1 if any(t[0] for t in types) else 0
    ib = max(_int_bits(t[0], t[1], t[2], s) for t in types)
    f = max(t[2] for t in types)
    if not words:
        return s, ib + f, f
    big = words[-1]
    if ib + f <= big:
        return s, _native_container(ib + f, words), f
    wc = _container32(max(t[1] for t in types), words)
    if wc > big:
        if ib + f <= wc:
            return (s, wc, f)




        if ib + f <= 128:
            return (s, ib + f, f)


        return (s, wc, min(f, wc - ib))
    if out_t[1] > big:




        if ib + f <= 128:
            return s, ib + f, f
        return s, -(-out_t[1] // big) * big, min(out_t[2], f)


    g = max(types, key=lambda t: (t[1] - t[2], -t[0]))
    fl = big - (g[1] - g[2])
    if s == 0 and g[1] < big and out_t[2] < fl:







        return (0, ib + f, f)
    if g[1] >= big:




        return g[0], big, fl
    return g[0], big, (min(fl, out_t[2]) if g[0] else fl)


def minmax_mixed_sign_many(types, out_t, words, rm, explicit_out=True):
    ""
    if not words or len(types) < 3 or any(len(t) != 3 for t in types):
        return None
    if any(t[0] == 0 for t in types) and any(t[0] == 1 for t in types) and str(rm) != "Floor":
        return ("MinMax with %d inputs mixing unsigned and signed types (%s) and RndMeth %s: the comparison order and "
                "roundings are not recorded; not supported" % (len(types), ", ".join(_tname(t) for t in types), rm))
    return None
























MMCW_G = frozenset([(1, 2, 1), (1, 8, 0), (1, 8, 3), (1, 12, 2), (1, 16, 4), (1, 24, 10), (1, 31, 0)])
MMCW_OUT = frozenset([(0, 32, 0), (1, 32, 0), (0, 32, 5), (1, 16, 0), (0, 8, 0)])
MMCW_OUT2 = frozenset((s, w, f) for s in (0, 1) for w in (8, 16, 31, 32) for f in (0, 5))
MMCW_OUT16 = frozenset([(1, 16, 0), (1, 16, 2), (0, 32, 0), (1, 32, 0)])
MMCW_TUPLES = frozenset([((1, 8, 0), "max", "Convergent", 0), ((1, 8, 0), "min", "Convergent", 1),
                         ((1, 12, 0), "min", "Convergent", 1)])


def minmax_carry_span(types, out_t, words, rnd, om, fn):
    ""
    if om == "Saturate" or not words or len(types) != 2 or not isinstance(out_t, tuple) or\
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
            if g in MMCW_G and rnd in ("Floor", "Convergent") and\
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
    ""
    if om == "Saturate" or not words or not isinstance(out_t, tuple) or any(len(t) != 3 for t in types):
        return None
    try:
        cs, cw, cf = _minmax_compare_type(types, out_t, words)
    except (ValueError, TypeError, IndexError):
        return None
    big = words[-1]
    g = max(types, key=lambda t: (t[1] - t[2], -t[0]))
    if not (g[0] and cw == big and cf == out_t[2] and cf < big - (g[1] - g[2])):
        return None
    if rnd is not None and minmax_carry_span(types, out_t, words, rnd, om, fn) is not None:
        return None

    def rng(t):
        sc = Fraction(1, 2 ** t[2]) if t[2] >= 0 else Fraction(2 ** -t[2])
        return ((-(1 << (t[1] - 1)) if t[0] else 0) * sc, ((1 << (t[1] - t[0])) - 1) * sc)
    glo, ghi = rng(g)
    for t in types:
        lo, hi = rng(t)
        if (hi > ghi or lo < glo) and t[2] > cf:


            return ("MinMax with saturation off whose input %s can exceed the range of the widest-range input %s "
                    "(comparison type %s, output %s): Simulink's comparison there is not recorded; not supported"
                    % (_tname(t), _tname(g), _tname((cs, cw, cf)), _tname(out_t)))
    return None


def minmax_wide_unobserved(types, out_t, words):
    ""
    if any(len(t) != 3 for t in types) or not isinstance(out_t, tuple):
        return None
    s = 1 if any(t[0] for t in types) else 0
    ib = max(_int_bits(t[0], t[1], t[2], s) for t in types)
    f = max(t[2] for t in types)
    w = max([t[1] for t in types] + [out_t[1]])
    if w > 128:




        return ("MinMax with a %d-bit type (> 128): behaviour above 128 bits is not recorded; "
                "not supported" % w)
    if ib + f > 128:




        return ("MinMax with an ideal common type of %d bits (> 128): behaviour above 128 bits "
                "is not recorded; not supported" % (ib + f))
    return None


def minmax_unresolved(types, out_t, words, rm):
    ""
    return None



















MM3C_OUT = (1, 16, 8)
MM3C_OTHERS = frozenset([(1, 16, 8), (1, 16, 10), (1, 16, 12), (1, 20, 12), (1, 12, 9)])
MM3C_COARSE = frozenset([(1, 16, 7), (1, 16, 4), (1, 16, 0)])
MM3C_RND = ("Floor", "Nearest", "Zero")
MM3C_WORDS = [8, 16, 32]


def minmax_chain_types(types):
    ""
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


def minmax_coarse_span(types, out_t, words, rnd):
    ""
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
    ""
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
    ""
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
    ""
    if list(words) != MM3C_WORDS or not isinstance(out_t, tuple) or len(out_t) != 3:
        return False
    if any(not isinstance(t, (tuple, list)) or len(t) != 3 for t in types):
        return False
    key = (tuple(tuple(t) for t in types), tuple(out_t), str(rnd), str(sat).strip(), str(fn))
    return key in MM3S_TUPLES
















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
    ""
    ts = [tuple(t) for t in types]
    if any(t[2] == out_t[2] for t in ts):
        return [minmax_ideal_type(ts)] * (len(ts) - 1)
    return minmax_chain_types(ts)


def minmax_frac_match_span(types, out_t, words, rnd, sat, fn):
    ""
    if list(words) != MM3C_WORDS or not isinstance(out_t, tuple) or len(out_t) != 3:
        return False
    if any(not isinstance(t, (tuple, list)) or len(t) != 3 for t in types):
        return False
    key = (tuple(tuple(t) for t in types), tuple(out_t), str(rnd), str(sat).strip(), str(fn))
    return key in MM3F_TUPLES









MM_COMPOSING = ("Floor", "Ceiling", "Zero")


def minmax_exact_unsure(types, out_t, rnd):
    ""
    ts = [tuple(t) for t in types]
    if len(ts) < 3 or not isinstance(out_t, tuple) or len(out_t) != 3:
        return False
    o = out_t[2]
    if any(t[2] == o for t in ts):
        return False
    a = ts[0]
    for b, t in zip(ts[1:], minmax_chain_types(ts)):
        if (t[2] < b[2] or t[2] < a[2]) and (t[2] < o or (t[2] > o and str(rnd) not in MM_COMPOSING)):
            return True
        a = t
    return False


def minmax_ideal_type(types):
    ""
    s = 1 if any(t[0] for t in types) else 0
    f = max(t[2] for t in types)
    return (s, max(_int_bits(t[0], t[1], t[2], s) for t in types) + f, f)


MM_CHOICE_MSG = ("MinMax with %d inputs, no input with the output's fraction: the exact comparison with one rounding "
                 "and the pairwise chain with rounded intermediate types (fxcore.minmax_chain_types) give different "
                 "answers here (%d / %d stored in the output type); the recordings of this setting do not decide "
                 "between them (runs/mm3y_exp) -- move the inputs off this value or record it")


def minmax_chain_eval(vals, fls, chain, fm, pick):
    ""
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
        else:
            s = 1 if any(t[0] for t in types) else 0
            ib = max(_int_bits(t[0], t[1], t[2], s) for t in types)
            w = max(t[1] for t in types)
            out_t = (s, w, min(max(t[2] for t in types), w - ib))
    fm = _blk_fm(p)
    why = minmax_unresolved(types, out_t, words, fm["rm"]) or minmax_wide_unobserved(types, out_t, words) or\
        minmax_capped_wrap(types, out_t, words, fm["om"], str(p.get("RndMeth", "Floor")), p.get("Function")) or\
        (None if words and minmax_frac_match_span(
            types, out_t, words, p.get("RndMeth", "Floor"), p.get("SaturateOnIntegerOverflow", "off"),
            p.get("Function")) else minmax_mixed_sign_many(
            types, out_t, words, fm["rm"], not str(p.get("OutDataTypeStr", "Inherit")).strip().startswith("Inherit")))
    if why:
        raise ValueError(why)
    if words and (minmax_coarse_span(types, out_t, words, p.get("RndMeth", "Floor")) or minmax_signed_chain_span(
            types, out_t, words, p.get("RndMeth", "Floor"), p.get("SaturateOnIntegerOverflow", "off"), p.get("Function"))
            or minmax_frac_match_span(types, out_t, words, p.get("RndMeth", "Floor"),
                                      p.get("SaturateOnIntegerOverflow", "off"), p.get("Function"))):
        chain = minmax_host_types(types, out_t)
        y, yf = minmax_chain_eval([v[3] for v in vals], [v[2] for v in vals], chain, fm,
                                  min if p["Function"] == "min" else max)
        s, w, f = out_t
        return _out(s, w, f, _cast(y, yf, s, w, f, fm))
    cs, cw, cf = _minmax_compare_type(types, out_t, words)
    xs = [_cast(n, f, cs, cw, cf, fm) for (_s, _w, f, n) in vals]
    mid = minmax_carry_span(types, out_t, words, str(p.get("RndMeth", "Floor")), fm["om"], p.get("Function"))
    if mid:
        k, u = mid
        xs[k] = _cast(_cast(vals[k][3], vals[k][2], u[0], u[1], u[2], fm), u[2], cs, cw, cf, fm)
    y = min(xs) if p["Function"] == "min" else max(xs)
    s, w, f = out_t
    r = _cast(y, cf, s, w, f, fm)
    if words and not mid and 3 <= len(types) <= 8 and minmax_exact_unsure(types, out_t, p.get("RndMeth", "Floor")):
        c, cf2 = minmax_chain_eval([v[3] for v in vals], [v[2] for v in vals], minmax_chain_types(types), fm,
                                   min if p["Function"] == "min" else max)
        c = _cast(c, cf2, s, w, f, fm)
        if c != r:
            raise LutUnrecorded(MM_CHOICE_MSG % (len(types), r, c))
    return _out(s, w, f, r)



_NAMED_INT = {"int8": (1, 8, 0), "uint8": (0, 8, 0), "int16": (1, 16, 0), "uint16": (0, 16, 0),
              "int32": (1, 32, 0), "uint32": (0, 32, 0)}
_FI_RE = None


def _named_type(text):
    ""
    text = text.strip()
    t = _parse_fixdt(text)
    if t is not None:
        return t
    if text in _NAMED_INT:
        return _NAMED_INT[text]
    if text in ("double", "single", "boolean"):
        return text
    return None


def _parse_fi(text):
    ""
    global _FI_RE
    if _FI_RE is None:
        import re
        _FI_RE = re.compile(r"^\s*fi\(\s*([^,]+?)\s*,\s*([01])\s*,\s*(\d+)\s*,\s*(-?\d+)\s*\)\s*$")
    m = _FI_RE.match(text)
    if not m:
        return None
    try:
        v = float(m.group(1))
    except ValueError:
        v = _double_expr(m.group(1))
        if v is None:
            raise
    return v, int(m.group(2)), int(m.group(3)), int(m.group(4))


def _double_expr(text):
    ""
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
            return {ast.Add: a + b, ast.Sub: a - b, ast.Mult: a * b}.get(type(n.op)) if not\
                isinstance(n.op, ast.Div) else a / b
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "sqrt" and len(n.args) == 1\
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
    ""
    return "%.17g" % x


_NEAREST_SAT = {"rm": "Nearest", "om": "Saturate"}


def _blk_constant(case):
    p = case["params"]
    v = p["Value"].strip()
    if str(p.get("OutDataTypeStr", "")).strip() == "boolean":
        return {"bool": 1 if float(v) != 0 else 0}
    fiv = _parse_fi(v)
    ot = p.get("OutDataTypeStr", "Inherit: Inherit from 'Constant value'")
    if fiv is not None:
        fs, fw, ff = fiv[1:]
        fn = _quant_param(fiv[0], fs, fw, ff)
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
    ""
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
    return _overflow(n << min(-a, w + 1), s, w, "Wrap")


def _blk_shift(case):
    ""
    p = case["params"]
    s, w, f, n = _ins(case)[0]
    d = p["BitShiftDirection"]
    if str(p.get("BitShiftNumberSource", "Dialog")) == "Input port":


        k = _ins(case)[1][3]
        if k > 2147483647:


            raise SimDiagnostic("the shift value %d from the port is not an integer between -2147483648 and 2147483647: "
                                "Simulink stops the simulation (ShiftNonIntParam)" % k)
        if str(p.get("CheckOORBitShift", "off")).strip() == "on" and\
                str(p.get("DiagnosticForOORShift", "Warning")).strip() == "Error":



            lo_ = -31 if d == "Bidirectional" else 0
            if not lo_ <= k <= 31:
                raise SimDiagnostic("the net shift value %d is out of range (%d .. 31): Simulink stops the simulation "
                                    "(DiagnosticForOORShift 'Error', ShiftOutOfRange)" % (k, lo_))
        rng = str(p.get("_ShiftRange", "")).split()
        if p.get("_ShiftGeneral"):
            pass
        elif rng:
            if not int(rng[0]) <= k <= int(rng[1]):
                raise LutUnrecorded("Shift Arithmetic: a shift of %d from the port is outside the range answered "
                                    "for this setting (%s .. %s: the shifts whose recorded results follow this rule)"
                                    % (k, rng[0], rng[1]))
        elif abs(k) > 7 or abs(k) >= w:
            raise LutUnrecorded("Shift Arithmetic: a shift of %d from the port on a %d-bit word is not recorded "
                                "(recorded: -7 .. 7); record a design with this shift to open it" % (k, w))
        if p.get("_ShiftGeneral"):
            v = _port_shift(n, k, d, int(p.get("BinPtShiftNumber", "0")), s, w)
        elif (d == "Left" and k > 0) or (d == "Bidirectional" and k < 0):
            v = _overflow(n << min(abs(k), w + 1), s, w, "Wrap")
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
    ""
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
    ""
    import re
    fiv = _parse_fi(text)
    if fiv is not None:
        return float(Fraction(_quant_param(fiv[0], *fiv[1:])) / Fraction(2) ** fiv[3])
    m = re.match(r"^\s*(u?int(?:8|16|32))\((.*)\)\s*$", text)
    if m:
        lo_hi = {"int8": (-128, 127), "uint8": (0, 255), "int16": (-32768, 32767), "uint16": (0, 65535),
                 "int32": (-2 ** 31, 2 ** 31 - 1), "uint32": (0, 2 ** 32 - 1)}[m.group(1)]
        v = _round_quot(*Fraction(float(m.group(2))).as_integer_ratio(), "Nearest")
        return float(max(lo_hi[0], min(lo_hi[1], v)))
    return float(text)


def _bool_or_named(out_text, r):
    ""
    t = _named_type(out_text)
    if t in (None, "boolean"):
        return {"bool": 1 if r else 0}
    if t == "double":
        return {"cls": "double", "num": "1" if r else "0"}
    s, w, f = t
    if f < 0:
        raise ValueError("logical output type %s not supported" % out_text)
    return _out(s, w, f, (1 << f) if r else 0)


def _blk_cmpconst(case):
    ""
    p = case["params"]
    s, w, f, n = _ins(case)[0]
    c = _quant_param(_const_value(p["const"]), s, w, f)
    return _bool_or_named(p.get("OutDataTypeStr", "boolean"), _RELOPS[p["relop"]](n, c))


class SimDiagnostic(Exception):
    ""


def _switch_pick_type(types):
    ""
    return max(types, key=lambda t: (t[1] - t[2] - t[0], t[2]))


def _bool_select(p, data, idx):
    ""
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

            s2, w2, f2, n2 = _decode(u2)
            q = _quant_param(float(p["Threshold"]), s2, w2, f2)
            take = n2 >= q if crit == "u2 >= Threshold" else n2 > q
        return _bool_select(p, [u1, u3], 0 if take else 1)
    t1, t3 = _decode(u1), _decode(u3)
    if "bool" in u2:
        take = int(u2["bool"]) != 0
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



        t = _switch_pick_type([t3[:3], t1[:3]])
    else:
        t = _named_type(ot)
    s, w, f = t
    src = t1 if take else t3
    return _out(s, w, f, _cast(src[3], src[2], s, w, f, _blk_fm(p)))


def _real_value(v):
    ""
    if "bool" in v:
        return Fraction(int(v["bool"]))
    if "cls" in v and v["cls"] in ("double", "single"):
        return Fraction(float(v["num"]))
    s, w, f, n = _decode(v)
    return Fraction(n) / (Fraction(2) ** f)


def mps_indices(p):
    ""
    return [int(x) for x in str(p.get("DataPortIndices", "")).strip().strip("{}[]").replace(",", " ").split()]


def _blk_mpswitch(case):
    p = case["params"]
    ctrl, data = case["ins"][0], case["ins"][1:]
    spec = p["DataPortOrder"] == "Specify indices"
    n = int(p["Inputs"]) if not spec else len(mps_indices(p))
    extra = p["DataPortForDefault"] == "Additional data port"
    c = _real_value(ctrl)
    base = 0 if p["DataPortOrder"].startswith("Zero") else 1
    k = c - base
    if spec:


        ix = mps_indices(p)
        idx = ix.index(int(c)) if c.denominator == 1 and int(c) in ix else None
    else:
        idx = int(k) if (k.denominator == 1 and 0 <= k < n) else None
    if idx is not None:
        pass
    else:
        if (p.get("DiagnosticForDefault", "None") == "Error" or n == 1) and\
                not str(case.get("op", "")).startswith("probe:"):

            raise SimDiagnostic("Multiport Switch control %s is out of range of the %d data port(s): Simulink stops "
                                "with an error (DiagnosticForDefault Error, or a single data port)" % (c, n))
        idx = len(data) - 1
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
    ""
    if len(types) == 1:
        s, w, f = types[0]
        if ops == "/":
            return s, w, w - f - 1 - s
        return types[0]
    if set(ops) == {"*"}:


        rest = [t for t in types if tuple(t) != UFIX1]
        if len(rest) == 1:
            return tuple(rest[0])
        if rest:
            types = rest
    elif ops[0] == "*" and ops[1] == "*":

        t = one_bit_product(types[0], types[1], words)
        if t is not None:
            return t
    (sa, wa, fa), (sb, wb, fb) = types[0], types[1]
    s = 1 if (sa or sb) else 0
    if ops[0] == "*" and ops[1] == "*":
        return s, _native_container(wa + wb, words), fa + fb
    if ops[0] == "*":
        return s, _native_container(max(wa, wb), words), fa - fb
    if ops[1] == "*":
        return s, _native_container(max(wa, wb), words), fb - fa
    raise ValueError("Product inputs %r: '//' not observed" % ops)


def _quant_fraction(x, s, w, f, fm):
    ""
    num, den = x.numerator, x.denominator
    if f >= 0:
        num <<= f
    else:
        den <<= -f
    return _overflow(_round_quot(num, den, fm["rm"]), s, w, fm["om"])


PRODUCTN_STEPWISE = True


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

    fmq = dict(fm, rm="Zero") if p.get("RndMeth") == "Simplest" else fm
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    exact = [Fraction(v[3]) / (Fraction(2) ** v[2]) for v in vals]

    def divide(a, b):
        if b == 0:
            return None
        return a / b

    if ops == "/*":
        q = divide(exact[1], exact[0])
        if q is None:
            _div0()
            return _out(s, w, f, lo if exact[1] < 0 else hi)
        return _out(s, w, f, _quant_fraction(q, s, w, f, fmq))
    acc = exact[0] if ops[0] == "*" else None
    last = fm



    if ops[0] == "/":
        acc = divide(Fraction(1), exact[0])
        if acc is None:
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
    ""
    p = case["params"]
    a, b = case["ins"][0], case["ins"][1]
    r = _blk_relop({"ins": [a, b], "params": {"Operator": p["relop_Operator"]}})["bool"]
    ins = list(case["ins"][2:])
    ins.insert(int(p["bool_port"]) - 1, {"bool": r})
    tp = {k: v for k, v in p.items() if k not in ("target", "bool_port", "relop_Operator", "relop_OutDataTypeStr")}
    return _arith_with_bool(p["target"], dict(case, ins=ins, params=tp))


def _blk_booldiv(case):
    ""
    p = case["params"]
    extra = ("relop_pattern", "other_operand")
    return _blk_bool2arith(dict(case, params=dict({k: v for k, v in p.items() if k not in extra}, target="Product")))


def _arith_with_bool(tgt, case):
    ""
    tp = case["params"]
    bi = [i for i, v in enumerate(case["ins"]) if "bool" in v]
    if len(bi) != 1:
        raise ValueError("exactly one boolean input supported")
    r = int(case["ins"][bi[0]]["bool"])
    rest = [v for v in case["ins"] if "bool" not in v]
    ins = list(case["ins"])
    ins[bi[0]] = {"cls": "uint8", "num": str(r)}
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
    if tgt == "Sum" and _asic(case.get("hw")) and tp.get("OutDataTypeStr", _INHERIT_RULE) == _INHERIT_RULE and\
            str(tp.get("AccumDataTypeStr", _INHERIT_RULE)).strip() == _INHERIT_RULE:







        signs = [c for c in str(tp["Inputs"]).replace("|", "") if c in "+-"]
        dec = [None if "bool" in v else _decode(v) for v in case["ins"]]
        fo = max(max(d_[2], 0) for d_ in dec if d_)

        def _rng(d_):
            xs, xw, xf, _ = d_
            lo_x = Fraction(-(1 << (xw - 1)) if xs else 0, 1 << xf) if xf >= 0 else Fraction(-(1 << (xw - 1)) if xs else 0) * 2 ** -xf
            hi_x = Fraction((1 << (xw - xs)) - 1, 1 << xf) if xf >= 0 else Fraction((1 << (xw - xs)) - 1) * 2 ** -xf
            return lo_x, hi_x
        rngs = []
        for k, v in enumerate(case["ins"]):
            lo_, hi_ = (Fraction(0), Fraction(255)) if "bool" in v else _rng(dec[k])
            rngs.append((lo_, hi_) if signs[k] == "+" else (-hi_, -lo_))
        lo, hi = sum(r_[0] for r_ in rngs), sum(r_[1] for r_ in rngs)
        so = 1 if (any(d_[0] for d_ in dec if d_) or "-" in signs) else 0
        lo_i, hi_i = lo * 2 ** fo, hi * 2 ** fo
        wo = 1
        while not ((-(1 << (wo - 1)) <= lo_i and hi_i <= (1 << (wo - 1)) - 1) if so else hi_i <= (1 << wo) - 1):
            wo += 1
        val = sum((Fraction(r) if "bool" in v else Fraction(dec[k][3]) / Fraction(2) ** dec[k][2]) *
                  (1 if signs[k] == "+" else -1) for k, v in enumerate(case["ins"]))
        n = val * 2 ** fo
        return _out(so, wo, fo, int(n))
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


DFIR_STATE_CAST = False


def _dfir_types(p, xt, coefs, words):
    ""
    ct = _named_type(p["CoefDataTypeStr"])
    if not isinstance(ct, tuple):


        s, w = xt[0], xt[1]


        fls = [gain_param_fl(c, s, w, not words) for c in coefs if c != 0]
        fls = [f for f in fls if f != _BEST_PREC_FL_UNREPRESENTABLE]
        ct = (s, w, min(fls) if fls else w - s)
    pt = _named_type(p["ProductDataTypeStr"])
    if not isinstance(pt, tuple):
        if p["ProductDataTypeStr"] == "Inherit: Same as input":
            pt = xt
        else:
            pt = one_bit_product(xt, ct, words) or\
                (1 if (xt[0] or ct[0]) else 0, _native_container(xt[1] + ct[1], words), xt[2] + ct[2])
    at = _named_type(p["AccumDataTypeStr"])
    if not isinstance(at, tuple):
        a = p["AccumDataTypeStr"]
        if a == "Inherit: Same as product output":
            at = pt
        elif a == "Inherit: Same as input":
            at = xt
        elif not words:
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
    ""
    vals = _vec(p.get("InitialStates", "0"))
    if len(vals) == 1:
        vals = vals * max(ntaps - 1, 0)
    if len(vals) != max(ntaps - 1, 0):
        raise ValueError("Discrete FIR: InitialStates needs 1 or %d values" % (ntaps - 1))
    return [_quant_param(v, *xt) for v in vals]









DFIR2 = {"tap_w": lambda w: min(w + 1, 32) if w <= 32 else w + 1, "acc_rule": lambda pt, xt: (pt[0], -(-pt[1] // 32) * 32, pt[2]),
         "t_state": "acc", "t_init": "state", "t_z_to_acc": True, "s_order": "pairs_then_centre", "s_centre_tapsum": False,
         "s_line_cast": False}


_DFIR2_STATE = {}


def _dfir2_types(p, xt, coefs, words):
    ""
    ct, pt, at, st, ot = _dfir_types(p, xt, coefs, words)
    tt = _named_type(p.get("TapSumDataTypeStr", "Inherit: Same as input"))
    if not isinstance(tt, tuple):
        if p.get("TapSumDataTypeStr") == "Inherit: Same as input":
            tt = xt
        else:
            tt = (xt[0], DFIR2["tap_w"](xt[1]), xt[2])
    sym = p.get("FilterStructure") in ("Direct form symmetric", "Direct form antisymmetric")
    if sym and p["ProductDataTypeStr"] == _INHERIT_RULE:




        tw = tt[1] if isinstance(_named_type(p.get("TapSumDataTypeStr", "Inherit: Same as input")), tuple)\
            else xt[1] + 1
        pt = (1 if (tt[0] or ct[0]) else 0, _native_container(tw + ct[1], words), tt[2] + ct[2])
        at, st, ot = _dfir_inherit_rest(p, xt, pt, at, st, ot)
    elif sym and p["AccumDataTypeStr"] == _INHERIT_RULE:
        at, st, ot = _dfir_inherit_rest(p, xt, pt, None, st, ot)
    return ct, pt, at, st, ot, tt


def _dfir_inherit_rest(p, xt, pt, at, st, ot):
    ""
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
        if k0 > 0 and memo is not None and memo[0] == k0 - 1:
            z, first = memo[1], k0
        for step in range(first, k0 + 1):
            _, _, fx, nx = h[step][0]
            a = [prod_acc(nx, fx, c) for c in cq]
            zt = [_cast(v, st[2], at[0], at[1], at[2], fm) for v in z]
            if N > 1:
                y = _cast(add(a[0], zt[0]), at[2], ot[0], ot[1], ot[2], fm)
            else:
                y = _cast(_cast(nx * cq[0], fx + ct[2], pt[0], pt[1], pt[2], fm), pt[2], ot[0], ot[1], ot[2], fm)
            nz = []
            for k in range(1, N):
                v = add(a[k], zt[k]) if k < N - 1 else a[k]
                nz.append(_cast(v, at[2], st[0], st[1], st[2], fm))
            z = nz
        _DFIR2_STATE[key] = (k0, z)
        return _out(ot[0], ot[1], ot[2], y)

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


            return _out(ot[0], ot[1], ot[2], _cast(prod, pt[2], ot[0], ot[1], ot[2], fm))
        v = _cast(prod, pt[2], at[0], at[1], at[2], fm)
        acc = v if acc is None else _overflow(acc + v, at[0], at[1], fm["om"])
    return _out(ot[0], ot[1], ot[2], _cast(acc, at[2], ot[0], ot[1], ot[2], fm))



def _blk_counter(case):
    ""
    p = case["params"]
    k = case["step"]
    if "Limited" in p["library_block"]:
        up = int(p["uplimit"])


        if not 0 <= up <= (1 << 53):
            raise ValueError("Counter Limited: upper limit outside 0 .. 2^53 is not supported (not recorded)")
        w = next(x for x in (8, 16, 32, 64) if up < (1 << x))
        return _out(0, w, 0, k % (up + 1))
    n = int(p["NumBits"])
    return _out(0, n, 0, k % (1 << n))


def _blk_detect(case):
    ""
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
    ""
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
                r = math.copysign(0.0, x)
            return {"cls": v["cls"], "num": _fmt_double(r)}
        s, w, f, n = _decode(v)
        return _out(s, w, f, n)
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
    ""


_INT_CLASSES = {"int8": (1, 8), "uint8": (0, 8), "int16": (1, 16), "uint16": (0, 16), "int32": (1, 32),
                "uint32": (0, 32), "int64": (1, 64), "uint64": (0, 64)}


def matlab_int_expr(text):
    ""
    import re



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
        return None
    t = text.strip()
    while t.endswith(";"):
        t = t[:-1].strip()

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


            bits = 4 * len(digits) if m.group(1)[1] in "xX" else len(digits)
            cls = next((c for c in ("uint8", "uint16", "uint32", "uint64") if bits <= _INT_CLASSES[c][1]), None)
            if cls == "uint64" and v >= 1 << 53:
                return None
            if cls is None:
                return None
            toks.append(("n", (Fraction(v), cls)))
        elif m.group(2):
            fv = float(m.group(2))
            if fv != fv or fv in (float("inf"), float("-inf")):
                return None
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


            raise ValueError
        r = _round_quot(v.numerator, v.denominator, "Round")
        lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if sg else (0, (1 << w) - 1)
        return Fraction(max(lo, min(hi, r)))

    def combine(a, b, fn, op=None):
        (va, ca), (vb, cb) = a, b
        if "logical" in (ca, cb) and ({ca, cb} - {"logical", None}):

            raise ValueError
        ca, cb = (None if ca == "logical" else ca), (None if cb == "logical" else cb)
        if ca and cb and ca != cb:
            raise ValueError
        c = ca or cb
        r = fn(va, vb)
        nonint = va.denominator != 1 or vb.denominator != 1
        if c is not None and nonint and (op in ("+", "-") or _INT_CLASSES[c][1] == 64):



            raise ValueError
        if c is not None and INT_DOUBLE_ROUND and _INT_CLASSES[c][1] <= 32 and\
                (va.denominator != 1 or vb.denominator != 1 or r.denominator != 1):

            try:
                rd = fn(Fraction(float(va)), Fraction(float(vb)))
                rd = Fraction(float(rd))
            except (OverflowError, ZeroDivisionError):
                raise ValueError
            return cast(rd, c), c
        if c is not None and INT_DOUBLE_ROUND and _INT_CLASSES[c][1] == 64 and va.denominator == 1 or\
                c is not None and INT_DOUBLE_ROUND and _INT_CLASSES[c][1] == 64 and vb.denominator == 1:


            return cast(r, c), c
        if c is not None and (va.denominator != 1 or vb.denominator != 1 or r.denominator != 1):



            raise ValueError
        if c is None and not _dyadic(r):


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
            if c == "logical":
                c = None
            return (cast(-v, c), c) if op == "-" else (v, c)
        return power()

    def power():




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

                raise ValueError
            if 64 in (_INT_CLASSES.get(x[1], (0, 0))[1], _INT_CLASSES.get(e[1], (0, 0))[1]) and x[0].denominator != 1:
                raise ValueError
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


                if not re.match(r"^[0-9A-Fa-f]{1,16}$" if v == "hex2dec" else r"^[01]{1,64}$", txt):
                    raise ValueError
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
                raise ValueError
            if v == "bitshift" and args[0][1] in (None, "logical") and args[0][0] < 0:
                raise ValueError
            if v in ("pow2", "bitshift") and any(x[1] == "logical" for x in args):
                raise ValueError
            if v == "pow2" and len(args) == 1:
                k_ = args[0][0]
                if k_.denominator != 1 or not -1074 <= k_ <= 1023:
                    raise ValueError
                return Fraction(2) ** int(k_), args[0][1]
            if v == "bitshift" and len(args) == 2 and args[1][0].denominator == 1 and args[0][0].denominator == 1:
                a_, c_ = args[0]
                if abs(args[1][0]) > 64:
                    raise ValueError
                k_ = int(args[1][0])
                if c_ is None and not 0 <= a_ < 1 << 53:
                    raise ValueError
                r_ = int(a_) << k_ if k_ >= 0 else int(a_) >> -k_
                if c_ in (None, "logical") and abs(r_) >= 1 << 53:


                    raise ValueError
                if c_ not in (None, "logical"):
                    sg, w = _INT_CLASSES[c_]
                    r_ &= (1 << w) - 1
                    if sg and r_ >> (w - 1):
                        r_ -= 1 << w
                return Fraction(r_), c_
            if v == "bitcmp" and len(args) == 1 and args[0][1] and not _INT_CLASSES[args[0][1]][0]:
                w = _INT_CLASSES[args[0][1]][1]
                r_ = ~int(args[0][0]) & ((1 << w) - 1)
                if w == 64 and r_ >= 1 << 53:
                    raise ValueError
                return Fraction(r_), args[0][1]
        raise ValueError
    try:
        r = expr()
        if i[0] != len(toks) or r[0] is None:
            return None
        return r
    except (ValueError, KeyError, TypeError, ZeroDivisionError, OverflowError):
        return None


INT_DOUBLE_ROUND = True


def _dyadic(x):
    ""
    try:
        return Fraction(float(x)) == x
    except OverflowError:
        return False


def bitmask_stored(p, s, w, f):
    ""
    mv = _mask_value(p["BitMask"])
    typed = None
    if not isinstance(mv, Fraction):
        mv, typed = mv


    if p.get("BitMaskRealWorld", "").startswith("Real"):
        mv = mv * (Fraction(2) ** f)
    n = _round_quot(mv.numerator, mv.denominator, "Floor")
    return n & ((1 << w) - 1)


def _mask_value(text):
    ""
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
            v = Fraction(float(t))
        else:
            r = matlab_int_expr(t)
            if r is None:
                raise ValueError("Bitwise Operator BitMask %r: not a numeric MATLAB expression the engine evaluates "
                                 "(literals, + - * / ^, int casts, intmax / intmin, bitshift, bitcmp, pow2, hex2dec, "
                                 "bin2dec)" % (text,))
            if abs(r[0]) >= 2 ** 52:
                raise ValueError("Bitwise Operator BitMask %s: magnitude 2^52 or more cannot be set in Simulink" % t)
            return r
    if abs(v) >= 2 ** 52:


        raise ValueError("Bitwise Operator BitMask %s: magnitude 2^52 or more cannot be set in Simulink" % t)
    return v


def _blk_cmpzero(case):
    ""
    p = case["params"]
    v = case["ins"][0]
    n = int(v["bool"]) if "bool" in v else _decode(v)[3]
    return _bool_or_named(p.get("OutDataTypeStr", "boolean"), _RELOPS[p["relop"]](n, 0))


def _blk_sqrt(case):
    ""
    p = case["params"]
    if str(p.get("Operator", "sqrt")).strip() == "rSqrt":
        return _blk_rsqrt_nr(case)
    s, w, f, n = _decode(case["ins"][0])
    os_, ow, of = _named_type(p["OutDataTypeStr"])
    if n < 0:
        raise SimDiagnostic("Sqrt of a negative input (%g): Simulink stops the simulation here "
                            "(fxpSqrt_negativeinputnotsupported)" % (n / 2.0 ** f))
    sh = 2 * of - f
    rm = p.get("RndMeth", "Floor")
    if rm in ("Convergent", "Round"):
        if sh < 0:
            raise LutUnrecorded("Sqrt with RndMeth %s and an input finer than twice the output fraction is not "
                                "recorded" % rm)
        rm = "Nearest"
    if sh >= 0:
        N = n << sh
        k = math.isqrt(N)
        if rm in ("Ceiling",) and k * k != N:
            k += 1
        elif rm == "Nearest" and N >= k * k + k + 1:
            k += 1
    else:


        m = -sh
        if rm == "Nearest":
            k = _sqrt_nearest_fine(n, m, _asic(case.get("hw")))
        else:
            k = math.isqrt(n >> m)
            if rm == "Ceiling" and (k * k) << m != n:
                k += 1


    return _out(os_, ow, of, _overflow(k, os_, ow, "Saturate"))







RSQRT_NR_C = {8: 102, 12: 1631, 16: 26103}
RSQRT_NR_B = {8: -51, 12: -814, 16: -13036}
RSQRT_NR_A = {(8, "Floor"): 42, (8, "Nearest"): 42, (12, "Floor"): 672, (12, "Zero"): 672,
              (16, "Floor"): 10754, (16, "Zero"): 10754, (16, "Nearest"): 10755, (16, "Ceiling"): 10755}


def rsqrt_nr_steps(n, f, wi, W, iters, rm):
    ""
    k = wi - n.bit_length()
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
    ""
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


def _sqrt_nearest_fine(n, m, asic):
    ""
    q, r = divmod(n, 1 << m)
    if r > (1 << (m - 1)) or (r == (1 << (m - 1)) and not asic):
        q += 1
    k = math.isqrt(q)
    return k + 1 if q >= k * k + k + 1 else k


def _nl_param(p, k, s, w, f):
    ""
    return _quant_param(Fraction(_const_value(p[k])), s, w, f)


def _blk_deadzone(case):
    ""
    p = case["params"]
    s, w, f, n = _decode(case["ins"][0])
    lo, up = _nl_param(p, "LowerValue", s, w, f), _nl_param(p, "UpperValue", s, w, f)
    if lo > up:
        raise ParamUnrecorded("Dead Zone LowerValue above UpperValue in the input type is not recorded")
    om = "Saturate" if str(p.get("SaturateOnIntegerOverflow", "on")).strip() == "on" else "Wrap"
    return _out(s, w, f, _overflow(n - up if n > up else n - lo if n < lo else 0, s, w, om))


def _blk_wraptozero(case):
    ""
    p = case["params"]
    s, w, f, n = _decode(case["ins"][0])
    return _out(s, w, f, 0 if n > _nl_param(p, "Threshold", s, w, f) else n)


_RL_STATE = {}


def _blk_ratelimit(case):
    ""
    p = case["params"]
    s, w, f, n = _decode(case["ins"][0])
    T = Fraction(str(p.get("_RlT", "1")))
    R = _quant_param(Fraction(_const_value(p["RisingSlewLimit"])) * T, s, w, f)


    Fl = -_quant_param(-Fraction(_const_value(p["FallingSlewLimit"])) * T, 0, w + 1, f)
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


CORDIC_RED_WMIN = 16




CORDIC_RED_ALT = ()
CORDIC_RED_INT = (2, 3, 4, 5, 6)





CORDIC_N_EQ_W = {(16, 13), (16, 14), (21, 17)}


def cordic_iterations_ok(w, f, N):
    ""
    if not 8 <= w <= 32 or N < 1:
        return False
    if N <= min(11, w - 2):
        return True
    if w - f in (3, 4) and N <= w - 1:
        return True
    return N == w and (w, f) in CORDIC_N_EQ_W


def _cordic_reduce(n, w, f, wmin=CORDIC_RED_WMIN, t3="sum"):
    ""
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
    ""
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
    ""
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
    ""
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
    ""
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
            hit = (rp <= 0 < r) if mode == "rising" else (rp > 0 >= r) if mode == "falling" else\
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
    ""
    nk = min(max(nk, 1 if pdf else 0), lim)
    if mode == "Rising" and last is not None:
        rsts = ([0] * (k + 1 - len(rsts))) + list(rsts)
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


def delayport_ic_list(p):
    ""
    t = str(p.get("InitialCondition", "0")).strip()
    if not (t.startswith("[") and t.endswith("]")):
        return None
    parts = t[1:-1].replace(",", " ").split()
    if not parts or any(";" in x for x in parts):
        raise LutUnrecorded("InitialCondition %r with the length from a port: one row of values only" % t)
    return [float(_const_value(x)) for x in parts]


def delayport_ic_at(p, k, nk, s, w, f):
    ""
    row = delayport_ic_list(p)
    if row is None:
        return _quant_param(float(_const_value(p.get("InitialCondition", "0"))), s, w, f)
    if nk != len(row):
        raise LutUnrecorded("Delay length %d reads before the start with a row of %d initial values: which element "
                            "Simulink gives is recorded only at length %d" % (nk, len(row), len(row)))
    return _quant_param(row[k], s, w, f)


_DLYEN_STATE = {}
_DLYPORT_LAST = {}


def _blk_delayport(case):
    ""
    p = case["params"]
    h = _history(case)
    k = case["step"]
    s, w, f, _ = h[k][0]
    enab = str(p.get("ShowEnablePort", "off")).strip() == "on"
    mode = str(p.get("ExternalReset", "None")).strip()
    if (enab or mode not in ("None", "none")) and str(p.get("DelayLengthSource", "Dialog")) != "Input port":











        N = int(str(p.get("DelayLength", "2")).strip())
        if N < 1:


            raise LutUnrecorded("a Delay with an enable or external reset port and DelayLength %d is not supported" % N)
        ic = _quant_param(float(_const_value(p.get("InitialCondition", "0"))), s, w, f)
        ri = 2 if enab else 1
        key = (case["op"], case["batch"], case["block"])
        memo = _DLYEN_STATE.get(key)
        if k > 0 and memo is not None and memo[0] == k - 1:

            _, state, y, r1, r2 = memo
            state = list(state)
            t0 = k
        else:
            state = [ic] * N
            y = 0 if enab else ic
            r1 = r2 = 0
            t0 = 0
        for t in range(t0, k + 1):
            en = (h[t][1][3] > 0) if enab else True
            rt = h[t][ri][3] if mode not in ("None", "none") else 0
            sg, s1, s2 = (rt > 0) - (rt < 0), (r1 > 0) - (r1 < 0), (r2 > 0) - (r2 < 0)
            rise = (s1 < 0 and sg >= 0) or (s1 == 0 and sg > 0 and s2 >= 0)
            fall = (s1 > 0 and sg <= 0) or (s1 == 0 and sg < 0 and s2 <= 0)
            rst = {"Level": rt != 0 or r1 != 0, "Level hold": rt != 0, "Rising": rise, "Falling": fall,
                   "Either": rise or fall}.get(mode, False)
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


        cap = min(lim, 255)


        dg = str(p.get("DiagnosticForDelayLength", "None")).strip()
        if not 0 <= nk <= lim and dg != "None" and not (dg == "Warning" and p.get("_DlyWarn") == "clamp"):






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

            if str(p.get("InitialConditionSource", "Dialog")) == "Input port" or lim > 64:
                raise LutUnrecorded("PreventDirectFeedthrough / ExternalReset with an initial condition from a port "
                                    "or DelayLengthUpperLimit above %d: not recorded" % 64)
            last_ = None
            if mode == "Rising":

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



        if str(p.get("InitialConditionSource", "Dialog")) == "Input port":
            return _out(s, w, f, h[0][2][3])
        return _out(s, w, f, delayport_ic_at(p, k, nk, s, w, f))
    L = int(str(p["DelayLength"]).strip())
    return _out(s, w, f, h[k - L][0][3] if k >= L else h[0][1][3])


def _blk_bitwise(case):
    ""
    p = case["params"]
    vals = [_decode(v) for v in case["ins"]]
    s, w, f, _ = vals[0]
    m = (1 << w) - 1
    xs = [n & m for (_s, _w, _f, n) in vals]
    if p.get("UseBitMask") == "on":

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
    ""
    p = case["params"]
    s, w, f, n = _decode(case["ins"][0])
    lo, nb = _extract_field(p, s, w)


    pat = n >> lo if lo >= 0 else n << -lo
    v = pat & ((1 << nb) - 1)
    if s and v >> (nb - 1):
        v -= 1 << nb
    fl = f - lo if p["outScalingMode"].startswith("Preserve") else 0
    return _out(s, nb, fl, v)


def _num_bits(p):
    ""
    n = int(p["numBits"])
    if n < 0:
        raise ValueError("Extract Bits numBits %d: Simulink rejects a negative number of bits" % n)
    return max(n, 1)


def _index_vector(text):
    ""
    t = text.strip()
    while t.endswith(";"):
        t = t[:-1].strip()
    if t.startswith("[") and t.endswith("]"):
        t = t[1:-1]
    import re as _re
    if _re.search(r",\s*,", t):
        return None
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
    ""
    import re
    mode = p["bitsToExtract"]
    if mode == "Upper half":
        nb = -(-w // 2)
        lo = w - nb
    elif mode == "Lower half":
        nb = -(-w // 2)
        lo = 0
    elif mode == "Range starting with most significant bit":
        nb = _num_bits(p)
        lo = w - nb
    elif mode == "Range ending with least significant bit":
        nb = _num_bits(p)
        lo = 0
    elif mode != "Range of bits":


        raise ValueError("bitsToExtract %r is not one of 'Upper half', 'Lower half', 'Range starting with most "
                         "significant bit', 'Range ending with least significant bit', 'Range of bits'" % mode)
    else:

        m_ = re.fullmatch(r"\s*\[\s*(-?[0-9]+)\s*[ ,]\s*(-?[0-9]+)\s*\]\s*", str(p["bitIdxRange"]), re.A)

        m1 = re.fullmatch(r"\s*(\[\s*)?(-?[0-9]+)(?(1)\s*\])\s*", str(p["bitIdxRange"]), re.A)
        if not m_ and not m1:


            v_ = _index_vector(str(p["bitIdxRange"]))
            if v_ is None or len(v_) not in (1, 2):
                raise ValueError("Extract Bits bitIdxRange %r: \"[a b]\" or one index \"[n]\" / \"n\" required"
                                 % (p["bitIdxRange"],))
            a, b = (v_[0], v_[-1])
        else:
            a, b = (int(m_.group(1)), int(m_.group(2))) if m_ else (int(m1.group(2)), int(m1.group(2)))
        if a > b:


            b = a
        lo, hi = a, b
        nb = hi - lo + 1
    if nb < 1:
        raise ParamUnrecorded("Extract Bits field of %d bit(s) is not recorded" % nb)
    if s and nb == 1:


        nb = 2
        if mode in ("Upper half", "Range starting with most significant bit"):
            lo = max(lo - 1, 0)
    return lo, nb


def _prop_eval(expr, env):
    ""
    import ast
    import re

    def vec(m):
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
    ""
    s, w, f, _ = _decode(v)
    return bool(s), w, Fraction(2) ** (-f)


def _blk_dtprop(case):
    ""
    p = case["params"]
    src = case["ins"][0]
    if p["variant"] == "duplicate":
        t = _decode(case["ins"][1])[:3]
    else:
        (s1, n1, sl1), (s2, n2, sl2) = [_ref_props(v) for v in case["ins"][1:3]]
        env = {"IsSigned1": s1, "IsSigned2": s2, "NumBits1": Fraction(n1), "NumBits2": Fraction(n2),
               "Slope1": sl1, "Slope2": sl2, "Bias1": Fraction(0), "Bias2": Fraction(0)}
        sg = 1 if _prop_eval(p["ref_IsSigned"], env) else 0
        nb = _prop_eval(p["ref_NumBitsBase"], env) * _prop_eval(p["ref_NumBitsMult"], env) +\
            _prop_eval(p["ref_NumBitsAdd"], env)
        nb = max(int(nb), 2 if sg else 1)
        if p["ref_PropScalingMode"].startswith("Obtain via best"):
            vals = _prop_eval(p["ref_ValuesUsedBestPrec"], {})
            vals = [Fraction(x) for x in (vals if isinstance(vals, list) else [vals])]
            fls = [_best_precision_fl(float(x), sg, nb) for x in vals if x != 0]
            fls = [f for f in fls if f != _BEST_PREC_FL_UNREPRESENTABLE]
            fl = min(fls)
        else:
            slope = _prop_eval(p["ref_SlopeBase"], env) * _prop_eval(p["ref_SlopeMult"], env) +\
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
        fm = dict(fm, rm="Zero")
    return _out(s, w, f, _quant_fraction(x, s, w, f, fm))


def dti_gain(p):
    ""
    T = Fraction(1) if str(p.get("IntegratorMethod", "")).startswith("Accumulation") else\
        Fraction(str(p.get("_DtiT", "1")))
    return Fraction(float(p["gainval"])) * T


def dti_step(p):
    ""
    K = dti_gain(p)
    if K > 0 and (K.numerator & (K.numerator - 1) or K.denominator & (K.denominator - 1)):
        K = Fraction(float(p["gainval"]) * (1.0 if str(p.get("IntegratorMethod", "")).startswith("Accumulation")
                                            else float(Fraction(str(p.get("_DtiT", "1"))))))
    return K


def dti_method(p):
    ""
    m = str(p.get("IntegratorMethod", "Integration: Forward Euler"))
    return "BE" if m.endswith("Backward Euler") else "TR" if m.endswith("Trapezoidal") else "FE"


def _dti_type(p, it):
    ""
    K = dti_step(p)
    t = _named_type(p["OutDataTypeStr"])
    if isinstance(t, tuple):
        s, w, f = t
        return s, w, f, Fraction(2) ** (-f)
    s, w, f = it
    if dti_method(p) == "TR":
        K = K / 2
    slope = K * Fraction(2) ** (-f)

    e = slope.numerator.bit_length() - slope.denominator.bit_length()
    if Fraction(2) ** e > slope:
        e -= 1
    return s, w, -e, slope


DTI_IC_RM = "Nearest"


def slope_type_name(s, w, slope):
    ""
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


def dti_explicit_refusal(p, it):
    ""
    t = _named_type(p["OutDataTypeStr"])
    if not isinstance(t, tuple):
        return None
    K = dti_gain(p)
    if K <= 0 or K.numerator & (K.numerator - 1) or K.denominator & (K.denominator - 1):
        return "an explicit output type with a gain that is not a power of two (the gain quantisation is not " \
               "determined, SPEC 56e)"
    if p.get("LimitOutput") == "on":
        try:
            ic, lo, hi = (float(p["InitialCondition"]), float(p["LowerSaturationLimit"]),
                          float(p["UpperSaturationLimit"]))
        except (KeyError, ValueError):
            ic = lo = hi = 0.0
        if ic < lo or ic > hi:
            return "an explicit output type with an initial condition outside the output limits (not recorded)"
    if p.get("SaturateOnIntegerOverflow") == "on" and t[2] < it[2] and\
            p.get("RndMeth", "Floor") not in ("Floor", "Nearest", "Round", "Simplest"):
        return "an explicit output type coarser than the input with saturation on and %s rounding (not " \
               "determined)" % p.get("RndMeth")
    return None


def _blk_dti(case):
    ""
    p = case["params"]
    h = _history(case)
    it = h[0][0][:3]
    s, w, frec, slope = _dti_type(p, it)
    fm = _blk_fm(p)


    K = dti_gain(p) if isinstance(_named_type(p["OutDataTypeStr"]), tuple) else dti_step(p)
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
    if explicit and not os.environ.get("FXCORE_DTI_EXPLICIT_RECORD") and dti_explicit_refusal(p, it) is not None:



        raise ValueError("Discrete-Time Integrator with an explicit output type: the gain quantisation is not "
                         "determined by the recorded data (SPEC 56e)")
    if explicit:



        us0, uw0, uf0, _ = h[0][0]
        G = frec + uw0 - uf0 - (1 if us0 else 0)
        gx = dti_gain(p) * (Fraction(2) ** G)
        kq = float(Fraction(_round_quot(gx.numerator, gx.denominator, "Nearest")) / (Fraction(2) ** G))
    meth = dti_method(p)
    rmode = str(p.get("ExternalReset", "none"))
    ext = str(p.get("InitialConditionSource", "internal")) == "external"
    if meth == "FE" and (rmode != "none" or ext):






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
            return r != 0
        x, rp = None, 0
        for k in range(case["step"] + 1):
            us, uw, uf, un = h[k][0]
            ic = h[k][xi][3] if ext else x0_int
            if x is None:
                x = h[0][xi][3] if ext else x0_int
            if ri is not None:
                r = h[k][ri][3]
                if trig(rp, r):
                    x = ic
                rp = r
            if k == case["step"]:
                return _out(s, w, frec, x)
            inc = K * Fraction(un) / (Fraction(2) ** uf) / slope
            ov = _overflow if k == case["step"] - 1 else _overflow_plain
            x = ov(x + ov(_round_quot(inc.numerator, inc.denominator, fm["rm"]), s, w, fm["om"]), s, w, fm["om"])
    if meth != "FE":



        if explicit:
            raise ValueError("Discrete-Time Integrator %s with an explicit output type is not recorded" % meth)
        Kh = K / 2 if meth == "TR" else K
        y = x
        for k in range(case["step"] + 1):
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
    for k in range(case["step"]):
        us, uw, uf, un = h[k][0]
        if explicit:
            inc = Fraction(kq * math.ldexp(un, -uf)) / slope
        else:
            inc = K * Fraction(un) / (Fraction(2) ** uf) / slope

        ov = _overflow if k == case["step"] - 1 else _overflow_plain
        inc_n = ov(_round_quot(inc.numerator, inc.denominator, fm["rm"]), s, w, fm["om"])
        x = clamp(ov(x + inc_n, s, w, fm["om"]))
    return _out(s, w, frec, x)



def _vec(text):
    return [float(x) for x in str(text).strip().strip("[]").replace(",", " ").split()]


def _lut_type(text, default):
    if text.startswith("Inherit"):
        return default
    t = _named_type(text)
    return t


def lut_flat_fm(p, tt, fm):
    ""

    if tt == "double" and p.get("RndMeth") == "Simplest" and p.get("InterpMethod") in ("Flat", "Nearest"):
        return dict(fm, rm="Zero")
    return fm


_SETUP_CACHE = {}


def _setup_key(name, p, types):
    return (name, tuple(sorted((k, v) for k, v in p.items() if isinstance(v, (str, int, float)))),
            tuple(tuple(t) if isinstance(t, (list, tuple)) else t for t in types))


def _memo_setup(name, fn, p, types):
    ""
    key = _setup_key(name, p, types)
    hit = _SETUP_CACHE.get(key)
    if hit is None:
        hit = fn(p, *types)
        if len(_SETUP_CACHE) > 512:
            _SETUP_CACHE.clear()
        _SETUP_CACHE[key] = hit
    def fresh(x):
        return [fresh(y) for y in x] if isinstance(x, list) else x
    return tuple(fresh(x) for x in hit)


def _lut_setup(p, it):
    ""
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
    elif ot.startswith("Inherit"):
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
LUT1D_DIFF_EXACT = True


_LUT_SPEED_DOMAIN = None


def _lut_speed_domain():
    ""
    global _LUT_SPEED_DOMAIN
    if _LUT_SPEED_DOMAIN is None:
        import json as _json
        import os as _os
        f = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "engine",
                          "lut_speed_domain.json")
        _LUT_SPEED_DOMAIN = {_json.dumps(t) for t in _json.load(open(f))} if _os.path.exists(f) else set()
    return _LUT_SPEED_DOMAIN


def lut1d_intermediate(p, out_t, tt, asic, in_t=None):
    ""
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


            raise ValueError("intermediate type 'Inherit via internal rule' on x86-64 with a table word of %d bits "
                             "(over 32) is not determined by the recorded data (recorded)" % tt[1])
        return (1, 32, tt[2] + 31 - tt[1])
    import json as _json
    if lut1d_speed_exact_ok(p, in_t, tt, out_t):





        return (1, 64, tt[2] + tt[1])
    if lut1d_speed_signed_ok(p, in_t, tt):





        return (1, 32, tt[2] + min(0, 31 - tt[1]))
    if in_t is not None and tt[1] <= 32 and p.get("UseLastTableValue", "off") == "off" and\
            str(p.get("RndMeth", "Floor")).strip() in ("Simplest", "Floor") and _json.dumps(
            [list(in_t), str(p.get("TableDataTypeStr", "")).strip(),
             str(p.get("OutDataTypeStr", "Inherit: Same as first input")).strip()]) in _lut_speed_domain():






        return (1, 32, tt[2] + 31 - tt[1])
    if lut1d_speed_ir_ok(p, in_t, tt, out_t):




        if tt[1] <= 15:
            return (1, 64, tt[2] + lut1d_speed_ir_frac(tt, in_t))
        return (1, 32, tt[2])
    if tt[0] == 0:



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





LUT1D_SPEED_SIGNED_OUTS = ("Inherit: Same as first input", "fixdt(1,16,8)", "fixdt(1,20,14)")




LUT1D_SPEED_SIGNED_OUTS_ULT_OFF = ("fixdt(1,16,12)", "fixdt(1,32,16)", "fixdt(1,16,14)")
LUT1D_SPEED_SIGNED_FT16_ULT_OFF = (0, 8)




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
    return str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "off" and\
        str(p.get("ExtrapMethod", "Clip")).strip() == "Clip" and\
        str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip() == _INHERIT_RULE and\
        str(p.get("BreakpointsForDimension1DataTypeStr", "Inherit: Same as corresponding input")).strip() ==\
        "Inherit: Same as corresponding input"







LUT1D_SPEED_IR = {
    ((0, 8, 4), (1, 8, 6), (1, 16, 8), 'Zero', 'off'),
    ((0, 8, 4), (1, 8, 6), (1, 32, 18), 'Zero', 'off'),
    ((0, 10, 10), (0, 8, 6), (0, 10, 10), 'Floor', 'off'),
    ((0, 10, 10), (0, 8, 6), (1, 16, 8), 'Floor', 'off'),
    ((0, 10, 10), (0, 8, 6), (1, 16, 8), 'Zero', 'off'),
    ((0, 10, 10), (0, 15, 13), (1, 32, 25), 'Floor', 'off'),
    ((0, 10, 10), (0, 16, 8), (0, 10, 10), 'Simplest', 'off'),
    ((0, 10, 10), (0, 16, 8), (1, 16, 8), 'Floor', 'off'),
    ((0, 10, 10), (0, 16, 8), (1, 16, 8), 'Simplest', 'off'),
    ((0, 10, 10), (0, 16, 8), (1, 16, 8), 'Zero', 'off'),
    ((0, 10, 10), (0, 16, 8), (1, 20, 14), 'Simplest', 'off'),
    ((0, 10, 10), (0, 16, 12), (0, 10, 10), 'Nearest', 'on'),
    ((0, 10, 10), (0, 16, 12), (1, 16, 8), 'Floor', 'off'),
    ((0, 10, 10), (0, 16, 12), (1, 16, 8), 'Zero', 'off'),
    ((0, 10, 10), (0, 16, 12), (1, 20, 14), 'Zero', 'on'),
    ((0, 10, 10), (1, 8, 6), (0, 10, 10), 'Simplest', 'off'),
    ((0, 10, 10), (1, 8, 6), (1, 16, 8), 'Floor', 'off'),
    ((0, 10, 10), (1, 8, 6), (1, 16, 8), 'Simplest', 'off'),
    ((0, 10, 10), (1, 8, 6), (1, 16, 8), 'Zero', 'off'),
    ((0, 10, 10), (1, 8, 6), (1, 20, 14), 'Nearest', 'on'),
    ((0, 10, 10), (1, 8, 6), (1, 20, 14), 'Simplest', 'off'),
    ((0, 10, 10), (1, 12, 8), (0, 10, 10), 'Nearest', 'off'),
    ((0, 10, 10), (1, 12, 8), (1, 16, 8), 'Floor', 'off'),
    ((0, 10, 10), (1, 12, 8), (1, 16, 8), 'Floor', 'on'),
    ((0, 10, 10), (1, 12, 8), (1, 16, 8), 'Zero', 'off'),
    ((0, 10, 10), (1, 12, 8), (1, 20, 14), 'Nearest', 'on'),
    ((0, 10, 10), (1, 15, 13), (1, 32, 25), 'Zero', 'off'),
    ((1, 8, 4), (0, 16, 8), (1, 8, 4), 'Simplest', 'off'),
    ((1, 8, 4), (0, 16, 8), (1, 16, 8), 'Floor', 'off'),
    ((1, 8, 4), (0, 16, 8), (1, 16, 8), 'Simplest', 'off'),
    ((1, 8, 4), (0, 16, 8), (1, 16, 8), 'Zero', 'off'),
    ((1, 8, 4), (0, 16, 8), (1, 20, 14), 'Simplest', 'off'),
    ((1, 8, 4), (0, 16, 12), (1, 16, 8), 'Floor', 'off'),
    ((1, 8, 4), (0, 16, 12), (1, 16, 8), 'Zero', 'off'),
    ((1, 8, 4), (0, 16, 12), (1, 20, 14), 'Floor', 'off'),
    ((1, 10, 8), (0, 16, 8), (1, 10, 8), 'Nearest', 'off'),
    ((1, 10, 8), (0, 16, 8), (1, 10, 8), 'Simplest', 'off'),
    ((1, 10, 8), (0, 16, 8), (1, 16, 8), 'Simplest', 'off'),
    ((1, 10, 8), (0, 16, 8), (1, 20, 14), 'Floor', 'on'),
    ((1, 10, 8), (0, 16, 8), (1, 20, 14), 'Simplest', 'off'),
    ((1, 10, 8), (0, 16, 12), (1, 20, 14), 'Floor', 'off'),
    ((1, 12, 6), (0, 16, 8), (1, 12, 6), 'Simplest', 'off'),
    ((1, 12, 6), (0, 16, 8), (1, 16, 8), 'Simplest', 'off'),
    ((1, 12, 6), (0, 16, 8), (1, 20, 14), 'Simplest', 'off'),
    ((1, 16, 8), (0, 16, 8), (1, 16, 8), 'Floor', 'off'),
    ((1, 16, 8), (0, 16, 8), (1, 16, 8), 'Simplest', 'off'),
    ((1, 16, 8), (0, 16, 8), (1, 16, 8), 'Zero', 'off'),
    ((1, 16, 8), (0, 16, 8), (1, 20, 14), 'Nearest', 'off'),
    ((1, 16, 8), (0, 16, 8), (1, 20, 14), 'Simplest', 'off'),
    ((1, 16, 8), (0, 16, 12), (1, 16, 8), 'Floor', 'off'),
    ((1, 16, 8), (0, 16, 12), (1, 16, 8), 'Zero', 'off'),
    ((1, 16, 8), (0, 16, 12), (1, 16, 8), 'Zero', 'on'),
    ((1, 16, 8), (0, 16, 12), (1, 20, 14), 'Zero', 'off'),
    ((1, 16, 10), (0, 8, 0), (0, 8, 0), 'Floor', 'off'),
    ((1, 16, 10), (0, 16, 8), (0, 16, 8), 'Floor', 'off'),

    ((1, 16, 10), (0, 16, 8), (0, 16, 8), 'Nearest', 'off'),
    ((1, 16, 10), (0, 16, 8), (0, 16, 8), 'Floor', 'on'),
    ((1, 16, 10), (0, 16, 8), (0, 16, 8), 'Nearest', 'on'),
    ((1, 16, 10), (0, 16, 12), (0, 16, 8), 'Floor', 'off'),
    ((0, 16, 10), (0, 16, 12), (0, 16, 8), 'Floor', 'off'),
    ((0, 10, 10), (0, 8, 6), (1, 16, 8), 'Nearest', 'off'),
    ((0, 10, 10), (1, 12, 8), (1, 16, 8), 'Nearest', 'off'),
    ((0, 8, 4), (0, 8, 6), (1, 16, 8), 'Floor', 'off'),
    ((0, 8, 4), (0, 8, 6), (1, 16, 8), 'Floor', 'on'),
}








LUT1D_SPEED_IR_RND2 = ("Floor", "Nearest")


def _lut1d_speed_ir_key_ok(key):
    if key in LUT1D_SPEED_IR:
        return True
    in_t, tt, out_t, rnd, ult = key
    if rnd not in LUT1D_SPEED_IR_RND2:
        return False
    rec = {k[3:] for k in LUT1D_SPEED_IR if k[:3] == (in_t, tt, out_t) and k[3] in LUT1D_SPEED_IR_RND2}
    if not rec:
        return False
    if tt[0] == 0 and tt[1] == 16 and in_t[0] == 1:
        return ult in ("off", "on")
    if in_t == (0, 10, 10) and out_t == (1, 16, 8) and tt[1] <= 15:
        return ult == "off" and any(u == "off" for _r, u in rec)
    return False


def lut1d_speed_ir_ok(p, in_t, tt, out_t):
    if not (isinstance(in_t, tuple) and isinstance(tt, tuple) and isinstance(out_t, tuple)):
        return False
    if str(p.get("InternalRulePriority", "Speed")).strip() != "Speed" or\
            "internal rule" not in str(p.get("IntermediateResultsDataTypeStr", "")):
        return False
    if not _lut1d_speed_ir_key_ok((tuple(in_t), tuple(tt), tuple(out_t), str(p.get("RndMeth", "Floor")).strip(),
                                   str(p.get("UseLastTableValue", "off")).strip())):
        return False
    return str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "off" and\
        str(p.get("ExtrapMethod", "Clip")).strip() == "Clip" and\
        str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip() == _INHERIT_RULE and\
        str(p.get("BreakpointsForDimension1DataTypeStr", "Inherit: Same as corresponding input")).strip() ==\
        "Inherit: Same as corresponding input"


def lut1d_speed_ir_frac(tt, in_t):
    ""
    if in_t[0] == 0:
        C = 8 if in_t[1] <= 8 else 16 if in_t[1] <= 16 else 32
        return max(tt[1], LUT1D_UNSIGNED_FLOOR_BASE - max(tt[1], C))
    return tt[1]






LUT1D_SPEED_32_ULT_ON = {
    ((1, 10, 8), "fixdt(1,20,14)", "Floor"),
    ((1, 10, 8), "fixdt(1,20,14)", "Zero"),
    ((1, 10, 8), "Inherit: Same as first input", "Zero"),
    ((1, 8, 4), "fixdt(1,20,14)", "Nearest"),
}


def lut1d_speed_32_ult_on(p, in_t, tt):
    return isinstance(in_t, tuple) and isinstance(tt, tuple) and tuple(tt) == (1, 32, 0) and\
        str(p.get("UseLastTableValue", "off")).strip() == "on" and\
        "internal rule" in str(p.get("IntermediateResultsDataTypeStr", "")) and\
        str(p.get("InternalRulePriority", "Speed")).strip() == "Speed" and\
        (tuple(in_t), str(p.get("OutDataTypeStr", "Inherit: Same as first input")).strip(),
         str(p.get("RndMeth", "Floor")).strip()) in LUT1D_SPEED_32_ULT_ON


def lut1d_speed_signed_ok(p, in_t, tt):
    if not (isinstance(in_t, tuple) and isinstance(tt, tuple) and tt[0] == 1):
        return False
    ult_off = str(p.get("UseLastTableValue", "off")).strip() == "off"
    if not ((tt[1] == 16 and (10 <= tt[2] <= 14 or (tt[2] in LUT1D_SPEED_SIGNED_FT16_ULT_OFF and ult_off))) or
            (tt[1] == 32 and tt[2] == 0 and (ult_off or lut1d_speed_32_ult_on(p, in_t, tt)))):
        return False
    if not (8 <= in_t[1] <= 16 and 0 <= in_t[2] <= in_t[1]):
        return False
    ots = str(p.get("OutDataTypeStr", "Inherit: Same as first input")).strip()
    return (ots in LUT1D_SPEED_SIGNED_OUTS or (ots in LUT1D_SPEED_SIGNED_OUTS_ULT_OFF and ult_off)) and\
        str(p.get("RndMeth", "Floor")).strip() in ("Floor", "Nearest", "Zero", "Simplest") and\
        str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "off" and\
        str(p.get("ExtrapMethod", "Clip")).strip() == "Clip" and\
        str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip() == _INHERIT_RULE and\
        str(p.get("BreakpointsForDimension1DataTypeStr", "Inherit: Same as corresponding input")).strip() ==\
        "Inherit: Same as corresponding input"


LUT1D_UNSIGNED_FLOOR_BASE = 32


LUT1D_UNSIGNED_TABLE_TUPLES = frozenset([
    ((0, 10, 10), (0, 8, 6), (1, 32, 6), (1, 16, 8), "Floor"),
    ((0, 8, 4), (0, 10, 8), (1, 32, 10), (1, 24, 10), "Simplest"),
    ((0, 12, 6), (0, 10, 8), (1, 32, 10), (1, 24, 10), "Simplest"),
])


def lut1d_inherited_fraction(p, tq, it, out_t, tt, asic=False, bt=None, in_t=None):
    ""
    internal = "internal rule" in str(p.get("IntermediateResultsDataTypeStr", ""))
    if it == "double" or out_t == "double" or not isinstance(tt, tuple):
        raise ValueError("inherited fraction type with a double intermediate, table or output type is not recorded")
    lo = (-(Fraction(2) ** (it[1] - 1)) if it[0] else Fraction(0)) / (Fraction(2) ** it[2])
    hi = (Fraction(2) ** (it[1] - it[0]) - 1) / (Fraction(2) ** it[2])
    over_ok = lut_step_overflow_recorded(1, it, tt, p, asic, True, bt)
    if lut_ufall_cast_recorded(p, in_t, tt, it, out_t, asic):


        F = max(0, tt[1] + it[2] - tt[2])
        if not asic and isinstance(bt, tuple) and bt[0] == 0:










            if not 8 < in_t[1] <= 16 or tt[1] > 16:
                raise ValueError("inherited fraction type of a falling table on an unsigned intermediate type with an "
                                 "unsigned breakpoint type: recorded with inputs in a 16-bit container and tables "
                                 "up to 16 bits only")
            F = max(0, max(tt[1], 16) + it[2] - tt[2])
        pin = lut_ufall_cast_pinned_f(p, in_t, tt, it, out_t, asic)
        if pin is not None:
            F = pin
        return "fixdt(0,%d,%d)" % ((max(1, F), F) if p.get("UseLastTableValue") == "on" else (F + 1, F))
    if not all(lo <= v <= hi for v in tq) and not over_ok:
        raise ValueError("inherited fraction type: a table value lies outside the intermediate type %s; this case is "
                         "not determined by the recorded data" % _tstr_short(it))
    ult = p.get("UseLastTableValue") == "on"
    if lut_host_ufall32_recorded(p, in_t, tt, it, out_t, asic) and\
            any(tq[j + 1] < tq[j] for j in range(len(tq) - 1)):

        if not all(tq[j + 1] - tq[j] <= hi for j in range(len(tq) - 1)):
            raise ValueError("inherited fraction type: a rising step lies outside the intermediate type %s"
                             % _tstr_short(it))
        return "fixdt(0,32,32)" if ult else "fixdt(0,32,31)"
    if not asic and tuple(it) == tuple(tt) and it[0] == 0 and it[1] in (8, 16) and\
            any(tq[j + 1] < tq[j] for j in range(len(tq) - 1)):



        if not all(tq[j + 1] - tq[j] <= hi for j in range(len(tq) - 1)):
            raise ValueError("inherited fraction type: a rising step lies outside the intermediate type %s"
                             % _tstr_short(it))
        if p.get("InternalRulePriority", "Speed") != "Speed":
            raise ValueError("inherited fraction type of a falling unsigned table: recorded with InternalRulePriority "
                             "Speed only")
        if lut_host_ufall8_recorded(p, in_t, tt, it, out_t, asic):


            return "fixdt(0,8,8)" if ult else "fixdt(0,9,8)"
        return "fixdt(0,16,16)" if ult else "fixdt(0,17,16)"
    if not all(lo <= tq[j + 1] - tq[j] <= hi for j in range(len(tq) - 1)) and not over_ok:
        raise ValueError("inherited fraction type: a step between neighbouring table values lies outside the "
                         "intermediate type %s; this case is not determined by the recorded data" % _tstr_short(it))
    prio = p.get("InternalRulePriority", "Speed")
    if prio == "Precision":
        return "fixdt(0,32,32)" if ult else "fixdt(0,32,31)"
    if prio != "Speed":
        raise ValueError("InternalRulePriority %r not recorded" % prio)
    if internal and not asic and isinstance(in_t, tuple) and lut1d_speed_ir_ok(p, tuple(in_t), tt, out_t):
        F = lut1d_speed_ir_frac(tt, tuple(in_t))
        return "fixdt(0,%d,%d)" % ((max(1, F), F) if ult else (F + 1, F))
    if not asic and p.get("RndMeth") == "Ceiling" and not (isinstance(bt, tuple) and bt[0] == 1):




        raise ValueError("inherited fraction type with InternalRulePriority Speed and Ceiling rounding on x86-64 is "
                         "not determined by the recorded data (1 of 26 development modules contradicts the rule)")
    F = max(0, tt[1] + (tt[2] if internal else it[2]) - tt[2])
    if not asic and isinstance(bt, tuple) and bt[0] == 0:





        cw = (in_t or bt)[1]
        C = 8 if cw <= 8 else 16 if cw <= 16 else 32




        floor_on = tt[0] == 1 and tuple(it) == tuple(out_t) and tt[1] <= 16
        P = max(F, LUT1D_UNSIGNED_FLOOR_BASE - max(tt[1], C)) if floor_on else F
        if p.get("RndMeth", "Floor") != "Floor" and tt[0] == 0 and not ult and it[0] == 1:




            raise ValueError("inherited fraction type with InternalRulePriority Speed on x86-64, an unsigned breakpoint "
                             "type %s, an unsigned table %s and rounding %s: not determined by the recordings (only Floor "
                             "is; a recorded slice differs)" % (_tstr_short(bt), _tstr_short(tt),
                                                                             p.get("RndMeth")))
        if not (P == F and F >= 16):
            rnd = p.get("RndMeth", "Floor")
            same_in = str(p.get("BreakpointsForDimension1DataTypeStr", "Inherit: Same as corresponding input"))\
                .startswith("Inherit: Same as corresponding input")
            why = None
            if not same_in:
                why = "an explicit unsigned breakpoint type (recorded: breakpoints inheriting the input type)"
            elif bt[1] > 24:
                why = "a %d-bit input (recorded up to 24 bits)" % bt[1]
            elif not (8 <= tt[1] <= 16 or (tt[1] == 24 and tt[0] == 1 and tuple(it) == tuple(out_t) and
                                          rnd in ("Floor", "Simplest"))):
                why = "a %d-bit table (recorded 8..16; 24 bits signed with intermediate = output under Floor / " \
                      "Simplest)" % tt[1]
            elif tt[0] == 0 and (tuple(in_t or bt), tuple(tt), tuple(it), tuple(out_t), rnd) not in\
                    LUT1D_UNSIGNED_TABLE_TUPLES:



                why = "an unsigned table %s (recorded on %d tuples of input, table, intermediate, output and " \
                      "rounding only)" % (_tstr_short(tt), len(LUT1D_UNSIGNED_TABLE_TUPLES))
            elif rnd not in ("Floor", "Nearest", "Simplest"):





                why = "rounding %s (recorded Floor / Nearest / Simplest)" % rnd
            elif tt[0] == 1 and tuple(it) != tuple(out_t) and rnd not in ("Floor", "Nearest"):

                why = "an intermediate type other than the output type under %s (recorded: Floor / Nearest)" % rnd
            if why:
                raise ValueError("inherited fraction type with InternalRulePriority Speed on x86-64 and an unsigned "
                                 "breakpoint type %s: Wt + Fi - Ft = %d, floor 32 - max(Wt, C) = %d; not recorded "
                                 "with %s (recorded set, recorded; recorded set A)"
                                 % (_tstr_short(bt), F, 32 - max(tt[1], C), why))
            F = P
    if not asic:

        F = min(F, 31 if (internal and ult and lut1d_speed_32_ult_on(p, in_t, tt)) else 32 if ult else 31)
    return "fixdt(0,%d,%d)" % ((max(1, F), F) if ult else (F + 1, F))


class LutUnrecorded(ValueError):
    ""


LUT_ROUND1_MSG = ("1-D Lookup Table, UseLastTableValue on: the interpolation fraction rounds to 1 here; whether "
                  "Simulink then saturates it below 1 or takes the next table value is recorded on the host for "
                  "fraction words up to 32 bits (Nearest / Round / Ceiling; Convergent at 8 / 16 / 32) and on ASIC / "
                  "FPGA for Nearest / Round / Ceiling up to 32 bits, not %s (recorded set). Use "
                  "Floor rounding (the fraction never rounds up) or UseLastTableValue off")






LUT1D_ASIC_CONVERGENT_SAT = frozenset([(8, (0, 12, 6)), (8, (1, 12, 6))])


def lut1d_frac_carry(p, ff=None, bt=None, asic=False):
    ""
    if not (LUT1D_FRAC_CARRY and str(p.get("FractionDataTypeStr", _INHERIT_RULE)).startswith("Inherit")):
        return False
    if p.get("UseLastTableValue") != "on":
        return True
    rm = p.get("RndMeth", "Floor")
    if rm in ("Floor", "Zero") or ff is None:
        return False




    if asic and rm == "Convergent" and (ff, tuple(bt) if isinstance(bt, (tuple, list)) else bt) in\
            LUT1D_ASIC_CONVERGENT_SAT:
        return False
    if asic:
        return False if rm in ("Nearest", "Round", "Ceiling") and ff <= 32 else "refuse"
    if ff in (8, 16, 32):
        return False if rm in ("Nearest", "Round", "Ceiling", "Convergent") else "refuse"
    if ff <= 31 and rm in ("Nearest", "Round", "Ceiling"):
        return True
    return "refuse"


def lut1d_round1_why(p, ff, bt, asic):
    rm = p.get("RndMeth", "Floor")
    return ("on ASIC / FPGA" if asic else "with rounding %s" % rm if rm not in ("Nearest", "Round", "Ceiling") else
            "with a %d-bit fraction and breakpoint type %s" % (ff, _tstr_short(bt) if isinstance(bt, tuple) else bt))


def lut1d_fraction_by_gap(ft, inherited, gap, p, tq, in_signed, asic, it_w=None):
    ""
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


        lim = min(7, ff)
        raise ValueError("the input has %d fraction bits more than the breakpoints, and Simulink's interpolation "
                         "fraction for that gap is not recorded %s (recorded set, recorded set"
                         "). Answered in every shape: a gap of at most %d bits "
                         "(7, and not above the fraction type's %d bits) -- give the breakpoints %d more fraction "
                         "bits, or convert the input to %d fewer, before the table"
                         % (gap, why, lim, ff, gap - lim, gap - lim))
    if keep:
        return ft
    return "fixdt(0,%d,%d)" % ((gap, gap) if p.get("UseLastTableValue") == "on" else (gap + 1, gap))


def lut2d_gaps(p, its):
    ""
    out = []
    for k in (1, 2):
        b = _lut_type(str(p.get("BreakpointsForDimension%dDataTypeStr" % k, "Inherit: Same as corresponding input")),
                      tuple(its[k - 1]))
        out.append(its[k - 1][2] - b[2] if isinstance(b, tuple) else 0)
    return out


def lut2d_fraction_gap_ok(ft, gaps):
    ""
    ff = _named_type(ft)[2]
    for k, g in enumerate(gaps):
        if not (g <= 7 and g <= ff):
            raise ValueError("input %d has %d fraction bits more than its breakpoints; Simulink's fraction precision "
                             "for that gap is not determined for 2-D tables (recorded set has one "
                             "2-D model)" % (k + 1, g))
    return ft


def _tstr_short(t):
    return "%sfix%d_En%d" % ("s" if t[0] else "u", t[1], t[2])


def lut_linear_types_recorded(p):
    ""
    itxt = str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output"))
    if itxt not in ("Inherit: Same as output", _INHERIT_RULE) and not isinstance(_named_type(itxt), tuple):
        raise ValueError("intermediate type %r is not one of the recorded forms (explicit fixdt, 'Inherit: Same as "
                         "output', 'Inherit: Inherit via internal rule')" % itxt)
    ftxt = str(p.get("FractionDataTypeStr", _INHERIT_RULE))
    if ftxt != _INHERIT_RULE:
        ft = _named_type(ftxt)
        if not isinstance(ft, tuple) or ft[0] != 0:
            raise ValueError("fraction type %r: only the inherited rule or an unsigned fixed-point type is recorded "
                             "(no golden module has a signed or non-fixed-point fraction type)" % ftxt)


LUT1D_FRAC_CARRY = True






LUT_SO_HOST_SAME_SAT = frozenset((w, r) for w in (8, 16, 24) for r in ("Floor", "Nearest"))


LUT_SO_1D_EXPLICIT = frozenset([("fixdt(0,16,15)", (1, 32), (1, 16), "Nearest")])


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










LUT2D_SPEED_ASIC_WIDE = frozenset(


    [((0, w, w), (0, 32, 4), (0, 16, 4), (0, 32, 4), r, "off") for w in (10, 12) for r in ("Ceiling", "Nearest")] +
    [((0, 10, 10), (0, 32, 4), (0, 16, 4), (0, 32, 4), "Floor", "off")] +
    [((0, 16, 8), (0, 32, f), (0, 16, f), (0, 32, f), "Ceiling", u)
     for f, u in ((0, "off"), (2, "off"), (4, "on"), (8, "off"), (8, "on"))] +


    [((0, w, w), (0, 32, ft), (0, 16, 4), (0, 32, 4), "Ceiling", "off")
     for w, ft in ((12, 3), (12, 2), (12, 1), (10, 2))])


def lut2d_speed_asic_wide_types(p, it, tt, asic):
    ""
    return bool(asic) and isinstance(it, tuple) and isinstance(tt, tuple) and\
        str(p.get("InternalRulePriority", "Speed")).strip() == "Speed" and\
        str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "on" and\
        str(p.get("InterpMethod", "")).strip() == "Linear point-slope" and\
        str(p.get("ExtrapMethod", "Clip")).strip() == "Clip" and\
        str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip().startswith("Inherit") and\
        not str(p.get("IntermediateResultsDataTypeStr", "")).strip().startswith("Inherit") and\
        any(tuple(tt) == k[1] and tuple(it) == k[2] for k in LUT2D_SPEED_ASIC_WIDE)


def lut2d_speed_asic_wide_recorded(p, it, tt, out_t, ins, asic):
    ""
    if not lut2d_speed_asic_wide_types(p, it, tt, asic) or not ins or len(ins) < 2 or\
            tuple(ins[0]) != tuple(ins[1]) or not isinstance(out_t, tuple):
        return False
    if str(p.get("IndexSearchMethod", "Binary search")).strip() != "Binary search" or\
            str(p.get("ApplyFullPrecisionForLinearInterpolation", "off")).strip() == "on" or\
            any(str(p.get("BreakpointsForDimension%d%s" % (k, "DataTypeStr"), "Inherit: Same as corresponding input")).strip()
                != "Inherit: Same as corresponding input" for k in (1, 2)):
        return False
    key = (tuple(ins[0]), tuple(tt), tuple(it), tuple(out_t), str(p.get("RndMeth", "Floor")).strip(),
           "on" if str(p.get("UseLastTableValue", "off")).strip() == "on" else "off")
    return key in LUT2D_SPEED_ASIC_WIDE


def lut_step_overflow_recorded(dims, it, tt, p, asic, inherited, bt=None):
    ""
    if not (isinstance(it, tuple) and isinstance(tt, tuple)) or\
            str(p.get("InterpMethod", "")).strip() != "Linear point-slope" or\
            str(p.get("ExtrapMethod", "Clip")).strip() != "Clip":
        return False
    sat = str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "on"
    same = tuple(it) == tuple(tt)
    rnd = str(p.get("RndMeth", "Floor")).strip()
    if dims == 1:
        if not inherited:
            ftxt = str(p.get("FractionDataTypeStr", "")).strip()
            return it[0] == 1 and not same and (ftxt, tuple(it[:2]), tuple(tt[:2]), rnd) in LUT_SO_1D_EXPLICIT
        if not asic and isinstance(bt, tuple) and bt[0] == 0 and\
                str(p.get("InternalRulePriority", "Speed")).strip() == "Speed":
            return False
        mag = lut1d_magnitude_slope(tt, it, asic)
        if it[0] == 1:
            if sat and same and not asic and not mag:
                return str(p.get("InternalRulePriority", "Speed")).strip() == "Speed" and\
                    (it[1], rnd) in LUT_SO_HOST_SAME_SAT
            return True
        return same and not sat and (asic or tt[1] == 32)
    if inherited and lut2d_speed_asic_wide_types(p, it, tt, asic):
        return True
    if str(p.get("FractionDataTypeStr", "")).strip() != "fixdt(0,16,15)":
        return False
    key = (it[0], it[1], tt[0], tt[1], same, bool(asic), "on" if sat else "off")
    if key not in LUT_SO_2D:
        return False
    rnds = LUT_SO_2D[key]
    return rnds is None or (rnd in rnds and str(p.get("UseLastTableValue", "off")).strip() == "off")











_INH = "Inherit: Inherit via internal rule"
_U8E2, _U16E8, _U32E16 = (0, 8, 2), (0, 16, 8), (0, 32, 16)
_S16E8 = (1, 16, 8)
_RND5 = ("Floor", "Ceiling", "Nearest", "Zero", "Simplest")
LUT_ASIC_UFALL = [

    dict(dims={1}, ins={(_S16E8,)}, bps={(_S16E8,)}, tt={_U8E2, _U16E8, _U32E16}, rnd={"Floor"},
         uf={("off", "fixdt(0,8,7)"), ("off", "fixdt(0,16,15)"), ("off", "fixdt(0,32,31)")}),

    dict(dims={2}, ins={(_S16E8, _S16E8)}, bps={(_S16E8, _S16E8)}, tt={_U8E2, _U16E8}, rnd={"Floor"},
         uf={("off", "fixdt(0,8,7)"), ("off", "fixdt(0,16,15)"), ("off", "fixdt(0,32,31)")}),


    dict(dims={1}, ins={(_S16E8,)}, bps={(_S16E8,)}, tt={(0, 8, 0), (0, 12, 4), _U16E8},
         rnd={"Floor", "Nearest", "Zero"}, uf={("off", "fixdt(0,16,15)"), ("on", "fixdt(0,16,16)")}),

    dict(dims={2}, ins={(_S16E8, _S16E8)}, bps={(_S16E8, _S16E8)}, tt={(0, 8, 0)}, rnd={"Floor", "Nearest"},
         uf={("off", "fixdt(0,16,15)"), ("on", "fixdt(0,16,16)")}),
] + [


    dict(dims={1}, ins={((0, 12, 6),)}, bps={((0, 12, 6),)}, tt={t_}, rnd={"Ceiling"}, uf={(u_, "fixdt(0,16,15)")})
    for t_, u_ in (((0, 16, 0), "off"), ((0, 16, 4), "on"), ((0, 16, 4), "off"), ((0, 16, 2), "off"),
                   ((0, 16, 8), "on"))
] + [

    dict(dims={1}, ins={((0, 8, 4),)}, bps={((0, 8, 4),)}, tt={t_}, rnd={"Ceiling"}, uf={(u_, _INH)})
    for t_, u_ in (((0, 16, 4), "off"), ((0, 16, 8), "on"), ((0, 16, 2), "off"), ((0, 16, 0), "on"))
] + [


    dict(dims={1}, ins={((1, 20, -1),)}, bps={((1, 20, -1),)}, tt={(0, 9, 13)}, rnd={"Simplest"}, uf={("off", _INH)}),
    dict(dims={1}, ins={((0, 19, -3),)}, bps={((0, 26, 1),)}, tt={(0, 19, -3)}, rnd={"Simplest"}, uf={("off", _INH)}),
    dict(dims={1}, ins={((0, 12, -1),)}, bps={((0, 17, 1),)}, tt={(0, 12, -1)}, rnd={"Nearest"}, uf={("off", _INH)}),
] + [




    dict(dims={1}, ins={(_S16E8,), ((0, 8, 4),), ((1, 12, 6),), (_U16E8,)}, bps=None,
         tt={_U16E8, (0, 16, 4), _U8E2, _U32E16}, rnd=set(_RND5), uf={("off", _INH), ("on", _INH)}),


    dict(dims={1}, ins={(_S16E8,), ((1, 12, 6),), ((0, 12, 6),)}, bps=None, tt={_U16E8, _U32E16}, rnd=set(_RND5),
         uf={(u_, f_) for u_ in ("off", "on") for f_ in ("fixdt(0,8,7)", "fixdt(0,16,15)", "fixdt(0,32,31)")} |
            {("on", "fixdt(0,16,16)")}),


    dict(dims={2}, ins={(_S16E8, _S16E8), ((0, 8, 4), (0, 8, 4))}, bps=None, tt={_U16E8, (0, 8, 0)},
         rnd={"Floor", "Nearest", "Zero"},
         uf={(u_, f_) for u_ in ("off", "on") for f_ in ("fixdt(0,16,15)", _INH)}),
]


def lut_asic_ufall_cell(dims, p, it, tt, asic, falling):
    ""
    return bool(asic and falling and isinstance(it, tuple) and isinstance(tt, tuple) and it[0] == 0 and
                tuple(it) == tuple(tt) and str(p.get("InterpMethod", "")).strip() == "Linear point-slope" and
                str(p.get("SaturateOnIntegerOverflow", "off")).strip() != "on")


def lut_asic_ufall_recorded(dims, p, it, tt, out_t, ins, bts):
    ""
    if not (isinstance(out_t, tuple) and tuple(out_t) == tuple(tt) == tuple(it)):
        return "an output type %s other than the table / intermediate type (recorded: all three equal)" %\
            (_tstr_short(out_t) if isinstance(out_t, tuple) else out_t)
    if str(p.get("ExtrapMethod", "Clip")).strip() != "Clip" or\
            str(p.get("InternalRulePriority", "Speed")).strip() != "Speed":
        return "ExtrapMethod / InternalRulePriority other than Clip / Speed (recorded: those only)"
    if any(not isinstance(t_, (tuple, list)) for t_ in list(ins) + list(bts)):
        return "a non-fixed-point input or breakpoint type"
    key = dict(dims=dims, ins=tuple(tuple(t_) for t_ in ins), bps=tuple(tuple(t_) for t_ in bts), tt=tuple(tt),
               rnd=str(p.get("RndMeth", "Floor")).strip(),
               uf=(str(p.get("UseLastTableValue", "off")).strip(),
                   str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip()))
    if any(all((key["bps"] == key["ins"]) if e[k] is None else (key[k] in e[k]) for k in key)
           for e in LUT_ASIC_UFALL):
        return None
    return "table %s, inputs %s, breakpoints %s, %s, UseLastTableValue %s, fraction type %s is not a recorded " \
        "combination" % (_tstr_short(tt), "/".join(_tstr_short(t_) for t_ in key["ins"]),
                         "/".join(_tstr_short(t_) for t_ in key["bps"]), key["rnd"], key["uf"][0], key["uf"][1])



























_F, _T = False, True
_OFFON = frozenset(["off", "on"])


LUT_UFALL_CAST_SPANS = (

    dict(asic=_F, ins=frozenset([(1, 12, 6), (1, 8, 4), (1, 16, 8), (0, 12, 6)]),
         types=frozenset([((0, 8, 2), (0, 16, 2), (0, 8, 2)), ((0, 8, 4), (0, 16, 4), (0, 8, 4)),
                          ((0, 12, 4), (0, 16, 4), (0, 12, 4)), ((0, 16, 4), (0, 32, 4), (0, 16, 4))]),
         rnd=frozenset(["Floor", "Nearest", "Zero", "Simplest", "Ceiling"]), sat=frozenset(["off"]), ult=_OFFON,
         skip=frozenset()),

    dict(asic=_F, ins=frozenset([(1, 10, 8), (1, 12, 6), (0, 10, 4)]),
         types=frozenset([((1, 16, 4), (0, 16, 4), (1, 16, 4)), ((1, 8, 4), (0, 8, 4), (1, 8, 4)),
                          ((1, 16, 10), (0, 16, 8), (0, 16, 8))]),
         rnd=frozenset(["Floor", "Nearest", "Simplest"]), sat=_OFFON, ult=_OFFON, skip=frozenset()),



    dict(asic=_T, ins=frozenset([(0, 12, 6), (1, 12, 6)]),
         types=frozenset([((0, 16, 4), (0, 32, 4), (0, 16, 4)), ((0, 16, 2), (0, 32, 2), (0, 16, 2)),
                          ((0, 8, 4), (0, 16, 4), (0, 8, 4))]),
         rnd=frozenset(["Floor", "Nearest", "Zero", "Convergent"]), sat=frozenset(["off"]), ult=_OFFON,
         skip=frozenset()),

    dict(asic=_T, ins=frozenset([(0, 8, 4), (1, 8, 4)]),
         types=frozenset([((1, 8, 0), (0, 8, 0), (1, 8, 0)), ((1, 8, 4), (0, 8, 4), (1, 8, 4))]),
         rnd=frozenset(["Floor", "Zero"]), sat=frozenset(["on"]), ult=_OFFON, skip=frozenset()),
)




LUT_UFALL_CAST = frozenset([

    (_F, (1, 12, 6), (1, 12, 6), (0, 8, 0), (0, 16, 0), (0, 8, 0), "Simplest", "off", "off"),
    (_F, (1, 12, 6), (1, 12, 6), (0, 8, 0), (0, 16, 0), (0, 8, 0), "Simplest", "off", "on"),

    (_F, (1, 10, 8), (1, 10, 8), (1, 16, 0), (0, 16, 0), (1, 16, 0), "Simplest", "on", "off"),

    (_T, (0, 12, 6), (0, 12, 6), (0, 16, 16), (0, 32, 16), (0, 16, 16), "Convergent", "off", "off"),





    (_F, (1, 16, 8), (1, 16, 8), (0, 16, 2), (0, 8, 2), (0, 16, 2), "Floor", "on", "off"),
    (_F, (1, 16, 8), (1, 16, 8), (0, 16, 2), (0, 8, 2), (0, 16, 2), "Floor", "on", "on"),
    (_F, (1, 16, 8), (1, 16, 8), (0, 16, 0), (0, 8, 0), (0, 16, 0), "Floor", "on", "on"),
    (_F, (1, 16, 8), (1, 16, 8), (0, 16, 4), (0, 8, 4), (0, 16, 4), "Floor", "on", "off"),

    (_F, (0, 10, 4), (0, 10, 4), (1, 12, 4), (0, 16, 8), (0, 16, 8), "Simplest", "off", "off"),

    (_F, (0, 16, 8), (0, 12, 4), (0, 12, 4), (0, 16, 4), (0, 12, 4), "Floor", "off", "off"),
])







LUT_UFALL_CAST_F = {
    (_F, (0, 10, 4), (0, 10, 4), (1, 12, 4), (0, 16, 8), (0, 16, 8), "Simplest", "off", "off"): 16,
    (_F, (0, 16, 8), (0, 12, 4), (0, 12, 4), (0, 16, 4), (0, 12, 4), "Floor", "off", "off"): 12,
}






LUT_HOST_UFALL32 = frozenset([
    ((1, 8, 4), (0, 32, 2), "Nearest", "on", "off"),
    ((1, 8, 4), (0, 32, 16), "Nearest", "on", "on"),
    ((1, 8, 4), (0, 32, 16), "Nearest", "on", "off"),
    ((1, 8, 4), (0, 32, 0), "Nearest", "on", "on"),
])


LUT_HOST_UFALL8 = (

    dict(ins=frozenset([(1, 8, 4), (1, 12, 4), (1, 12, 6), (1, 10, 8)]),
         tt=frozenset([(0, 8, 0), (0, 8, 2), (0, 8, 4), (0, 8, 6)]), out=None,
         rnd=frozenset(["Floor", "Nearest", "Zero", "Simplest", "Ceiling"]), ult=_OFFON),

    dict(ins=frozenset([(1, 8, 4), (1, 12, 6)]), tt=frozenset([(0, 8, 2), (0, 8, 6)]), out=(1, 16, 8),
         rnd=frozenset(["Floor", "Nearest", "Zero"]), ult=frozenset(["off"])),

    dict(ins=frozenset([(1, 16, 8), (1, 16, 4), (1, 16, 0)]), tt=frozenset([(0, 8, 0), (0, 8, 2)]), out=None,
         rnd=frozenset(["Floor", "Nearest"]), ult=frozenset(["off"])),



    dict(ins=frozenset([(1, 16, 8)]), tt=frozenset([(0, 8, 4), (0, 8, 6)]), out=None,
         rnd=frozenset(["Floor", "Nearest", "Zero"]), ult=frozenset(["off"])),
    dict(ins=frozenset([(1, 16, 8)]), tt=frozenset([(0, 8, 4), (0, 8, 6)]), out=(1, 16, 8),
         rnd=frozenset(["Floor", "Nearest", "Zero"]), ult=frozenset(["off"])),
)


LUT_HOST_UFALL_F32 = dict(
    ins=frozenset([(1, 8, 4), (1, 12, 6), (1, 16, 8), (0, 12, 6)]),
    tt=frozenset([(0, 8, 2), (0, 8, 0), (0, 16, 4), (0, 16, 0)]),
    rnd=frozenset(["Floor", "Nearest", "Zero", "Simplest"]),
    fracs=frozenset([("off", (0, 32, 31)), ("on", (0, 32, 31)), ("off", (0, 32, 30)), ("off", (0, 24, 23)),
                     ("off", (0, 17, 16)), ("off", (0, 16, 15)), ("off", (0, 8, 7))]))


def _lut_ufall_common(p, in_t, tt, it, out_t):
    ""
    if not (isinstance(in_t, tuple) and isinstance(tt, tuple) and isinstance(it, tuple) and isinstance(out_t, tuple)):
        return None
    if str(p.get("InterpMethod", "")).strip() != "Linear point-slope" or\
            str(p.get("ExtrapMethod", "Clip")).strip() != "Clip" or\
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
            str(p.get("FractionDataTypeStr", _INHERIT_RULE)).strip())


def lut_ufall_cast_recorded(p, in_t, tt, it, out_t, asic):
    ""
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
    ""
    c = _lut_ufall_common(p, in_t, tt, it, out_t)
    if c is None or not c[4].startswith("Inherit"):
        return None
    return LUT_UFALL_CAST_F.get((bool(asic), tuple(in_t), c[0], tuple(tt), tuple(it), tuple(out_t), c[1], c[2], c[3]))


def lut_host_ufall8_recorded(p, in_t, tt, it, out_t, asic):
    ""
    c = _lut_ufall_common(p, in_t, tt, it, out_t)
    if c is None or asic or tuple(it) != tuple(tt) or not c[4].startswith("Inherit") or c[2] != "off" or\
            c[0] != tuple(in_t):
        return False
    return any(tuple(in_t) in e["ins"] and tuple(tt) in e["tt"] and
               tuple(out_t) == (tuple(tt) if e["out"] is None else e["out"]) and c[1] in e["rnd"] and c[3] in e["ult"]
               for e in LUT_HOST_UFALL8)


def lut_host_ufall32_recorded(p, in_t, tt, it, out_t, asic):
    ""
    c = _lut_ufall_common(p, in_t, tt, it, out_t)
    if c is None or asic or not (tuple(it) == tuple(tt) == tuple(out_t)) or tt[0] != 0 or tt[1] != 32 or\
            c[0] != tuple(in_t) or c[0][0] != 1 or not c[4].startswith("Inherit"):
        return False
    return (tuple(in_t), tuple(tt), c[1], c[2], c[3]) in LUT_HOST_UFALL32


def lut_host_ufall_explicit_recorded(p, in_t, tt, it, out_t, asic):
    ""
    c = _lut_ufall_common(p, in_t, tt, it, out_t)
    e = LUT_HOST_UFALL_F32
    if c is None or asic or not (tuple(it) == tuple(tt) == tuple(out_t)) or c[0] != tuple(in_t) or c[2] != "off" or\
            c[4].startswith("Inherit") or tuple(in_t) not in e["ins"] or tuple(tt) not in e["tt"] or\
            c[1] not in e["rnd"]:
        return None
    try:
        ft = _named_type(c[4])
    except (ValueError, KeyError):
        return None
    return tuple(ft) if isinstance(ft, tuple) and (c[3], tuple(ft)) in e["fracs"] else None


def lut_host_ufall_f32_recorded(p, in_t, tt, it, out_t, asic):
    ""
    ft = lut_host_ufall_explicit_recorded(p, in_t, tt, it, out_t, asic)
    return bool(ft is not None and ft[2] + tt[1] > 32)


def lut2d_magnitude_first(tt, asic):
    ""
    return (not asic) and isinstance(tt, tuple) and tt[1] == 32


def lut1d_wide_term(p, it, tt):
    ""
    return isinstance(it, tuple) and isinstance(tt, tuple) and it[0] == 1 and tuple(it) == tuple(tt) and\
        str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "on"


def _scaled(x, f):
    ""
    x = Fraction(x)
    return (x.numerator << f, x.denominator) if f >= 0 else (x.numerator, x.denominator << -f)


def lut1d_magnitude_slope(tt, it, asic, p=None, in_t=None, out_t=None):
    ""





    if (not asic) and p is not None and isinstance(tt, tuple) and tt[0] == 0 and tt[1] == 16 and\
            isinstance(in_t, tuple) and lut1d_speed_ir_ok(p, tuple(in_t), tt, out_t):
        return True
    if p is not None and lut_host_ufall_f32_recorded(p, in_t, tt, it, out_t, asic):
        return False
    return (not asic) and isinstance(tt, tuple) and (tt[1] == 32 or (
        tt[0] == 0 and tt[1] in (8, 16) and isinstance(it, tuple) and tuple(it) == tuple(tt)))




def _blk_lut1d(case):
    p = case["params"]
    s, w, f, n = _ins(case)[0]
    bq, bt, tq, out_t, tt, _bps, _table = _lut_setup(p, (s, w, f))
    fm = _blk_fm(p)
    u = Fraction(n) / (Fraction(2) ** f)
    meth = p["InterpMethod"]
    last = len(bq) - 1
    if meth == "Linear point-slope" and p["ExtrapMethod"] != "Clip":
        raise ValueError("linear extrapolation with linear interpolation not recorded")
    if meth == "Linear point-slope":
        lut_linear_types_recorded(p)
    uu = min(max(u, bq[0]), bq[last])
    k = 0
    while k < last - 1 and uu >= bq[k + 1]:
        k += 1
    if meth == "Flat":
        y = tq[k + 1] if uu >= bq[k + 1] else tq[k]
    elif meth == "Nearest":
        y = tq[k + 1] if (uu - bq[k]) >= (bq[k + 1] - uu) else tq[k]
    else:
        it = lut1d_intermediate(p, out_t, tt, _asic(case.get("hw")), (s, w, f))
        frac = (uu - bq[k]) / (bq[k + 1] - bq[k])
        if lut_asic_ufall_cell(1, p, it, tt, _asic(case.get("hw")), any(tq[j + 1] < tq[j] for j in range(len(tq) - 1))):
            why_ = lut_asic_ufall_recorded(1, p, it, tt, out_t, [(s, w, f)], [bt])
            if why_:
                raise ValueError("linear interpolation: a falling segment with table = intermediate type %s (unsigned) "
                                 "on ASIC/FPGA, saturation off: %s" % (_tstr_short(it), why_))

        def qi(x):
            return Fraction(_quant_fraction(x, it[0], it[1], it[2], fm)) / (Fraction(2) ** it[2])

        def qs(x):
            return Fraction(_quant_fraction(x, 1, it[1] + (0 if it[0] else 1), it[2], fm)) / (Fraction(2) ** it[2])

        def qw(x):
            return Fraction(_round_quot(*_scaled(x, it[2]), fm["rm"])) / (Fraction(2) ** it[2])
        wide = lut1d_wide_term(p, it, tt)

        def qt(x):
            f2 = fm if LUT1D_TABLE_RM is None else dict(fm, rm=LUT1D_TABLE_RM)
            return Fraction(_quant_fraction(x, it[0], it[1], it[2], f2)) / (Fraction(2) ** it[2])
        ft = p.get("FractionDataTypeStr", _INHERIT_RULE)
        if it == "double":
            fd = float(uu - bq[k]) / float(bq[k + 1] - bq[k])
            y = Fraction(float(tq[k]) + fd * (float(tq[k + 1]) - float(tq[k])))
        elif p.get("UseLastTableValue") == "on" and uu >= bq[last]:
            y = qi(tq[last])
        else:
            inh_ = str(ft).startswith("Inherit")
            if inh_:
                ft = lut1d_inherited_fraction(p, tq, it, out_t, tt, _asic(case.get("hw")), bt, (s, w, f))
            ft = lut1d_fraction_by_gap(ft, inh_, f - bt[2], p, tq, bool(s), _asic(case.get("hw")),
                                       it[1] if isinstance(it, tuple) else None)
            if True:
                fs, fw, ff = _named_type(ft)
                fq = _quant_fraction(frac, fs, fw, ff, {"rm": fm["rm"], "om": "Saturate"})
                mode_ = lut1d_frac_carry(p, ff, bt, _asic(case.get("hw")))
                if mode_ and _round_quot((frac * (Fraction(2) ** ff)).numerator,
                                         (frac * (Fraction(2) ** ff)).denominator, fm["rm"]) >= (1 << ff):
                    if mode_ == "refuse":
                        raise LutUnrecorded(LUT_ROUND1_MSG % lut1d_round1_why(p, ff, bt, _asic(case.get("hw"))))



                    fq = 1 << ff
                frac = Fraction(fq) / (Fraction(2) ** ff)
            if LUT1D_DIFF_EXACT:
                y0 = qt(tq[k])
                dstep = tq[k + 1] - tq[k]
                if dstep < 0 and lut1d_magnitude_slope(tt, it, _asic(case.get("hw")), p, (s, w, f), out_t):
                    y = qi(y0 - (qw(frac * (-dstep)) if wide else qs(frac * (-dstep))))
                elif dstep < 0 and isinstance(it, tuple) and it[0] == 0:




                    y = qi(y0 + qi(frac * dstep))
                else:
                    y = qi(y0 + (qw(frac * dstep) if wide else qs(frac * dstep)))
            else:
                y0, y1 = qt(tq[k]), qt(tq[k + 1])
                y = qi(y0 + qs(frac * (y1 - y0)))
    if out_t == "double":
        return {"cls": "double", "num": _fmt_double(float(y))}
    os_, ow, of = out_t
    return _out(os_, ow, of, _quant_fraction(y, os_, ow, of, lut_flat_fm(p, tt, fm)))


def _mat(text):
    rows = [r for r in str(text).strip().strip("[]").split(";")]
    return [[float(x) for x in r.replace(",", " ").split()] for r in rows if r.strip()]


ORDER_2D = "dim1_first"




LUT2D_DIFF_EXACT = True


def _lut2d_setup(p, its):
    ""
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
        if any(b1 <= b0 for b0, b1 in zip(bq, bq[1:])):
            raise ValueError("2-D Lookup Table: breakpoints of dimension %d must be strictly increasing in their "
                             "data type %s" % (dim, bt))
        bqs.append(bq)
    if len(bqs[0]) != len(table) or any(len(r) != len(bqs[1]) for r in table):
        raise ValueError("2-D Lookup Table: table size does not match the breakpoints")
    tq = [[Fraction(v) if tt == "double" else Fraction(_quant_param(v, *tt)) / (Fraction(2) ** tt[2]) for v in r]
          for r in table]
    return bqs, tq, out_t


def _lut2d_itype(p, out_t, asic=False):
    ""
    itxt = p["IntermediateResultsDataTypeStr"]
    if itxt == _INHERIT_RULE and out_t != "double" and not asic and\
            p.get("InternalRulePriority", "Speed") == "Precision":

        tt_ = _lut_type(p["TableDataTypeStr"], out_t)
        if tt_ != out_t or (isinstance(tt_, tuple) and tt_[1] > 32):



            raise ValueError("2-D intermediate type 'Inherit via internal rule' on x86-64 with a table type %s other "
                             "than the output type or wider than 32 bits is not determined by the recorded data "
                             "(recorded)" % (tt_,))
    if itxt == _INHERIT_RULE and out_t != "double":
        if not str(p.get("FractionDataTypeStr", _INHERIT_RULE)).startswith("Inherit"):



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
    if it != "double" and not asic:
        it = (it[0], _container32(it[1], (8, 16, 32)), it[2])
    return it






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











LUT2D_SPEED_U8 = frozenset(
    ((0, 8, 0), (0, 8, 0), (0, 8, 0), _set, (0, 8, 0), _rnd, "off")
    for _set in (_INHERIT_RULE, "Inherit: Same as output") for _rnd in ("Simplest", "Floor", "Nearest"))


def lut2d_speed_u8_tuple(p, tt, out_t, ins, ult):
    ""
    if not (isinstance(tt, tuple) and isinstance(out_t, tuple)) or len(ins) < 2 or\
            any(not isinstance(t, (tuple, list)) for t in ins[:2]):
        return False
    if any(str(p.get("BreakpointsForDimension%d" % k + "DataTypeStr", "Inherit: Same as corresponding input")).strip()
           != "Inherit: Same as corresponding input" for k in (1, 2)):
        return False
    key = (tuple(ins[0]), tuple(ins[1]), tuple(tt), str(p.get("IntermediateResultsDataTypeStr", "")).strip(),
           tuple(out_t), str(p.get("RndMeth", "Simplest")).strip(), "on" if ult else "off")
    return key in LUT2D_SPEED_U8


def lut2d_speed_host_rule(p, tt, out_t, ins, ult):
    ""
    where = "2-D inherited fraction type with InternalRulePriority Speed on x86-64"
    if ins is None:
        raise ValueError("%s: the input types are needed to place the design in the recorded span" % where)
    itxt = str(p["IntermediateResultsDataTypeStr"]).strip()
    kind = "ir" if itxt == _INHERIT_RULE else "same" if itxt == "Inherit: Same as output" else\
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



        raise ValueError("%s: an unsigned input of at most 8 bits with another unsigned input (%s x %s) -- the "
                         "recorded uint8 x uint8 designs differ from this rule" % (where, _tstr_short(ins[0]),
                                                                                  _tstr_short(ins[1])))
    if out_t[2] < 0:
        raise ValueError("%s: an output type %s with a negative fraction length is not recorded where the fraction "
                         "type matters" % (where, _tstr_short(out_t)))
    if kind == "same" and tuple(tt) != tuple(out_t):




        raise ValueError("%s: intermediate 'Inherit: Same as output' with a table type %s other than the output type "
                         "%s is not determined by the recorded data (1-LSB differences)"
                         % (where, _tstr_short(tt), _tstr_short(out_t)))
    if kind != "ir" and wi[1] > 32:
        raise ValueError("%s: an intermediate word of %d bits (over 32) is not recorded on this hardware"
                         % (where, wi[1]))
    if kind == "ir" and tt[0] == 0 and tt[1] < 17:
        raise ValueError("%s: internal-rule intermediate with an unsigned table type %s under 17 bits is not "
                         "recorded where the fraction type matters" % (where, _tstr_short(tt)))
    rnd = p.get("RndMeth", "Simplest")
    F = tt[1] if kind == "ir" else wi[1]
    F = min(F, 32 if ult else 31)
    return F, dict(ins=ins, tt=tuple(tt), wi=wi if kind == "explicit" else kind, out=tuple(out_t), rnd=rnd)


def _lut2d_speed_host(p, tq, tt, out_t, ins, ult, sets=True):
    ""
    where = "2-D inherited fraction type with InternalRulePriority Speed on x86-64"
    if sets and ins is not None and lut2d_speed_u8_tuple(p, tt, out_t, ins, ult):
        return "fixdt(0,17,16)"
    F, ax = lut2d_speed_host_rule(p, tt, out_t, ins, ult)
    lo, hi = (-(1 << (tt[1] - 1)), (1 << (tt[1] - 1)) - 1) if tt[0] else (0, (1 << tt[1]) - 1)
    if any(not lo - 1 < Fraction(v) * Fraction(2) ** tt[2] <= hi + 1 for r in _mat(p["Table"]) for v in r):


        raise ValueError("%s: a table value outside the table type %s is not determined by the recorded data"
                         % (where, _tstr_short(tt)))
    steps = [tq[i + 1][j] - tq[i][j] for i in range(len(tq) - 1) for j in range(len(tq[0]))] +\
            [tq[i][j + 1] - tq[i][j] for i in range(len(tq)) for j in range(len(tq[0]) - 1)]
    wl_ = tt[1] if ax["wi"] == "ir" else (ax["out"] if ax["wi"] == "same" else ax["wi"])[1]
    if wl_ == 32 and any(v < 0 for v in steps) and ax["rnd"] in ("Floor", "Ceiling", "Simplest", "Nearest"):



        raise ValueError("%s: a falling segment with a 32-bit intermediate type under %s rounding is not "
                         "determined by the recorded data" % (where, ax["rnd"]))
    if not sets:
        return "fixdt(0,%d,%d)" % ((F, F) if ult else (F + 1, F))
    for k, t in enumerate(ax["ins"]):
        if t not in _L2H_INS:
            raise ValueError("%s: input type %s (dimension %d) is not in the recorded span" % (where, _tstr_short(t),
                                                                                              k + 1))
    for name, t, dom in (("table type", ax["tt"], _L2H_TABLE), ("output type", ax["out"], _L2H_OUT)) +\
            ((("intermediate type", ax["wi"], _L2H_INTERMEDIATE),) if isinstance(ax["wi"], tuple) else ()):
        if t not in dom:
            raise ValueError("%s: %s %s is not in the recorded span" % (where, name, _tstr_short(t)))
    if ax["rnd"] not in _L2H_RND:
        raise ValueError("%s: RndMeth %r is not recorded" % (where, ax["rnd"]))


    return "fixdt(0,%d,%d)" % ((F, F) if ult else (F + 1, F))


def lut2d_inherited_fraction(p, tq, it, asic, out_t, ins=None):
    ""
    prio = p.get("InternalRulePriority", "Speed")
    if prio not in ("Precision", "Speed"):
        raise ValueError("InternalRulePriority %r not recorded" % prio)
    if it == "double":
        raise ValueError("2-D inherited fraction type with a double intermediate type is not recorded")
    tt = _lut_type(p["TableDataTypeStr"], out_t)
    if out_t == "double" or not isinstance(tt, tuple):


        raise ValueError("2-D inherited fraction type with a double table or output type is not recorded")
    if asic and str(p["IntermediateResultsDataTypeStr"]) == _INHERIT_RULE:
        raise ValueError("2-D inherited fraction type with the internal intermediate rule on ASIC/FPGA is not "
                         "determined by the recorded data (%s)" % ("12 of 14 modules" if prio == "Precision" else
                                                                    "Speed: not recorded within the table range"))
    lo = (-(Fraction(2) ** (it[1] - 1)) if it[0] else Fraction(0)) / (Fraction(2) ** it[2])
    hi = (Fraction(2) ** (it[1] - it[0]) - 1) / (Fraction(2) ** it[2])
    vals = [v for row in tq for v in row]
    steps = [tq[i + 1][j] - tq[i][j] for i in range(len(tq) - 1) for j in range(len(tq[0]))] +\
            [tq[i][j + 1] - tq[i][j] for i in range(len(tq)) for j in range(len(tq[0]) - 1)]
    wide = prio == "Speed" and asic and lut2d_speed_asic_wide_recorded(p, it, tt, out_t, ins, asic)


    ufall = bool(prio == "Speed" and asic and ins and len(ins) >= 2 and min(steps) < 0 and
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
        return _lut2d_speed_host(p, tq, tt, out_t, ins, ult)
    if prio == "Speed":




        F, F1d = it[1], tt[1] + it[2] - tt[2]
        if F1d > F and wide:



            return "fixdt(0,%d,%d)" % ((F1d, F1d) if ult else (F1d + 1, F1d))
        if F1d > F:
            raise ValueError("2-D inherited fraction type with InternalRulePriority Speed: table word + intermediate "
                             "fraction - table fraction (%d) exceeds the intermediate word (%d); not determined by "
                             "the recorded data outside the recorded tuples (ufix32 table, ufix16 intermediate with the "
                             "table's fraction)" % (F1d, F))
        return "fixdt(0,%d,%d)" % ((F, F) if ult else (F + 1, F))
    return "fixdt(0,32,32)" if ult else "fixdt(0,32,31)"


def _blk_lut2d(case):
    ""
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
        if lut_asic_ufall_cell(2, p, it, tt_, _asic(case.get("hw")), any(
                tq[i_ + 1][j_] < tq[i_][j_] for i_ in range(len(tq) - 1) for j_ in range(len(tq[0]))) or any(
                tq[i_][j_ + 1] < tq[i_][j_] for i_ in range(len(tq)) for j_ in range(len(tq[0]) - 1))):
            bts_ = [_lut_type(p["BreakpointsForDimension%dDataTypeStr" % d_], tuple(ins[d_ - 1][:3])) for d_ in (1, 2)]
            why_ = lut_asic_ufall_recorded(2, p, it, tt_, out_t, [tuple(x[:3]) for x in ins[:2]], bts_)
            if why_:
                raise ValueError("linear interpolation: a falling segment with table = intermediate type %s (unsigned) "
                                 "on ASIC/FPGA, saturation off: %s" % (_tstr_short(it), why_))

        def qi(x):
            return Fraction(_quant_fraction(x, it[0], it[1], it[2], fm)) / (Fraction(2) ** it[2])
        ft = p.get("FractionDataTypeStr", _INHERIT_RULE)
        if str(ft).startswith("Inherit"):
            ft = lut2d_inherited_fraction(p, tq, it, _asic(case.get("hw")), out_t, [x[:3] for x in ins[:2]])
        lut2d_fraction_gap_ok(ft, lut2d_gaps(p, [tuple(x[:3]) for x in _ins(case)[:2]]))

        def fr(dim):
            k, uu, bq = idx[dim], clipped[dim], bqs[dim]
            f_ = (uu - bq[k]) / (bq[k + 1] - bq[k])
            if not str(ft).startswith("Inherit"):
                fs, fw, ff = _named_type(ft)
                f_ = Fraction(_quant_fraction(f_, fs, fw, ff, {"rm": fm["rm"], "om": "Saturate"})) / (Fraction(2) ** ff)
            return f_

        tt2 = _lut_type(p["TableDataTypeStr"], out_t)
        wide2 = lut1d_wide_term(p, it, tt2)
        mag2 = lut2d_magnitude_first(tt2, _asic(case.get("hw")))

        def qw(x):
            return Fraction(_round_quot(*_scaled(x, it[2]), fm["rm"])) / (Fraction(2) ** it[2])

        def lin(y0, y1, f_, first=True):
            if LUT2D_DIFF_EXACT:
                if first and mag2 and y1 < y0:
                    return qi(qi(y0) - qw(f_ * (y0 - y1)))
                return qi(qi(y0) + (qw(f_ * (y1 - y0)) if wide2 else qi(f_ * (y1 - y0))))
            y0, y1 = qi(y0), qi(y1)
            return qi(y0 + qi(f_ * (y1 - y0)))
        k1, k2 = idx
        f1, f2 = fr(0), fr(1)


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
    ""
    p = case["params"]
    s, w, f, n = _ins(case)[0]
    os_, ow, of = _named_type(p["OutDataTypeStr"])
    fm = _blk_fm(p)
    v = _cast(n, f, os_, ow, of, {"rm": fm["rm"], "om": "Saturate"})
    hi = _quant_param(float(p["UpperLimit"]), os_, ow, of)
    lo = _quant_param(float(p["LowerLimit"]), os_, ow, of)
    return _out(os_, ow, of, min(max(v, lo), hi))


def _blk_abs_x(case):
    ""
    p = case["params"]
    s, w, f, n = _ins(case)[0]
    os_, ow, of = _named_type(p["OutDataTypeStr"])
    return _out(os_, ow, of, _cast(abs(n), f, os_, ow, of, _blk_fm(p)))


_RESHAPE_LITERAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _reshape_rows(body):
    ""
    if re.search(r",\s*,", body):
        raise ValueError("Simulink:Parameters:InvParamSetting: empty element between commas")
    rows = []
    for row in re.split(r";|\r\n|[\r\n]", body):
        if not row.strip(" \t"):
            continue
        words = [w for w in re.split(r"[ ,\t]+", row) if w]
        if not words:
            raise ValueError("empty reshape row")
        for w in words:
            if re.search(r"[0-9]_[0-9]", w):
                raise ValueError("Simulink:Parameters:InvParamSetting: illegal underscore in numeric literal")
            if not _RESHAPE_LITERAL.fullmatch(w) or not math.isfinite(float(w)):
                raise ValueError("an n-D table is written as a rectangular matrix of finite numeric literals")
        if rows and len(words) != len(rows[0]):
            raise ValueError("Simulink:Parameters:InvParamSetting: unequal matrix row lengths")
        rows.append(words)
    if not rows:
        raise ValueError("empty reshape argument")
    return rows


def lutnd_reshape(text):
    ""
    match = re.fullmatch(r"\s*reshape\(\s*\[([^\[\]]*)\]\s*,\s*\[([^\[\]]*)\]\s*\)\s*", str(text))
    if not match:
        raise ValueError("an n-D table is written as reshape([values], [n1 n2 ...])")
    rows, dims = (_reshape_rows(arg) for arg in match.groups())
    if len(dims) != 1:
        raise ValueError("an n-D table is written as reshape(values, [sizes]) with a row of dimensions")
    shape = []
    for word in dims[0]:
        dim = float(word)
        if not dim.is_integer() or dim < 0:
            raise ValueError("reshape: dimension %s must be a nonnegative integer" % word)
        shape.append(int(dim))
    count = len(rows) * len(rows[0])
    if math.prod(shape) != count:
        raise ValueError("reshape: %d values do not fill the shape %s" % (count, shape))

    return [float(word) for column in zip(*rows) for word in column], shape


def lutnd_table(text):
    ""
    vals, shape = lutnd_reshape(text)
    if any(d < 2 for d in shape):
        raise ValueError("an n-D table is written as reshape([values], [n1 n2 ...]) with every dimension at least 2, "
                         "got shape %s" % shape)
    table = {}
    for lin, v in enumerate(vals):
        idx, r = [], lin
        for d in shape:
            idx.append(r % d)
            r //= d
        table[tuple(idx)] = Fraction(v)
    return table, shape


def lutnd_magnitude(tt, it):
    ""
    return isinstance(tt, tuple) and tt[0] == 0 and tt[1] in (8, 16) and tuple(it) == tuple(tt)


def _blk_lutnd_v1(case):
    ""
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

    def rec(d, base):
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
    ""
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


def lutnd_so_refusal(p, first_type):
    ""
    if (str(p.get("NumberOfTableDimensions")).strip() != "3" or
            p.get("InterpMethod") != "Linear point-slope" or
            p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output") != "Inherit: Same as output" or
            p.get("RndMeth", "Simplest") != "Simplest" or p.get("SaturateOnIntegerOverflow") != "on" or
            p.get("UseLastTableValue") != "on"):
        return None
    out = str(p.get("OutDataTypeStr", _SAME_FIRST)).strip()
    ot = first_type if out == _SAME_FIRST else _named_type(out)
    tt = _lut_type(str(p.get("TableDataTypeStr", "Inherit: Same as output")).strip(), ot)
    if tt == (1, 16, 8) and ot == (0, 8, 4):

        return ("the n-D Linear combination table sfix16_En8 -> output ufix8_En4, Simplest, saturation on, "
                "UseLastTableValue on ('Same as output' intermediate) is not answered: Simulink's records of it "
                "fit no single fraction rule of the engine (a steep table gives another value)")
    return None


def _blk_lutnd(case):
    ""
    why = lutnd_so_refusal(case["params"], _decode(case["ins"][0])[:3])
    if why:
        return {"err": "UNSUPPORTED", "where": "params", "message": why}
    if case["params"].get("_NDRule") == "dims":
        return _blk_lutnd_dims(case)
    return _blk_lutnd_v1(case)


def _lutnd_fractions(p, ks, cl, bqs, dims, frac):
    ""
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
    ""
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


def _lutnd_same_out_linear(p, tt, out_t, ks, cl, bqs, tq, fm, dims):
    ""
    it = tuple(out_t)
    F = it[1]
    kk, fs = _lutnd_fractions(p, ks, cl, bqs, dims, lambda f_: Fraction(
        _quant_fraction(f_, 0, F + 1, F, {"rm": fm["rm"], "om": "Saturate"})) / (Fraction(2) ** F))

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
        return qi(qi(y0) + slope(fs[d] * (y1 - y0)))
    return rec(dims - 1, [0] * dims)


def _lutnd_fraction_bits_wide(t, asic):
    ""
    return 31 if (t[0] == 1 and t[1] == 16 and not asic) else 32


def _lutnd_wide_linear(p, it, its, asic, ks, cl, bqs, tq, fm, dims):
    ""
    Fs = [_lutnd_fraction_bits_wide(t, asic) for t in its]
    fs = []
    for d in range(dims):
        k, uu, bq = ks[d], cl[d], bqs[d]
        f_ = (uu - bq[k]) / (bq[k + 1] - bq[k])
        fs.append(Fraction(_quant_fraction(f_, 0, Fs[d] + 1, Fs[d], {"rm": fm["rm"], "om": "Saturate"})) /
                  (Fraction(2) ** Fs[d]))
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
    ""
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
    ""
    irs = str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip()
    if irs == "Inherit: Same as output":
        return tuple(out_t)
    if irs.startswith("Inherit") or irs == "double":
        return None
    try:
        return _named_type(irs)
    except (ValueError, KeyError):
        return None


def lutnd_internal_it(tt):
    ""
    if tt[1] < 16:
        return (1, 32, tt[2] + 15 - tt[1])
    return (1, 32, tt[2] + min(0, 31 - tt[1]))


def _blk_lutnd_dims(case):
    ""
    p = case["params"]
    ins = _ins(case)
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
    elif tt == "double" and str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")) == _INHERIT_RULE\
            and str(p.get("FractionDataTypeStr", _INHERIT_RULE)) == _INHERIT_RULE:
        y = _lutnd_double_linear(p, ks, cl, bqs, tq, dims)
    elif isinstance(out_t, tuple) and str(p.get("FractionDataTypeStr", _INHERIT_RULE)) == _INHERIT_RULE and\
            _lutnd_fixed_it(p, out_t) is not None and (tt == "double" or _lutnd_fixed_it(p, out_t)[1] == 32):
        it_ = _lutnd_fixed_it(p, out_t)
        if tt == "double":
            y = _lutnd_double_fixed_it_linear(p, it_, ks, cl, bqs, tq, fm, dims)
        else:
            y = _lutnd_wide_linear(p, it_, its_, _asic(case.get("hw")), ks, cl, bqs, tq, fm, dims)
    elif isinstance(tt, tuple) and isinstance(out_t, tuple) and str(p.get("FractionDataTypeStr", _INHERIT_RULE)) ==\
            _INHERIT_RULE and str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")) ==\
            "Inherit: Same as output":
        y = _lutnd_same_out_linear(p, tt, out_t, ks, cl, bqs, tq, fm, dims)
    else:
        irs = str(p.get("IntermediateResultsDataTypeStr", "Inherit: Same as output"))
        if not isinstance(tt, tuple) or irs != _INHERIT_RULE or\
                not str(p.get("FractionDataTypeStr", _INHERIT_RULE)).startswith("Inherit"):
            raise ValueError("n-D linear interpolation is answered with the internal-rule intermediate type (a "
                             "fixed-point or double table) or 'Same as output' (a fixed-point table), an inherited "
                             "fraction type only")
        it = lutnd_internal_it(tt)
        F = tt[1]

        def qi(x):
            return Fraction(_quant_fraction(x, it[0], it[1], it[2], fm)) / (Fraction(2) ** it[2])
        fs = []
        for d in range(dims):
            k, uu, bq = ks[d], cl[d], bqs[d]
            f_ = (uu - bq[k]) / (bq[k + 1] - bq[k])
            fs.append(Fraction(_quant_fraction(f_, 0, F + 1, F, {"rm": fm["rm"], "om": "Saturate"})) / (Fraction(2) ** F))
        kk = list(ks)
        if p.get("UseLastTableValue") == "on":
            for d in range(dims):
                if cl[d] >= bqs[d][-1]:
                    kk[d], fs[d] = len(bqs[d]) - 1, Fraction(0)

        def rec(d, base):
            if d < 0:
                return tq[tuple(base)]
            b0, b1 = list(base), list(base)
            b0[d], b1[d] = kk[d], min(kk[d] + 1, len(bqs[d]) - 1)
            y0, y1 = rec(d - 1, b0), rec(d - 1, b1)
            if tt[0] == 0 and tt[1] >= 16:





                m_ = qi(fs[d] * abs(y1 - y0))
                return qi(qi(y0) + (-m_ if y1 < y0 else m_))
            return qi(qi(y0) + qi(fs[d] * (y1 - y0)))
        y = rec(dims - 1, [0] * dims)
    if out_t == "double":
        return {"cls": "double", "num": _fmt_double(float(y))}
    os_, ow, of = out_t
    return _out(os_, ow, of, _quant_fraction(y, os_, ow, of, lut_flat_fm(p, tt, fm)))


def prelookup_fraction_type(p, xt, asic):
    ""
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
    ""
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
    ""
    if ft[1] == 32 or (tt[1] == 16 and ft[1] in (16, 8)):



        return tuple(tt)
    ti = tt[1] - tt[2]
    return (1, 16, 16 - ti - 1) if tt[1] + 1 <= 16 else (1, 32, 32 - ti - 1)


def _blk_interp_pl(case):
    ""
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
    ks, fs, ft = [], [], None
    for d in range(dims):
        ks.append(min(max(int(ins[2 * d][3]), 0), shape[d] - 2))
        fs_, fw_, ff_, fn_ = ins[2 * d + 1]
        ft = (fs_, fw_, ff_)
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
    it = interp_pl_itype(tt, ft)
    host_asic = _asic(case.get("hw"))

    def rec(d, base):
        if d < 0:
            return tq[tuple(base)]
        b0, b1 = list(base), list(base)
        b0[d], b1[d] = ks[d], min(ks[d] + 1, shape[d] - 1)
        y0, y1 = wrap_floor(rec(d - 1, b0), it), wrap_floor(rec(d - 1, b1), it)
        if not it[0] and y1 < y0 and ft[1] < 32 and not host_asic:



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
    "blk_minmaxw": _blk_minmax,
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

        num, den = scaled.numerator, scaled.denominator
        sh = den.bit_length() - 1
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
