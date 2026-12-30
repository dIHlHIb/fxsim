"""Discrete Filter / Discrete Transfer Fcn, lowered to engine blocks.

What is answered (fitted to the recordings, every recorded step equal):
- Discrete Filter: FilterStructure 'Direct form II' (the library default), 'Direct form I', 'Direct form II
  transposed'; Discrete Transfer Fcn: 'Direct form II' (its library default; the numerator is a polynomial in z, so a
  shorter numerator is aligned to the right -- recordings).
- a0 = 1 (the leading denominator coefficient after quantisation); a0 = 2 only in its recorded cells (A0_TWO_CELLS,
  the dense class), any other a0 refused.
- the internal types (StateDataTypeStr, NumCoefDataTypeStr, DenCoefDataTypeStr, NumProductDataTypeStr,
  DenProductDataTypeStr, NumAccumDataTypeStr, DenAccumDataTypeStr, MultiplicandDataTypeStr, OutDataTypeStr) explicit
  fixdt or left to the library (typed(), below: resolved from the input type when compile() knows it);
- RndMeth Floor / Nearest / Zero, SaturateOnIntegerOverflow on / off; one signed fixed-point scalar input;
  InitialStates a scalar (Direct form I: the numerator states; InitialDenominatorStates 0; Direct form II and II
  transposed: every state).
Arithmetic: every product is cast to its product type, sums are formed in the accumulator type, the state
is the denominator sum cast to the state type (Direct form II), the output the numerator sum cast to the output type.
- Direct form II: w = DenAcc(x - sum a_k w[n-k]) -> State; y = NumAcc(sum b_k w[n-k]) -> Out.
- Direct form I: v = NumAcc(sum b_k x[n-k]) -> DenAcc; y = Out(DenAcc(v - sum a_k y[n-k])); x history in the input
  type (initial: InitialStates), y history in the output type (initial: InitialDenominatorStates).
- Direct form II transposed: y = Out(NumAcc(b0 x + s1)); s_k = State(DenAcc(NumProd(b_k x) + s_{k+1} - DenProd(a_k y))).
'Direct form I transposed' is refused: 3 of its 7 recordings (narrow types, Floor) are not reproduced yet."""
import json
import exact_log2
import math
import os
import re
from fxpattern import Late
from fractions import Fraction

TYPES = ("DiscreteFilter", "DiscreteTransferFcn")
TYPE_KEYS = ("StateDataTypeStr", "NumCoefDataTypeStr", "DenCoefDataTypeStr", "NumProductDataTypeStr",
             "DenProductDataTypeStr", "NumAccumDataTypeStr", "DenAccumDataTypeStr", "MultiplicandDataTypeStr",
             "OutDataTypeStr")
PARAMS = ("Numerator", "Denominator", "InitialStates", "InitialDenominatorStates", "FilterStructure", "a0EqualsOne",
          "RndMeth", "SaturateOnIntegerOverflow", "SampleTime", "NumeratorSource", "DenominatorSource",
          "InitialStatesSource", "InputProcessing", "ExternalReset", "LockScale", "NumCoefMin", "NumCoefMax",
          "DenCoefMin", "DenCoefMax", "OutMin", "OutMax") + TYPE_KEYS
# the library values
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
_FIX = Late(r"^fixdt\(\s*([01])\s*,\s*(\d+)\s*,\s*(-?\d+)\s*\)$")


def has(spec):
    return any(isinstance(b, dict) and b.get("type") in TYPES + ("BiquadFilter",)
               for b in (spec.get("blocks") or {}).values())


def _refuse(where, msg, code="UNSUPPORTED"):
    import fxgraph_lib as G
    raise G.GraphError(code, where, msg)


def _numeric_rows(text, where):
    """Evaluate the dialog value before applying the block's row/section rules."""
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
    """A parameter value in its type (Simulink: nearest, ties up; saturated -- the overflow rule is the engine's)."""
    s, w, f = t
    q = v * Fraction(2) ** f
    n = (q + Fraction(1, 2)).numerator // (q + Fraction(1, 2)).denominator
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    return Fraction(min(max(n, lo), hi)) / Fraction(2) ** f


def coef_fl(vals, wl):
    """The fraction length of Discrete Filter / Discrete Transfer Fcn's 'Inherit via internal rule' coefficient type
    (signed, the input's word length wl): the best precision that holds every non-zero value of the vector. A
    negative value must fit before it is rounded, as a Gain parameter does (fxcore.gain_param_fl): Simulink stores
    [-1.002 0.5] on an 8-bit input as sfix8_En6 in both blocks (-1.002 * 2^7 rounds to -128, which fits, but is
    below it before rounding; the rounded value fitting would give sfix8_En7)."""
    import fxcore as fc
    return min(fc.gain_param_fl(v, 1, wl, False) for v in vals)


def _lit(v):
    return repr(float(v)) if v.denominator & (v.denominator - 1) == 0 else str(v)


# the Biquad Filter (DSP System Toolbox) rounds its coefficients without Simulink's parameter precision loss warning
# (none of the recorded Biquads with run-time coefficients warns)
WHY_BIQUAD = "rounded to the type's precision (the Biquad Filter gives no precision-loss warning)"


def coef_note(notes, loc, written, used, t, why_round="rounded to the type's precision"):
    """recordings (parameter_quantization): a coefficient used other than as written -- rounded into its coefficient type
    (inherited: the type the library rule chose; or written), or saturated to its bound -- is reported under the
    user's parameter location in fxgraph_lib._param_note's form (the lowered Gains carry the value already used)."""
    import fxgraph_lib as G
    # (MATLAB reads the coefficient text as a double: a decimal literal that is the used value's double, such as
    # 0.4146995544433594 in fixdt(1,18,18), is used as written -- it is not reported as rounded)
    written, used = Fraction(float(written)), Fraction(used)
    if used == written:
        return
    s_, w_, f_ = t
    lo, hi = (-(1 << (w_ - 1)), (1 << (w_ - 1)) - 1) if s_ else (0, (1 << w_) - 1)
    x = written * Fraction(2) ** f_
    notes[loc] = {"written": G._fmt_num(written), "type": G._tstr(tuple(t)), "used": G._fmt_num(used),
                  "why": "saturated to the type's bound" if x < lo or x > hi else why_round}


def elem_loc(where, key, j, n):
    """design.blocks.<name>.<key>[j] (1-based) for element j of a list parameter of n elements; a scalar unindexed."""
    return "%s.%s" % (where, key) if n == 1 else "%s.%s[%d]" % (where, key, j + 1)


def _with_notes(spec, notes):
    import parameter_bounds
    return dict(spec, **{parameter_bounds.NOTES_KEY: notes}) if notes else spec


def rewrite(spec, info):
    spec = bq_rewrite(spec, info)
    return _rewrite(spec, info)


DFIIT = "Direct form II transposed"


def structure_why(t, st, allowed):
    """The refusal of a FilterStructure the lowering does not answer, saying what Simulink does with it."""
    if t == "DiscreteTransferFcn" and st == DFIIT:
        return "DiscreteTransferFcn FilterStructure %r: Simulink rejects it (unsupportedStructure: the transfer " \
            "function's structure must be 'Direct form II')" % st
    if t == "DiscreteFilter" and st == "Direct form I transposed":
        return "DiscreteFilter FilterStructure %r: Simulink runs it (two state " \
            "vectors), its arithmetic is not modelled; record its per-step states over a design span to open it " \
            "(answered: %s)" % (st, ", ".join(allowed))
    return "%s FilterStructure %r: answered for %s" % (t, st, ", ".join(allowed))


def _rewrite(spec, info):
    """spec with each Discrete Filter / Discrete Transfer Fcn replaced by Gain / Sum / Unit Delay / Data Type
    Conversion blocks named <block>\\x1d..., the output keeping the block's own name (a Data Type Conversion)."""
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
        unknown = sorted(set(b) - {"type", "_Pat", "_InCls", "_InKey"} - set(PARAMS))
        if unknown:
            _refuse(where + "." + unknown[0], "unknown parameter %s for %s" % (unknown[0], t), "BAD_PARAM")
        p = dict(DEFAULTS, **{k: str(v) for k, v in b.items() if k != "type"})
        for k, v in (("NumeratorSource", "Dialog"), ("DenominatorSource", "Dialog"), ("InitialStatesSource", "Dialog"),
                     ("InputProcessing", "Elements as channels (sample based)"), ("ExternalReset", "None"),
                     ("SampleTime", "-1"), ("a0EqualsOne", "off"), ("LockScale", "off")):
            if p[k].strip() != v:
                _refuse(where + "." + k, "%s %s %r: only %r was recorded" % (t, k, p[k], v))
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
            if k == "StateDataTypeStr" and ty[k] == XT_UNSIGNED_STATE and \
                    p["FilterStructure"].strip() == "Direct form II":   #
                _refuse(where + "." + k, ('%s Direct form II with the unsigned state %s: Simulink '
                    'rejects it (Simulink:Parameters:InvParamSetting / '
                    'UdtEvalsToUnsupportedFixdtSignMode); write a signed state type') % (t, p[k].strip()), "PORT_TYPE_INVALID")
            if not ty[k][0] or not 2 <= ty[k][1] <= (
                    96 if k == "DenAccumDataTypeStr" and b.get("_InCls") == "dfw" else
                    128 if b.get("_InCls") == "f5" and k != "OutDataTypeStr" else 64):
                _refuse(where + "." + k, "%s %s %r: signed types of 2 .. 64 bits were recorded" % (t, k, p[k]))
        rm = p["RndMeth"].strip()
        # (the dtw class: its recorded cells carry their own RndMeth, Convergent among them -- recordings,
        # checked against engine/dtf_wide_domain.json in _type_one; the dfw class likewise, against
        # engine/dfi_wide_domain.json, only where the numerator sum is not rounded -- fxiir.dfw_agree; the xt class
        # against its recorded cells in engine/iir_xt_domain.json)
        if rm not in ("Floor", "Nearest", "Zero") and not (b.get("_InCls") == "dfw" and rm in DFW_RND_ALL) and \
                not (b.get("_InCls") == "xt" and t == "DiscreteTransferFcn" and rm in XT_SPAN_RND) and \
                not (b.get("_InCls") == "dfii" and rm in DFII_RND) and b.get("_InCls") != "f5" and \
                not (rm == "Convergent" and b.get("_InCls") in ("dtw", "dfw", "xt",
                                                                                             "dfii")) and \
                not (b.get("_InCls") == "dfiit" and rm in DFIIT_RND_ALL):   # (dfiit: checked by dfiit_type)
            _refuse(where + ".RndMeth", "%s RndMeth %r: Floor, Nearest and Zero were recorded" % (t, rm))
        sat = p["SaturateOnIntegerOverflow"].strip()
        if sat not in ("on", "off"):
            _refuse(where + ".SaturateOnIntegerOverflow", "on or off", "BAD_PARAM")
        st = p["FilterStructure"].strip()
        allowed = ("Direct form II",) if t == "DiscreteTransferFcn" else \
            ("Direct form II", "Direct form I", "Direct form II transposed")
        if st not in allowed:
            _refuse(where + ".FilterStructure", structure_why(t, st, allowed),
                    "BAD_PARAM" if t == "DiscreteTransferFcn" and st == DFIIT else "UNSUPPORTED")
        pat = b.get("_Pat") or next((k for k, v in REC_EXPLICIT.items() if all(ty[k_] == v[k_] for k_ in _K)), None)
        # recordings-a coefficient outside its coefficient type stops Simulink (fxpParameterOverflow, default
        # diagnostics) -- the common parameter-overflow rule, as for a Gain parameter
        def fits():
            for key, tk in (("Numerator", "NumCoefDataTypeStr"), ("Denominator", "DenCoefDataTypeStr")):
                for v in _vals(p[key], where + "." + key):
                    G._param_overflow(float(v), ty[tk], where + "." + key, "%s %s: %s in %s" % (t, n, key, tk),
                                      mode=G.PARAM_OVERFLOW_DEFAULT)
        if pat is None:
            try:
                fits()   # (whatever the type set: before it is blamed)
            except G.GraphError as e:   # (the model's own diagnostics are not known here: no claim that Simulink stops in this one)
                _refuse(e.where, e.message.partition(" (Simulink stops")[0] + ": Simulink stops there under its default diagnostics, and this design is "
                        "not answered under other ones; write a value within the range, or a wider type")
            _refuse(where, ('%s with the explicit internal types %s is not answered in this design. This rule takes three recorded '
                'type sets, and another rule takes others in some settings (the three: State fixdt(1,24,16), coefficients fixdt(1,16,14), '
                'products fixdt(1,32,26), accumulators fixdt(1,40,26), multiplicand fixdt(1,24,16), '
                'output fixdt(1,16,10); another recording used State fixdt(1,24,18), '
                'coefficients fixdt(1,16,14) / fixdt(1,16,13), products and accumulators '
                'fixdt(1,32,24), output fixdt(1,16,12))') % (t, ", ".join("%s %s" % (k, p[k]) for k in _K)))
        cls_all = (b.get("_InCls") or ("dense" if pat == "dense" else "old")).split("+")
        # (the dfii class: its own span, checked by dfii_type)
        cls_ok = [c for c in cls_all if (t, st, pat, c) in REC_PATTERNS or (c == "dfii" and st == "Direct form II") or c == "f5" or
                  (c == "dfiit" and t == "DiscreteFilter" and st == DFIIT)]
        cls = cls_ok[0] if cls_ok else cls_all[0]
        if not cls_ok:
            # ("not recorded" was untrue where another recording holds the combination)
            _refuse(where, "%s %s with %s on a %s input: not among the combinations recorded for this input class, "
                    "so not answered; record this combination to open it"
                    % (t, st, _pat_text(pat), "small (8 / 10 / 12-bit dense map)" if cls == "dense" else "12 .. 16-bit"))
        if pat in ("dense", "inherited+prod") or cls == "dense":
            # the dense map ran the library rounding / overflow only
            if rm != "Floor" or sat != "off":
                _refuse(where + ".RndMeth", "%s with %s: recorded with RndMeth Floor and SaturateOnIntegerOverflow off "
                        "only; record this rounding to open it" % (t, _pat_text(pat)))
        fits()
        for key in ("Numerator", "Denominator"):
            if len(_vals(p[key], where + "." + key)) > REC_MAX_COEFS and cls not in ("dfii", "dfiit"):   # (DFII_ / DFIIT_N)
                _refuse(where + "." + key, ('%s with %d coefficients in %s: up to %d were '
                    'recorded; record a filter of this order to open it') % (t, len(_vals(p[key], where + "." + key)),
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
            # recordings (every a0 = 2 case equal): the coefficients are
            # kept as given and the feedback sum is divided by a0 (norm() below); only a0 = 2 was recorded
            _refuse(where + ".Denominator", "%s with a leading denominator coefficient %s (after quantisation to "
                    "DenCoefDataTypeStr): a0 = 1 and a0 = 2 were recorded"
                    "; record this a0 to open it, or divide the coefficients by a0" % (t, _lit(den[0])))
        if len(_vals(p["Numerator"], where + ".Numerator")) == 1 and len(_vals(p["Denominator"], where +
                                                                               ".Denominator")) == 1:
            # a filter without states (a gain) was not recorded
            _refuse(where, "%s without delays (one numerator and one denominator coefficient): not recorded; record "
                    "one to open it (or use a Gain)" % t)
        ic = _vals(p["InitialStates"], where + ".InitialStates")
        cls_ic = [c for c in cls_ok if (t, st, pat, c) in REC_IC_NONZERO]
        if (t, st, pat) == ("DiscreteFilter", "Direct form II", "inherited") and "old" in cls_ic and ic and \
                len(ic) == 1 and ic[0] != 0:
            # this cell is recorded on four designs only: bound to their input type, hardware, coefficients, initial
            # state, rounding and saturation
            # compared as parsed values (0.30 is 0.3), not as written text
            key_ = (b.get("_InKey"), tuple(_vals(p["Numerator"], where + ".Numerator")),
                    tuple(_vals(p["Denominator"], where + ".Denominator")), ic[0], rm, sat)
            if key_ not in {(k[0], tuple(Fraction(float(x)) for x in k[1].strip("[]").split()),
                             tuple(Fraction(float(x)) for x in k[2].strip("[]").split()), Fraction(float(k[3])), k[4],
                             k[5])
                            for k in REC_DF_II_INHERITED_IC}:
                cls_ic = [c for c in cls_ic if c != "old"]
        if ic and len(ic) == 1 and ic[0] != 0 and cls_ic:
            cls = cls_ic[0]
        elif ic and len(ic) == 1 and ic[0] != 0:
            # a non-zero initial state outside the recorded combinations
            _refuse(where + ".InitialStates", "%s %s with InitialStates %s and %s: a non-zero initial state was "
                    "recorded only in other combinations; record this one to open it"
                    % (t, st, _lit(ic[0]), _pat_text(pat)))
        dic = _vals(p["InitialDenominatorStates"], where + ".InitialDenominatorStates")
        if len(ic) != 1 or len(dic) != 1 or dic[0] != 0:
            _refuse(where + ".InitialStates", "%s initial states: a scalar InitialStates and "
                    "InitialDenominatorStates 0 were recorded" % t)
        src = [ln for ln in lines if ln.get("dst") == n]
        if len(src) != 1 or int(src[0].get("dport", 1)) != 1:
            _refuse(where, "%s takes exactly one input" % t, "BAD_CONNECTION")
        x = (src[0]["src"], int(src[0].get("sport", 1)))
        info.setdefault("iir_inputs", []).append((n, x))
        info.setdefault("iir_class", {})[n] = cls
        info.setdefault("iir_type", {})[n] = (t, st, pat)
        # (checked by post_compile, which knows the input type and the hardware: a0 = 2 only in its recorded cells)
        info.setdefault("iir_a0_ic", {})[n] = (
            den[0], ic[0], ty["StateDataTypeStr"], ty["OutDataTypeStr"] if pat == "inherited+out" else None, rm, sat,
            len(_vals(p["Numerator"], where + ".Numerator")), len(_vals(p["Denominator"], where + ".Denominator")))
        # (dfiit: Simplest acts as Floor at every rounding point -- recorded with saturation on and
        # off, equal at every step; read as Zero it differs at step 0)
        R = {"RndMeth": "Floor" if cls in ("dfiit", "f5") and rm == "Simplest" else rm, "SaturateOnIntegerOverflow": sat}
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
            """The block's own 1 / a0 (the coefficients are stored as given, a0 = 2
            divides the feedback sum): a Gain of 1 / a0 straight into the type k; a0 = 1 is a plain conversion."""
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
            # w0 = State(DenAcc(x - sum a_k w_k)); the delays hold w in the state type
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
                    '0), its output type is not recorded -- not answered'))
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
                    '0), its output type is not recorded -- not answered'))
            total("vsum", "+" * len(nterms), nterms, "NumAccumDataTypeStr", fx("NumAccumDataTypeStr"))
            ys = [n]
            for k in range(1, len(den)):
                ys.append(delay("y%d" % k, ys[-1], dic[0]))
            dterms = [pre + "vsum"] + [gain("a%d" % k, "DenCoefDataTypeStr", "DenProductDataTypeStr", den[k], ys[k])
                                       for k in range(1, len(den)) if den[k] != 0]
            total("ysum", "+" + "-" * (len(dterms) - 1), dterms, "DenAccumDataTypeStr", fx("DenAccumDataTypeStr"))
            norm(n, "OutDataTypeStr", pre + "ysum")
        else:   # Direct form II transposed
            # y = Out(NumAcc(b0 x + s1)); s_k = State(DenAcc(b_k x + s_{k+1} - a_k y)); s_k held by a Unit Delay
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
                s_in[k] = delay("s%d" % k, pre + "c%d" % k, ic[0])   # every state starts at InitialStates
            terms = [gain("b0", "NumCoefDataTypeStr", "NumProductDataTypeStr", num_[0], x)]
            if L:
                terms.append(pre + "s1")
            total("ysum", "+" * len(terms), terms, "NumAccumDataTypeStr", fx("NumAccumDataTypeStr"))
            norm(n, "OutDataTypeStr", pre + "ysum")
        lines = [ln for ln in lines if ln.get("dst") != n] + nl
        blocks.pop(n)
        blocks.update(new)
    return _with_notes(dict(spec, blocks=blocks, lines=lines), pnotes)


