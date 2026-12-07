"""DSP HDL Toolbox NCO (dsphdlsigops2/NCO; dsphdlsrcs2/NCO is a library link to it), with the phase increment
from the dialog or from an input port. Python path only.

Behaviour (every recorded step):
- phase accumulator, AccumulatorWL bits, wraps; it starts at 0 and adds the increment once per step
- the phase is quantised by dropping the low AccumulatorWL - NumQuantizerAccumulatorBits bits (q, Q bits)
- the output is round-to-nearest(sin(2 pi q / 2^Q) * 2^14) (cos likewise) in sfix16_En14
- the output for the phase after k increments appears at step k + 6, valid high from step 6; before that 0
- the increment from the dialog (PhaseIncrementSource Property), or from an input port (int16, accumulator 16 bits):
  the phase at output step t is the sum of the increments of steps 0 .. t - 7

- the accumulator advances only on valid samples (gaps), PhaseOffset is added to the accumulator before the
  quantiser, output fixdt(1, WL, WL - 2) for WL 12 / 16 / 18: round-half-up(sin * 2^FL).
Dither, LUT compression, the phase output, phase offsets and the reset port are answered in the further settings
listed below.

Refused (not recorded): every parameter value outside the settings listed in this module (frame size, accumulator /
quantiser / output types outside the recorded sets), Q > AccumulatorWL, increment-port types outside the verified
ones, and valid gaps outside the settings that list them."""
import math

DEFAULTS = {"PhaseIncrementSource": "Property", "PhaseIncrement": "100", "Frequency": "510", "FreqResolution": "0.05",
            "SamplingFreq": "4000", "PhaseOffsetSource": "Property", "PhaseOffset": "0", "PhaseOffsetR": "pi/3",
            "DitherSource": "None", "NumDitherBits": "4", "SamplesPerFrame": "1", "LUTCompress": "off",
            "ResetAction": "off", "Waveform": "Sine", "PhasePort": "off", "RoundingMethod": "Floor",
            "OverflowAction": "Wrap", "AccumulatorDataType": "Binary point scaling", "AccumulatorSigned": "yes",
            "AccumulatorWL": "16", "AccumulatorFL": "0", "PhaseQuantization": "on", "NumQuantizerAccumulatorBits": "12",
            "OutputDataType": "Binary point scaling", "OutputSigned": "yes", "OutputWL": "16", "OutputFL": "14",
            "SimulateUsing": "Code generation"}
# the parameters the recorded models vary; every other one must keep the value above
FREE = {"PhaseIncrementSource": ("Property", "Input port"), "PhaseIncrement": None,
        # the quantised phase as an output, the phase offset from an input port
        "PhasePort": ("off", "on"), "PhaseOffsetSource": ("Property", "Input port"),
        # the accumulator reset port
        "ResetAction": ("off", "on"),
        # dither from the block's own PN generator
        "DitherSource": ("None", "Property"),
        "Waveform": ("Sine", "Cosine", "Sine and cosine", "Complex exponential"), "AccumulatorWL": None,
        # the compressed table, in the verified settings only (see lut_value)
        "LUTCompress": ("off", "on"),
        "NumQuantizerAccumulatorBits": None, "SimulateUsing": ("Code generation", "Interpreted execution"),
        # phase offset from the dialog, output types 18/16, 12/10
        "PhaseOffset": None, "OutputWL": None, "OutputFL": None,
        # unused by the recorded configuration (dither off, increment from the dialog / port)
        "Frequency": None, "FreqResolution": None, "SamplingFreq": None, "NumDitherBits": None, "PhaseOffsetR": None}
WAVE_PORTS = {"Sine": ["sin"], "Cosine": ["cos"], "Sine and cosine": ["sin", "cos"], "Complex exponential": ["cplx"]}
LATENCY = 6
# the phase increment port: (port type, AccumulatorWL, NumQuantizerAccumulatorBits) verified (int16
# 16/12; int8, uint16 (also ufix16, compiled uint16), int32 32/12 and 32/16, int16 and uint16 into
# a 20-bit accumulator). The increment is the port's value (signed ports sign-extended), added modulo 2^AccumulatorWL
# on valid samples; valid gaps recorded with int16 16/12 only
INC_PORTS = {((1, 16, 0), 16, 12), ((1, 8, 0), 16, 12), ((0, 16, 0), 16, 12), ((1, 32, 0), 32, 12),
             ((1, 32, 0), 32, 16), ((1, 16, 0), 20, 12), ((0, 16, 0), 20, 12)}
INC_PORT_GAPS = {((1, 16, 0), 16, 12)}
# (Waveform, OutputWL, OutputFL, PhasePort) recorded with an increment port: every combination above with the
# defaults, and per combination the further settings below
INC_PORT_SETTINGS_ALL = {("Sine and cosine", 16, 14, "off")}
INC_PORT_SETTINGS = {((1, 16, 0), 16, 12): {("Sine", 16, 14, "off")},
                     ((1, 8, 0), 16, 12): {("Sine and cosine", 12, 10, "off"), ("Sine and cosine", 18, 16, "off"),
                                           ("Sine", 16, 14, "off"), ("Cosine", 16, 14, "off"),
                                           ("Complex exponential", 16, 14, "off")},
                     ((1, 32, 0), 32, 12): {("Sine and cosine", 16, 14, "on")},
                     ((0, 16, 0), 20, 12): {("Sine", 16, 14, "off")}}
# the recorded values
ACC_WLS = (12, 16, 20, 24, 32)
QUANT_BITS = (8, 10, 12, 14, 16, 18)
OUTPUT_TYPES = ((12, 10), (16, 14), (18, 16))
# LUTCompress off: output types with more integer bits,
# accumulators 16 / 24, dither none or 4 bits, every waveform -- accepted in either setting
KP_OUT_TYPES = ((16, 10), (16, 8), (12, 4), (20, 12), (16, 14), (8, 2))
# with the increment from the dialog, dither off, no phase offset
# port and no reset port (the swept setting) -- AccumulatorWL 8 .. 64, NumQuantizerAccumulatorBits 4 .. 18 and not
# above AccumulatorWL (Simulink refuses more than 19: dsphdl:NCO:NumQuantAccumBitsTooLarge; more than the accumulator:
# dsphdl:NCO:accWordLenNotGtQuanWordLen), outputs fixdt(1, WL, FL) with WL 8 .. 32, FL >= 6, WL - FL 1 .. 4 (recorded
# 8/6 .. 32/30). The output saturates symmetrically to +-(2^(WL-1) - 1) (FL = WL - 1: sin -1 gives -32767 in 16/15).
# AccumulatorWL 6, 7 and 65, NumQuantizerAccumulatorBits 19 recorded equal beyond the recorded sweep
SWEPT_ACC, SWEPT_Q, SWEPT_OUT_WL, SWEPT_OUT_FL_MIN, SWEPT_OUT_IBITS = (6, 65), (4, 19), (8, 32), 6, (1, 4)
# exactly one of dither (NumDitherBits 1 / 4 / 6 / 8), a phase increment port,
# the phase output, a phase offset (dialog value or a ufix(AccumulatorWL) port) on, no reset port -- AccumulatorWL
# 8 .. 48, quantisers 6 .. 16 (not above the accumulator), the output envelope above; increment ports int8 / 16 /
# 32 and uint16 not wider than the accumulator, or the accumulator's own width (signed or unsigned); valid gaps too
ONEFEAT_ACC, ONEFEAT_Q, ONEFEAT_DITHER = (8, 48), (6, 16), (1, 4, 6, 8)
ONEFEAT_INC = {(1, 8, 0), (1, 16, 0), (1, 32, 0), (0, 16, 0)}
# no dither / reset / phase offset
# (port or dialog value), code generation, valid always 1; AccumulatorWL 16 / 24 / 32, NumQuantizerAccumulatorBits
# 8 / 12 / 16 and below the accumulator, every waveform, the increment from the dialog or a ufix(AccumulatorWL) port,
# the phase output off / on, LUTCompress off / on, outputs fixdt(1, WL, FL) of NC_OUT_TYPES
NC_ACC, NC_Q = (16, 24, 32), (8, 12, 16)
NC_OUT_TYPES = ((8, 7), (12, 10), (12, 7), (16, 15), (16, 13), (16, 11), (16, 10), (16, 8), (18, 16), (18, 12),
                (24, 20), (24, 16))


