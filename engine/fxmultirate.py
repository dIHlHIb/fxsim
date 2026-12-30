"""multirate simulation of a compiled design (Python reference path).

Timing rules: recordings, fitted to recordings (recordings*_dev):
  * every signal has a discrete period (a Fraction of seconds) and offset 0; the base step is the gcd of all
    periods; a block executes on the base steps that are multiples of its period and holds its output between;
  * single-input blocks inherit their input's period, multi-input blocks the gcd of their inputs' periods;
  * within a base step blocks execute in the data-dependency order; delays advance on their own hits;
  * Downsample K, offset o (multirate): y[m] = x[mK] for o = 0, else y[0] = IC and y[m] = x[(m-1)K + o];
    single-rate: output at the input rate = the latest x[i] with i mod K = o (IC before the first);
  * Upsample L, offset o: output period P/L; y[j] = x[j div L] when j mod L = o, else 0;
  * Rate Transition fast -> slow: the current input; slow -> fast (out = in / K): Integrity on and Deterministic on:
    y[j] = IC for j < K, else x[j div K - 1]; Integrity on, Deterministic off: y[0] = IC, y[j] = x[(j-1) div K];
    Integrity off: y[j] = x[j div K]; a period ratio that is not an integer is refused (as Simulink does).
Anything else (non-zero offsets, Enforce single-rate Upsample, explicit periods that clash) is refused."""
import os
import re
from fxpattern import Late
import collections
import exact_log2
import math
import struct
from fractions import Fraction

import fxgraph_lib as G


_NUM = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_RATIO = r"[+-]?[0-9]+/[1-9][0-9]*"


def _number(text, where):
    """Reject non-finite and underflowing operands before exact rational arithmetic."""
    x = float(text)
    if not math.isfinite(x):
        raise G.GraphError("UNSUPPORTED", where, "%r evaluates to %s in binary64; this clock spelling "
                           "requires finite numeric operands" % (text, x))
    if x == 0:
        if any(c in "123456789" for c in re.split("[eE]", text)[0]):
            raise G.GraphError("UNSUPPORTED", where, "%r underflows to zero in binary64" % text)
        return Fraction(0), x
    return Fraction(text), x


def _frac(text, where, receipt=False):
    t = str(text).strip()
    ratio = re.fullmatch(r"(%s)\s*/\s*(%s)" % (_NUM, _NUM), t)
    if ratio and (receipt or re.fullmatch(_RATIO, t)):
        a, x = _number(ratio[1], where)
        b, y = _number(ratio[2], where)
        if y == 0:
            raise G.GraphError("BAD_PARAM", where, "zero divisor in sample-time ratio %r" % t)
        result = x / y
        if not math.isfinite(result) or (result == 0 and a):
            raise G.GraphError("UNSUPPORTED", where, "ratio %r overflows or underflows in binary64" % t)
        value = a / b
        _binary64_guard(value, result, t, where)
        if (a.denominator == 1 and Fraction(x) != a) or (b.denominator == 1 and Fraction(y) != b):
            raise G.GraphError("UNSUPPORTED_RATE", where, "integer operands in %r are not exactly representable "
                               "as binary64; write the reduced clock" % t)
        # A recording spelling for a numeric ratio must evaluate to that very clock.
        # Never infer its value by dividing the pre-rounding decimal operands.
        if Fraction(x) / Fraction(y) != value or float(value) != result:
            raise G.GraphError("UNSUPPORTED", where, "ratio %r has different values from its decimal and "
                               "binary64 operands; write the evaluated period %r" % (t, result))
        if not re.fullmatch(_RATIO, t):
            # The recorded extension is a quotient of whole numbers spelled with
            # an optional decimal point / trailing zeros, or blanks around '/'.
            whole = r"[+-]?[0-9]+(?:\.0*)?"
            if not (re.fullmatch(whole, ratio[1]) and re.fullmatch(whole, ratio[2])):
                raise G.GraphError("UNSUPPORTED", where, "the operand spelling in %r is outside the recorded "
                                   "whole-number sample-time ratios" % t)
        return Fraction(result)
    if re.fullmatch(r"(?:%s)\s*[-+*/^]\s*(?:%s)" % (_NUM, _NUM), t):
        raise G.GraphError("UNSUPPORTED", where, "a sample-time expression (%r) is not evaluated here; write the "
                           "value as a numeric literal or a ratio of two whole numbers" % text)
    if not re.fullmatch(_NUM, t):
        raise G.GraphError("BAD_PARAM", where, "rational sample-time value required, got %r (a MATLAB numeric "
                           "literal or a ratio of two whole numbers)" % text)
    v, x = _number(t, where)
    _binary64_guard(v, x, t, where)
    return Fraction(x)


def stop_value(raw):
    """Read the public stop-time grammar before passing the horizon to any planner."""
    text = str(raw).strip()
    if not (re.fullmatch(_NUM, text) or re.fullmatch(_RATIO, text)):
        raise G.GraphError("BAD_PARAM", "stop_time", "number or rational string required")
    if "/" in text:
        a, b = text.split("/")
        _, x = _number(a, "stop_time")
        _, y = _number(b, "stop_time")
        value = x / y
        if not math.isfinite(value) or (value == 0 and x != 0):
            raise G.GraphError("UNSUPPORTED", "stop_time", "time ratio overflows or underflows in binary64")
    else:
        _, value = _number(text, "stop_time")
    if value < 0:
        raise G.GraphError("BAD_PARAM", "stop_time", "must be >= 0")
    return Fraction(value)