# recordings (after recordings): only the recorded shapes are answered. recordings: one
# signed fixed-point input of 12 or 16 bits with 8 .. 14 fraction bits, coefficient lists of up to 4 (Biquad: up to 2
# sections), a single-rate design at the base step. Outside them the refusal says what recording would open it.
REC_IN_WL, REC_IN_FL, REC_MAX_COEFS, REC_MAX_SECTIONS = (12, 16), (8, 14), 4, 2
# recordings (silent wrong outside the recordings): explicit internal types are answered only as the two
# recorded sets; inherited types only all left to the library, or with the recorded output fixdt(1,16,10); a
# non-zero InitialStates only with the (block, structure, pattern) it was recorded in; at least one delay
_K = ("StateDataTypeStr", "NumCoefDataTypeStr", "DenCoefDataTypeStr", "NumProductDataTypeStr", "DenProductDataTypeStr",
      "NumAccumDataTypeStr", "DenAccumDataTypeStr", "MultiplicandDataTypeStr", "OutDataTypeStr")
REC_EXPLICIT = {"wide": dict(zip(_K, ((1, 24, 16), (1, 16, 14), (1, 16, 14), (1, 32, 26), (1, 32, 26), (1, 40, 26),
                                      (1, 40, 26), (1, 24, 16), (1, 16, 10)))),
                "narrow": dict(zip(_K, ((1, 12, 8), (1, 10, 8), (1, 10, 8), (1, 20, 12), (1, 20, 12), (1, 20, 12),
                                        (1, 20, 12), (1, 12, 8), (1, 12, 8))))}
REC_INHERITED_OUT = (1, 16, 10)
# recordings (every stored value of each input type once, 256 .. 4096 steps): the
# input class "dense" is exactly these three types; the old class is the box above
REC_DENSE_IN = ((1, 8, 6), (1, 10, 8), (1, 12, 10))
# recordings (host, 1024 steps, 54 designs every step equal): three explicit product / accumulator sets, the
# rest left to the library (the first set: state and output explicit too), Direct form II / I / II transposed, inputs below
_PROD_ACC_KEYS = ("NumProductDataTypeStr", "DenProductDataTypeStr", "NumAccumDataTypeStr", "DenAccumDataTypeStr")
REC_PROD_ACC_SETS = (dict(zip(_PROD_ACC_KEYS + ("StateDataTypeStr", "OutDataTypeStr"), ["fixdt(1,32,28)"] * 6)),
            dict(zip(_PROD_ACC_KEYS, ("fixdt(1,32,28)", "fixdt(1,32,28)", "fixdt(1,40,28)", "fixdt(1,40,28)"))),
            dict(zip(_PROD_ACC_KEYS, ("fixdt(1,24,20)", "fixdt(1,24,20)", "fixdt(1,32,20)", "fixdt(1,32,20)"))))
REC_PROD_ACC_IN = ((1, 16, 14), (1, 16, 8))
# recordings (host, 512 steps): signed inputs beyond the 12 .. 16-bit class -- every internal type
# left to the library (inherited products are 32 bits, or 64 when the operand words add up to more than 32; the output
# the numerator accumulator), or that with the output fixdt(1,32,24) / fixdt(1,24,16): Direct form II, Transfer Fcn,
# Biquad. (Direct form I / II transposed with a written output: 9 of 72 differ by one or a few LSB -- refused)
REC_KP_IN = ((1, 32, 16), (1, 24, 12), (1, 18, 9), (1, 20, 16), (1, 8, 0), (1, 16, 15))
REC_KP_OUT = ((1, 32, 24), (1, 24, 16))
# Direct form I with every internal type inherited and the output written (host): the (input, output) pairs recorded
# -- recordings (its six inputs into 32/24, 24/16, 512 steps) and recordings (six
# inputs into 16/10, 16/12, 24/16, 32/24, 8192 steps); every step of all 132 equal with DFI_ACC (see rewrite)
REC_DFI_PAIRS = {(i, o) for i in REC_KP_IN for o in REC_KP_OUT} | \
    {(i, o) for i in ((1, 8, 6), (1, 10, 8), (1, 12, 10), (1, 16, 15), (1, 16, 8), (1, 24, 12))
     for o in ((1, 16, 10), (1, 16, 12), (1, 24, 16), (1, 32, 24))}
REC_DFI_IN = {i for i, _ in REC_DFI_PAIRS}
# the coefficient sets those recordings used (Floor, no saturation): independent native testing
# found the rule wrong on other coefficients inside the
# envelope (tiny / not exactly quantisable ones: the inherited coefficient types follow the values) and with Nearest
# + saturation -- only these sets are taken
REC_DFI_COEFS = {((0.0675, 0.135, 0.0675), (1.0, -1.143, 0.4128)), ((0.2929, 0.5858, 0.2929), (1.0, 0.0, 0.1716)),
                 ((0.25, 0.25), (1.0, -0.5)), ((0.2929, 0.5858, 0.2929), (1.0, -0.4, 0.1716))}
# its coefficient sets (the recordings sets): first / second order, numerator magnitudes up to 0.59, denominator
# coefficients up to 1.143, zero initial states, one Biquad section -- the class is answered within that envelope only
# (the recorded lesson: an opening covers each parameter's recorded range, not only the rule)
KP_MAX_TAPS, KP_MAX_NUM, KP_MAX_DEN = 3, 0.6, 1.15


# the coefficient sets recordings show (c1 / c2 / c3, Floor, no saturation): since the native
# slice of the DF I opening (other coefficients inside the
# envelope differ -- the inherited coefficient types follow the values) the kp class takes these sets only
KP_COEF_SETS = {((0.0675, 0.135, 0.0675), (1.0, -1.143, 0.4128)), ((0.2929, 0.5858, 0.2929), (1.0, 0.0, 0.1716)),
                ((0.25, 0.25), (1.0, -0.5))}
KP_BQ_SETS = {((0.0675, 0.135, 0.0675), (1.0, -1.143, 0.4128)), ((0.2929, 0.5858, 0.2929), (1.0, 0.0, 0.1716)),
              ((0.25, 0.25, 0.0), (1.0, -0.5, 0.0))}   # (Biquad rows, b2 / a2 written as 0)


def _strip0(v):
    v = list(v)
    while len(v) > 1 and v[-1] == 0:
        v.pop()
    return tuple(float(x) for x in v)


def kp_coverage(num, den, where, sets=KP_COEF_SETS):
    """sets None: the envelope only (Discrete Filter DF II / Transfer Fcn's kp class)"""
    if len(num) > KP_MAX_TAPS or len(den) > KP_MAX_TAPS or max(abs(v) for v in num) > KP_MAX_NUM or \
            (len(den) > 1 and max(abs(v) for v in den[1:]) > KP_MAX_DEN):
        _refuse(where, "a filter on this input type was recorded with first / second "
                "order sections, numerator magnitudes up to %s and denominator coefficients up to %s only; record "
                "these coefficients to open them" % (KP_MAX_NUM, KP_MAX_DEN))
    # compared exactly, element by element ([1 -0.5 0] is a second-order denominator, not the recorded
    # first-order [1 -0.5]); a Biquad passes its rows padded as recorded (KP_BQ_SETS)
    if sets is not None and (tuple(float(x) for x in num), tuple(float(x) for x in den)) not in set(sets):
        _refuse(where, "a filter on this input type was recorded with three coefficient "
                "sets only (%s): the inherited coefficient types follow the values, other sets inside that envelope "
                "differ; other coefficient sets are not supported yet" % "; ".join("%s / %s" % (list(a_), list(b_)) for a_, b_ in sorted(sets)))
REC_EXPLICIT["dense"] = dict(zip(_K, ((1, 24, 18), (1, 16, 14), (1, 16, 13), (1, 32, 24), (1, 32, 24), (1, 32, 24),
                                      (1, 32, 24), (1, 24, 18), (1, 16, 12))))
REC_DENSE_OUT, REC_DENSE_PROD = (1, 16, 12), (1, 24, 18)   # the dense map's output-only and product-only types
# (block, structure, pattern, input class): the inherited / output-only / product-only patterns and the explicit sets,
# as recorded equal at every step. Direct form I / II transposed with inherited types and a written output are not
# here: the dense map has them off by one LSB from step 1 (sfix8_En6) / 26 / 702 (sfix10_En8), rule not found
_DFS = (("DiscreteFilter", "Direct form II"), ("DiscreteTransferFcn", "Direct form II"))
_DFT = (("DiscreteFilter", "Direct form I"), ("DiscreteFilter", "Direct form II transposed"))
REC_PATTERNS = ({(t, st, p_, "old") for t, st in _DFS + _DFT for p_ in ("wide", "narrow")} |
                {(t, st, p_, "old") for t, st in _DFS for p_ in ("inherited", "inherited+out")} |
                {(t, st, p_, "dense") for t, st in _DFS for p_ in ("inherited", "inherited+out", "inherited+prod",
                                                                    "dense")} |
                {(t, st, p_, "dense") for t, st in _DFT for p_ in ("inherited+prod", "dense")} |
                {("DiscreteFilter", st, "prod_acc", "prod_acc") for st in ("Direct form II", "Direct form I",
                                                                    "Direct form II transposed")} |
                {(t, st, p_, "kp") for t, st in _DFS for p_ in ("inherited", "inherited+out")} |
                {(t, st, p_, "iw") for t, st in _DFS for p_ in ("inherited", "inherited+out")} |
                {("DiscreteFilter", "Direct form I", "inherited+out", "iw")} |
                {("DiscreteTransferFcn", "Direct form II", p_, "dtw") for p_ in ("inherited", "inherited+out")} |
                {(t, "Direct form II", "xt", "xt") for t in TYPES} |   #
                {("DiscreteFilter", "Direct form I", "inherited+out", "dfi"),
                 ("DiscreteTransferFcn", "Direct form II", "inherited+out", "dfi")} |
                {("DiscreteFilter", "Direct form I", "inherited+out", "dfw")})   # (engine/dfi_wide_domain.json)
# Discrete Filter Direct form II, every internal type inherited, a scalar non-zero InitialStates: the recorded designs
REC_DF_II_INHERITED_IC = {
    ("fixdt(1,16,8)|host", "[1.9 1.9 1.9]", "[1 -0.5 0.25]", "0.25", "Floor", "off"),
    ("fixdt(1,16,8)|host", "[0.5 0.25 0.125]", "[1 -0.5 0.25]", "0.3", "Floor", "off"),
    ("fixdt(1,16,8)|host", "[0.5 0.25 0.125]", "[1 -0.5 0.25]", "-0.3", "Nearest", "off"),
    ("fixdt(1,16,8)|host", "[0.5 0.25 0.125]", "[1 -0.5 0.25]", "0.1", "Floor", "off")}
REC_IC_NONZERO = {("DiscreteFilter", "Direct form I", "wide", "old"),
                  ("DiscreteFilter", "Direct form II transposed", "narrow", "old"),
                  ("DiscreteFilter", "Direct form II", "inherited+out", "old"),
                  # Discrete Filter Direct form II with every internal type inherited and a non-zero InitialStates:
                  # recorded (sfix16_En8, 0.25; sfix12_En10, 0.5 in the dense class; sfix16_En8 0.3 / -0.3 / 0.1), as
                  # the Transfer Fcn's entry below
                  ("DiscreteFilter", "Direct form II", "inherited", "old"),
                  ("DiscreteTransferFcn", "Direct form II", "wide", "old"),
                  ("DiscreteTransferFcn", "Direct form II", "narrow", "old"),
                  ("DiscreteTransferFcn", "Direct form II", "inherited", "old"),
                  ("DiscreteTransferFcn", "Direct form II", "inherited+out", "old")} | \
    {x for x in REC_PATTERNS if x[3] == "dense"}   # the dense map ran every pattern with InitialStates 0.5 too

# a0 = 2 (the leading denominator coefficient after quantisation; the coefficients are kept as given and the feedback
# sum is divided by a0 -- norm() in _rewrite). Answered only where it was recorded -- every a0 = 2 recording of these
# patterns is RndMeth Floor, saturation off, 2 or 3 coefficients:
# - the dense class: every pattern of the class on its three inputs, with InitialStates 0 and 0.5 (host);
# - the old class: Direct form II with every internal type left to the library (the output inherited, or the class's
#   written fixdt(1,16,10)), exactly these (block, pattern, input, written output or None, ASIC) cells; the value says
#   whether a0 = 2 was recorded there with a non-zero InitialStates too.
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
    """None, or (parameter, reason) when the filter n's a0 = 2 lies outside what was recorded (A0_TWO_CELLS above,
    with a non-zero InitialStates only where the cell recorded one)."""
    import fxgraph_lib as G
    a0, ic, t_st, tout, rm, sat, nn, nd = info.get("iir_a0_ic", {}).get(n) or (1, 0, None, None, "", "", 0, 0)
    t, st, pat = (info.get("iir_type", {}).get(n) or (None, None, None))
    if a0 != 2 or cls == "xt":   # (the xt class: its recorded shapes carry their a0, engine/iir_xt_domain.json)
        return None
    rec = "a0 = 2 was recorded with RndMeth Floor, saturation off and 2 or 3 coefficients, in the dense class " \
        "(inputs fixdt(1,8,6), fixdt(1,10,8), fixdt(1,12,10)) and, for Direct form II " \
        "with every internal type inherited, in the cells %s; record this one to open it, or divide the " \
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
        return "Denominator", "%s %s with a0 = 2 (%s on a %s input%s%s): not recorded -- %s" % (
            t, st, _pat_text(pat), G._tstr(t_in), " into %s" % G._tstr(tout) if tout else "",
            ", ASIC / FPGA" if asic else "", rec)
    if ic != 0 and not A0_TWO_CELLS[cell]:
        return "InitialStates", "%s %s with a0 = 2 and InitialStates %s on a %s input: this cell was recorded with " \
            "a0 = 2 and InitialStates 0 only (a0 = 2 with a non-zero initial state: InitialStates 0.5 on the dense " \
            "inputs); record it to open it" % (t, st, _lit(ic), G._tstr(t_in))
    return None


_IW = _IW_BITS = None


def iw_domain():
    """{(block, structure, input, output or None, asic)} recorded by recordings (engine/iir_wide_domain.json,
    generated by the regression check)"""
    global _IW, _IW_BITS
    if _IW is None:
        d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "iir_wide_domain.json"), encoding="utf-8"))
        _IW = {(c[0], c[1], tuple(c[2]), tuple(c[3]) if c[3] else None, bool(c[4])) for c in d["cells"]}
        _IW_BITS = {k: {g: set(v) for g, v in gv.items()} for k, gv in d["coef_int_bits"].items()}
    return _IW


def iw_coef_ok(block, st, num_t, den_t):
    """the library coefficient types (best precision at the input's word) follow the values;
    the iw class takes a design only when both types have integer bits (word - fraction) seen in that block /
    structure's runs (engine/iir_wide_domain.json coef_int_bits)."""
    iw_domain()
    r = _IW_BITS.get("%s|%s" % (block, st), {})
    return num_t[1] - num_t[2] in r.get("num", ()) and den_t[1] - den_t[2] in r.get("den", ())


_DTW = None


def dtw_domain():
    """{(input, written output or None, asic, RndMeth, saturation): {"counts", "num_bits", "den_bits"}} -- the
    Discrete Transfer Fcn wide class (engine/dtf_wide_domain.json, generated by the regression check from
    the recordings; recordings)"""
    global _DTW
    if _DTW is None:
        d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dtf_wide_domain.json"), encoding="utf-8"))
        _DTW = {(tuple(c["cell"][0]), tuple(c["cell"][1]) if c["cell"][1] else None, bool(c["cell"][2]), c["cell"][3],
                 c["cell"][4]): {"counts": {tuple(x) for x in c["counts"]}, "num_bits": set(c["num_bits"]),
                                 "den_bits": set(c["den_bits"]),
                                 "shapes": {tuple(x) for x in c.get("shapes", [])}} for c in d["cells"]}
    return _DTW