def signed_sine_increment(p):
    """Raw S16 phase increments and valid gaps for the uncompressed 16/14 sine output."""
    active = {"PhaseIncrementSource": "Input port", "AccumulatorWL": "16", "Waveform": "Sine",
              "PhaseOffsetSource": "Property", "PhaseOffset": "0",
              "PhasePort": "off", "ResetAction": "off", "LUTCompress": "off", "OutputWL": "16",
              "OutputFL": "14", "SimulateUsing": "Code generation", "RoundingMethod": "Floor"}
    recorded_dither = p.get("DitherSource") == "None" or (
        p.get("DitherSource") == "Property" and p.get("NumDitherBits") == "4")
    return recorded_dither and p.get("NumQuantizerAccumulatorBits") in ("10", "11", "12") and all(
        p.get(key) == value for key, value in active.items())


def nc_setting(p, a, q, wl, fl):
    """whether the NCO's settings lie in the NC_* domain above (the increment port's type is
    checked by the kernel: ufix(AccumulatorWL) only)"""
    return (p.get("DitherSource") == "None" and p.get("ResetAction") == "off"
            and p.get("PhaseOffsetSource") == "Property" and p.get("PhaseOffset", "0").strip() in ("0", "0.0")
            and p.get("SimulateUsing") == "Code generation" and a in NC_ACC and q in NC_Q and q < a
            and (wl, fl) in NC_OUT_TYPES)


def onefeat_setting(p):
    """whether the NCO's settings are in the one-feature domain (one feature on at a time)"""
    off_dialog = p.get("PhaseOffsetSource") == "Property" and str(p.get("PhaseOffset", "0")).strip() not in ("0", "0.0")
    dither = p.get("DitherSource") == "Property"
    feats = [dither, p["PhaseIncrementSource"] == "Input port", p.get("PhasePort") == "on",
             p.get("PhaseOffsetSource") == "Input port", off_dialog]
    if sum(feats) != 1 or p.get("ResetAction", "off") != "off":
        return False
    if dither:
        try:
            return int(str(p.get("NumDitherBits", "4")).strip()) in ONEFEAT_DITHER
        except ValueError:
            return False
    return True


def onefeat_inc_ok(t, a):
    """an increment port type verified with an a-bit accumulator in the one-feature domain"""
    return isinstance(t, tuple) and t[2] == 0 and ((t in ONEFEAT_INC and t[1] <= a) or t[1] == a)
# the dither is one PN bit stream, s(n) = s(n-1) ^ s(n-2) ^ s(n-5) ^ s(n-19), started
# from 1 followed by 18 zeros; each sample takes the next NumDitherBits bits (first bit most significant) and adds
# them to the accumulator before quantisation -- the accumulator itself does not keep them; the
# generator advances on valid samples only
DITHER_TAPS = (1, 2, 5, 19)
DITHER_SEED = (1,) + (0,) * 18
DITHER_BITS = (1, 4, 6)


class _Pn:
    def __init__(self):
        self.bits = list(DITHER_SEED)
        self.pos = 0

    def take(self, nb):
        while len(self.bits) < self.pos + nb:
            k = len(self.bits)
            x = 0
            for i in DITHER_TAPS:
                x ^= self.bits[k - i]
            self.bits.append(x)
        v = 0
        for b in self.bits[self.pos:self.pos + nb]:
            v = (v << 1) | b
        self.pos += nb
        if self.pos > 4096:   # keep the list short: only the last 19 bits feed the recurrence
            del self.bits[:self.pos - 19]
            self.pos = 19
        return v


# Further settings in which every output step and compiled type equals the rules above (phase accumulator, dither
# PN stream, plain or compressed table, latency 6); each set is sampled jointly over its axes:
# - 'lutc': LUTCompress on, no dither / phase output / reset / offset, code generation; quantiser
#   10 / 12 / 14 / 16 / 18 (every (q, WL, WL - FL) triple of the axes below), outputs fixdt(1, WL, FL) with WL
#   10 / 14 / 20 / 32 and WL - FL 1 / 2 / 4, AccumulatorWL 16 .. 48 above q, every
#   waveform, the increment from the dialog or a ufix(AccumulatorWL) port (valid always 1 with the port)
# - 'lutc_nl1': the (q, output) pairs of L116_M_OUT in the same setting with any AccumulatorWL 16 .. 48 -- the
#   table does not depend on the accumulator
# - 'multi': exactly two of a phase increment port, dither, the phase output, LUTCompress off;
#   AccumulatorWL 16 / 20 / 24 / 32 / 40 / 48, quantiser 8 / 12 / 16 below it, NumDitherBits 1 / 2 / 4 / 5 / 8,
#   ports int16 / uint16 / int32 (accumulators of 32 bits or more) / ufix(AccumulatorWL), the six outputs of L116_G4_OUT,
#   every waveform, valid gaps too
# - 'q19': exactly one feature (a ufix(AccumulatorWL) increment port, 4 dither bits or the phase
#   output), quantiser 16 .. 19, AccumulatorWL 20 / 24 / 32 / 48, outputs 16/14, 18/16, 24/22, Sine / Sine and
#   cosine, valid always 1
# - 'wide': an increment port wider than the accumulator -- int32 / uint32 / sfix(AccumulatorWL + 8)
#   into 16 / 20 / 24 / 28 bits, quantiser 12, Sine and cosine 16/14, the phase output off / on, valid always 1: the
#   port's value (signed ports sign-extended) is added modulo 2^AccumulatorWL
# Simulink errors in these settings: quantiser above 19 with LUTCompress off, quantiser
# above the accumulator, NumDitherBits 0 (SetPropGeneralError), an increment port with fraction bits.
# Still refused: LUTCompress on with quantiser 20 (its compressed table differs from
# lut_value: a 4-bit fine word, not fine_wl), LUTCompress with 'Interpreted execution', three features at once,
# dither with a reset and a phase offset port, a double increment port (the engine has no double signals).
L116_G3_Q, L116_G3_WL, L116_G3_IBITS, L116_ACC_RANGE = (10, 12, 14, 16, 18), (10, 14, 20, 32), (1, 2, 4), (16, 48)
L116_M_OUT, L116_M_WAVES = ((16, 14), (12, 10), (16, 10), (18, 16)), ("Sine", "Complex exponential", "Sine and cosine")
L116_G4_ACC, L116_G4_Q, L116_G4_NB = (16, 20, 24, 32, 40, 48), (8, 12, 16), (1, 2, 4, 5, 8)
L116_G4_OUT = ((16, 15), (24, 22), (16, 14), (18, 16), (20, 18), (14, 12))
L116_G5_ACC, L116_G5_Q, L116_G5_OUT = (20, 24, 32, 48), (16, 17, 18, 19), ((16, 14), (18, 16), (24, 22))
L116_G5_WAVES = ("Sine", "Sine and cosine")
L116_G6_ACC = (16, 20, 24, 28)
# the settings whose increment-port designs may have valid gaps. Not 'np1': on the INC_PORTS tuples the one-feature
# rule (gaps on every type) and INC_PORT_GAPS (int16 16/12, Sine
# and cosine only) disagree -- opened only where they agree, valid always 1
L116_GAPS = ("multi",)
Q_MAX = 19   # more quantiser bits stop Simulink (NumQuantAccumBitsTooLarge)
# LUTCompress on, every design equal to lut_value with fine_drop:
# - 'lutc138': no dither / phase output / reset / offset, code generation, SamplesPerFrame 1, the increment from the
#   dialog or a ufix(AccumulatorWL) port (valid always 1), every waveform; the (q, WL, FL) triples of L138_TRIPLES (odd
#   quantisers 5 .. 21, q 20 / 21, odd output word lengths at q 12 / 16, 7/5, 33/31, 40/38) -- the triples only,
#   not the ranges between them: the fit is pinned per triple (q 5 / 7 keep two fine words at 16/14 that differ at
#   other outputs); AccumulatorWL 16 .. 48 above q (the table does not depend on it) or 56
# - 'lutc138f': one feature at a time with Sine and cosine, AccumulatorWL 32 and quantiser 12 / 16 into
#   16/14 or 18/16: dither (NumDitherBits 1 / 4 / 8), the phase output, a dialog phase offset, a ufix32 phase offset
#   port, the reset port, Interpreted execution, a ufix32 / int32 increment port, an int16 increment port into a
#   16-bit accumulator with quantiser 12; and the pairs at q 16 into 16/14 with 4 dither bits (dither + the
#   phase output, dither + a ufix32 increment port); dither with 3 bits at q 19 into 16/14; valid always 1
# 'lutc138' also takes, besides every triple of L139_TRIPLES, any output in the verified box of its quantiser
# (L139_SPAN: WL and WL - FL ranges, the smallest FL, and only the WL residues mod 4 whose fine word is pinned at that
# quantiser -- ceil(WL / 4) and floor(WL / 4) agree at WL = 0 mod 4, so a residue not pinned stays refused);
# accumulators 16 .. 48 above q or 50 / 56 / 64; 'lutc138f' adds dither (4 bits) and the phase output at the odd
# quantisers of L142_FEAT_ODD_Q, a dialog offset and a ufix32 offset port at q 17, each Sine and cosine into 16/14
# with 32 bits.
# Simulink errors with LUTCompress on: quantiser above 21 (dsphdl:NCO:NumQuantAccumBitsTooLargeC), quantiser 4
# (dsphdl:NCO:QuanWordLenTooShortC), quantiser 6 with code generation (an internal compile error,
# Simulink:cgxe:CompileError). Still refused: SamplesPerFrame 2 (frames are not modelled), and valid gaps outside
# L138_GAPS.
L138_Q_MAX = 21
L138_TRIPLES = frozenset([(5, 16, 14), (7, 16, 14), (8, 17, 15), (20, 16, 14), (21, 16, 14)]
                         + [(q, wl, wl - 2) for q in (9, 11, 13, 15, 17, 19) for wl in (12, 16, 24)]
                         + [(12, wl, wl - 2) for wl in (7, 9, 11, 13, 15, 17, 21, 25, 29, 33, 40)]
                         + [(16, wl, wl - 2) for wl in (9, 11, 13, 15, 17, 21, 25, 29)]
                         + [(20, wl, wl - 2) for wl in (12, 14, 15, 18, 20, 24, 32)])
