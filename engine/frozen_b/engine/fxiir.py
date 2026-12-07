import json
import math
import os
import re
from fractions import Fraction

TYPES = ("DiscreteFilter", "DiscreteTransferFcn")
TYPE_KEYS = ("StateDataTypeStr", "NumCoefDataTypeStr", "DenCoefDataTypeStr", "NumProductDataTypeStr",
             "DenProductDataTypeStr", "NumAccumDataTypeStr", "DenAccumDataTypeStr", "MultiplicandDataTypeStr",
             "OutDataTypeStr")
PARAMS = ("Numerator", "Denominator", "InitialStates", "InitialDenominatorStates", "FilterStructure", "a0EqualsOne",
          "RndMeth", "SaturateOnIntegerOverflow", "SampleTime", "NumeratorSource", "DenominatorSource",
          "InitialStatesSource", "InputProcessing", "ExternalReset", "LockScale", "NumCoefMin", "NumCoefMax",
          "DenCoefMin", "DenCoefMax", "OutMin", "OutMax") + TYPE_KEYS

DEFAULTS = {"Numerator": "[1]", "Denominator": "[1 0.5]", "InitialStates": "0", "InitialDenominatorStates": "0",
            "FilterStructure": "Direct form II", "a0EqualsOne": "off", "RndMeth": "Floor",
            "SaturateOnIntegerOverflow": "off", "SampleTime": "-1", "NumeratorSource": "Dialog",
            "DenominatorSource": "Dialog", "InitialStatesSource": "Dialog",
            "InputProcessing": "Elements as channels (sample based)", "ExternalReset": "None", "LockScale": "off",
            "StateDataTypeStr": "Inherit: Same as input", "MultiplicandDataTypeStr": "Inherit: Same as input",
            "NumCoefDataTypeStr": "Inherit: Inherit via internal rule",
            "DenCoefDataTypeStr": "Inherit: Inherit via internal rule",
            "NumProductDataTypeStr": "Inherit: Inherit via internal rule",
            "DenProductDataTypeStr": "Inherit: Inherit via internal rule",
            "NumAccumDataTypeStr": "Inherit: Inherit via internal rule",
            "DenAccumDataTypeStr": "Inherit: Inherit via internal rule",
            "OutDataTypeStr": "Inherit: Inherit via internal rule", "NumCoefMin": "[]", "NumCoefMax": "[]",
            "DenCoefMin": "[]", "DenCoefMax": "[]", "OutMin": "[]", "OutMax": "[]"}
INTERNAL = "\x1d"
_FIX = re.compile(r"^fixdt\(\s*([01])\s*,\s*(\d+)\s*,\s*(-?\d+)\s*\)$")


def has(spec):
    return any(isinstance(b, dict) and b.get("type") in TYPES + ("BiquadFilter",)
               for b in (spec.get("blocks") or {}).values())


def _refuse(where, msg, code="UNSUPPORTED"):
    import fxgraph_lib as G
    raise G.GraphError(code, where, msg)


def _numeric_rows(text, where):
    import fxnum
    raw = str(text)
    if "reshape" in raw or ":" in raw:
        _refuse(where, "reshape and range expressions are not supported for filter parameters")
    value = fxnum.canonical(raw, "any")
    if isinstance(value, fxnum.NumError):
        message = value.message
        if value.code == "BAD_PARAM":
            message = "Simulink:Parameters:InvParamSetting: " + message
            if re.search(r"(?<=[0-9])_[0-9]", raw):
                message += " (Simulink:Parameters:BlkParamEvalErr / MATLAB:m_illegal_character)"
        _refuse(where, message, value.code)
    body = value[1:-1] if value.startswith("[") else value
    rows = [row.split() for row in body.split(";")]
    if not rows[0]:
        _refuse(where, "a nonempty numeric value is required", "BAD_PARAM")
    try:
        return [[Fraction(float(word)) for word in row] for row in rows]
    except (ValueError, OverflowError):
        _refuse(where, "only finite real filter parameters are supported")


def _vals(text, where):
    rows = _numeric_rows(text, where)
    if len(rows) == 1:
        return rows[0]
    if where.rsplit(".", 1)[-1] in ("Numerator", "Denominator"):
        _refuse(where, "Simulink:blocks:FilterCoefMustBeRowVector: a coefficient row is required", "BAD_PARAM")
    _refuse(where, "only scalars and row vectors are supported for this filter parameter")


def _check_parameter_values(block, where):
    if block["type"] == "BiquadFilter":
        if "BiQuadCoeffs" in block:
            _bq_rows(block["BiQuadCoeffs"], where + ".BiQuadCoeffs")
        keys = ("ScaleValues", "IC")
    else:
        keys = ("Numerator", "Denominator", "InitialStates", "InitialDenominatorStates")
    for key in keys:
        if key in block:
            _vals(block[key], where + "." + key)


def _quant(v, t):
    s, w, f = t
    q = v * Fraction(2) ** f
    n = (q + Fraction(1, 2)).numerator // (q + Fraction(1, 2)).denominator
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    return Fraction(min(max(n, lo), hi)) / Fraction(2) ** f


def coef_fl(vals, wl):
    import fxcore as fc
    return min(fc.gain_param_fl(v, 1, wl, False) for v in vals)


def _lit(v):
    return repr(float(v)) if v.denominator & (v.denominator - 1) == 0 else str(v)




WHY_BIQUAD = "rounded to the type's precision (the Biquad Filter gives no precision-loss warning)"


def coef_note(notes, loc, written, used, t, why_round="rounded to the type's precision"):
    import fxgraph_lib as G


    written, used = Fraction(float(written)), Fraction(used)
    if used == written:
        return
    s_, w_, f_ = t
    lo, hi = (-(1 << (w_ - 1)), (1 << (w_ - 1)) - 1) if s_ else (0, (1 << w_) - 1)
    x = written * Fraction(2) ** f_
    notes[loc] = {"written": G._fmt_num(written), "type": G._tstr(tuple(t)), "used": G._fmt_num(used),
                  "why": "saturated to the type's bound" if x < lo or x > hi else why_round}


def elem_loc(where, key, j, n):
    return "%s.%s" % (where, key) if n == 1 else "%s.%s[%d]" % (where, key, j + 1)


def _with_notes(spec, notes):
    import parameter_bounds
    return dict(spec, **{parameter_bounds.NOTES_KEY: notes}) if notes else spec


def rewrite(spec, info):
    spec = bq_rewrite(spec, info)
    return _rewrite(spec, info)


DFIIT = "Direct form II transposed"


def structure_why(t, st, allowed):
    if t == "DiscreteTransferFcn" and st == DFIIT:
        return "DiscreteTransferFcn FilterStructure %r: Simulink rejects it (unsupportedStructure: the transfer " \
            "function's structure must be 'Direct form II')" % st
    if t == "DiscreteFilter" and st == "Direct form I transposed":
        return "DiscreteFilter FilterStructure %r: Simulink runs it (two state " \
            "vectors), its arithmetic is not modelled; this configuration is not supported yet (not verified against MATLAB) " \
            "(answered: %s)" % (st, ", ".join(allowed))
    return "%s FilterStructure %r: answered for %s" % (t, st, ", ".join(allowed))


def _rewrite(spec, info):
    import fxgraph_lib as G
    import parameter_bounds
    blocks = dict(spec["blocks"])
    lines = [dict(ln) for ln in spec.get("lines", [])]
    pnotes = dict(spec.get(parameter_bounds.NOTES_KEY) or {})
    for n in [n for n, b in blocks.items() if isinstance(b, dict) and b.get("type") in TYPES]:
        b = blocks[n]
        t = b["type"]
        where = "design.blocks." + n
        _check_parameter_values(b, where)
        unknown = sorted(set(b) - {"type", "_Pat", "_InCls"} - set(PARAMS))
        if unknown:
            _refuse(where + "." + unknown[0], "unknown parameter %s for %s" % (unknown[0], t), "BAD_PARAM")
        p = dict(DEFAULTS, **{k: str(v) for k, v in b.items() if k != "type"})
        for k, v in (("NumeratorSource", "Dialog"), ("DenominatorSource", "Dialog"), ("InitialStatesSource", "Dialog"),
                     ("InputProcessing", "Elements as channels (sample based)"), ("ExternalReset", "None"),
                     ("SampleTime", "-1"), ("a0EqualsOne", "off"), ("LockScale", "off")):
            if p[k].strip() != v:
                _refuse(where + "." + k, "%s %s %r: only %r is supported" % (t, k, p[k], v))
        for k in ("NumCoefMin", "NumCoefMax", "DenCoefMin", "DenCoefMax", "OutMin", "OutMax"):
            if p[k].strip() not in ("[]", ""):
                _refuse(where + "." + k, "%s %s: design minimum / maximum values are not supported" % (t, k))
        ty = {}
        for k in TYPE_KEYS:
            m = _FIX.match(p[k].strip())
            if not m:
                _refuse(where + "." + k, "%s %s %r: an explicit fixdt or the library's %r is answered"
                    % (t, k, p[k], DEFAULTS[k]))
            ty[k] = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            if k == "StateDataTypeStr" and ty[k] == XT_UNSIGNED_STATE and\
                    p["FilterStructure"].strip() == "Direct form II":
                _refuse(where + "." + k, ('%s Direct form II with the unsigned state %s: Simulink '
                    'rejects it (Simulink:Parameters:InvParamSetting / '
                    'UdtEvalsToUnsupportedFixdtSignMode); write a signed state type') % (t, p[k].strip()), "PORT_TYPE_INVALID")
            if not ty[k][0] or not 2 <= ty[k][1] <= 64:
                _refuse(where + "." + k, "%s %s %r: signed types of 2 .. 64 bits are supported" % (t, k, p[k]))
        rm = p["RndMeth"].strip()




        if rm not in ("Floor", "Nearest", "Zero") and not (rm == "Convergent" and b.get("_InCls") in ("dtw", "dfw", "xt",
                                                                                             "dfii")) and\
                not (b.get("_InCls") == "dfiit" and rm in DFIIT_RND_ALL):
            _refuse(where + ".RndMeth", "%s RndMeth %r: Floor, Nearest and Zero are supported" % (t, rm))
        sat = p["SaturateOnIntegerOverflow"].strip()
        if sat not in ("on", "off"):
            _refuse(where + ".SaturateOnIntegerOverflow", "on or off", "BAD_PARAM")
        st = p["FilterStructure"].strip()
        allowed = ("Direct form II",) if t == "DiscreteTransferFcn" else\
            ("Direct form II", "Direct form I", "Direct form II transposed")
        if st not in allowed:
            _refuse(where + ".FilterStructure", structure_why(t, st, allowed),
                    "BAD_PARAM" if t == "DiscreteTransferFcn" and st == DFIIT else "UNSUPPORTED")
        pat = b.get("_Pat") or next((k for k, v in REC_EXPLICIT.items() if all(ty[k_] == v[k_] for k_ in _K)), None)
        if pat is None:
            _refuse(where, ('%s with the explicit internal types %s: only the three supported type sets '
                'were answered (for example, State fixdt(1,24,16), coefficients fixdt(1,16,14), '
                'products fixdt(1,32,26), accumulators fixdt(1,40,26), multiplicand fixdt(1,24,16), '
                'output fixdt(1,16,10); another MATLAB result used State fixdt(1,24,18), '
                'coefficients fixdt(1,16,14) / fixdt(1,16,13), products and accumulators '
                'fixdt(1,32,24), output fixdt(1,16,12)); this configuration is not supported yet (not verified against MATLAB)') % (t, ", ".join("%s %s" % (k, p[k]) for k in _K)))
        cls_all = (b.get("_InCls") or ("dense" if pat == "dense" else "old")).split("+")

        cls_ok = [c for c in cls_all if (t, st, pat, c) in REC_PATTERNS or (c == "dfii" and st == "Direct form II") or
                  (c == "dfiit" and t == "DiscreteFilter" and st == DFIIT)]
        cls = cls_ok[0] if cls_ok else cls_all[0]
        if not cls_ok:

            _refuse(where, "%s %s with %s on a %s input: not among the combinations supported for this input class, "
                    "so not answered; this configuration is not supported yet (not verified against MATLAB)"
                    % (t, st, _pat_text(pat), "small (8 / 10 / 12-bit dense map)" if cls == "dense" else "12 .. 16-bit"))
        if pat in ("dense", "inherited+prod") or cls == "dense":

            if rm != "Floor" or sat != "off":
                _refuse(where + ".RndMeth", "%s with %s: supported with RndMeth Floor and SaturateOnIntegerOverflow off "
                        "only; this configuration is not supported yet (not verified against MATLAB)" % (t, _pat_text(pat)))


        for key, tk in (("Numerator", "NumCoefDataTypeStr"), ("Denominator", "DenCoefDataTypeStr")):
            for v in _vals(p[key], where + "." + key):
                G._param_overflow(float(v), ty[tk], where + "." + key, "%s %s: %s in %s" % (t, n, key, tk),
                                  mode=G.PARAM_OVERFLOW_DEFAULT)
        for key in ("Numerator", "Denominator"):
            if len(_vals(p[key], where + "." + key)) > REC_MAX_COEFS and cls not in ("dfii", "dfiit"):
                _refuse(where + "." + key, ('%s with %d coefficients in %s: up to %d were '
                    'supported; this configuration is not supported yet (not verified against MATLAB)') % (t, len(_vals(p[key], where + "." + key)),
                                                                          key, REC_MAX_COEFS))
        num = [_quant(v, ty["NumCoefDataTypeStr"]) for v in _vals(p["Numerator"], where + ".Numerator")]
        den = [_quant(v, ty["DenCoefDataTypeStr"]) for v in _vals(p["Denominator"], where + ".Denominator")]
        for key, tk, used in (("Numerator", "NumCoefDataTypeStr", num), ("Denominator", "DenCoefDataTypeStr", den)):
            raw = _vals(p[key], where + "." + key)
            for j, (v, q) in enumerate(zip(raw, used)):
                coef_note(pnotes, elem_loc(where, key, j, len(raw)), v, q, ty[tk])
        if t == "DiscreteTransferFcn":
            if len(num) > len(den):
                _refuse(where + ".Numerator", "the numerator's order must not exceed the denominator's (Simulink: "
                        "denOrderGTEnumOrder)", "BAD_PARAM")
            num = [Fraction(0)] * (len(den) - len(num)) + num
        if den[0] not in (1, 2):


            _refuse(where + ".Denominator", "%s with a leading denominator coefficient %s (after quantisation to "
                    "DenCoefDataTypeStr): a0 = 1 and a0 = 2 are supported"
                    "; this configuration is not supported yet (not verified against MATLAB), or divide the coefficients by a0" % (t, _lit(den[0])))
        if len(_vals(p["Numerator"], where + ".Numerator")) == 1 and len(_vals(p["Denominator"], where +
                                                                               ".Denominator")) == 1:

            _refuse(where, "%s without delays (one numerator and one denominator coefficient): not supported yet "
                    "(use a Gain)" % t)
        ic = _vals(p["InitialStates"], where + ".InitialStates")
        cls_ic = [c for c in cls_ok if (t, st, pat, c) in REC_IC_NONZERO]
        if ic and len(ic) == 1 and ic[0] != 0 and cls_ic:
            cls = cls_ic[0]
        elif ic and len(ic) == 1 and ic[0] != 0:

            _refuse(where + ".InitialStates", "%s %s with InitialStates %s and %s: a non-zero initial state was "
                    "supported only in other combinations; this configuration is not supported yet (not verified against MATLAB)"
                    % (t, st, _lit(ic[0]), _pat_text(pat)))
        dic = _vals(p["InitialDenominatorStates"], where + ".InitialDenominatorStates")
        if len(ic) != 1 or len(dic) != 1 or dic[0] != 0:
            _refuse(where + ".InitialStates", "%s initial states: a scalar InitialStates and "
                    "InitialDenominatorStates 0 are supported" % t)
        src = [ln for ln in lines if ln.get("dst") == n]
        if len(src) != 1 or int(src[0].get("dport", 1)) != 1:
            _refuse(where, "%s takes exactly one input" % t, "BAD_CONNECTION")
        x = (src[0]["src"], int(src[0].get("sport", 1)))
        info.setdefault("iir_inputs", []).append((n, x))
        info.setdefault("iir_class", {})[n] = cls
        info.setdefault("iir_type", {})[n] = (t, st, pat)

        info.setdefault("iir_a0_ic", {})[n] = (
            den[0], ic[0], ty["StateDataTypeStr"], ty["OutDataTypeStr"] if pat == "inherited+out" else None, rm, sat,
            len(_vals(p["Numerator"], where + ".Numerator")), len(_vals(p["Denominator"], where + ".Denominator")))


        R = {"RndMeth": "Floor" if cls == "dfiit" and rm == "Simplest" else rm, "SaturateOnIntegerOverflow": sat}
        fx = lambda k: "fixdt(%d,%d,%d)" % ty[k]
        new, nl = {}, []
        pre = INTERNAL + n + "/"

        def w(s_, d, dp=1):
            nl.append(dict({"src": s_[0] if isinstance(s_, tuple) else s_, "dst": d, "dport": dp},
                           **({"sport": s_[1]} if isinstance(s_, tuple) and s_[1] != 1 else {})))

        def gain(tag, k_coef, k_prod, v, inp):
            nm = pre + tag
            new[nm] = dict({"type": "Gain", "Gain": _lit(v), "ParamDataTypeStr": fx(k_coef), "OutDataTypeStr": fx(k_prod)}, **R)
            w(inp, nm)
            return nm

        def total(tag, signs, ins, k_acc, out_t):
            nm = pre + tag
            new[nm] = dict({"type": "Sum", "Inputs": signs, "AccumDataTypeStr": fx(k_acc), "OutDataTypeStr": out_t}, **R)
            for j, s_ in enumerate(ins):
                w(s_, nm, j + 1)
            return nm

        def delay(tag, inp, ic_=Fraction(0)):
            nm = pre + tag
            new[nm] = {"type": "UnitDelay", "InitialCondition": _lit(ic_)}
            w(inp, nm)
            return nm

        def conv(nm, k, inp):
            new[nm] = dict({"type": "DataTypeConversion", "OutDataTypeStr": fx(k) if k in ty else k}, **R)
            w(inp, nm)
            return nm

        def norm(nm, k, inp):
            if den[0] == 1:
                return conv(nm, k, inp)
            new[nm] = dict({"type": "Gain", "Gain": _lit(1 / den[0]), "ParamDataTypeStr": "fixdt(1,2,1)",
                            "OutDataTypeStr": fx(k) if k in ty else k}, **R)
            w(inp, nm)
            return nm

        L = max(len(num), len(den)) - 1
        num_ = num + [Fraction(0)] * (L + 1 - len(num))
        den_ = den + [Fraction(0)] * (L + 1 - len(den))
        if st == "Direct form II":

            wsum = pre + "wsum"
            w0 = pre + "w0"
            ws = [w0]
            for k in range(1, L + 1):
                ws.append(delay("w%d" % k, ws[-1], ic[0]))
            dterms = [x] + [gain("a%d" % k, "DenCoefDataTypeStr", "DenProductDataTypeStr", den_[k], ws[k])
                            for k in range(1, L + 1) if den_[k] != 0]
            total("wsum", "+" + "-" * (len(dterms) - 1), dterms, "DenAccumDataTypeStr", fx("DenAccumDataTypeStr"))
            norm(w0, "StateDataTypeStr", wsum)
            nterms = [gain("b%d" % k, "NumCoefDataTypeStr", "NumProductDataTypeStr", num_[k], ws[k])
                      for k in range(L + 1) if num_[k] != 0]
            if not nterms:
                _refuse(where + ".Numerator", ('an all-zero numerator: Simulink runs it (output '
                    '0), its output type is not supported yet -- not answered'))
            total("ysum", "+" * len(nterms), nterms, "NumAccumDataTypeStr", fx("NumAccumDataTypeStr"))
            conv(n, "OutDataTypeStr", pre + "ysum")
        elif st == "Direct form I":
            xs = [x]
            for k in range(1, len(num)):
                xs.append(delay("x%d" % k, xs[-1], ic[0]))
            nterms = [gain("b%d" % k, "NumCoefDataTypeStr", "NumProductDataTypeStr", num[k], xs[k])
                      for k in range(len(num)) if num[k] != 0]
            if not nterms:
                _refuse(where + ".Numerator", ('an all-zero numerator: Simulink runs it (output '
                    '0), its output type is not supported yet -- not answered'))
            total("vsum", "+" * len(nterms), nterms, "NumAccumDataTypeStr", fx("NumAccumDataTypeStr"))
            ys = [n]
            for k in range(1, len(den)):
                ys.append(delay("y%d" % k, ys[-1], dic[0]))
            dterms = [pre + "vsum"] + [gain("a%d" % k, "DenCoefDataTypeStr", "DenProductDataTypeStr", den[k], ys[k])
                                       for k in range(1, len(den)) if den[k] != 0]
            total("ysum", "+" + "-" * (len(dterms) - 1), dterms, "DenAccumDataTypeStr", fx("DenAccumDataTypeStr"))
            norm(n, "OutDataTypeStr", pre + "ysum")
        else:

            s_in = {}
            for k in range(L, 0, -1):
                terms, signs = [gain("b%d" % k, "NumCoefDataTypeStr", "NumProductDataTypeStr", num_[k], x)], "+"
                if k < L:
                    terms.append(pre + "s%d" % (k + 1))
                    signs += "+"
                terms.append(gain("a%d" % k, "DenCoefDataTypeStr", "DenProductDataTypeStr", den_[k], n))
                signs += "-"
                total("t%d" % k, signs, terms, "DenAccumDataTypeStr", fx("DenAccumDataTypeStr"))
                conv(pre + "c%d" % k, "StateDataTypeStr", pre + "t%d" % k)
                s_in[k] = delay("s%d" % k, pre + "c%d" % k, ic[0])
            terms = [gain("b0", "NumCoefDataTypeStr", "NumProductDataTypeStr", num_[0], x)]
            if L:
                terms.append(pre + "s1")
            total("ysum", "+" * len(terms), terms, "NumAccumDataTypeStr", fx("NumAccumDataTypeStr"))
            norm(n, "OutDataTypeStr", pre + "ysum")
        lines = [ln for ln in lines if ln.get("dst") != n] + nl
        blocks.pop(n)
        blocks.update(new)
    return _with_notes(dict(spec, blocks=blocks, lines=lines), pnotes)