def dtw_reason(t_in, tout_given, asic, rm, sat, num, den, tnc, tdc):
    """None when a Discrete Transfer Fcn (Direct form II, every internal type inherited but the output, a0 = 1,
    InitialStates 0) lies in the dtw class's recorded domain, else the reason it does not. num / den: the coefficient
    values quantised to tnc / tdc (the library's best-precision types at the input's word).
    - the cell (input, written output or none, hardware, RndMeth, saturation) was recorded and model reading (a)
      reproduced it (the regression check);
    - (numerator count, denominator count) and the coefficient types' integer bits were recorded in that cell;
    - the worst-case sums (state = input type, |w| <= 2^(I-1)) must fit their accumulators, except the denominator
      sum on the host with saturation off: recordings (12 designs, s16En14 / s32En30, Floor / Nearest,
      2,192 overflowing steps) witnessed it wrapping in the accumulator before the state cast (reading (a); the
      'saturate the accumulator first' reading differs on all 12). The numerator accumulator overflowed on two host
      16-bit designs only, the denominator one with saturation on or on ASIC never: those must fit."""
    c = dtw_domain().get((tuple(t_in), tout_given, bool(asic), rm, sat))
    if c is None:
        return "this (input, output, hardware, RndMeth, saturation) cell was not recorded"
    if (len(num), len(den)) not in c["counts"]:
        return "%d numerator / %d denominator coefficients: recorded in this cell with %s" % (
            len(num), len(den), ", ".join("%d / %d" % x for x in sorted(c["counts"])))
    if (len(num), len(den), tnc[1] - tnc[2], tdc[1] - tdc[2]) not in c["shapes"]:
        # (the recorded whole tuple of counts and integer bits, not each value seen separately)
        return "%d / %d coefficients with %d / %d integer bits (numerator / denominator): not recorded together in " \
            "this cell (recorded: %s)" % (len(num), len(den), tnc[1] - tnc[2], tdc[1] - tdc[2],
                                          ", ".join("%d/%d %d/%d" % x for x in sorted(c["shapes"])))
    if tnc[1] - tnc[2] not in c["num_bits"] or tdc[1] - tdc[2] not in c["den_bits"]:
        return "coefficient types with %d / %d integer bits (numerator / denominator): recorded in this cell with " \
            "%s / %s" % (tnc[1] - tnc[2], tdc[1] - tdc[2], sorted(c["num_bits"]), sorted(c["den_bits"]))
    if den[0] != 1:
        return "a0 = %s after quantisation: a0 = 1 was recorded in this class" % _lit(den[0])
    w_, f_ = t_in[1], t_in[2]
    top = Fraction(2) ** (w_ - 1 - f_)   # |x|, |w| <= top (state = input type)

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
    """{(input, written output, asic, RndMeth, saturation): {(numerator count, denominator count, numerator coefficient
    integer bits, denominator coefficient integer bits): {"num_ovf": bool, "den_ovf": bool}}} -- the Discrete Filter
    Direct form I class 'dfw' (engine/dfi_wide_domain.json, generated by the regression check from the
    recordings; recordings)"""
    global _DFW, _DFW_IN
    if _DFW is None:
        d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dfi_wide_domain.json"), encoding="utf-8"))
        _DFW_IN = {tuple(t) for t in d["inputs"]}
        _DFW = {(tuple(c["cell"][0]), tuple(c["cell"][1]), bool(c["cell"][2]), c["cell"][3], c["cell"][4]):
                {tuple(s["shape"]): {"num_ovf": s["num_ovf"], "den_ovf": s["den_ovf"]} for s in c["shapes"]}
                for c in d["cells"]}
    return _DFW


def dfw_types(t_in, tout, asic, tnc, tdc, n_num, n_den):
    """Rule R of recordings (Discrete Filter Direct form I, every internal type inherited, the output
    written): (numerator product, numerator accumulator, denominator product, denominator accumulator, the
    denominator accumulator of the 'two 64-bit products: numerator fraction, capped' candidate or None).
    - products exact: fraction = the operands' fractions added; host 32 bits, or 64 when the operand words add up to
      more; ASIC the operand words added;
    - numerator accumulator at the numerator product's fraction: host its product's word, ASIC the product plus
      ceil(log2(numerator count)) guard bits;
    - denominator accumulator: host -- the fraction of the product type with more integer bits (equal: the coarser),
      32 bits when that fraction and the larger integer bits fit in 32 and both products are 32 bits; else 64 bits
      with the finer product fraction, cut to what the larger integer bits leave (the same as the first reading
      wherever the 64-bit product has the more integer bits; a 32-bit numerator product with more integer bits than
      a 64-bit denominator product differs: 3 grid recordings, every step equal only with this reading); ASIC -- the
      denominator product's
      fraction, wide enough for the numerator sum's and the denominator product's integer bits plus
      ceil(log2(denominator count)) guard bits."""
    if asic:
        tnp = (1, tnc[1] + t_in[1], tnc[2] + t_in[2])
        tdp = (1, tdc[1] + tout[1], tdc[2] + tout[2])
        tna = (1, tnp[1] + (n_num - 1).bit_length(), tnp[2])
        fda = max(tna[2], tdp[2])   # the finer of the two
        tda = (1, fda + max(tna[1] - tna[2], tdp[1] - tdp[2]) + (n_den - 1).bit_length(), fda)
        return tnp, tna, tdp, tda, None
    tnp = (1, 32 if tnc[1] + t_in[1] <= 32 else 64, tnc[2] + t_in[2])
    tdp = (1, 32 if tdc[1] + tout[1] <= 32 else 64, tdc[2] + tout[2])
    i_n, i_d = tnp[1] - tnp[2], tdp[1] - tdp[2]
    f = tnp[2] if i_n > i_d else tdp[2] if i_d > i_n else min(tnp[2], tdp[2])
    if f + max(i_n, i_d) <= 32 and max(tnp[1], tdp[1]) <= 32:
        tda = (1, 32, f)
    else:
        tda = (1, 64, min(max(tnp[2], tdp[2]), 64 - max(i_n, i_d)))
    v4 = None
    if tnp[1] == tdp[1] == 64:
        v4 = (1, 64, min(tnp[2], 64 - max(tnc[1] + t_in[1] - tnp[2], tdc[1] + tout[1] - tdp[2])))
    return tnp, tnp, tdp, tda, v4


def dfw_agree(asic, rm, tnp, tdp, tda, tout):
    """None where the four candidate rules that reproduce every recorded run (
    R with the Convergent numerator-sum cast toward zero / toward +inf, R with an exact 64-bit join, R with the
    capped numerator fraction for two 64-bit products) and R itself give the same answer at every step; else why not.
    The numerator sum is cast into the denominator accumulator; it loses bits when that fraction is coarser than the
    numerator product's ('lossy'). Lossy + Convergent: the candidates round that cast differently. Lossy + Nearest /
    Zero with a 64-bit denominator accumulator or two 64-bit host products: the exact-join / capped-fraction candidates
    round once where R rounds twice. Lossy + Floor: nested floors agree when the output fraction is not finer than the
    accumulator's. (The overflow side is dfw_reason's: those two candidates must not overflow at all.)"""
    lossy = tda[2] < tnp[2]
    join64_ = tda[1] == 64 or (not asic and tnp[1] == 64 and tdp[1] == 64)
    if lossy and rm == "Convergent":
        return ('RndMeth Convergent with the numerator sum rounded into the denominator accumulator '
            '(fraction %d to %d): the candidate rules that reproduce every recording '
            'differ there (the distinguishing value occurred at step 1979 in one recording)') % (tnp[2], tda[2]), join64_
    if lossy and rm != "Floor" and join64_:
        return "RndMeth %s with the numerator sum rounded into a 64-bit denominator accumulator (fraction %d to %d): " \
            "the candidate rules that reproduce every recording (one rounding or two) are not separated by any " \
            "recording there" % (rm, tnp[2], tda[2]), join64_
    if lossy and tout[2] > tda[2]:
        return "an output fraction (%d) finer than the denominator accumulator's (%d): not recorded" % (
            tout[2], tda[2]), join64_
    return None, join64_


# the dfw span: Discrete Filter Direct form I, every internal type left to the library and the output written, outside
# the recorded cells of engine/dfi_wide_domain.json -- the native grid FLTG (300 designs: 198 answered, every step and
# the compiled output type equal; inputs 4 .. 32 bits, outputs 6 .. 40 bits, 1 .. 4 / 2 .. 4 coefficients, every
# rounding, saturation on / off, host and ASIC / FPGA, each type parameter omitted or written as its library token,
# inputs direct or through a conversion, outputs direct, typed or through a back-propagating conversion). Each axis
# lists what that grid ran, per hardware.
DFW_SPAN_IN_WL = (4, 32)   # signed inputs, fraction 0 .. the word length
DFW_SPAN_OUT_WL = {False: (6, 40), True: (6, 37)}   # the written signed output
DFW_SPAN_OUT_FL = {False: (1, 39), True: (0, 35)}
DFW_SPAN_OUT_IB = {False: (-2, 23), True: (-2, 24)}   # output integer bits (word - fraction)
DFW_SPAN_SHIFT = {False: (-39, 34), True: (-25, -2)}   # output fraction - denominator accumulator fraction
DFW_SPAN_NUM_N, DFW_SPAN_DEN_N = (1, 4), (2, 4)
DFW_SPAN_NUM_IB, DFW_SPAN_DEN_IB = (-9, 5), (2, 3)   # coefficient type integer bits
DFW_RND_ALL = ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest")
DFW_SPAN_RND = {False: frozenset((r, s_) for r in DFW_RND_ALL for s_ in ("on", "off")),
                True: frozenset((r, s_) for r in DFW_RND_ALL for s_ in ("on", "off")) - {("Convergent", "on")}}


def dfw_span_input(t_in):
    return isinstance(t_in, tuple) and len(t_in) == 3 and t_in[0] == 1 and \
        DFW_SPAN_IN_WL[0] <= t_in[1] <= DFW_SPAN_IN_WL[1] and 0 <= t_in[2] <= t_in[1]


def dfw_span_why(t_in, tout, asic, rm, sat, num, den, tnc, tdc, tda):
    """None when the design lies in the dfw span (above), else what is outside it."""
    hw_ = "ASIC/FPGA" if asic else "the host"
    rng = lambda v, r: r[0] <= v <= r[1]
    if not dfw_span_input(tuple(t_in)):
        return "input %s (recorded: signed inputs of %d .. %d bits, fraction 0 .. the word length)" % (
            "fixdt(%d,%d,%d)" % tuple(t_in), DFW_SPAN_IN_WL[0], DFW_SPAN_IN_WL[1])
    if not (tout[0] == 1 and rng(tout[1], DFW_SPAN_OUT_WL[asic]) and rng(tout[2], DFW_SPAN_OUT_FL[asic]) and
            rng(tout[1] - tout[2], DFW_SPAN_OUT_IB[asic]) and rng(tout[2] - tda[2], DFW_SPAN_SHIFT[asic])):
        return "the output fixdt(%d,%d,%d) with a denominator accumulator of fraction %d on %s (recorded: signed " \
            "outputs of %d .. %d bits, fraction %d .. %d, %d .. %d integer bits, %d .. %d bits finer than the " \
            "accumulator)" % (tout + (tda[2], hw_) + DFW_SPAN_OUT_WL[asic] + DFW_SPAN_OUT_FL[asic] + DFW_SPAN_OUT_IB[asic] +
                              DFW_SPAN_SHIFT[asic])
    if not (rng(len(num), DFW_SPAN_NUM_N) and rng(len(den), DFW_SPAN_DEN_N)):
        return "%d numerator / %d denominator coefficients (recorded: %d .. %d / %d .. %d)" % (
            (len(num), len(den)) + DFW_SPAN_NUM_N + DFW_SPAN_DEN_N)
    if not (rng(tnc[1] - tnc[2], DFW_SPAN_NUM_IB) and rng(tdc[1] - tdc[2], DFW_SPAN_DEN_IB)):
        return "coefficient types with %d / %d integer bits (recorded: %d .. %d / %d .. %d)" % (
            (tnc[1] - tnc[2], tdc[1] - tdc[2]) + DFW_SPAN_NUM_IB + DFW_SPAN_DEN_IB)
    if (rm, sat) not in DFW_SPAN_RND[asic]:
        return "RndMeth %s with saturation %s on %s (not recorded)" % (rm, sat, hw_)
    for nm, tc, tx in (("numerator", tnc, t_in), ("denominator", tdc, tout)):
        if not asic and tc[1] + tx[1] > 64:
            # (a native search: sfix32 input, fixdt(1,37,36) output -- the 64-bit product at the operands' added
            # fraction wraps where Simulink's does not, from step 1 on; Simulink's product and accumulator types
            # there are not recorded)
            return "the %s product's operands add up to %d bits (over 64) on the host: Simulink's product and " \
                "accumulator types there are not recorded" % (nm, tc[1] + tx[1])
    return None


def dfw_reason(t_in, tout, asic, rm, sat, num, den, tnc, tdc, span=False):
    """None when a Discrete Filter Direct form I (every internal type inherited, the output written, a0 = 1,
    InitialStates / InitialDenominatorStates 0) lies in the dfw class's declared domain, else the reason it does not.
    span: outside the recorded cells / shapes the dfw span (dfw_span_why) stands for them, with no overflow witnessed.
    num / den: the coefficient values quantised to tnc / tdc (the library's best-precision types at the input's word).
    - the cell (input, output, hardware, RndMeth, saturation) and, in it, the shape (numerator count, denominator
      count, the coefficient types' integer bits) were recorded, every recorded run of that shape reproduced by every
      surviving candidate (the regression check);
    - dfw_agree: the surviving candidates agree on this design;
    - every type fits 64 bits;
    - the worst-case sums (|x| <= 2^(I_in-1), |y| <= 2^(I_out-1)) fit their accumulators. The numerator accumulator
      may overflow where that was witnessed in a recorded run of the same cell and shape (every candidate shares it;
      recordings wrap at 32 bits). The denominator sum must always fit -- R's accumulator and the
      capped-fraction candidate's: where it overflows the candidates (and a host denominator accumulator of 64 bits
      always instead of 32 / 64, which no recording separates) differ, and no recording witnessed it in 32 bits."""
    if den[0] != 1:
        return "a0 = %s after quantisation: a0 = 1 was recorded in this class" % _lit(den[0])
    tnp, tna, tdp, tda, v4 = dfw_types(t_in, tout, asic, tnc, tdc, len(num), len(den))
    for nm, t in (("numerator product", tnp), ("numerator accumulator", tna), ("denominator product", tdp),
                  ("denominator accumulator", tda)):
        if t[1] > (96 if asic and nm == "denominator accumulator" else 64):   # (the C core holds 126 bits)
            return "the %s would need %d bits (over %d): not answered" % (
                nm, t[1], 96 if asic and nm == "denominator accumulator" else 64)
    if not asic and tda[2] < tnp[2] and (rm == "Convergent" or sat == "on" and rm in ("Nearest", "Round", "Zero")):
        # how often the first term is rounded there is not decided (a recording f19)
        return "RndMeth %s, saturation %s, with the numerator sum (fraction %d) finer than the denominator accumulator " \
            "(%d): how Simulink rounds it there is not decided" % (rm, sat, tnp[2], tda[2])
    why, _ = dfw_agree(asic, rm, tnp, tdp, tda, tout)
    if why:
        return why
    c = dfw_domain().get((tuple(t_in), tuple(tout), bool(asic), rm, sat))
    shape = (len(num), len(den), tnc[1] - tnc[2], tdc[1] - tdc[2])
    if span and (c is None or shape not in c):
        # (the span's output shift was measured from the denominator product's fraction on ASIC / FPGA)
        why_ = dfw_span_why(t_in, tout, asic, rm, sat, num, den, tnc, tdc, tdp if asic else tda)
        if why_:
            return why_
        c = {shape: {"num_ovf": False, "den_ovf": False}}
    if c is None:
        return "this (input, output, hardware, RndMeth, saturation) cell was not recorded"
    if shape not in c:
        return "%d numerator / %d denominator coefficients with coefficient types of %d / %d integer bits: recorded " \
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
                "the candidate rules that reproduce every recording are not separated: not answered" % (t[1], t[2])
    return None


# the wide-input recordings hold Direct form II transposed cells, but no rule
# reproduces all of them (3 of 51 differ), so the iw class leaves that structure out
IW_DFIIT_WHY = ("this cell was recorded (%s %s with %s on this input for %s), but Direct form II "
                "transposed is not answered in the wide-input class: no rule found reproduces all of its recordings "
                "(3 of 51 differ)")


def iw_own_cell(block, st, t_in, tout, asic):
    """The refusal text when this design's own (structure, written output, hardware) cell is an iw
    cell that the class does not take (Direct form II transposed), else None."""
    if st != "Direct form II transposed" or (block, st, tuple(t_in), tout, bool(asic)) not in iw_domain():
        return None
    return IW_DFIIT_WHY % (block, st, "the output %s" % ("fixdt(%d,%d,%d)" % tuple(tout)) if tout else
                           "the output inherited", "ASIC / FPGA" if asic else "the host")


def wide_recorded(block, t_in, asic):
    """The wide-input cells recorded for this block type on this input (refusal text): the iw cells (engine/
    iir_wide_domain.json: structure, written output, hardware), Discrete Filter's Direct form I dfw cells (engine/
    dfi_wide_domain.json) and Discrete Transfer Fcn's dtw cells (engine/dtf_wide_domain.json), on this hardware."""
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
    # ("was recorded only as" was untrue where other recordings of the block on this input exist but are
    # not opened (a Discrete Filter Direct form II on fixdt(1,14,0), for one); the claim is about
    # the cells the wide-input classes answer)
    if not cells:
        return "the wide-input classes answer no %s cell on this input for %s" % (block, hw_)
    return "the wide-input classes answer %s on this input for %s only as %s (the output as listed, every other type " \
        "left to the library, InitialStates 0)" % (
            block, hw_, "; ".join("%s with %s" % c for c in sorted(cells)))