def grid_stop(stop, period, offset=0):
    """Include a hit whose binary64 time lies at most 128 binary64 values above the requested stop's double (native
    recordings recordings: 1008 runs, every series runs the step at 128 values below it and
    stops before it at 256); the counts in between are refused."""
    if stop <= offset or (stop - offset) % period == 0:
        return stop
    next_hit = offset + ((stop - offset) // period + 1) * period
    try:
        k = (stop - offset) // period + 1
        # native's stamp of that hit: fl(o + fl(k * fl(h)))
        hit, low = float(offset) + float(k * Fraction(float(period))), float(stop)
    except OverflowError:
        return stop  # A finite stop never includes an unrepresentably late next hit.
    if low < 0:
        return stop
    if hit <= low:
        return next_hit   # native's stamp of the hit is at or before the stop
    gap = struct.unpack("<q", struct.pack("<d", hit))[0] - struct.unpack("<q", struct.pack("<d", low))[0]
    if gap <= 128:
        return next_hit
    if gap < 256:
        raise G.GraphError("UNSUPPORTED", "stop_time", "the stop time lies %d binary64 values below a solver step; "
                           "native runs the step within 128 values and stops before it from 256 (recorded), between "
                           "them it is not recorded" % gap)
    return stop


def edge_comma(text):
    return bool(re.fullmatch(r"\[\s*,.*\]|\[.*,\s*\]", str(text).strip()))


def receipt_expression(original):
    """Spellings that need a complete recording before the ordinary planner sees a literal."""
    text = str(original).strip()
    return edge_comma(text) or ("/" in text and not all(
        re.fullmatch(_NUM, part) or re.fullmatch(_RATIO, part)
        for part in text.strip("[]").replace(",", " ").split()))


def _binary64_guard(exact, double, text, where):
    """A period written with more digits than binary64 holds, whose double MATLAB reads is a whole number of seconds
    (1.0000000000000001 is 1.0 there): the clock count at the boundary depends on which value is used -- refused."""
    if Fraction(double) != exact and Fraction(double).denominator == 1:
        raise G.GraphError("UNSUPPORTED", where, "sample time %r is %s in binary64 (what MATLAB reads) but not "
                           "exactly; the step count at the end of the run is not determined here -- write %s"
                           % (text, int(double), int(double)))


def _multiple(text, where):
    """A Rate Transition's OutPortSampleTimeMultiple: a dimensionless multiple, read as before -- a numeric literal
    or a ratio of two numeric literals ('2', '2/1', '2.0/1.0', '2 / 1')."""
    t = str(text).strip()
    m = re.fullmatch(r"(%s)\s*/\s*(%s)" % (_NUM, _NUM), t)
    if m:
        _, x = _number(m[1], where)
        _, y = _number(m[2], where)
        if y == 0:
            raise G.GraphError("BAD_PARAM", where, "zero divisor in sample-time multiple %r" % t)
        value = x / y
        if not math.isfinite(value) or (x != 0 and value == 0):
            raise G.GraphError("UNSUPPORTED", where, "multiple %r overflows or underflows in binary64" % t)
    elif re.fullmatch(_NUM, t):
        _, value = _number(t, where)
    else:
        raise G.GraphError("BAD_PARAM", where, "rational multiple required, got %r" % text)
    return Fraction(value)


def canonical_sample_time(p, where):
    """The block's SampleTime written once in canonical form ('-1', 'inf', 'P' or '[P O]' with P, O exact: an
    integer or a ratio a/b). A malformed clock raises a diagnostic at its own field."""
    v = str(p.get("SampleTime", "-1")).strip()
    if v in ("inf", "Inf"):
        return "inf"
    t, o = _sample_time(p, where, with_offset=True, receipt=True)
    if t is None:
        return "-1"
    def txt(x):
        # This is the shortest round-tripping decimal for the evaluated binary64
        # clock. _frac recovers that same exact dyadic for arithmetic.
        return str(x.numerator) if x.denominator == 1 else repr(float(x))
    return txt(t) if o == 0 else "[%s %s]" % (txt(t), txt(o))


def decimator_source_period(text):
    """A finite zero-phase clock whose literal can be written back to the native block."""
    scalar = r"(?:[+]?[0-9]+/[0-9]+|[+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?)"
    match = re.fullmatch(rf"(?:(?P<plain>{scalar})|\[\s*(?P<vector>{scalar})(?:[\s,]+[+]?0(?:\.0*)?)?\s*\])",
                         str(text).strip())
    if match is None:
        return None
    value = match["plain"] or match["vector"]
    try:
        if "/" in value and any(int(part) > 2**53 for part in value.split("/")):
            return None
        period = _frac(value, "SampleTime")
        return period if 0 < float(period) < math.inf else None
    except (G.GraphError, OverflowError, ValueError, ZeroDivisionError):
        return None


def _gcd(a, b):
    return Fraction(math.gcd(a.numerator * b.denominator, b.numerator * a.denominator), a.denominator * b.denominator)


def _int_param(p, key, where, lo=1):
    try:
        v = int(str(p[key]).strip())
    except (ValueError, KeyError):
        raise G.GraphError("BAD_PARAM", where + "." + key, "integer required")
    if v < lo:
        raise G.GraphError("BAD_PARAM", where + "." + key, "must be >= %d" % lo)
    return v


def _sample_time(p, where, with_offset=False, key="SampleTime", receipt=False):
    loc_ = where + "." + key if key else where   # the field the value came from
    v = str(p.get("SampleTime", "-1")).strip()
    off = Fraction(0)
    if v in ("inf", "Inf"):
        return (None, off) if with_offset else None
    if "[" in v or "]" in v:
        depth_, ok_, top_, maxd_ = 0, True, 0, 0
        for ch_ in v:
            if ch_ == "[":
                depth_ += 1
                top_ += depth_ == 1
                maxd_ = max(maxd_, depth_)
            elif ch_ == "]":
                depth_ -= 1
            ok_ = ok_ and depth_ >= 0
        if not ok_ or depth_ != 0:
            # '[2 0' / '2 0]' / '[2] 0]': MATLAB cannot evaluate the text (unbalanced brackets)
            raise G.GraphError("BAD_PARAM", loc_, "%r is not a valid MATLAB expression (unbalanced "
                               "brackets); Simulink rejects it" % v)
        if maxd_ > 1:
            # '[[2 0]]' is a valid MATLAB expression (the same vector); nested brackets in a sample time are not
            # recorded
            raise G.GraphError("UNSUPPORTED", loc_, "a sample time written with nested brackets "
                               "(%r) is not recorded; write it as [period offset]" % v)
        if top_ != 1 or not (v.startswith("[") and v.endswith("]")):
            # '[2] + 0', '[2]+[0]': an arithmetic expression around a bracketed vector
            raise G.GraphError("UNSUPPORTED", loc_, "a sample-time expression (%r) is not "
                               "evaluated here; write the value as a period or [period offset]" % v)
        inner_ = v[1:-1].strip()
        if re.search(r",\s*,", inner_):
            # '[-1,,0]': an empty element is a MATLAB syntax error
            raise G.GraphError("BAD_PARAM", loc_, "%r has an empty vector element: MATLAB cannot "
                               "evaluate it; Simulink rejects it" % v)
        inner_ = inner_.strip(",").strip()
        parts = re.split(r"\s*,\s*|\s+", inner_) if inner_ else []
        if any(not (re.fullmatch(_NUM, x_) or re.fullmatch(_RATIO, x_)) for x_ in parts):
            # '[2 / 1]', '[2 + 0]': an expression inside the brackets (MATLAB may evaluate it to a scalar)
            raise G.GraphError("UNSUPPORTED", loc_, "a sample-time expression (%r) is not evaluated "
                               "here; write the value as a period or [period offset] of numeric literals" % v)
        if len(parts) not in (1, 2):
            # '[2 1 3]' was read as period 2 (Simulink:SampleTime:InvTsParamSetting_Vector)
            raise G.GraphError("BAD_PARAM", loc_, "a sample time is a period or [period offset]; "
                               "%r is rejected by Simulink" % v)
        if len(parts) == 2:
            off = _frac(parts[1], loc_, receipt)
            if off != 0 and not with_offset:
                raise G.GraphError("UNSUPPORTED_RATE", loc_, "this sample-time offset is outside the recorded simulation domain")
        v = parts[0]
    t = _frac(v, loc_, receipt)
    if t == -1 and off == 0:
        if not receipt and str(p.get("SampleTime", "-1")).strip() != "-1":
            raise G.GraphError("UNSUPPORTED", loc_, "this spelling of the inherited clock is outside the recorded design")
        # -1 in any spelling ('-1', '-1.0', '[-1]', '[-1 0]'): inherited
        return (None, off) if with_offset else None
    if t <= 0:
        raise G.GraphError("UNSUPPORTED_RATE", loc_, "only discrete positive periods")
    if not (0 <= off < t):
        # recordings (72 records, both solver modes): [P P], [P P+1], [P -1] -- Simulink rejects
        # them before compiling (Simulink:SampleTime:InvTsParamSetting_Vector)
        raise G.GraphError("BAD_PARAM", loc_, "sample time offset %s outside [0, %s): Simulink "
                           "rejects it (InvTsParamSetting_Vector)" % (off, t))
    return (t, off) if with_offset else t


# ---------------------------------------------------------------- FIR Decimation / Interpolation (dspmlti4)
# Rules fitted to recordings:
#   coefficients: explicit fixdt, or 'Same word length as input' = signed, best precision; quantised to nearest,
#   saturated. Inherited product / accumulator / output types are signed; 'Same as input' = signed version of the
#   input type; product 'Inherit via internal rule' = full precision (w_x + w_c, also for an unsigned input),
#   widened to the next native word (8 / 16 / 32 / 64) -- an ideal product above 32 bits is rejected like Simulink
#   (dspshared:block:outProdWdLenUnsupHdwr); accumulator internal rule = ideal product width + ceil(log2(taps per
#   phase)), widened to a native word. Every product is cast to the product type, then to the accumulator type,
#   summed in the accumulator (wrap or saturate), the sum cast to the output type, all with the block's rounding
#   ('Simplest' behaves as Floor). Decimation sums the polyphase branches from the last phase to the first;
#   interpolation sums the taps of the active phase in coefficient order. The transposed structure with saturation
#   is supported only when every partial sum fits in the recorded accumulator.
FIR_RM = {"Floor": "Floor", "Ceiling": "Ceiling", "Zero": "Zero", "Nearest": "Nearest", "Round": "Round",
          "Convergent": "Convergent", "Simplest": "Floor"}


def _native(w):
    for n in (8, 16, 32, 64):
        if w <= n:
            return n
    return w


# R2026b designMultirateFIR(1, R). The interpolation prototype is exactly R times these taps.
_AUTO_FIR = {
    2: (
        0.0, -0.00010053834454252405, 0.0, 0.00038703770665648166, 0.0,
        -0.0010214027642620218, 0.0, 0.002228554058301237, 0.0, -0.00430901373957743,
        0.0, 0.007661071732386223, 0.0, -0.012841319952087772, 0.0,
        0.02073559373844956, 0.0, -0.03306917127680294, 0.0, 0.05420190659115471,
        0.0, -0.10017100235034436, 0.0, 0.3162880483256238, 0.5,
        0.3162880483256238, 0.0, -0.10017100235034436, 0.0, 0.05420190659115471,
        0.0, -0.03306917127680294, 0.0, 0.02073559373844956, 0.0,
        -0.012841319952087772, 0.0, 0.007661071732386223, 0.0, -0.00430901373957743,
        0.0, 0.002228554058301237, 0.0, -0.0010214027642620218, 0.0,
        0.00038703770665648166, 0.0, -0.00010053834454252405,
    ),
    3: (
        0.0, -4.302049539998711e-05, -7.601343876031612e-05, 0.0, 0.00018487124619081226,
        0.0002675358100890188, 0.0, -0.0005097078342630062, -0.0006787959355852994, 0.0,
        0.0011407690199314669, 0.0014464278234642173, 0.0, -0.0022436979078414862, -0.0027521260481395654,
        0.0, 0.004037513419562271, 0.0048376681337442655, 0.0, -0.006824052783861,
        -0.008046417641326242, 0.0, 0.011070838087278451, 0.012941029950154346, 0.0,
        -0.017654667293030092, -0.020661234151834813, 0.0, 0.028687013916059156, 0.03423759136970103,
        0.0, -0.05134950515085673, -0.06585567533935248, 0.0, 0.1362791750483513,
        0.2748850383817785, 0.3333333333333333, 0.2748850383817785, 0.1362791750483513, 0.0,
        -0.06585567533935248, -0.05134950515085673, 0.0, 0.03423759136970103, 0.028687013916059156,
        0.0, -0.020661234151834813, -0.017654667293030092, 0.0, 0.012941029950154346,
        0.011070838087278451, 0.0, -0.008046417641326242, -0.006824052783861, 0.0,
        0.0048376681337442655, 0.004037513419562271, 0.0, -0.0027521260481395654, -0.0022436979078414862,
        0.0, 0.0014464278234642173, 0.0011407690199314669, 0.0, -0.0006787959355852994,
        -0.0005097078342630062, 0.0, 0.0002675358100890188, 0.00018487124619081226, 0.0,
        -7.601343876031612e-05, -4.302049539998711e-05,
    ),
}


def _coefs(p, where):
    if p.get("FilterSource") == "Auto":
        dec = "D" in p and "L" not in p
        factor = _factor(p, dec, where)
        if factor not in _AUTO_FIR:
            raise G.GraphError("UNSUPPORTED", where + ".FilterSource", "Automatic FIR coefficients are recorded for factors 2 and 3.")
        taps = _AUTO_FIR[factor]
        return taps if dec else [factor * x for x in taps]
    try:
        return [float(x) for x in str(p["h"]).strip().strip("[]").replace(",", " ").split()]
    except ValueError:   # the shared rule: a MATLAB expression is UNSUPPORTED, anything else BAD_PARAM
        raise G.not_a_number(p["h"], where + ".h", "numeric coefficient vector")


def _fixdt_param(text, where):
    t = G._fixdt(text, where)
    if t is None:
        raise G.GraphError("UNSUPPORTED", where, "fixdt(...) required, got %r" % (text,))
    return t


def _fir_coef_fl(c, w):
    """Best-precision fraction length of one FIR Decimation / Interpolation coefficient in a signed w-bit word: the
    largest f with -2^(w-1) <= c 2^f < 2^(w-1) (before rounding)."""
    x = Fraction(c)
    f = w - 1 - (exact_log2.floor(abs(c)) if c else 0)
    lim = Fraction(1 << (w - 1))
    while not (-lim <= x * Fraction(2) ** f < lim):
        f -= 1
    while -lim <= x * Fraction(2) ** (f + 1) < lim:
        f += 1
    return f


def _factor(p, dec, where):
    """The decimation (D) or interpolation (L) factor: a positive integer (0 divided by zero)."""
    k = "D" if dec else "L"
    try:
        R = int(str(p[k]).strip())
    except ValueError:
        raise G.GraphError("BAD_PARAM", "%s.%s" % (where, k), "an integer factor is required")
    if R < 1:
        raise G.GraphError("BAD_PARAM", "%s.%s" % (where, k), "%s factor %d: a positive integer is required"
                           % ("decimation" if dec else "interpolation", R))
    return R


def fir_types(p, xt, where, asic=False):
    """(coef, product, accumulator, output) types of a FIR Decimation / Interpolation for input type xt; asic: the
    hardware is ASIC/FPGA (the internal-rule product / accumulator words differ)."""
    if xt == G.BOOL:
        raise G.GraphError("UNSUPPORTED", where, "boolean input to a multirate FIR")
    # only the recorded multirate settings are modelled (the .slx path checks them in the regression check)
    for k, ok in (("FilterSource", "Dialog parameters"), ("framing", "Allow multirate processing")):
        if k == "FilterSource" and p.get(k) == "Auto":
            supported = (not asic and xt == (1, 16, 14) and p["roundingMode"] == "Nearest" and p["overflowMode"] == "off"
                         and p["firstCoeffMode"] == "Same word length as input" and p["outputMode"] == "Same as input"
                         and p["prodOutputMode"] == p["accumMode"] == "Inherit via internal rule"
                         and p.get("filtStruct", "Direct form") == "Direct form"
                         and str(p.get("outputBufInitCond", "0")) in ("0", "0.125"))
            if supported:
                continue
        if str(p.get(k, ok)) != ok:
            raise G.GraphError("UNSUPPORTED", "%s.%s" % (where, k), "%s=%r is not supported (only %r)" % (k, p[k], ok))
    h = _coefs(p, where)
    dec = "D" in p and "L" not in p
    R = _factor(p, dec, where)
    if p["roundingMode"] not in FIR_RM:
        raise G.GraphError("UNSUPPORTED", where + ".roundingMode", "rounding %r" % p["roundingMode"])
    if dec and p.get("filtStruct") == "Direct form transposed" and p["overflowMode"] == "on":
        # In this common Q format even a full-scale input cannot saturate any partial sum.
        # At most five products are rounded, with half an LSB of error per product.
        exact = all(p.get(prefix + "Mode") == "Binary point scaling" and
                    p.get(prefix + "DataTypeStr") == "fixdt(1,16,14)" for prefix in ("firstCoeff", "prodOutput", "accum"))
        bounded = (not asic and R in (2, 3) and xt == (1, 16, 14) and exact and p["outputMode"] == "Same as input"
                   and p["roundingMode"] == "Nearest" and len(h) <= 5 and sum(abs(x) for x in h) <= 0.5
                   and all((16 * x).is_integer() for x in h) and str(p.get("outputBufInitCond", "0")) == "0")
        if not bounded:
            raise G.GraphError("UNSUPPORTED", where + ".filtStruct", "FIR Decimation: transposed structure with saturation "
                               "is not supported (direct form, or wrap-around)")
    if dec and p.get("filtStruct", "Direct form") not in ("Direct form", "Direct form transposed"):
        raise G.GraphError("UNSUPPORTED", where + ".filtStruct", "%r" % p["filtStruct"])
    if p["firstCoeffMode"] == "Binary point scaling":
        ct = _fixdt_param(p["firstCoeffDataTypeStr"], where + ".firstCoeffDataTypeStr")
    elif p["firstCoeffMode"] == "Same word length as input" and all(c == 0 for c in h):
        # all-zero coefficients make Simulink's inherited coefficient type its own (fraction ~1000)
        raise G.GraphError("UNSUPPORTED", where + ".h", "every coefficient is 0 with the inherited coefficient type, "
                           "whose type Simulink chooses by a rule not modelled; give an explicit coefficient type")
    elif p["firstCoeffMode"] == "Same word length as input":
        # the Gain parameter's rule per coefficient, as Discrete FIR -- recordings: -1 fits En15
        # on sfix16 (the |h|-symmetric _best_fl gave En14)
        # recordings (neighbourhood probe): the fraction is the largest at
        # which each coefficient lies inside [-2^(w-1), 2^(w-1)) LSB before rounding -- 0.9476 on 4 bits is sfix4_En3
        # (saturated to 0.875, a precision-loss warning, inside the one LSB Simulink accepts), where the Gain
        # parameter's rule (nearest-rounded value must fit) gave En2: 122 of 125 values wrong. the recorded
        # -1 -> En15 on sfix16 holds under both
        fls = [_fir_coef_fl(c, xt[1]) for c in h if c != 0]
        ct = (1, xt[1], min(fls) if fls else xt[1] - 1)
        if xt[1] < 2:
            # a one-bit input gives a signed one-bit coefficient type, which Simulink does not allow
            # (as the Sum); what it picks instead is not recorded
            raise G.GraphError("UNSUPPORTED_WIDTH", where + ".firstCoeffMode", "the coefficient type 'Same word length "
                               "as input' of a one-bit input is a signed one-bit type, which Simulink does not allow; "
                               "its choice here is not recorded")
    else:
        raise G.GraphError("UNSUPPORTED", where + ".firstCoeffMode", "%r" % p["firstCoeffMode"])
    xs = (1, xt[1], xt[2])
    pm = p["prodOutputMode"]
    pw = xt[1] + ct[1]   # an unsigned w_x by signed w_c product fits in w_x + w_c signed bits
    if pm == "Binary point scaling":
        pt = _fixdt_param(p["prodOutputDataTypeStr"], where + ".prodOutputDataTypeStr")
        pw_ideal = pt[1]
    elif pm == "Same as input":
        pt, pw_ideal = xs, xs[1]
    elif pm == "Inherit via internal rule":
        if pw > 32 and not asic:
            raise G.GraphError("PORT_TYPE_INVALID", where, "full-precision product of %d bits exceeds the 32-bit host "
                               "word (Simulink dspshared:block:outProdWdLenUnsupHdwr)" % pw)
        # on ASIC/FPGA the product word is exact (w_x + w_c, and
        # Simulink accepts it above 32 bits: recordings, 11 of 11); on the host the native container (recorded clean)
        pt, pw_ideal = (1, pw if asic else _native(pw), xt[2] + ct[2]), pw
    else:
        raise G.GraphError("UNSUPPORTED", where + ".prodOutputMode", "%r" % pm)
    nphase = (len(h) + R - 1) // R
    am = p["accumMode"]
    if am == "Binary point scaling":
        at = _fixdt_param(p["accumDataTypeStr"], where + ".accumDataTypeStr")
    elif am == "Same as input":
        at = xs
    elif am == "Same as product output":
        at = pt
    elif am == "Inherit via internal rule":
        # recordings (b06 recordings, the re-check of recordings): ASIC/FPGA
        # the exact word, product + ceil(log2(taps per phase)); host one tap per phase the exact product word, more
        # taps the native container of product + guard bits, at most 32 (recordings 4032 / 4035 / 4075
        # / 4109: 11..12 bits -> sfix16; recordings: 5..8 bits -> sfix8, sfix7 x 4 taps -> sfix16;
        # above 32 the engine took 64 -- silent wrong values)
        guard = math.ceil(math.log2(nphase)) if nphase > 1 else 0
        if asic:
            at = (1, pw_ideal + guard, pt[2])
        elif nphase == 1:
            at = (1, pw_ideal, pt[2])
        else:
            at = (1, min(_native(pw_ideal + guard), 32), pt[2])
    else:
        raise G.GraphError("UNSUPPORTED", where + ".accumMode", "%r" % am)
    om = p["outputMode"]
    if om == "Binary point scaling":
        ot = _fixdt_param(p["outputDataTypeStr"], where + ".outputDataTypeStr")
    elif om == "Same as input":
        ot = xs
    elif om == "Same as product output":
        ot = pt
    elif om == "Same as accumulator":
        ot = at
    else:
        raise G.GraphError("UNSUPPORTED", where + ".outputMode", "%r" % om)
    # two recorded wide spans (both native): -C / E / E2 recordings (ASIC, inherited product / accumulator,
    # 65 / 66 bits, output same as the accumulator or the product, Floor) and wide FIR grids (_wide_fir_why,
    # up to 128 bits); a design inside either is answered, else refused with reason
    wide_ok = (asic and pm == "Inherit via internal rule" and am == "Inherit via internal rule"
               and om in ("Same as accumulator", "Same as product output")
               and p.get("roundingMode") == "Floor" and ct[1] <= 64)
    limit = (66 if "D" in p else 65) if wide_ok else 64
    if any(t[1] > 64 for t in (ct, pt, at, ot)) and not all(t[1] <= limit for t in (ct, pt, at, ot)):
        why = _wide_fir_why(p, xt, ct, (pt, at, ot), len(h), R, dec, asic)
        if why:
            raise G.GraphError("UNSUPPORTED", where, "internal word length above 64 bits: %s" % why)
    return ct, pt, at, ot


# recordings ( wide FIR grids, R2026b on ASIC/FPGA: 460 FIR Decimation and 268 FIR Interpolation
# designs with a coefficient, product, accumulator or output word above 64 bits; every design inside the span below
# gave Simulink's output type and stored integers, every design needing more than 128 bits was rejected by Simulink).
# Decimation in direct form; ASIC/FPGA only; the host keeps the 64-bit limit (not recorded above it).
WIDE_FIR_DEC = {"R": (2, 4), "L": (2, 3), "taps": (5, 12), "in_signed": (32, 64), "in_unsigned": (40, 63), "coef_wl": (32, 64),
                "out_wl": (40, 96), "out_fl": (20, 60)}
WIDE_FIR_RND = {("Floor", "off"), ("Floor", "on"), ("Nearest", "off"), ("Zero", "off"), ("Convergent", "on")}


def _wide_fir_why(p, xt, ct, rest, ntaps, R, dec, asic):
    """None when a multirate FIR whose internal words exceed 64 bits lies inside the recorded wide span, else the
    first field outside it, as text."""
    W = WIDE_FIR_DEC
    if not asic:
        return "recorded on ASIC/FPGA only (the host's limit is 64 bits)"
    if dec and p.get("filtStruct", "Direct form") != "Direct form":
        return "structure %r (recorded: Direct form)" % p.get("filtStruct")
    if any(t[1] > 128 for t in (ct,) + tuple(rest)):
        return "a word above 128 bits (Simulink rejects it)"
    if not W["R" if dec else "L"][0] <= R <= W["R" if dec else "L"][1]:
        return "%s factor %d (recorded: %d .. %d)" % (("decimation" if dec else "interpolation", R) +
                                                      W["R" if dec else "L"])
    if not W["taps"][0] <= ntaps <= W["taps"][1]:
        return "%d coefficients (recorded: %d .. %d)" % ((ntaps,) + W["taps"])
    lo, hi = W["in_signed"] if xt[0] else W["in_unsigned"]
    if not (lo <= xt[1] <= hi and 0 <= xt[2] <= (xt[1] - 2 if xt[0] else xt[1] // 2)):
        return "input type %s (recorded: %s %d .. %d bits, fraction 0 .. %s)" % (
            G._tstr(xt), "signed" if xt[0] else "unsigned", lo, hi, "wl-2" if xt[0] else "wl/2")
    if p["firstCoeffMode"] == "Binary point scaling" and not (
            W["coef_wl"][0] <= ct[1] <= W["coef_wl"][1] and ct[0] == 1 and ct[2] == ct[1] - 2):
        return "coefficient type %s (recorded: signed 32 .. 64 bits with fraction wl-2, or 'Same word length as " \
               "input')" % G._tstr(ct)
    for k in ("prodOutputMode", "accumMode"):
        if p[k] != "Inherit via internal rule":
            return "%s %r (recorded: the internal rule)" % (k, p[k])
    if p["outputMode"] == "Binary point scaling":
        ot = rest[2]
        if not (ot[0] == 1 and W["out_wl"][0] <= ot[1] <= W["out_wl"][1] and W["out_fl"][0] <= ot[2] <= W["out_fl"][1]):
            return "output type %s (recorded: signed %d .. %d bits, fraction %d .. %d, or 'Same as accumulator')" % (
                (G._tstr(ot),) + W["out_wl"] + W["out_fl"])
    elif p["outputMode"] != "Same as accumulator":
        return "outputMode %r (recorded: 'Same as accumulator', 'Binary point scaling')" % p["outputMode"]
    if (p["roundingMode"], p["overflowMode"]) not in WIDE_FIR_RND:
        return "rounding %s with saturation %s (recorded: %s)" % (
            p["roundingMode"], p["overflowMode"], ", ".join("%s/%s" % x for x in sorted(WIDE_FIR_RND)))
    if str(p.get("outputBufInitCond", "0")).strip() not in ("0", "0.0"):
        return "outputBufInitCond %r (recorded: 0)" % p.get("outputBufInitCond")
    return None


def _best_fl(h, w):
    m = max(abs(x) for x in h) if h else 0
    if m == 0:
        return w - 1
    f = w - 2 - exact_log2.floor(m)
    hi = (1 << (w - 1)) - 1
    while round(m * 2 ** f) > hi:
        f -= 1
    while round(m * 2 ** (f + 1)) <= hi:
        f += 1
    return f


def _fir_setup(d, n):
    p = d.params[n]
    where = "design.blocks." + n
    xt = d.otype[d.src[n][0]]
    ct, pt, at, ot = fir_types(p, xt, where, G.fc._asic(d.hw))
    h = _coefs(p, where)
    # recordingsb (b02 ri085 / ri089): a coefficient
    # outside the coefficient type, or outputBufInitCond outside the output type, stops Simulink (fxpParameterOverflow,
    # default diagnostics); the engine had saturated them. Same line as every other parameter (fxgraph_lib)
    pom, notes = getattr(d, "pom", "error"), getattr(d, "param_notes", None)
    for j, c in enumerate(h):   # (element j of a vector h as h[j], as every other list parameter)
        G._param_overflow(c, ct, where + ".h", "%s %s: a coefficient" % (d.btype[n], n), mode=pom, notes=notes,
                          note_where=G._elem_where(where + ".h", j, len(h)))
    try:
        ic_ = float(str(p.get("outputBufInitCond", "0")).strip())
    except ValueError:
        ic_ = None
    if ic_ is not None and isinstance(ot, tuple):
        # Decimation: the value itself. Interpolation: Simulink checks outputBufInitCond / L against the output type on
        # the same line (20 / 20 beyond the line and recordings
        # stop with fxpParameterOverflow, 104 inside run); the recorded three designs were inside that line (IC / L in the
        # type although IC itself was not) -- an earlier version omitted the Interpolation check altogether
        L_ = 1
        if d.btype[n] == "FIRInterpolation":
            try:
                L_ = int(str(p.get("L", "1")).strip())
            except ValueError:
                L_ = 1
        G._param_overflow(ic_ / L_, ot, where + ".outputBufInitCond", "%s %s: outputBufInitCond%s" % (
            d.btype[n], n, " / L (%d)" % L_ if L_ != 1 else ""), mode=pom, notes=notes)
    cq = [G._quant_param(c, *ct) for c in h]
    fm = {"rm": FIR_RM[p["roundingMode"]], "om": "Saturate" if p["overflowMode"] == "on" else "Wrap"}
    dec = d.btype[n] == "FIRDecimation"
    R = _factor(p, dec, where)
    return {"cq": cq, "ct": ct, "pt": pt, "at": at, "ot": ot, "xt": xt, "fm": fm, "dec": dec, "R": R, "hist": []}


def _fx_cast(v, f_from, t, fm):
    return G.fc._cast_int(v, f_from, t, fm) if hasattr(G.fc, "_cast_int") else _cast(v, f_from, t, fm)


def _cast(v, f_from, t, fm):
    s, w, f = t
    sh = f_from - f
    if sh <= 0:
        q = v << (-sh)
    else:
        q = v >> sh
        r = v - (q << sh)
        if r:
            half = 1 << (sh - 1)
            rm = fm["rm"]
            if rm == "Ceiling":
                q += 1
            elif rm == "Zero":
                q += 1 if v < 0 else 0
            elif rm == "Nearest":
                q += 1 if r >= half else 0
            elif rm in ("Round", "Convergent"):
                if r > half:
                    q += 1
                elif r == half:
                    q += (1 if v > 0 else 0) if rm == "Round" else (q & 1)
    return _ovf(q, t, fm["om"] == "Saturate")


def _ovf(v, t, sat):
    s, w, _ = t
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    if lo <= v <= hi:
        return v
    if sat:
        return lo if v < lo else hi
    m = v & ((1 << w) - 1)
    return m - (1 << w) if s and m >> (w - 1) else m


def _fir_output(st, m):
    """Output sample m (decimation: at input index m*R; interpolation: fast index m)."""
    cq, xt, pt, at, ot, fm, R = st["cq"], st["xt"], st["pt"], st["at"], st["ot"], st["fm"], st["R"]
    X = st["hist"]
    n = len(cq)
    if st["dec"]:
        taps = [(j, m * R - j) for p in range(R - 1, -1, -1) for j in range(p, n, R)]
    else:
        ph, base = m % R, m // R
        taps = [(j, base - (j - ph) // R) for j in range(ph, n, R)]
    acc = None
    sat = fm["om"] == "Saturate"
    for j, i in taps:
        xv = X[i] if 0 <= i < len(X) else 0
        a = _cast(_cast(cq[j] * xv, xt[2] + st["ct"][2], pt, fm), pt[2], at, fm)
        acc = a if acc is None else _ovf(acc + a, at, sat)
    return _cast(acc if acc is not None else 0, at[2], ot, fm)


# ---------------------------------------------------------------- CIC Decimation / Interpolation (dspmlti4)
# Rules fitted to recordings: Hogenauer structure with registered integrators (each integrator outputs
# its state before adding), wrap-around arithmetic, Floor when a section drops LSBs.
#   decimation: N integrators at the input rate, sample every R-th input (offset 0), N combs (delay M) at the output
#     rate; full precision B = w_in + ceil(N log2(RM)) in every section, fraction length of the input.
#   interpolation: N combs at the input rate, zero-stuffing (sample on phase 0), N integrators at the output rate;
#     full-precision section j: w_in + ceil(log2 G_j), G_j = 2^j (combs), 2^(2N-j) (RM)^(j-N) / R (integrators).
#   'Specify word lengths': section j keeps its full-precision integer bits (fl_j = w_j - (B_j - f_in)), likewise the
#     output; 'Binary point scaling': explicit (w, f) per section and output; 'Minimum section word lengths':
#     decimation prunes LSBs by Hogenauer's rule for the given output word length, interpolation keeps full
#     precision sections. Signed input only (Simulink rejects unsigned); zero-latency CIC is refused (removed in R2026b).


def _ivec(text, where):
    try:
        got = [float(v) for v in str(text).strip().strip("[]").replace(",", " ").split()]
        if any(v != int(v) for v in got):   # (24.9 was read as 24)
            raise ValueError
        return [int(v) for v in got]
    except ValueError:
        raise G.GraphError("BAD_PARAM", where, "integer vector required")


def _hogenauer_dec(win, R, M, N, bout):
    from math import comb
    B = win + math.ceil(N * math.log2(R * M))
    f2 = []
    for j in range(1, 2 * N + 1):
        if j <= N:
            poly = [1]
            for _ in range(N - j + 1):
                q = [0] * (len(poly) + R * M - 1)
                for a, v in enumerate(poly):
                    for k in range(R * M):
                        q[a + k] += v
                poly = q
            for _ in range(j - 1):
                q = [0] * (len(poly) + R * M)
                for a, v in enumerate(poly):
                    q[a] += v
                    q[a + R * M] -= v
                poly = q
            f2.append(sum(v * v for v in poly))
        else:
            n2 = 2 * N + 1 - j
            f2.append(comb(2 * n2, n2))
    sig2 = (2.0 ** (2 * (B - bout))) / 12.0
    return B, [B - max(0, math.floor(-0.5 * math.log2(f) + 0.5 * math.log2(sig2) + 0.5 * math.log2(6.0 / N)))
               for f in f2]


def cic_types(p, xt, dec, where):
    """(sections [(w, f)] * 2N, output type); every word 2..128 bits."""
    secs, ot = _cic_types(p, xt, dec, where)
    _cic_words_ok(secs, ot, where)
    return secs, ot


def _cic_types(p, xt, dec, where):
    if xt == G.BOOL or not xt[0]:
        raise G.GraphError("PORT_TYPE_INVALID", where, "CIC needs a signed input (Simulink "
                           "dspshared:block:inDataTypeNotSupported2)")
    if "ero" in str(p.get("ftype", "")).lower() and "latency" in str(p.get("ftype", "")).lower():
        raise G.GraphError("UNSUPPORTED", where + ".ftype", "zero-latency CIC is not available in R2026b "
                           "(dsp:block:zeroLatCICNotSupport)")
    if dec and str(p.get("RateOptions", "Allow multirate processing")) != "Allow multirate processing":
        # recordings (recordings as given, without the setting) and the library default
        # (Enforce single-rate processing): Simulink rejects a scalar sample-based input
        # (dsp:block:inputNotMultDecFac); only multirate processing is modelled
        raise G.GraphError("UNSUPPORTED", where + ".RateOptions", "CIC Decimation with RateOptions=%r is not "
                           "supported (only 'Allow multirate processing'; Simulink rejects a scalar sample-based "
                           "input with single-rate processing)" % p["RateOptions"])
    R, M, N = (_int_param(p, k, where) for k in ("R", "M", "N"))
    if R < 2:
        # Simulink rejects R = 1 (its resample factor has to be an integer of at least 2)
        raise G.GraphError("BAD_PARAM", where + ".R", "CIC resample factor R = %d: Simulink requires an integer "
                           "greater than 1" % R)
    win, fin = xt[1], xt[2]
    if dec:
        full = [win + math.ceil(N * math.log2(R * M))] * (2 * N)
    else:
        full = []
        for j in range(1, 2 * N + 1):
            g = Fraction(2 ** j) if j <= N else Fraction(2 ** (2 * N - j) * (R * M) ** (j - N), R)
            full.append(win + (exact_log2.ceil(g) if g > 1 else 0))
    mode = p["filterInternals"]
    if mode == "Full precision":
        return [(w, fin) for w in full], (1, full[-1], fin)
    ow = _int_param(p, "outputWordLength", where, lo=2)
    if mode == "Minimum section word lengths":
        if dec:
            B, wls = _hogenauer_dec(win, R, M, N, ow)
            return [(w, w - (B - fin)) for w in wls], (1, ow, ow - (B - fin))
        return [(w, fin) for w in full], (1, ow, ow - (full[-1] - fin))
    bps = _ivec(p["BPS"], where + ".BPS")
    if len(bps) != 2 * N:
        raise G.GraphError("BAD_PARAM", where + ".BPS", "%d section word lengths required" % (2 * N))
    if mode == "Specify word lengths":
        if not dec and any(w < fw for w, fw in zip(bps, full)):
            # interpolation with a section narrower than its full-precision word: recordings (targeted
            # recording) 18 of 21 such graphs match, 3 do not and no rule
            # explains which -- refused. Every section at least full precision:
            # 5 of 5 match.
            raise G.GraphError("UNSUPPORTED", where + ".BPS",
                               "CIC interpolation with 'Specify word lengths' and a section narrower than full "
                               "precision: how Simulink drops the bits is not established (recorded counterexamples); use "
                               "full-precision sections")
        return [(w, w - (fw - fin)) for w, fw in zip(bps, full)], (1, ow, ow - (full[-1] - fin))
    if mode == "Binary point scaling":
        fls = _ivec(p["FLPS"], where + ".FLPS")
        if len(fls) != 2 * N:
            raise G.GraphError("BAD_PARAM", where + ".FLPS", "%d section fraction lengths required" % (2 * N))
        return list(zip(bps, fls)), (1, ow, int(p["outputFracLength"]))
    raise G.GraphError("UNSUPPORTED", where + ".filterInternals", "%r" % mode)


def _cic_words_ok(secs, ot, where):
    """recordings: Simulink takes section and output word lengths of 2..128 bits; a design
    that needs more (R 4096, N 6 on a 53-bit input: 131 bits) is rejected at data-type propagation."""
    for w in [x[0] for x in secs] + [ot[1]]:
        if not 2 <= w <= 128:
            raise G.GraphError("BAD_PARAM", where, "CIC word length %d: Simulink takes 2..128 bits (it rejects the "
                               "model at data-type propagation)" % w)


def _cic_setup(d, n):
    p = d.params[n]
    dec = d.btype[n] == "CICDecimation"
    xt = d.otype[d.src[n][0]]
    secs, ot = cic_types(p, xt, dec, "design.blocks." + n)
    R, M, N = int(p["R"]), int(p["M"]), int(p["N"])
    return {"dec": dec, "R": R, "M": M, "N": N, "secs": secs, "ot": ot, "xt": xt, "I": [0] * N,
            "hist": [[0] * M for _ in range(N)], "cv": 0, "cf": xt[2], "i": 0}


def _to(v, f_from, w, f):
    return _cast(v, f_from, (1, w, f), {"rm": "Floor", "om": "Wrap"})


def _cic_integrators(st, v, f, secs):
    for k in range(st["N"]):
        w, fl = secs[k]
        v = _to(v, f, w, fl)
        f = fl
        old = st["I"][k]
        st["I"][k] = _ovf(old + v, (1, w, 0), False)
        v = old
    return v, f


def _cic_combs(st, v, f, secs):
    for k in range(st["N"]):
        w, fl = secs[k]
        v = _to(v, f, w, fl)
        f = fl
        h = st["hist"][k]
        c = _ovf(v - h[0], (1, w, 0), False)
        st["hist"][k] = h[1:] + [v]
        v = c
    return v, f


MAX_BASE_STEPS = 2000000


_OFFSET_DOMAIN = None


def _offset_domain():
    """engine/offset_domain.json (the regression check): the recorded [relation, block type, P, o] of explicit
    sample times on non-Inport blocks (SingleTasking)."""
    global _OFFSET_DOMAIN
    if _OFFSET_DOMAIN is None:
        import json as _json
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "offset_domain.json")
        _OFFSET_DOMAIN = {tuple(t) for t in _json.load(open(p, encoding="utf-8"))} if os.path.exists(p) else set()
    return _OFFSET_DOMAIN


def _explicit_rate(d, n, bt, pe, oe, new, new_off, where):
    """An explicit SampleTime (pe, oe) on block n against the inherited (new, new_off), SingleTasking: the written
    sample time when it is one of the recorded relations (engine/offset_domain.json), else None."""
    if (pe, oe) != (new, new_off) and any(ch in str(n) for ch in G.RESERVED_CHARS):
        # (UnitDelayEnabledSynchronous at 2 behind inputs at 1: the parts of the lowering took an update between the block's own hits, native
        # does not)
        # recorded lowerings (enabled / resettable Unit Delays, ...) hand the user block's SampleTime to hidden plain
        # blocks; the offset relations were recorded on the plain blocks themselves only (an
        # UnitDelayEnabledSynchronous with SampleTime [2 1] answered wrongly) -- refused
        return False
    if (pe, oe) == (new, new_off):
        rel = "same" if oe else None
    elif new is not None and pe == new and new_off and oe == 0:
        rel = "to0"   # same period, the source on an offset grid: the block reads its last hit
    elif new and new_off == 0 and pe > new and (pe / new).denominator == 1:
        rel = "base"  # a base-rate source sampled by a slower block at o + kP (recordings direct, recordings Outport, ST)
    else:
        rel = None
    if rel is not None:
        unit = new if rel == "base" else Fraction(1)
        if (rel, bt, str(pe / unit), str(oe / unit)) in _offset_domain():
            return (pe, oe)
    # native recordings a recording (15 SingleTasking designs: Gain, Sum, Unit Delay and Outport with periods 2 / 3 / 4 and
    # offsets against Inport periods 1 / 2 / [2 1] / [4 1]): a block fed only by root Inports that writes its own
    # [P o] runs at it and reads each input's latest value at or before its hit
    srcs_ = [s_ for s_ in d.src[n] if s_ is not None]
    if (_sim_mode(d) == "SingleTasking" and srcs_ and all(d.btype.get(s_) == "Inport" for s_ in srcs_)
            and bt in ("Gain", "Sum", "UnitDelay", "Outport") and pe is not None and pe > 0 and 0 <= oe < pe
            and new and ((pe / new).denominator == 1 or (pe / new).numerator == 1 or Fraction(1, 8) <= pe / new <= 8
                         or (bt in ("UnitDelay", "Gain") and 8 < pe / new <= 16 + Fraction(1, 2 ** 20)))):
        # (a reviewer, native a recording: a Unit Delay / Gain fed straight by a root Inport at a decimal
        #  multiple 10 / 16 of its period whose binary64 ratio is not whole; the decimal step is scheduled by
        #  _decimal_offset_clocks, which refuses anything its recorded range does not cover)
        # (a recording ratios lie within 1/2 .. 4; a recording, 24 SingleTasking runs: integer or reciprocal ratios 16 and
        # 1/16 against Inport periods 1/48000 and 0.1, offsets 0 and P/2, Gain / Unit Delay / Outport, all equal)
        return (pe, oe)
    return None if rel is None else False


_AUTO_DOMAIN = None


def _auto_rt_pair_recorded(d, per, src, n):
    """Native R2026b recordings (Auto = MultiTasking): Inport period P -> Rate Transition to 2P -> Rate Transition back
    to P, both blocks with the same (Integrity, Deterministic) = on/on (initial condition 0 or 5), on/off or off/off;
    every word equals the engine's per-block rules (the Auto Integrity-off rule for the second block)."""
    srcs = [s_ for s_ in d.src[src] if s_ is not None]
    if len(srcs) != 1 or per.get(srcs[0]) is None or per.get(src) is None or per.get(n) is None:
        return False
    p0, p1, p2 = per[srcs[0]], per[src], per[n]
    if not (p1 == 2 * p0 and p2 == p0):
        return False
    if any(d.mr_offsets.get(b, Fraction(0)) != 0 for b in (srcs[0], src, n)):
        return False
    a_, b_ = d.params[src], d.params[n]
    pair = (a_.get("Integrity"), a_.get("Deterministic"))
    return pair == (b_.get("Integrity"), b_.get("Deterministic")) and pair in (("on", "on"), ("on", "off"), ("off", "off"))


def _auto_domain():
    global _AUTO_DOMAIN
    if _AUTO_DOMAIN is None:
        import json as _json
        p_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "auto_domain.json")
        _AUTO_DOMAIN = _json.load(open(p_, encoding="utf-8")) if os.path.exists(p_) else {"blocks": [], "upsample": []}
    return _AUTO_DOMAIN


AUTO_RATE_CHANGERS = ("Downsample", "Upsample", "FIRDecimation", "FIRInterpolation", "CICDecimation",
                      "CICInterpolation", "RateTransition")


def _constant_fed_base(d, n, bt, p, mode):
    """A rate block fed only by constants (sample time inf): native recordings a recording (36 runs, Inport periods 0.5 / 3 /
    1/3) and a recording cs_inf (period 1): a Downsample / Upsample and a Rate Transition with a specified output period
    run from the model's base period (the root Inports' common period); a Rate Transition with 'Multiple of input port
    sample time' stays constant (one sample at t = 0), which is refused here. Returns the base period or None."""
    if bt == "RateTransition":
        opt = p.get("OutPortSampleTimeOpt")
        if opt == "Multiple of input port sample time":
            return None   # native keeps it constant (one sample at t = 0); the engine streams constants -- refused
        if opt != "Specify" or str(p.get("OutPortSampleTime", "")).strip().startswith("["):
            return None
    elif bt not in ("Downsample", "Upsample"):
        return None
    clocks = set()
    for m in d.names:
        if d.btype.get(m) == "Inport":
            pe, oe = _sample_time(d.params[m], "design.blocks." + m, with_offset=True)
            if pe is None or oe:
                return None
            clocks.add(pe)
    if len(clocks) != 1:
        return None
    if any(d.btype.get(m) not in ("Inport", "Constant", "Outport", bt) for m in d.names):
        return None   # recordings: the constant's rate block and the Inport each feed an Outport, nothing else
    return clocks.pop()


# set by engine/fxexport: the base-step rule below is answered for simulation only; saving / exporting such a model
# has no native checker recordings yet (CLOCKS contract R3) and is refused
EXPORTING = False


# the base-step rule (CLOCKS Q13a / Q5f) answers only the exact forms a native recording records: the form of a design is
# its block kinds with their clock / Rate Transition / counter / Unit Delay settings, the wiring, the input types,
# SolverMode, FixedStep and StopTime (input values excluded). engine/base_step_forms.json lists the forms of the
# recorded designs (CLOCKR, a recording-3, a recording) answered equal to native; one
# recording licenses one form
_FORM_KEYS = {
    "Inport": (("SampleTime", "-1"),),
    "Outport": (("SampleTime", "-1"),),
    "RateTransition": (("OutPortSampleTimeOpt", "Specify"), ("OutPortSampleTime", "-1"), ("Integrity", "on"),
                       ("Deterministic", "on"), ("InitialCondition", "0")),
    "UnitDelay": (("InitialCondition", "0"), ("SampleTime", "-1")),
    "CounterFreeRunning": (("tsamp", "-1"), ("NumBits", "16")),
    "CounterLimited": (("tsamp", "-1"), ("uplimit", "7")),
}


def base_step_form(d, hw, stop, types):
    """the canonical form text of a design answered by the base-step rule (see _FORM_KEYS)"""
    import json as _json
    def desc(n):
        bt_ = d.btype.get(n)
        keys = _FORM_KEYS.get(bt_)
        if keys is None:
            return [bt_, "?"]
        p_ = d.params[n]
        vals = [str(p_.get(k, dv) if p_.get(k) not in (None, "") else dv).strip() for k, dv in keys]
        if bt_ == "Inport":
            vals.append(repr((types or {}).get(n)))
        return [bt_] + vals
    dsts = collections.defaultdict(list)
    for n in d.names:
        for k, s_ in enumerate(d.src[n]):
            if s_ is not None:
                dsts[s_].append((desc(n), k))
    nodes = sorted(_json.dumps([desc(n), [desc(s_) if s_ is not None else None for s_ in d.src[n]],
                                sorted(_json.dumps(x) for x in dsts[n])]) for n in d.names)
    hw = hw or {}
    return _json.dumps([nodes, str(hw.get("SolverMode", "SingleTasking")).strip(),
                        str(hw.get("FixedStep", "auto")).strip(), str(Fraction(stop))])


_BASE_FORMS = None


def check_base_step_form(d, hw, stop, types):
    """refuse a base-step answer whose exact form no recording records (before any output)"""
    global _BASE_FORMS
    import hashlib, json as _json
    form = base_step_form(d, hw, stop, types)
    key = hashlib.sha256(form.encode()).hexdigest()
    if _BASE_FORMS is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "base_step_forms.json"), encoding="utf-8") as fh:
            _BASE_FORMS = set(_json.load(fh)["forms"])
    if key not in _BASE_FORMS:
        raise G.GraphError("UNSUPPORTED_RATE", "design", "an inherited Rate Transition at the model base step in a "
                           "design whose exact form (blocks, settings, wiring, input types, SolverMode, FixedStep, "
                           "StopTime) is not recorded; answered only for the recorded forms "
                           "-- give OutPortSampleTime")


def _declared_base(d):
    """The model base step when every clock in the design is declared (CLOCKS contract Q13a / Q5f): root Inports
    with an explicit zero-offset period, counters with an explicit tsamp, blocks with an explicit SampleTime, Rate
    Transitions with a specified period; no Downsample / Upsample / FIR / CIC / Constant / Zero-Order Hold rate source.
    Returns (base, declared periods, None) or (None, None, the design's condition that keeps it out)."""
    uk = getattr(d, "user_keys", {})
    clocks = []
    for m in d.names:
        bt_, p_ = d.btype.get(m), d.params[m]
        if bt_ in ("Downsample", "Upsample", "FIRDecimation", "FIRInterpolation", "CICDecimation",
                   "CICInterpolation", "Constant", "ZeroOrderHold"):
            return None, None, "block %s is a %s" % (m, bt_)
        if bt_ == "Inport":
            pe, oe = _sample_time(p_, "design.blocks." + m, with_offset=True)
            if pe is None or oe:
                return None, None, "root Inport %s has %s" % (m, "an offset" if oe else "no explicit period")
            clocks.append(pe)
            continue
        if bt_ in ("CounterLimited", "CounterFreeRunning"):
            if "tsamp" not in uk.get(m, set()) or "SampleTime" in uk.get(m, set()):
                return None, None, "counter %s has no explicit tsamp (unset or -1)" % m
            pe, oe = _sample_time({"SampleTime": str(p_["tsamp"])}, "design.blocks." + m, with_offset=True, key="tsamp")
            if pe is None or oe:
                return None, None, "counter %s has tsamp %s" % (m, str(p_["tsamp"]).strip())
            clocks.append(pe)
            continue
        if bt_ == "RateTransition":
            opt = p_.get("OutPortSampleTimeOpt")
            if opt == "Specify" and str(p_.get("OutPortSampleTime", "-1")).strip() != "-1":
                pe, oe = _sample_time({"SampleTime": p_["OutPortSampleTime"]}, "design.blocks." + m,
                                      with_offset=True, key=None)
                if pe is None or oe:
                    return None, None, "Rate Transition %s has an output offset" % m
                clocks.append(pe)
            elif opt not in ("Inherit", "Specify"):
                return None, None, "Rate Transition %s uses OutPortSampleTimeOpt %s" % (m, opt)
            continue
        if "SampleTime" in uk.get(m, set()) and str(p_.get("SampleTime", "-1")).strip() != "-1":
            pe, oe = _sample_time(p_, "design.blocks." + m, with_offset=True)
            if pe is None or oe:
                return None, None, "block %s has SampleTime %s" % (m, str(p_.get("SampleTime")).strip())
            clocks.append(pe)
    if not clocks:
        return None, None, "no clock in the model is declared"
    base = clocks[0]
    for x in clocks[1:]:
        base = _gcd(base, x)
    return base, clocks, None


def _sim_mode(d):
    """the tasking the simulation follows: SolverMode MultiTasking runs as Auto does (native: Auto is multitasking for
    a multirate model; recordings a recording - every MultiTasking design the Auto rules answer gives native's MultiTasking
    output times and words, 10 of 10)"""
    mode = str((getattr(d, "hw", None) or {}).get("SolverMode", "SingleTasking")).strip()
    return "Auto" if mode == "MultiTasking" else mode


RATE_BLOCKS = ("Downsample", "Upsample", "RateTransition", "FIRDecimation", "FIRInterpolation", "CICDecimation",
               "CICInterpolation")


def lowering_differs(d, per):
    """Why the single-rate lowering (engine/fxlower.py) does not have the timing of this SingleTasking design, or None."""
    # a rate block fed only by constants runs from the model's base period on the Python path; the C lowering does
    # not model that (a constant-fed Upsample came out held) -- kept on the Python path
    if any(d.btype.get(n) in ("Downsample", "Upsample", "RateTransition") and d.src[n]
           and all(s is not None and per.get(s) is None for s in d.src[n]) for n in d.names):
        return "a rate-changing block fed only by constants"

    # a block on its own explicit clock whose period or offset differs from a source's: the Python path holds the
    # slower block's last value for its faster readers; the C lowering recomputed it every step (silent wrong:
    # x@1 -> Gain@3 -> Sum(g, x), review F1, native-confirmed) -- such designs stay on the Python path
    def clock(n):
        return per.get(n), d.mr_offsets.get(n, 0)

    # (a) a block (not a rate-changing one) runs on a slower clock or another phase than one of its sources - it
    # samples that signal only at its own hits - and (b) somewhere a block on a faster clock (or another phase)
    # reads a slower source, so a held value matters between hits. The C lowering recomputed such blocks at every step (review F1:
    # x@1 -> Gain@3 -> Sum(g, x); also along chains: x@2 -> Gain@3 -> Gain@3 -> Sum(., x)). Designs with (a) and
    # (b) stay on the Python multirate path; a slow block read only on its own clock (Gain@2 -> Outport) and a
    # counter on its own period are exact on the C core.
    def samples_slower(n):
        p, o = clock(n)
        return p is not None and d.btype.get(n) not in RATE_BLOCKS and d.btype.get(n) != "Inport" and any(
            s is not None and per.get(s) is not None
            and (per[s] < p or (per[s] == p and d.mr_offsets.get(s, 0) != o)) for s in d.src[n])

    def reads_other_clock(n):
        # a reader on a faster clock (or another phase of the same period) than one of its sources: it sees that
        # source's held value between hits
        p, o = clock(n)
        return p is not None and d.btype.get(n) not in RATE_BLOCKS and any(
            s is not None and per.get(s) is not None
            and (per[s] > p or (per[s] == p and d.mr_offsets.get(s, 0) != o)) for s in d.src[n])
    if any(samples_slower(n) for n in d.names) and any(reads_other_clock(n) for n in d.names):
        return "a block on its own slower clock or phase, and a block that reads a slower signal"

    # the same behind a rate-changing block, which condition (b) leaves out: a Rate Transition, Upsample or
    # interpolator reads the slow block between its hits (x@1 -> Gain@3 -> Rate Transition to 1), and a rate-changing block
    # on a clock with an offset, its own or its source's, which the lowering does not carry
    slow = {n for n in d.names if samples_slower(n)}
    while True:
        more = {n for n in d.names if n not in slow and any(s in slow for s in d.src[n])}
        if not more:
            break
        slow |= more
    if any(d.btype.get(n) in RATE_BLOCKS and (n in slow or any(d.mr_offsets.get(s, 0) for s in (n, *d.src[n]) if s is not None))
           for n in d.names):
        return "a rate-changing block behind a block on its own slower clock, or on a clock with an offset"
    return None


def rates(d):
    """{block: period (Fraction) or None for constant-only signals}."""
    mode = _sim_mode(d)
    if mode not in ("SingleTasking", "Auto"):
        # recordings (80 designs, both modes): the engine simulates Simulink's SingleTasking mode;
        # under Auto / MultiTasking (Auto is multitasking for a multirate model) Simulink delays an Upsample's output
        # by one slow period (25 of 28 designs differ) and rejects loops with two different explicit periods
        # (IllegalIPortRateTrans); MultiTasking is not simulated -- refused rather than answered in the wrong mode
        # SingleTasking and Auto are
        # recorded (Auto below: an Upsample's one-slow-period delay, direct connections between rates rejected);
        # MultiTasking is not recorded
        raise G.GraphError("UNSUPPORTED", "hw.SolverMode", "SolverMode %r in a multirate design is not recorded "
                           "(SingleTasking and Auto are)" % mode)
    # parameter checks shared by simulation and lowering (fxopt, fxcodegen): an offset outside
    # 0 .. factor-1 must be refused on both paths
    for n in d.names:
        # an infinite sample time on anything but a Constant is refused in multirate designs too
        # (Simulink rejects it at set_param, InvTsParamSetting_Constant; the single-rate check had it, this path not)
        if str(d.params[n].get("SampleTime", "-1")).strip() in ("inf", "Inf") and d.btype[n] != "Constant":
            raise G.GraphError("BAD_PARAM", "design.blocks.%s.SampleTime" % n, "infinite sample time on %s: Simulink "
                               "accepts inf on constant blocks only (InvTsParamSetting_Constant)" % d.btype[n])
    for n in d.names:
        bt, p = d.btype[n], d.params[n]
        if bt in ("Downsample", "Upsample"):
            key = "DownsamplingFactor" if bt == "Downsample" else "UpsamplingFactor"
            K = _int_param(p, key, "design.blocks." + n)
            if K < 1:
                raise G.GraphError("BAD_PARAM", "design.blocks.%s.%s" % (n, key), "factor must be >= 1")
            o = _int_param(p, "SampleOffset", "design.blocks." + n, lo=0)
            if not 0 <= o < K:
                raise G.GraphError("BAD_PARAM", "design.blocks.%s.SampleOffset" % n, "0 .. factor-1")
    uk_ = getattr(d, "user_keys", {})
    for n in d.names:
        if d.btype[n] in ("Downsample", "Upsample"):
            for s_ in d.src[n]:
                if (s_ is not None and d.btype.get(s_) == "Inport" and "SampleTime" in uk_.get(s_, set())
                        and str(d.params[s_].get("SampleTime", "")).strip() == "-1"):
                    # native recordings a recording inh_inport ii_ds2_* / ii_us2_* (10 runs, FixedStep auto and 0.5,
                    # SingleTasking and Auto) and i_*_none (6 runs, all three modes): a root Inport with an
                    # inherited sample time straight into a Downsample / Upsample, in a design that declares no clock
                    # anywhere, is rejected (dspshared:block:sampleTimeNotDiscrete). Review finding 3: with
                    # any declared clock elsewhere (an Outport / Gain / Unit Delay at 0.1 s, a second root at 0.1 s)
                    # native runs the design or stops for another reason (FixedStepNEFundStep) -- refused, no
                    # native error claimed
                    clocked_ = sorted(m for m in d.names if m != s_ and str(d.params[m].get("SampleTime", "-1")).strip()
                                      not in ("-1", "") and "SampleTime" in uk_.get(m, set()))
                    others_ = sorted(m for m in d.names if d.btype[m] not in ("Inport", "Outport", "Downsample",
                                                                              "Upsample"))
                    roots_ = [m for m in d.names if d.btype[m] == "Inport"]
                    if clocked_ or others_ or len(roots_) != 1:
                        raise G.GraphError("UNSUPPORTED_RATE", "design.blocks.%s.SampleTime" % s_,
                                           "%s %s is fed by root Inport %s with an inherited sample time (-1) in a "
                                           "design that also has %s; how Simulink resolves that clock is not "
                                           "recorded. Give the Inport an explicit SampleTime." % (
                                               d.btype[n], n, s_,
                                               "blocks with their own SampleTime (%s)" % ", ".join(clocked_)
                                               if clocked_ else "other blocks (%s)" % ", ".join(others_)
                                               if others_ else "%d root Inports" % len(roots_)))
                    raise G.GraphError("BAD_PARAM", "design.blocks.%s.SampleTime" % s_,
                                       "%s %s is fed by root Inport %s with an inherited sample time (-1); Simulink "
                                       "rejects this (dspshared:block:sampleTimeNotDiscrete). Give the Inport an "
                                       "explicit SampleTime." % (d.btype[n], n, s_))
    dbase_ = []   # _declared_base(d), computed when an inherited Rate Transition first asks for it
    base_why = {}   # Rate Transition -> why the base-step rule does not answer it (refusal texts)
    # engine period -> native binary64 period / offset stamped by _decimal_offset_clocks (class G2)
    d.mr_native_clock = {}
    d.mr_native_offset = {}
    per, off = {}, {}
    inh_pass = set()   # Rate Transitions whose inherited output period was set to their input period
    for n in d.inports:
        if str(d.params[n].get("SampleTime", "-1")).strip() in ("inf", "Inf"):
            # an Inport with sample time inf was run at period 1; Simulink rejects it
            # (Simulink:SampleTime:InvTsParamSetting_Constant)
            raise G.GraphError("BAD_PARAM", "design.blocks.%s.SampleTime" % n, "an Inport cannot have sample time "
                               "inf (Simulink rejects it)")
        t, o = _sample_time(d.params[n], "design.blocks." + n, with_offset=True)
        per[n], off[n] = (t or Fraction(1)), o
    for n in d.names:
        if d.btype[n] == "Constant":
            st_ = str(d.params[n].get("SampleTime", "inf")).strip()
            if st_ not in ("inf", "Inf", "-1"):
                # Constant (SingleTasking): a Constant with its own [P o] outputs at
                # o + kP -- answered for the recorded (P, o) where nothing reads it but Outports
                t_, o_ = _sample_time(d.params[n], "design.blocks." + n, with_offset=True)
                users_ = [x for x in d.names if n in d.src[x]]
                sinks = {d.btype[x] for x in users_}
                # A periodic Constant is a clock source for sample-based decimation.
                # Each decimator consumes its own hits; direct monitors see the source grid.
                decimates = (mode == "SingleTasking" and o_ == 0 and "Downsample" in sinks
                             and sinks <= {"Downsample", "Outport"}
                             and all(d.params[x]["InputProcessing"] == "Elements as channels (sample based)"
                                     and d.params[x]["RateOptions"] == "Allow multirate processing"
                                     for x in users_ if d.btype[x] == "Downsample"))
                observed_monitor = (sinks <= {"Outport"}
                                    and ("const", "Constant", str(t_), str(o_)) in _offset_domain())
                if (decimates and decimator_source_period(st_) == t_) or observed_monitor:
                    per[n], off[n] = t_, o_
                    continue
                raise G.GraphError("UNSUPPORTED_RATE", "design.blocks.%s.SampleTime" % n,
                                   "Constant clock %r is outside the verified domain for its connected blocks "
                                   "in %s mode. Sample-based multirate Downsample consumers require a finite "
                                   "zero-phase clock in SingleTasking; only Outports may share the source."
                                   % (st_, mode))
            per[n] = None
    for _pass in range(2):
        for _ in range(len(d.names) + 2):
            changed = False
            for n in d.order:
                bt, p = d.btype[n], d.params[n]
                where = "design.blocks." + n
                if bt in ("Inport", "Constant"):
                    continue
                ins = [per.get(s, "?") for s in d.src[n]]
                known = [x for x in ins if x not in ("?", None)]
                offs = [off.get(s, Fraction(0)) for s in d.src[n] if per.get(s, "?") not in ("?", None)]
                o_in = offs[0] if offs else Fraction(0)
                if bt in ("Downsample", "Upsample", "FIRDecimation", "FIRInterpolation", "CICDecimation",
                          "CICInterpolation") and any(offs) and not (
                              bt == "Downsample" and str(p.get("RateOptions", "")).strip() == "Enforce single-rate processing"):
                    # Simulink dspshared:block:sampleTimeOffsetNotZero (multirate processing; a single-rate Downsample
                    # runs on an offset input natively and is answered: a recording ds_i21_*_sr, offsets 0..2, factors 3 / 4)
                    raise G.GraphError("UNSUPPORTED_RATE", where, "%s does not accept a sample-time offset" % bt)
                new_off = o_in
                if not known:
                    if all(x is None for x in ins) and ins:
                        if bt in ("Downsample", "Upsample", "FIRDecimation", "FIRInterpolation", "CICDecimation",
                                  "CICInterpolation", "RateTransition"):
                            # a rate-changing block fed only by constants has no period to
                            # change; its behaviour is not established -- refused on every path
                            base_ = _constant_fed_base(d, n, bt, p, mode)
                            if base_ is None:
                                raise G.GraphError("UNSUPPORTED_RATE", where, "%s fed by a constant (sample time inf) "
                                                   "is not supported" % bt)
                            known, offs, o_in = [base_], [Fraction(0)], Fraction(0)
                        else:
                            new = None
                    else:
                        continue
                if known:
                    pin = known[0]
                    for x in known[1:]:
                        pin = _gcd(pin, x)
                    if len(set(zip(known, offs))) > 1 and len(set(offs)) == 1 and offs[0]:
                        # inputs with the same non-zero offset
                        # and different periods ([2 1] + [4 1], [4 1] + [6 1]) run at [gcd period, offset] in Simulink
                        # -- the engine had put them on the base step with offset 0, so state behind them advanced
                        # twice as often
                        new_off = offs[0]
                        if not new_off < pin:
                            raise G.GraphError("UNSUPPORTED_RATE", where, "inputs with offset %s and periods whose "
                                               "gcd is %s: not recorded" % (new_off, pin))
                    elif len(set(zip(known, offs))) > 1:
                        # inputs on different grids: the block runs on their common base period, offset 0
                        for o in offs:
                            if o:
                                pin = _gcd(pin, o)
                        new_off = Fraction(0)
                    if bt == "Downsample":
                        K = _int_param(p, "DownsamplingFactor", where)
                        multi = p["RateOptions"] == "Allow multirate processing"
                        new = pin * K if multi else pin
                    elif bt == "CICDecimation":
                        new = pin * _int_param(p, "R", where)
                    elif bt == "CICInterpolation":
                        new = pin / _int_param(p, "R", where)
                    elif bt == "FIRDecimation":
                        new = pin * _int_param(p, "D", where)
                    elif bt == "FIRInterpolation":
                        new = pin / _int_param(p, "L", where)
                    elif bt == "Upsample":
                        L = _int_param(p, "UpsamplingFactor", where)
                        if p["RateOptions"] != "Allow multirate processing" and \
                                str(p.get("InputProcessing", "")).strip() != "Elements as channels (sample based)":
                            # recordings (findings/recordings = 2 / 3 / 4): sample based, Simulink gives the multirate
                            # result whatever RateOptions says; frame based single rate stays refused
                            raise G.GraphError("UNSUPPORTED_RATE", where + ".RateOptions",
                                               "Upsample frame based with single-rate processing is not supported")
                        new = pin / L
                    elif bt == "RateTransition":
                        if o_in and p["Deterministic"] == "on":
                            # Simulink:blocks:SampleTimeOffsetMustZero
                            raise G.GraphError("UNSUPPORTED_RATE", where, "deterministic Rate Transition from a signal "
                                               "with a sample-time offset")
                        new_off = Fraction(0)
                        def _at_base(dsts):
                            # CLOCKS contract Q13a / Q5f (CT01-CT12, CT26 / CT27, CT33, CT37, RB55-RB58, BC08 / BC10):
                            # an inherited Rate Transition output whose destinations inherit runs at the model's base
                            # step. Answered only when every clock in the design is declared (_declared_base), each
                            # declared period is a multiple or a divisor of the input period (CT35: 0.3 beside 0.4 is
                            # a native error), the input has no offset, the blocks are of the recorded kinds, this Rate
                            # Transition has the recorded settings and the destinations are inheriting Outports or
                            # inheriting Unit Delays fed by it alone that feed only inheriting Outports. Returns the
                            # base step, or None with base_why[n] = the design's condition that keeps it out
                            def no(why):
                                base_why[n] = why
                                return None
                            if not dbase_:
                                try:
                                    dbase_.append(_declared_base(d))
                                except G.GraphError as e_:
                                    dbase_.append((None, None, "a sample time in the model is not evaluated here (%s)"
                                                   % e_.where))
                            dbase = dbase_[0]
                            if dbase[0] is None:
                                return no(dbase[2])
                            if o_in:
                                return no("its input has a sample-time offset")
                            if not dsts:
                                return no("its output feeds no block")
                            # (an earlier step, stricter guard: the qualifying line's pass-through guards that
                            # the CLOCKS recordings do not cover either - root Inports on different clocks (
                            # every CLOCKS base-step witness has one root) and any declared clock that is not a
                            # plain zero-offset period (#4: offsets, unevaluated spellings, clock options,
                            # Upsample / interpolators); a faster plain period is what this rule answers)
                            if not _one_root_clock(d, per, off):
                                return no("its root Inports run on different clocks")
                            fc_ = _faster_clock(d, n, Fraction(0))
                            if fc_ is not None:
                                return no(fc_[1])
                            other_ = sorted(m for m in d.names if d.btype.get(m) not in (
                                "Inport", "Outport", "RateTransition", "UnitDelay", "CounterFreeRunning",
                                "CounterLimited"))
                            if other_:
                                return no("block %s is a %s" % (other_[0], d.btype.get(other_[0])))
                            for key_, want_ in (("Integrity", "on"), ("Deterministic", "on")):
                                if p.get(key_) != want_:
                                    return no("its %s is %s" % (key_, p.get(key_)))
                            if str(p.get("InitialCondition", "0")).strip() != "0":
                                return no("its InitialCondition is %s" % str(p.get("InitialCondition")).strip())
                            uk2 = getattr(d, "user_keys", {})
                            def inherits(m):
                                return ("SampleTime" not in uk2.get(m, set())
                                        or str(d.params[m].get("SampleTime", "-1")).strip() == "-1")
                            for m in dsts:
                                if d.btype[m] == "Outport" and inherits(m):
                                    continue
                                if d.btype[m] != "UnitDelay" or not inherits(m):
                                    return no("destination %s (%s) %s" % (m, d.btype[m], "writes its own SampleTime"
                                              if not inherits(m) else "is not an Outport or Unit Delay"))
                                if [s_ for s_ in d.src[m] if s_ is not None] != [n]:
                                    return no("destination %s has another input" % m)
                                bad_ = [x for x in d.names if m in d.src[x] and (d.btype[x] != "Outport"
                                                                              or not inherits(x))]
                                if bad_:
                                    return no("destination %s feeds %s (%s)" % (m, bad_[0], d.btype[bad_[0]]))
                            # recorded input-period / declared-period ratios: 4 (CT01, RB55), 2 (BC08), 1 (CT02,
                            # CT26, CT33), 1/2 (CT03, RB57); others (8: clk q13a_base review PB2) are not recorded
                            odd_ = [c for c in dbase[1] if pin / c not in (Fraction(1, 2), 1, 2, 4)]
                            if odd_:
                                return no("declared period %r is not 2 or 4 times, equal to or half of its input "
                                          "period %r in binary64" % (float(odd_[0]), float(pin)))
                            if EXPORTING:
                                # (the older rules - one explicit destination period, the pass-through - still
                                # answer what they answered; only the base-step answer itself is not exported)
                                return no("saving or exporting it at the base step %r is not recorded (simulation "
                                          "only)" % float(dbase[0]))
                            # (the batch / facade time grid refuses a written FixedStep other than this base step:
                            # fxsim/_mbuild.py grid_step, metrics rt_base_step)
                            d.rt_base_step = dbase[0]
                            return dbase[0]
                        def _from_dst():
                            # recordings (findings/recordings): OutPortSampleTime -1 (the library default) or the Inherit
                            # option -- Simulink takes the period of the block the output feeds (a Unit Delay /
                            # Gain with its own SampleTime; equal to an explicit Rate Transition of that period).
                            # One destination with an explicit period only; otherwise still refused
                            uk = getattr(d, "user_keys", {})
                            dsts = [m for m in d.names if n in d.src[m]]
                            ts_ = {_sample_time(d.params[m], "design.blocks." + m) for m in dsts
                                   if "SampleTime" in uk.get(m, set())}
                            ts_.discard(None)
                            lone_ = all({s_ for s_ in d.src[m] if s_ is not None} == {n} for m in dsts
                                        if "SampleTime" not in uk.get(m, set())
                                        or str(d.params[m].get("SampleTime", "-1")).strip() == "-1")
                            if dsts and len(ts_) == 1 and lone_:
                                # (a recording c3_nei_178 / c3_nei_204: an inheriting destination with another input -
                                # a Sum also fed by the 0.5 s root - sets the output period natively, or native rejects
                                # the model (InconsistentBlockBasedTs); only destinations fed by this block alone)
                                # native recordings a recording ri_inh *_two (a Gain [2] and an Outport): the one explicit
                                # destination period is the output period
                                return ts_.pop()
                            if not ts_:
                                b_ = _at_base(dsts)
                                if b_ is not None:
                                    return b_
                            fed_ = [s_ for s_ in d.src[n] if s_ is not None]
                            if (dsts and not ts_ and all(d.btype[m] in ("Gain", "Outport") for m in dsts) and not o_in
                                    and len(fed_) == 1 and d.btype.get(fed_[0]) == "Inport" and _one_root_clock(d, per, off)
                                    and _faster_clock(d, n, pin) is None):
                                # native recordings a recording ri_inh *_g: fed straight by a zero-phase root Inport,
                                # destinations that all inherit -- the output runs at the input's period (an offset
                                # input and a Rate Transition behind a Downsample run otherwise natively: refused)
                                return "pass"
                            # the text states only what is true of this design and keeps it out of the answered
                            # shapes above (a review; clk q5b review F1: a clause the refused design already
                            # met, "the destinations that write their own SampleTime all write one period", was
                            # vacuously true when none writes one)
                            if not dsts:
                                why_ = "its output feeds no block"
                            elif len(ts_) > 1:
                                why_ = "its destinations write different periods (%s)" % ", ".join(
                                    sorted("%s: %r" % (m, float(_sample_time(d.params[m], "design.blocks." + m)))
                                           for m in dsts if "SampleTime" in uk.get(m, set())
                                           and _sample_time(d.params[m], "design.blocks." + m) is not None))
                            elif ts_:
                                # (qualifying line, a review: c4_nei_223 has two destinations declaring 2 s; one
                                # written period answers only when every inheriting destination is fed by this block
                                # alone - a recording c3_nei_178 / c3_nei_204)
                                decl_ = sorted(m for m in dsts if "SampleTime" in uk.get(m, set()) and
                                               str(d.params[m].get("SampleTime", "-1")).strip() != "-1")
                                why_ = ("%s write%s the period %s s and an inheriting destination has another input"
                                        % ("destination " + decl_[0] if len(decl_) == 1 else
                                           "destinations " + ", ".join(decl_), "s" if len(decl_) == 1 else "",
                                           _num_text(next(iter(ts_)))))
                            else:
                                facts_ = ["no destination writes its own finite SampleTime"]
                                other_ = sorted(m for m in dsts if d.btype[m] not in ("Gain", "Outport"))
                                if other_:
                                    facts_.append("destination%s %s %s not a Gain or Outport" % (
                                        "s" if len(other_) > 1 else "", ", ".join(
                                            "%s (%s)" % (m, d.btype[m]) for m in other_),
                                        "are" if len(other_) > 1 else "is"))
                                if o_in:
                                    facts_.append("its input has a sample-time offset")
                                if (p["OutPortSampleTimeOpt"] == "Inherit" and mode != "SingleTasking" and not o_in
                                        and all(d.btype[m] == "Outport" for m in dsts)):
                                    facts_.append("SolverMode is %s" % mode)
                                if len(fed_) != 1 or d.btype.get(fed_[0]) != "Inport":
                                    facts_.append("it is fed by %s, not straight by one root Inport" % (
                                        ", ".join("%s (%s)" % (s_, d.btype.get(s_)) for s_ in fed_) or "nothing"))
                                # (qualifying line, a review and: the pass-through also needs one root
                                # clock and no other declared clock it was not recorded beside)
                                if not _one_root_clock(d, per, off):
                                    facts_.append("its root Inports run on different clocks")
                                fc_ = _faster_clock(d, n, pin)
                                if fc_ is not None:
                                    facts_.append(fc_[1])
                                why_ = "; ".join(facts_)
                            if n in base_why:
                                why_ += "; at the model base step: " + base_why[n]
                            raise G.GraphError("UNSUPPORTED_RATE", where, "Rate Transition with an inherited output "
                                               "period: %s; this shape is not recorded -- give OutPortSampleTime"
                                               % why_)
                        if p["OutPortSampleTimeOpt"] == "Multiple of input port sample time":
                            m_ = _multiple(p["OutPortSampleTimeMultiple"], where + ".OutPortSampleTimeMultiple")
                            if m_ <= 0:
                                # a multiple of 0 / -2 ended INTERNAL (modulo by zero); Simulink
                                # refuses a non-positive multiple
                                raise G.GraphError("BAD_PARAM", where + ".OutPortSampleTimeMultiple", "Rate Transition "
                                                   "OutPortSampleTimeMultiple %s: Simulink needs a positive multiple"
                                                   % p["OutPortSampleTimeMultiple"])
                            # Simulink forms the output period from two binary64 operands.
                            product = float(pin) * float(m_)
                            if not math.isfinite(product) or product == 0:
                                raise G.GraphError("UNSUPPORTED_RATE", where + ".OutPortSampleTimeMultiple",
                                                   "output period overflows or underflows in binary64")
                            new = Fraction(product)
                        elif p["OutPortSampleTimeOpt"] == "Specify":
                            new, phase = _sample_time({"SampleTime": p["OutPortSampleTime"]}, where + ".OutPortSampleTime",
                                                      with_offset=True, key=None)
                            if phase:
                                relation = (new / pin, phase / pin)
                                recorded_ = (mode == "SingleTasking" and not o_in and p["Integrity"] == "off"
                                             and p["Deterministic"] == "off" and relation in ((2,1), (3,1), (4,2)))
                                # native recordings a recording (22 designs): an output offset on a Rate Transition fed
                                # straight by a root Inport (any input period / offset) samples the input's latest
                                # value at or before each output hit, SingleTasking or Auto, unless Integrity and
                                # Deterministic are both on (native SampleTimeOffsetMustZero); also fed by a Downsample
                                # or another Rate Transition (a recording tc_ds2_rt41 / tc_rt2_rt41 / tc_rth_rt41)
                                fed_ = [s_ for s_ in d.src[n] if s_ is not None]
                                receipt_ = (mode in ("SingleTasking", "Auto") and len(fed_) == 1
                                            and d.btype.get(fed_[0]) in ("Inport", "Downsample", "RateTransition")
                                            and not (p["Integrity"] == "on" and p["Deterministic"] == "on"))
                                if not (recorded_ or receipt_):
                                    raise G.GraphError("UNSUPPORTED_RATE", where + ".OutPortSampleTime",
                                                       "This Rate Transition output offset and tasking configuration "
                                                       "is outside the recorded domain.")
                                if new < pin and (phase - o_in) % _gcd(new, pin) == 0 and (
                                        p["Integrity"] == "on" and p["Deterministic"] == "on"):
                                    # the common-hit reading is recorded for every
                                    # tasking with Integrity / Deterministic off/off, on/off and off/on (a recording
                                    # c3_c2_007 / 008, a recording); on/on is not -- refused before any output
                                    raise G.GraphError("UNSUPPORTED_RATE", where + ".OutPortSampleTime",
                                                       "A slow-to-fast Rate Transition output offset whose hits meet "
                                                       "its input's hits is not recorded with Integrity and "
                                                       "Deterministic both on; this configuration is not answered by "
                                                       "fxsim.")
                                new_off = phase
                            if new is None:
                                new = _from_dst()
                            if new == "pass":
                                new = pin
                                inh_pass.add(n)
                        elif p["OutPortSampleTimeOpt"] == "Inherit" and mode == "SingleTasking" and not o_in and \
                                [d.btype.get(s_) for s_ in d.src[n] if s_ is not None] == ["Inport"] and \
                                _one_root_clock(d, per, off) and _faster_clock(d, n, pin) is None and \
                                all(d.btype[m] == "Outport" for m in d.names if n in d.src[m]) and \
                                any(n in d.src[m] for m in d.names) and \
                                not any("SampleTime" in getattr(d, "user_keys", {}).get(m, set())
                                        for m in d.names if n in d.src[m]):
                            # recordings (16 designs, SingleTasking): a Rate
                            # Transition with an inherited output sample time feeding Outports only runs at its input's
                            # period and passes the input through (every Integrity / Deterministic setting, input
                            # periods 1 / 2 / 3); other destinations and SolverMode Auto are not answered here (an
                            # Outport with its own SampleTime goes to the recordings rule below)
                            b_ = _at_base([m for m in d.names if n in d.src[m]])
                            if b_ is not None:
                                new = b_
                            else:
                                new = pin
                                inh_pass.add(n)
                        elif p["OutPortSampleTimeOpt"] == "Inherit":
                            new = _from_dst()
                            if new == "pass":
                                new = pin
                                inh_pass.add(n)
                        else:
                            raise G.GraphError("UNSUPPORTED_RATE", where + ".OutPortSampleTimeOpt", "%r not supported"
                                               % p["OutPortSampleTimeOpt"])
                        r = new / pin
                        e_ic = getattr(d, "rt_ic_err", {}).get(n)
                        if e_ic is not None and not r > 1:
                            raise e_ic   # an initial value beyond the type stops Simulink unless fast-to-slow
                        fed_o = [s_ for s_ in d.src[n] if s_ is not None]
                        if o_in and r.denominator != 1 and not (
                                new_off and p.get("Deterministic") == "off" and len(fed_o) == 1
                                and d.btype.get(fed_o[0]) == "Inport"):
                            # an output with its own offset, fed straight by a root Inport, Deterministic off: each
                            # output hit holds the input's latest value at or before it (native recordings a recording
                            # rio_i32_s41: [3 2] -> [4 1], Integrity on / off, SingleTasking and Auto). A zero-phase
                            # output faster than an offset input updates only on the input period's grid natively
                            # (rio_i32_s1, rio_i21_mh) -- still refused
                            raise G.GraphError("UNSUPPORTED_RATE", where, "slow-to-fast Rate Transition from a signal with "
                                               "a sample-time offset is not supported")
                        fed_n = [s_ for s_ in d.src[n] if s_ is not None]
                        if not (r.denominator == 1 or r.numerator == 1) and not (
                                r > 1 and p.get("Deterministic") == "off" and len(fed_n) == 1
                                and d.btype.get(fed_n[0]) == "Inport" and r.numerator <= 16 and r.denominator <= 16):
                            # Simulink:blocks:RateTransMultipleIptsOpts with Deterministic on (native recordings
                            # a recording: 3 designs); with Deterministic off native runs a non-integer ratio (7 designs)
                            raise G.GraphError("UNSUPPORTED_RATE", where, "Rate Transition between periods %s and %s: "
                                               "not an integer multiple" % (pin, new))
                    else:
                        new = pin
                        user = getattr(d, "user_keys", {}).get(n, set(p))
                        pe, oe = _sample_time(p, where, with_offset=True) if "SampleTime" in user else (None, 0)
                        if pe is not None and (pe, oe) != (new, new_off) or (pe is not None and oe):
                            got = _explicit_rate(d, n, bt, pe, oe, new, new_off, where)
                            if got:
                                new, new_off = got
                            elif oe or new_off or (pe, oe) != (new, new_off):
                                raise G.GraphError("UNSUPPORTED_RATE", where + ".SampleTime", "explicit sample time "
                                                   "[%s %s] with the inherited [%s %s]: %s" % (
                                                       pe, oe, new, new_off,
                                                       "this combination is outside the recorded period/offset ratios"))
                if per.get(n, "?") != new or off.get(n, Fraction(0)) != new_off:
                    per[n] = new
                    off[n] = new_off
                    changed = True
            if not changed:
                break
        else:
            # a feedback loop through a rate-increasing block
            # (Upsample, FIR / CIC interpolation) halves the period on every pass; the unconverged periods depended
            # on the number of blocks in the design (base step 1/64 with 5 blocks, 1/1024 with 9) -- refused on
            # every path instead
            loop = sorted(n for n in d.names if d.btype[n] in ("Upsample", "FIRInterpolation", "CICInterpolation"))
            raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + (loop[0] if loop else d.order[0]),
                               "sample time does not converge (feedback loop through a rate-increasing block: %s)"
                               % (", ".join(loop) if loop else "?"))
        # source blocks without inputs (counters...) that nothing fixed: the model's fastest rate
        srcs = [n for n in d.names if n not in per and not d.src[n] and d.btype[n] not in ("Inport", "Constant")]
        known_p = [x for x in per.values() if x is not None]
        if not known_p:
            # recorded / recordings (a counter -> Downsample, no Inport): with no Inport no rate was known, so even a
            # counter with an explicit tsamp / SampleTime stayed unresolved ("sample time could not be resolved");
            # those explicit periods are now taken first, and propagation continues from them. The same for a block
            # with inputs and an explicit SampleTime (recorded HDL Counter lowering: a Unit Delay with SampleTime 1 in
            # a loop with inf-period Constants): its period is the one written; the propagation pass then checks
            # every other explicit period against what it inherits
            got = False
            seeds = srcs + [n for n in d.order if n not in per and d.src[n] and
                            d.btype[n] not in ("Inport", "Constant", "RateTransition") and
                            "SampleTime" in getattr(d, "user_keys", {}).get(n, set())]
            for n in seeds:
                user = getattr(d, "user_keys", {}).get(n, set())
                pn = d.params[n]
                if d.btype[n] in ("CounterLimited", "CounterFreeRunning") and "SampleTime" not in user and "tsamp" in user:
                    pn, user = dict(pn, SampleTime=str(pn["tsamp"])), user | {"SampleTime"}
                if "SampleTime" in user:
                    t_ = _sample_time(pn, "design.blocks." + n)
                    if t_ is not None:
                        per[n], off[n], got = t_, Fraction(0), True
            if got:
                continue
        else:
            # with an Inport fixing some rates, a block with inputs and an explicit SampleTime that no
            # propagation reached (the HDL Counter's lowered Unit Delay loop with inf-period Constants) stayed unresolved
            # and the design was refused; its written period seeds it too (Simulink runs these: findings/recordings.json)
            got = False
            for n in d.order:
                if n in per or not d.src[n] or d.btype[n] in ("Inport", "Constant", "RateTransition"):
                    continue
                if "SampleTime" in getattr(d, "user_keys", {}).get(n, set()):
                    t_ = _sample_time(d.params[n], "design.blocks." + n)
                    if t_ is not None:
                        per[n], off[n], got = t_, Fraction(0), True
            if got:
                continue
        if not srcs or not known_p:
            break
        fast = known_p[0]
        for x in known_p[1:]:
            fast = _gcd(fast, x)
        for n in srcs:
            user = getattr(d, "user_keys", {}).get(n, set())
            pn = d.params[n]
            if d.btype[n] in ("CounterLimited", "CounterFreeRunning") and "SampleTime" not in user and "tsamp" in user:
                # a counter's period is its tsamp (the single-rate path reads it so);
                # here it was ignored and the counter ran at the model's fastest rate
                pn = dict(pn, SampleTime=str(pn["tsamp"]))
                user = user | {"SampleTime"}
            if "SampleTime" not in user and d.btype[n] in ("CounterLimited", "CounterFreeRunning"):
                # a counter without tsamp in a multirate design -- the engine took the gcd of every
                # period, Simulink's default (-1) differs in three recorded shapes; refused, give tsamp
                raise G.GraphError("UNSUPPORTED_RATE", "design.blocks.%s.tsamp" % n, "a counter without an explicit "
                                   "sample time (tsamp) in a multirate design: Simulink's inherited rate here is not "
                                   "recorded; give tsamp")
            per[n] = (_sample_time(pn, "design.blocks." + n) if "SampleTime" in user else None) or fast
            off[n] = Fraction(0)
    missing = [n for n in d.names if n not in per]
    if missing:
        raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + missing[0], "sample time could not be resolved")
    for n in d.names:
        if per.get(n) is None and d.src[n] and d.btype[n] in G.STATEFUL and \
                "SampleTime" in getattr(d, "user_keys", {}).get(n, set()) and \
                str(d.params[n].get("SampleTime", "-1")).strip() not in ("-1", "", "inf", "Inf"):
            raise G.GraphError("UNSUPPORTED_RATE", "design.blocks.%s.SampleTime" % n, "a %s with a sample time of its own fed "
                               "by constants only, in a design with several rates, is not supported" % d.btype[n])
    d.mr_offsets = {n: off.get(n, Fraction(0)) for n in d.names}
    for n, kind, fed in (getattr(d, "hdl_info", None) or {}).get("own_rate", []):
        # (native: at 2 behind inputs at 1 the block takes only what stands at its own hits; the parts made of it here
        # took an update between them)
        for s_ in fed:
            if per.get(s_) is not None and (per[s_] != per.get(n) or off.get(s_, 0) != off.get(n, 0)):
                raise G.GraphError("UNSUPPORTED_RATE", "design.blocks.%s.SampleTime" % n, "a %s at a sample time other than that of its input %s "
                                   "is not supported: leave SampleTime -1 and bring the inputs to that rate with Rate Transition blocks" % (kind, s_))
    # a block with state driven only by constants takes its sample time backwards from its consumers (Simulink,
    # Detect Change and Unit Delay after a Constant both compiled to the downstream Sum's [3 0]);
    # the consumers are found through constant-rate stateless blocks. Several different consumer rates, or none,
    # are not observed and stay refused.
    users = {n: [] for n in d.names}
    for n in d.names:
        for s_ in d.src[n]:
            users[s_].append(n)
    for n in d.names:
        bt = d.btype[n]
        if per.get(n, "?") is None and (bt in G.DSTATEFUL or bt in G.DELAYS or bt == "DiscreteFir") and d.src[n]:
            seen, todo, rates_ = set(), list(users[n]), set()
            while todo:
                u = todo.pop()
                if u in seen:
                    continue
                seen.add(u)
                if per.get(u) is None:
                    todo += users[u]
                else:
                    rates_.add((per[u], off.get(u, Fraction(0))))
            if len(rates_) != 1:
                raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, "%s driven only by constants: its sample "
                                   "time comes from its consumers, which here have %s" % (
                                       bt, "no rate" if not rates_ else "different rates"))
            per[n], o_ = rates_.pop()
            off[n] = o_
            d.mr_offsets[n] = o_
    for n in d.names:   # see fxgraph_lib.dti_period_check
        if d.btype[n] == "DiscreteIntegrator" and per.get(n) not in (None, Fraction(1)):
            raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, G.DTI_PERIOD_MSG % per[n])
    # recordings (silent wrong, recorded vector pass): a Mux of signals at different periods is one signal Simulink
    # runs at the fastest of them (a Unit Delay after it steps at 1); the element copies took each its own rate. A
    # vector whose elements run at different periods is refused
    import re as _re
    groups = {}
    for n in d.names:
        m_ = _re.match(r"^(.+)\[(\d+)\]$", n)
        if m_ and "\x1d" not in n:
            groups.setdefault(m_.group(1), set()).add(per.get(n))
    mixed = sorted(k for k, v in groups.items() if len(v) > 1)
    if mixed:
        raise G.GraphError("UNSUPPORTED", "design.blocks." + mixed[0], "a vector signal whose elements run at "
                           "different sample periods (a Mux of signals at different rates): Simulink runs it at the "
                           "fastest period; not supported -- bring the signals to one rate before the Mux (Rate "
                           "Transition / Zero-Order Hold)")
    # recordings (class: complex signals in a multirate design): a Real-Imag to Complex whose parts run at
    # different periods -- Simulink runs it (and the blocks after it) at the fastest period, one sample per base step;
    # the parts kept their own periods here
    import fxhdl as _H
    info_ = getattr(d, "hdl_info", None) or {}
    for n_, re_, im_ in info_.get("cplx_pairs", []):
        try:
            pr_ = per.get(_H._port_block(info_, re_[0], re_[1], "design.blocks." + n_))
            pi_ = per.get(_H._port_block(info_, im_[0], im_[1], "design.blocks." + n_))
        except G.GraphError:
            continue
        if pr_ is not None and pi_ is not None and pr_ != pi_:
            raise G.GraphError("UNSUPPORTED", "design.blocks." + n_, "Real-Imag to Complex %s with the real part at "
                               "period %s and the imaginary part at %s: Simulink runs the complex signal at the "
                               "fastest period; not supported -- bring both parts to one rate first" % (n_, pr_, pi_))
    if mode == "Auto":
        # the Auto support domain (engine/auto_domain.json, the regression check): the block types and Upsample
        # (factor, offset) pairs of the Auto recordings Simulink ran
        dom = _auto_domain()
        # the refusals below name the model's own SolverMode (MultiTasking runs these rules too; clk q13a_base review
        # F2: 'SolverMode Auto' was untrue for a MultiTasking model)
        mw_ = "SolverMode " + str((getattr(d, "hw", None) or {}).get("SolverMode", "Auto")).strip()
        for n in d.names:
            bt = d.btype[n]
            if any(ch in n for ch in G.RESERVED_CHARS):
                continue
            if bt not in dom["blocks"]:
                raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, mw_ + " with a %s in a multirate "
                                   "design is not recorded (recorded with Auto: %s)" % (bt, ", ".join(dom["blocks"])))
            if "modes" in dom:
                import auto_rules as _mad
                if [bt, _mad.mode_sig(bt, d.params[n])] not in dom["modes"]:
                    raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, mw_ + " with this %s "
                                       "parameter setting in a multirate design is not recorded" % bt)
            if bt == "RateTransition":
                # under Auto only the recorded (Integrity,
                # Deterministic, direction, factor) combinations (auto_domain.json rate_transitions), and the
                # fast-to-slow Integrity on / Deterministic on setting of recordings
                pin_ = [per.get(s_) for s_ in d.src[n] if per.get(s_) is not None]
                import auto_rules as _mad
                t_ = _mad.rt_tuple(d.params[n], pin_[0] if pin_ else None, per.get(n))
                # the recordings designs: fast to slow by 2 / 4 / 16 only (native tests: K = 5 was
                # answered beyond the declaration); a Rate Transition fed by another one was not recorded
                ok_ = t_ is not None and (t_ in dom.get("rate_transitions", []) or
                                          (t_[:2] == ["on", "on"] and t_[2] == "f2s" and t_[3] in (2, 4, 16)))
                feeders_ = [s_ for s_ in d.src[n] if s_ is not None and d.btype.get(s_) == "RateTransition"]
                if feeders_ and not _auto_rt_pair_recorded(d, per, feeders_[0], n):
                    raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, mw_ + " with a Rate "
                                       "Transition fed by another Rate Transition is not recorded for this pair "
                                       "(recorded: P -> 2P -> P, both blocks with the same Integrity / Deterministic "
                                       "setting on/on, on/off or off/off)")
                if feeders_:
                    ok_ = True
                src_auto = [s_ for s_ in d.src[n] if s_ is not None]
                pi_ = pin_[0] if pin_ else None
                po_ = per.get(n)
                if (pi_ and po_ and po_ < pi_ and d.params[n].get("Integrity") == "off"
                        and not (len(src_auto) == 1 and d.btype.get(src_auto[0]) in ("Inport", "RateTransition"))):
                    # a review finding 2: Auto / MultiTasking,
                    # a slow-to-fast Rate Transition with Integrity off fed by a Downsample -- native's words differ
                    # from the engine's one-fast-step-behind rule (recorded with the Rate Transition fed straight by
                    # a root Inport), with the output period explicit or inherited; Integrity on and SingleTasking
                    # match. Refused off the recorded feeders (a root Inport; a Rate Transition pair is checked by
                    # _auto_rt_pair_recorded below - native export recordings q_series_integoff_auto).
                    raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, "SolverMode %s with a slow-to-fast "
                                       "Rate Transition (Integrity off) fed by %s %s is not recorded (recorded: fed "
                                       "straight by a root Inport)" % (
                                           str((getattr(d, "hw", None) or {}).get("SolverMode")).strip(),
                                           d.btype.get(src_auto[0]) if src_auto else "nothing",
                                           src_auto[0] if src_auto else ""))
                if (not ok_ and d.params[n].get("Deterministic") == "off" and len(src_auto) == 1
                        and d.btype.get(src_auto[0]) == "Inport" and pi_ and po_
                        and ((po_ / pi_).denominator == 1 or (po_ / pi_).numerator == 1 or po_ > pi_)):
                    # Auto, Deterministic off, fed straight by a root Inport: native recordings a recording (5 designs:
                    # fast-to-slow 2 -> 3 / 3 -> [4 1], slow-to-fast 3 -> 0.5, Integrity on / off) equal the engine's
                    # SingleTasking sampling; a slow-to-fast non-integer ratio (2 -> 1.5) differs -- refused
                    ok_ = True
                if not ok_:
                    raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, mw_ + " with this Rate "
                                       "Transition (Integrity %s, Deterministic %s, %s) is not recorded" % (
                                           d.params[n].get("Integrity"), d.params[n].get("Deterministic"),
                                           "%s by %s" % (t_[2], t_[3]) if t_ else "periods not known"))
            if bt == "Upsample" and [int(d.params[n]["UpsamplingFactor"]), int(d.params[n]["SampleOffset"])] \
                    not in dom["upsample"]:
                raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, mw_ + ": an Upsample with "
                                   "factor %s and offset %s is not recorded" % (d.params[n]["UpsamplingFactor"],
                                                                               d.params[n]["SampleOffset"]))
        # SolverMode Auto (multitasking for a multirate model; recordings, 26 designs, and
        # recordings): a line joining two blocks of different sample times (period or offset), the
        # destination not a rate-changing block, is rejected -- Simulink:DataTransfer:IllegalIPortRateTrans
        for n in d.names:
            if d.btype[n] in AUTO_RATE_CHANGERS or per.get(n) is None:
                continue
            for s_ in d.src[n]:
                if s_ is None or per.get(s_) is None:
                    continue
                if (per[s_], d.mr_offsets.get(s_, Fraction(0))) != (per[n], d.mr_offsets.get(n, Fraction(0))):
                    args_ = (n, per[n], d.mr_offsets.get(n, 0), s_, per[s_], d.mr_offsets.get(s_, 0))
                    if mw_ == "SolverMode Auto":   # (the Auto text as before)
                        raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, "SolverMode Auto (multitasking): "
                                           "%s (sample time [%s %s]) is driven directly by %s ([%s %s]); Simulink "
                                           "rejects this without a Rate Transition "
                                           "(Simulink:DataTransfer:IllegalIPortRateTrans)" % args_)
                    raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, mw_ + ": %s (sample time [%s %s]) is "
                                       "driven directly by %s ([%s %s]) without a Rate Transition; this connection is "
                                       "not recorded in a multitasking model" % args_)
    if inh_pass:
        # an inherited Rate Transition output was given its input period; the CLOCKS contract recordings (CT11 / CT12,
        # RB55 / RB56) show that with a faster clock elsewhere in the model (a counter's tsamp, a faster parallel
        # Rate Transition) the output runs at that faster period instead. Only models whose fastest clock is the
        # Rate Transition's own input period are answered; the others are refused
        clocks_ = [x for x in per.values() if x is not None] + [x for x in off.values() if x]
        base_ = clocks_[0]
        for x in clocks_[1:]:
            base_ = _gcd(base_, x)
        for n in sorted(inh_pass):
            if per[n] != base_:
                raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, "Rate Transition with an inherited "
                                   "output period (input period %r) in a model whose base step is %r: running it "
                                   "at the base step is not recorded here (%s) -- give OutPortSampleTime"
                                   % (float(per[n]), float(base_), base_why.get(n, "?")))
    _decimal_offset_clocks(d, per)
    _delay_rate_transition(d, per)
    return per