REC_IN_WL, REC_IN_FL, REC_MAX_COEFS, REC_MAX_SECTIONS = (12, 16), (8, 14), 4, 2



_K = ("StateDataTypeStr", "NumCoefDataTypeStr", "DenCoefDataTypeStr", "NumProductDataTypeStr", "DenProductDataTypeStr",
      "NumAccumDataTypeStr", "DenAccumDataTypeStr", "MultiplicandDataTypeStr", "OutDataTypeStr")
REC_EXPLICIT = {"wide": dict(zip(_K, ((1, 24, 16), (1, 16, 14), (1, 16, 14), (1, 32, 26), (1, 32, 26), (1, 40, 26),
                                      (1, 40, 26), (1, 24, 16), (1, 16, 10)))),
                "narrow": dict(zip(_K, ((1, 12, 8), (1, 10, 8), (1, 10, 8), (1, 20, 12), (1, 20, 12), (1, 20, 12),
                                        (1, 20, 12), (1, 12, 8), (1, 12, 8))))}
REC_INHERITED_OUT = (1, 16, 10)


REC_DENSE_IN = ((1, 8, 6), (1, 10, 8), (1, 12, 10))


_G105_KEYS = ("NumProductDataTypeStr", "DenProductDataTypeStr", "NumAccumDataTypeStr", "DenAccumDataTypeStr")
REC_G105 = (dict(zip(_G105_KEYS + ("StateDataTypeStr", "OutDataTypeStr"), ["fixdt(1,32,28)"] * 6)),
            dict(zip(_G105_KEYS, ("fixdt(1,32,28)", "fixdt(1,32,28)", "fixdt(1,40,28)", "fixdt(1,40,28)"))),
            dict(zip(_G105_KEYS, ("fixdt(1,24,20)", "fixdt(1,24,20)", "fixdt(1,32,20)", "fixdt(1,32,20)"))))
REC_G105_IN = ((1, 16, 14), (1, 16, 8))




REC_KP_IN = ((1, 32, 16), (1, 24, 12), (1, 18, 9), (1, 20, 16), (1, 8, 0), (1, 16, 15))
REC_KP_OUT = ((1, 32, 24), (1, 24, 16))



REC_DFI_PAIRS = {(i, o) for i in REC_KP_IN for o in REC_KP_OUT} |\
    {(i, o) for i in ((1, 8, 6), (1, 10, 8), (1, 12, 10), (1, 16, 15), (1, 16, 8), (1, 24, 12))
     for o in ((1, 16, 10), (1, 16, 12), (1, 24, 16), (1, 32, 24))}
REC_DFI_IN = {i for i, _ in REC_DFI_PAIRS}




REC_DFI_COEFS = {((0.0675, 0.135, 0.0675), (1.0, -1.143, 0.4128)), ((0.2929, 0.5858, 0.2929), (1.0, 0.0, 0.1716)),
                 ((0.25, 0.25), (1.0, -0.5)), ((0.2929, 0.5858, 0.2929), (1.0, -0.4, 0.1716))}



KP_MAX_TAPS, KP_MAX_NUM, KP_MAX_DEN = 3, 0.6, 1.15





KP_COEF_SETS = {((0.0675, 0.135, 0.0675), (1.0, -1.143, 0.4128)), ((0.2929, 0.5858, 0.2929), (1.0, 0.0, 0.1716)),
                ((0.25, 0.25), (1.0, -0.5))}
KP_BQ_SETS = {((0.0675, 0.135, 0.0675), (1.0, -1.143, 0.4128)), ((0.2929, 0.5858, 0.2929), (1.0, 0.0, 0.1716)),
              ((0.25, 0.25, 0.0), (1.0, -0.5, 0.0))}


def _strip0(v):
    v = list(v)
    while len(v) > 1 and v[-1] == 0:
        v.pop()
    return tuple(float(x) for x in v)


def kp_coverage(num, den, where, sets=KP_COEF_SETS):
    if len(num) > KP_MAX_TAPS or len(den) > KP_MAX_TAPS or max(abs(v) for v in num) > KP_MAX_NUM or\
            (len(den) > 1 and max(abs(v) for v in den[1:]) > KP_MAX_DEN):
        _refuse(where, "a filter on this input type is supported with first / second "
                "order sections, numerator magnitudes up to %s and denominator coefficients up to %s only; other "
                "coefficients are not supported yet" % (KP_MAX_NUM, KP_MAX_DEN))


    if sets is not None and (tuple(float(x) for x in num), tuple(float(x) for x in den)) not in set(sets):
        _refuse(where, "a filter on this input type is supported with three coefficient "
                "sets only (%s): the inherited coefficient types follow the values, other sets inside that envelope "
                "differ; other coefficients are not "
                "supported yet" % "; ".join("%s / %s" % (list(a_), list(b_)) for a_, b_ in sorted(sets)))
REC_EXPLICIT["dense"] = dict(zip(_K, ((1, 24, 18), (1, 16, 14), (1, 16, 13), (1, 32, 24), (1, 32, 24), (1, 32, 24),
                                      (1, 32, 24), (1, 24, 18), (1, 16, 12))))
REC_DENSE_OUT, REC_DENSE_PROD = (1, 16, 12), (1, 24, 18)



_DFS = (("DiscreteFilter", "Direct form II"), ("DiscreteTransferFcn", "Direct form II"))
_DFT = (("DiscreteFilter", "Direct form I"), ("DiscreteFilter", "Direct form II transposed"))
REC_PATTERNS = ({(t, st, p_, "old") for t, st in _DFS + _DFT for p_ in ("wide", "narrow")} |
                {(t, st, p_, "old") for t, st in _DFS for p_ in ("inherited", "inherited+out")} |
                {(t, st, p_, "dense") for t, st in _DFS for p_ in ("inherited", "inherited+out", "inherited+prod",
                                                                    "dense")} |
                {(t, st, p_, "dense") for t, st in _DFT for p_ in ("inherited+prod", "dense")} |
                {("DiscreteFilter", st, "g105", "g105") for st in ("Direct form II", "Direct form I",
                                                                    "Direct form II transposed")} |
                {(t, st, p_, "kp") for t, st in _DFS for p_ in ("inherited", "inherited+out")} |
                {(t, st, p_, "iw") for t, st in _DFS for p_ in ("inherited", "inherited+out")} |
                {("DiscreteFilter", "Direct form I", "inherited+out", "iw")} |
                {("DiscreteTransferFcn", "Direct form II", p_, "dtw") for p_ in ("inherited", "inherited+out")} |
                {(t, "Direct form II", "xt", "xt") for t in TYPES} |
                {("DiscreteFilter", "Direct form I", "inherited+out", "dfi"),
                 ("DiscreteTransferFcn", "Direct form II", "inherited+out", "dfi")} |
                {("DiscreteFilter", "Direct form I", "inherited+out", "dfw")})
REC_IC_NONZERO = {("DiscreteFilter", "Direct form I", "wide", "old"),
                  ("DiscreteFilter", "Direct form II transposed", "narrow", "old"),
                  ("DiscreteFilter", "Direct form II", "inherited+out", "old"),
                  ("DiscreteTransferFcn", "Direct form II", "wide", "old"),
                  ("DiscreteTransferFcn", "Direct form II", "narrow", "old"),
                  ("DiscreteTransferFcn", "Direct form II", "inherited", "old"),
                  ("DiscreteTransferFcn", "Direct form II", "inherited+out", "old")} |\
    {x for x in REC_PATTERNS if x[3] == "dense"}








A0_TWO_CELLS = {
    ("DiscreteFilter", "inherited", (1, 16, 14), None, False): False,
    ("DiscreteFilter", "inherited", (1, 16, 14), None, True): False,
    ("DiscreteFilter", "inherited", (1, 16, 8), None, False): False,
    ("DiscreteFilter", "inherited", (1, 12, 10), None, False): True,
    ("DiscreteTransferFcn", "inherited", (1, 16, 14), None, False): False,
    ("DiscreteTransferFcn", "inherited", (1, 16, 8), None, False): False,
    ("DiscreteTransferFcn", "inherited", (1, 12, 10), None, False): True,
    ("DiscreteTransferFcn", "inherited+out", (1, 12, 8), (1, 16, 10), False): False}