def in_classes(t):
    """The recorded input classes ('old', 'dense') a filter input type belongs to (fixdt(1,12,10) is in both)."""
    if not isinstance(t, tuple) or len(t) != 3 or not t[0]:
        return ()
    return tuple(c for c, ok in (("old", REC_IN_WL[0] <= t[1] <= REC_IN_WL[1] and REC_IN_FL[0] <= t[2] <= REC_IN_FL[1]),
                                 ("dense", tuple(t) in REC_DENSE_IN), ("prod_acc", tuple(t) in REC_PROD_ACC_IN),
                                 ("kp", tuple(t) in REC_KP_IN), ("dfi", tuple(t) in REC_DFI_IN),
                                 ("iw", tuple(t) in {c[2] for c in iw_domain()}),
                                 ("dtw", tuple(t) in {c[0] for c in dtw_domain()}),
                                 ("dfw", dfw_domain() is not None and tuple(t) in _DFW_IN)) if ok)


def _pat_text(pat):
    return {"wide": "the wide explicit type set", "narrow": "the narrow explicit type set",
            "dense": "the dense map's explicit type set", "inherited": "every internal type left to the library",
            "inherited+out": "inherited types with the output written",
            "inherited+prod": "inherited types with the products written",
            "prod_acc": 'recorded explicit product / accumulator sets'}.get(pat, str(pat))


def post_compile(d, info, port_block):
    """The recorded input (one signed fixed-point scalar of the recorded sizes) and rate (single rate)."""
    import fxgraph_lib as G
    import fxcore as fc
    for n, (s, sp) in info.get("iir_inputs", []):
        pb = port_block(info, s, sp, "design.blocks." + n)
        t = d.otype.get(pb)
        if t is None or t == G.BOOL or not isinstance(t, tuple) or not t[0]:
            _refuse("design.blocks." + n, ('filter input of type %s: a signed fixed-point input was '
                'recorded; record the same filter on this input type to open it')
                    % (d.type_str(pb) if t else t))
        want = info.get("iir_class", {}).get(n, "old")
        if want == "xt" and tuple(t) not in xt_inputs((info.get("iir_type", {}).get(n) or (None,))[0]) and not (
                (info.get("iir_type", {}).get(n) or (None,))[0] == "DiscreteTransferFcn" and t[0] == 1 and
                XT_SPAN_IN_WL[0] <= t[1] <= XT_SPAN_IN_WL[1] and 0 <= t[2] <= t[1]):
            _refuse("design.blocks." + n, "filter input %s with written internal types: not an input of a recorded "
                    "cell; record it to open it" % G._tstr(t))
        if want == "rndovf" and tuple(t) not in BQ_RNDOVF_IN and not bq_in_span(t):
            _refuse("design.blocks." + n, "BiquadFilter input %s: this Biquad was recorded on signed inputs of "
                    "%d .. %d bits with 0 .. word - 1 fraction bits only; record it to open it" % ((G._tstr(t),) + BQ_IN_WL))
        if want == "dfii" and not dfii_input_ok(tuple(t), bool(fc._asic(getattr(d, "hw", None) or {}))):
            _refuse("design.blocks." + n, "filter input %s: the Direct form II inherited-type rule was recorded for "
                    "signed inputs of %s bits on this hardware; record it on this "
                    "input to open it" % (G._tstr(t), _span(DFII_WL[bool(fc._asic(getattr(d, "hw", None) or {}))])))
        if want == "dfiit" and not dfiit_input_ok(tuple(t), bool(fc._asic(getattr(d, "hw", None) or {}))):
            _refuse("design.blocks." + n, "filter input %s: the Direct form II transposed inherited-type rule was "
                    "recorded for signed inputs of %s bits on this hardware; record "
                    "it on this input to open it" % (G._tstr(t), _span(DFIIT_WL[bool(fc._asic(getattr(d, "hw", None)
                                                                                                 or {}))])))
        if want not in ("xt", "rndovf", "dfii", "dfiit", "f5") and want not in in_classes(t) and not (
                want == "dfw" and dfw_span_input(tuple(t))):
            # recordings: 12 .. 16 bits, 8 .. 14 fraction bits; recordings: exactly
            # fixdt(1,8,6), fixdt(1,10,8), fixdt(1,12,10), for the patterns it ran
            _refuse("design.blocks." + n, "filter input %s with this filter's types: recorded for signed inputs of "
                    "%s only; record the filter on a %s input to open it"
                    % (G._tstr(t), "fixdt(1,8,6), fixdt(1,10,8), fixdt(1,12,10)"
                       if want == "dense" else "%d .. %d bits with %d .. %d fraction bits"
                       % (REC_IN_WL[0], REC_IN_WL[1], REC_IN_FL[0], REC_IN_FL[1]), G._tstr(t)))
        import fxcore as fc
        if (info.get("iir_type", {}).get(n) or (None, None))[1] == "Direct form I" and n in info.get("iir_a0_ic", {}):
            # the states of the numerator hold inputs; with one numerator coefficient there is none, and native still stops (200 filters, number 58)
            G._param_overflow(float(info["iir_a0_ic"][n][1]), t, "design.blocks.%s.InitialStates" % n, "%s %s: InitialStates" % (
                info["iir_type"][n][0], n), mode=getattr(d, "pom", G.PARAM_OVERFLOW_DEFAULT))
        why_ = a0_ic_reason(info, n, want, tuple(t), bool(fc._asic(getattr(d, "hw", None) or {})))
        if why_:
            _refuse("design.blocks." + n + "." + why_[0], why_[1])
        if getattr(d, "multirate", False):
            _refuse("design.blocks." + n, "a filter in a multirate design: recorded at the base step of single-rate "
                    "designs only; record it at its rate to open it")
        import fxcore as fc
        if want == "iw":
            ty_ = (info.get("iir_type", {}).get(n) or (None,))[0]
            asic_ = bool(fc._asic(getattr(d, "hw", None) or {}))
            if n in info.get("iw_bq_sections", {}) and n not in info.get("bq_cover", ()) and (("BiquadFilter", "biquad", tuple(t), None, asic_) not in iw_domain() or
                                          asic_ and info.get("iw_bq_sections", {}).get(n) != 2):
                _refuse("design.blocks." + n, "BiquadFilter on %s on this hardware with %d section(s): "
                        "not recorded (one or two sections on the host, two on ASIC / FPGA); "
                        "record it to open it" % (G._tstr(t), info.get("iw_bq_sections", {}).get(n, 0)))
        if fc._asic(getattr(d, "hw", None) or {}) and want not in ("iw", "dtw", "dfw", "xt", "dfii", "dfiit", "f5") and \
                n not in info.get("bq_cover", ()) and not (
                want == "old" and (info.get("iir_type", {}).get(n) or (None,))[0] == "DiscreteFilter"):
            # on ASIC/FPGA the inherited types are not the host's 32-bit rule. recordings: the
            # Discrete Filters of the recorded recorded shapes re-recorded on ASIC / FPGA (39 answered, every
            # step and type equal with the ASIC rule of _type_one); Transfer Fcn, Biquad, the dense map's and
            # the recorded explicit type sets are recorded on the host only
            _refuse("design.blocks." + n, "a filter on ASIC/FPGA hardware: recorded on the host only for this block "
                    "and type set (Discrete Filter in the recorded shapes); record it on this "
                    "hardware to open it")


# ---- the library's inherited internal types (30 accepted designs that leave them to the
# library, every step equal under this rule; the output type of the all-inherited Direct form II designs, 32 bits,
# and the coefficient types (dut_rtp) are recorded directly):
# - Num / Den coefficient: 'Inherit via internal rule' = best precision of the whole coefficient vector at the input's
#   word length (sfix16_En17 for [0.0675 0.135 0.0675] on a 16-bit input);
# - State / Multiplicand: 'Same as input';
# - product: 32 bits, the coefficient's fraction length + its operand's (Direct form II: the state; Direct form I:
#   the input for the numerator, the output for the denominator; Direct form II transposed: the input / the output);
# - accumulator: 32 bits, its product's fraction length; output 'Inherit via internal rule' = the numerator
#   accumulator (Direct form II only: Simulink refuses it when the denominator product is inherited too in Direct
#   form I and II transposed, IIRFilterCirularFixedPointSpecNotAllowed, 8 recordings).
INHERIT_RULE = "Inherit: Inherit via internal rule"
SAME = "Inherit: Same as input"


def _inherited(b):
    p = dict(DEFAULTS, **{k: str(v) for k, v in b.items() if k != "type"})
    return [k for k in TYPE_KEYS if not _FIX.match(p[k].strip())]


def inherited(spec):
    """Filters whose types need the input type: inherited internal types; every Biquad Filter without its _In."""
    return [n for n, b in (spec.get("blocks") or {}).items() if isinstance(b, dict) and (
        (b.get("type") in TYPES and _inherited(b)) or (b.get("type") == "BiquadFilter" and "_In" not in b))]


def provisional(spec):
    """Each filter with inherited types stands as a Gain 1 until compile() knows its input type (the probe)."""
    blocks = dict(spec["blocks"])
    for n in inherited(spec):
        blocks[n] = {"type": "Gain", "Gain": "1", "OutDataTypeStr": SAME}
    return dict(spec, blocks=blocks)


def typed(spec, probe, hw=None):
    """spec with every inherited internal type of a filter written as the fixdt the library rule gives (above), from
    the filter's input type (probe(spec, [(block, port)]) -> [type])."""
    import fxgraph_lib as G
    import fxcore as fc
    names = inherited(spec)
    if not names:
        return spec
    # recordings (silent wrong): a filter after another one was typed while the first still stood as its Gain 1
    # placeholder (the input type, not the first filter's output type). Filters are resolved in data-flow order --
    # each one only when no unresolved filter is upstream of it; a filter upstream of itself (a loop through one) is
    # refused, its placeholder having the wrong type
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
                    "itself: not recorded; write its internal types (or the Biquad's input) explicitly"
                    % spec["blocks"][n]["type"])
    todo = list(names)
    while todo:
        ready = [n for n in todo if not (anc[n] & set(todo))]
        if not ready:
            _refuse("design.blocks." + todo[0], "filters whose types depend on each other: not recorded")
        n = ready[0]
        todo.remove(n)
        spec = dict(spec, blocks=dict(spec["blocks"], **{n: _type_one(spec, n, probe, hw)}))
    return spec


def typed_one(spec, n, probe, hw=None):
    """spec with filter n typed (fxlattice.typed: a filter upstream of a Lattice MA is typed before it); a filter
    upstream of itself is refused as in typed()."""
    import fxlattice
    if n in fxlattice._ancestors(spec)(n):
        _refuse("design.blocks." + n, "%s with types that depend on its input type inside a feedback loop through "
                "itself: not recorded; write its internal types (or the Biquad's input) explicitly"
                % spec["blocks"][n]["type"])
    return dict(spec, blocks=dict(spec["blocks"], **{n: _type_one(spec, n, probe, hw)}))


# ---- the f5 class: Direct form II of both
# blocks and Direct form I of the Discrete Filter, internal types inherited or written, answered where every older class refuses.
F5_SPAN = {"StateDataTypeStr": ((8, 32), (0, 29)), "NumCoefDataTypeStr": ((8, 24), (1, 8)), "DenCoefDataTypeStr": ((8, 24), (2, 5)),
           "NumProductDataTypeStr": ((24, 64), (-19, 58)), "DenProductDataTypeStr": ((24, 64), (-15, 62)),
           "NumAccumDataTypeStr": ((32, 64), (-17, 59)), "DenAccumDataTypeStr": ((32, 64), (-18, 59)),
           "MultiplicandDataTypeStr": ((16, 16), (8, 8))}   # written types: word lengths, integer bits


def f5_type(b, p, st, t_in, asic, where):
    """b with every type written (_InCls "f5"), or None where the rule does not decide."""
    if b["type"] not in TYPES or st not in ("Direct form II", "Direct form I") or \
            st == "Direct form I" and b["type"] != "DiscreteFilter":
        return None
    two, sat, rm = st == "Direct form II", p["SaturateOnIntegerOverflow"].strip(), p["RndMeth"].strip()
    lo, hi = (2, 52) if two else (4, 32)
    if rm not in DFII_RND_ALL5 or sat not in ("on", "off") or not (t_in[0] and lo <= t_in[1] <= hi and 0 <= t_in[2] <= t_in[1]):
        return None
    num, den = _vals(p["Numerator"], where + ".Numerator"), _vals(p["Denominator"], where + ".Denominator")
    if not (1 <= len(num) <= 4 and 2 <= len(den) <= 4) or not any(num) or \
            b["type"] == "DiscreteTransferFcn" and len(num) > len(den) or \
            any(v for k in ("InitialStates", "InitialDenominatorStates") for v in _vals(p[k], where + "." + k)):
        return None
    given = {}
    for k in TYPE_KEYS:
        m = _FIX.match(p[k].strip())
        if m:
            given[k] = tuple(int(g) for g in m.groups())
            if not given[k][0]:
                return None
        elif p[k].strip() == SAME and k not in ("NumCoefDataTypeStr", "DenCoefDataTypeStr"):
            given[k] = tuple(t_in)
        elif p[k].strip() != INHERIT_RULE:
            return None
    inner = [k for k in TYPE_KEYS if _FIX.match(p[k].strip()) and k != "OutDataTypeStr"]
    if inner and (b["type"] != "DiscreteTransferFcn" or not 8 <= t_in[1] <= 32 or not all(
            F5_SPAN[k][0][0] <= given[k][1] <= F5_SPAN[k][0][1] and
            F5_SPAN[k][1][0] <= given[k][1] - given[k][2] <= F5_SPAN[k][1][1] for k in inner)):
        return None
    if not two and "OutDataTypeStr" not in given and ("DenProductDataTypeStr" not in given or not asic):
        return None

    def coef(k, vals):
        if k in given:
            s_, w_, f_ = given[k]
            return given[k] if all(-(1 << (w_ - 1)) <= v * Fraction(2) ** f_ <= (1 << (w_ - 1)) - 1 for v in vals) else None
        top, fits = (1 << (t_in[1] - 1)) - 1, []
        for v in vals:
            if v:
                f_ = t_in[1] + 2 - abs(v).numerator.bit_length() + v.denominator.bit_length()
                while not (-top - 1 <= v * Fraction(2) ** f_ if v < 0 else (v * Fraction(2) ** f_ + Fraction(1, 2)).__floor__() <= top):
                    f_ -= 1
                fits.append(f_)
        return (1, t_in[1], min(fits))   # the finest fraction at which every coefficient fits
    box = lambda w_: next((c_ for c_ in (32, 64, 96, 128) if w_ <= c_), 999)
    tnc, tdc = coef("NumCoefDataTypeStr", num), coef("DenCoefDataTypeStr", den)
    if tnc is None or tdc is None or _quant(den[0], tdc) != 1:
        return None
    state = given.get("StateDataTypeStr", tuple(t_in))
    prod = lambda k, c_, o_: given.get(k) or (1, c_[1] + o_[1] if asic else box(c_[1] + o_[1]), c_[2] + o_[2])
    tnp = prod("NumProductDataTypeStr", tnc, state if two else t_in)
    tna = given.get("NumAccumDataTypeStr") or (1, tnp[1] + (len(num) - 1).bit_length() if asic else box(tnp[1]), tnp[2])
    out = given.get("OutDataTypeStr") or tna
    tdp = prod("DenProductDataTypeStr", tdc, state if two else out)
    first = tuple(t_in) if two else tna   # the denominator sum's first term
    ib, fl = max(first[1] - first[2], tdp[1] - tdp[2]), max(first[2], tdp[2])
    c_ = max(box(first[1]), box(tdp[1]))
    tda = given.get("DenAccumDataTypeStr") or (
        (1, ib + fl + (len(den) - 1).bit_length(), fl) if asic else (1, c_, min(fl, c_ - ib)))
    if "OutDataTypeStr" in given and p["OutDataTypeStr"].strip() != SAME:
        w0, w1, i0, i1 = (2, 64, -10, 29) if two else (4, 40, -2, 25)
        if not (w0 <= out[1] <= w1 and i0 <= out[1] - out[2] <= i1):
            return None
    if not asic and "DenAccumDataTypeStr" not in given and first[2] > tda[2] and (
            rm == "Convergent" or sat == "on" and rm in ("Nearest", "Round", "Zero")):
        return None   # a first term finer than the inherited host accumulator
    if out[1] > 64 or max(t[1] for t in (tnp, tdp, tna, tda)) > 128:
        return None
    b = dict(b, _Pat="f5", _InCls="f5", MultiplicandDataTypeStr="fixdt(%d,%d,%d)" % tuple(t_in))
    for k, t in (("NumCoefDataTypeStr", tnc), ("DenCoefDataTypeStr", tdc), ("StateDataTypeStr", state), ("NumProductDataTypeStr", tnp),
                 ("DenProductDataTypeStr", tdp), ("NumAccumDataTypeStr", tna), ("DenAccumDataTypeStr", tda), ("OutDataTypeStr", out)):
        b[k] = "fixdt(%d,%d,%d)" % t
    return b


DFII_RND_ALL5 = ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest")


def _type_one(spec, n, probe, hw=None):
    """_type_one_old; what it refuses as UNSUPPORTED is asked of the f5 class."""
    import fxgraph_lib as G
    import fxcore as fc
    try:
        return _type_one_old(spec, n, probe, hw)
    except G.GraphError as e:
        b = spec["blocks"][n]
        if e.code != "UNSUPPORTED" or b.get("type") not in TYPES:
            raise
        pr = probe(spec, [(n, 1)])
        t_in = pr[0] if pr else None
        p = dict(DEFAULTS, **{k: str(v) for k, v in b.items() if k != "type"})
        new = f5_type(dict(b), p, p["FilterStructure"].strip(), tuple(t_in), bool(fc._asic(hw or {})), "design.blocks." + n) \
            if isinstance(t_in, tuple) and len(t_in) == 3 else None
        if new is None:
            raise
        return new