L138_ACC_EXTRA = (50, 56, 64)
# every verified LUTCompress-on (q, WL, FL) triple without features
L139_TRIPLES = L138_TRIPLES | frozenset(
    [(q, wl, wl - 2) for q in (5, 7) for wl in (9, 12, 20, 24)]
    + [(13, wl, wl - 2) for wl in (14, 18, 20, 32)] + [(21, wl, wl - 2) for wl in (12, 20, 24, 32)]
    + [(17, 16, 15), (17, 16, 13), (17, 16, 12), (17, 20, 16), (9, 10, 8), (9, 18, 16), (9, 16, 12), (9, 32, 30),
       (20, 16, 15), (20, 16, 13), (20, 20, 16)])
# the verified box per quantiser, LUTCompress on without features:
# q -> (WL min, WL max, WL - FL min, WL - FL max, FL min, FL max,
# the WL residues mod 4 pinned by a design whose fine word only one PF fits)
L139_SPAN = {
    5: (9, 24, 1, 4, 7, 22, (0, 1, 2, 3)), 7: (9, 24, 1, 4, 7, 22, (0, 1, 2, 3)), 8: (8, 24, 1, 8, 7, 20, (0, 1, 2)),
    9: (10, 32, 1, 4, 8, 30, (0, 1, 2, 3)), 10: (10, 32, 1, 4, 6, 31, (0, 2)),
    11: (12, 24, 1, 4, 10, 22, (0, 1, 2, 3)), 12: (7, 40, 1, 8, 2, 38, (0, 1, 2, 3)),
    13: (12, 32, 1, 4, 10, 30, (0, 1, 2, 3)), 14: (10, 32, 1, 4, 6, 31, (0, 2)),
    15: (12, 24, 1, 4, 10, 22, (0, 1, 2, 3)), 16: (8, 32, 1, 8, 6, 31, (0, 1, 2, 3)),
    17: (12, 24, 1, 4, 10, 22, (0, 1, 2, 3)), 18: (10, 32, 1, 4, 6, 31, (0, 2)),
    19: (12, 24, 1, 4, 10, 22, (0, 1, 2, 3)), 20: (12, 32, 1, 4, 10, 30, (0, 2, 3)),
    21: (12, 32, 1, 4, 10, 30, (0, 1, 2, 3))}
# the features verified at further quantisers:
# (feature, q); Sine and cosine, A 32, 16/14, 4 dither bits
L142_FEAT_ODD_Q = (9, 11, 13, 15, 17, 19, 21)
L139_FEAT_Q = frozenset([("dither", q) for q in L142_FEAT_ODD_Q] + [("phase", q) for q in L142_FEAT_ODD_Q]
                        + [("offset", 17), ("offport", 17)])


def l139_in_span(q, wl, fl):
    """whether a LUTCompress-on output fixdt(1, wl, fl) at quantiser q lies in the recorded span (L139_TRIPLES or
    L139_SPAN)"""
    if (q, wl, fl) in L139_TRIPLES:
        return True
    sp = L139_SPAN.get(q)
    return bool(sp) and sp[0] <= wl <= sp[1] and sp[2] <= wl - fl <= sp[3] and sp[4] <= fl <= sp[5] and \
        wl % 4 in sp[6]


def l139_span_q_text(q, wl, fl, a):
    """what was recorded at quantiser q without features, for a refusal; and where this design falls outside"""
    trips = sorted((w, f) for qq, w, f in L139_TRIPLES if qq == q)
    sp = L139_SPAN.get(q)
    if sp is None:
        return ("Quantiser %d was not recorded with LUTCompress 'on' (recorded: %s)."
                % (q, ", ".join(map(str, sorted(L139_SPAN)))))
    w0, w1, i0, i1, f0, f1, res = sp
    why = []
    if not w0 <= wl <= w1:
        why.append("WL %d is outside %d .. %d" % (wl, w0, w1))
    elif wl % 4 not in res:
        why.append("WL %d is %d mod 4, and the fine word for that residue is not verified at this quantiser"
                   % (wl, wl % 4))
    if not i0 <= wl - fl <= i1:
        why.append("WL - FL %d is outside %d .. %d" % (wl - fl, i0, i1))
    if not f0 <= fl <= f1:
        why.append("FL %d is outside %d .. %d" % (fl, f0, f1))
    if not (16 <= a <= 48 or a in L138_ACC_EXTRA) or a <= q:
        why.append("AccumulatorWL %d is neither 16 .. 48 (above the quantiser) nor one of %s"
                   % (a, ", ".join(map(str, L138_ACC_EXTRA))))
    return ("Recorded at quantiser %d without features (no dither / phase output / reset / offset, code generation, "
            "SamplesPerFrame 1, the increment from the dialog or a ufix(AccumulatorWL) port): outputs with WL %d .. "
            "%d where WL mod 4 is in {%s}, WL - FL %d .. %d, FL %d .. %d; besides those the triples %s; AccumulatorWL "
            "16 .. 48 above the quantiser, %s. This one: %s." % (
                q, w0, w1, ", ".join(map(str, res)), i0, i1, f0, f1,
                ", ".join("%d/%d" % t for t in trips if not (w0 <= t[0] <= w1 and t[0] % 4 in res and i0 <= t[0] - t[1]
                                                             <= i1 and f0 <= t[1] <= f1)) or "none",
                ", ".join(map(str, L138_ACC_EXTRA)), "; ".join(why) or "the settings (a feature or the port's type)"))


def l139_span_text():
    return "; ".join("q %d: WL %d .. %d with WL mod 4 in {%s}, WL - FL %d .. %d, FL %d .. %d" % (
        q, a, b, ", ".join(map(str, r)), i, j, f, g) for q, (a, b, i, j, f, g, r) in sorted(L139_SPAN.items()))
L138_FEAT_QOUT = frozenset((q, wl, fl) for q in (12, 16) for wl, fl in ((16, 14), (18, 16)))
L138_FEAT_NB = (1, 4, 8)
# LUTCompress on with valid gaps: verified only with a ufix32 increment port into a 32-bit accumulator, Sine and cosine,
# no other feature, at quantiser 12 into 18/16 and 16 into 16/14;
# every other LUTCompress-on setting has valid always 1
L138_GAPS = frozenset([(12, 18, 16), (16, 16, 14)])


def l138_features(p):
    """the feature names of the NCO's settings (None for a frame size other than 1)"""
    if str(p.get("SamplesPerFrame", "1")).strip() != "1":
        return None
    f = set()
    if p.get("DitherSource") == "Property":
        f.add("dither")
    if p.get("PhasePort") == "on":
        f.add("phase")
    if p.get("PhaseIncrementSource") == "Input port":
        f.add("inc")
    if p.get("PhaseOffsetSource") == "Input port":
        f.add("offport")
    elif str(p.get("PhaseOffset", "0")).strip() not in ("0", "0.0"):
        f.add("offset")
    if p.get("ResetAction") == "on":
        f.add("reset")
    if p.get("SimulateUsing") != "Code generation":
        f.add("interp" if p.get("SimulateUsing") == "Interpreted execution" else "other")
    return frozenset(f)