A0_TWO_MAX_COEFS = 3


def a0_ic_reason(info, n, cls, t_in, asic):
    import fxgraph_lib as G
    a0, ic, t_st, tout, rm, sat, nn, nd = info.get("iir_a0_ic", {}).get(n) or (1, 0, None, None, "", "", 0, 0)
    t, st, pat = (info.get("iir_type", {}).get(n) or (None, None, None))
    if a0 != 2 or cls == "xt":
        return None
    rec = "a0 = 2 is supported with RndMeth Floor, saturation off and 2 or 3 coefficients, in the dense class " \
        "(inputs fixdt(1,8,6), fixdt(1,10,8), fixdt(1,12,10)) and, for Direct form II " \
        "with every internal type inherited, in the cells %s; this configuration is not supported yet (not verified against MATLAB), or divide the " \
        "coefficients by a0" % "; ".join("%s %s on %s%s%s" % (
            b_, p_, G._tstr(i_), " into %s" % G._tstr(o_) if o_ else "", " (ASIC / FPGA)" if a_ else "")
            for (b_, p_, i_, o_, a_) in sorted(A0_TWO_CELLS, key=str))
    if rm != "Floor" or sat != "off" or max(nn, nd) > A0_TWO_MAX_COEFS:
        return "Denominator", "%s %s with a0 = 2, RndMeth %s, saturation %s and %d / %d coefficients: %s" % (
            t, st, rm, sat, nn, nd, rec)
    if cls == "dense" and not asic:
        return None
    cell = (t, pat, t_in, tout, asic)
    if cls != "old" or st != "Direct form II" or cell not in A0_TWO_CELLS:
        return "Denominator", "%s %s with a0 = 2 (%s on a %s input%s%s): not supported yet -- %s" % (
            t, st, _pat_text(pat), G._tstr(t_in), " into %s" % G._tstr(tout) if tout else "",
            ", ASIC / FPGA" if asic else "", rec)
    if ic != 0 and not A0_TWO_CELLS[cell]:
        return "InitialStates", "%s %s with a0 = 2 and InitialStates %s on a %s input: this cell is supported with " \
            "a0 = 2 and InitialStates 0 only (a0 = 2 with a non-zero initial state: InitialStates 0.5 on the dense " \
            "inputs); this configuration is not supported yet (not verified against MATLAB)" % (t, st, _lit(ic), G._tstr(t_in))
    return None


_IW = _IW_BITS = None


def iw_domain():
    global _IW, _IW_BITS
    if _IW is None:
        d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "iir_wide_domain.json")))
        _IW = {(c[0], c[1], tuple(c[2]), tuple(c[3]) if c[3] else None, bool(c[4])) for c in d["cells"]}
        _IW_BITS = {k: {g: set(v) for g, v in gv.items()} for k, gv in d["coef_int_bits"].items()}
    return _IW


def iw_coef_ok(block, st, num_t, den_t):
    iw_domain()
    r = _IW_BITS.get("%s|%s" % (block, st), {})
    return num_t[1] - num_t[2] in r.get("num", ()) and den_t[1] - den_t[2] in r.get("den", ())


_DTW = None


def dtw_domain():
    global _DTW
    if _DTW is None:
        d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dtf_wide_domain.json")))
        _DTW = {(tuple(c["cell"][0]), tuple(c["cell"][1]) if c["cell"][1] else None, bool(c["cell"][2]), c["cell"][3],
                 c["cell"][4]): {"counts": {tuple(x) for x in c["counts"]}, "num_bits": set(c["num_bits"]),
                                 "den_bits": set(c["den_bits"]),
                                 "shapes": {tuple(x) for x in c.get("shapes", [])}} for c in d["cells"]}
    return _DTW


def dtw_reason(t_in, tout_given, asic, rm, sat, num, den, tnc, tdc):
    c = dtw_domain().get((tuple(t_in), tout_given, bool(asic), rm, sat))
    if c is None:
        return "this (input, output, hardware, RndMeth, saturation) cell was not supported yet"
    if (len(num), len(den)) not in c["counts"]:
        return "%d numerator / %d denominator coefficients: supported in this cell with %s" % (
            len(num), len(den), ", ".join("%d / %d" % x for x in sorted(c["counts"])))
    if (len(num), len(den), tnc[1] - tnc[2], tdc[1] - tdc[2]) not in c["shapes"]:

        return "%d / %d coefficients with %d / %d integer bits (numerator / denominator): not supported yet together in " \
            "this cell (supported: %s)" % (len(num), len(den), tnc[1] - tnc[2], tdc[1] - tdc[2],
                                          ", ".join("%d/%d %d/%d" % x for x in sorted(c["shapes"])))
    if tnc[1] - tnc[2] not in c["num_bits"] or tdc[1] - tdc[2] not in c["den_bits"]:
        return "coefficient types with %d / %d integer bits (numerator / denominator): supported in this cell with " \
            "%s / %s" % (tnc[1] - tnc[2], tdc[1] - tdc[2], sorted(c["num_bits"]), sorted(c["den_bits"]))
    if den[0] != 1:
        return "a0 = %s after quantisation: a0 = 1 is supported in this class" % _lit(den[0])
    w_, f_ = t_in[1], t_in[2]
    top = Fraction(2) ** (w_ - 1 - f_)

    def acc_t(tc, n_terms):
        pw = tc[1] + w_
        tp = (pw, tc[2] + f_) if asic else (32 if pw <= 32 else 64, tc[2] + f_)
        return (tp[0] + (n_terms - 1).bit_length(), tp[1]) if asic else (32 if tp[0] <= 32 else 64, tp[1])
    for nm, acc, bound, n_t in (("numerator", acc_t(tnc, len(num)), sum(abs(v) for v in num) * top, len(num)),
                                ("denominator", acc_t(tdc, len(den)), top + sum(abs(v) for v in den[1:]) * top,
                                 len(den))):
        lsb = Fraction(2) ** -acc[1]
        if nm == "denominator" and not asic and sat == "off":
            continue
        if bound + (n_t + 1) * lsb >= Fraction(2) ** (acc[0] - 1 - acc[1]):
            return "the %s accumulator (%d bits, %d fraction) can overflow with these coefficients: an " \
                "accumulator overflow is not witnessed in this class" % (nm, acc[0], acc[1])
    return None


_DFW = _DFW_IN = None


def dfw_domain():
    global _DFW, _DFW_IN
    if _DFW is None:
        d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dfi_wide_domain.json")))
        _DFW_IN = {tuple(t) for t in d["inputs"]}
        _DFW = {(tuple(c["cell"][0]), tuple(c["cell"][1]), bool(c["cell"][2]), c["cell"][3], c["cell"][4]):
                {tuple(s["shape"]): {"num_ovf": s["num_ovf"], "den_ovf": s["den_ovf"]} for s in c["shapes"]}
                for c in d["cells"]}
    return _DFW


def dfw_types(t_in, tout, asic, tnc, tdc, n_num, n_den):
    if asic:
        tnp = (1, tnc[1] + t_in[1], tnc[2] + t_in[2])
        tdp = (1, tdc[1] + tout[1], tdc[2] + tout[2])
        tna = (1, tnp[1] + (n_num - 1).bit_length(), tnp[2])
        tda = (1, tdp[2] + max(tna[1] - tna[2], tdp[1] - tdp[2]) + (n_den - 1).bit_length(), tdp[2])
        return tnp, tna, tdp, tda, None
    tnp = (1, 32 if tnc[1] + t_in[1] <= 32 else 64, tnc[2] + t_in[2])
    tdp = (1, 32 if tdc[1] + tout[1] <= 32 else 64, tdc[2] + tout[2])
    i_n, i_d = tnp[1] - tnp[2], tdp[1] - tdp[2]
    f = tnp[2] if i_n > i_d else tdp[2] if i_d > i_n else min(tnp[2], tdp[2])
    tda = (1, 32 if f + max(i_n, i_d) <= 32 else 64, f)
    v4 = None
    if tnp[1] == tdp[1] == 64:
        v4 = (1, 64, min(tnp[2], 64 - max(tnc[1] + t_in[1] - tnp[2], tdc[1] + tout[1] - tdp[2])))
    return tnp, tnp, tdp, tda, v4


def dfw_agree(asic, rm, tnp, tdp, tda, tout):
    lossy = tda[2] < tnp[2]
    v34 = tda[1] == 64 or (not asic and tnp[1] == 64 and tdp[1] == 64)
    if lossy and rm == "Convergent":
        return ('RndMeth Convergent with the numerator sum rounded into the denominator accumulator '
            '(fraction %d to %d): the candidate rules that reproduce every MATLAB result '
            'differ there (the distinguishing value occurred at step 1979 in one MATLAB result)') % (tnp[2], tda[2]), v34
    if lossy and rm != "Floor" and v34:
        return "RndMeth %s with the numerator sum rounded into a 64-bit denominator accumulator (fraction %d to %d): " \
            "the candidate rules that reproduce every MATLAB result (one rounding or two) are not separated by any " \
            "MATLAB result there" % (rm, tnp[2], tda[2]), v34
    if lossy and tout[2] > tda[2]:
        return "an output fraction (%d) finer than the denominator accumulator's (%d): not supported yet" % (
            tout[2], tda[2]), v34
    return None, v34


def dfw_reason(t_in, tout, asic, rm, sat, num, den, tnc, tdc):
    if den[0] != 1:
        return "a0 = %s after quantisation: a0 = 1 is supported in this class" % _lit(den[0])
    tnp, tna, tdp, tda, v4 = dfw_types(t_in, tout, asic, tnc, tdc, len(num), len(den))
    for nm, t in (("numerator product", tnp), ("numerator accumulator", tna), ("denominator product", tdp),
                  ("denominator accumulator", tda)):
        if t[1] > 64:
            return "the %s would need %d bits (over 64): not answered" % (nm, t[1])
    why, _ = dfw_agree(asic, rm, tnp, tdp, tda, tout)
    if why:
        return why
    c = dfw_domain().get((tuple(t_in), tuple(tout), bool(asic), rm, sat))
    if c is None:
        return "this (input, output, hardware, RndMeth, saturation) cell was not supported yet"
    shape = (len(num), len(den), tnc[1] - tnc[2], tdc[1] - tdc[2])
    if shape not in c:
        return "%d numerator / %d denominator coefficients with coefficient types of %d / %d integer bits: supported " \
            "in this cell as %s" % (shape + ("; ".join("%d / %d coefficients, %d / %d integer bits" % s
                                                        for s in sorted(c)),))
    xm = Fraction(2) ** (t_in[1] - 1 - t_in[2])
    ym = Fraction(2) ** (tout[1] - 1 - tout[2])
    top = lambda t: Fraction(2) ** (t[1] - 1 - t[2])
    bn = sum(abs(v) for v in num) * xm
    if bn + (len(num) + 1) * Fraction(2) ** -tna[2] >= top(tna):
        if not c[shape]["num_ovf"]:
            return "the numerator accumulator (%d bits, %d fraction) can overflow with these coefficients: not " \
                "witnessed in this cell" % (tna[1], tna[2])
        bn = top(tna)
    bd = bn + sum(abs(v) for v in den[1:]) * ym
    for t in (tda,) + ((v4,) if v4 else ()):
        if bd + (len(num) + len(den) + 1) * Fraction(2) ** -t[2] >= top(t):
            return "the denominator accumulator (%d bits, %d fraction) can overflow with these coefficients, where " \
                "the candidate rules that reproduce every MATLAB result are not separated: not answered" % (t[1], t[2])
    return None




IW_DFIIT_WHY = ("this cell is supported (%s %s with %s on this input for %s), but Direct form II "
                "transposed is not answered in the wide-input class: no rule found reproduces all of its MATLAB results "
                "(3 of 51 differ)")


def iw_own_cell(block, st, t_in, tout, asic):
    if st != "Direct form II transposed" or (block, st, tuple(t_in), tout, bool(asic)) not in iw_domain():
        return None
    return IW_DFIIT_WHY % (block, st, "the output %s" % ("fixdt(%d,%d,%d)" % tuple(tout)) if tout else
                           "the output inherited", "ASIC / FPGA" if asic else "the host")


def wide_recorded(block, t_in, asic):
    fx = lambda t: "fixdt(%d,%d,%d)" % tuple(t)
    t_in = tuple(t_in)
    cells = set()
    for c in iw_domain():
        if c[0] == block and c[2] == t_in and c[4] == bool(asic):
            cells.add((c[1], "the output %s" % fx(c[3]) if c[3] else "the output inherited"))
    if block == "DiscreteFilter":
        dfw_domain()
        for k in _DFW or {}:
            if k[0] == t_in and k[2] == bool(asic):
                cells.add(("Direct form I", "the output %s" % fx(k[1])))
    if block == "DiscreteTransferFcn":
        for k in dtw_domain():
            if k[0] == t_in and k[2] == bool(asic):
                cells.add(("Direct form II", "the output %s" % fx(k[1]) if k[1] else "the output inherited"))
    hw_ = "ASIC / FPGA" if asic else "the host"



    if not cells:
        return "the wide-input classes answer no %s cell on this input for %s" % (block, hw_)
    return "the wide-input classes answer %s on this input for %s only as %s (the output as listed, every other type " \
        "left to the library, InitialStates 0)" % (
            block, hw_, "; ".join("%s with %s" % c for c in sorted(cells)))


def in_classes(t):
    if not isinstance(t, tuple) or len(t) != 3 or not t[0]:
        return ()
    return tuple(c for c, ok in (("old", REC_IN_WL[0] <= t[1] <= REC_IN_WL[1] and REC_IN_FL[0] <= t[2] <= REC_IN_FL[1]),
                                 ("dense", tuple(t) in REC_DENSE_IN), ("g105", tuple(t) in REC_G105_IN),
                                 ("kp", tuple(t) in REC_KP_IN), ("dfi", tuple(t) in REC_DFI_IN),
                                 ("iw", tuple(t) in {c[2] for c in iw_domain()}),
                                 ("dtw", tuple(t) in {c[0] for c in dtw_domain()}),
                                 ("dfw", dfw_domain() is not None and tuple(t) in _DFW_IN)) if ok)


def _pat_text(pat):
    return {"wide": "the wide explicit type set", "narrow": "the narrow explicit type set",
            "dense": "the dense map's explicit type set", "inherited": "every internal type left to the library",
            "inherited+out": "inherited types with the output written",
            "inherited+prod": "inherited types with the products written",
            "g105": 'supported explicit product / accumulator sets'}.get(pat, str(pat))