def _type_one_old(spec, n, probe, hw=None):
    """_type_one_cls; a refusal of a Direct form II design with inherited internal types outside the dfii span says
    also which of the span's axes it is outside (the classes there answer only their recorded cells)."""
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
        if pr is None:   # the part feeding it does not compile: the full compile reports that block's refusal
            return b
        t_in = pr[0]
        if b["type"] == "BiquadFilter":
            if isinstance(t_in, tuple) and len(t_in) == 3 and not t_in[0]:
                # (recorded: Simulink stops on an unsigned fixed-point input,
                # dspshared:block:inDataTypeNotFloatSIntSFixpt)
                _refuse(where, "BiquadFilter input of type %s: Simulink rejects an unsigned fixed-point input "
                        "(inDataTypeNotFloatSIntSFixpt)" % G._tstr(t_in))
            if not isinstance(t_in, tuple) or not t_in[0]:
                _refuse(where, 'BiquadFilter input of type %s: a signed fixed-point input was recorded'
                        "" % (G._tstr(t_in) if isinstance(t_in, tuple) else t_in))
            return dict(b, _In="fixdt(%d,%d,%d)" % t_in)
        p = dict(DEFAULTS, **{k: str(v) for k, v in b.items() if k != "type"})
        if b["type"] == "DiscreteFilter" and isinstance(t_in, tuple) and len(t_in) == 3 and not t_in[0] and \
                p["FilterStructure"].strip() == DFIIT:
            # (recorded: Simulink stops on an unsigned input (SignedOnlyPortDType))
            _refuse(where, "DiscreteFilter input of type %s: Simulink rejects an unsigned input (SimulinkBlock:"
                    "Foundation:SignedOnlyPortDType)" % G._tstr(t_in))
        if not isinstance(t_in, tuple) or not t_in[0]:
            _refuse(where, "%s input of type %s: a signed fixed-point input was recorded"
                    % (b["type"], G._tstr(t_in) if isinstance(t_in, tuple) else t_in))
        st = p["FilterStructure"].strip()
        for k in TYPE_KEYS:
            v = p[k].strip()
            ok = _FIX.match(v) or v == (SAME if k in ("StateDataTypeStr", "MultiplicandDataTypeStr") else INHERIT_RULE)
            if not ok:
                _refuse(where + "." + k, "%s %s %r: an explicit fixdt or the library's %r was recorded"
                        % (b["type"], k, v, DEFAULTS[k]))
        inh = {k for k in TYPE_KEYS if not _FIX.match(p[k].strip())}
        allowed_ = ("Direct form II",) if b["type"] == "DiscreteTransferFcn" else \
            ("Direct form II", "Direct form I", "Direct form II transposed")
        if st not in allowed_:   # (before the input classes: the reason is the structure's own)
            _refuse(where + ".FilterStructure", structure_why(b["type"], st, allowed_),
                    "BAD_PARAM" if b["type"] == "DiscreteTransferFcn" and st == DFIIT else "UNSUPPORTED")
        if st in ("Direct form I", DFIIT) and p["OutDataTypeStr"].strip() == INHERIT_RULE and \
                p["DenProductDataTypeStr"].strip() == INHERIT_RULE:
            # (recorded: Simulink refuses it whatever the input)
            _refuse(where + ".OutDataTypeStr", "%s %s with the output and the denominator product types both "
                    "inherited via the internal rule: Simulink refuses it (IIRFilterCirularFixedPointSpecNotAllowed"
                    "); write OutDataTypeStr" % (b["type"], st),
                    "TYPE_MISMATCH")
        # the dfii class: Direct form II with every internal type
        # inherited, answered by one rule inside the recorded span; outside it the classes below keep their own
        # recorded cells, and a refusal from them also says why the dfii span does not hold
        dfii_b, dfii_why = dfii_type(b, p, st, tuple(t_in), bool(asic), inh, where)
        if dfii_b is not None:
            return dfii_b
        if dfii_why:
            ctx["dfii_why"] = dfii_why
        # the dfiit class: Discrete Filter Direct form
        # II transposed with every internal type inherited and the output written, one rule inside the recorded span
        dfiit_b, dfiit_why = dfiit_type(b, p, st, tuple(t_in), bool(asic), inh, where)
        if dfiit_b is not None:
            return dfiit_b
        if dfiit_why and inh >= set(_PROD_ACC_KEYS):
            # (no older class answers this structure with its products and accumulators inherited: they hold the
            # recorded explicit sets only -- the reason is the span's own)
            _refuse(where, "DiscreteFilter Direct form II transposed with inherited internal types: outside the "
                    "recorded span of its rule: %s; record it to open it" % dfiit_why)
        if dfiit_why:
            ctx["dfiit_why"] = dfiit_why
        xt_b = xt_type(b, p, st, tuple(t_in), bool(asic), inh, where)
        if xt_b is not None:
            return xt_b
        classes = in_classes(t_in)
        if b["type"] == "DiscreteFilter" and st == "Direct form I" and "dfw" not in classes and \
                "OutDataTypeStr" not in inh and inh >= set(TYPE_KEYS) - {"OutDataTypeStr"} and \
                dfw_span_input(tuple(t_in)):
            classes = classes + ("dfw",)   # (the dfw span: judged by dfw_reason below)
        cls = "dense" if classes == ("dense",) else "old"   # refined below by the written output / products
        if not classes:
            _refuse(where, ('%s input %s: recorded for signed inputs of %d.. %d bits with '
                '%d.. %d fraction bits and for fixdt(1,8,6), fixdt(1,10,8), '
                'fixdt(1,12,10); record the filter on this input to open it')
                    % (b["type"], G._tstr(t_in), REC_IN_WL[0], REC_IN_WL[1], REC_IN_FL[0], REC_IN_FL[1]))
        prods = {"NumProductDataTypeStr", "DenProductDataTypeStr"}
        prod_acc = b["type"] == "DiscreteFilter" and "prod_acc" in classes and any(
            all(_FIX.match(p[k].strip()) and p[k].strip().replace(" ", "") == v for k, v in g_.items()) and
            inh == set(TYPE_KEYS) - set(g_) for g_ in REC_PROD_ACC_SETS)
        if prod_acc:
            cls = "prod_acc"
        elif inh == set(TYPE_KEYS) - prods and "dense" in classes and all(
                _FIX.match(p[k].strip()) and tuple(int(g) for g in _FIX.match(p[k].strip()).groups()) ==
                REC_DENSE_PROD for k in prods):
            cls = "dense"   # both products fixdt(1,24,18), the rest inherited
        elif inh not in (set(TYPE_KEYS), set(TYPE_KEYS) - {"OutDataTypeStr"}):
            # recordings (silent wrong): an explicit product type with the accumulator left to the library is not
            # the fitted rule (Simulink widens the accumulator differently); only the recorded patterns are answered
            written = sorted(set(TYPE_KEYS) - inh)
            _refuse(where + "." + written[0],
                    "%s %s cannot use this combination of input %s and written type settings (%s) "
                    "in this configuration." % (b["type"], st, G._tstr(t_in),
                     ", ".join("%s=%s" % (k, p[k].strip()) for k in written)))
        allowed = ("Direct form II",) if b["type"] == "DiscreteTransferFcn" else \
            ("Direct form II", "Direct form I", "Direct form II transposed")
        if st not in allowed:   # (checked again by rewrite; here before any claim about Simulink's refusals)
            _refuse(where + ".FilterStructure", structure_why(b["type"], st, allowed),
                    "BAD_PARAM" if b["type"] == "DiscreteTransferFcn" and st == DFIIT else "UNSUPPORTED")
        if p["OutDataTypeStr"].strip() == INHERIT_RULE and st != "Direct form II" and not prod_acc and \
                not (cls == "dense" and "NumProductDataTypeStr" not in inh):   # prod_only: recorded (dense map)
            if p["DenProductDataTypeStr"].strip() == INHERIT_RULE:   # recorded for Direct form I and II transposed
                _refuse(where + ".OutDataTypeStr", "%s %s with the output and the denominator product types both "
                        "inherited via the internal rule: Simulink refuses it (IIRFilterCirularFixedPointSpecNot"
                        "Allowed); write OutDataTypeStr" % (b["type"], st), "TYPE_MISMATCH")
            _refuse(where + ".OutDataTypeStr", "%s %s with an inherited output type: not recorded; write "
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
        # recordings (380 models, 310 run): the recorded (block, structure, input, written output or
        # none, hardware) cells, every internal type inherited -- the iw class (engine/iir_wide_domain.json)
        # (every recorded cell starts from zero states: a non-zero InitialStates keeps its earlier class or refusal)
        iw_ = all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr") and st != "Direct form II transposed" and \
            (b["type"], st, tuple(t_in), tout_given, bool(asic)) in iw_domain() and \
            all(v_ == 0 for v_ in _vals(p.get("InitialStates", "0"), where + ".InitialStates")) and \
            all(v_ == 0 for v_ in _vals(p.get("InitialDenominatorStates", "0"), where + ".InitialDenominatorStates")) \
            and iw_coef_ok(b["type"], st, tnc, tdc)
        # the dfw class: Discrete Filter Direct form I, every internal type
        # but the output inherited, on the recorded cells / shapes of engine/dfi_wide_domain.json where the surviving
        # candidate rules agree (rule R; it replaces DFI_ACC there, the dfi / iw classes keep their answers elsewhere)
        dfw_ = False
        if "dfw" in classes:
            why_ = "not Direct form I with the output written and every other type left to the library" \
                if b["type"] == "DiscreteFilter" else "the Direct form I wide class recorded on this input " \
                "(dfw) is Discrete Filter's; " + wide_recorded(b["type"], t_in, asic)
            if b["type"] == "DiscreteFilter" and st == "Direct form I" and tout_given is not None and \
                    all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr"):
                why_ = "InitialStates / InitialDenominatorStates not 0"
                if all(v_ == 0 for v_ in _vals(p.get("InitialStates", "0"), where + ".InitialStates")) and \
                        all(v_ == 0 for v_ in _vals(p.get("InitialDenominatorStates", "0"),
                                                    where + ".InitialDenominatorStates")):
                    nq_ = [_quant(v, tnc) for v in _vals(p["Numerator"], where + ".Numerator")]
                    why_ = "an all-zero numerator" if all(v_ == 0 for v_ in nq_) else \
                        dfw_reason(tuple(t_in), tout_given, bool(asic), str(p.get("RndMeth", "Floor")).strip(),
                                   str(p.get("SaturateOnIntegerOverflow", "off")).strip(), nq_,
                                   [_quant(v, tdc) for v in _vals(p["Denominator"], where + ".Denominator")],
                                   tnc, tdc, span=not iw_ and not (not asic and (tuple(t_in), tout_given) in
                                                                   REC_DFI_PAIRS))
            dfw_ = why_ is None
            if not dfw_:
                classes = tuple(c_ for c_ in classes if c_ != "dfw")
                # a Direct form I of this pattern is answered only by the dfw class, the iw class's recorded cells
                # or the dfi class's recorded (input, output) pairs (host): elsewhere the dfw reason is the true one
                dfi_shape_ = b["type"] == "DiscreteFilter" and st == "Direct form I" and tout_given is not None and \
                    all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr")
                own_ = not classes and all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr") and \
                    iw_own_cell(b["type"], st, t_in, tout_given, asic)
                if own_:   # its own cell was recorded -- say why it is still refused
                    _refuse(where, "%s %s on a %s input: %s; record more of this structure to open it" % (
                        b["type"], st, G._tstr(t_in), own_))
                if not classes or dfi_shape_ and not iw_ and not (
                        not asic and (tuple(t_in), tout_given) in REC_DFI_PAIRS):
                    _refuse(where, ('%s %s on a %s input outside the recorded '
                        'Direct form I domain (engine/dfi_wide_domain.json): '
                        '%s; record this one to open it') % (b["type"], st, G._tstr(t_in), why_))
        if not iw_ and "iw" in classes:
            # the iw input class holds only inside its recorded cells: outside them the input counts for the other
            # classes alone (else the generic rules would answer an unrecorded cell)
            classes = tuple(c_ for c_ in classes if c_ != "iw")
            if not classes and all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr") and \
                    iw_own_cell(b["type"], st, t_in, tout_given, asic):
                _refuse(where, "%s %s on a %s input: %s; record more of this structure to open it" % (
                    b["type"], st, G._tstr(t_in), iw_own_cell(b["type"], st, t_in, tout_given, asic)))
            if not classes:
                _refuse(where, "%s %s on a %s input: native recordings cover this input in other cells only "
                        "(supported %s configurations: structure, written output, hardware; every internal type "
                        "inherited, InitialStates 0, coefficient magnitudes of the recorded scale); record this one "
                        "to open it" % (b["type"], st, G._tstr(t_in), b["type"]))
        # the dtw class: Discrete Transfer Fcn on the recorded cells of
        # recordings (engine/dtf_wide_domain.json)
        # (an iw cell recorded here too takes the dtw class: its RndMeth is checked per cell, Convergent included)
        dtw_ = False
        if "dtw" in classes:
            # for a Discrete Filter the dtw class does not apply at all (it is Discrete Transfer Fcn's); say what
            # was recorded for the block on this input instead
            why_ = "not Direct form II with every type other than the output (inherited or written) left to the " \
                "library" if b["type"] == "DiscreteTransferFcn" else "the Direct form II wide class recorded on this input " \
                "(dtw) is Discrete Transfer Fcn's; " + wide_recorded(b["type"], t_in, asic)
            if b["type"] == "DiscreteTransferFcn" and st == "Direct form II" and \
                    all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr"):
                why_ = "InitialStates not 0"
                if all(v_ == 0 for v_ in _vals(p.get("InitialStates", "0"), where + ".InitialStates")) and \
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
                own_ = all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr") and \
                    iw_own_cell(b["type"], st, t_in, tout_given, asic)
                if not classes and own_:
                    # its own cell was recorded -- say why it is still refused
                    _refuse(where, "%s %s on a %s input: %s; record more of this structure to open it" % (
                        b["type"], st, G._tstr(t_in), own_))
                if not classes:
                    _refuse(where, ('%s %s on a %s input outside the recorded wide-input domain '
                        '(engine/dtf_wide_domain.json): %s; record this one to open it')
                            % (b["type"], st, G._tstr(t_in), why_))
        # a recorded (input, output) pair of the DF I / Transfer Fcn class is judged by its own whitelist,
        # before the "inherited product over 32 bits" refusal (recordings ran those 64-bit products)
        pair_rec_ = iw_ or dtw_ or dfw_ or not asic and tout_given is not None and (tuple(t_in), tout_given) in REC_DFI_PAIRS and \
            ((b["type"] == "DiscreteFilter" and st == "Direct form I") or b["type"] == "DiscreteTransferFcn")
        x_num = tst if st == "Direct form II" else t_in
        tnp = given("NumProductDataTypeStr", None)
        if tnp is None:
            if tnc[1] + x_num[1] > 32 and "kp" not in classes and not pair_rec_:
                _refuse(where + ".NumProductDataTypeStr", "%s inherited product type with operands of %d and %d bits "
                        "(over 32): not recorded; write the product type" % (b["type"], tnc[1], x_num[1]))
            # recordings (ASIC / FPGA, 9 all-inherited designs' output types): the product at full precision
            # (both operands' words), the accumulator its product plus ceil(log2(terms)) guard bits; host: 32 bits
            # (on the host 32 bits, or 64 when the operand words add up to more)
            tnp = (1, tnc[1] + x_num[1], tnc[2] + x_num[2]) if asic else \
                (1, 32 if tnc[1] + x_num[1] <= 32 else 64, tnc[2] + x_num[2])
        n_num = len(_vals(p["Numerator"], where + ".Numerator"))
        tna = given("NumAccumDataTypeStr", (1, tnp[1] + (n_num - 1).bit_length(), tnp[2]) if asic else
                    (1, 32 if tnp[1] <= 32 else 64, tnp[2]))   # (host: 32 bits, 64 over a 32-bit product)
        tout = tout_given or tna
        x_den = tst if st == "Direct form II" else tout
        tdp = given("DenProductDataTypeStr", None)
        if tdp is None:
            if tdc[1] + x_den[1] > 32 and "kp" not in classes and not pair_rec_:
                _refuse(where + ".DenProductDataTypeStr", "%s inherited product type with operands of %d and %d bits "
                        "(over 32): not recorded; write the product type" % (b["type"], tdc[1], x_den[1]))
            tdp = (1, tdc[1] + x_den[1], tdc[2] + x_den[2]) if asic else \
                (1, 32 if tdc[1] + x_den[1] <= 32 else 64, tdc[2] + x_den[2])
        n_den = len(_vals(p["Denominator"], where + ".Denominator"))
        tda = given("DenAccumDataTypeStr", (1, tdp[1] + (n_den - 1).bit_length(), tdp[2]) if asic else
                    (1, 32 if tdp[1] <= 32 else 64, tdp[2]))   # (host: 32 bits, 64 over a 32-bit product)
        dfi_ = not dfw_ and not asic and st == "Direct form I" and tout_given is not None and \
            b["type"] == "DiscreteFilter" and \
            all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr") and \
            ((tuple(t_in), tout_given) in REC_DFI_PAIRS or iw_)
        if dfi_ and not iw_:
            try:
                cs_ = (tuple(float(v) for v in _vals(p["Numerator"], where + ".Numerator")),
                       tuple(float(v) for v in _vals(p["Denominator"], where + ".Denominator")))
            except Exception:   # noqa: BLE001
                cs_ = None
            if cs_ not in REC_DFI_COEFS or str(p.get("RndMeth", "Floor")).strip() != "Floor" or \
                    str(p.get("SaturateOnIntegerOverflow", "off")).strip() != "off":
                _refuse(where, "%s Direct form I with inherited internal types and the output written: recorded with "
                        "four coefficient sets only, Floor, no "
                        'saturation -- the inherited coefficient types follow the values, other sets differ'
                        "; other coefficient sets are not supported yet" % b["type"])
        if dfi_:
            # DFI_ACC -- recordings (96 designs x 8192 steps), recordings (36 x 512) and
            # the recorded a0 = 1 Direct form I (3): numerator and denominator accumulate in one type whose
            # fraction is the numerator product's when its word is at least the denominator product's, else the finer
            # of the two; the word is 32, or 64 when that fraction and the most integer bits either product needs do
            # not fit in 32. (An earlier rule kept the integer bits but took the fraction from the
            # word: one LSB off at K's step 2931.)
            fr_ = tnp[2] if tnp[1] >= tdp[1] else max(tnp[2], tdp[2])
            ib_ = max(tnp[1] - tnp[2], tdp[1] - tdp[2])
            try:   # (the dfi class's own recorded pairs and coefficient sets keep their validated answer)
                dfi_rec_ = (tuple(t_in), tout_given) in REC_DFI_PAIRS and \
                    (tuple(float(v) for v in _vals(p["Numerator"], where + ".Numerator")),
                     tuple(float(v) for v in _vals(p["Denominator"], where + ".Denominator"))) in REC_DFI_COEFS and \
                    str(p.get("RndMeth", "Floor")).strip() == "Floor" and \
                    str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "off"
            except Exception:   # noqa: BLE001
                dfi_rec_ = False
            if iw_ and fr_ + ib_ > 64 and not dfi_rec_:
                # recordings (the native independent slice): with the
                # fraction and integer bits over 64 the one 64-bit accumulator overflows where Simulink's does not
                # (sfix32_En31 in, fixdt(1,32,16) out: step 4 differs); the rule is unknown there -- refused
                _refuse(where, "%s Direct form I with inherited internal types on a %s input: the accumulator would "
                        "need %d fraction and %d integer bits (over 64); Simulink's type there is not recorded"
                        "; write the accumulator types or "
                        "record it to open it" % (b["type"], G._tstr(t_in), fr_, ib_))
            # the numerator sum has an accumulator of its own and is cast into the
            # denominator's: two roundings, except under Floor other words than one (a recording g00 .. g03)
            tnp, tna, tdp, tda, _ = dfw_types(tuple(t_in), tout_given, False, tnc, tdc, n_num, n_den)
            rm_, sat_ = str(p.get("RndMeth", "Floor")).strip(), str(p.get("SaturateOnIntegerOverflow", "off")).strip()
            if tda[2] < tna[2] and (rm_ == "Convergent" or sat_ == "on" and rm_ in ("Nearest", "Round", "Zero")):
                _refuse(where, "%s Direct form I with inherited internal types, RndMeth %s, saturation %s and the numerator sum "
                        "(fraction %d) finer than the denominator accumulator (%d): how Simulink rounds it there is not "
                        "decided" % (b["type"], rm_, sat_, tna[2], tda[2]))
        if dfw_:
            # rule R (dfw_types): the numerator sum in its own accumulator, cast into the denominator accumulator
            tnp, tna, tdp, tda, _ = dfw_types(tuple(t_in), tout_given, bool(asic), tnc, tdc, n_num, n_den)
        rec_outs = {c: o for c, o in (("old", REC_INHERITED_OUT), ("dense", REC_DENSE_OUT)) if c in classes}
        rec_outs0_ = {c: o for c, o in (("old", REC_INHERITED_OUT), ("dense", REC_DENSE_OUT)) if c in classes}
        dtf_ = not asic and b["type"] == "DiscreteTransferFcn" and tout_given is not None and \
            all(k_ in inh for k_ in TYPE_KEYS if k_ != "OutDataTypeStr") and (tuple(t_in), tout_given) in REC_DFI_PAIRS \
            and tout_given not in rec_outs0_.values() and not ("kp" in classes and tout_given in REC_KP_OUT)
        # (a pair an earlier recording already covers keeps that class: the recorded 16/12 outputs on
        # its inputs, outputs of class kp)
        if dtw_:
            cls = "dtw"
        elif dfw_:
            cls = "dfw"
        elif iw_:
            cls = "iw"
        elif dtf_:
            # recordings (60 Discrete Transfer Fcn designs x 8192 steps, every step equal): with
            # the output written and the internal types inherited, on the same recorded (input, output) pairs and
            # coefficient sets as DF I (REC_DFI_PAIRS / REC_DFI_COEFS) the Direct form II rule above holds as it is
            cls = "dfi"
        elif dfi_:
            cls = "dfi"
        elif tout_given is not None and "NumProductDataTypeStr" in inh:
            match = [c for c, o in rec_outs.items() if o == tout_given] or \
                (["kp"] if "kp" in classes and tout_given in REC_KP_OUT else [])
            if not match:
                _refuse(where + ".OutDataTypeStr", "%s with inherited internal types and the output %s on a %s input: "
                        "the inherited-type classes on this input answer the output %s only; record this output type to open it"
                        % (b["type"], fix(tout_given), G._tstr(t_in), " / ".join(fix(o) for o in rec_outs.values())))
            cls = match[0] if match else "old"   # (the refusal above raises in every other case)
        elif "NumProductDataTypeStr" in inh:
            # every type inherited: either class's records apply. ('dfi' is the written-output DF I / Transfer Fcn
            # class only; joined here it made 'kp+dfi', which skipped the kp class's recorded-coefficient check and
            # answered any coefficients on inputs of class kp)
            cls = "+".join(c_ for c_ in classes if c_ != "dfi") or "dfi"
        b["_Pat"] = "prod_acc" if prod_acc else "inherited+prod" if "NumProductDataTypeStr" not in inh else \
            "inherited+out" if tout_given is not None else "inherited"
        b["_InCls"] = cls
        b["_InKey"] = "%s|%s" % (G._tstr(t_in), "asic" if asic else "host")
        if cls in ("kp", "dfi"):   # (dfi: its own four recorded sets, REC_DFI_COEFS, checked above)
            kp_coverage([float(v) for v in _vals(p["Numerator"], where + ".Numerator")],
                        [float(v) for v in _vals(p["Denominator"], where + ".Denominator")], where + ".Numerator",
                        sets=REC_DFI_COEFS if cls == "dfi" else
                        (KP_COEF_SETS | REC_DFI_COEFS if b["type"] == "DiscreteTransferFcn" and
                         (tuple(t_in), tout_given) in REC_DFI_PAIRS else KP_COEF_SETS))
            # (recordings recheck: the kp class matches the recorded coefficient sets exactly again --
            # one-digit perturbations such as [0.25 0.2499] were answered after recordings; values equal, but unrecorded
            # coefficients are the free-coefficient mechanism, a leak under the recorded support criteria. recordings keeps the
            # rounding / saturation extension, which it tested on the recorded sets)
            # recordings (the native independent slice, 144 designs,
            # every answered one equal): Discrete Filter DF II / Transfer Fcn's kp class holds across the coefficient
            # envelope (edge, tiny, not exactly quantisable values) and with RndMeth Nearest / Zero and saturation on;
            # the DF I class keeps its recorded sets and Floor (its slice found the rule wrong elsewhere)
            rm_ok_ = ("Floor",) if cls == "dfi" else ("Floor", "Nearest", "Zero")
            sat_ok_ = ("off",) if cls == "dfi" else ("off", "on")
            if str(p.get("RndMeth", "Floor")).strip() not in rm_ok_ or \
                    str(p.get("SaturateOnIntegerOverflow", "off")).strip() not in sat_ok_:
                _refuse(where + ".RndMeth", "a filter of this class was recorded with RndMeth %s and saturation %s "
                        "only; record this setting to open it" % (" / ".join(rm_ok_), " / ".join(sat_ok_)))
        for k, t in (("NumCoefDataTypeStr", tnc), ("DenCoefDataTypeStr", tdc), ("StateDataTypeStr", tst),
                     ("MultiplicandDataTypeStr", tmu), ("NumProductDataTypeStr", tnp), ("DenProductDataTypeStr", tdp),
                     ("NumAccumDataTypeStr", tna), ("DenAccumDataTypeStr", tda), ("OutDataTypeStr", tout)):
            b[k] = fix(t)
        return b


# ---- the dfii class: Discrete Filter / Discrete Transfer Fcn,
# FilterStructure 'Direct form II', every internal type left to the library ('Inherit: Same as input' for the state
# and multiplicand, 'Inherit: Inherit via internal rule' for coefficients, products and accumulators), the output
# inherited or a written signed fixdt, zero initial states, a0 = 1. One rule (equal at every step on all 564
# recorded designs of the domain), answered only inside the recorded span below: every
# axis lists what those recordings ran (both blocks together; per hardware where the rule differs).
# (input words 2 .. 7 on the host, 3 .. 7 and the odd ones on ASIC / FPGA, and RndMeth Ceiling / Round / Simplest: the
# native grid FLTH, 240 designs of both blocks -- 133 answered, every step and the compiled output type equal)
DFII_WL = {False: frozenset(range(2, 33)),   # host: every word length 2 .. 32 recorded (16 / 17: the 32 / 64 edge)
           True: frozenset(range(3, 33))}   # ASIC / FPGA: 3 .. 32
DFII_OUT_WL = {False: (12, 40), True: (12, 32)}   # a written output: signed, these word lengths
DFII_OUT_FL = {False: (2, 31), True: (4, 31)}   # ... and fraction lengths
DFII_OUT_SHIFT = {False: (-51, 17), True: (-37, 17)}   # output fraction - numerator accumulator fraction
DFII_NUM_N = {False: frozenset({1, 2, 3, 4, 5, 9}), True: frozenset({1, 2, 3, 4, 5, 8, 9})}
DFII_DEN_N = {False: frozenset({2, 3, 4, 5, 9}), True: frozenset({2, 3, 4, 5, 8, 9})}
DFII_NUM_IB, DFII_DEN_IB = (-7, 4), (2, 3)   # coefficient type integer bits (word - fraction) recorded
DFII_RND = ("Floor", "Nearest", "Zero", "Convergent", "Ceiling", "Round", "Simplest")   # each with saturation on and
# off, on both hardware classes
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
    """The rule's internal types: state = input; product fraction = coefficient + state fraction; host: products and
    accumulators 32 bits when coefficient + state words <= 32, else 64; ASIC / FPGA: product = the sum of the words,
    accumulator = product + ceil(log2(coefficients given)) bits; output inherited = the numerator accumulator."""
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
    """(b with every type written, None) inside the dfii span; (None, why) for the shape outside the span; (None,
    None) when the design is not the shape (another structure, written internal types)."""
    import fxgraph_lib as G
    if b["type"] not in TYPES or st != "Direct form II" or not inh >= set(TYPE_KEYS) - {"OutDataTypeStr"}:
        return None, None
    for k, v in DFII_FIXED:
        if p[k].strip() != v:
            return None, "%s %r (recorded: %r)" % (k, p[k].strip(), v)
    for k in ("NumCoefMin", "NumCoefMax", "DenCoefMin", "DenCoefMax", "OutMin", "OutMax"):
        if p[k].strip() not in ("[]", ""):
            return None, "%s set (recorded: [])" % k
    hw_ = "ASIC/FPGA" if asic else "the host"
    if not dfii_input_ok(t_in, asic):
        return None, "input %s on %s (recorded: signed inputs of %s bits, fraction 0 .. the word length)" % (
            G._tstr(t_in), hw_, _span(DFII_WL[asic]))
    rm, sat = p["RndMeth"].strip(), p["SaturateOnIntegerOverflow"].strip()
    if rm not in DFII_RND or sat not in ("on", "off"):
        return None, "RndMeth %r (recorded: %s, each with saturation on and off)" % (rm, " / ".join(DFII_RND))
    try:
        num = _vals(p["Numerator"], where + ".Numerator")
        den = _vals(p["Denominator"], where + ".Denominator")
        ic = _vals(p["InitialStates"], where + ".InitialStates")
        dic = _vals(p["InitialDenominatorStates"], where + ".InitialDenominatorStates")
    except G.GraphError:
        return None, None   # (the lowering reports the parameter)
    if b["type"] == "DiscreteTransferFcn" and len(num) > len(den):
        return None, None   # Simulink rejects it (denOrderGTEnumOrder; the lowering refuses it)
    if any(v != 0 for v in ic) or any(v != 0 for v in dic):
        return None, "non-zero initial states (recorded: InitialStates 0)"
    if den[0] != 1:
        return None, "a0 = %s (recorded: a0 = 1)" % _lit(den[0])
    if len(num) not in DFII_NUM_N[asic] or len(den) not in DFII_DEN_N[asic]:
        return None, "%d numerator / %d denominator coefficients on %s (recorded: %s / %s)" % (
            len(num), len(den), hw_, _span(DFII_NUM_N[asic]), _span(DFII_DEN_N[asic]))
    if all(v == 0 for v in num):
        return None, "an all-zero numerator (its output type is not recorded)"
    w = t_in[1]
    tc = []
    for key, vals, ib in (("Numerator", num, DFII_NUM_IB), ("Denominator", den, DFII_DEN_IB)):
        nz = [float(v) for v in vals if v != 0]
        f = coef_fl(nz, w)
        if not ib[0] <= w - f <= ib[1]:
            return None, "%s type sfix%d_En%d: %d integer bits (recorded: %d .. %d)" % (key, w, f, w - f, ib[0], ib[1])
        hi = (1 << (w - 1)) - 1
        if any(v > 0 and Fraction(v) * Fraction(2) ** f > hi for v in nz):
            # a positive value that only fits after rounding: Simulink's choice there is not recorded for a filter
            return None, "a positive %s value fits sfix%d_En%d only after rounding (not recorded)" % (key, w, f)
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
            return None, "the output %s with a numerator accumulator of fraction %d on %s (recorded: signed outputs " \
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


# ---- the dfiit class: Discrete Filter, FilterStructure
# 'Direct form II transposed', every internal type left to the library ('Inherit: Same as input' for the state and
# multiplicand, 'Inherit: Inherit via internal rule' for coefficients, products and accumulators), the output written
# as a signed fixdt, zero initial states, a0 = 1. One rule (its three open readings
# fixed by 14 witness recordings: 14 / 14 equal, each alternative reading differs on 2 .. 8 of them),
# equal at every recorded step (output and every state) on the 390 recorded in-domain designs. Answered only inside the span below:
# every axis lists what those recordings ran, per hardware.
DFIIT_WL = {False: frozenset({4, 5, 6, 8, 10, 12, 16, 18, 20, 24, 32}),   # input word lengths recorded (host)
            True: frozenset({4, 5, 6, 8, 10, 12, 16, 18, 20, 24, 32})}    # ... and on ASIC / FPGA
DFIIT_IN_FL_TOP = {False: 0, True: 1}   # input fraction 0 .. word - this (ASIC: fraction = word not recorded)
DFIIT_OUT_WL = {False: (6, 40), True: (6, 32)}   # the written output: signed, these word lengths
DFIIT_OUT_FL = {False: (2, 32), True: (2, 24)}   # ... and fraction lengths
DFIIT_OUT_SHIFT = {False: (-38, 5), True: (-31, -2)}   # output fraction - accumulator fraction
DFIIT_N = frozenset({2, 3, 4, 5})   # coefficients per vector (numerator and denominator of the same length)
DFIIT_NUM_IB, DFIIT_DEN_IB = (-1, 2), (2, 2)   # coefficient type integer bits (word - fraction) recorded
DFIIT_RND_ALL = ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest")
DFIIT_RND = {False: frozenset((r, s) for r in DFIIT_RND_ALL for s in ("on", "off")),
             True: frozenset({("Floor", "off"), ("Floor", "on"), ("Ceiling", "on"), ("Convergent", "on"),
                              ("Nearest", "on"), ("Round", "off"), ("Zero", "off")})}


def dfiit_input_ok(t, asic):
    return isinstance(t, tuple) and len(t) == 3 and t[0] == 1 and t[1] in DFIIT_WL[asic] and \
        0 <= t[2] <= t[1] - DFIIT_IN_FL_TOP[asic]


def dfiit_types(t_in, tout, asic, tnc, tdc):
    """The rule: state = input; numerator product b_k x, denominator product a_k y (y in the output type); host: a
    product of ideal word up to 32 bits takes the C width 8 / 16 / 32, over 32 its ideal word; ASIC / FPGA: ideal.
    One accumulator for the output and every state sum: fraction = the finest of the two products and the state,
    integer bits = the most of the two products and the state; host: 32 bits (64 when a product is over 32), the
    fraction cut to fit; ASIC / FPGA: integer + fraction + 2 bits."""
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
    """(b with every type written, None) inside the dfiit span; (None, why) for a Discrete Filter Direct form II
    transposed outside it (the older classes keep their own recorded cells, their refusal adds why); (None, None)
    when the design is another block / structure, or its output is inherited (Simulink's own refusal)."""
    import fxgraph_lib as G
    if b["type"] != "DiscreteFilter" or st != DFIIT:
        return None, None
    if "OutDataTypeStr" in inh:
        return None, None   # (IIRFilterCirularFixedPointSpecNotAllowed when the denominator product is inherited too)
    if not inh >= set(TYPE_KEYS) - {"OutDataTypeStr"}:
        w_ = sorted(set(TYPE_KEYS) - {"OutDataTypeStr"} - inh)
        return None, "the internal type %s written (recorded: every internal type inherited; Simulink runs a " \
            "written state type, but one recorded shape does not give its rule)" % \
            ", ".join(w_)
    for k, v in DFII_FIXED:
        if p[k].strip() != v:
            return None, "%s %r (recorded: %r)" % (k, p[k].strip(), v)
    for k in ("NumCoefMin", "NumCoefMax", "DenCoefMin", "DenCoefMax", "OutMin", "OutMax"):
        if p[k].strip() not in ("[]", ""):
            return None, "%s set (recorded: [])" % k
    hw_ = "ASIC/FPGA" if asic else "the host"
    if not dfiit_input_ok(t_in, asic):
        return None, "input %s on %s (recorded: signed inputs of %s bits, fraction 0 .. the word length%s)" % (
            G._tstr(t_in), hw_, _span(DFIIT_WL[asic]), " - 1" if asic else "")
    rm, sat = p["RndMeth"].strip(), p["SaturateOnIntegerOverflow"].strip()
    if (rm, sat) not in DFIIT_RND[asic]:
        return None, "RndMeth %r with saturation %r on %s (recorded: %s)" % (
            rm, sat, hw_, "every RndMeth with saturation on and off" if not asic else
            ", ".join("%s %s" % x for x in sorted(DFIIT_RND[asic])))
    try:
        num = _vals(p["Numerator"], where + ".Numerator")
        den = _vals(p["Denominator"], where + ".Denominator")
        ic = _vals(p["InitialStates"], where + ".InitialStates")
        dic = _vals(p["InitialDenominatorStates"], where + ".InitialDenominatorStates")
    except G.GraphError:
        return None, None   # (the lowering reports the parameter)
    if len(ic) != 1 or ic[0] != 0 or any(v != 0 for v in dic):
        return None, "InitialStates %s (recorded: the scalar 0; Simulink runs a non-zero one, " \
            "but one exactly storable value does not give how others are stored)" % \
            str(p["InitialStates"]).strip()[:40]
    a0_why = "a0 = %s (recorded: a0 = 1; Simulink runs a0 = 2, but one record " \
        "does not give where the division rounds)"
    if den[0] != 1:
        return None, a0_why % _lit(den[0])
    w = t_in[1]
    hi = (1 << (w - 1)) - 1
    tc = []
    for key, vals, ib in (("Numerator", num, DFIIT_NUM_IB), ("Denominator", den, DFIIT_DEN_IB)):
        nz = [float(v) for v in vals if v != 0] or [0.0]
        f = coef_fl(nz, w)
        if not ib[0] <= w - f <= ib[1]:
            return None, "%s type sfix%d_En%d: %d integer bits (recorded: %s)" % (
                key, w, f, w - f, "%d .. %d" % ib if ib[0] != ib[1] else "%d" % ib[0])
        if any(v > 0 and Fraction(v) * Fraction(2) ** f > hi for v in nz):
            return None, "a positive %s value fits sfix%d_En%d only after rounding (not recorded)" % (key, w, f)
        tc.append((1, w, f))
    tnc, tdc = tc
    if _quant(den[0], tdc) != 1:
        return None, a0_why % _lit(_quant(den[0], tdc))
    if len(num) != len(den) or len(num) not in DFIIT_N:
        return None, "%d numerator / %d denominator coefficients (recorded: equal lengths %s)" % (
            len(num), len(den), _span(DFIIT_N))
    if all(_quant(v, tnc) == 0 for v in num):
        return None, "an all-zero numerator (its output is not recorded)"
    tout = tuple(int(g) for g in _FIX.match(p["OutDataTypeStr"].strip()).groups())
    tnp, tdp, tacc = dfiit_types(t_in, tout, asic, tnc, tdc)
    if max(tnp[1], tdp[1], tacc[1]) > 64:
        return None, "a product or accumulator of %d bits (over 64)" % max(tnp[1], tdp[1], tacc[1])
    lo_w, hi_w = DFIIT_OUT_WL[asic]
    lo_f, hi_f = DFIIT_OUT_FL[asic]
    lo_s, hi_s = DFIIT_OUT_SHIFT[asic]
    if not (tout[0] == 1 and lo_w <= tout[1] <= hi_w and lo_f <= tout[2] <= hi_f and
            lo_s <= tout[2] - tacc[2] <= hi_s):
        return None, "the output %s with an accumulator of fraction %d on %s (recorded: signed outputs of %d .. %d " \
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


# ---- the xt class: Discrete Transfer Fcn / Discrete Filter, Direct form II,
# with some or all internal types written. Support domain:
# engine/iir_xt_domain.json, generated by the regression check from the recordings (each cell one recorded
# (block, input, hardware, RndMeth, saturation, written types) tuple whose every output sample an independent model
# reading reproduced; per cell the recorded coefficient shapes and the resolved internal types).
XT_KEYS = ("StateDataTypeStr", "NumCoefDataTypeStr", "DenCoefDataTypeStr", "NumProductDataTypeStr",
           "DenProductDataTypeStr", "NumAccumDataTypeStr", "DenAccumDataTypeStr", "OutDataTypeStr")
# recordings (both blocks, host and ASIC, saturation off / on): a written unsigned state stops Simulink
XT_UNSIGNED_STATE = (0, 16, 8)
_XT = None


def xt_domain():
    """{cell key (json text): {"cell", "shapes", "types", "sources"}} (engine/iir_xt_domain.json)"""
    global _XT
    if _XT is None:
        d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "iir_xt_domain.json"), encoding="utf-8"))
        _XT = {json.dumps(c["cell"]): c for c in d["cells"]}
    return _XT