def l138_feat_setting(p, a, q, wl, fl):
    """whether the NCO (LUTCompress on) lies in 'lutc138f' (see above; the increment port's type: l138_port_ok)"""
    f = l138_features(p)
    if not f or p.get("Waveform") != "Sine and cosine" or p.get("LUTCompress") != "on":
        return False
    try:
        nb = int(str(p.get("NumDitherBits", "4")).strip())
    except ValueError:
        return False
    if len(f) == 1:
        (g,) = f
        if (g, q) in L139_FEAT_Q and a == 32 and (wl, fl) == (16, 14) and (g != "dither" or nb == 4):
            return True
        if g == "dither":
            return (a == 32 and (q, wl, fl) in L138_FEAT_QOUT and nb in L138_FEAT_NB) or \
                (a == 32 and (q, wl, fl) == (19, 16, 14) and nb == 3)
        if g == "inc" and a == 16:
            return (q, wl, fl) == (12, 16, 14)
        return g in ("phase", "offset", "offport", "reset", "interp", "inc") and a == 32 and (q, wl, fl) in L138_FEAT_QOUT
    if f in (frozenset(("dither", "phase")), frozenset(("dither", "inc"))):
        return a == 32 and (q, wl, fl) == (16, 16, 14) and nb == 4
    return False


def l138_port_ok(p, t, a, q):
    """the increment port types recorded in 'lutc138f': ufix32 / int32 into 32 bits (ufix32 only with dither), int16
    into 16 bits with quantiser 12"""
    if not isinstance(t, tuple) or t[2] != 0:
        return False
    if a == 32:
        return t == (0, 32, 0) or (t == (1, 32, 0) and p.get("DitherSource") != "Property")
    return a == 16 and q == 12 and t == (1, 16, 0) and p.get("DitherSource") != "Property"


def _l116_base(p):
    return (p.get("ResetAction") == "off" and p.get("PhaseOffsetSource") == "Property"
            and str(p.get("PhaseOffset", "0")).strip() in ("0", "0.0") and p.get("SimulateUsing") == "Code generation"
            and str(p.get("SamplesPerFrame", "1")).strip() == "1")


def l116_tags(p, a, q, wl, fl):
    """the further settings (see above) the NCO's parameters lie in; the increment port's type is checked by
    l116_port_ok"""
    if p.get("LUTCompress") == "on" and l138_feat_setting(p, a, q, wl, fl):
        return {"lutc138f"}
    if not _l116_base(p):
        return set()
    inc_port = p.get("PhaseIncrementSource") == "Input port"
    dith = p.get("DitherSource") == "Property"
    ph = p.get("PhasePort") == "on"
    wave = p.get("Waveform")
    try:
        nb = int(str(p.get("NumDitherBits", "4")).strip())
    except ValueError:
        return set()
    tags = set()
    if p.get("LUTCompress") == "on":
        if not dith and not ph and L116_ACC_RANGE[0] <= a <= L116_ACC_RANGE[1] and q < a:
            if q in L116_G3_Q and wl in L116_G3_WL and wl - fl in L116_G3_IBITS:
                tags.add("lutc")
            if (q in NC_Q and (wl, fl) in NC_OUT_TYPES) or (q in NC_Q and (wl, fl) in L116_M_OUT and wave in
                                                            L116_M_WAVES):
                tags.add("lutc_nl1")
        if not dith and not ph and q < a and l139_in_span(q, wl, fl) and \
                (L116_ACC_RANGE[0] <= a <= L116_ACC_RANGE[1] or a in L138_ACC_EXTRA):
            tags.add("lutc138")
        return tags
    if p.get("LUTCompress") != "off":
        return tags
    nfeat = int(inc_port) + int(dith) + int(ph)
    if nfeat == 2 and a in L116_G4_ACC and q in L116_G4_Q and q < a and (not dith or nb in L116_G4_NB) and \
            (wl, fl) in L116_G4_OUT:
        tags.add("multi")
    if nfeat == 1 and a in L116_G5_ACC and q in L116_G5_Q and (wl, fl) in L116_G5_OUT and wave in L116_G5_WAVES and \
            (not dith or nb == 4):
        tags.add("q19")
    if inc_port and not dith and a in L116_G6_ACC and q == 12 and wave == "Sine and cosine" and (wl, fl) == (16, 14):
        tags.add("wide")
    return tags


def l116_port_ok(tag, t, a):
    """the increment port types verified in one of those settings"""
    if not isinstance(t, tuple) or t[2] != 0:
        return False
    if tag in ("lutc", "lutc_nl1", "q19", "lutc138"):
        return t == (0, a, 0)
    if tag == "multi":
        return t in ((1, 16, 0), (0, 16, 0), (0, a, 0)) or (t == (1, 32, 0) and a >= 32)
    if tag == "wide":
        return t in ((1, 32, 0), (0, 32, 0), (1, a + 8, 0))
    return False


def _l116_port_tags(p, a, q, t, wl, fl):
    """the further settings, and the single-feature configurations ('np1': the one-feature setting and port rule, also
    on the port tuples of INC_PORTS, beyond the narrower INC_PORT_SETTINGS), accepting increment port t"""
    ok = [tg for tg in sorted(l116_tags(p, a, q, wl, fl))
          if (l138_port_ok(p, t, a, q) if tg == "lutc138f" else l116_port_ok(tg, t, a))]
    if onefeat_setting(p) and onefeat_inc_ok(t, a) and p.get("PhaseIncrementSource") == "Input port" and \
            ONEFEAT_ACC[0] <= a <= ONEFEAT_ACC[1] and ONEFEAT_Q[0] <= q <= min(ONEFEAT_Q[1], a) and \
            p.get("LUTCompress") == "off" and _l116_base(p) and SWEPT_OUT_WL[0] <= wl <= SWEPT_OUT_WL[1] and \
            fl >= SWEPT_OUT_FL_MIN and SWEPT_OUT_IBITS[0] <= wl - fl <= SWEPT_OUT_IBITS[1]:
        ok.append("np1")
    return ok