def post_compile(d, info, port_block):
    import fxgraph_lib as G
    import fxcore as fc
    for n, (s, sp) in info.get("iir_inputs", []):
        pb = port_block(info, s, sp, "design.blocks." + n)
        t = d.otype.get(pb)
        if t is None or t == G.BOOL or not isinstance(t, tuple) or not t[0]:
            _refuse("design.blocks." + n, ('filter input of type %s: a signed fixed-point input was '
                'supported; this configuration is not supported yet (not verified against MATLAB)')
                    % (d.type_str(pb) if t else t))
        want = info.get("iir_class", {}).get(n, "old")
        if want == "xt" and tuple(t) not in xt_inputs((info.get("iir_type", {}).get(n) or (None,))[0]):
            _refuse("design.blocks." + n, "filter input %s with written internal types: not an input of a supported "
                    "cell; this configuration is not supported yet (not verified against MATLAB)" % G._tstr(t))
        if want == "bq129" and tuple(t) not in BQ129_IN:
            _refuse("design.blocks." + n, "BiquadFilter input %s: this Biquad is supported on %s only; "
                    "this configuration is not supported yet (not verified against MATLAB)" % (G._tstr(t), ", ".join("fixdt(%d,%d,%d)" % t_ for t_ in BQ129_IN)))
        if want == "dfii" and not dfii_input_ok(tuple(t), bool(fc._asic(getattr(d, "hw", None) or {}))):
            _refuse("design.blocks." + n, "filter input %s: the Direct form II inherited-type rule is supported for "
                    "signed inputs of %s bits on this hardware; this configuration is not supported yet (not verified against MATLAB)" % (G._tstr(t), _span(DFII_WL[bool(fc._asic(getattr(d, "hw", None) or {}))])))
        if want == "dfiit" and not dfiit_input_ok(tuple(t), bool(fc._asic(getattr(d, "hw", None) or {}))):
            _refuse("design.blocks." + n, "filter input %s: the Direct form II transposed inherited-type rule is "
                    "supported for signed inputs of %s bits on this hardware; this configuration is not "
                    "supported yet" % (G._tstr(t), _span(DFIIT_WL[bool(fc._asic(getattr(d, "hw", None)
                                                                                                 or {}))])))
        if want not in ("xt", "bq129", "dfii", "dfiit") and want not in in_classes(t):


            _refuse("design.blocks." + n, "filter input %s with this filter's types: supported for signed inputs of "
                    "%s only; this filter on a %s input is not supported yet (not verified against MATLAB)"
                    % (G._tstr(t), "fixdt(1,8,6), fixdt(1,10,8), fixdt(1,12,10)"
                       if want == "dense" else "%d .. %d bits with %d .. %d fraction bits"
                       % (REC_IN_WL[0], REC_IN_WL[1], REC_IN_FL[0], REC_IN_FL[1]), G._tstr(t)))
        import fxcore as fc
        why_ = a0_ic_reason(info, n, want, tuple(t), bool(fc._asic(getattr(d, "hw", None) or {})))
        if why_:
            _refuse("design.blocks." + n + "." + why_[0], why_[1])
        if getattr(d, "multirate", False):
            _refuse("design.blocks." + n, "a filter in a multirate design: supported at the base step of single-rate "
                    "designs only; this configuration is not supported yet (not verified against MATLAB)")
        import fxcore as fc
        if want == "iw":
            ty_ = (info.get("iir_type", {}).get(n) or (None,))[0]
            asic_ = bool(fc._asic(getattr(d, "hw", None) or {}))
            if n in info.get("iw_bq_sections", {}) and (("BiquadFilter", "biquad", tuple(t), None, asic_) not in iw_domain() or
                                          asic_ and info.get("iw_bq_sections", {}).get(n) != 2):
                _refuse("design.blocks." + n, "BiquadFilter on %s on this hardware with %d section(s): "
                        "not supported yet (one or two sections on the host, two on ASIC / FPGA); "
                        "this configuration is not supported yet (not verified against MATLAB)" % (G._tstr(t), info.get("iw_bq_sections", {}).get(n, 0)))
        if fc._asic(getattr(d, "hw", None) or {}) and want not in ("iw", "dtw", "dfw", "xt", "dfii", "dfiit") and not (
                want == "old" and (info.get("iir_type", {}).get(n) or (None,))[0] == "DiscreteFilter"):




            _refuse("design.blocks." + n, "a filter on ASIC/FPGA hardware: supported on the host only for this block "
                    "and type set (Discrete Filter in the supported shapes); this configuration is not supported yet (not verified against MATLAB)")













INHERIT_RULE = "Inherit: Inherit via internal rule"
SAME = "Inherit: Same as input"


def _inherited(b):
    p = dict(DEFAULTS, **{k: str(v) for k, v in b.items() if k != "type"})
    return [k for k in TYPE_KEYS if not _FIX.match(p[k].strip())]


def inherited(spec):
    return [n for n, b in (spec.get("blocks") or {}).items() if isinstance(b, dict) and (
        (b.get("type") in TYPES and _inherited(b)) or (b.get("type") == "BiquadFilter" and "_In" not in b))]


def provisional(spec):
    blocks = dict(spec["blocks"])
    for n in inherited(spec):
        blocks[n] = {"type": "Gain", "Gain": "1", "OutDataTypeStr": SAME}
    return dict(spec, blocks=blocks)


def typed(spec, probe, hw=None):
    import fxgraph_lib as G
    import fxcore as fc
    names = inherited(spec)
    if not names:
        return spec




    up = {}
    for ln in spec.get("lines", []):
        up.setdefault(ln.get("dst"), set()).add(ln.get("src"))

    def ancestors(n):
        seen, stack = set(), list(up.get(n, ()))
        while stack:
            x = stack.pop()
            if x not in seen:
                seen.add(x)
                stack.extend(up.get(x, ()))
        return seen
    anc = {n: ancestors(n) for n in names}
    for n in names:
        if n in anc[n]:
            _refuse("design.blocks." + n, "%s with types that depend on its input type inside a feedback loop through "
                    "itself: not supported yet; write its internal types (or the Biquad's input) explicitly"
                    % spec["blocks"][n]["type"])
    todo = list(names)
    while todo:
        ready = [n for n in todo if not (anc[n] & set(todo))]
        if not ready:
            _refuse("design.blocks." + todo[0], "filters whose types depend on each other: not supported yet")
        n = ready[0]
        todo.remove(n)
        spec = dict(spec, blocks=dict(spec["blocks"], **{n: _type_one(spec, n, probe, hw)}))
    return spec


def _type_one(spec, n, probe, hw=None):
    import fxgraph_lib as G
    ctx = {}
    try:
        return _type_one_cls(spec, n, probe, hw, ctx)
    except G.GraphError as e:
        if ctx.get("dfiit_why") and e.code == "UNSUPPORTED":
            raise G.GraphError(e.code, e.where, "%s; the Direct form II transposed inherited-type rule does not "
                               "cover it either: %s" % (e.message, ctx["dfiit_why"]))
        if not ctx.get("dfii_why") or e.code != "UNSUPPORTED":
            raise
        raise G.GraphError(e.code, e.where, "%s; the Direct form II inherited-type rule"
                           " does not cover it either: %s" % (e.message,
                                                                                         ctx["dfii_why"]))