# every block parameter that declares a sample time (the engine's block vocabulary: SampleTime on most blocks, tsamp on
# the counters, samptime on Tapped Delay, Ts, SystemSampleTime / TriggerSignalSampleTime, sampleTime, a Rate
# Transition's OutPortSampleTime); option keys that only choose how the clock is given are handled separately
_CLOCK_KEY = Late(r"(?i)^(sample_?time|tsamp|samptime|ts|systemsampletime|triggersignalsampletime|"
                        r"outportsampletime)$")
_CLOCK_OPTION_KEY = Late(r"(?i)(sample_?time|tsamp|samptime).*(opt|mode|type|multiple)$")
_CLOCK_OPTION_DEFAULT = {"OutPortSampleTimeOpt": ("Specify", "Inherit"), "SampleTimeMode": ("inherited",),
                         "OutPortSampleTimeMultiple": None}


def _faster_clock(d, n, P):
    """the first block other than n (and the root Inports) that declares a clock the inherited Rate Transition rules
    were not recorded beside: (name, why), else None. A declared clock is any sample-time parameter of any block
    (SampleTime, the counters' tsamp, samptime, Ts, ... -- a review: a Counter Free-Running / Limited with tsamp
    faster than the root was answered) that is not inherited (-1) and not constant (inf). Refused: a period below the
    root period P, a period with an offset, a
    spelling not evaluated here, a Rate Transition 'Multiple of input port sample time', a non-default clock option, an
    Upsample / interpolator. Review finding 1 (native recordings b_*_fastRT, 12 designs: a 0.4 s root, a
    parallel Rate Transition specified at 0.1 s -- native runs the inherited Rate Transition at 0.1 s, 13 hits)."""
    for m in d.names:
        if m == n:
            continue
        bt_ = d.btype.get(m)
        p_ = d.params[m]
        if bt_ in ("Upsample", "FIRInterpolation", "CICInterpolation"):
            return m, "%s %s runs faster than its input" % (bt_, m)
        if bt_ == "RateTransition":
            opt_ = str(p_.get("OutPortSampleTimeOpt", "Specify")).strip()
            if opt_ == "Multiple of input port sample time":
                return m, "Rate Transition %s declares its output clock as a multiple of its input's" % m
            if opt_ == "Inherit":
                continue
        for k_ in sorted(p_):
            v_ = str(p_[k_]).strip()
            if k_ in _CLOCK_OPTION_DEFAULT or _CLOCK_OPTION_KEY.search(k_):
                ok_ = _CLOCK_OPTION_DEFAULT.get(k_, ())
                if ok_ is not None and v_ not in ok_:
                    return m, "%s %s sets the clock option %s to %r" % (bt_, m, k_, v_)
                continue
            if not _CLOCK_KEY.match(k_):
                continue
            if bt_ == "Inport" and k_ == "SampleTime":
                continue
            if v_ in ("-1", "", "inf", "Inf"):
                continue
            try:
                pe, oe = _sample_time({"SampleTime": v_}, "design.blocks.%s.%s" % (m, k_), with_offset=True, key=None)
            except G.GraphError:
                return m, "%s %s declares %s = %s, a sample time not evaluated here" % (bt_, m, k_, v_)
            if pe is None:
                continue
            if oe:
                return m, "%s %s declares %s = %s, a sample time with an offset" % (bt_, m, k_, v_)
            if pe < P:
                return m, "%s %s declares %s = %s s, below the root period %s s" % (bt_, m, k_, _num_text(pe),
                                                                                    _num_text(P))
    return None