def _xt_written(p):
    return {k: tuple(int(g) for g in _FIX.match(p[k].strip()).groups()) for k in XT_KEYS if _FIX.match(p[k].strip())}


def xt_type(b, p, st, t_in, asic, inh, where):
    """b with every internal type resolved (the xt class) when the filter lies in its recorded domain; None when
    the design is not of this class's shape (some internal type other than the output written, Direct form II,
    Discrete Transfer Fcn / Discrete Filter) so the other classes decide; a refusal with the reason otherwise."""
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
        _refuse(where + ".StateDataTypeStr", "%s with an unsigned state type: only fixdt(0,16,8) was recorded (a "
                "Simulink error); write a signed state type" % b["type"])
    if not set(written) - {"OutDataTypeStr"}:
        return None   # every internal type inherited (the output may be written): the other classes
    if "MultiplicandDataTypeStr" not in inh:
        _refuse(where + ".MultiplicandDataTypeStr", ('%s Direct form II with a written MultiplicandDataTypeStr '
            'and other internal types written: not recorded (the '
            'recorded models inherit this type); leave it to the library') % b["type"])
    wide_ = [k for k in XT_KEYS if k in written and written[k][1] > 64]
    if wide_:
        # (Simulink runs fixdt(1,72,40) accumulators; the engine holds up to 64 bits here)
        _refuse(where + "." + wide_[0], "%s %s %s: types over 64 bits are not supported by the engine for this "
                "block (Simulink runs it); use a type of at most 64 bits" % (b["type"], wide_[0], p[wide_[0]].strip()))
    rm = str(p.get("RndMeth", "Floor")).strip()
    sat = str(p.get("SaturateOnIntegerOverflow", "off")).strip()
    key = json.dumps([b["type"], list(t_in), bool(asic), rm, sat, [[k, list(written[k])] for k in XT_KEYS
                                                                   if k in written]])
    cell = xt_domain().get(key)
    wtxt = ", ".join("%s %s" % (k, p[k].strip()) for k in XT_KEYS if k in written)
    span_why = xt_span_why(b, p, t_in, asic, rm, sat, written, where)
    if cell is None and span_why:
        return None   # (the earlier classes' explicit patterns -- the recorded sets, the dense map's products -- or
        # their refusal, which names this class's domain: recordings)
        _refuse(where, ('%s Direct form II with the written internal types %s on a %s input (%s, RndMeth '
            '%s, saturation %s): this combination was not recorded -- the explicit-type '
            'class (engine/iir_xt_domain.json) takes only the recorded (block, input, '
            'hardware, rounding, saturation, written types) tuples; record this one to open it')
                % (b["type"], wtxt, G._tstr(t_in), "ASIC/FPGA" if asic else "host", rm, sat))
    for k_ in ("InitialStates", "InitialDenominatorStates"):
        if any(v != 0 for v in _vals(p.get(k_, "0"), where + "." + k_)):
            _refuse(where + "." + k_, "%s with written internal types and a non-zero %s: recorded with zero initial "
                    "states only; record it to open it" % (b["type"], k_))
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
    if span_why is None and (cell is None or shape not in cell["shapes"]):
        cell = None   # (the xt span: the rule's own types, below)
    elif shape not in cell["shapes"]:
        _refuse(where, "%s with these written types: %d numerator / %d denominator coefficients in %s / %s with a0 "
                "= %s: not recorded in this cell (recorded: %s); the library's coefficient types follow the values -- "
                "record this shape to open it" % (b["type"], len(nv), len(dv), G._tstr(tnc), G._tstr(tdc), _lit(a0),
                                                  "; ".join("%d / %d in %s / %s, a0 = %s" % (
                                                      s_[0], s_[1], G._tstr(tuple(s_[2])), G._tstr(tuple(s_[3])),
                                                      s_[4]) for s_ in cell["shapes"])))
    # the types (the regression check's reading; recordings: a denominator accumulator left to the
    # library with a written product takes the input's integer bits and fraction too, host 64 bits keeping the
    # integer bits)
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
                                                 (1, 32, min(fl_, 32 - ib_)) if ib_ + fl_ <= 32 or
                                                 max(t_in[1], tdp[1]) <= 32 else (1, 64, min(fl_, 64 - ib_)))
    T = {"StateDataTypeStr": tst, "NumCoefDataTypeStr": tnc, "DenCoefDataTypeStr": tdc, "NumProductDataTypeStr": tnp,
         "DenProductDataTypeStr": tdp, "NumAccumDataTypeStr": tna, "DenAccumDataTypeStr": tda,
         "OutDataTypeStr": written.get("OutDataTypeStr", tna)}
    if cell is not None and any(tuple(cell["types"][k]) != v for k, v in T.items()):
        _refuse(where, "%s: the resolved internal types differ from the recorded cell's -- not answered" % b["type"])
    # an inherited accumulator whose word no recording shows (the denominator one always; the numerator one when the
    # output is written): its word is not separated by the recordings (the same outputs were observed with 36, 37 and 64 bits),
    # so it is taken only when the worst-case sum cannot leave the narrowest candidate (integer bits as resolved,
    # no guard bits)
    wmax = Fraction(2) ** (tst[1] - tst[2] - 1)
    for nm, k_acc, tp, coefs, xin in (("denominator", "DenAccumDataTypeStr", tdp, den[1:], True),
                                      ("numerator", "NumAccumDataTypeStr", tnp, num,
                                       False)):
        if k_acc in written or (nm == "numerator" and "OutDataTypeStr" not in written):
            continue
        ib = max(tp[1] - tp[2], t_in[1] - t_in[2]) if xin else tp[1] - tp[2]
        bound = (Fraction(2) ** (t_in[1] - t_in[2] - 1) if xin else 0) + sum(
            min(Fraction(2) ** (tp[1] - tp[2] - 1), abs(c) * wmax) for c in coefs) + \
            (len(coefs) + 2) * Fraction(2) ** -min(tp[2], t_in[2] if xin else tp[2])
        if bound >= Fraction(2) ** (ib - 1):
            _refuse(where + "." + k_acc, "%s with %s left to the library and these coefficients: the %s sum can "
                    "exceed %d integer bits, where the accumulator words the recordings leave open (with / without "
                    "guard bits, 32 / 64 bits) give different results; write %s or record such an overflow to open it"
                    % (b["type"], k_acc, nm, ib, k_acc))
    b = dict(b)
    for k, v in T.items():
        b[k] = "fixdt(%d,%d,%d)" % v
    b["MultiplicandDataTypeStr"] = "fixdt(%d,%d,%d)" % t_in   # (not used by Direct form II)
    b["_Pat"] = "xt"
    b["_InCls"] = "xt"
    return b