def _type_one_cls(spec, n, probe, hw, ctx):
    import fxgraph_lib as G
    import fxcore as fc
    asic = fc._asic(hw or {})
    blocks = {n: None}
    if True:
        b = dict(spec["blocks"][n])
        where = "design.blocks." + n
        _check_parameter_values(b, where)
        pr = probe(spec, [(n, 1)])
        if pr is None:
            return b
        t_in = pr[0]
        if b["type"] == "BiquadFilter":
            if isinstance(t_in, tuple) and len(t_in) == 3 and not t_in[0]:


                _refuse(where, "BiquadFilter input of type %s: Simulink rejects an unsigned fixed-point input "
                        "(inDataTypeNotFloatSIntSFixpt)" % G._tstr(t_in))
            if not isinstance(t_in, tuple) or not t_in[0]:
                _refuse(where, 'BiquadFilter input of type %s: a signed fixed-point input is supported'
                        "" % (G._tstr(t_in) if isinstance(t_in, tuple) else t_in))
            return dict(b, _In="fixdt(%d,%d,%d)" % t_in)
        p = dict(DEFAULTS, **{k: str(v) for k, v in b.items() if k != "type"})
        if b["type"] == "DiscreteFilter" and isinstance(t_in, tuple) and len(t_in) == 3 and not t_in[0] and\
                p["FilterStructure"].strip() == DFIIT:

            _refuse(where, "DiscreteFilter input of type %s: Simulink rejects an unsigned input (SimulinkBlock:"
                    "Foundation:SignedOnlyPortDType)" % G._tstr(t_in))
        if not isinstance(t_in, tuple) or not t_in[0]:
            _refuse(where, "%s input of type %s: a signed fixed-point input is supported"
                    % (b["type"], G._tstr(t_in) if isinstance(t_in, tuple) else t_in))
        st = p["FilterStructure"].strip()
        for k in TYPE_KEYS:
            v = p[k].strip()
            ok = _FIX.match(v) or v == (SAME if k in ("StateDataTypeStr", "MultiplicandDataTypeStr") else INHERIT_RULE)
            if not ok:
                _refuse(where + "." + k, "%s %s %r: an explicit fixdt or the library's %r is supported"
                        % (b["type"], k, v, DEFAULTS[k]))
        inh = {k for k in TYPE_KEYS if not _FIX.match(p[k].strip())}
        allowed_ = ("Direct form II",) if b["type"] == "DiscreteTransferFcn" else\
            ("Direct form II", "Direct form I", "Direct form II transposed")
        if st not in allowed_:
            _refuse(where + ".FilterStructure", structure_why(b["type"], st, allowed_),
                    "BAD_PARAM" if b["type"] == "DiscreteTransferFcn" and st == DFIIT else "UNSUPPORTED")
        if st in ("Direct form I", DFIIT) and p["OutDataTypeStr"].strip() == INHERIT_RULE and\
                p["DenProductDataTypeStr"].strip() == INHERIT_RULE:

            _refuse(where + ".OutDataTypeStr", "%s %s with the output and the denominator product types both "
                    "inherited via the internal rule: Simulink refuses it (IIRFilterCirularFixedPointSpecNotAllowed"
                    "); write OutDataTypeStr" % (b["type"], st),
                    "TYPE_MISMATCH")



        dfii_b, dfii_why = dfii_type(b, p, st, tuple(t_in), bool(asic), inh, where)
        if dfii_b is not None:
            return dfii_b
        if dfii_why:
            ctx["dfii_why"] = dfii_why


        dfiit_b, dfiit_why = dfiit_type(b, p, st, tuple(t_in), bool(asic), inh, where)
        if dfiit_b is not None:
            return dfiit_b
        if dfiit_why and inh >= set(_G105_KEYS):


            _refuse(where, "DiscreteFilter Direct form II transposed with inherited internal types: outside the "
                    "supported span of its rule: %s; this configuration is not supported yet (not verified against MATLAB)" % dfiit_why)
        if dfiit_why:
            ctx["dfiit_why"] = dfiit_why
        xt_b = xt_type(b, p, st, tuple(t_in), bool(asic), inh, where)
        if xt_b is not None:
            return xt_b
        classes = in_classes(t_in)
        cls = "dense" if classes == ("dense",) else "old"
        if not classes:
            _refuse(where, ('%s input %s: supported for signed inputs of %d.. %d bits with '
                '%d.. %d fraction bits and for fixdt(1,8,6), fixdt(1,10,8), '
                'fixdt(1,12,10); this configuration is not supported yet (not verified against MATLAB)')
                    % (b["type"], G._tstr(t_in), REC_IN_WL[0], REC_IN_WL[1], REC_IN_FL[0], REC_IN_FL[1]))
        prods = {"NumProductDataTypeStr", "DenProductDataTypeStr"}
        g105 = b["type"] == "DiscreteFilter" and "g105" in classes and any(
            all(_FIX.match(p[k].strip()) and p[k].strip().replace(" ", "") == v for k, v in g_.items()) and
            inh == set(TYPE_KEYS) - set(g_) for g_ in REC_G105)
        if g105:
            cls = "g105"
        elif inh == set(TYPE_KEYS) - prods and "dense" in classes and all(
                _FIX.match(p[k].strip()) and tuple(int(g) for g in _FIX.match(p[k].strip()).groups()) ==
                REC_DENSE_PROD for k in prods):
            cls = "dense"
        elif inh not in (set(TYPE_KEYS), set(TYPE_KEYS) - {"OutDataTypeStr"}):


            written = sorted(set(TYPE_KEYS) - inh)
            _refuse(where + "." + written[0],
                    "%s %s cannot use this combination of input %s and written type settings (%s) "
                    "in this configuration." % (b["type"], st, G._tstr(t_in),
                     ", ".join("%s=%s" % (k, p[k].strip()) for k in written)))
        allowed = ("Direct form II",) if b["type"] == "DiscreteTransferFcn" else\
            ("Direct form II", "Direct form I", "Direct form II transposed")
        if st not in allowed:
            _refuse(where + ".FilterStructure", structure_why(b["type"], st, allowed),
                    "BAD_PARAM" if b["type"] == "DiscreteTransferFcn" and st == DFIIT else "UNSUPPORTED")
        if p["OutDataTypeStr"].strip() == INHERIT_RULE and st != "Direct form II" and not g105 and\
                not (cls == "dense" and "NumProductDataTypeStr" not in inh):
            if p["DenProductDataTypeStr"].strip() == INHERIT_RULE:
                _refuse(where + ".OutDataTypeStr", "%s %s with the output and the denominator product types both "
                        "inherited via the internal rule: Simulink refuses it (IIRFilterCirularFixedPointSpecNot"
                        "Allowed); write OutDataTypeStr" % (b["type"], st), "TYPE_MISMATCH")
            _refuse(where + ".OutDataTypeStr", "%s %s with an inherited output type: not supported yet; write "
                    "OutDataTypeStr" % (b["type"], st))
        fix = lambda t: "fixdt(%d,%d,%d)" % t

        def coef_t(key, txt):
            if _FIX.match(p[key].strip()):
                m = _FIX.match(p[key].strip())
                return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            vals = [float(v) for v in _vals(txt, where + "." + ("Numerator" if key == "NumCoefDataTypeStr" else "Denominator"))]
            nz = [v for v in vals if v != 0] or [0.0]
            return (1, t_in[1], coef_fl(nz, t_in[1]))

        def given(key, dflt):
            m = _FIX.match(p[key].strip())
            return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else dflt
        tnc = coef_t("NumCoefDataTypeStr", p["Numerator"])
        tdc = coef_t("DenCoefDataTypeStr", p["Denominator"])
        tst = given("StateDataTypeStr", t_in)
        tmu = given("MultiplicandDataTypeStr", t_in)
        tout_given = given("OutDataTypeStr", None)



        iw_ = all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr") and st != "Direct form II transposed" and\
            (b["type"], st, tuple(t_in), tout_given, bool(asic)) in iw_domain() and\
            all(v_ == 0 for v_ in _vals(p.get("InitialStates", "0"), where + ".InitialStates")) and\
            all(v_ == 0 for v_ in _vals(p.get("InitialDenominatorStates", "0"), where + ".InitialDenominatorStates"))\
            and iw_coef_ok(b["type"], st, tnc, tdc)



        dfw_ = False
        if "dfw" in classes:
            why_ = "not Direct form I with the output written and every other type left to the library"\
                if b["type"] == "DiscreteFilter" else "the Direct form I wide class supported on this input " \
                "(dfw) is Discrete Filter's; " + wide_recorded(b["type"], t_in, asic)
            if b["type"] == "DiscreteFilter" and st == "Direct form I" and tout_given is not None and\
                    all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr"):
                why_ = "InitialStates / InitialDenominatorStates not 0"
                if all(v_ == 0 for v_ in _vals(p.get("InitialStates", "0"), where + ".InitialStates")) and\
                        all(v_ == 0 for v_ in _vals(p.get("InitialDenominatorStates", "0"),
                                                    where + ".InitialDenominatorStates")):
                    nq_ = [_quant(v, tnc) for v in _vals(p["Numerator"], where + ".Numerator")]
                    why_ = "an all-zero numerator" if all(v_ == 0 for v_ in nq_) else\
                        dfw_reason(tuple(t_in), tout_given, bool(asic), str(p.get("RndMeth", "Floor")).strip(),
                                   str(p.get("SaturateOnIntegerOverflow", "off")).strip(), nq_,
                                   [_quant(v, tdc) for v in _vals(p["Denominator"], where + ".Denominator")],
                                   tnc, tdc)
            dfw_ = why_ is None
            if not dfw_:
                classes = tuple(c_ for c_ in classes if c_ != "dfw")


                dfi_shape_ = b["type"] == "DiscreteFilter" and st == "Direct form I" and tout_given is not None and\
                    all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr")
                own_ = not classes and all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr") and\
                    iw_own_cell(b["type"], st, t_in, tout_given, asic)
                if own_:
                    _refuse(where, "%s %s on a %s input: %s; this configuration is not supported yet (not verified against MATLAB)" % (
                        b["type"], st, G._tstr(t_in), own_))
                if not classes or dfi_shape_ and not iw_ and not (
                        not asic and (tuple(t_in), tout_given) in REC_DFI_PAIRS):
                    _refuse(where, ('%s %s on a %s input outside the supported '
                        'Direct form I domain (engine/dfi_wide_domain.json): '
                        '%s; this configuration is not supported yet (not verified against MATLAB)') % (b["type"], st, G._tstr(t_in), why_))
        if not iw_ and "iw" in classes:


            classes = tuple(c_ for c_ in classes if c_ != "iw")
            if not classes and all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr") and\
                    iw_own_cell(b["type"], st, t_in, tout_given, asic):
                _refuse(where, "%s %s on a %s input: %s; this configuration is not supported yet (not verified against MATLAB)" % (
                    b["type"], st, G._tstr(t_in), iw_own_cell(b["type"], st, t_in, tout_given, asic)))
            if not classes:
                _refuse(where, "%s %s on a %s input: MATLAB results cover this input in other cells only "
                        "(supported %s configurations: structure, written output, hardware; every internal type "
                        "inherited, InitialStates 0, coefficient magnitudes of the supported scale); this configuration is not supported yet (not verified against MATLAB)" % (b["type"], st, G._tstr(t_in), b["type"]))



        dtw_ = False
        if "dtw" in classes:


            why_ = "not Direct form II with every type other than the output (inherited or written) left to the " \
                "library" if b["type"] == "DiscreteTransferFcn" else "the Direct form II wide class supported on this input " \
                "(dtw) is Discrete Transfer Fcn's; " + wide_recorded(b["type"], t_in, asic)
            if b["type"] == "DiscreteTransferFcn" and st == "Direct form II" and\
                    all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr"):
                why_ = "InitialStates not 0"
                if all(v_ == 0 for v_ in _vals(p.get("InitialStates", "0"), where + ".InitialStates")) and\
                        all(v_ == 0 for v_ in _vals(p.get("InitialDenominatorStates", "0"),
                                                    where + ".InitialDenominatorStates")):
                    why_ = dtw_reason(tuple(t_in), tout_given, bool(asic), str(p.get("RndMeth", "Floor")).strip(),
                                      str(p.get("SaturateOnIntegerOverflow", "off")).strip(),
                                      [_quant(v, tnc) for v in _vals(p["Numerator"], where + ".Numerator")],
                                      [_quant(v, tdc) for v in _vals(p["Denominator"], where + ".Denominator")],
                                      tnc, tdc)
            dtw_ = why_ is None
            if not dtw_:
                classes = tuple(c_ for c_ in classes if c_ != "dtw")
                own_ = all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr") and\
                    iw_own_cell(b["type"], st, t_in, tout_given, asic)
                if not classes and own_:

                    _refuse(where, "%s %s on a %s input: %s; this configuration is not supported yet (not verified against MATLAB)" % (
                        b["type"], st, G._tstr(t_in), own_))
                if not classes:
                    _refuse(where, ('%s %s on a %s input outside the supported wide-input domain '
                        '(engine/dtf_wide_domain.json): %s; this configuration is not supported yet (not verified against MATLAB)')
                            % (b["type"], st, G._tstr(t_in), why_))


        pair_rec_ = iw_ or dtw_ or dfw_ or not asic and tout_given is not None and (tuple(t_in), tout_given) in REC_DFI_PAIRS and\
            ((b["type"] == "DiscreteFilter" and st == "Direct form I") or b["type"] == "DiscreteTransferFcn")
        x_num = tst if st == "Direct form II" else t_in
        tnp = given("NumProductDataTypeStr", None)
        if tnp is None:
            if tnc[1] + x_num[1] > 32 and "kp" not in classes and not pair_rec_:
                _refuse(where + ".NumProductDataTypeStr", "%s inherited product type with operands of %d and %d bits "
                        "(over 32): not supported yet; write the product type" % (b["type"], tnc[1], x_num[1]))



            tnp = (1, tnc[1] + x_num[1], tnc[2] + x_num[2]) if asic else\
                (1, 32 if tnc[1] + x_num[1] <= 32 else 64, tnc[2] + x_num[2])
        n_num = len(_vals(p["Numerator"], where + ".Numerator"))
        tna = given("NumAccumDataTypeStr", (1, tnp[1] + (n_num - 1).bit_length(), tnp[2]) if asic else
                    (1, 32 if tnp[1] <= 32 else 64, tnp[2]))
        tout = tout_given or tna
        x_den = tst if st == "Direct form II" else tout
        tdp = given("DenProductDataTypeStr", None)
        if tdp is None:
            if tdc[1] + x_den[1] > 32 and "kp" not in classes and not pair_rec_:
                _refuse(where + ".DenProductDataTypeStr", "%s inherited product type with operands of %d and %d bits "
                        "(over 32): not supported yet; write the product type" % (b["type"], tdc[1], x_den[1]))
            tdp = (1, tdc[1] + x_den[1], tdc[2] + x_den[2]) if asic else\
                (1, 32 if tdc[1] + x_den[1] <= 32 else 64, tdc[2] + x_den[2])
        n_den = len(_vals(p["Denominator"], where + ".Denominator"))
        tda = given("DenAccumDataTypeStr", (1, tdp[1] + (n_den - 1).bit_length(), tdp[2]) if asic else
                    (1, 32 if tdp[1] <= 32 else 64, tdp[2]))
        dfi_ = not dfw_ and not asic and st == "Direct form I" and tout_given is not None and\
            b["type"] == "DiscreteFilter" and\
            all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr") and\
            ((tuple(t_in), tout_given) in REC_DFI_PAIRS or iw_)
        if dfi_ and not iw_:
            try:
                cs_ = (tuple(float(v) for v in _vals(p["Numerator"], where + ".Numerator")),
                       tuple(float(v) for v in _vals(p["Denominator"], where + ".Denominator")))
            except Exception:
                cs_ = None
            if cs_ not in REC_DFI_COEFS or str(p.get("RndMeth", "Floor")).strip() != "Floor" or\
                    str(p.get("SaturateOnIntegerOverflow", "off")).strip() != "off":
                _refuse(where, "%s Direct form I with inherited internal types and the output written: supported with "
                        "four coefficient sets only, Floor, no "
                        'saturation -- the inherited coefficient types follow the values, other sets differ'
                        "; other coefficients are not "
                        "supported yet" % b["type"])
        if dfi_:






            fr_ = tnp[2] if tnp[1] >= tdp[1] else max(tnp[2], tdp[2])
            ib_ = max(tnp[1] - tnp[2], tdp[1] - tdp[2])
            try:
                dfi_rec_ = (tuple(t_in), tout_given) in REC_DFI_PAIRS and\
                    (tuple(float(v) for v in _vals(p["Numerator"], where + ".Numerator")),
                     tuple(float(v) for v in _vals(p["Denominator"], where + ".Denominator"))) in REC_DFI_COEFS and\
                    str(p.get("RndMeth", "Floor")).strip() == "Floor" and\
                    str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "off"
            except Exception:
                dfi_rec_ = False
            if iw_ and fr_ + ib_ > 64 and not dfi_rec_:



                _refuse(where, "%s Direct form I with inherited internal types on a %s input: the accumulator would "
                        "need %d fraction and %d integer bits (over 64); Simulink's type there is not supported yet"
                        "; write the accumulator types or "
                        "this configuration is not supported yet (not verified against MATLAB)" % (b["type"], G._tstr(t_in), fr_, ib_))
            tna = tda = (1, 32 if fr_ + ib_ <= 32 else 64, fr_)
        if dfw_:

            tnp, tna, tdp, tda, _ = dfw_types(tuple(t_in), tout_given, bool(asic), tnc, tdc, n_num, n_den)
        rec_outs = {c: o for c, o in (("old", REC_INHERITED_OUT), ("dense", REC_DENSE_OUT)) if c in classes}
        rec_outs0_ = {c: o for c, o in (("old", REC_INHERITED_OUT), ("dense", REC_DENSE_OUT)) if c in classes}
        dtf_ = not asic and b["type"] == "DiscreteTransferFcn" and tout_given is not None and\
            all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr") and (tuple(t_in), tout_given) in REC_DFI_PAIRS\
            and tout_given not in rec_outs0_.values() and not ("kp" in classes and tout_given in REC_KP_OUT)


        if dtw_:
            cls = "dtw"
        elif dfw_:
            cls = "dfw"
        elif iw_:
            cls = "iw"
        elif dtf_:



            cls = "dfi"
        elif dfi_:
            cls = "dfi"
        elif tout_given is not None and "NumProductDataTypeStr" in inh:
            match = [c for c, o in rec_outs.items() if o == tout_given] or\
                (["kp"] if "kp" in classes and tout_given in REC_KP_OUT else [])
            if not match:
                _refuse(where + ".OutDataTypeStr", "%s with inherited internal types and the output %s on a %s input: "
                        "the inherited-type classes on this input answer the output %s only; this configuration is not supported yet (not verified against MATLAB)"
                        % (b["type"], fix(tout_given), G._tstr(t_in), " / ".join(fix(o) for o in rec_outs.values())))
            cls = match[0] if match else "old"
        elif "NumProductDataTypeStr" in inh:



            cls = "+".join(c_ for c_ in classes if c_ != "dfi") or "dfi"
        b["_Pat"] = "g105" if g105 else "inherited+prod" if "NumProductDataTypeStr" not in inh else\
            "inherited+out" if tout_given is not None else "inherited"
        b["_InCls"] = cls
        if cls in ("kp", "dfi"):
            kp_coverage([float(v) for v in _vals(p["Numerator"], where + ".Numerator")],
                        [float(v) for v in _vals(p["Denominator"], where + ".Denominator")], where + ".Numerator",
                        sets=REC_DFI_COEFS if cls == "dfi" else
                        (KP_COEF_SETS | REC_DFI_COEFS if b["type"] == "DiscreteTransferFcn" and
                         (tuple(t_in), tout_given) in REC_DFI_PAIRS else KP_COEF_SETS))








            rm_ok_ = ("Floor",) if cls == "dfi" else ("Floor", "Nearest", "Zero")
            sat_ok_ = ("off",) if cls == "dfi" else ("off", "on")
            if str(p.get("RndMeth", "Floor")).strip() not in rm_ok_ or\
                    str(p.get("SaturateOnIntegerOverflow", "off")).strip() not in sat_ok_:
                _refuse(where + ".RndMeth", "a filter of this class is supported with RndMeth %s and saturation %s "
                        "only; this configuration is not supported yet (not verified against MATLAB)" % (" / ".join(rm_ok_), " / ".join(sat_ok_)))
        for k, t in (("NumCoefDataTypeStr", tnc), ("DenCoefDataTypeStr", tdc), ("StateDataTypeStr", tst),
                     ("MultiplicandDataTypeStr", tmu), ("NumProductDataTypeStr", tnp), ("DenProductDataTypeStr", tdp),
                     ("NumAccumDataTypeStr", tna), ("DenAccumDataTypeStr", tda), ("OutDataTypeStr", tout)):
            b[k] = fix(t)
        return b








DFII_WL = {False: frozenset(range(8, 33)),
           True: frozenset(range(8, 33, 2)) | {9, 13, 31}}
DFII_OUT_WL = {False: (12, 40), True: (12, 32)}
DFII_OUT_FL = {False: (2, 31), True: (4, 31)}
DFII_OUT_SHIFT = {False: (-51, 17), True: (-37, 17)}
DFII_NUM_N = {False: frozenset({1, 2, 3, 4, 5, 9}), True: frozenset({1, 2, 3, 4, 5, 8, 9})}
DFII_DEN_N = {False: frozenset({2, 3, 4, 5, 9}), True: frozenset({2, 3, 4, 5, 8, 9})}
DFII_NUM_IB, DFII_DEN_IB = (-7, 4), (2, 3)
DFII_RND = ("Floor", "Nearest", "Zero", "Convergent")
DFII_FIXED = (("NumeratorSource", "Dialog"), ("DenominatorSource", "Dialog"), ("InitialStatesSource", "Dialog"),
              ("InputProcessing", "Elements as channels (sample based)"), ("ExternalReset", "None"),
              ("SampleTime", "-1"), ("a0EqualsOne", "off"), ("LockScale", "off"))


def _span(vals):
    v = sorted(vals)
    out, i = [], 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[j + 1] == v[j] + 1:
            j += 1
        out.append(str(v[i]) if i == j else "%d .. %d" % (v[i], v[j]))
        i = j + 1
    return ", ".join(out)


def dfii_input_ok(t, asic):
    return isinstance(t, tuple) and len(t) == 3 and t[0] == 1 and t[1] in DFII_WL[asic] and 0 <= t[2] <= t[1]


def dfii_types(t_in, tout_given, asic, tnc, tdc, n_num, n_den):
    def pa(tc, n):
        w_, f_ = tc[1] + t_in[1], tc[2] + t_in[2]
        if asic:
            return (1, w_, f_), (1, w_ + (n - 1).bit_length(), f_)
        c_ = 32 if w_ <= 32 else 64
        return (1, c_, f_), (1, c_, f_)
    tnp, tna = pa(tnc, n_num)
    tdp, tda = pa(tdc, n_den)
    return tnp, tna, tdp, tda, tout_given or tna