def _num_text(f):
    return repr(float(f))


def _one_root_clock(d, per, off):
    """All root Inports run on one clock (period and offset). The inherited Rate Transition pass-through was recorded
    with a single root clock; with a separate faster root native runs the inherited output at the model's base rate
    (a review finding 6: x at 0.4 -> Rate Transition (Inherit) -> Outport beside an Inport at 0.1 gives 13 hits
    natively, the pass-through gave 4) - refused there."""
    clocks = {(per.get(m), off.get(m, 0)) for m in d.names
              if d.btype.get(m) == "Inport" and per.get(m) is not None}
    return len(clocks) <= 1


def _base_steps(t_stop, base, periods):
    """the number of base steps up to t_stop; refused above MAX_BASE_STEPS (a 2^-22 base step made a short run take
    hours). Clocks are their binary64 values: decimal periods / offsets whose doubles share no coarse common step
    ([0.3 0.1]: fl(0.3) and fl(0.1) only share 2^-55 s) are refused as such, not with a meaningless step count
   ."""
    nsteps = int(grid_stop(t_stop, base) / base) + 1
    if nsteps > MAX_BASE_STEPS and base < Fraction(1, 2 ** 30) and all(Fraction(float(p)) == p for p in periods):
        raise G.GraphError("UNSUPPORTED_RATE", "sample times", "the binary64 values of the sample times %s share no "
                           "common step this simulator can run (their greatest common step is 2^%d s); these "
                           "decimal clocks are not supported together" % (
                               ", ".join(sorted({repr(float(p)) for p in periods})),
                               -(base.denominator.bit_length() - 1) if base.numerator == 1 else
                               exact_log2.floor(base)))
    if nsteps > MAX_BASE_STEPS:
        raise G.GraphError("LIMIT_EXCEEDED", "stop_time", "%d base steps (base step %s) exceed the limit of %d for one "
                           "multirate simulation" % (nsteps, base, MAX_BASE_STEPS))
    return nsteps


