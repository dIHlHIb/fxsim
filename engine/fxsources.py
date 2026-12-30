"""Simulink source blocks in a graph request: Step, Sine Wave, Pulse Generator, Ramp, Clock, Digital Clock, Repeating
Sequence, Repeating Sequence Stair, Chirp Signal, Band-Limited White Noise, Random Number, Uniform Random Number, Signal Generator and From Workspace.

answer(handle, req) is the one entry (engine/fxgraph main). A request without these blocks goes to the engine as it is.
Otherwise
  * every source gets its sample period (own, inherited, or the model's fixed step for a continuous one) and its samples
    (engine/fxsrcwave.py), and stands in the design as an Inport carrying them;
  * the part of the design that works on double or single signals, up to the blocks that cast to a written fixed-point,
    integer or boolean type, is run by the floating-point path on its own; the cast results are the inputs of the rest,
    which is an ordinary fixed-point design. Nothing passes back over such a cast: its output type is written.
Native observations behind the rules: the recordings (scripts with their outputs)."""
import math
import platform
import re
from fxpattern import Late
import struct
from fractions import Fraction

import fxfold
import fxgraph_lib as G
import fxnum
import fxsrcwave as W

BAD = "BAD_PARAM"
NO = "UNSUPPORTED"
COSMETIC = {"Position", "Name", "Tag", "Description", "BackgroundColor", "ForegroundColor", "ShowName", "NameLocation",
            "FontSize", "FontName", "DropShadow", "AttributesFormatString", "Orientation", "Priority", "ContentPreviewEnabled"}
# block type -> {parameter: library default}; the sample time's name is TS[type]
DEFAULTS = {
    "Step": {"Time": "1", "InitialValue": "0", "FinalValue": "1", "OutDataTypeStr": "double", "SampleTime": "0",
             "VectorParams1D": "on", "ZeroCross": "on"},
    "Sin": {"SineType": "Time based", "TimeSource": "Use simulation time", "Amplitude": "1", "Bias": "0",
            "Frequency": "1", "Phase": "0", "Samples": "10", "Offset": "0", "SampleTime": "0", "VectorParams1D": "on"},
    "DiscretePulseGenerator": {"PulseType": "Time based", "TimeSource": "Use simulation time", "Amplitude": "1",
                               "Period": "10", "PulseWidth": "5", "PhaseDelay": "0", "SampleTime": "1",
                               "VectorParams1D": "on"},
    "Ramp": {"slope": "1", "start": "0", "InitialOutput": "0", "VectorParams1D": "on"},
    "Clock": {"DisplayTime": "off", "Decimation": "10"},
    "DigitalClock": {"SampleTime": "1"},
    "RepeatingSequenceStair": {"OutValues": "[3 1 4 2 1].'", "tsamp": "-1", "OutMin": "[]", "OutMax": "[]",
                               "OutDataTypeStr": "double", "LockScale": "off"},
    "RandomNumber": {"Mean": "0", "Variance": "1", "Seed": "0", "SampleTime": "0.1", "VectorParams1D": "on"},
    "UniformRandomNumber": {"Minimum": "-1", "Maximum": "1", "Seed": "0", "SampleTime": "0.1", "VectorParams1D": "on"},
    "SignalGenerator": {"WaveForm": "sine", "TimeSource": "Use simulation time", "Amplitude": "1", "Frequency": "1",
                        "Units": "rad/sec", "VectorParams1D": "on"},
    "RepeatingSequence": {"rep_seq_t": "[0 2]", "rep_seq_y": "[0 2]"},
    "RepeatingSequenceInterpolated": {
        "OutValues": "[3 1 4 2 1].'", "TimeValues": "[0 0.1 0.5 0.6 1].'", "LookUpMeth": "Interpolation-Use End Values",
        "tsamp": "0.01", "OutMin": "[]", "OutMax": "[]", "OutDataTypeStr": "double", "LockScale": "off"},
    "ChirpSignal": {"f1": "0.1", "T": "100", "f2": "1", "VectorParams1D": "on"},
    "BandLimitedWhiteNoise": {"Cov": "[0.1]", "Ts": "0.1", "seed": "[23341]", "VectorParams1D": "on"},
    "FromWorkspace": {"VariableName": "simin", "OutDataTypeStr": "Inherit: auto", "SampleTime": "0", "Interpolate": "on",
                      "ZeroCross": "on", "OutputAfterFinalValue": "Extrapolation"}}
TS = {"RepeatingSequenceStair": "tsamp", "RepeatingSequenceInterpolated": "tsamp", "Ramp": None, "Clock": None,
      "SignalGenerator": None, "RepeatingSequence": None, "ChirpSignal": None, "BandLimitedWhiteNoise": "Ts"}
# the source blocks this engine takes; the others are refused by name
OPEN = ("Step", "Sin", "DiscretePulseGenerator", "Ramp", "RepeatingSequenceStair", "RepeatingSequenceInterpolated")
# names the library, its mask types and its dialog also go by
TYPE_ALIASES = {"SineWave": "Sin", "Sine": "Sin", "PulseGenerator": "DiscretePulseGenerator"}
PARAM_ALIASES = {"Step": {"Before": "InitialValue", "After": "FinalValue"}, "Ramp": {"X0": "InitialOutput"}}
MAX_SAMPLES = 20_000_000
_NUMBER = Late(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
_FIXED = Late(r"\s*(fixdt\s*\(|u?int(8|16|32|64)\s*$|boolean\s*$|u?fix\d+)")


def kind(b):
    t = b.get("type") if isinstance(b, dict) else None
    return TYPE_ALIASES.get(t, t) if isinstance(t, str) else None


def is_source(b):
    return kind(b) in DEFAULTS


def answer(handle, req):
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict) or not isinstance(design.get("lines"), list):
        return handle(req)
    here = {n: TYPE_ALIASES.get(b.get("type"), b.get("type")) for n, b in blocks.items() if is_source(b)}
    if not here:
        return handle(req)
    shut = sorted(n for n, t in here.items() if t not in OPEN)
    if shut:
        raise G.GraphError(NO, "design.blocks." + shut[0], "the source block %s is not supported by this engine" % here[shut[0]])
    # the rule of every other design: a field nobody reads ("nstep", "Hw") is refused, not dropped
    G.check_request_fields(req, G.REQUEST_FIELDS)
    inputs = req.get("inputs")
    if isinstance(inputs, dict):
        for n in inputs:
            if n not in blocks:
                raise G.GraphError("BAD_INPUT", "inputs.%s" % n, "no Inport or source block has this name")
    run = _Run(handle, req)
    res = run.answer()
    if run.normal:
        # the Random Number samples go through the host's log, observed on macOS arm64 only; the answer is given
        # when a logarithm one unit in the last place up or down leaves every output as it is
        for nudge in (-1, 1):
            if _Run(handle, req, nudge).answer().get("outputs") != res.get("outputs"):
                raise G.GraphError(NO, "design.blocks.%s" % run.normal[0], "a Random Number's last bit is not verified "
                                   "against Simulink on this platform (recorded on macOS arm64), and this design's "
                                   "outputs depend on it; cast the signal to a fixed-point type or use Uniform Random "
                                   "Number")
    return res


# what to use instead where a block on doubles is refused (R13 C8)
INSTEAD = {"Math": "use a 1-D Lookup Table with the function's values (ExtrapMethod Clip) on a fixed-point signal",
           "Rounding": "use a Data Type Conversion to fixdt(1,16,0) with RndMeth Round on a fixed-point signal",
           "Trigonometry": "use ApproximationMethod CORDIC on a fixed-point angle",
           "Sqrt": "run the square root on a fixed-point type",
           "DataTypeConversion": "convert to a fixed-point type such as fixdt(1,16,8) here instead (R13 C9)"}


def _rate_beside_rootless(blocks):
    """whether a block that is no Inport writes a sample time while an Inport inherits one: the retry below would give
    the Inport that period and run the whole design at it, but natively the block alone runs slower (readO F2: Inport,
    Gain SampleTime 2, inputs 0..7 give 0 2 4 6 natively; a test sum_sampletime2_double_inputs)"""
    def written(b):
        return str(b.get("SampleTime", "-1")).strip().lower() not in ("-1", "", "inf")
    plain = [b for b in blocks.values() if isinstance(b, dict)]
    return any(b.get("type") == "Inport" and not written(b) for b in plain) and \
        any(b.get("type") not in ("Inport", "Outport", "Constant") and written(b) for b in plain)


def _float_inports(blocks, inputs):
    return [n for n, b in blocks.items() if isinstance(b, dict) and b.get("type") == "Inport" and isinstance(inputs, dict)
            and isinstance(inputs.get(n), dict) and inputs[n].get("type") in ("double", "single")]


def bits(v):
    return struct.pack(">d", v).hex()


def period_text(x):
    return str(x) if isinstance(x, Fraction) else x