def dfii_type(b, p, st, t_in, asic, inh, where):
    import fxgraph_lib as G
    if b["type"] not in TYPES or st != "Direct form II" or not inh >= set(TYPE_KEYS) - {"OutDataTypeStr"}:
        return None, None
    for k, v in DFII_FIXED:
        if p[k].strip() != v:
            return None, "%s %r (supported: %r)" % (k, p[k].strip(), v)
    for k in ("NumCoefMin", "NumCoefMax", "DenCoefMin", "DenCoefMax", "OutMin", "OutMax"):
        if p[k].strip() not in ("[]", ""):
            return None, "%s set (supported: [])" % k
    hw_ = "ASIC/FPGA" if asic else "the host"
    if not dfii_input_ok(t_in, asic):
        return None, "input %s on %s (supported: signed inputs of %s bits, fraction 0 .. the word length)" % (
            G._tstr(t_in), hw_, _span(DFII_WL[asic]))
    rm, sat = p["RndMeth"].strip(), p["SaturateOnIntegerOverflow"].strip()
    if rm not in DFII_RND or sat not in ("on", "off"):
        return None, "RndMeth %r (supported: %s, each with saturation on and off)" % (rm, " / ".join(DFII_RND))
    try:
        num = _vals(p["Numerator"], where + ".Numerator")
        den = _vals(p["Denominator"], where + ".Denominator")
        ic = _vals(p["InitialStates"], where + ".InitialStates")
        dic = _vals(p["InitialDenominatorStates"], where + ".InitialDenominatorStates")
    except G.GraphError:
        return None, None
    if b["type"] == "DiscreteTransferFcn" and len(num) > len(den):
        return None, None
    if any(v != 0 for v in ic) or any(v != 0 for v in dic):
        return None, "non-zero initial states (supported: InitialStates 0)"
    if den[0] != 1:
        return None, "a0 = %s (supported: a0 = 1)" % _lit(den[0])
    if len(num) not in DFII_NUM_N[asic] or len(den) not in DFII_DEN_N[asic]:
        return None, "%d numerator / %d denominator coefficients on %s (supported: %s / %s)" % (
            len(num), len(den), hw_, _span(DFII_NUM_N[asic]), _span(DFII_DEN_N[asic]))
    if all(v == 0 for v in num):
        return None, "an all-zero numerator (its output type is not supported yet)"
    w = t_in[1]
    tc = []
    for key, vals, ib in (("Numerator", num, DFII_NUM_IB), ("Denominator", den, DFII_DEN_IB)):
        nz = [float(v) for v in vals if v != 0]
        f = coef_fl(nz, w)
        if not ib[0] <= w - f <= ib[1]:
            return None, "%s type sfix%d_En%d: %d integer bits (supported: %d .. %d)" % (key, w, f, w - f, ib[0], ib[1])
        hi = (1 << (w - 1)) - 1
        if any(v > 0 and Fraction(v) * Fraction(2) ** f > hi for v in nz):

            return None, "a positive %s value fits sfix%d_En%d only after rounding (not supported yet)" % (key, w, f)
        tc.append((1, w, f))
    tnc, tdc = tc
    tout_given = None
    if "OutDataTypeStr" not in inh:
        tout_given = tuple(int(g) for g in _FIX.match(p["OutDataTypeStr"].strip()).groups())
    tnp, tna, tdp, tda, tout = dfii_types(t_in, tout_given, asic, tnc, tdc, len(num), len(den))
    if max(tna[1], tda[1]) > 64:
        return None, "an accumulator of %d bits (over 64)" % max(tna[1], tda[1])
    if tout_given is not None:
        lo_w, hi_w = DFII_OUT_WL[asic]
        lo_f, hi_f = DFII_OUT_FL[asic]
        lo_s, hi_s = DFII_OUT_SHIFT[asic]
        if not (tout[0] == 1 and lo_w <= tout[1] <= hi_w and lo_f <= tout[2] <= hi_f and
                lo_s <= tout[2] - tna[2] <= hi_s):
            return None, "the output %s with a numerator accumulator of fraction %d on %s (supported: signed outputs " \
                "of %d .. %d bits, fraction %d .. %d, %d .. %d bits finer than the accumulator)" % (
                    G._tstr(tout), tna[2], hw_, lo_w, hi_w, lo_f, hi_f, lo_s, hi_s)
    fix = lambda t: "fixdt(%d,%d,%d)" % t
    b = dict(b)
    for k, t in (("NumCoefDataTypeStr", tnc), ("DenCoefDataTypeStr", tdc), ("StateDataTypeStr", t_in),
                 ("MultiplicandDataTypeStr", t_in), ("NumProductDataTypeStr", tnp), ("DenProductDataTypeStr", tdp),
                 ("NumAccumDataTypeStr", tna), ("DenAccumDataTypeStr", tda), ("OutDataTypeStr", tout)):
        b[k] = fix(t)
    b["_Pat"] = "inherited+out" if tout_given is not None else "inherited"
    b["_InCls"] = "dfii"
    return b, None









DFIIT_WL = {False: frozenset({4, 5, 6, 8, 10, 12, 16, 18, 20, 24, 32}),
            True: frozenset({4, 5, 6, 8, 10, 12, 16, 18, 20, 24, 32})}
DFIIT_IN_FL_TOP = {False: 0, True: 1}
DFIIT_OUT_WL = {False: (6, 40), True: (6, 32)}
DFIIT_OUT_FL = {False: (2, 32), True: (2, 24)}
DFIIT_OUT_SHIFT = {False: (-38, 5), True: (-31, -2)}
DFIIT_N = frozenset({2, 3, 4, 5})
DFIIT_NUM_IB, DFIIT_DEN_IB = (-1, 2), (2, 2)
DFIIT_RND_ALL = ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest")
DFIIT_RND = {False: frozenset((r, s) for r in DFIIT_RND_ALL for s in ("on", "off")),
             True: frozenset({("Floor", "off"), ("Floor", "on"), ("Ceiling", "on"), ("Convergent", "on"),
                              ("Nearest", "on"), ("Round", "off"), ("Zero", "off")})}


def dfiit_input_ok(t, asic):
    return isinstance(t, tuple) and len(t) == 3 and t[0] == 1 and t[1] in DFIIT_WL[asic] and\
        0 <= t[2] <= t[1] - DFIIT_IN_FL_TOP[asic]


def dfiit_types(t_in, tout, asic, tnc, tdc):
    def cw(w_):
        return w_ if asic or w_ > 32 else next(c for c in (8, 16, 32) if c >= w_)
    tnp = (1, cw(tnc[1] + t_in[1]), tnc[2] + t_in[2])
    tdp = (1, cw(tdc[1] + tout[1]), tdc[2] + tout[2])
    f_ = max(tnp[2], tdp[2], t_in[2])
    i_ = max(t_[1] - t_[2] for t_ in (tnp, tdp, t_in))
    if asic:
        return tnp, tdp, (1, i_ + f_ + 2, f_)
    w_ = 64 if max(tnp[1], tdp[1]) > 32 else 32
    return tnp, tdp, (1, w_, min(f_, w_ - i_))


def dfiit_type(b, p, st, t_in, asic, inh, where):
    import fxgraph_lib as G
    if b["type"] != "DiscreteFilter" or st != DFIIT:
        return None, None
    if "OutDataTypeStr" in inh:
        return None, None
    if not inh >= set(TYPE_KEYS) - {"OutDataTypeStr"}:
        w_ = sorted(set(TYPE_KEYS) - {"OutDataTypeStr"} - inh)
        return None, "the internal type %s written (supported: every internal type inherited; Simulink runs a " \
            "written state type, but one supported shape does not give its rule)" %\
            ", ".join(w_)
    for k, v in DFII_FIXED:
        if p[k].strip() != v:
            return None, "%s %r (supported: %r)" % (k, p[k].strip(), v)
    for k in ("NumCoefMin", "NumCoefMax", "DenCoefMin", "DenCoefMax", "OutMin", "OutMax"):
        if p[k].strip() not in ("[]", ""):
            return None, "%s set (supported: [])" % k
    hw_ = "ASIC/FPGA" if asic else "the host"
    if not dfiit_input_ok(t_in, asic):
        return None, "input %s on %s (supported: signed inputs of %s bits, fraction 0 .. the word length%s)" % (
            G._tstr(t_in), hw_, _span(DFIIT_WL[asic]), " - 1" if asic else "")
    rm, sat = p["RndMeth"].strip(), p["SaturateOnIntegerOverflow"].strip()
    if (rm, sat) not in DFIIT_RND[asic]:
        return None, "RndMeth %r with saturation %r on %s (supported: %s)" % (
            rm, sat, hw_, "every RndMeth with saturation on and off" if not asic else
            ", ".join("%s %s" % x for x in sorted(DFIIT_RND[asic])))
    try:
        num = _vals(p["Numerator"], where + ".Numerator")
        den = _vals(p["Denominator"], where + ".Denominator")
        ic = _vals(p["InitialStates"], where + ".InitialStates")
        dic = _vals(p["InitialDenominatorStates"], where + ".InitialDenominatorStates")
    except G.GraphError:
        return None, None
    if len(ic) != 1 or ic[0] != 0 or any(v != 0 for v in dic):
        return None, "InitialStates %s (supported: the scalar 0; Simulink runs a non-zero one, " \
            "but one exactly storable value does not give how others are stored)" %\
            str(p["InitialStates"]).strip()[:40]
    a0_why = "a0 = %s (supported: a0 = 1; Simulink runs a0 = 2, but one MATLAB result " \
        "does not show where the division rounds)"
    if den[0] != 1:
        return None, a0_why % _lit(den[0])
    w = t_in[1]
    hi = (1 << (w - 1)) - 1
    tc = []
    for key, vals, ib in (("Numerator", num, DFIIT_NUM_IB), ("Denominator", den, DFIIT_DEN_IB)):
        nz = [float(v) for v in vals if v != 0] or [0.0]
        f = coef_fl(nz, w)
        if not ib[0] <= w - f <= ib[1]:
            return None, "%s type sfix%d_En%d: %d integer bits (supported: %s)" % (
                key, w, f, w - f, "%d .. %d" % ib if ib[0] != ib[1] else "%d" % ib[0])
        if any(v > 0 and Fraction(v) * Fraction(2) ** f > hi for v in nz):
            return None, "a positive %s value fits sfix%d_En%d only after rounding (not supported yet)" % (key, w, f)
        tc.append((1, w, f))
    tnc, tdc = tc
    if _quant(den[0], tdc) != 1:
        return None, a0_why % _lit(_quant(den[0], tdc))
    if len(num) != len(den) or len(num) not in DFIIT_N:
        return None, "%d numerator / %d denominator coefficients (supported: equal lengths %s)" % (
            len(num), len(den), _span(DFIIT_N))
    if all(_quant(v, tnc) == 0 for v in num):
        return None, "an all-zero numerator (its output is not supported yet)"
    tout = tuple(int(g) for g in _FIX.match(p["OutDataTypeStr"].strip()).groups())
    tnp, tdp, tacc = dfiit_types(t_in, tout, asic, tnc, tdc)
    if max(tnp[1], tdp[1], tacc[1]) > 64:
        return None, "a product or accumulator of %d bits (over 64)" % max(tnp[1], tdp[1], tacc[1])
    lo_w, hi_w = DFIIT_OUT_WL[asic]
    lo_f, hi_f = DFIIT_OUT_FL[asic]
    lo_s, hi_s = DFIIT_OUT_SHIFT[asic]
    if not (tout[0] == 1 and lo_w <= tout[1] <= hi_w and lo_f <= tout[2] <= hi_f and
            lo_s <= tout[2] - tacc[2] <= hi_s):
        return None, "the output %s with an accumulator of fraction %d on %s (supported: signed outputs of %d .. %d " \
            "bits, fraction %d .. %d, %d .. %d bits finer than the accumulator)" % (
                G._tstr(tout), tacc[2], hw_, lo_w, hi_w, lo_f, hi_f, lo_s, hi_s)
    fix = lambda t: "fixdt(%d,%d,%d)" % t
    b = dict(b)
    for k, t in (("NumCoefDataTypeStr", tnc), ("DenCoefDataTypeStr", tdc), ("StateDataTypeStr", t_in),
                 ("MultiplicandDataTypeStr", t_in), ("NumProductDataTypeStr", tnp), ("DenProductDataTypeStr", tdp),
                 ("NumAccumDataTypeStr", tacc), ("DenAccumDataTypeStr", tacc), ("OutDataTypeStr", tout)):
        b[k] = fix(t)
    b["_Pat"] = "inherited+out"
    b["_InCls"] = "dfiit"
    return b, None







XT_KEYS = ("StateDataTypeStr", "NumCoefDataTypeStr", "DenCoefDataTypeStr", "NumProductDataTypeStr",
           "DenProductDataTypeStr", "NumAccumDataTypeStr", "DenAccumDataTypeStr", "OutDataTypeStr")

XT_UNSIGNED_STATE = (0, 16, 8)
_XT = None


def xt_domain():
    global _XT
    if _XT is None:
        d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "iir_xt_domain.json")))
        _XT = {json.dumps(c["cell"]): c for c in d["cells"]}
    return _XT


def _xt_written(p):
    return {k: tuple(int(g) for g in _FIX.match(p[k].strip()).groups()) for k in XT_KEYS if _FIX.match(p[k].strip())}