# blocks whose input port runs at its driver's rate while the block's own (output) period differs
RATE_CHANGING_INPUTS = frozenset(AUTO_RATE_CHANGERS) | {"HDLFIRDecimator", "Repeat", "ZeroOrderHold", "HDLNCO"}



# Class G2 (decimal clocks with offsets off the binary64 common step):
# designs of root Inports, Outports, Unit Delays and Gains only; the Rate
# Transition / counter / MultiTasking sub-forms are NOT carried (empty kinds below), so those designs
# keep their existing refusal.
G2_BASE = True
G2_KINDS = ()
G2_MT = False
G2_COUNTERS = ()


def _decimal_offset_clocks(d, per):
    """Declared decimal clocks with offsets whose binary64 values share no coarse common step (root Inport
    [0.3 0.1]: fl(0.3) and fl(0.1) only share 2^-55 s). Native recordings a recording sb_* (11 designs: Inport [0.3 0.1] /
    [0.7 0.2] / [0.6 0.2] / [1.2 0.4] / [0.12 0.04] into an Outport or an inheriting Unit Delay, SingleTasking and
    Auto, FixedStep auto or written 0.1; a Unit Delay or a Gain with SampleTime [0.3 0.1] fed by a root at 0.1): native
    runs every such clock as a whole multiple of the decimal common step g of the written periods and offsets (the
    base step fl(g), tout k * fl(g)), and stamps each hit at fl(fl(o) + fl(k * fl(P))) of its own written literals.
    The engine then schedules P as (P/g) * fl(g) and o as (o/g) * fl(g) and reports the native doubles. Answered
    only for designs of Inports, Outports, Unit Delays and Gains whose every clock is a written plain decimal
    literal (or inherits one), every period and offset at most 8 g and every offset's schedule its own double,
    SingleTasking or Auto (not MultiTasking), simulation only; otherwise the clocks are left as they were (and
    refused as before).
    Class G2 (G2_BASE / G2_KINDS / G2_MT): native recordings a recording b012 / b018 / b040 / h039, a recording c2_o28-o36,
    a recording c3_c2_021-030, a recording c4p_p2_ic5_offst / c4p_p2_o015, a recording c5p_q2_o035, a recording c6p_r2_o03
    (26 designs: roots [0.4 0.3] / [0.4 0.25] / [0.4 0.35] / [0.4 0.15], a root 0.4 into a Rate Transition [0.2 0.15],
    a Rate Transition 0.1 / 0.2 / 0.8 / [0.2 0.1] / [0.2 0.05] after an offset root; every Integrity / Deterministic
    pair the rates rules admit; SingleTasking, Auto, MultiTasking): the step is fl(fl(t) / (t / g)), t the smallest
    written period or offset (not always fl(g)); each offset o is stamped as fl((o/g) * step), each period as its own
    double; one Rate Transition (Specify) fed straight by a root Inport may stand in the design, MultiTasking only
    with it; in Auto / MultiTasking an offset Rate Transition output whose hits meet its input's hits is refused
    (c3_c2_027 holds the old value natively). Also a root Inport beside a counter (Counter Free-Running / Limited) at
    decimal periods with no common binary64 step, no offsets and no Rate Transition (a recording c3_c4_026, a recording
    c4p_p4_root1: root 0.4, tsamp 1, step fl(0.2)); a Downsample / Upsample after the counter is not answered."""
    import decimal
    if EXPORTING or _sim_mode(d) not in ("SingleTasking", "Auto"):
        return
    rts_ = [n for n in d.names if d.btype.get(n) == "RateTransition"]
    if str((getattr(d, "hw", None) or {}).get("SolverMode", "SingleTasking")).strip() == "MultiTasking" and not (
            G2_MT and rts_):
        return
    if any(d.btype.get(n) not in ("Inport", "Outport", "UnitDelay", "Gain") + G2_KINDS + G2_COUNTERS for n in d.names):
        return
    if any(str(d.params[n].get("OutPortSampleTimeOpt", "")).strip() != "Specify" for n in rts_):
        return
    uk_ = getattr(d, "user_keys", {})
    if rts_ and (len(rts_) > 1 or any(d.btype.get(s_) != "Inport" for s_ in d.src[rts_[0]] if s_ is not None) or any(
            d.btype.get(n) not in ("Inport", "RateTransition") and "SampleTime" in uk_.get(n, set())
            and str(d.params[n].get("SampleTime", "-1")).strip() != "-1" for n in d.names)):
        return   # (the recordings' Rate Transition is the only one, fed straight by a root Inport, and every other block
        # inherits its clock: a recording b / h, a recording c2_o28-36, a recording c3_c2_021-030, a recording / 5 /
        #          6 offset probes)
    offs = d.mr_offsets
    clocks = [per[n] for n in d.names if per.get(n) is not None] + [offs[n] for n in d.names if offs.get(n)]
    counters_ = [n for n in d.names if d.btype.get(n) in G2_COUNTERS]
    if not clocks or not any(offs.get(n) for n in d.names) and not counters_:
        return
    if counters_ and (rts_ or any(offs.get(n) for n in d.names)):
        return   # (the counter recordings: a root and a counter at decimal periods, no offsets, no Rate Transition)
    base = clocks[0]
    for x in clocks[1:]:
        base = _gcd(base, x)
    if base >= Fraction(1, 2 ** 30):
        return   # (the binary64 clocks share a coarse step: the ordinary schedule answers it)
    uk = getattr(d, "user_keys", {})
    dec = {}   # binary64 value -> decimal literal value
    for n in d.names:
        key_ = {"RateTransition": "OutPortSampleTime", "CounterFreeRunning": "tsamp",
                "CounterLimited": "tsamp"}.get(d.btype[n], "SampleTime")
        if d.btype[n] not in ("Inport", "RateTransition") + G2_COUNTERS and "SampleTime" not in uk.get(n, set()):
            continue
        v = str(d.params[n].get(key_, "-1")).strip()
        if v == "-1":
            continue
        m = re.fullmatch(r"\[\s*(%s)\s+(%s)\s*\]|(%s)" % (_NUM, _NUM, _NUM), v)
        if not m:
            return
        texts = [m.group(1), m.group(2)] if m.group(1) else [m.group(3)]
        for t in texts:
            try:
                x = decimal.Decimal(t)
            except decimal.InvalidOperation:
                return
            if x < 0 or not x.is_finite():
                return
            f = Fraction(float(t))
            if dec.setdefault(f, Fraction(x)) != Fraction(x):
                return
    dec[Fraction(0)] = Fraction(0)
    if any(per.get(n) is not None and (per[n] not in dec or offs.get(n, Fraction(0)) not in dec) for n in d.names):
        return
    vals = sorted({v for v in dec.values() if v})
    scale = 1
    for v in vals:
        scale = scale * v.denominator // math.gcd(scale, v.denominator)
    g = Fraction(math.gcd(*(int(v * scale) for v in vals)), scale)
    fg = Fraction(float(g))
    if G2_BASE:
        # native's fundamental step: the smallest written period or offset t divided by the whole number t / g of
        # decimal steps it holds, in binary64 -- fl(fl(t) / (t / g)) (a recording b012: [0.4 0.3] steps at
        # fl(fl(0.3) / 3) = 0.099999999999999992; h039: [0.4 0.35] at fl(fl(0.35) / 7); b040: [0.4 0.1] with
        # [0.4 0.3] at fl(0.1)); with t = g it is fl(g), the step of the recordings above
        t_ = vals[0]
        fg = Fraction(float(Fraction(float(t_)) / (t_ / g)))
    # (the recordings' clocks are at most 8 g; larger multiples are not recorded. Without G2_BASE each offset's
    # scheduled value (o/g) * fl(g) must be fl(o) itself)
    # (a reviewer, native a recording / _2: up to 16 g when the design is only root Inports, Outports and
    #  Unit Delays / Gains fed straight by a root Inport - no Rate Transition, no counter)
    # (a reviewer, limited to the recordings' form: every root Inport without an offset and every Unit Delay /
    #  Gain with its own written SampleTime -- a root [P O] with an inheriting block past 8 g is not recorded)
    cap_ = 16 if (not rts_ and not counters_ and all(
        (d.btype.get(n) == "Inport" and not offs.get(n)) or d.btype.get(n) == "Outport" or (
            d.btype.get(n) in ("UnitDelay", "Gain") and "SampleTime" in uk_.get(n, set())
            and str(d.params[n].get("SampleTime", "-1")).strip() != "-1" and all(
                d.btype.get(s_) == "Inport" for s_ in d.src[n] if s_ is not None)) for n in d.names)) else 8
    if any(v / g > cap_ or (v / g).denominator != 1 for v in vals) or not G2_BASE and any(
            o and (dec[o] / g) * fg != o for o in {offs.get(n, Fraction(0)) for n in d.names}):
        return
    if rts_ or counters_:
        # a Rate Transition, MultiTasking or a counter: only the recorded forms (_recorded_form)
        rt_ = None
        if rts_:
            r_ = rts_[0]
            src_ = [s_ for s_ in d.src[r_] if s_ is not None][0]
            pi_, po_ = dec[per[src_]], dec[per[r_]]
            rt_ = {"Integrity": d.params[r_].get("Integrity"), "Deterministic": d.params[r_].get("Deterministic"),
                   "direction": "fast-to-slow" if po_ > pi_ else "slow-to-fast" if po_ < pi_ else "same",
                   "output_offset": bool(offs.get(r_))}
        form = {"SolverMode": str((getattr(d, "hw", None) or {}).get("SolverMode", "SingleTasking")).strip(),
                "blocks": sorted({d.btype.get(n) for n in d.names}), "rate_transition": rt_,
                "root_offset": any(offs.get(n) for n in d.names if d.btype.get(n) == "Inport")}
        if not _recorded_form("g2", form):
            return
    d.mr_native_offset = {}
    for n in d.names:
        if per.get(n) is None:
            continue
        P, o = dec[per[n]], dec[offs.get(n, Fraction(0))]
        ep, eo = (P / g) * fg, (o / g) * fg
        # native stamps the period as its written double and the offset as the double of its scheduled value,
        # fl((o/g) * step): a recording b040 ([0.4 0.3] beside [0.4 0.1], step fl(0.1)) at 0.30000000000000004,
        # 0.70000000000000007; b012 ([0.4 0.3] alone, step fl(fl(0.3) / 3)) at fl(0.3); site B's offsets are their
        # own doubles either way
        no_ = Fraction(float(eo)) if G2_BASE else offs[n]
        if d.mr_native_clock.setdefault(ep, per[n]) != per[n] or (
                eo and d.mr_native_offset.setdefault(eo, no_) != no_):
            raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, "decimal clock %r scheduled as %s, which "
                               "another block stamps differently: not recorded" % (float(per[n]), ep))
        per[n], offs[n] = ep, eo
    if _sim_mode(d) == "Auto":
        for n in rts_:
            src_ = [s_ for s_ in d.src[n] if s_ is not None]
            if len(src_) != 1 or per.get(src_[0]) is None:
                continue
            pi_, oi_, po_, oo_ = per[src_[0]], offs.get(src_[0], Fraction(0)), per[n], offs.get(n, Fraction(0))
            if oo_ and ((oo_ - oi_) / _gcd(pi_, po_)).denominator == 1:
                # multitasking: a Rate Transition output with an offset whose hits meet its input's hits on the decimal
                # schedule (a recording c3_c2_027: [0.4 0.3] -> [0.2 0.1], Integrity on, Deterministic off, Auto: native
                # holds the old value at the shared hits) is not recorded; the recordings' offset outputs in Auto /
                # MultiTasking never meet their input (c2_o29 ..., c3_c2_030)
                raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n, "SolverMode %s: Rate Transition output "
                                   "[%s %s] whose hits meet its input's hits [%s %s] on the decimal step: this "
                                   "multitasking transfer is not recorded" % (
                                       str((getattr(d, "hw", None) or {}).get("SolverMode")).strip(),
                                       float(d.mr_native_clock.get(po_, po_)), float(d.mr_native_offset.get(oo_, oo_)),
                                       float(d.mr_native_clock.get(pi_, pi_)), float(d.mr_native_offset.get(oi_, oi_))))
    d.mr_decimal_base = fg