class Period:
    """A sample period: the exact value of its text and the double it is evaluated to."""
    def __init__(self, exact, value=None, offset=None):
        self.exact, self.value = Fraction(exact), float(exact) if value is None else value
        self.offset = offset   # (exact value, double) of the first hit, None for 0
        self.first = offset[1] if offset else 0.0   # that hit as Simulink's clock has it: steps times the base step
        self.near = False   # value is a rounding error away from exact, the multiple of the fixed step it stands for

    def times(self, n):
        h = self.value
        if self.offset:
            return [self.first + k * h for k in range(n)]
        return [k * h for k in range(n)]

    def text(self):
        return str(self.exact) if self.near or float(self.exact) == self.value and _ratio_ok(self.exact, self.value) else \
            str(Fraction(self.value))

    def count(self, stop):
        if self.offset:   # every hit at or before the stop; a stop within rounding of a hit is left open
            k = int((stop - self.offset[0]) // self.exact)
            near = [float(stop), self.first + k * self.value, self.first + (k + 1) * self.value]
            if stop < self.offset[0] or near[1] > near[0] or _doubles_between(near[0], near[2]) < 256:
                raise G.GraphError(NO, "stop_time", "with a sample time offset the stop time must be a hit or lie clearly "
                                   "between two hits")
            return k + 1
        return int(stop_with_hit(stop, self) // self.exact) + 1


def _ratio_ok(x, v):
    return float(x.numerator) / float(x.denominator) == v


def _doubles_between(a, b):
    key = [struct.unpack(">q", struct.pack(">d", x))[0] for x in (a, b)]
    return key[1] - key[0]


def stop_with_hit(stop, p):
    """The horizon with a hit just above it counted in, as Simulink does within 128 doubles (fxsim/_model.py)."""
    if stop % p.exact == 0:
        return stop
    k = stop // p.exact + 1
    hit, low = k * p.value, float(stop)
    if hit <= low or _doubles_between(low, hit) <= 128:
        return k * p.exact
    if _doubles_between(low, hit) < 256:
        raise G.GraphError(NO, "stop_time", "the stop time lies just below a sample time; write the sample's time")
    return stop


def number(text, where):
    """(value, exact value of a plain decimal or ratio else None) of a scalar dialog expression"""
    t = str(text).strip()
    if _NUMBER.fullmatch(t):
        return float(t), Fraction(t)
    if t.lower() in ("inf", "+inf", "-inf"):
        return float(t), None
    v = fxnum._arith_value(t)
    if isinstance(v, tuple) and len(v) == len(v[0]) == 1:
        v = v[0][0]
    if isinstance(v, tuple):
        raise G.GraphError(NO, where, "a vector parameter of a source block is not supported; use one block per element")
    if v is None or v != v:
        raise G.GraphError(NO, where, "%r is not read as a number; write the value" % t)
    m = re.fullmatch(r"\s*(%s)\s*/\s*(%s)\s*" % (_NUMBER.pattern, _NUMBER.pattern), t)
    return float(v), Fraction(m[1]) / Fraction(m[2]) if m and Fraction(m[2]) else None


def vector(text, where):
    t = str(text).strip()
    while t.endswith("'") and not t.startswith("'"):
        t = t[:-1].rstrip()
        t = t[:-1].rstrip() if t.endswith(".") else t
    v = _ranges(t)
    if v is not None:
        return v
    v = fxnum._arith_value(t)
    if isinstance(v, float):
        return [v]
    if v is None or min(len(v), len(v[0])) != 1:
        raise G.GraphError(NO if v is None else BAD, where, "%r is not read as a vector of numbers; write the values"
                           % str(text))
    return [x for r in v for x in r]


_RANGE = Late(r"([+-]?\d+):(?:([+-]?\d+):)?([+-]?\d+)")


def _ranges(t):
    """the elements of a list that holds colon ranges of whole numbers (0:3, [1:3 5 7:-1:5]); None for any other text"""
    if ":" not in t:
        return None
    t = t.strip()
    bare = not (t.startswith("[") and t.endswith("]"))
    t = t if bare else t[1:-1]
    out, words = [], re.split(r"\s*,\s*|\s+", re.sub(r"\s*:\s*", ":", t.strip()))
    if bare and len(words) > 1:
        return None
    for word in words:
        m = _RANGE.fullmatch(word)
        if m:
            a, d, b = int(m[1]), int(m[2] or 1), int(m[3])
            n = (b - a) // d + 1 if d else 0
            if not 0 < n <= 100000:
                return None
            out += [float(a + k * d) for k in range(n)]
        elif _NUMBER.fullmatch(word):
            out.append(float(word))
        else:
            return None
    return out


def common_step(items):
    """Greatest common divisor of (exact, double) pairs; its double as Simulink forms it, the smallest member divided
    by a whole number (the recordings: 0.3 beside 1 gives 0.3 / 3, one unit below 0.1)."""
    items = [(abs(e), abs(v)) for e, v in items if e]
    den = math.lcm(*(e.denominator for e, _ in items))
    g = Fraction(math.gcd(*(int(e * den) for e, _ in items)), den)
    e, v = min(items)
    return Period(g, v / int(e / g))


class _Run:
    def __init__(self, handle, req, nudge=0):
        self.handle, self.req, self.nudge = handle, req, nudge
        self.design = req["design"]
        self.blocks = {n: dict(b) if isinstance(b, dict) else b for n, b in self.design["blocks"].items()}
        self.lines = [l for l in self.design["lines"]]
        self.inputs = dict(req["inputs"]) if isinstance(req.get("inputs"), dict) else {}
        self.hw = req.get("hw") if isinstance(req.get("hw"), dict) else {}
        self.sources, self.period, self.normal, self.info = {}, {}, [], {}

    # ---- parameters
    def params(self, n):
        b = self.blocks[n]
        k = kind(b)
        out = dict(DEFAULTS[k])
        alias = PARAM_ALIASES.get(k, {})
        for key, v in b.items():
            if key == "type" or key in COSMETIC:
                continue
            key = alias.get(key, key)
            if key not in out:
                raise G.GraphError(BAD, "design.blocks.%s.%s" % (n, key), "unknown parameter of a %s block; it takes %s"
                                   % (k, ", ".join(sorted(DEFAULTS[k]))))
            out[key] = str(v).strip() if not isinstance(v, str) else v.strip()
        for key in ("OutMin", "OutMax"):
            if out.get(key, "[]") not in ("[]", ""):
                raise G.GraphError(NO, "design.blocks.%s.%s" % (n, key), "a range check on a source is not supported")
        if out.get("TimeSource", "Use simulation time") != "Use simulation time":
            raise G.GraphError(NO, "design.blocks.%s.TimeSource" % n, "an external time signal is not supported")
        return k, out

    def choice(self, n, p, key, options):
        v = next((o for o in options if o.casefold() == p[key].casefold()), None)
        if v is None:
            raise G.GraphError(BAD, "design.blocks.%s.%s" % (n, key), "%r is not one of %s" % (p[key], ", ".join(options)))
        return v

    def num(self, n, p, key, finite=True):
        v, _ = number(p[key], "design.blocks.%s.%s" % (n, key))
        if finite and math.isinf(v):
            raise G.GraphError(NO, "design.blocks.%s.%s" % (n, key), "an infinite value is not supported here")
        return v

    # ---- clocks
    def beside(self, known, base):
        """whether every period is a multiple of base or, such as 3 * 0.1 = 0.30000000000000004 beside 0.1, a rounding error
        away from one: Simulink runs these, the hits are k times each period as it stands (native: J13 round 2 clock_010 to
        013, the recordings z_n*, z_t*)"""
        value, near = {}, False
        for p in known:
            q = p.exact / base.exact
            k = round(q)
            if not k or abs(q - k) >= Fraction(k, 10 ** 15) or value.setdefault(k, p.value) != p.value:
                return False
            near = near or q != k
        return near

    def written_period(self, text, where):
        """a Period, 'continuous', 'inherited' or 'constant'"""
        words = str(text).strip().strip("[]").replace(",", " ").split()
        if len(words) == 2 and number(words[1], where)[0] == 0:
            words = words[:1]
        offset = None
        if len(words) == 2:
            o, x = number(words[1], where)
            offset = (x if x is not None else Fraction(o), o)
            words = words[:1]
        if len(words) != 1:
            raise G.GraphError(NO, where, "a sample time is one number or [period offset]")
        v, e = number(words[0], where)
        if offset and not 0 < offset[1] < v < math.inf:
            raise G.GraphError(BAD, where, "a sample time offset lies between 0 and the period, as in Simulink")
        if v == -1:
            return "inherited"
        if v == 0:
            return "continuous"
        if math.isinf(v) and v > 0:
            return "constant"
        if not v > 0:
            raise G.GraphError(BAD, where, "a sample time is positive, 0, -1 or inf")
        return Period(e if e is not None else Fraction(v), v, offset)

    def clocks(self):
        written, marks = [], []
        for n, b in self.blocks.items():
            if not isinstance(b, dict) or n in self.sources:
                continue
            for key in ("SampleTime", "tsamp", "samptime", "CountSampTime", "OutPortSampleTime"):
                t = str(b.get(key, "-1")).strip()
                if t.lower() in ("-1", "", "inf") or key == "SampleTime" and b.get("type") == "Constant":
                    continue
                try:
                    p = self.written_period(t, "design.blocks.%s.%s" % (n, key))
                except G.GraphError:
                    raise G.GraphError(NO, "design.blocks.%s.%s" % (n, key), "a design with source blocks takes sample "
                                       "times written as one positive number")
                if isinstance(p, Period):
                    if p.offset:
                        raise G.GraphError(NO, "design.blocks.%s.%s" % (n, key), "a sample time offset is taken on source "
                                           "blocks only here")
                    written.append(p)
                    marks.append((n, key, p))
        own = {}
        for n, (k, p) in self.sources.items():
            key = TS.get(k, "SampleTime")
            where = "design.blocks.%s.%s" % (n, key)
            c = "continuous" if key is None else self.written_period(p[key], where)
            if k == "DiscretePulseGenerator" and p["PulseType"].casefold() == "time based":
                c = "pulse"
            elif k in ("RandomNumber", "UniformRandomNumber") and c == "continuous":
                c = "base"
            # (a Band-Limited White Noise with Ts -1 stops natively, Simulink:Masking:Bad_Init_Commands: readB B4)
            if c == "constant" or c == "inherited" and k in ("RepeatingSequenceInterpolated", "BandLimitedWhiteNoise") or \
                    c == "continuous" and k in ("DigitalClock", "BandLimitedWhiteNoise", "RepeatingSequenceInterpolated"):
                raise G.GraphError(NO, where, "this sample time is not supported for a %s; write its period" % k)
            if k == "Clock":
                # Decimation must be a positive whole number natively (Simulink:Commands:InvDecimationOpt for 0, -1,
                # 0.5, 1e-3, pi, inf, [1 2]; 1, 7, 100 and 1e6 run: readB s5 / B3); it does not change the output
                d = str(p.get("Decimation", "10")).strip()
                ok = re.fullmatch(r"\+?(\d+(\.\d*)?|\.\d+)([eE][-+]?\d+)?", d)
                if not (ok and float(d) >= 1 and math.isfinite(float(d)) and float(d) == int(float(d))):
                    raise G.GraphError(NO, "design.blocks.%s.Decimation" % n, "Clock Decimation %r: a positive whole "
                                       "number is taken (Simulink stops on any other value)" % d)
            own[n] = c
        shifted = [c for c in own.values() if isinstance(c, Period) and c.offset]
        if shifted:   # one clock for the whole design
            n = next(n for n, c in own.items() if c is shifted[0])
            if written or any(not isinstance(c, Period) or (c.exact, c.offset) != (shifted[0].exact, shifted[0].offset)
                              for c in own.values()) or any(b.get("type") == "Inport" for b in self.blocks.values()
                                                            if isinstance(b, dict)):
                raise G.GraphError(NO, "design.blocks.%s.SampleTime" % n, "a sample time offset is supported when every "
                                   "source of the design has the same [period offset] and no other block writes one")
            for n, (k, p) in self.sources.items():
                if k == "RepeatingSequenceInterpolated":
                    raise G.GraphError(NO, "design.blocks.%s" % n, "this source with a sample time offset is not supported")
        fixed = str(self.hw.get("FixedStep", "auto")).strip()
        if fixed.lower() == "auto":
            pulses = [self.pulse_grid(n) for n, c in own.items() if c == "pulse"]
        else:
            v, e = number(fixed, "hw.FixedStep")
            if not 0 < v < math.inf:
                raise G.GraphError(BAD, "hw.FixedStep", "FixedStep must be positive")
            self.base, pulses = Period(e if e is not None else Fraction(v), v), []
        known = written + pulses + [c for c in own.values() if isinstance(c, Period)]
        rootless = [n for n, b in self.blocks.items() if isinstance(b, dict) and b.get("type") == "Inport" and
                    str(b.get("SampleTime", "-1")).strip() == "-1"]
        if fixed.lower() == "auto":
            if known:
                low = min(known, key=lambda p: p.exact)
                self.base = Period(low.exact, low.value) if not shifted and self.beside(known, low) else common_step(
                    [(p.exact, p.value) for p in known] + [p.offset for p in shifted])
                if self.base.exact * 10 ** 9 < min(p.exact for p in known):
                    raise G.GraphError(NO, "sample times", "the sample periods %s have no common step (0.1 and 3*0.1, for "
                                       "example, differ from 1:3 by a rounding error): write the same decimals in all of "
                                       "them" % " and ".join(repr(v) for v in sorted({p.value for p in known})[:4]))
            elif rootless:
                self.base = Period(1)
            elif self.req.get("stop_time") is not None and float(self.stop_time()) > 0:
                self.base = Period(self.stop_time() / 50, float(self.stop_time()) / 50)
            else:
                raise G.GraphError(NO, "hw.FixedStep", "no block of the design names a sample period: write SampleTime on "
                                   "the source, or hw.FixedStep")
        for p in shifted:
            if (p.offset[0] / self.base.exact).denominator != 1:
                raise G.GraphError("UNSUPPORTED_RATE", "hw.FixedStep", "the sample time offset %r is not a whole multiple of "
                                   "the fixed step %r" % (p.offset[1], float(self.base.exact)))
            p.first = int(p.offset[0] / self.base.exact) * self.base.value   # (native records everyday/e_step, e_un)
            odd = [n for n, (k, b) in self.sources.items() if p.first != p.offset[1] and (k not in (
                "Step", "Sin", "DigitalClock", "RepeatingSequenceStair", "RandomNumber", "UniformRandomNumber", "BandLimitedWhiteNoise",
                "DiscretePulseGenerator") or k == "Sin" and str(b["SineType"]).casefold() == "sample based")]
            if odd:
                raise G.GraphError(NO, "design.blocks.%s" % odd[0], "a sample time offset that is a rounding error off its "
                                   "whole number of fixed steps is not supported for this source")
        if own and not shifted and all(isinstance(c, Period) for c in own.values()) and self.beside(known, self.base):
            for p in known:
                k = round(p.exact / self.base.exact)
                if p.exact != k * self.base.exact:
                    p.exact, p.near = k * self.base.exact, True
            for n, key, p in marks:
                if p.near:
                    self.blocks[n][key] = p.text()
        for p in known:
            if (p.exact / self.base.exact).denominator != 1:
                if abs(p.exact / self.base.exact - round(p.exact / self.base.exact)) < Fraction(1, 10 ** 9):
                    raise G.GraphError(NO, "hw.FixedStep", "the sample period %r is a rounding error away from a multiple of "
                                       "the fixed step %r: write the same decimals in both"
                                       % (float(p.exact), float(self.base.exact)))
                raise G.GraphError("UNSUPPORTED_RATE", "hw.FixedStep", "the sample period %s is not a whole multiple of "
                                   "the fixed step %s; Simulink rejects the model"
                                   % (float(p.exact), float(self.base.exact)))
        if rootless and known + ([] if fixed.lower() == "auto" else [self.base]):
            # an Inport's inherited period: the one written period of the design, else its owner writes it
            for n in rootless:
                q = {p.exact for p in known} or {self.base.exact}
                if len(q) != 1:
                    raise G.GraphError(NO, "design.blocks.%s.SampleTime" % n, "write this Inport's sample time: the "
                                       "design has source blocks and more than one period")
                self.blocks[n]["SampleTime"] = (known[0] if known else self.base).text()
        for n, c in own.items():
            if isinstance(c, Period):
                self.period[n] = c
            elif c == "inherited":
                q = {p.exact: p for p in known}
                if len(q) > 1 or q and fixed.lower() != "auto" and self.base.exact not in q:
                    raise G.GraphError(NO, "design.blocks.%s.%s" % (n, TS.get(self.sources[n][0], "SampleTime")),
                                       "an inherited sample time in a design with other periods is not supported; write it")
                self.period[n] = next(iter(q.values())) if q else self.base
            elif c == "pulse":
                self.period[n] = self.pulse_grid(n) if fixed.lower() == "auto" else self.base
            else:
                self.period[n] = self.base
        every = [self.base] + known
        self.periods = {p.exact for p in list(self.period.values()) + written} | (
            {Fraction(1)} if rootless and not known else set())
        self.known = every

    def pulse_values(self, n):
        k, p = self.sources[n]
        w = "design.blocks.%s." % n
        amp = self.num(n, p, "Amplitude")
        out = []
        for key in ("Period", "PulseWidth", "PhaseDelay"):
            v, e = number(p[key], w + key)
            if math.isinf(v):
                raise G.GraphError(BAD, w + key, "a finite value is required")
            out.append((e if e is not None else Fraction(v), v))
        (P, p_), (D, d_), (S, s_) = out
        if P <= 0 or D <= 0:
            raise G.GraphError(BAD, w + ("Period" if P <= 0 else "PulseWidth"), "a positive value is required, as in "
                               "Simulink")
        if p["PulseType"].casefold() == "time based" and D >= 100:
            raise G.GraphError(BAD, w + "PulseWidth", "the pulse width of a time-based pulse is a percentage below 100, "
                               "as in Simulink")
        return amp, out

    def pulse_grid(self, n):
        _, ((P, p), (D, d), (S, s)) = self.pulse_values(n)
        step = common_step([(P, p), (P * D / 100, p * d / 100), (S, s)])
        if step.value != float(step.exact):   # (0.3 / 3 is one double below 0.1: Simulink runs 24 steps of it, here came 3 with a clock of 1 s: 25 of 25 such designs, 28 December 2026)
            raise G.GraphError(NO, "design.blocks.%s.PulseWidth" % n, "a time-based pulse of Period %s and PulseWidth %s has the step %s, which is not the double nearest to its exact value, and "
                               "its sample times are not followed here: take another PulseWidth, such as 25 or 50, or PulseType Sample based with Period and PulseWidth in samples"
                               % (self.sources[n][1]["Period"], self.sources[n][1]["PulseWidth"], repr(step.value)))
        return step

    # ---- horizon
    def stop_time(self):
        t = self.req.get("stop_time")
        try:
            v = Fraction(str(t).strip()) if "/" not in str(t) else Fraction(str(t).split("/")[0]) / Fraction(str(t).split("/")[1])
        except (ValueError, ZeroDivisionError):
            raise G.GraphError(BAD, "stop_time", "a nonnegative decimal or rational time is required") from None
        if v < 0:
            raise G.GraphError(BAD, "stop_time", "a nonnegative decimal or rational time is required")
        return v

    def horizon(self):
        r = self.req
        if r.get("stop_time") is not None:
            if r.get("nsteps") is not None:
                raise G.GraphError(BAD, "stop_time", "give nsteps or stop_time, not both")
            return self.stop_time()
        if r.get("nsteps") is not None:
            if not isinstance(r["nsteps"], int) or isinstance(r["nsteps"], bool) or r["nsteps"] < 1:
                raise G.GraphError(BAD, "nsteps", "a positive integer is required")
            return (r["nsteps"] - 1) * min(self.periods) + next((p.offset[0] for p in self.known if p.offset), 0)
        ends = []
        for n, b in self.blocks.items():
            v = self.inputs.get(n)
            if n in self.sources or not isinstance(b, dict) or b.get("type") != "Inport" or not isinstance(v, dict):
                continue
            xs = next((v[k] for k in ("ints", "hex", "vals", "values") if isinstance(v.get(k), list)), None)
            if xs:
                t = str(b.get("SampleTime", "-1")).strip()
                p = Period(1) if t == "-1" else self.written_period(t, "design.blocks.%s.SampleTime" % n)
                if isinstance(p, Period):
                    ends.append((len(xs) - 1) * p.exact)
        if not ends:
            raise G.GraphError("MISSING_FIELD", "stop_time", "a design whose signals all come from source blocks needs "
                               "stop_time (or nsteps)")
        return min(ends)

    # ---- samples
    def samples(self, n, count):
        k, p = self.sources[n]
        T = self.period[n]
        w = "design.blocks.%s." % n
        num = lambda key, finite=True: self.num(n, p, key, finite)
        written = self.written_period(p[TS.get(k, "SampleTime")], w + "SampleTime") if TS.get(k, "SampleTime") else "continuous"
        if k == "Step":
            t = p["OutDataTypeStr"]
            if t not in ("double", "single"):
                raise G.GraphError(BAD if _FIXED.match(t) else NO, w + "OutDataTypeStr", "a Step outputs double or single "
                                   "here (Simulink rejects a fixed-point, integer or boolean type): put a Data Type "
                                   "Conversion after it")
            xs = W.step(T.times(count), num("Time"), num("InitialValue"), num("FinalValue"))
            return self.floats(xs, t, w)
        if k == "Sin":
            a, b = num("Amplitude"), num("Bias")
            if self.choice(n, p, "SineType", ("Time based", "Sample based")) == "Sample based":
                ns, off = num("Samples"), num("Offset")
                if ns != int(ns) or ns < 1:
                    raise G.GraphError(BAD, w + "Samples", "a positive whole number of samples is required, as in Simulink")
                if not isinstance(written, Period):
                    raise G.GraphError(BAD, w + "SampleTime", "a sample-based Sine Wave needs a positive sample time, as in "
                                       "Simulink")
                return self.floats(W.sine_samples(count, a, b, int(ns), off, T.offset[1] / T.value if T.offset else
                                                  0.0), "double", w)
            f, ph = num("Frequency"), num("Phase")
            if f < 0:
                raise G.GraphError(BAD, w + "Frequency", "a frequency is not negative, as in Simulink; negate the "
                                   "amplitude and the phase instead")
            return self.floats(W.sine_continuous(T.times(count), a, b, f, ph) if written == "continuous" else
                               W.sine_discrete(count, T.value, a, b, f, ph, T.first), "double", w)
        if k == "DiscretePulseGenerator":
            amp, ((P, p_), (D, d_), (S, s_)) = self.pulse_values(n)
            if self.choice(n, p, "PulseType", ("Time based", "Sample based")) == "Sample based":
                if any(x.denominator != 1 for x in (P, D, S)) or D > P:
                    raise G.GraphError(BAD, w + "Period", "a sample-based pulse counts its period, width and delay in whole "
                                       "samples, the width at most the period")
                if written == "continuous":
                    raise G.GraphError(NO, w + "SampleTime", "a sample-based pulse needs a positive sample time")
                return self.floats(W.pulse(count, amp, int(P), int(D), int(S)), "double", w)
            q = [p_ / T.value, p_ * d_ / 100 / T.value, s_ / T.value]
            off = [x - round(x) for x in q]
            if max(map(abs, off)) >= 1e-6:
                raise G.GraphError("UNSUPPORTED_RATE", w + "Period", "the period, pulse width and phase delay must be whole "
                                   "multiples of the fixed step; Simulink rejects the model")
            # rounding errors: native takes every excess up to 1.2e-9 steps, a deficit only while it is an ulp or two
            # and the pulse or delay of one step not at all (600 records, the recordings); the rest is open
            if s_ < 0 or s_ > 0 and round(q[2]) == 0 or any(round(x) == 1 and v < T.value for x, v in ((q[1], p_ * d_ / 100), (q[2], s_))) or \
                    max(off) > 1e-9 or off[2] < -1.1e-14 or min(off[0] / q[0], off[1] / q[1]) < -2 ** -51:
                raise G.GraphError(NO, w + "Period", "a period, pulse width or phase delay that misses whole steps by this "
                                   "much is not supported; write it with all digits or as an expression such as 100/3")
            q = [round(x) for x in q[:2]]
            if min(q) < 1:
                raise G.GraphError(NO, w + "PulseWidth", "a pulse shorter than one step is not supported")
            # the delay is counted by a truncated double quotient, the period and width by rounded ones
            return self.floats(W.pulse(count, amp, q[0], q[1], int(s_ / T.value)), "double", w)
        if k == "Ramp":
            return self.floats(W.ramp(T.times(count), num("slope"), num("start"), num("InitialOutput")), "double", w)
        if k in ("Clock", "DigitalClock"):
            return self.floats(T.times(count), "double", w)
        if k == "SignalGenerator":
            form = self.choice(n, p, "WaveForm", ("sine", "square", "sawtooth", "random"))
            a, f = num("Amplitude"), num("Frequency")
            if f <= 0:
                raise G.GraphError(BAD, w + "Frequency", "a positive frequency is required, as in Simulink")
            hertz = self.choice(n, p, "Units", ("rad/sec", "Hertz")) == "Hertz"
            if form == "random":   # its seed is the whole number of cycles per second
                return self.floats([a * x for x in W.uniform(count, f if hertz else f / W.PI2, -1.0, 1.0)], "double", w)
            return self.floats(W.generator(T.times(count), form, a, f, hertz), "double", w)
        if k == "UniformRandomNumber":
            lo, hi = num("Minimum"), num("Maximum")
            if lo >= hi:
                raise G.GraphError(BAD, w + "Minimum", "Minimum must lie below Maximum, as in Simulink")   # (native: at add_block / set_param already)
            return self.floats(W.uniform(count, self.seed(w, p, "Seed", num), lo, hi), "double", w)
        if k == "RandomNumber":
            v = num("Variance")
            if v < 0:
                raise G.GraphError(BAD, w + "Variance", "a variance is not negative, as in Simulink")   # (native: at add_block / set_param already)
            self.normal.append(n)
            return self.floats(W.normal(count, self.seed(w, p, "Seed", num), num("Mean"), v, self.nudge), "double", w)
        if k == "ChirpSignal":
            if num("T") <= 0:
                raise G.GraphError(NO, w + "T", "a positive target time is required")
            return self.floats(W.chirp(T.times(count), num("f1"), num("T"), num("f2")), "double", w)
        if k == "BandLimitedWhiteNoise":
            v = num("Cov")
            if v < 0:
                raise G.GraphError(NO, w + "Cov", "a noise power is not negative")
            self.normal.append(n)
            g = math.sqrt(v) / math.sqrt(T.value)
            return self.floats([x * g for x in W.normal(count, self.seed(w, p, "seed", num), 0.0, 1.0, self.nudge)], "double", w)
        if k == "RepeatingSequenceInterpolated":
            x, y = vector(p["TimeValues"], w + "TimeValues"), vector(p["OutValues"], w + "OutValues")
            if len(x) != len(y) or len(x) < 2 or x[0] < 0 or not all(a < b for a, b in zip(x, x[1:])) or not all(
                    map(math.isfinite, x + y)):
                raise G.GraphError(NO, w + "TimeValues", "two or more increasing times from 0 on and as many values are "
                                   "required")
            if p["OutDataTypeStr"] != "double":
                raise G.GraphError(NO, w + "OutDataTypeStr", "leave the output type at double and put a Data Type "
                                   "Conversion after the block")
            how = self.choice(n, p, "LookUpMeth", ("Interpolation-Use End Values", "Use Input Nearest", "Use Input Below",
                                                   "Use Input Above"))
            return self.floats(W.table_sequence(count, T.value, x, y, how.rsplit(" ", 1)[1].casefold()), "double", w)
        if k == "RepeatingSequence":
            x, y = vector(p["rep_seq_t"], w + "rep_seq_t"), vector(p["rep_seq_y"], w + "rep_seq_y")
            if len(x) != len(y) or len(x) < 2 or not all(a < b for a, b in zip(x, x[1:])) or not all(
                    map(math.isfinite, x + y)):
                raise G.GraphError(NO, w + "rep_seq_t", "two or more increasing times and as many values are required")
            return self.floats(W.repeating(T.times(count), x, y), "double", w)
        if k == "RepeatingSequenceStair":
            if written == "continuous":
                raise G.GraphError(NO, w + "tsamp", "a Repeating Sequence Stair needs a positive sample time")
            return self.stair(n, p, count, w)
        return self.workspace(n, p, T, count, w, written)

    def workspace(self, n, p, T, count, w, written):
        """inputs.<block>: {"time": [...] or null, and the samples as an Inport takes them}"""
        d = self.given.get(n)
        i = "inputs." + n
        if not isinstance(d, dict) or "time" not in d:
            raise G.GraphError("MISSING_FIELD", i, 'a From Workspace block takes {"time": [...] or null, "type": "double", '
                               '"vals": [...]} or {"time": ..., "s": 1, "wl": 16, "fl": 8, "ints": [...]}')
        d = dict(d)
        t = d.pop("time")
        ip = self.choice(n, p, "Interpolate", ("on", "off")) == "on"
        after = {"Extrapolation": "extrapolate", "Setting to zero": "zero", "Holding final value": "hold",
                 "Cyclic repetition": "cycle"}[self.choice(n, p, "OutputAfterFinalValue", (
                     "Extrapolation", "Setting to zero", "Holding final value", "Cyclic repetition"))]
        key = next((k for k in ("vals", "hex", "ints") if isinstance(d.get(k), list)), None)
        if key is None or not d[key]:
            raise G.GraphError("MISSING_FIELD", i, "samples are required")
        xs = d[key]
        ty = d.get("type")
        real = ty == "double"
        if ty == "double":
            try:
                xs = [struct.unpack(">d", bytes.fromhex(x))[0] for x in xs] if key == "hex" else [float(x) for x in xs]
            except (TypeError, ValueError, struct.error):
                raise G.GraphError("BAD_INPUT", i, "samples of type double are numbers, or 16 hex digits each") from None
            if not all(map(math.isfinite, xs)):
                raise G.GraphError(NO, i, "a NaN or infinite sample is not supported")
        elif key != "ints" or not all(isinstance(x, int) and not isinstance(x, bool) for x in xs):
            raise G.GraphError(NO, i, "From Workspace data is double, boolean or fixed-point (stored integers) here")
        want = p["OutDataTypeStr"]
        if want.replace(" ", "") != "Inherit:auto" and not (real and want == "double"):
            raise G.GraphError(NO, w + "OutDataTypeStr", "leave the output type at Inherit: auto (the data's type)")
        if after == "extrapolate" and not ip:
            raise G.GraphError(BAD, w + "OutputAfterFinalValue", "Simulink rejects Extrapolation with Interpolate off",
                               "Simulink:SimInput:FromwksNoExtrapWithoutInterp")
        if t is None:
            if ip or written == "continuous":
                raise G.GraphError(BAD, w + ("Interpolate" if ip else "SampleTime"), "data without a time vector needs "
                                   "Interpolate off and a positive sample time, as in Simulink")
            stamps = None
        else:
            if after == "cycle":
                raise G.GraphError(BAD, w + "OutputAfterFinalValue", "Simulink takes Cyclic repetition only for data without "
                                   "a time vector", "Simulink:SimInput:FromwksCyclicOnlyWithNoTime")
            if not isinstance(t, list) or len(t) != len(xs) or not all(
                    isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in t):
                raise G.GraphError("BAD_INPUT", i + ".time", "one finite time per sample is required")
            stamps = [float(x) for x in t]
            if any(a > b for a, b in zip(stamps, stamps[1:])):
                raise G.GraphError(BAD, i + ".time", "the times must not decrease, as in Simulink",
                                   "Simulink:SimInput:FromwksNonMontonicTime_ss")
            if ip and not real:
                raise G.GraphError(NO, w + "Interpolate", "only double data is interpolated here; set Interpolate off")
        ys = W.workspace(T.times(count), stamps, xs, ip, after, 0.0 if real else 0)
        if real:
            if not all(map(math.isfinite, ys)):
                raise G.GraphError(NO, i, "an extrapolated value beyond the double range")
            return self.floats(ys, "double", w)
        return dict({k: v for k, v in d.items()}, ints=ys)

    def floats(self, xs, t, w):
        if t == "single":
            try:
                return {"type": "single", "hex": [struct.pack(">f", x).hex() for x in xs]}
            except OverflowError:
                raise G.GraphError(NO, w + "OutDataTypeStr", "a value outside the single range") from None
        return {"type": "double", "hex": [bits(x) for x in xs]}

    def stair(self, n, p, count, w):
        vals = vector(p["OutValues"], w + "OutValues")
        t = p["OutDataTypeStr"]
        idx = [k % len(vals) for k in range(count)]
        if t in ("double", "single"):
            r = self.floats(vals, t, w)["hex"]
            return {"type": t, "hex": [r[i] for i in idx]}
        if t == "boolean":
            return {"type": "boolean", "ints": [int(vals[i] != 0) for i in idx]}
        ty = G._parse_fixdt(t) if t.startswith("fixdt") else None
        m = re.fullmatch(r"(u?)int(8|16|32|64)", t)
        ty = (0 if m[1] else 1, int(m[2]), 0) if m else ty
        if not ty:
            raise G.GraphError(NO, w + "OutDataTypeStr", "write the output type: double, single, boolean, an integer type "
                               "or fixdt(s,w,f)")
        s, wl, fl = ty
        lo, hi = (-(1 << wl - 1), (1 << wl - 1) - 1) if s else (0, (1 << wl) - 1)
        q = []
        for v in vals:   # up to one step above the range the value saturates, further out Simulink stops
            G._param_overflow(Fraction(v), ty, w + "OutValues", "the value",
                              mode=self.hw.get("ParameterOverflowMsg", G.PARAM_OVERFLOW_DEFAULT))
            q.append(min(max(math.floor(Fraction(v) * Fraction(2) ** fl + Fraction(1, 2)), lo), hi))
        if any(Fraction(x) / Fraction(2) ** fl != Fraction(v) for x, v in zip(q, vals)):
            self.info.setdefault("parameter_quantization", {})[w + "OutValues"] = {
                "written": p["OutValues"], "used": [float(Fraction(x) / Fraction(2) ** fl) for x in q], "type": t,
                "why": "rounded to the type's precision"}
        return {"s": s, "wl": wl, "fl": fl, "ints": [q[i] for i in idx]}

    def seed(self, w, p, key, num):
        """The dialog's seed; one that is no uint32 value is used after a conversion, of which native warns."""
        x = num(key)
        if not (x == math.floor(x) and 0 <= x < 2 ** 32):
            self.info.setdefault("parameter_quantization", {})[w + key] = {
                "written": str(p[key]), "used": min(max(math.floor(x), 0), 2 ** 32 - 1), "type": "uint32",
                "why": "rounded to the type's precision"}
        return x

    # ---- the run
    def answer(self):
        if self.req.get("cost"):
            raise G.GraphError(NO, "cost", "hardware cost is not computed for a design with source blocks or a "
                               "floating-point part")
        self.sources = {n: self.params(n) for n, b in self.blocks.items() if is_source(b)}
        self.clocks()
        stop = self.horizon()
        self.given = {n: self.inputs.pop(n) for n in list(self.inputs) if n in self.sources and
                      self.sources[n][0] == "FromWorkspace"}
        for n in self.sources:
            if n in self.inputs:
                raise G.GraphError("BAD_INPUT", "inputs." + n, "%s is a source block; it takes no input data" % n)
            c = self.period[n].count(stop)
            if c > MAX_SAMPLES:
                raise G.GraphError(NO, "stop_time", "%d samples of %s are more than this engine generates" % (c, n))
            self.inputs[n] = self.samples(n, c)
        for n in self.sources:
            self.blocks[n] = {"type": "Inport", "SampleTime": self.period[n].text()}
        alone = self.holds(stop)
        halves = self.complex_casts()
        try:
            res = _whole_casts(Split(self, stop).answer(), halves)
        except G.GraphError as e:
            halves = None if halves or e.code not in (NO, "UNSUPPORTED_RATE", "PORT_TYPE_INVALID") else fxfold.fold(self, stop)
            if halves is None:
                raise
            alone.update(self.unread())
            try:
                res = _whole_casts(Split(self, stop).answer(), halves)
            except G.GraphError:
                raise e from None
        for n, row in alone.items():   # a source that only fed holds: its own samples, where they are asked for
            res.setdefault("outputs", {})[n] = row
        for p in self.known:   # its stamps are multiples of the period as written
            if p.near:
                for n, row in (res.get("outputs") or {}).items():
                    if row.get("period") not in (None, "constant") and float(Fraction(row["period"])) == float(p.exact):
                        res["outputs"][n] = dict(row, period=str(Fraction(p.value)),
                                                 t=[str(Fraction(k * p.value)) for k in range(len(row["t"]))])
        for k, v in self.info.items():
            res.setdefault(k, {}).update(v)
        if self.sources:
            res["sources"] = {n: {"type": self.sources[n][0], "period": self.period[n].text()} for n in sorted(self.sources)}
            m = res.setdefault("metrics", {})
            m["source_base_step"] = str(Fraction(self.base.value))
            if len(self.periods) == 1:
                m["source_period"] = str(Fraction(next(p for p in list(self.period.values()) + self.known
                                                       if p.exact in self.periods).value))
                shift = next((p.first for p in self.known if p.offset), None)
                if shift:
                    m["source_offset"] = str(Fraction(shift))
            if self.req.get("stop_time") is not None:
                m["stop_time"] = str(stop)
        return res


    def holds(self, stop):
        """A Zero-Order Hold on a floating-point source, or on any source in a design of several rates, stands as a source at the hold's own period: its
        k-th sample is the source's at the tick of the hold's k-th hit, the time of a tick being its number times the
        base step (the recordings b1 - b3; the logged time is k times the hold's own period). A source left
        without a reader leaves the design; its row is returned when the request asks for every block."""
        left, held = {}, False
        for n, b in list(self.blocks.items()):
            into = [l for l in self.lines if isinstance(l, dict) and l.get("dst") == n]
            if not isinstance(b, dict) or b.get("type") != "ZeroOrderHold" or len(into) != 1 or \
                    into[0].get("src") not in self.sources or set(b) - {"type", "SampleTime"} - COSMETIC:
                continue
            s = into[0]["src"]
            p = self.written_period(b.get("SampleTime", "-1"), "design.blocks.%s.SampleTime" % n)
            T = self.period[s]
            if p == "inherited":   # the source's own hits (the recordings z1_zoh)
                p = T
            if isinstance(p, Period) and (T.exact / p.exact).denominator == 1 < T.exact / p.exact and \
                    self.sources[s][0] == "DiscretePulseGenerator" and "hex" in self.inputs[s]:
                # a pulse changes on its own coarser grid and holds in between (the recordings a1 F)
                m, xs = int(T.exact / p.exact), self.inputs[s]["hex"]
                if (p.count(stop) - 1) // m >= len(xs):
                    continue
                self.inputs[n] = dict(self.inputs[s], hex=[xs[k // m] for k in range(p.count(stop))])
                self.blocks[n], self.period[n], held = {"type": "Inport", "SampleTime": p.text()}, p, True
                self.lines = [l for l in self.lines if l is not into[0]]
                continue
            if not isinstance(p, Period) or (p.exact / T.exact).denominator != 1:
                continue
            step, count = int(p.exact / T.exact), p.count(stop)
            d = self.inputs[s]
            key = "hex" if "hex" in d else "ints"
            if key == "ints" and len(self.periods) == 1:
                continue
            if (count - 1) * step >= len(d[key]):
                continue
            row = dict(d, **{key: d[key][::step][:count]})
            self.inputs[n], self.blocks[n] = row, {"type": "Inport", "SampleTime": p.text()}
            self.period[n], held = p, True
            self.lines = [l for l in self.lines if l is not into[0]]
        if held:
            left = self.unread()
        if held:   # the periods that are left
            self.periods = {self.period[n].exact for n in self.blocks if n in self.period} | {
                p.exact for n, b in self.blocks.items() if isinstance(b, dict) and n not in self.period and
                b.get("type") != "Constant" for key in ("SampleTime", "tsamp", "samptime", "CountSampTime",
                                                        "OutPortSampleTime")
                for p in (self.written_period(b.get(key, "-1"), n),) if isinstance(p, Period)}
        return left

    def unread(self):
        """takes the sources nothing reads out of the design; their rows where the request asks for every block"""
        want, left = self.req.get("outputs", "outports"), {}
        for s in [n for n in self.period if n in self.blocks]:
            if not any(l.get("src") == s for l in self.lines if isinstance(l, dict)) and \
                    not (isinstance(want, list) and s in want):
                T, d = self.period[s], self.inputs.pop(s)
                del self.blocks[s]
                if want == "all":
                    key = "hex" if "hex" in d else "ints"
                    left[s] = dict({k: v for k, v in d.items() if k in ("type", "s", "wl", "fl")}, period=str(Fraction(T.value)),
                                   t=[str(Fraction(t)) for t in T.times(len(d[key]))],
                                   **{"bool" if d.get("type") == "boolean" else key: d[key]})
        return left

    def complex_casts(self):
        """Two floating-point sources joined by a Real-Imag to Complex that goes only into casts with a written fixed-point
        type: each cast works on the real and on the imaginary part (the recordings cc_*), so the parts are cast
        first and joined after. {name of a half: the cast it belongs to}"""
        halves = {}
        for r, b in list(self.blocks.items()):
            if not isinstance(b, dict) or b.get("type") != "RealImagToComplex" or \
                    str(b.get("Input", "Real and imag")) != "Real and imag" or set(b) - {"type", "Input"} - COSMETIC:
                continue
            if not all(isinstance(l, dict) for l in self.lines) or isinstance(self.req.get("outputs"), list):
                break
            into = {port(l): l for l in self.lines if l.get("dst") == r}
            casts = [l.get("dst") for l in self.lines if l.get("src") == r]
            if set(into) != {1, 2} or not casts or len(set(casts)) != len(casts) or any(
                    self.blocks.get(l.get("src"), {}).get("type") != "Inport" or
                    self.inputs.get(l["src"], {}).get("type") != "double" for l in into.values()) or any(
                    self.blocks[d].get("type") != "DataTypeConversion" or str(self.blocks[d].get("OutDataTypeStr")).strip() == "boolean"
                    or not _FIXED.match(str(self.blocks[d].get("OutDataTypeStr", ""))) for d in casts):
                continue
            self.lines = [l for l in self.lines if r not in (l["src"], l["dst"])]
            for d in casts:
                for k, tail in ((1, "/re"), (2, "/im")):
                    self.blocks[d + tail] = dict(self.blocks[d])
                    self.lines += [dict(into[k], dst=d + tail, dport=1), {"src": d + tail, "dst": d, "dport": k}]
                    halves[d + tail] = d
                self.blocks[d] = {"type": "RealImagToComplex"}
            del self.blocks[r]
        return halves


def _whole_casts(x, halves):
    """a reply in which the two halves of a complex cast are one block again"""
    if not halves:
        return x
    if isinstance(x, dict):
        x = {k: _whole_casts(v, halves) for k, v in x.items() if k not in halves}
        return dict(x, block=halves[x["block"]]) if x.get("block") in halves else x
    return [_whole_casts(v, halves) for v in x] if isinstance(x, list) else x


class Split:
    """The floating-point front of a design on its own, the rest behind its written casts as a fixed-point design."""
    def __init__(self, run, stop):
        self.run, self.stop = run, stop
        self.blocks, self.lines, self.inputs = run.blocks, run.lines, run.inputs
        self.multi = len(run.periods) > 1

    def call(self, blocks, lines, inputs, outputs, period, extra=None):
        """one engine run of a sub-design: over the horizon, or its number of steps when it has one rate"""
        run = self.run
        names = [n for n, b in blocks.items() if isinstance(b, dict) and b.get("type") in ("Inport", "Outport")]
        order = {}
        for n in names:   # root port numbers of the sub-design
            t = blocks[n]["type"]
            order[t] = order.get(t, 0) + 1
            if "Port" in blocks[n]:
                blocks[n] = dict(blocks[n], Port=str(order[t]))
        for n, b in blocks.items():   # one spelling per period: the engine reads "0.1" and "1/10" as two rates
            t = str(b.get("SampleTime", "-1")).strip() if isinstance(b, dict) and b.get("type") == "Inport" else "-1"
            if t != "-1":
                w = run.written_period(t, "design.blocks.%s.SampleTime" % n)
                if isinstance(w, Period):
                    blocks[n] = dict(b, SampleTime=w.text())
        r = {"design": dict({k: v for k, v in run.design.items() if k not in ("blocks", "lines")}, blocks=blocks, lines=lines),
             "inputs": inputs, "outputs": outputs}
        r.update(extra or {})
        hw = {k: v for k, v in run.hw.items() if k != "FixedStep"}
        if hw:
            r["hw"] = hw
        if period is not None:
            try:
                return run.handle(dict(r, nsteps=period.count(self.stop)))
            except G.GraphError as e:
                if e.where != "nsteps":   # (a Rate Transition or another block with a period of its own: elapsed time)
                    raise
        try:
            return run.handle(dict(r, stop_time=str(self.stop)))
        except G.GraphError as e:
            if e.code != BAD or e.where != "stop_time":
                raise
        try:
            return run.handle(dict(r, nsteps=(period or run.base).count(self.stop)))
        except G.GraphError as e:
            if e.where != "nsteps":
                raise
            raise G.GraphError(NO, "stop_time", "the steps up to this stop time are not settled for these sample times; write "
                               "hw.FixedStep and a stop time that is a multiple of it")

    def answer(self):
        req = self.run.req
        want = req.get("outputs", "outports")
        single = None if self.multi else next(iter(p for p in self.run.known if p.exact in self.run.periods), None)
        every = {k: req[k] for k in ("diagnostics", "engine", "detail") if k in req}
        first = None
        try:
            res = self.call(dict(self.blocks), self.lines, {k: v for k, v in self.inputs.items()}, want, single, every)
            return self.whole(res)
        except G.GraphError as e:
            if e.code not in (NO, "UNSUPPORTED_RATE", "PORT_TYPE_INVALID"):
                raise
            first = e
        parts = self.front()
        try:
            if parts is None:
                raise first
            return self.join(parts, want, every, first)
        except G.GraphError as e:
            if e.code == NO and "not recorded" in e.message and self.run.sources:
                # for these blocks the conversion does not help: they are not computed in double here, and Simulink
                # refuses most of them on fixed point (R13 C8: r_expd, r_expdtc, r_roundd, r_sin, v_dblsqrt)
                kind = next((b.get("type") for k, b in self.blocks.items() if isinstance(b, dict) and
                             e.where.startswith("design.blocks.%s" % k) and b.get("type") in INSTEAD), None)
                tail = INSTEAD[kind] if kind else "a Data Type Conversion with a written type after each source gives a " \
                    "design this engine runs"
                raise G.GraphError(e.code, e.where, e.message + "; " + tail) from None
            raise

    def whole(self, res):
        if self.multi:
            for row in (res.get("outputs") or {}).values():
                if "period" not in row:
                    raise G.GraphError(NO, "sample times", "the engine gave no period for an output of a design with "
                                       "more than one rate")
        return res

    def front(self):
        """(components, casts): the floating-point region grown from the floating-point Inports; None when one of its
        blocks also takes a signal from outside it, or when no written cast separates it from anything"""
        feeds = {}
        for l in self.lines:
            if not isinstance(l, dict) or l.get("src") not in self.blocks or l.get("dst") not in self.blocks:
                return None
            feeds.setdefault(l["dst"], []).append(l["src"])
        region = set(_float_inports(self.blocks, self.inputs))
        if not region:
            return None
        casts, todo, controls = set(), list(region), set()
        while todo or controls:
            if not todo:   # Switches reached at their control alone: they stay with the fixed-point part
                todo = [d for d in controls if any(l["dst"] == d and l["src"] in region and port(l) != 2 for l in self.lines)
                        or not self.plain_control(d)]
                if not todo:
                    break
                controls -= set(todo)
                region |= set(todo)
            n = todo.pop()
            for l in self.lines:
                d = l["dst"]
                if l["src"] != n or d in region or d in casts or d in controls:
                    continue
                t = self.blocks[d].get("type")
                if t == "DataTypeConversion" and _FIXED.match(str(self.blocks[d].get("OutDataTypeStr", ""))) or \
                        t in ("CompareToZero", "CompareToConstant") and edge(self.blocks[d]):
                    casts.add(d)
                elif t == "Switch" and port(l) == 2:
                    controls.add(d)
                else:
                    region.add(d)
                    todo.append(d)
        self.controls = {d: next(l["src"] for l in self.lines if l["dst"] == d and port(l) == 2) for d in controls}
        for n, b in self.blocks.items():   # constants that feed this region alone belong to it
            out = [l["dst"] for l in self.lines if l["src"] == n]
            if b.get("type") == "Constant" and out and all(d in region for d in out):
                region.add(n)
        for n in region | casts:
            if any(s not in region for s in feeds.get(n, [])):
                return None
        group = {n: n for n in region | casts}

        def root(x):
            while group[x] != x:
                x = group[x]
            return x
        for n in region | casts:
            for s in feeds.get(n, []):
                group[root(n)] = root(s)
        comps = {}
        for n in self.blocks:
            if n in group:
                comps.setdefault(root(n), []).append(n)
        return list(comps.values()), casts

    def plain_control(self, n):
        """whether the Switch's control decision can be taken from a floating-point sample on its own"""
        b = self.blocks[n]
        try:
            v, _ = number(b.get("Threshold", "0"), n)
        except G.GraphError:
            return False
        return math.isfinite(v) and str(b.get("Criteria", "u2 > Threshold")).strip() in CONTROL and \
            str(b.get("SampleTime", "-1")).strip() == "-1"

    def join(self, parts, want, every, first):
        comps, casts = parts
        run = self.run
        outports = [n for n, b in self.blocks.items() if isinstance(b, dict) and b.get("type") == "Outport"]
        names = list(outports) if want in ("outports", None) else list(self.blocks) if want == "all" else want
        if not isinstance(names, list) or any(n not in self.blocks for n in names):
            raise first
        rows, types, kept, unchecked, events, kept_controls, expected = {}, {}, {}, [], {}, {}, []
        elements = {}   # output -> the rows of its elements, for a vector signal
        for comp in comps:
            roots = [n for n in comp if self.blocks[n].get("type") == "Inport"]
            if not roots:
                raise first
            own = {n: edge(self.blocks[n]) for n in comp if n in casts}
            own = {n: f for n, f in own.items() if f}
            periods = {run.written_period(self.blocks[n].get("SampleTime", "1"), "design.blocks.%s.SampleTime" % n).exact
                       for n in roots}
            if len(periods) != 1:
                raise G.GraphError("UNSUPPORTED_RATE", "sample times", "floating-point signals of different sample periods "
                                   "meet (%s); that is not supported" % ", ".join(sorted(roots)))
            if any(str(self.blocks[n].get("SampleTime", "-1")).strip() not in ("-1",) and n not in roots for n in comp):
                raise first
            p = next((x for x in run.known + list(run.period.values()) if x.exact in periods), Period(1))
            blocks = {n: dict(self.blocks[n]) for n in comp if n not in own}
            lines = [l for l in self.lines if l["dst"] in blocks]
            tap = {}
            for n in comp:
                need = n in casts or n in names and self.blocks[n].get("type") != "Outport"
                extra = [n] if need and n not in own else []
                if n in casts:
                    extra += [l["src"] for l in self.lines if l["dst"] == n]
                if n in self.controls.values():
                    extra.append(n)
                for x in extra:
                    if x not in tap:
                        tap[x] = "zz_tap_%d" % len(tap)
                        while tap[x] in self.blocks:
                            tap[x] += "_"
            if any(int(l.get("sport", 1)) != 1 for l in lines if str(l.get("sport", 1)).isdigit()) or \
                    any(not str(l.get("sport", 1)).isdigit() for l in lines):
                raise first
            for x, t in tap.items():
                blocks[t] = {"type": "Outport"}
                lines = lines + [{"src": x, "dst": t}]
            for b in blocks.values():
                b.pop("Port", None)
            res = self.call(blocks, lines, {n: self.inputs[n] for n in roots}, "outports", p,
                            {"engine": "auto"} if "engine" in every else None)
            for n, t in (res.get("compiled_types") or {}).items():
                if n in self.blocks:
                    types[n] = t
            for n in comp:
                if self.blocks[n].get("type") == "Outport":
                    rows[n] = self.stamp(res["outputs"][n], p)
            for x, t in tap.items():
                rows[x] = self.stamp(res["outputs"][t], p)
            for n, f in own.items():
                src = rows[next(l["src"] for l in self.lines if l["dst"] == n)]
                xs = self.reals(src, first)
                rows[n] = self.stamp(f(xs, True) if src.get("type") == "single" and self.blocks[n]["type"] == "CompareToConstant"
                                     else f(xs), p)
                types[n] = rows[n]["type"]
            for n, src in self.controls.items():
                if src in comp:
                    b = self.blocks[n]
                    row = self.stamp(decide(self.reals(rows[src], first), CONTROL[str(b.get("Criteria", "u2 > Threshold")).strip()],
                                            number(b.get("Threshold", "0"), n)[0] if "~=" not in str(b.get("Criteria", "")) else 0.0,
                                            "boolean"), p)
                    kept_controls[n] = (row, p)
            for n in comp:
                if n in casts:
                    kept[n] = (rows[n], p)
                    if self.blocks[n]["type"] != "DataTypeConversion":
                        continue
                    ev = events[n] = self.events(n, next(l["src"] for l in self.lines if l["dst"] == n), rows)
                    if (ev[0] or ev[1]) and not ev[4] and n in own and \
                            str(self.blocks[n]["OutDataTypeStr"]).strip().startswith("fixdt"):
                        # recorded (the recordings k_warn): one warning at the first sample outside the type
                        expected.append({"block": n, "id": "SimulinkFixedPoint:util:" + (
                            "Overflowoccurred" if ev[0] else "Saturationoccurred"), "when": "run",
                            **({"first_time": rows[n]["t"][ev[2] if ev[0] else ev[3]]} if self.multi else
                               {"first_step": ev[2] if ev[0] else ev[3]})})
                    elif ev[0] or ev[1] or ev[4]:
                        unchecked.append({"block": n, "why": "the block casts a floating-point sample outside its type; "
                                          "whether Simulink warns is not evaluated"})
                elif self.blocks[n].get("type") not in ("Inport", "Outport"):
                    unchecked.append({"block": n, "why": "the floating-point path does not evaluate Simulink warnings"})
            for k in ("parameter_quantization", "assumed_defaults", "ignored_parameters", "nan_outputs"):
                if res.get(k):
                    part = {a: b for a, b in res[k].items() if not str(a).startswith("zz_tap_")} if isinstance(res[k], dict) else None
                    if part:
                        run.info.setdefault(k, {}).update(part)
        inside = {n for c in comps for n in c}
        rest = {n: dict(b) for n, b in self.blocks.items() if n not in inside}
        res = {"status": "ok"}
        if rest:
            inputs = {n: v for n, v in self.inputs.items() if n not in inside}
            lines = [l for l in self.lines if l["dst"] in rest and l["dst"] not in inside]
            for n, (row, p) in kept_controls.items():
                c = "zz_ctl_" + n
                kept[c] = (row, p)
                rest[n] = dict({k: v for k, v in rest[n].items() if k != "Threshold"}, Criteria="u2 ~= 0")
                lines = [dict(l, src=c, sport=1) if l["dst"] == n and port(l) == 2 else l for l in lines]
            for n, (row, p) in kept.items():
                rest[n] = {"type": "Inport", "SampleTime": p.text()}
                inputs[n] = {"type": "boolean", "ints": [int(x) for x in row["bool"]]} if "bool" in row else \
                    {"s": row["s"], "wl": row["wl"], "fl": row["fl"], "ints": row["ints"]}
            used = {l["src"] for l in lines}
            for n in kept:
                if n not in used:
                    del rest[n], inputs[n]
            ask = "outports" if want in ("outports", None) else "all" if want == "all" else \
                [n for n in names if n in rest and n not in kept]
            periods = {run.written_period(b["SampleTime"], n).exact for n, b in rest.items()
                       if b.get("type") == "Inport" and "SampleTime" in b}
            written = {str(b.get("SampleTime")) for n, b in rest.items() if b.get("type") not in ("Inport", "Constant")
                       and str(b.get("SampleTime", "-1")).strip() not in ("-1", "inf")}
            one = next((x for x in run.known + list(run.period.values()) if x.exact in periods), None) \
                if len(periods) == 1 and not written else None
            if ask == []:
                ask = "all"
            res = self.call(rest, lines, inputs, ask, one, every)
            for n, row in (res.get("outputs") or {}).items():
                if n in names and n not in rows:
                    rows[n] = self.stamp(row, one)
                elif n not in names and element(n) in names and element(n) not in rows:   # a vector: one row per element
                    elements.setdefault(element(n), {})[n] = self.stamp(row, one)
                elif n[-3:] in (".re", ".im") and n[:-3] in names and n[:-3] not in rows:   # a complex output: its two parts
                    elements.setdefault(n[:-3], {})[n] = self.stamp(row, one)
            for n, t in (res.get("compiled_types") or {}).items():
                types.setdefault(n, t)
            for v in res.values():   # the stand-ins of the controls are not blocks of the request
                if isinstance(v, dict):
                    for c in [k for k in v if str(k).startswith("zz_ctl_")]:
                        del v[c]
        else:
            res["metrics"] = {"nsteps": max(len(self.data(r)) for r in rows.values()), "nblocks": len(self.blocks),
                              "engine": "python-float"}
            res["simulink_warnings"] = {"expected": [], "unchecked": [], "overflow_evaluated": True}
        missing = [n for n in names if n not in rows and n not in elements]
        if want == "all":   # wiring has no samples of its own: the blocks it leads to carry them
            missing = [n for n in missing if self.blocks[n].get("type") not in ("Mux", "Demux", "Selector")]
            names = [n for n in names if n in rows or n in elements]
        if missing:
            raise G.GraphError(NO, "outputs", "no recorded signal for %s" % ", ".join(missing[:5]))
        res["outputs"] = {k: row for n in names for k, row in (elements[n].items() if n in elements else ((n, rows[n]),))}
        res["compiled_types"] = {n: types[n] for n in self.blocks if n in types}
        sw = res.setdefault("simulink_warnings", {"expected": [], "unchecked": [], "overflow_evaluated": False})
        old = {u.get("block") for u in sw.get("unchecked") or []}
        sw["unchecked"] = (sw.get("unchecked") or []) + [u for u in unchecked if u["block"] not in old]
        sw["expected"] = sorted((sw.get("expected") or []) + expected, key=lambda e: (str(e.get("block")), str(e.get("id"))))
        res["metrics"]["float_part"] = sorted(inside)
        self.count_casts(res, events, rows)
        return res

    def count_casts(self, res, events, rows):
        """the casts' own overflows in the diagnostics of the fixed-point part"""
        dg = res.get("diagnostics")
        if not isinstance(dg, dict) or not isinstance(dg.get("blocks"), dict) or not isinstance(dg.get("summary"), dict):
            return
        top = dg["summary"]
        for n, (w, s, fw, fs, _) in sorted(events.items()):
            if self.multi:   # times in seconds, as the multirate diagnostics give them
                fw, fs = (None if k is None else rows[n]["t"][k] for k in (fw, fs))
            key = "time" if self.multi else "step"
            dg["blocks"][n] = {"wraps": w, "saturations": s, "first_wrap_" + key: fw, "first_saturation_" + key: fs,
                               "type": rows[n]["type"]}
            for key, total, c in (("blocks_wrapped", "total_wraps", w), ("blocks_saturated", "total_saturations", s)):
                if c and isinstance(top.get(key), list):
                    top[key] = sorted(set(top[key]) | {n})
                    top[total] = top[total] + c if isinstance(top.get(total), int) else top.get(total)

    def reals(self, row, first):
        if row.get("type") not in ("double", "single"):
            raise first
        xs = [struct.unpack(">d" if len(h) == 16 else ">f", bytes.fromhex(h))[0] for h in row["hex"]]
        if not all(map(math.isfinite, xs)):
            raise first
        return xs

    @staticmethod
    def data(row):
        return row.get("ints") or row.get("bool") or row.get("hex") or []

    def stamp(self, row, p):
        if self.multi and "period" not in row:
            if p is None:
                raise G.GraphError(NO, "sample times", "an output without a period in a design with more than one rate")
            row = dict(row, period=str(Fraction(p.value)), t=[str(Fraction(t)) for t in p.times(len(self.data(row)))])
        return row

    def events(self, n, src, rows):
        """(wraps, saturations, first wrap, first saturation, open): the cast's samples that leave its type, by its own
        rounding; open when a sample's result is not the one this count expects (a NaN, an infinity)"""
        row, x, b = rows[n], rows[src], self.blocks[n]
        out = [0, 0, None, None, False]
        if "bool" in row or x.get("type") not in ("double", "single"):
            return out
        fmt = ">d" if x["type"] == "double" else ">f"
        lo, hi = (-(1 << row["wl"] - 1), (1 << row["wl"] - 1) - 1) if row["s"] else (0, (1 << row["wl"]) - 1)
        scale = Fraction(2) ** row["fl"]
        sat = str(b.get("SaturateOnIntegerOverflow", "off")).strip() == "on"
        mode = str(b.get("RndMeth", "Floor")).strip()
        for k, h in enumerate(x["hex"]):
            v = struct.unpack(fmt, bytes.fromhex(h))[0]
            if not math.isfinite(v):
                out[4] = True
                continue
            r = _round(Fraction(v) * scale, mode)
            if lo <= r <= hi:
                out[4] = out[4] or r != row["ints"][k]
                continue
            i = int(sat)
            out[i] += 1
            out[2 + i] = k if out[2 + i] is None else out[2 + i]
        return out


CONTROL = {"u2 >= Threshold": ">=", "u2 > Threshold": ">", "u2 ~= 0": "~="}
RELOP = {"==": lambda a, b: a == b, "~=": lambda a, b: a != b, "<": lambda a, b: a < b, "<=": lambda a, b: a <= b,
         ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}
ROUND = ("Floor", "Nearest", "Zero", "Ceiling", "Round", "Convergent", "Simplest")


def element(name):
    """the output an element row such as 'y[2]' belongs to"""
    m = re.fullmatch(r"(.+)\[[1-9][0-9]*\]", name)
    return m[1] if m else None


def port(l):
    return int(l.get("dport", 1)) if str(l.get("dport", 1)).isdigit() else 0


def decide(xs, op, c, out):
    ys = [int(RELOP[op](x, c)) for x in xs]
    return {"type": "boolean", "bool": ys} if out == "boolean" else {"type": "fixdt(0,8,0)", "s": 0, "wl": 8, "fl": 0, "ints": ys}


def single_value(c):
    try:
        return struct.unpack(">f", struct.pack(">f", c))[0]
    except OverflowError:
        raise G.GraphError(NO, "const", "a constant outside the single range against a single signal") from None


def edge(b):
    """a function from floating-point samples to the block's output row, for a block that takes one such signal to a
    fixed-point or boolean one; None when its settings are not covered here"""
    p = {k: str(v).strip() for k, v in b.items() if k not in COSMETIC and k not in ("type", "LockScale", "ZeroCross")}
    if p.pop("SampleTime", "-1") != "-1" or p.pop("OutMin", "[]") not in ("[]", "") or p.pop("OutMax", "[]") not in ("[]", ""):
        return None
    out = p.pop("OutDataTypeStr", "boolean")
    if b["type"] in ("CompareToZero", "CompareToConstant"):
        op = p.pop("relop", "<=")
        try:
            c = 0.0 if b["type"] == "CompareToZero" else number(p.pop("const", "3.0"), "const")[0]
        except G.GraphError:
            return None
        if p or op not in RELOP or out not in ("boolean", "uint8") or not math.isfinite(c):
            return None
        # a single signal is compared with the constant as a single (the recordings)
        return lambda xs, single=False: decide(xs, op, single_value(c) if single else c, out)
    mode, sat = p.pop("RndMeth", "Floor"), p.pop("SaturateOnIntegerOverflow", "off")
    if p.pop("ConvertRealWorld", "Real World Value (RWV)") != "Real World Value (RWV)" or p or mode not in ROUND or \
            sat not in ("on", "off"):
        return None
    if out == "boolean":
        return lambda xs: decide(xs, "~=", 0.0, out)
    m = re.fullmatch(r"fixdt\(\s*([01]|true|false)\s*,\s*(\d+)\s*,\s*([+-]?\d+)\s*\)", out)
    i = re.fullmatch(r"(u?)int(8|16|32)", out)
    if not m and not i:
        return None
    sg, wl, fl = (int(m[1] in ("1", "true")), int(m[2]), int(m[3])) if m else (int(not i[1]), int(i[2]), 0)
    if not 1 + sg <= wl <= CAST_BITS or abs(fl) > 200:
        return None
    lo, scale = -sg << wl - 1, Fraction(2) ** fl

    def cast(xs):
        ys = [_round(Fraction(x) * scale, mode) for x in xs]
        ys = [min(max(y, lo), lo + (1 << wl) - 1) if sat == "on" else (y - lo) % (1 << wl) + lo for y in ys]
        return {"type": "fixdt(%d,%d,%d)" % (sg, wl, fl), "s": sg, "wl": wl, "fl": fl, "ints": ys}
    return cast


CAST_BITS = 53


def _round(q, mode):
    f = math.floor(q)
    d = q - f
    if mode == "Floor" or d == 0:
        return f
    if mode == "Ceiling":
        return f + 1
    if mode in ("Zero", "Simplest"):
        return f if q > 0 else f + 1
    if d != Fraction(1, 2):
        return f + (d > Fraction(1, 2))
    return f + 1 if mode == "Nearest" else f + (q > 0) if mode == "Round" else f + (f & 1)