def xt_type(b, p, st, t_in, asic, inh, where):
    import fxgraph_lib as G
    import fxcore as fc
    if b["type"] not in TYPES or st != "Direct form II":
        return None
    written = _xt_written(p)
    ws_ = written.get("StateDataTypeStr")
    if ws_ is not None and not ws_[0]:
        if ws_ == XT_UNSIGNED_STATE:
            _refuse(where + ".StateDataTypeStr", ('%s Direct form II with the unsigned state %s: Simulink '
                'rejects it (Simulink:Parameters:InvParamSetting / '
                'UdtEvalsToUnsupportedFixdtSignMode); write a signed state type') % (b["type"], p["StateDataTypeStr"].strip()),
                    "PORT_TYPE_INVALID")
        _refuse(where + ".StateDataTypeStr", "%s with an unsigned state type: only fixdt(0,16,8) is supported (a "
                "Simulink error); write a signed state type" % b["type"])
    if not set(written) - {"OutDataTypeStr"}:
        return None
    if "MultiplicandDataTypeStr" not in inh:
        _refuse(where + ".MultiplicandDataTypeStr", ('%s Direct form II with a written MultiplicandDataTypeStr '
            'and other internal types written: not supported yet (the '
            'supported models inherit this type); leave it to the library') % b["type"])
    wide_ = [k for k in XT_KEYS if k in written and written[k][1] > 64]
    if wide_:

        _refuse(where + "." + wide_[0], "%s %s %s: types over 64 bits are not supported by the engine for this "
                "block (Simulink runs it); use a type of at most 64 bits" % (b["type"], wide_[0], p[wide_[0]].strip()))
    rm = str(p.get("RndMeth", "Floor")).strip()
    sat = str(p.get("SaturateOnIntegerOverflow", "off")).strip()
    key = json.dumps([b["type"], list(t_in), bool(asic), rm, sat, [[k, list(written[k])] for k in XT_KEYS
                                                                   if k in written]])
    cell = xt_domain().get(key)
    wtxt = ", ".join("%s %s" % (k, p[k].strip()) for k in XT_KEYS if k in written)
    if cell is None:
        return None

        _refuse(where, ('%s Direct form II with the written internal types %s on a %s input (%s, RndMeth '
            '%s, saturation %s): this combination was not supported yet -- the explicit-type '
            'class (engine/iir_xt_domain.json) takes only the supported (block, input, '
            'hardware, rounding, saturation, written types) tuples; this configuration is not supported yet (not verified against MATLAB)')
                % (b["type"], wtxt, G._tstr(t_in), "ASIC/FPGA" if asic else "host", rm, sat))
    for k_ in ("InitialStates", "InitialDenominatorStates"):
        if any(v != 0 for v in _vals(p.get(k_, "0"), where + "." + k_)):
            _refuse(where + "." + k_, "%s with written internal types and a non-zero %s: supported with zero initial "
                    "states only; this configuration is not supported yet (not verified against MATLAB)" % (b["type"], k_))
    nv = _vals(p["Numerator"], where + ".Numerator")
    dv = _vals(p["Denominator"], where + ".Denominator")

    def coef_t(k, vals):
        if k in written:
            return written[k]
        nz = [float(v) for v in vals if v != 0] or [0.0]
        return (1, t_in[1], coef_fl(nz, t_in[1]))
    tnc, tdc = coef_t("NumCoefDataTypeStr", nv), coef_t("DenCoefDataTypeStr", dv)
    num, den = [_quant(v, tnc) for v in nv], [_quant(v, tdc) for v in dv]
    a0 = den[0]
    shape = [len(nv), len(dv), list(tnc), list(tdc), int(a0) if a0.denominator == 1 else None]
    if shape not in cell["shapes"]:
        _refuse(where, "%s with these written types: %d numerator / %d denominator coefficients in %s / %s with a0 "
                "= %s: not supported yet in this cell (supported: %s); the library's coefficient types follow the values -- "
                "this configuration is not supported yet (not verified against MATLAB)" % (b["type"], len(nv), len(dv), G._tstr(tnc), G._tstr(tdc), _lit(a0),
                                                  "; ".join("%d / %d in %s / %s, a0 = %s" % (
                                                      s_[0], s_[1], G._tstr(tuple(s_[2])), G._tstr(tuple(s_[3])),
                                                      s_[4]) for s_ in cell["shapes"])))



    tst = written.get("StateDataTypeStr", t_in)

    def prod(k, tc):
        if k in written:
            return written[k]
        return (1, tc[1] + tst[1], tc[2] + tst[2]) if asic else (1, 32 if tc[1] + tst[1] <= 32 else 64, tc[2] + tst[2])
    tnp, tdp = prod("NumProductDataTypeStr", tnc), prod("DenProductDataTypeStr", tdc)
    tna = written.get("NumAccumDataTypeStr") or ((1, tnp[1] + (len(nv) - 1).bit_length(), tnp[2]) if asic else
                                                 (1, 32 if tnp[1] <= 32 else 64, tnp[2]))
    ib_ = max(tdp[1] - tdp[2], t_in[1] - t_in[2])
    fl_ = max(tdp[2], t_in[2])
    tda = written.get("DenAccumDataTypeStr") or ((1, ib_ + fl_ + (len(dv) - 1).bit_length(), fl_) if asic else
                                                 (1, 32, fl_) if ib_ + fl_ <= 32 else (1, 64, min(fl_, 64 - ib_)))
    T = {"StateDataTypeStr": tst, "NumCoefDataTypeStr": tnc, "DenCoefDataTypeStr": tdc, "NumProductDataTypeStr": tnp,
         "DenProductDataTypeStr": tdp, "NumAccumDataTypeStr": tna, "DenAccumDataTypeStr": tda,
         "OutDataTypeStr": written.get("OutDataTypeStr", tna)}
    if any(tuple(cell["types"][k]) != v for k, v in T.items()):
        _refuse(where, "%s: the resolved internal types differ from the supported cell's -- not answered" % b["type"])




    wmax = Fraction(2) ** (tst[1] - tst[2] - 1)
    for nm, k_acc, tp, coefs, xin in (("denominator", "DenAccumDataTypeStr", tdp, den[1:], True),
                                      ("numerator", "NumAccumDataTypeStr", tnp, num,
                                       False)):
        if k_acc in written or (nm == "numerator" and "OutDataTypeStr" not in written):
            continue
        ib = max(tp[1] - tp[2], t_in[1] - t_in[2]) if xin else tp[1] - tp[2]
        bound = (Fraction(2) ** (t_in[1] - t_in[2] - 1) if xin else 0) + sum(
            min(Fraction(2) ** (tp[1] - tp[2] - 1), abs(c) * wmax) for c in coefs) +\
            (len(coefs) + 2) * Fraction(2) ** -min(tp[2], t_in[2] if xin else tp[2])
        if bound >= Fraction(2) ** (ib - 1):
            _refuse(where + "." + k_acc, "%s with %s left to the library and these coefficients: the %s sum can "
                    "exceed %d integer bits, where the accumulator words the MATLAB results leave open (with / without "
                    "guard bits, 32 / 64 bits) give different results; write %s or this configuration is not supported yet (not verified against MATLAB)"
                    % (b["type"], k_acc, nm, ib, k_acc))
    b = dict(b)
    for k, v in T.items():
        b[k] = "fixdt(%d,%d,%d)" % v
    b["MultiplicandDataTypeStr"] = "fixdt(%d,%d,%d)" % t_in
    b["_Pat"] = "xt"
    b["_InCls"] = "xt"
    return b


def xt_inputs(block):
    return {tuple(c["cell"][1]) for c in xt_domain().values() if c["cell"][0] == block}











BQ_DEFAULTS = {"FilterSource": "Dialog parameters", "CoeffSource": "Specify via dialog", "FilterObject": "BQF",
               "IIRFiltStruct": "Direct form II transposed", "BiQuadCoeffs": "[1 0.3 0.4 1 0.1 0.2]",
               "ScaleValues": "1", "IC": "0", "ICnum": "0", "ICden": "0", "a0Flag": "Warning",
               "optimizeScaleValues": "on", "ScaleValueMode": "Specify via input port (g)",
               "InputProcessing": "Columns as channels (frame based)", "roundingMode": "Floor", "overflowMode": "off",
               "stageInputMode": "Same as input", "stageInputWordLength": "16", "stageInputFracLength": "15",
               "stageOutputMode": "Same as section input", "stageOutputWordLength": "16",
               "stageOutputFracLength": "15", "multiplicandMode": "Same as output", "multiplicandWordLength": "32",
               "multiplicandFracLength": "30", "firstCoeffMode": "Same word length as input",
               "firstCoeffWordLength": "16", "firstCoeffFracLength": "15", "secondCoeffMode": "Same as numerator",
               "secondCoeffWordLength": "16", "secondCoeffFracLength": "15", "scaleValueFracLength": "14",
               "prodOutputMode": "Same as input", "prodOutputWordLength": "32", "prodOutputFracLength": "30",
               "denProdOutputFracLength": "30", "accumMode": "Same as product output", "accumWordLength": "32",
               "accumFracLength": "30", "denAccumFracLength": "30", "memoryMode": "Same as accumulator",
               "memoryWordLength": "16", "memoryFracLength": "15", "secondMemoryFracLength": "15",
               "outputMode": "Same as accumulator", "outputWordLength": "16", "outputFracLength": "15",
               "LockScale": "off", "allowOverrides": "on"}
_BQ_FIXED = ("FilterSource", "CoeffSource", "ICnum", "ICden", "optimizeScaleValues", "InputProcessing",
             "roundingMode", "overflowMode", "stageInputMode", "stageOutputMode", "multiplicandMode",
             "firstCoeffMode", "secondCoeffMode", "scaleValueFracLength", "prodOutputMode", "accumMode", "memoryMode",
             "LockScale")






BQ129_RMODES = ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent")
BQ129_IN = ((1, 8, 6), (1, 12, 10), (1, 16, 14), (1, 32, 30))
BQ129_OUT = {((1, 16, 14), (1, 16, 12)), ((1, 16, 14), (1, 16, 15)), ((1, 16, 14), (1, 24, 20)),
             ((1, 8, 6), (1, 16, 12))}
BQ129_MAX_SECTIONS = 3
BQ129_CELL4 = ("Direct form II transposed", (1, 16, 14))
BQ129_SIMPLEST = ("Direct form II transposed", 1, (1, 16, 14), "off")
BQ129_MAX_NUM, BQ129_MAX_DEN = 1.75, 1.7196
BQ129_SV = (0.5, 1.0)


BQ_DF1_LOSSY_REC = {((1, 16, 14), (1, 16, 12)), ((1, 16, 14), (1, 16, 15))}


def _bq_lossless(t_in, t_out):
    return t_out[2] >= t_in[2] and t_out[1] - t_out[2] >= t_in[1] - t_in[2]


def bq129_cover(t_in, t_out, st, ns, rm, ovf, sfl, rows, sv, icv):
    t_in, t_out = tuple(t_in), tuple(t_out)
    if t_in not in BQ129_IN:
        return "input fixdt(%d,%d,%d) (supported: %s)" % (t_in + (", ".join("fixdt(%d,%d,%d)" % t for t in BQ129_IN),))
    if t_out != t_in and (t_in, t_out) not in BQ129_OUT:
        return "output fixdt(%d,%d,%d) on this input (supported: the input type, or %s)" % (
            t_out + (", ".join("fixdt(%d,%d,%d) on fixdt(%d,%d,%d)" % (o + i) for i, o in sorted(BQ129_OUT)),))
    if rm == "Simplest" and (st, ns, t_in, ovf) != BQ129_SIMPLEST or (rm == "Simplest" and t_out != t_in):
        return "roundingMode 'Simplest' outside its one supported cell (Direct form II transposed, one section, " \
               "fixdt(1,16,14) in and out, overflowMode off)"
    if ns > BQ129_MAX_SECTIONS and not (ns == 4 and (st, t_in) == BQ129_CELL4 and t_out == t_in):
        return "%d sections (supported: 1 .. %d; 4 with Direct form II transposed on fixdt(1,16,14) only)" % (
            ns, BQ129_MAX_SECTIONS)
    if str(sfl).strip() not in ("14", str(t_in[2])):
        return "scaleValueFracLength %s (supported: 14 or the input's fraction length; unused at the library modes)" % sfl
    if any(abs(float(v)) > BQ129_MAX_NUM for r in rows for v in r[:3]) or\
            any(abs(float(v)) > BQ129_MAX_DEN for r in rows for v in r[4:6]):
        return "coefficient magnitudes up to %s (numerator) / %s (denominator) are supported" % (
            BQ129_MAX_NUM, BQ129_MAX_DEN)
    if not (len(sv) == 1 and sv[0] == 1) and not (
            len(sv) == ns + 1 and sv[ns] == 1 and all(BQ129_SV[0] <= float(v) <= BQ129_SV[1] for v in sv[:ns])):
        return "ScaleValues %s (supported: 1, or one per section in 0.5 .. 1 and 1 for the output)" % (
            " ".join("%g" % float(v) for v in sv))
    if len(icv) != 1 or icv[0] != 0:
        return "IC other than 0"
    return None

def _bq_rows(text, where):
    out = _numeric_rows(text, where)
    if any(len(row) != 6 for row in out):
        _refuse(where, "dsp:block:sosMatNotMx6: one row of six coefficients per section is required", "BAD_PARAM")
    return out


def bq_coef_fl(vals, wl):
    import math
    fls = []
    for v in vals:
        v = Fraction(v)
        if v != 0:
            k = math.log2(abs(v))
            fls.append(wl - 1 - int(k) if v < 0 and k.is_integer() else wl - 2 - math.floor(k))
    return min(fls) if fls else wl - 1