def _params_116(b, where):
    """params() for a design the earlier domains refuse: Simulink's known errors, then the further settings
    (l116_tags); None when neither applies (the earlier refusal stands)"""
    import parameter_bounds as _lb
    p = _read(b, where)

    def num(k):
        try:
            return _lb.pint(p[k], where + "." + k)
        except Exception:   # noqa: BLE001 -- the earlier refusal reports it
            return None
    a, q, wl, fl = num("AccumulatorWL"), num("NumQuantizerAccumulatorBits"), num("OutputWL"), num("OutputFL")
    if None in (a, q, wl, fl):
        return None
    if p.get("DitherSource") == "Property":
        nb = num("NumDitherBits")
        if nb is not None and nb < 1:
            _refuse(where + ".NumDitherBits", ('NumDitherBits=%d: Simulink rejects it when the parameter '
                'is set (SystemBlock:MATLABSystem:SetPropGeneralError)') % nb, "BAD_PARAM")
    if p.get("LUTCompress") == "off" and q > Q_MAX:
        _refuse(where + ".NumQuantizerAccumulatorBits", ("NumQuantizerAccumulatorBits=%d with LUTCompress 'off': Simulink "
            'rejects more than %d '
            '(SystemBlock:MATLABSystem:MethodInvokeErrorWithStack; dsphdl:NCO:NumQuantAccumBitsTooLarge)')
                % (q, Q_MAX), "BAD_PARAM")
    if q > a:
        _refuse(where + ".NumQuantizerAccumulatorBits", ('more quantiser bits (%d) than accumulator bits (%d): '
            'Simulink refuses it (dsphdl:NCO:accWordLenNotGtQuanWordLen)') % (q, a), "BAD_PARAM")
    if p.get("LUTCompress") == "on":
        # Simulink's errors with LUTCompress on
        if q > L138_Q_MAX:
            _refuse(where + ".NumQuantizerAccumulatorBits", "NumQuantizerAccumulatorBits=%d with LUTCompress 'on': "
                    "Simulink rejects it; with LUT compression it accepts at most %d quantiser bits "
                    "(SystemBlock:MATLABSystem:MethodInvokeErrorWithStack; dsphdl:NCO:NumQuantAccumBitsTooLargeC"
                    ")" % (q, L138_Q_MAX), "BAD_PARAM")
        if q == 4:
            _refuse(where + ".NumQuantizerAccumulatorBits", "NumQuantizerAccumulatorBits=4 with LUTCompress 'on': "
                    "Simulink rejects it; with LUT compression it needs more than 4 quantiser bits "
                    "(dsphdl:NCO:QuanWordLenTooShortC)", "BAD_PARAM")
        if q == 6 and p.get("SimulateUsing") == "Code generation":
            _refuse(where + ".NumQuantizerAccumulatorBits", "NumQuantizerAccumulatorBits=6 with LUTCompress 'on': "
                    "Simulink reports a compile error at this phase width when it builds the block for code "
                    "generation (Simulink:cgxe:CompileError; SystemBlock:MATLABSystem:UncategorizedError in BITSHIFT)", "BAD_PARAM")
    if not l116_tags(p, a, q, wl, fl):
        feats = l138_features(p)
        plain = feats is not None and feats <= {"inc"} and p.get("DitherSource") == "None" and \
            p.get("PhasePort") == "off"
        if p.get("LUTCompress") == "on" and (q % 2 or q < 8 or q > 18 or plain):
            # (the reason names what was recorded at this quantiser, also at even ones)
            _refuse(where + ".NumQuantizerAccumulatorBits", "LUTCompress 'on' with NumQuantizerAccumulatorBits %d, "
                    "output fixdt(1,%d,%d), AccumulatorWL %d and these settings: not recorded. %s Features: at "
                    "quantiser 12 / 16 into 16/14, 18/16 and at 9 / 11 / 13 / 15 / 17 / 19 / 21 into 16/14 (dither 4 "
                    "bits, the phase output; a dialog offset and an offset port at 17), Sine and cosine, "
                    "AccumulatorWL 32; not supported"
                    % (q, wl, fl, a, l139_span_q_text(q, wl, fl, a)))
        nfeat = sum((p.get("PhaseIncrementSource") == "Input port", p.get("DitherSource") == "Property",
                     p.get("PhasePort") == "on", p.get("ResetAction") == "on", p.get("PhaseOffsetSource") == "Input port"))
        if nfeat >= 3 and p.get("LUTCompress") == "off":
            # Simulink runs them, but they are not verified here
            _refuse(where, ('three or more of the phase increment port, dither, the phase '
                'output, the reset port and the phase offset port at once: '
                'not supported (two at a time are supported)'))
        return None
    tags = l116_tags(p, a, q, wl, fl)
    if tags & {"lutc138", "lutc138f"}:
        # (lutc138 / lutc138f) quantisers 5 .. 21, outputs 7 .. 40 bits with 2 .. 38 fraction bits, accumulators up to
        # 64, dialog offsets (lutc138f)
        bounds = (("AccumulatorWL", 16, 64), ("NumQuantizerAccumulatorBits", 5, L138_Q_MAX), ("OutputWL", 7, 40),
                  ("OutputFL", 2, 38), ("PhaseOffset", 0, (1 << a) - 1 if "lutc138f" in tags else 0))
    else:
        bounds = (("AccumulatorWL", 16, 48), ("NumQuantizerAccumulatorBits", 8, Q_MAX), ("OutputWL", 8, 32),
                  ("OutputFL", 2, 31), ("PhaseOffset", 0, 0))
    for k, lo, hi in bounds:
        _int(p, k, where, lo, hi)
    if p.get("DitherSource") == "Property":
        _int(p, "NumDitherBits", where, 1, 8)
    inc = None
    if p["PhaseIncrementSource"] == "Property":
        inc = int(float(_int(p, "PhaseIncrement", where, -(1 << 64), 1 << 64)))
    return p, a, q, inc


def out_type(p):
    return (1, int(p["OutputWL"]), int(p["OutputFL"]))


def _refuse(where, msg, code="UNSUPPORTED"):
    from fxgraph_lib import GraphError
    raise GraphError(code, where, msg)


def _int(p, k, where, lo, hi):
    import parameter_bounds
    v = parameter_bounds.pint(p[k], where + "." + k)   # fxnum's parser, not int()
    if not lo <= v <= hi:
        _refuse(where + "." + k, "%s=%d outside the recorded range %d..%d" % (k, v, lo, hi))
    # the value as read here ('2^10' -> 1024) for every later reader (int() of the text crashed)
    p[k] = str(v)
    return v


# LUTCompress on (quantisers 8 / 12 / 16 and outputs 12/10, 16/10, 16/14, 18/16). The q-bit phase is a quadrant (2 bits) and a quarter-wave index x
# (n = q - 2 bits) split A | B | C with A = B = ceil(n / 3) bits and C the rest (q 8 / 10 / 12 / 16: 2|2|2, 3|3|2,
# 4|4|2, 5|5|4); a coarse table holds sin at x - C rounded to nearest at the output fraction, a fine table
# sin(C) * cos(A) (A alone, B dropped) in a signed word of fine_wl(WL) = ceil(WL / 4) + 1 bits at the best precision for its largest
# value (fraction PF, rounded to nearest); their sum is floored to the output fraction. The second and fourth quadrants
# mirror the index as 2^n - x (the peak, x = 0 there, is +-1 saturated as the plain table); the third and fourth negate.