def xt_inputs(block):
    return {tuple(c["cell"][1]) for c in xt_domain().values() if c["cell"][0] == block}


# the xt span: Discrete Transfer Fcn, Direct form II, some internal types written (the multiplicand left to the
# library), the rest -- the coefficient types among them -- left to the library, outside the recorded cells of
# engine/iir_xt_domain.json. The native grid FLTG (320 designs: 241 answered, every step and the compiled output type
# equal with the class's rule; each type parameter written, omitted or given as its library token; inputs direct or
# through a conversion; outputs direct, typed or through a back-propagating conversion). Each axis lists what that
# grid ran: written signed types (word lengths, integer bits = word - fraction), the input, the coefficient counts.
XT_SPAN_IN_WL = (8, 32)   # signed inputs, fraction 0 .. the word length, host and ASIC / FPGA
XT_SPAN_TYPES = {"StateDataTypeStr": ((8, 32), (0, 29)), "NumCoefDataTypeStr": ((8, 24), (1, 8)),
                 "DenCoefDataTypeStr": ((8, 24), (2, 5)), "NumProductDataTypeStr": ((24, 64), (-19, 58)),
                 "DenProductDataTypeStr": ((24, 64), (-11, 62)), "NumAccumDataTypeStr": ((32, 64), (-13, 59)),
                 "DenAccumDataTypeStr": ((32, 64), (-18, 59)), "OutDataTypeStr": ((12, 40), (0, 20))}
XT_SPAN_N = ((1, 4), (2, 4))   # numerator / denominator coefficients (the numerator not longer)
XT_SPAN_RND = ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest")   # saturation on / off


def xt_span_why(b, p, t_in, asic, rm, sat, written, where):
    """None when a Discrete Transfer Fcn with written internal types lies in the xt span (above), else why not."""
    import fxgraph_lib as G
    if b["type"] != "DiscreteTransferFcn":
        return "%s (the span was recorded for Discrete Transfer Fcn)" % b["type"]
    if not (isinstance(t_in, tuple) and len(t_in) == 3 and t_in[0] == 1 and
            XT_SPAN_IN_WL[0] <= t_in[1] <= XT_SPAN_IN_WL[1] and 0 <= t_in[2] <= t_in[1]):
        return "input %s" % (G._tstr(t_in) if isinstance(t_in, tuple) else t_in)
    if rm not in XT_SPAN_RND or sat not in ("on", "off"):
        return "RndMeth %s" % rm
    for k, t in written.items():
        (lo_w, hi_w), (lo_i, hi_i) = XT_SPAN_TYPES[k]
        if not (t[0] == 1 and lo_w <= t[1] <= hi_w and lo_i <= t[1] - t[2] <= hi_i):
            return "%s %s (recorded: signed, %d .. %d bits, %d .. %d integer bits)" % (
                k, G._tstr(t), lo_w, hi_w, lo_i, hi_i)
    for k in DFII_FIXED:
        if p[k[0]].strip() != k[1]:
            return "%s %r" % k
    try:
        nv = _vals(p["Numerator"], where + ".Numerator")
        dv = _vals(p["Denominator"], where + ".Denominator")
        ic = _vals(p["InitialStates"], where + ".InitialStates") + \
            _vals(p["InitialDenominatorStates"], where + ".InitialDenominatorStates")
    except G.GraphError:
        return "the coefficients do not parse"
    if not (XT_SPAN_N[0][0] <= len(nv) <= min(XT_SPAN_N[0][1], len(dv)) and
            XT_SPAN_N[1][0] <= len(dv) <= XT_SPAN_N[1][1]):
        return "%d / %d coefficients" % (len(nv), len(dv))
    if any(v != 0 for v in ic):
        return "non-zero initial states"
    tdc = written.get("DenCoefDataTypeStr") or (1, t_in[1], coef_fl([float(v) for v in dv if v != 0] or [0.0], t_in[1]))
    tnc = written.get("NumCoefDataTypeStr") or (1, t_in[1], coef_fl([float(v) for v in nv if v != 0] or [0.0],
                                                                    t_in[1]))
    if _quant(dv[0], tdc) != 1:
        return "a0 = %s after quantisation" % _lit(_quant(dv[0], tdc))
    if all(_quant(v, tnc) == 0 for v in nv):
        return "an all-zero numerator"
    return None


# ---- Biquad Filter (dsparch4/Biquad Filter, recordings: 21 of its 24 recordings reproduced at every step)
# Answered: BiQuadCoeffs (one row [b0 b1 b2 1 a1 a2] per section, a0 = 1), ScaleValues (one per section, or one more
# for the output; a gain of 1 is skipped, as optimizeScaleValues 'on' does), IIRFiltStruct 'Direct form II
# transposed' (default), 'Direct form II', 'Direct form I'; every data type at the library's mode except the output
# (outputMode 'Same as accumulator' or 'Binary point scaling' with outputWordLength / outputFracLength); Floor,
# wrap. With those modes every product, accumulator, state and section input / output is in the input type;
# numerator coefficients at the best precision of all of them at the input's word length, the denominator's likewise
# (own fraction length), scale values at the input's word length with scaleValueFracLength 14. Direct form II
# transposed feeds the accumulator (before the output cast) back; Direct form I keeps the section outputs.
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
# The rounding / overflow recordings (host, 85 Simulink runs, outputs only): roundingMode / overflowMode at
# the library's type modes. Every run equals one rule at every step: the
# roundingMode applies to every lossy cast (coefficient and scale-value products into the input type T, the cast to a
# written output); with overflowMode 'on' every such cast saturates and so does every addition, in the order the sum
# is written; Direct form I feeds back the section value in T, not the cast output. The cover below is the
# recording's span: its inputs, section counts, written outputs, coefficient / scale-value magnitudes, IC 0, host.
BQ_RNDOVF_RMODES = ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent")
BQ_RNDOVF_IN = ((1, 8, 6), (1, 12, 10), (1, 16, 14), (1, 32, 30))
BQ_RNDOVF_OUT = {((1, 16, 14), (1, 16, 12)), ((1, 16, 14), (1, 16, 15)), ((1, 16, 14), (1, 24, 20)),
             ((1, 8, 6), (1, 16, 12))}
BQ_RNDOVF_MAX_SECTIONS = 3            # 4 only in the recorded cell below
BQ_RNDOVF_CELL4 = ("Direct form II transposed", (1, 16, 14))
BQ_RNDOVF_SIMPLEST = ("Direct form II transposed", 1, (1, 16, 14), "off")   # (the one Simplest recording: equal with Floor)
BQ_RNDOVF_MAX_NUM, BQ_RNDOVF_MAX_DEN = 1.75, 1.7196   # compared as the doubles written
BQ_RNDOVF_SV = (0.5, 1.0)   # section scale values recorded 0.5 .. 1; the output's is 1
# Direct form I with an output the input type does not fit losslessly (coarser fraction or fewer integer bits): the
# fed-back section value differs from the output -- the (input, output) pairs recorded (every step)
BQ_DF1_LOSSY_REC = {((1, 16, 14), (1, 16, 12)), ((1, 16, 14), (1, 16, 15))}
# The input-type grid (host and ASIC / FPGA, 900 + 300 Simulink runs, outputs and compiled output types): the same
# rule at every step for signed inputs of 8 .. 32 bits with 0 .. word - 1 fraction bits (int8 / int16 / int32
# included), 1 .. 3 sections of Direct form I / II / II transposed, the output in the input type or written signed
# with 8 .. 32 bits and 0 .. word - 1 fraction bits (Direct form I with a lossy output too), coefficient magnitudes
# up to 1.9091 (numerator) / 1.902 (denominator), every rounding mode but Simplest, overflowMode on / off
BQ_IN_WL = (8, 32)
BQ_IN_OUT_WL = (8, 32)
BQ_IN_MAX_NUM, BQ_IN_MAX_DEN = 1.9091, 1.902


def bq_in_span(t):
    """A signed input (or written output) type of the input-type grid."""
    t = tuple(t)
    return len(t) == 3 and t[0] == 1 and BQ_IN_WL[0] <= t[1] <= BQ_IN_WL[1] and 0 <= t[2] <= t[1] - 1