def bq_rewrite(spec, info):
    import fxcore as fc
    import parameter_bounds
    blocks = dict(spec["blocks"])
    lines = [dict(ln) for ln in spec.get("lines", [])]
    pnotes = dict(spec.get(parameter_bounds.NOTES_KEY) or {})
    for n in [n for n, b in blocks.items() if isinstance(b, dict) and b.get("type") == "BiquadFilter"]:
        b = blocks[n]
        where = "design.blocks." + n
        unknown = sorted(set(b) - {"type", "_In"} - set(BQ_DEFAULTS))
        if unknown:
            _refuse(where + "." + unknown[0], "unknown parameter %s for BiquadFilter" % unknown[0], "BAD_PARAM")
        p = dict(BQ_DEFAULTS, **{k: str(v).strip() for k, v in b.items() if k != "type"})
        for k in [k_ for k_ in _BQ_FIXED if k_ not in ("roundingMode", "overflowMode", "scaleValueFracLength")]:
            if p[k] != BQ_DEFAULTS[k]:
                _refuse(where + "." + k, "BiquadFilter %s %r: only the library value %r is supported"
                        % (k, p[k], BQ_DEFAULTS[k]))
        rm, ovf, sfl = p["roundingMode"], p["overflowMode"], p["scaleValueFracLength"]
        if rm not in BQ129_RMODES + ("Simplest",):
            _refuse(where + ".roundingMode", "BiquadFilter roundingMode %r: one of %s"
                    % (rm, ", ".join(BQ129_RMODES + ("Simplest",))), "BAD_PARAM")
        if ovf not in ("on", "off"):
            _refuse(where + ".overflowMode", "BiquadFilter overflowMode %r: 'on' or 'off'" % ovf, "BAD_PARAM")
        st = p["IIRFiltStruct"]
        if st not in ("Direct form II transposed", "Direct form II", "Direct form I", "Direct form I transposed"):
            _refuse(where + ".IIRFiltStruct", "unknown BiquadFilter structure %r" % st)
        m = _FIX.match(p.get("_In", ""))
        if not m:
            _refuse(where, "BiquadFilter input type unknown (internal)", "INTERNAL")
        t_in = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if p["outputMode"] == "Same as accumulator":
            t_out = t_in
        elif p["outputMode"] == "Binary point scaling":
            try:
                t_out = (1, int(p["outputWordLength"]), int(p["outputFracLength"]))
            except ValueError:
                _refuse(where + ".outputWordLength", "integer word / fraction lengths are required", "BAD_PARAM")
            if not 2 <= t_out[1] <= 62:
                _refuse(where + ".outputWordLength", "2 .. 62 bits", "BAD_PARAM")
        else:
            _refuse(where + ".outputMode", "BiquadFilter outputMode %r: 'Same as accumulator' or 'Binary point "
                    "scaling' are supported" % p["outputMode"])
        rows = _bq_rows(p["BiQuadCoeffs"], where + ".BiQuadCoeffs")
        ns = len(rows)
        wl = t_in[1]
        fln = bq_coef_fl([v for r in rows for v in r[:3]], wl)
        fld = bq_coef_fl([v for r in rows for v in r[4:]], wl)
        tnc, tdc = (1, wl, fln), (1, wl, fld)
        for r in rows:
            if _quant(r[3], tdc) != 1 and r[3] != 1:



                _refuse(where + ".BiQuadCoeffs", "BiquadFilter a0 = %s: Simulink ignores a0 (uses 1) and warns "
                        "(a0NotEqualOneWarn); divide the section by a0 and write a0 = 1" % _lit(r[3]))
        icv = _vals(p["IC"], where + ".IC")
        sv_in = _vals(p["ScaleValues"], where + ".ScaleValues")
        if st == "Direct form I" and not _bq_lossless(t_in, t_out) and (t_in, t_out) not in BQ_DF1_LOSSY_REC:



            _refuse(where + ".outputMode", "BiquadFilter Direct form I with output fixdt(%d,%d,%d) on a fixdt(%d,%d,%d) "
                    "input: the fed-back section value differs from this output; supported for %s only; this configuration is not supported yet (not verified against MATLAB)" % (t_out + t_in + (", ".join(
                        "fixdt(%d,%d,%d) on fixdt(%d,%d,%d)" % (o + i) for i, o in sorted(BQ_DF1_LOSSY_REC)),)))
        transposed_i = st == "Direct form I transposed"
        if transposed_i and not (t_in == t_out == (1, 16, 14) and 1 <= ns <= 2 and
                                 rm in ("Floor", "Nearest") and ovf == "off" and sfl == "14" and
                                 sv_in == [1] and icv == [0] and all(row[3] == 1 and
                                 all(abs(c) <= Fraction(1, 2) and (16 * c).denominator == 1
                                     for c in row[:3] + row[4:]) for row in rows)):
            _refuse(where + ".IIRFiltStruct", "Direct form I transposed: verified for one or two S16.14 "
                    "sections, zero state, unit scale, and small exact coefficients with Floor or Nearest")
        why129 = bq129_cover(t_in, t_out, st, ns, rm, ovf, sfl, rows, sv_in, icv)
        dflt = rm == "Floor" and ovf == "off" and sfl == "14"
        if not transposed_i and not dflt and why129 is not None:
            k_ = "roundingMode" if rm != "Floor" else "overflowMode" if ovf != "off" else "scaleValueFracLength"
            _refuse(where + "." + k_, "BiquadFilter roundingMode %r, overflowMode %r, scaleValueFracLength %s: "
                    "supported within a span only, and this design is outside it: "
                    "%s; this configuration is not supported yet (not verified against MATLAB)" % (rm, ovf, sfl, why129))
        cls = None
        if dflt and not transposed_i:
            import fxgraph_lib as G_
            try:
                if ns > REC_MAX_SECTIONS:
                    _refuse(where + ".BiQuadCoeffs", "BiquadFilter with %d sections: up to %d are supported; "
                            "a filter with %d sections is not supported yet (not verified against MATLAB)" % (ns, REC_MAX_SECTIONS, ns))
                classes = in_classes(t_in)



                classes = tuple(c_ for c_ in classes if c_ in ("old", "dense", "kp", "iw"))
                if not classes:
                    _refuse(where, 'BiquadFilter input fixdt(%d,%d,%d): supported for signed inputs of %d.. %d bits with %d.. '
                            '%d fraction bits and for fixdt(1,8,6), fixdt(1,10,8), fixdt(1,12,10)'
                            "; this configuration is not supported yet (not verified against MATLAB)"
                            % (t_in + (REC_IN_WL[0], REC_IN_WL[1], REC_IN_FL[0], REC_IN_FL[1])))
                def bq_ct_(vals):
                    nz = [float(v) for v in vals if v != 0] or [0.0]
                    return (1, t_in[1], min(fc._best_precision_fl(v, 1, t_in[1]) for v in nz))
                iw_bq_ = t_out == t_in and any(("BiquadFilter", "biquad", tuple(t_in), None, a_) in iw_domain()
                                               for a_ in (False, True)) and len(rows) <= 2 and\
                    all(str(p.get(k_, v_)).strip() == v_ for k_, v_ in BQ_DEFAULTS.items() if k_ != "BiQuadCoeffs") and\
                    iw_coef_ok("BiquadFilter", "biquad", bq_ct_([v for r_ in rows for v in r_[:3]]),
                               bq_ct_([v for r_ in rows for v in r_[4:6]]))
                if not iw_bq_ and "iw" in classes:
                    classes = tuple(c_ for c_ in classes if c_ != "iw")
                    if not classes:
                        _refuse(where, ('BiquadFilter on a %s input: MATLAB results cover this input '
                            'with every parameter but BiQuadCoeffs at the library default, the '
                            'output in the input type, one or two sections and coefficient '
                            'magnitudes of the supported scale only; this configuration is not supported yet (not verified against MATLAB)') % ("fixdt(%d,%d,%d)" % tuple(t_in)))
                rec_outs = {c: o for c, o in (("old", (1, 16, 10)), ("dense", REC_DENSE_OUT)) if c in classes}
                if iw_bq_:


                    info.setdefault("iw_bq_sections", {})[n] = len(rows)
                    cls = "iw"
                elif t_out == t_in:
                    cls = "old" if "old" in classes else "dense" if "dense" in classes else classes[0]
                elif "kp" in classes and t_out in REC_KP_OUT:
                    cls = "kp"
                elif t_out in rec_outs.values():
                    cls = [c for c, o in rec_outs.items() if o == t_out][0]
                else:


                    _refuse(where + ".outputMode", "BiquadFilter output fixdt(%d,%d,%d) on a fixdt(%d,%d,%d) input: supported "
                            "with the accumulator's type and %s only; this configuration is not supported yet (not verified against MATLAB)"
                            % (t_out + t_in + (" / ".join("fixdt(%d,%d,%d)" % o for o in rec_outs.values()),)))
                if cls == "kp":
                    if len(rows) != 1:
                        _refuse(where + ".BiQuadCoeffs", "BiquadFilter on this input type: one section supported "
                                "")
                    kp_coverage(list(rows[0][:3]), [1.0] + list(rows[0][4:]), where + ".BiQuadCoeffs", sets=KP_BQ_SETS)
                icv = _vals(p["IC"], where + ".IC")
                if len(icv) != 1:
                    _refuse(where + ".IC", "BiquadFilter IC %s: a scalar IC is supported" % p["IC"])
                if icv[0] != 0:


                    if "dense" in classes and t_out in (t_in, REC_DENSE_OUT):
                        cls = "dense"
                    else:
                        _refuse(where + ".IC", "BiquadFilter IC %s on a fixdt(%d,%d,%d) input with this output: a non-zero IC "
                                'is supported on fixdt(1,8,6), fixdt(1,10,8), fixdt(1,12,10) inputs only'
                                "; this configuration is not supported yet (not verified against MATLAB)" % ((p["IC"],) + t_in))
                ic0 = _quant(icv[0], t_in)
                if cls == "dense" and st != "Direct form II transposed":

                    _refuse(where + ".IIRFiltStruct", "BiquadFilter %s on a fixdt(%d,%d,%d) input: the small inputs were "
                            "supported with Direct form II transposed only" % ((st,) + t_in))
            except G_.GraphError:
                if why129 is not None:
                    raise
                cls = None
        if cls is None:
            cls, ic0 = "bq129", Fraction(0)
        sv = _vals(p["ScaleValues"], where + ".ScaleValues")
        if not ((len(sv) == 1 and sv[0] == 1) or len(sv) == ns + 1):


            _refuse(where + ".ScaleValues", "BiquadFilter ScaleValues %s for %d section(s): supported as 1 or as %d values "
                    "(one per section and one for the output); this configuration is not supported yet (not verified against MATLAB)" % (p["ScaleValues"], ns, ns + 1))
        if len(sv) == 1 and ns > 1 and sv[0] != 1:
            _refuse(where + ".ScaleValues", "one scale value for %d sections: not supported yet; give one per section "
                    "(and one for the output)" % ns)
        if len(sv) not in (1, ns, ns + 1):
            _refuse(where + ".ScaleValues", "%d scale values for %d sections (one per section, or one more)"
                    % (len(sv), ns), "BAD_PARAM")



        tsc = (1, wl, bq_coef_fl([v for v in sv if v != 1], wl))
        if len(sv) == ns + 1 and sv[ns] != 1 and (sv[ns] <= 0 or not math.log2(sv[ns]).is_integer()):


            _refuse(where + ".ScaleValues", "BiquadFilter output scale value %s (the last of ScaleValues): supported as 1 "
                    "or a power of two only; scale the coefficients instead, or this configuration is not supported yet (not verified against MATLAB)"
                    % ("%g" % float(sv[ns])))
        sv0_ = list(sv)
        sv = [v if v == 1 else _quant(v, tsc) for v in sv]


        for i_, r_ in enumerate(rows):
            for c_, v_ in enumerate(r_):
                loc_ = "%s.BiQuadCoeffs[%d]" % (where, c_ + 1) if ns == 1 else\
                    "%s.BiQuadCoeffs[%d,%d]" % (where, i_ + 1, c_ + 1)
                coef_note(pnotes, loc_, v_, Fraction(1) if c_ == 3 else _quant(v_, tnc if c_ < 3 else tdc),
                          tnc if c_ < 3 else tdc, WHY_BIQUAD)
        for j_, (v_, q_) in enumerate(zip(sv0_, sv)):
            coef_note(pnotes, elem_loc(where, "ScaleValues", j_, len(sv0_)), v_, q_, tsc, WHY_BIQUAD)
        coef_note(pnotes, where + ".IC", icv[0], ic0, t_in, WHY_BIQUAD)
        src = [ln for ln in lines if ln.get("dst") == n]
        if len(src) != 1:
            _refuse(where, "BiquadFilter takes exactly one input", "BAD_CONNECTION")
        x = (src[0]["src"], int(src[0].get("sport", 1)))
        info.setdefault("iir_inputs", []).append((n, x))
        info.setdefault("iir_class", {})[n] = cls


        R = {"RndMeth": "Floor" if rm == "Simplest" else rm, "SaturateOnIntegerOverflow": ovf}
        fx = lambda t: "fixdt(%d,%d,%d)" % t
        new, nl = {}, []
        pre = INTERNAL + n + "/"

        def w(s_, d, dp=1):
            nl.append(dict({"src": s_[0] if isinstance(s_, tuple) else s_, "dst": d, "dport": dp},
                           **({"sport": s_[1]} if isinstance(s_, tuple) and s_[1] != 1 else {})))

        def gain(tag, v, tc, inp):
            nm = pre + tag
            new[nm] = dict({"type": "Gain", "Gain": _lit(v), "ParamDataTypeStr": fx(tc), "OutDataTypeStr": fx(t_in)}, **R)
            w(inp, nm)
            return nm

        def total(tag, signs, ins):
            if ovf == "on" and len(ins) > 2:


                acc_ = total(tag + "_p1", signs[:2], ins[:2])
                for j_ in range(2, len(ins)):
                    acc_ = total(tag if j_ == len(ins) - 1 else tag + "_p%d" % j_, "+" + signs[j_], [acc_, ins[j_]])
                return acc_
            nm = pre + tag
            new[nm] = dict({"type": "Sum", "Inputs": signs, "AccumDataTypeStr": fx(t_in), "OutDataTypeStr": fx(t_in)}, **R)
            for j, s_ in enumerate(ins):
                w(s_, nm, j + 1)
            return nm

        def delay(tag, inp):
            nm = pre + tag
            new[nm] = {"type": "UnitDelay", "InitialCondition": _lit(ic0)}
            w(inp, nm)
            return nm

        def conv(nm, t, inp):
            new[nm] = dict({"type": "DataTypeConversion", "OutDataTypeStr": fx(t)}, **R)
            w(inp, nm)
            return nm

        final_g = sv[ns] if len(sv) == ns + 1 and sv[ns] != 1 else None
        v = x
        for k, r in enumerate(rows):
            g = sv[k] if k < len(sv) and len(sv) > 1 or (len(sv) == 1 and k == 0) else Fraction(1)
            if g != 1:
                v = gain("g%d" % k, g, tsc, v)
            b0, b1, b2, _a0, a1, a2 = r
            b0, b1, b2 = (_quant(c, tnc) for c in (b0, b1, b2))
            a1, a2 = (_quant(c, tdc) for c in (a1, a2))
            last = k == ns - 1 and final_g is None
            t_sec = t_out if last else t_in
            yk = n if last else pre + "y%d" % k
            if st == "Direct form II transposed":
                acc = pre + "acc%d" % k
                s1, s2 = pre + "s1_%d" % k, pre + "s2_%d" % k
                total("acc%d" % k, "++", [gain("b0_%d" % k, b0, tnc, v), s1])
                t2 = total("t2_%d" % k, "+-", [gain("b2_%d" % k, b2, tnc, v), gain("a2_%d" % k, a2, tdc, acc)])
                delay("s2_%d" % k, t2)
                t1 = total("t1_%d" % k, "++-", [gain("b1_%d" % k, b1, tnc, v), s2, gain("a1_%d" % k, a1, tdc, acc)])
                delay("s1_%d" % k, t1)
                conv(yk, t_sec, acc)
            elif st == "Direct form II":
                wsum = pre + "w%d" % k
                d1, d2 = pre + "d1_%d" % k, pre + "d2_%d" % k
                total("w%d" % k, "+--", [v, gain("a1_%d" % k, a1, tdc, d1), gain("a2_%d" % k, a2, tdc, d2)])
                delay("d1_%d" % k, wsum)
                delay("d2_%d" % k, d1)
                acc = total("acc%d" % k, "+++", [gain("b0_%d" % k, b0, tnc, wsum), gain("b1_%d" % k, b1, tnc, d1),
                                                  gain("b2_%d" % k, b2, tnc, d2)])
                conv(yk, t_sec, acc)
            elif transposed_i:


                pole1 = pre + "pole1_%d" % k
                pole2 = pre + "pole2_%d" % k
                zero1 = pre + "zero1_%d" % k
                zero2 = pre + "zero2_%d" % k
                wsum = total("w%d" % k, "++", [v, pole1])
                pa1 = gain("a1_%d" % k, a1, tdc, wsum)
                pa2 = gain("a2_%d" % k, a2, tdc, wsum)
                delay("pole1_%d" % k, total("feedback1_%d" % k, "+-", [pole2, pa1]))
                delay("pole2_%d" % k, total("feedback2_%d" % k, "-", [pa2]))
                delay("zero1_%d" % k, total("feedforward1_%d" % k, "++",
                                             [gain("b1_%d" % k, b1, tnc, wsum), zero2]))
                delay("zero2_%d" % k, gain("b2_%d" % k, b2, tnc, wsum))
                acc = total("acc%d" % k, "++", [gain("b0_%d" % k, b0, tnc, wsum), zero1])
                conv(yk, t_sec, acc)
            else:
                x1 = delay("x1_%d" % k, v)
                x2 = delay("x2_%d" % k, x1)
                y1 = pre + "y1_%d" % k
                y2 = pre + "y2_%d" % k
                acc = total("acc%d" % k, "+++--", [gain("b0_%d" % k, b0, tnc, v), gain("b1_%d" % k, b1, tnc, x1),
                                                    gain("b2_%d" % k, b2, tnc, x2), gain("a1_%d" % k, a1, tdc, y1),
                                                    gain("a2_%d" % k, a2, tdc, y2)])
                conv(yk, t_sec, acc)

                delay("y1_%d" % k, acc)
                delay("y2_%d" % k, y1)
            v = yk
        if final_g is not None:
            conv(n, t_out, gain("gout", final_g, tsc, v))
        lines = [ln for ln in lines if ln.get("dst") != n] + nl
        blocks.pop(n)
        blocks.update(new)
    return _with_notes(dict(spec, blocks=blocks, lines=lines), pnotes)