def lutc_split(q, wl):
    """(A bits, C bits, PF) of the compressed table for a q-bit phase into a wl-bit output."""
    n = q - 2
    ab = -(-n // 3)
    cb = n - 2 * ab
    mx = math.sin(math.pi / 2 / (1 << n) * ((1 << cb) - 1))
    # the fine word: ceil(WL / 4) + 1 bits (WL 8 -> 3, 24 -> 7 bits; floor(WL / 3)
    # agrees at WL 12 / 16 / 18 / 20 but is wrong at WL 8 with q 8 and at WL 24), one bit
    # less where fine_drop says so
    return ab, cb, fine_wl(wl) - fine_drop(n, cb) - 1 - (math.floor(math.log2(mx)) + 1)


def fine_drop(n, cb):
    """1 when the fine word loses a bit, else 0: the fine table's largest value sin(h (2^C - 1)) has a mantissa
    (its value over 2^floor(log2 of it)) of 1.5 or more. Under the A = B = ceil(n / 3) split that is C = 1 (q 5 / 7 / 9) and C >= 5
    (q 17, 19, 20, 21): mantissas 1.561 .. 1.571 and 1.522 .. 1.546; C = 2 / 3 / 4 (q 8, 10 .. 16, 18) have 1.177 ..
    1.473 and keep the full word. Every threshold in (1.4726, 1.5217] is the same function on q 5 .. 21."""
    if cb < 1:
        return 0
    v = math.sin(math.pi / 2 / (1 << n) * ((1 << cb) - 1))
    return 1 if v / 2.0 ** math.floor(math.log2(v)) >= 1.5 else 0


def fine_wl(wl):
    """the fine table's word length for a wl-bit output (recorded WL 8, 12, 16, 18, 20, 24)"""
    return -(-wl // 4) + 1


def _lutc_quarter(x, n, wl, fl, pf, ab, cb):
    h = math.pi / 2 / (1 << n)
    c = x & ((1 << cb) - 1)
    a = (x >> (n - ab)) << (n - ab)
    co = math.floor(math.sin(h * (x - c)) * (1 << fl) + 0.5)                      # at 2^-fl
    fi = math.floor(math.sin(h * c) * math.cos(h * a) * (1 << pf) + 0.5)        # at 2^-pf
    # floor(co * 2^-fl + fi * 2^-pf) at 2^-fl, exactly
    if pf >= fl:
        return (co * (1 << (pf - fl)) + fi) >> (pf - fl)
    return co + fi * (1 << (fl - pf))


def lut_value(ph, q, sel, wl, fl, compress=False):
    """The output stored integer of the NCO at quantised phase ph (q bits): round-half-up(sin / cos(2 pi ph / 2^q) *
    2^fl), saturated to +-(2^(wl-1) - 1); with LUTCompress on the compressed table above."""
    top = (1 << (wl - 1)) - 1
    if not compress:
        x = 2 * math.pi * ph / (1 << q)
        v = math.sin(x) if sel == "sin" else math.cos(x)
        # saturated symmetrically, to +-(2^(WL-1) - 1) (with FL = WL - 1, sin -1 gives -32767 in 16/15)
        return max(-top, min(top, math.floor(v * (1 << fl) + 0.5)))
    ab, cb, pf = lutc_split(q, wl)
    n = q - 2
    if sel != "sin":
        ph = (ph + (1 << n)) % (1 << q)
    qd, x = ph >> n, ph & ((1 << n) - 1)
    if qd in (1, 3):
        v = (1 << fl) if x == 0 else _lutc_quarter((1 << n) - x, n, wl, fl, pf, ab, cb)
    else:
        v = _lutc_quarter(x, n, wl, fl, pf, ab, cb)
    if qd >= 2:
        v = -v
    return max(-top, min(top, v))


def _read(b, where):
    """the block's parameters (unknown ones BAD_PARAM, fixed ones at their only recorded value) with the defaults"""
    p = {}
    for k, v in b.items():
        if k == "type":
            continue
        if k not in DEFAULTS:
            _refuse(where + "." + k, "unknown parameter %s for HDLNCO" % k, "BAD_PARAM")
        if not isinstance(v, str):
            _refuse(where + "." + k, "text value required", "BAD_PARAM")
        v = v.strip()
        allowed = FREE.get(k, ())
        if k not in FREE and v != DEFAULTS[k]:
            _refuse(where + "." + k, "%s=%r is not supported (only %r was recorded)" % (k, v, DEFAULTS[k]))
        if allowed and v not in allowed:
            _refuse(where + "." + k, "%s=%r (recorded: %s)" % (k, v, ", ".join(repr(x) for x in allowed)))
        p[k] = v
    for k, v in DEFAULTS.items():
        p.setdefault(k, v)
    if p.get("DitherSource") != "Property":
        # Simulink rejects NumDitherBits 0 when it is set (with dither on); with
        # dither off a value below 1 was never recorded -- refused rather than assumed ignored
        try:
            nb0 = int(str(p.get("NumDitherBits", "4")).strip())
        except ValueError:
            nb0 = None
        if nb0 is not None and nb0 < 1:
            _refuse(where + ".NumDitherBits", "NumDitherBits=%d with DitherSource 'None': not recorded (with dither "
                    "on Simulink rejects it: SystemBlock:MATLABSystem:SetPropGeneralError)" % nb0)
    return p


def params(b, where):
    """(parameters, AccumulatorWL, NumQuantizerAccumulatorBits, the dialog increment or None for the port). The
    earlier domains first; a design they refuse (UNSUPPORTED) is tried against the further settings
    (_params_116), so nothing they answer changes."""
    from fxgraph_lib import GraphError
    try:
        return _params_old(b, where)
    except GraphError as e:
        if e.code != "UNSUPPORTED":
            raise
        r = _params_116(b, where)
        if r is None:
            raise
        return r


def _old_domain(p, where):
    """whether the older domains answer the NCO's parameters p (as _read returns them)"""
    from fxgraph_lib import GraphError
    try:
        _params_old(dict(p), where)
    except GraphError:
        return False
    return True


def _params_old(b, where):
    p = _read(b, where)
    # the swept setting: increment from the dialog, no dither, no phase offset (port or dialog value) /
    # reset port, no phase output
    swept = (p["PhaseIncrementSource"] == "Property" and p.get("DitherSource") == "None"
             and p.get("PhaseOffsetSource") == "Property" and p.get("ResetAction") == "off"
             and p.get("PhasePort") == "off" and p.get("PhaseOffset", "0").strip() in ("0", "0.0"))
    onefeat = not swept and onefeat_setting(p)
    a = _int(p, "AccumulatorWL", where, *(SWEPT_ACC if swept else (ONEFEAT_ACC if onefeat else (12, 32))))
    q = _int(p, "NumQuantizerAccumulatorBits", where, *(SWEPT_Q if swept else (ONEFEAT_Q if onefeat else (8, 18))))
    # the recorded sets, not the ranges between them (the ranges of
    # for the setting it swept)
    if a not in ACC_WLS and not (swept or onefeat):
        _refuse(where + ".AccumulatorWL", 'AccumulatorWL %d: recorded %s (and %d.. %d with the increment from the '
                "dialog, no dither and no phase offset / reset / phase ports)" % (
                    a, ", ".join(map(str, ACC_WLS)), SWEPT_ACC[0], SWEPT_ACC[1]))
    if q not in QUANT_BITS and not (swept or onefeat or signed_sine_increment(p)):
        _refuse(where + ".NumQuantizerAccumulatorBits", ('NumQuantizerAccumulatorBits %d: recorded %s '
            '(and %d.. %d for the recorded configuration)') % (q, ", ".join(map(str, QUANT_BITS)), SWEPT_Q[0], SWEPT_Q[1]))
    if q > a:
        _refuse(where + ".NumQuantizerAccumulatorBits", "more quantiser bits (%d) than accumulator bits (%d): Simulink "
                "refuses it (dsphdl:NCO:accWordLenNotGtQuanWordLen)" % (q, a), "BAD_PARAM")
    import parameter_bounds as _lb
    kp = (_lb.pint(p["OutputWL"], where + ".OutputWL"), _lb.pint(p["OutputFL"], where + ".OutputFL")) in KP_OUT_TYPES \
        and p["PhaseIncrementSource"] == "Property" and p.get("PhaseOffsetSource") == "Property" \
        and p.get("ResetAction") == "off" and p.get("PhasePort") == "off" \
        and p.get("PhaseOffset", "0").strip() in ("0", "0.0") and a in (16, 24) \
        and (p.get("DitherSource") == "None" or (p.get("DitherSource") == "Property" and
                                                 str(p.get("NumDitherBits", "4")).strip() == "4"))   # (the base setting)
    # LUTCompress on: no dither / reset / phase output,
    # the offset from the dialog, the increment from the dialog or a port of the accumulator's width; accumulators
    # 16 / 20 / 24 / 32, quantisers 8 / 12 / 16 (not above the accumulator), outputs 16/14, 12/10, 16/10, 18/16, Sine /
    # Complex exponential / Sine and cosine
    m_set = p.get("LUTCompress") == "on" and p.get("DitherSource") == "None" and p.get("ResetAction") == "off" \
        and p.get("PhasePort") == "off" and p.get("PhaseOffsetSource") == "Property" and a in (16, 20, 24, 32) \
        and q in (8, 12, 16) and q <= a and p["Waveform"] in ("Sine", "Complex exponential", "Sine and cosine") \
        and (_lb.pint(p["OutputWL"], where + ".OutputWL"), _lb.pint(p["OutputFL"], where + ".OutputFL")) in \
        ((16, 14), (12, 10), (16, 10), (18, 16))
    nc = nc_setting(p, a, q, _lb.pint(p["OutputWL"], where + ".OutputWL"), _lb.pint(p["OutputFL"], where + ".OutputFL"))
    if p.get("LUTCompress") == "on":
        # LUTCompress on is verified (every sample equal to lut_value, simulated with code generation) in
        # the base setting with 12 quantiser bits and the output types of KP_OUT_TYPES, and in
        # one more setting (the phase output on, Sine and cosine, a 16-bit accumulator, no dither / ports / offset)
        # with q 12 into 16/14 and 12/10 and q 10 into 16/14
        l22 = (p["PhaseIncrementSource"] == "Property" and p.get("PhaseOffsetSource") == "Property"
               and p.get("ResetAction") == "off" and p.get("PhasePort") == "on" and p["Waveform"] == "Sine and cosine"
               and p.get("PhaseOffset", "0").strip() in ("0", "0.0") and a == 16 and p.get("DitherSource") == "None"
               and (q, _lb.pint(p["OutputWL"], where + ".OutputWL"), _lb.pint(p["OutputFL"], where + ".OutputFL"))
               in ((12, 16, 14), (12, 12, 10), (10, 16, 14)))
        if not ((kp and q == 12) or l22 or m_set or nc) or p.get("SimulateUsing") != "Code generation":
            _refuse(where + ".LUTCompress", "LUTCompress 'on' was recorded with NumQuantizerAccumulatorBits 12, "
                    "AccumulatorWL 16 / 24, the increment from the dialog, dither off or 4 bits, no phase offset / "
                    "reset / phase ports and outputs %s, and with the phase output, Sine "
                    "and cosine, a 16-bit accumulator: quantiser 12 into fixdt(1,16,14) / fixdt(1,12,10), quantiser 10 "
                    "into fixdt(1,16,14); and without dither / ports, accumulators 16 / 20 / 24 / 32, quantisers "
                    "8 / 12 / 16, outputs 16/14, 12/10, 16/10, 18/16; not supported"
                    % ", ".join("fixdt(1,%d,%d)" % t for t in KP_OUT_TYPES))
    wl = _int(p, "OutputWL", where, *((8, 24) if nc else (8, 20) if (kp or m_set) else SWEPT_OUT_WL if (swept or onefeat) else (12, 18)))
    fl = _int(p, "OutputFL", where, *((7, 20) if nc else (2, 16) if (kp or m_set) else (SWEPT_OUT_FL_MIN, SWEPT_OUT_WL[1]) if
                                      (swept or onefeat) else (8, 16)))
    if kp or m_set or nc:
        pass
    elif swept or onefeat:
        if not SWEPT_OUT_IBITS[0] <= wl - fl <= SWEPT_OUT_IBITS[1]:
            _refuse(where + ".OutputFL", 'output fixdt(1,%d,%d): recorded with %d.. %d integer bits (word length - '
                    "fraction length)" % (wl, fl, SWEPT_OUT_IBITS[0], SWEPT_OUT_IBITS[1]))
    else:
        if fl > wl - 2:
            _refuse(where + ".OutputFL", "output fixdt(1,%d,%d): 1.0 does not fit (recorded: fraction length = word "
                    "length - 2)" % (wl, fl))
        if (wl, fl) not in OUTPUT_TYPES:
            _refuse(where + ".OutputWL", "output fixdt(1,%d,%d): recorded %s" % (
                wl, fl, ", ".join("fixdt(1,%d,%d)" % x for x in OUTPUT_TYPES)))
    # (offsets up to the accumulator's range on accumulators up to 48 bits)
    # +-70000 on a 16-bit accumulator runs and is taken modulo 2^16
    _ob = max(1 << a, 70000) if a == 16 else 1 << a
    _int(p, "PhaseOffset", where, *((-_ob, _ob) if onefeat else (-(1 << 40), 1 << 40)))
    if p.get("DitherSource") == "Property":
        nb = _int(p, "NumDitherBits", where, 1, 32)
        # 1 / 4 / 6 bits with a 16-bit accumulator; 4 bits into 20 bits, quantiser 12
        # (32 bits: its dither never reached the quantised phase, so the rule is not shown; refused)
        if not ((nb in DITHER_BITS and a == 16) or (nb == 4 and a == 20 and q == 12) or onefeat):
            _refuse(where + ".NumDitherBits", "dither with %d bits and a %d-bit accumulator: recorded %s bits with a "
                    "16-bit accumulator, 4 bits with a 20-bit one and 12 quantiser bits"
                    % (nb, a, ", ".join(map(str, DITHER_BITS))))
        if p.get("PhaseOffsetSource") != "Property" or \
                (p.get("ResetAction") == "on" and not (nb == 4 and a == 16 and p["PhaseIncrementSource"] == "Property")) \
                or (p["PhaseIncrementSource"] != "Property" and a != 16):
            _refuse(where + ".DitherSource", "dither was recorded without a phase offset port or reset port, and "
                    "with an increment port only into 16 bits")
    if p.get("ResetAction") == "on" and p.get("PhaseOffsetSource") != "Property":
        _refuse(where + ".ResetAction", "the reset port was recorded without a phase offset port and without the "
                "phase output only")
    if p.get("PhaseOffsetSource") == "Input port" and a != 16 and not onefeat:
        _refuse(where + ".PhaseOffsetSource", 'a phase offset port was recorded with a 16-bit accumulator only')
    if p["PhaseIncrementSource"] == "Property":
        # Simulink evaluates the dialog value as a double -- an integer above 2^53 (e.g.
        # 2^63 - 1) is first rounded to the nearest double
        inc = _int(p, "PhaseIncrement", where, -(1 << 64), 1 << 64)
        inc = int(float(inc))
    else:
        if a not in {k[1] for k in INC_PORTS} and not (onefeat or nc):
            _refuse(where + ".AccumulatorWL", "a phase increment port with a %d-bit accumulator: recorded %s" % (
                a, ", ".join(map(str, sorted({k[1] for k in INC_PORTS})))))
        inc = None
    return p, a, q, inc


def ports(p):
    """Output ports in order: 'sin', 'cos', 'cplx' (complex: re cos, im sin), ['phase',] then 'valid'."""
    return WAVE_PORTS[p["Waveform"]] + (["phase"] if p.get("PhasePort") == "on" else []) + ["valid"]


def inputs(p):
    """Input ports in order: ['inc',] ['off',] 'valid'."""
    # the block's port labels: resetAccum before valid; with an increment port inc, resetAccum,
    # valid and inc, offset, valid
    return (["inc"] if p["PhaseIncrementSource"] == "Input port" else []) + \
        (["rst"] if p.get("ResetAction") == "on" else []) + \
        (["off"] if p.get("PhaseOffsetSource") == "Input port" else []) + ["valid"]


def phase_type(p):
    """the phase output: the quantised accumulator, unsigned, NumQuantizerAccumulatorBits wide (ufix12 recorded)"""
    return (0, int(p["NumQuantizerAccumulatorBits"]), 0)


class Kernel:
    """One real output of the NCO: sel in 'sin', 'cos', 'valid'."""

    def __init__(self, p, a, q, inc, sel, ts, where):
        # the earlier domains first; a design they refuse (UNSUPPORTED) is tried against the further settings
        # (_init_116), so nothing they answer changes
        from fxgraph_lib import GraphError
        self.gap_why = None
        try:
            self._init_old(p, a, q, inc, sel, ts, where)
        except GraphError as e:
            if e.code != "UNSUPPORTED" or not self._init_116(p, a, q, inc, sel, ts, where):
                raise
            self._lutc_gaps(p, a, q, inc, ts)
            return
        if not self.gaps_ok and inc is None and isinstance(ts[0], tuple) and \
                any(tg in L116_GAPS for tg in _l116_port_tags(p, a, q, ts[0], self.wl, self.fl)):
            # answered before with valid always 1 only (e.g. the NC_* domain's ufix(A) ports):
            # this setting and port are verified with valid gaps
            self.gaps_ok = True
        if self.gaps_ok and self.lutc and inc is None and \
                {"lutc138", "lutc138f"} >= l116_tags(p, a, q, self.wl, self.fl) and not _old_domain(p, where):
            # ('lutc138' / 'lutc138f', answered by _params_116 only) increment ports recorded with valid
            # always 1 (the gap rule that _init_old applies was recorded with LUTCompress off)
            self.gaps_ok = False
        self._lutc_gaps(p, a, q, inc, ts)

    def _lutc_gaps(self, p, a, q, inc, ts):
        """LUTCompress on: valid gaps only in the recorded setting (L138_GAPS)"""
        if not self.lutc or not self.gaps_ok:
            return
        rec = inc is None and ts[0] == (0, 32, 0) and a == 32 and p.get("Waveform") == "Sine and cosine" and \
            l138_features(p) == frozenset(["inc"]) and (q, self.wl, self.fl) in L138_GAPS
        if not rec:
            self.gaps_ok = False
            self.gap_why = ("valid is 0 at step %d: with LUTCompress 'on' valid gaps were recorded only with a ufix32 "
                            "increment port into a 32-bit accumulator, Sine and cosine, no other feature, quantiser 12 "
                            "into 18/16 and 16 into 16/14; every other "
                            "LUTCompress-on setting has valid always 1")

    def _init_116(self, p, a, q, inc, sel, ts, where):
        """The further settings (l116_tags), and the single-feature configurations: the one-feature increment-port rule
        also for the port tuples of INC_PORTS (beyond the narrower INC_PORT_SETTINGS). True when the design is accepted."""
        from fxgraph_lib import BOOL
        _, wl, fl = out_type(p)
        tags = l116_tags(p, a, q, wl, fl)
        gaps = True
        if inc is None:
            t = ts[0]
            if isinstance(t, tuple) and t[2] > 0:
                # an increment port with fraction bits stops Simulink
                _refuse(where, "phase increment port of type %s: the increment must be an integer type (fraction "
                        "length 0); Simulink rejects it (SystemBlock:MATLABSystem:"
                        "MethodInvokeErrorWithStack)" % (t,), "PORT_TYPE_INVALID")
            ok = _l116_port_tags(p, a, q, t, wl, fl)
            if not ok:
                return False
            gaps = any(tg in L116_GAPS for tg in ok)
        elif not tags:
            return False
        if ts[-1] != BOOL:
            _refuse(where, "the valid input must be boolean", "TYPE_MISMATCH")
        self.a, self.q, self.inc, self.sel, self.where = a, q, inc, sel, where
        self.off, self.wl, self.fl = 0, wl, fl
        self.lutc = p.get("LUTCompress") == "on"
        self.ix = {nm: i for i, nm in enumerate(inputs(p))}
        self.onefeat = False
        self.gaps_ok = gaps
        self.offport = self.rstport = False
        if "lutc138f" in tags:
            # a dialog phase offset, a ufix(AccumulatorWL) offset port or the reset port, one at a time
            self.off = int(str(p.get("PhaseOffset", "0")).strip())
            self.offport = p.get("PhaseOffsetSource") == "Input port"
            self.rstport = p.get("ResetAction") == "on"
            if self.offport and ts[self.ix["off"]] != (0, a, 0):
                _refuse(where, "phase offset port of type %s with LUTCompress 'on': recorded ufix%d (the "
                        "accumulator's width) only" % (ts[self.ix["off"]], a))
            if self.rstport and ts[self.ix["rst"]] != BOOL:
                _refuse(where, "the reset input must be boolean", "TYPE_MISMATCH")
            self.gaps_ok = False   # (recorded with valid always 1)
        self.dither = int(p["NumDitherBits"]) if p.get("DitherSource") == "Property" else 0
        self.reset()
        return True

    def _init_old(self, p, a, q, inc, sel, ts, where):
        from fxgraph_lib import BOOL
        self.a, self.q, self.inc, self.sel, self.where = a, q, inc, sel, where
        try:   # an expression such as '(0)' / '0*1' is refused, not an INTERNAL error
            self.off = int(str(p["PhaseOffset"]).strip())
        except ValueError:
            _refuse(where + ".PhaseOffset", "PhaseOffset %r: an integer literal is required (MATLAB expressions are not "
                    "evaluated)" % p["PhaseOffset"], "UNSUPPORTED")
        _, self.wl, self.fl = out_type(p)
        self.lutc = p.get("LUTCompress") == "on"
        if ts[-1] != BOOL:
            _refuse(where, "the valid input must be boolean (from a design input: through a logic block, e.g. NOT(NOT x))", "TYPE_MISMATCH")
        names = inputs(p)
        self.ix = {nm: i for i, nm in enumerate(names)}
        self.onefeat = onefeat_setting(p) and not (a in ACC_WLS and q in QUANT_BITS and inc is None
                                           and (ts[0], a, q) in INC_PORTS)
        # increment ports ufix(AccumulatorWL), with valid always 1 (no gaps)
        nc_inc = inc is None and nc_setting(p, a, q, self.wl, self.fl) and ts[0] == (0, a, 0)
        signed_sine = inc is None and ts[0] == (1, 16, 0) and signed_sine_increment(p)
        if inc is None and not signed_sine and (ts[0], a, q) not in INC_PORTS and not (self.onefeat and onefeat_inc_ok(ts[0], a)) and not nc_inc:
            _refuse(where, "phase increment port of type %s with AccumulatorWL %d, NumQuantizerAccumulatorBits %d: "
                    "recorded %s" % (ts[0], a, q, "; ".join("%s %d/%d" % k for k in sorted(INC_PORTS, key=str))))
        if self.lutc and inc is None and ts[0] != (0, a, 0):
            # LUTCompress on with an increment port: recorded with ufix(AccumulatorWL) ports only
            #
            _refuse(where + ".LUTCompress", "LUTCompress 'on' with a phase increment port of type %s: recorded with "
                    "ufix%d (the accumulator's width) only"
                    % (ts[0], a))
        # gaps with an increment port were recorded with Sine and cosine at the default output only
        self.gaps_ok = signed_sine or inc is not None or ((ts[0], a, q) in INC_PORT_GAPS and p["Waveform"] == "Sine and cosine"
                                           and (p["OutputWL"], p["OutputFL"]) == ("16", "14")
                                           and p.get("PhasePort", "off") == "off")
        if inc is None and self.onefeat:
            self.gaps_ok = True   # increment ports with valid gaps recorded on every type
        elif inc is None and not nc_inc:
            # every verified increment-port design has these settings; the waveform per INC_PORT_SETTINGS
            fixed = {"PhaseOffset": "0", "SimulateUsing": "Code generation"}
            odd = sorted(k for k, v in fixed.items() if str(p.get(k, DEFAULTS[k])).strip() != v)
            if odd:
                _refuse(where + "." + odd[0], "%s=%r with a phase increment port: recorded %r only" % (
                    odd[0], p.get(odd[0]), fixed[odd[0]]))
            got = (p["Waveform"], int(p["OutputWL"]), int(p["OutputFL"]), p.get("PhasePort", "off"))
            sets = INC_PORT_SETTINGS_ALL | INC_PORT_SETTINGS.get((ts[0], a, q), set())
            if got not in sets and not signed_sine:
                _refuse(where + ".Waveform", "Waveform %r, output fixdt(1,%d,%d), PhasePort %s with this phase "
                        "increment port: recorded %s" % (got + ("; ".join("%s %d/%d phase %s" % s for s in
                                                                         sorted(sets)),)))
        self.offport = p.get("PhaseOffsetSource") == "Input port"
        self.rstport = p.get("ResetAction") == "on"
        self.dither = int(p["NumDitherBits"]) if p.get("DitherSource") == "Property" else 0
        if self.rstport and ts[self.ix["rst"]] != BOOL:
            _refuse(where, "the reset input must be boolean", "TYPE_MISMATCH")
        if self.offport and ts[self.ix["off"]] != (1, 16, 0) and not (self.onefeat and ts[self.ix["off"]] == (0, a, 0)):
            _refuse(where, "phase offset port of type %s: recorded int16 (16-bit accumulator) and ufix%d (the "
                    "accumulator's width) only" % (ts[self.ix["off"]], a))
        if inc is None and not signed_sine and (self.rstport or self.offport or self.dither):
            # each together with an int16 increment port into 16 bits, quantiser 12, the defaults
            got = (ts[0], a, q, p["Waveform"], int(p["OutputWL"]), int(p["OutputFL"]), p.get("PhasePort", "off"))
            if got != ((1, 16, 0), 16, 12, "Sine and cosine", 16, 14, "off") or \
                    (self.dither and self.dither != 4) or (self.rstport + bool(self.offport) + bool(self.dither)) > 1:
                _refuse(where, "a reset port, a phase offset port or dither together with a phase increment port "
                        "was recorded one at a time, with an int16 increment into a 16-bit accumulator, quantiser 12, "
                        "Sine and cosine, output 16/14, 4 dither bits")
            self.gaps_ok = False   # verified with valid always high only
        if inc is not None and self.dither and a == 20 and not self.onefeat:
            # one setting only
            got20 = (p["PhaseIncrement"].strip(), p["PhaseOffset"].strip(), p.get("PhasePort", "off"), p["Waveform"],
                     int(p["OutputWL"]), int(p["OutputFL"]))
            if got20 != ("100", "0", "on", "Sine and cosine", 16, 14):
                _refuse(where + ".AccumulatorWL", "dither with a 20-bit accumulator was recorded with PhaseIncrement "
                        "100, PhaseOffset 0, the phase port, Sine and cosine, output 16/14 only")
            self.gaps_ok = False
        self.reset()

    def reset(self):
        self.t = 0
        self.acc = 0
        self.pn = _Pn()
        self.hist = []   # phases waiting for their output step

    def value(self, acc):
        ph = ((acc + self.off) % (1 << self.a)) >> (self.a - self.q)
        if self.sel == "phase":
            return ph
        return lut_value(ph, self.q, self.sel, self.wl, self.fl, self.lutc)

    def __call__(self, v):
        """The accumulator advances only on a valid input; each valid input gives its sample
        LATENCY steps later (valid high then), data 0 otherwise. With the increment port, a valid that is not always
        high was not recorded."""
        t = self.t
        self.t += 1
        if not v[-1] and not self.gaps_ok:
            _refuse(self.where, (self.gap_why or "valid is 0 at step %d: valid gaps with the phase increment port were "
                                 "not recorded") % t)
        rst = v[self.ix["rst"]] if self.rstport else 0
        if self.rstport and rst and not v[-1]:
            # a reset while valid is low still restarts the accumulator
            self.acc = 0
        if v[-1]:
            # the phase offset port adds its value at the step the sample is taken; the dither of
            # this sample is added the same way
            extra = (v[self.ix["off"]] - self.off if self.offport else 0) + \
                (self.pn.take(self.dither) if self.dither else 0)
            self.hist.append((t + LATENCY, self.acc + extra))
            self.acc = (self.acc + (self.inc if self.inc is not None else v[self.ix["inc"]])) % (1 << self.a)
            if self.rstport and rst:
                # the sample of the reset step still uses the old phase; the accumulator restarts from 0 after it
                self.acc = 0
        if self.hist and self.hist[0][0] == t:
            acc = self.hist.pop(0)[1]
            return 1 if self.sel == "valid" else self.value(acc)
        return 0