def bq_in_out_ok(t_in, t_out):
    return bq_in_span(t_in) and len(t_out) == 3 and t_out[0] == 1 and \
        BQ_IN_OUT_WL[0] <= t_out[1] <= BQ_IN_OUT_WL[1] and 0 <= t_out[2] <= t_out[1] - 1


def _bq_lossless(t_in, t_out):
    return t_out[2] >= t_in[2] and t_out[1] - t_out[2] >= t_in[1] - t_in[2]


def bq_rndovf_cover(t_in, t_out, st, ns, rm, ovf, sfl, rows, sv, icv):
    """None if the design lies in the recorded rounding / overflow span, else what is outside it (for the refusal)."""
    t_in, t_out = tuple(t_in), tuple(t_out)
    if t_in not in BQ_RNDOVF_IN and not bq_in_span(t_in):
        return "input fixdt(%d,%d,%d) (recorded: signed, %d .. %d bits, 0 .. word - 1 fraction bits)" % (
            t_in + BQ_IN_WL)
    if t_out != t_in and (t_in, t_out) not in BQ_RNDOVF_OUT and not bq_in_out_ok(t_in, t_out):
        return "output fixdt(%d,%d,%d) on this input (recorded: the input type, or signed with %d .. %d bits and " \
            "0 .. word - 1 fraction bits)" % (t_out + BQ_IN_OUT_WL)
    if rm == "Simplest" and (st, ns, t_in, ovf) != BQ_RNDOVF_SIMPLEST or (rm == "Simplest" and t_out != t_in):
        return "roundingMode 'Simplest' outside its one recorded cell (Direct form II transposed, one section, " \
               "fixdt(1,16,14) in and out, overflowMode off)"
    if ns > BQ_RNDOVF_MAX_SECTIONS and not (ns == 4 and (st, t_in) == BQ_RNDOVF_CELL4 and t_out == t_in):
        return "%d sections (recorded: 1 .. %d; 4 with Direct form II transposed on fixdt(1,16,14) only)" % (
            ns, BQ_RNDOVF_MAX_SECTIONS)
    if str(sfl).strip() not in ("14", str(t_in[2])):
        return "scaleValueFracLength %s (recorded: 14 or the input's fraction length; unused at the library modes)" % sfl
    if any(abs(float(v)) > BQ_IN_MAX_NUM for r in rows for v in r[:3]) or \
            any(abs(float(v)) > BQ_IN_MAX_DEN for r in rows for v in r[4:6]):
        return "coefficient magnitudes up to %s (numerator) / %s (denominator) were recorded" % (
            BQ_IN_MAX_NUM, BQ_IN_MAX_DEN)
    if not (len(sv) == 1 and sv[0] == 1) and not (
            len(sv) == ns + 1 and sv[ns] == 1 and all(BQ_RNDOVF_SV[0] <= float(v) <= BQ_RNDOVF_SV[1] for v in sv[:ns])):
        return "ScaleValues %s (recorded: 1, or one per section in 0.5 .. 1 and 1 for the output)" % (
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
    """The Biquad's coefficient fraction length at word length wl ('Same word length as input'), from the values
    alone: wl - 2 - floor(log2 |v|), a negative power of two one bit finer (wl - 1 - log2 |v|), the smallest over the
    values; all zero: wl - 1. The rounded value is then saturated (1.99994 at 10 bits is sfix10_En8, 511/256).
    the stored coefficient types of all 186 recordings (the regression check
    dense); the Discrete Filter's rule differs (it widens for the rounded value: sfix10_En7 there)."""
    import math
    fls = []
    for v in vals:
        v = Fraction(v)
        if v != 0:
            k = exact_log2.floor(abs(v))
            fls.append(wl - 1 - k if v < 0 and exact_log2.whole(-v) else wl - 2 - k)
    return min(fls) if fls else wl - 1


def bq_rewrite(spec, info):
    """Each Biquad Filter whose input type is known (typed(): the hidden _In) as Gain / Sum / Unit Delay / DTC
    blocks named <block>\\x1d..., the output keeping the block's name."""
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
                _refuse(where + "." + k, "BiquadFilter %s %r: only the library value %r was recorded"
                        % (k, p[k], BQ_DEFAULTS[k]))
        rm, ovf, sfl = p["roundingMode"], p["overflowMode"], p["scaleValueFracLength"]
        if rm not in BQ_RNDOVF_RMODES + ("Simplest",):
            _refuse(where + ".roundingMode", "BiquadFilter roundingMode %r: one of %s"
                    % (rm, ", ".join(BQ_RNDOVF_RMODES + ("Simplest",))), "BAD_PARAM")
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
                    "scaling' were recorded" % p["outputMode"])
        rows = _bq_rows(p["BiQuadCoeffs"], where + ".BiQuadCoeffs")
        ns = len(rows)
        wl = t_in[1]
        fln = bq_coef_fl([v for r in rows for v in r[:3]], wl)
        fld = bq_coef_fl([v for r in rows for v in r[4:]], wl)
        tnc, tdc = (1, wl, fln), (1, wl, fld)
        for r in rows:
            if _quant(r[3], tdc) != 1 and r[3] != 1:
                # Simulink does not divide by a0 -- it uses a0 = 1 and warns
                # (dsp:dspblkbiquad:a0NotEqualOneWarn); the values are then those of a0 = 1, with a warning the export
                # check would fail on
                _refuse(where + ".BiQuadCoeffs", "BiquadFilter a0 = %s: Simulink ignores a0 (uses 1) and warns "
                        "(a0NotEqualOneWarn); divide the section by a0 and write a0 = 1" % _lit(r[3]))
        icv = _vals(p["IC"], where + ".IC")
        sv_in = _vals(p["ScaleValues"], where + ".ScaleValues")
        if st == "Direct form I" and not _bq_lossless(t_in, t_out) and (t_in, t_out) not in BQ_DF1_LOSSY_REC and \
                not (bq_in_out_ok(t_in, t_out) and bq_rndovf_cover(t_in, t_out, st, ns, p["roundingMode"],
                                                                   p["overflowMode"], p["scaleValueFracLength"],
                                                                   rows, sv_in, icv) is None):
            # Direct form I feeds back the section value in the input type, not the cast output: with an output the
            # input type does not fit losslessly the two differ from the first step, so such an output is answered
            # for the recorded (input, output) pairs only
            _refuse(where + ".outputMode", "BiquadFilter Direct form I with output fixdt(%d,%d,%d) on a fixdt(%d,%d,%d) "
                    "input: the fed-back section value differs from this output; recorded for %s only; record this "
                    "pair to open it" % (t_out + t_in + (", ".join(
                        "fixdt(%d,%d,%d) on fixdt(%d,%d,%d)" % (o + i) for i, o in sorted(BQ_DF1_LOSSY_REC)),)))
        transposed_i = st == "Direct form I transposed"
        if transposed_i and not (t_in == t_out == (1, 16, 14) and 1 <= ns <= 2 and
                                 rm in ("Floor", "Nearest") and ovf == "off" and sfl == "14" and
                                 sv_in == [1] and icv == [0] and all(row[3] == 1 and
                                 all(abs(c) <= Fraction(1, 2) and (16 * c).denominator == 1
                                     for c in row[:3] + row[4:]) for row in rows)):
            _refuse(where + ".IIRFiltStruct", "Direct form I transposed: verified for one or two S16.14 "
                    "sections, zero state, unit scale, and small exact coefficients with Floor or Nearest")
        why_rndovf = bq_rndovf_cover(t_in, t_out, st, ns, rm, ovf, sfl, rows, sv_in, icv)
        dflt = rm == "Floor" and ovf == "off" and sfl == "14"
        if not transposed_i and not dflt and why_rndovf is not None:
            k_ = "roundingMode" if rm != "Floor" else "overflowMode" if ovf != "off" else "scaleValueFracLength"
            _refuse(where + "." + k_, "BiquadFilter roundingMode %r, overflowMode %r, scaleValueFracLength %s: "
                    "recorded within a span only, and this design is outside it: "
                    "%s; record it to open it" % (rm, ovf, sfl, why_rndovf))
        cls = None
        if dflt and not transposed_i:
            import fxgraph_lib as G_
            try:
                if ns > REC_MAX_SECTIONS:
                    _refuse(where + ".BiQuadCoeffs", "BiquadFilter with %d sections: up to %d were recorded; "
                            "record one with %d sections to open it" % (ns, REC_MAX_SECTIONS, ns))
                classes = in_classes(t_in)
                # in_classes also names the Discrete Filter / Transfer Fcn input
                # classes (dfi, prod_acc, dtw ...); a Biquad was recorded on the old box, the dense map, class kp and
                # the recorded cells (iw) only -- any other class answered it (e.g. fixdt(1,31,29), (1,9,7))
                classes = tuple(c_ for c_ in classes if c_ in ("old", "dense", "kp", "iw"))
                if not classes:
                    _refuse(where, 'BiquadFilter input fixdt(%d,%d,%d): recorded for signed inputs of %d.. %d bits with %d.. '
                            '%d fraction bits and for fixdt(1,8,6), fixdt(1,10,8), fixdt(1,12,10)'
                            "; record it on this input to open it"
                            % (t_in + (REC_IN_WL[0], REC_IN_WL[1], REC_IN_FL[0], REC_IN_FL[1])))
                def bq_ct_(vals):   # the library coefficient type: best precision of all of them at the input's word
                    nz = [float(v) for v in vals if v != 0] or [0.0]
                    return (1, t_in[1], min(fc._best_precision_fl(v, 1, t_in[1]) for v in nz))
                iw_bq_ = t_out == t_in and any(("BiquadFilter", "biquad", tuple(t_in), None, a_) in iw_domain()
                                               for a_ in (False, True)) and len(rows) <= 2 and \
                    all(str(p.get(k_, v_)).strip() == v_ for k_, v_ in BQ_DEFAULTS.items() if k_ != "BiQuadCoeffs") and \
                    iw_coef_ok("BiquadFilter", "biquad", bq_ct_([v for r_ in rows for v in r_[:3]]),
                               bq_ct_([v for r_ in rows for v in r_[4:6]]))
                if not iw_bq_ and "iw" in classes:
                    classes = tuple(c_ for c_ in classes if c_ != "iw")
                    if not classes:
                        _refuse(where, ('BiquadFilter on a %s input: native recordings cover this input '
                            'with every parameter but BiQuadCoeffs at the library default, the '
                            'output in the input type, one or two sections and coefficient '
                            'magnitudes of the recorded scale only; record this one to open it') % ("fixdt(%d,%d,%d)" % tuple(t_in)))
                rec_outs = {c: o for c, o in (("old", (1, 16, 10)), ("dense", REC_DENSE_OUT)) if c in classes}
                if iw_bq_:
                    # recorded: every parameter but BiQuadCoeffs at the library default, one or two sections (one section on
                    # the host only); the hardware of the recorded cell is checked in post_compile, which knows it
                    info.setdefault("iw_bq_sections", {})[n] = len(rows)
                    cls = "iw"   # Biquad with the library types on this input (and hardware)
                elif t_out == t_in:
                    cls = "old" if "old" in classes else "dense" if "dense" in classes else classes[0]
                elif "kp" in classes and t_out in REC_KP_OUT:
                    cls = "kp"   # recordings (Biquad, host)
                elif t_out in rec_outs.values():
                    cls = [c for c, o in rec_outs.items() if o == t_out][0]
                else:
                    # a Direct form I with a lossy output type differs (the cast output is fed back) -- only
                    # the recorded outputs are answered
                    _refuse(where + ".outputMode", "BiquadFilter output fixdt(%d,%d,%d) on a fixdt(%d,%d,%d) input: recorded "
                            "with the accumulator's type and %s only; record this output type to open it"
                            % (t_out + t_in + (" / ".join("fixdt(%d,%d,%d)" % o for o in rec_outs.values()),)))
                if cls == "kp":
                    if len(rows) != 1:
                        _refuse(where + ".BiQuadCoeffs", "BiquadFilter on this input type: one section recorded "
                                "")
                    kp_coverage(list(rows[0][:3]), [1.0] + list(rows[0][4:]), where + ".BiQuadCoeffs", sets=KP_BQ_SETS)
                icv = _vals(p["IC"], where + ".IC")
                if len(icv) != 1:
                    _refuse(where + ".IC", "BiquadFilter IC %s: a scalar IC was recorded" % p["IC"])
                if icv[0] != 0:
                    # IC 0.5 on the small inputs (Direct form II transposed, ScaleValues 1), every
                    # state of every section starting at IC in the input type -- recorded equal there only
                    if "dense" in classes and t_out in (t_in, REC_DENSE_OUT):
                        cls = "dense"
                    else:
                        _refuse(where + ".IC", "BiquadFilter IC %s on a fixdt(%d,%d,%d) input with this output: a non-zero IC "
                                'was recorded on fixdt(1,8,6), fixdt(1,10,8), fixdt(1,12,10) inputs only'
                                "; record it to open it" % ((p["IC"],) + t_in))
                ic0 = _quant(icv[0], t_in)
                if cls == "dense" and st != "Direct form II transposed":
                    # ran the library structure only
                    _refuse(where + ".IIRFiltStruct", "BiquadFilter %s on a fixdt(%d,%d,%d) input: the small inputs were "
                            "recorded with Direct form II transposed only" % ((st,) + t_in))
            except G_.GraphError as e_:
                if why_rndovf is not None:
                    if e_.code != "UNSUPPORTED":
                        raise
                    raise G_.GraphError(e_.code, e_.where, "%s; the Biquad input-type grid does not cover it either: %s"
                                        % (e_.message, why_rndovf))
                cls = None   # outside the older classes, inside the recorded rounding / overflow span
        if cls is None:
            cls, ic0 = "rndovf", Fraction(0)
        sv = _vals(p["ScaleValues"], where + ".ScaleValues")
        if not ((len(sv) == 1 and sv[0] == 1) or len(sv) == ns + 1):
            # a scalar gain other than 1 quantises differently; one value per section is
            # refused by Simulink (2 sections) -- only 1, or one per section plus the output's, were recorded
            _refuse(where + ".ScaleValues", "BiquadFilter ScaleValues %s for %d section(s): recorded as 1 or as %d values "
                    "(one per section and one for the output); record this form to open it" % (p["ScaleValues"], ns, ns + 1))
        if len(sv) == 1 and ns > 1 and sv[0] != 1:
            _refuse(where + ".ScaleValues", "one scale value for %d sections: not recorded; give one per section "
                    "(and one for the output)" % ns)
        if len(sv) not in (1, ns, ns + 1):
            _refuse(where + ".ScaleValues", "%d scale values for %d sections (one per section, or one more)"
                    % (len(sv), ns), "BAD_PARAM")
        # the scale values' type: the coefficients' magnitude rule over the values other than 1 (a gain of 1 is
        # skipped, optimizeScaleValues) at the input's word length -- the stored types of every recording
        # (recordings [0.0675 1] at 12 bits: sfix12_En14; recordings [0.5 0.75 1] at 8 bits: sfix8_En7)
        tsc = (1, wl, bq_coef_fl([v for v in sv if v != 1], wl))
        if len(sv) == ns + 1 and sv[ns] != 1 and (sv[ns] <= 0 or not exact_log2.whole(sv[ns])):
            # recordings (silent wrong, confirmed natively): the output scale value 0.3 was off by 1 LSB at some
            # steps; only 1 and 0.5 were recorded there (section scale values 0.0675 / 0.75 are recorded and equal)
            _refuse(where + ".ScaleValues", "BiquadFilter output scale value %s (the last of ScaleValues): recorded as 1 "
                    "or a power of two only; scale the coefficients instead, or record this value to open it"
                    % ("%g" % float(sv[ns])))
        sv0_ = list(sv)
        sv = [v if v == 1 else _quant(v, tsc) for v in sv]
        # recordings (parameter_quantization): the coefficients (b into the numerator type, a0 / a1 / a2 into the
        # denominator type -- a0 is used as 1), the scale values and IC as used, under the user's locations
        for i_, r_ in enumerate(rows):
            for c_, v_ in enumerate(r_):
                loc_ = "%s.BiQuadCoeffs[%d]" % (where, c_ + 1) if ns == 1 else \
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
        if not transposed_i and why_rndovf is None and icv == [0]:
            # inside the input-type grid's span, which was recorded on ASIC / FPGA too
            info.setdefault("bq_cover", set()).add(n)
        # (recorded) roundingMode on every lossy cast, overflowMode on every cast and addition
        # ('Simplest' only in its recorded cell, where it equals Floor)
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
                # saturating: each addition saturates, in the order the sum is written -- a chain of
                # two-input sums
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
            new[nm] = {"type": "UnitDelay", "InitialCondition": _lit(ic0)}   # every state starts at IC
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
            b0, b1, b2 = (_quant(c, tnc) for c in (b0, b1, b2))   # stored saturated (the edge value 1.99994 in
            a1, a2 = (_quant(c, tdc) for c in (a1, a2))         # sfix10_En8 is 511/256)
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
                # Transposition reverses the order of the pole and zero sections. Round the
                # denominator products before negating them in the feedback state updates.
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
            else:   # Direct form I: input and section-output histories
                x1 = delay("x1_%d" % k, v)
                x2 = delay("x2_%d" % k, x1)
                y1 = pre + "y1_%d" % k
                y2 = pre + "y2_%d" % k
                acc = total("acc%d" % k, "+++--", [gain("b0_%d" % k, b0, tnc, v), gain("b1_%d" % k, b1, tnc, x1),
                                                    gain("b2_%d" % k, b2, tnc, x2), gain("a1_%d" % k, a1, tdc, y1),
                                                    gain("a2_%d" % k, a2, tdc, y2)])
                conv(yk, t_sec, acc)
                # the section value in the input type is fed back, not the cast output
                delay("y1_%d" % k, acc)
                delay("y2_%d" % k, y1)
            v = yk
        if final_g is not None:
            conv(n, t_out, gain("gout", final_g, tsc, v))
        lines = [ln for ln in lines if ln.get("dst") != n] + nl
        blocks.pop(n)
        blocks.update(new)
    return _with_notes(dict(spec, blocks=blocks, lines=lines), pnotes)