def _delay_rate_transition(d, per):
    """A Delay that drives a block with a shorter period performs a slow-to-fast rate transition (native recordings
    H2F2_1..2, SingleTasking, 200 designs): with DelayLength 1 and no enable / reset port Simulink stops
    (SimulinkBlocks:Delay:RTModeInDelay) -- SampleTime inherited or written as the input's period, periods 2 / 3 / 4
    into 1 / 1 / 2, scalar and vector; it runs the same shape with DelayLength 3, with an enable and / or a Rising
    reset port (DelayLength 1 and 2), and fast to slow (a Delay at 1 into a block at 2); a Unit Delay there runs
    too. Other Delay forms in a slow-to-fast transition (DelayLength 0 or from a port, the initial condition from a
    port, other reset modes) are not recorded -- refused."""
    users = {}
    for m in d.names:
        for s_ in d.src[m]:
            if s_ is not None:
                users.setdefault(s_, []).append(m)
    for n in d.names:
        bt = d.btype[n]
        if bt not in ("Delay", "DelayPort") or per.get(n) is None:
            continue
        # (a rate-changing consumer reads its input at the Delay's own rate: a Delay at 1 into an Upsample by 4 runs
        # natively in both SolverModes -- a recording nip038 / nip075)
        fast = [m for m in users.get(n, ()) if per.get(m) is not None and per[m] < per[n] and
                d.btype.get(m) not in RATE_CHANGING_INPUTS]
        if not fast:
            continue
        p = d.params[n]
        where = "design.blocks." + n.split("[")[0]
        try:
            length = Fraction(str(p.get("DelayLength", "2")).strip())
        except (ValueError, ZeroDivisionError):
            length = None
        src_ = str(p.get("DelayLengthSource", "Dialog")).strip()
        ic_ = str(p.get("InitialConditionSource", "Dialog")).strip()
        enab = str(p.get("ShowEnablePort", "off")).strip() == "on"
        rst = str(p.get("ExternalReset", "None")).strip()
        if any(d.btype.get(m) not in ("Sum", "Gain") for m in fast):
            raise G.GraphError("UNSUPPORTED_RATE", where, "%s drives %s (%s) at a shorter period (%s into %s): a Delay "
                               "in a slow-to-fast rate transition is recorded into a Sum or a Gain only"
                               % (n.split("[")[0], fast[0].split("[")[0], d.btype.get(fast[0]), per[n], per[fast[0]]))
        if src_ == "Dialog" and ic_ == "Dialog" and length == 1 and not enab and rst in ("None", "none"):
            raise G.GraphError("UNSUPPORTED_RATE", where, "%s (sample time %s) drives %s (sample time %s): the Delay "
                               "performs a slow-to-fast rate transition, and Simulink stops "
                               "(SimulinkBlocks:Delay:RTModeInDelay); put a Rate Transition block there, or use a "
                               "Unit Delay" % (n.split("[")[0], per[n], fast[0].split("[")[0], per[fast[0]]))
        if src_ == "Dialog" and ic_ == "Dialog" and (
                (not enab and rst in ("None", "none") and length is not None and length.denominator == 1 and
                 length == 3) or
                ((enab or rst == "Rising") and rst in ("None", "none", "Rising") and length in (1, 2))):
            continue
        raise G.GraphError("UNSUPPORTED_RATE", where, "%s drives %s at a shorter period (%s into %s): a Delay in a "
                           "slow-to-fast rate transition is recorded with DelayLength 1 (Simulink stops) and 3, and "
                           "with an enable or a Rising reset port only; this form is not recorded"
                           % (n.split("[")[0], fast[0].split("[")[0], per[n], per[fast[0]]))


def precheck(d, inputs, t_stop):
    """The refusals run() makes before simulating (the integrator loop, the base-step limit, the input lengths, the
    resampler offsets, the multirate filters' types and parameter overflow): the C path through the single-rate
    lowering (fxgraph _mr_c) must refuse exactly what this path refuses."""
    if getattr(d, "dti_split", None):
        raise G.GraphError("UNSUPPORTED", "design.blocks." + d.dti_split[0], "a feedback loop closed through a "
                           "Discrete-Time Integrator in a multirate design is not supported (single-rate designs "
                           "run it); put a Unit Delay in the loop")
    if getattr(d, "dp_split", None):
        # the accumulator loop through a Delay with its initial condition from a port is recorded single-rate only
        raise G.GraphError("UNSUPPORTED", "design.blocks." + d.dp_split[0], "a feedback loop through a Delay with its "
                           "initial condition from a port in a multirate design is not supported (not recorded)")
    per = rates(d)
    offs = d.mr_offsets
    periods = [p for p in per.values() if p is not None] + [o for o in offs.values() if o]
    base = periods[0]
    for p in periods[1:]:
        base = _gcd(base, p)
    step = {n: (int(p / base) if p is not None else 1) for n, p in per.items()}
    ost = {n: int(offs[n] / base) for n in d.names}
    nsteps = _base_steps(t_stop, base, periods)
    for n in d.inports:
        need = max(0, (nsteps - 1 - ost[n]) // step[n] + 1)
        if len(inputs[n]) < need:
            raise G.GraphError("BAD_INPUT", "inputs." + n, "%d samples needed up to t = %s, got %d"
                               % (need, t_stop, len(inputs[n])))
    for n in d.names:
        bt, p = d.btype[n], d.params[n]
        if bt == "Downsample" and not 0 <= int(p["SampleOffset"]) < int(p["DownsamplingFactor"]):
            raise G.GraphError("BAD_PARAM", "design.blocks.%s.SampleOffset" % n, "0 .. factor-1")
        if bt == "Upsample" and not 0 <= int(p["SampleOffset"]) < int(p["UpsamplingFactor"]):
            raise G.GraphError("BAD_PARAM", "design.blocks.%s.SampleOffset" % n, "0 .. factor-1")
        if bt in ("FIRDecimation", "FIRInterpolation"):
            _fir_setup(d, n)
        elif bt in ("CICDecimation", "CICInterpolation"):
            _cic_setup(d, n)


def run(d, inputs, t_stop, record, hook=None):
    """inputs: {Inport: stored ints at the Inport's own rate}; returns {name: (times, values)} at each block's hits
    for t <= t_stop (times as Fractions). hook (run_diagnostics): a dict told the block and time being evaluated."""
    auto_ = _sim_mode(d) == "Auto"
    if getattr(d, "dti_split", None):
        # follow-up: this simulator evaluates a Discrete-Time Integrator with its input of the same step,
        # so a loop closed through one gave other values than the single-rate engine -- refused until the
        # multirate path reads the integrator's state first
        raise G.GraphError("UNSUPPORTED", "design.blocks." + d.dti_split[0], "a feedback loop closed through a "
                           "Discrete-Time Integrator in a multirate design is not supported (single-rate designs "
                           "run it); put a Unit Delay in the loop")
    if getattr(d, "dp_split", None):
        # the accumulator loop through a Delay with its initial condition from a port is recorded single-rate only
        raise G.GraphError("UNSUPPORTED", "design.blocks." + d.dp_split[0], "a feedback loop through a Delay with its "
                           "initial condition from a port in a multirate design is not supported (not recorded)")
    per = rates(d)
    offs = d.mr_offsets
    periods = [p for p in per.values() if p is not None] + [o for o in offs.values() if o]
    base = periods[0]
    for p in periods[1:]:
        base = _gcd(base, p)
    step = {n: (int(p / base) if p is not None else 1) for n, p in per.items()}
    ost = {n: int(offs[n] / base) for n in d.names}
    nsteps = _base_steps(t_stop, base, periods)
    for n in d.inports:
        need = max(0, (nsteps - 1 - ost[n]) // step[n] + 1)
        if len(inputs[n]) < need:
            raise G.GraphError("BAD_INPUT", "inputs." + n, "%d samples needed up to t = %s, got %d"
                               % (need, t_stop, len(inputs[n])))
    ic = getattr(d, "ic", {})
    dlen = getattr(d, "dlen", {})
    mric = getattr(d, "mr_ic", {})
    state = {n: collections.deque([ic[n]] * dlen[n]) for n in d.delays}
    for k in d.kern.values():
        if isinstance(k, G._FxKernel):
            k.reset()
    val = {}
    logs = {n: ([], []) for n in record}
    mr = {}
    for n in d.names:
        bt, p = d.btype[n], d.params[n]
        if bt == "Downsample":
            mr[n] = {"K": int(p["DownsamplingFactor"]), "o": int(p["SampleOffset"]), "latch": mric[n], "m": 0,
                     "i": 0, "multi": p["RateOptions"] == "Allow multirate processing"}
            if not 0 <= mr[n]["o"] < mr[n]["K"]:
                raise G.GraphError("BAD_PARAM", "design.blocks.%s.SampleOffset" % n, "0 .. factor-1")
        elif bt == "Upsample":
            mr[n] = {"L": int(p["UpsamplingFactor"]), "o": int(p["SampleOffset"]), "j": 0}
            if not 0 <= mr[n]["o"] < mr[n]["L"]:
                raise G.GraphError("BAD_PARAM", "design.blocks.%s.SampleOffset" % n, "0 .. factor-1")
        elif bt == "RateTransition":
            mr[n] = {"hist": [], "j": 0, "integ": p["Integrity"] == "on", "det": p["Deterministic"] == "on",
                     "auto": _sim_mode(d) == "Auto"}
        elif bt in ("FIRDecimation", "FIRInterpolation"):
            mr[n] = _fir_setup(d, n)
        elif bt in ("CICDecimation", "CICInterpolation"):
            mr[n] = _cic_setup(d, n)
    for n in d.names:  # every signal starts at its initial value (constants are evaluated every step)
        val[n] = mric.get(n, 0)
    for k in range(d_steps(nsteps)):
        hit = {n: k >= ost[n] and (k - ost[n]) % step[n] == 0 for n in d.names}
        idx = {n: (k - ost[n]) // step[n] for n in d.names}
        for n in d.order:
            bt = d.btype[n]
            src = d.src[n]
            if hook is not None:
                hook["n"], hook["t"] = n, k * base
            if bt == "Inport":
                if hit[n]:
                    val[n] = inputs[n][idx[n]]
                continue
            if bt in G.DELAYS:
                if hit[n]:
                    val[n] = state[n][0]
                continue
            if bt == "Downsample":
                st = mr[n]
                x = val[src[0]]
                if hit[src[0]] if per[src[0]] is not None else True:
                    i = idx[src[0]] if per[src[0]] is not None else k
                    if i % st["K"] == st["o"]:
                        st["latch"] = x
                if hit[n]:
                    if not st["multi"]:
                        val[n] = st["latch"]
                    elif st["o"] == 0:
                        val[n] = x
                    else:
                        val[n] = mric[n] if st["m"] == 0 else st["prev"]
                    st["m"] += 1
                # value captured at index (m-1)K + o is what the next output hit returns
                if st["multi"] and st["o"] > 0 and (hit[src[0]] if per[src[0]] is not None else True):
                    i = idx[src[0]] if per[src[0]] is not None else k
                    if i % st["K"] == st["o"]:
                        st["prev"] = x
                continue
            if bt == "Upsample":
                st = mr[n]
                if hit[n]:
                    j = idx[n]
                    if auto_:
                        # SolverMode Auto (28 Upsample designs): the output at
                        # o + kL is the PREVIOUS slow input sample (one slow period later than SingleTasking), the
                        # initial condition before the first
                        if (hit[src[0]] if per[src[0]] is not None else j % st["L"] == 0):
                            st["prev"] = st.get("cur", mric.get(n, 0))
                            st["cur"] = val[src[0]]
                        val[n] = st.get("prev", mric.get(n, 0)) if j % st["L"] == st["o"] else 0
                    else:
                        val[n] = val[src[0]] if j % st["L"] == st["o"] else 0
                continue
            if bt in ("FIRDecimation", "FIRInterpolation"):
                st = mr[n]
                s0 = src[0]
                if hit[s0]:
                    st["hist"].append(val[s0])
                if hit[n]:
                    val[n] = _fir_output(st, idx[n])
                continue
            if bt in ("CICDecimation", "CICInterpolation"):
                st = mr[n]
                s0 = src[0]
                N, secs, ot = st["N"], st["secs"], st["ot"]
                if st["dec"]:
                    if hit[s0]:
                        v, f = _cic_integrators(st, val[s0], st["xt"][2], secs[:N])
                        if st["i"] % st["R"] == 0:
                            v, f = _cic_combs(st, v, f, secs[N:])
                            st["out"] = _to(v, f, ot[1], ot[2])
                        st["i"] += 1
                    if hit[n]:
                        val[n] = st["out"]
                else:
                    if hit[n]:
                        j = idx[n]
                        if j % st["R"] == 0:
                            st["cv"], st["cf"] = _cic_combs(st, val[s0], st["xt"][2], secs[:N])
                        v = st["cv"] if j % st["R"] == 0 else 0
                        v, f = _cic_integrators(st, v, st["cf"], secs[N:])
                        val[n] = _to(v, f, ot[1], ot[2])
                continue
            if bt == "RateTransition":
                st = mr[n]
                s0 = src[0]
                if per[s0] is not None and hit[s0]:
                    st["hist"].append(val[s0])
                if hit[n]:
                    j = idx[n]
                    if per[s0] is None or per[n] >= per[s0]:      # fast -> slow (or equal): current input
                        # with Integrity on, before the input's first hit (an input with an offset)
                        # Simulink outputs the block's InitialCondition (the engine gave 0)
                        val[n] = mric[n] if (st["integ"] and per[s0] is not None and not st["hist"]) else val[s0]
                    elif d.mr_offsets.get(n, Fraction(0)):
                        # a
                        # slow-to-fast output WITH ITS OWN OFFSET holds the input's latest value at or before each
                        # output hit, in every tasking / Integrity / Deterministic setting native runs: output hit j at
                        # O_out + j * P_out reads input sample floor((O_out + j * P_out - O_in) / P_in), the
                        # InitialCondition before the input's first hit (exact rationals, no rounding)
                        t_ = d.mr_offsets.get(n, Fraction(0)) + j * per[n]
                        q_ = (t_ - d.mr_offsets.get(s0, Fraction(0))) / per[s0]
                        h = math.floor(q_)
                        if q_ == h and (st["integ"] or _sim_mode(d) != "SingleTasking"):
                            # at a common input/output hit native reads the simultaneous
                            # sample only SingleTasking with Integrity off (a recording c3_c2_008, a recording Deterministic
                            # off and on); with Integrity on, or Auto / MultiTasking in any Integrity / Deterministic
                            # setting, it reads the sample before (c3_c2_007, a recording common-hit rows)
                            h -= 1
                        val[n] = st["hist"][h] if 0 <= h < len(st["hist"]) else mric[n]
                    else:
                        K = int(per[s0] / per[n])
                        # Keep the rate-transition index separate from per-block hit counters.
                        if not st["integ"] and st["auto"]:
                            # recordings (SolverMode Auto, Integrity off,
                            # Deterministic either way, K 2..4): the fast output runs one fast step behind its
                            # SingleTasking timing and starts from 0, not the InitialCondition
                            if j == 0:
                                val[n] = 0
                                continue
                            h = (j - 1) // K
                        elif not st["integ"]:
                            h = j // K
                        elif st["det"]:
                            h = j // K - 1
                        else:
                            h = (j - 1) // K if j >= 1 else -1
                        val[n] = st["hist"][h] if 0 <= h < len(st["hist"]) else mric[n]
                continue
            if hit[n] or per[n] is None:
                val[n] = d.kern[n]([val[s] for s in src])
        for n, (ts, vs) in logs.items():
            if per[n] is None or hit[n]:
                ts.append(k * base)
                vs.append(val[n])
        for n in d.delays:
            if hit[n]:
                q = state[n]
                q.popleft()
                q.append(val[d.src[n][0]])
    return logs


def run_diagnostics(d, inputs, t_stop, record):
    """run() that also counts, per block, the values that left a quantisation point's type -- wrapped or saturated --
    with the first time (seconds) of each, and every block's output range: the single-rate diagnostics
    (Design.run_diagnostics, the error reporting contract) for multirate designs. A CIC filter's integrator and section wraps are
    its design (modular arithmetic), not events, like a counter's. Returns (logs, {block: record})."""
    cur = G.CURRENT = {"n": None, "t": 0}
    ev = {}
    # a Saturation's cast into its output type with both limits inside it is not an event
    quiet = d.sat_cast_quiet() if hasattr(d, "sat_cast_quiet") else set()
    EMPTY = {"wraps": 0, "saturations": 0, "first_wrap_time": None, "first_saturation_time": None,
             "divisions_by_zero": 0, "first_division_by_zero_time": None}
    orig_ovf, orig_fc, orig_div0 = _ovf, G.fc._overflow, G.fc._div0
    orig_lim, orig_fall = G.fc._lut_fraction_limited, G.fc._lut_falling_term_wrapped

    def note(kind):
        n = cur["n"]
        if n is None or d.btype[n] in ("CICDecimation", "CICInterpolation") or n in quiet:
            return
        e = ev.setdefault(n, dict(EMPTY))
        e[kind + "s"] += 1
        if G.fc.LUT_OUTPUT_CAST[0]:
            G._note_output_cast(e, str(cur["t"]), "time")
        elif G.fc.LUT_SILENT_CAST[0]:
            e["silent_cast_wraps"] = e.get("silent_cast_wraps", 0) + 1
        elif G.fc.LUT_PRESS_CAST[0]:
            k_ = G.fc.LUT_PRESS_CAST[0]
            e[k_] = e.get(k_, 0) + 1
            e.setdefault("first_" + k_ + "_time", str(cur["t"]))
        if e["first_%s_time" % kind] is None:
            e["first_%s_time" % kind] = str(cur["t"])

    def ovf(v, t, sat):
        s_, w_, _ = t
        lo, hi = (-(1 << (w_ - 1)), (1 << (w_ - 1)) - 1) if s_ else (0, (1 << w_) - 1)
        if not lo <= v <= hi:
            note("saturation" if sat else "wrap")
        return orig_ovf(v, t, sat)

    def fc_overflow(n_, s_, wl, om):
        lo, hi = (-(1 << (wl - 1)), (1 << (wl - 1)) - 1) if s_ else (0, (1 << wl) - 1)
        if not lo <= n_ <= hi:
            note("saturation" if om == "Saturate" else "wrap")
        return orig_fc(n_, s_, wl, om)

    def div0(*a, **k):
        n = cur["n"]
        if n is not None:
            e = ev.setdefault(n, dict(EMPTY))
            e["divisions_by_zero"] += 1
            if e["first_division_by_zero_time"] is None:
                e["first_division_by_zero_time"] = str(cur["t"])
        return orig_div0(*a, **k)

    def limited():
        if cur["n"] is not None:
            G._note_fraction_limited(ev.setdefault(cur["n"], dict(EMPTY)), 1, str(cur["t"]), "time")

    def falling():
        if cur["n"] is not None:
            G._note_falling_term(ev.setdefault(cur["n"], dict(EMPTY)), str(cur["t"]), "time")
    names = [n for n in d.order if d.btype[n] not in ("Inport", "Outport")]
    wanted = list(dict.fromkeys(list(record) + names))
    g = globals()
    g["_ovf"], G.fc._overflow, G.fc._div0 = ovf, fc_overflow, div0
    G.fc._lut_fraction_limited, G.fc._lut_falling_term_wrapped = limited, falling
    try:
        logs = run(d, inputs, t_stop, wanted, hook=cur)
    finally:
        g["_ovf"], G.fc._overflow, G.fc._div0 = orig_ovf, orig_fc, orig_div0
        G.fc._lut_fraction_limited, G.fc._lut_falling_term_wrapped = orig_lim, orig_fall
    out = {}
    for n in names:
        e = dict(ev.get(n, EMPTY))
        t = d.otype.get(n)
        vs = logs[n][1]
        e["type"] = d.type_str(n)
        if vs and isinstance(t, tuple):
            e.update(min=float(Fraction(min(vs)) / 2 ** t[2]), max=float(Fraction(max(vs)) / 2 ** t[2]),
                     stored_min=min(vs), stored_max=max(vs))
        elif vs:
            e.update(min=min(vs), max=max(vs))
        out[n] = e
    return {n: logs[n] for n in record}, out


def d_steps(n):
    return n
