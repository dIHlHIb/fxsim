"""Discrete PID Controller mask. Resolve library defaults before selecting paths."""
import difflib
import json
import math
import re
import sys
from fractions import Fraction

import fxgraph_lib as G
from pid_names import MIXED, SPELLINGS as TYPES

HOST = "Intel->x86-64 (Windows64)"
EXPORT = "Discrete PID Controller supports draft export only with mode=script."
FE, BE, TR = "Forward Euler", "Backward Euler", "Trapezoidal"
BACK = "back-calculation"
TIMES = (.03125, .0625, .125, .25, .375, .5, 1, 2)
EXTRA = (.1875, .3125, .625, .75, .875, 1.5)
ORDINARY = (8, 16, 32)
MULTIPLE = "MATLAB:MException:MultipleErrors"
I0 = "InitialConditionForIntegrator"
D0 = "InitialConditionForFilter"
PREV = "DifferentiatorICPrevScaledInput"
LOW, HIGH = "LowerSaturationLimit", "UpperSaturationLimit"
PIN = "fixdt(1,16,12)"
DEFAULTS = dict(
    Controller="PID", Form="Parallel", TimeDomain="Discrete-time", SampleTime="-1",
    UseExternalTs="off", UseExternalDerivative="off", IntegratorMethod=FE, FilterMethod=FE, ControllerParametersSource="internal",
    P="1", I="1", D="0", UseKiTs="off", UseFilter="on", N="100",
    InitialConditionSource="internal", InitialConditionSetting="Auto",
    InitialConditionForIntegrator="0", InitialConditionForFilter="0", DifferentiatorICPrevScaledInput="0",
    ExternalReset="none", LimitOutput="off", SatLimitsSource="internal",
    LowerSaturationLimit="-Inf", UpperSaturationLimit="Inf", AntiWindupMode="none", Kb="1",
    LimitIntegratorOutput="off", LowerIntegratorSaturationLimit="-Inf", UpperIntegratorSaturationLimit="Inf",
    TrackingMode="off", Kt="1", ZeroCross="on", IgnoreLimit="off", LinearizeAsGain="off",
    RndMeth="Floor", SaturateOnIntegerOverflow="off", LockScale="off", Precision="Inherit",
    IntegratorContinuousStateAttributes="", FilterContinuousStateAttributes="",
    IntegratorStateIdentifier="", FilterStateIdentifier="",
    IntegratorStateMustResolveToSignalObject="off", FilterStateMustResolveToSignalObject="off")
CHOICES = dict(
    Controller=("P", "I", "PD", "PI", "PID"), Form=("Parallel", "Ideal"),
    IntegratorMethod=(FE, BE, TR), FilterMethod=(FE, BE, TR),
    ExternalReset=("none", "rising", "falling", "either", "level"),
    InitialConditionSource=("internal", "external"), AntiWindupMode=("none", "clamping", BACK),
    RndMeth=("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest"),
    **{k: ("off", "on") for k in ("UseKiTs", "UseFilter", "LimitOutput", "ZeroCross", "SaturateOnIntegerOverflow")})
NUMBERS = ("P", "I", "D", "N", "Kb", I0, D0, PREV, LOW, HIGH)
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def controller(req):
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if isinstance(blocks, dict):
        inputs = req.get("inputs")
        if isinstance(inputs, dict) and any(isinstance(x, dict) and x.get("type") in ("single", "double")
                                            for x in inputs.values()):
            return None
        return next((n for n, b in blocks.items() if isinstance(b, dict) and b.get("type") in TYPES), None)


def require(ok, where, fix, *ids):
    if not ok:
        err = G.GraphError("SIMULINK_ERROR" if ids else "UNSUPPORTED", where, f"{where} requires {fix}")
        if ids:
            err.more = {"error_id": " ".join(ids)}
        raise err


def number(v, where):
    require(isinstance(v, str) and DECIMAL.fullmatch(v), where, "a quoted decimal literal")
    x = float(v)
    require(math.isfinite(x) and (abs(x) >= sys.float_info.min or
            (not x and not re.search("[1-9]", v.lower().split("e")[0]))),
            where, "a normal binary64 value or zero")
    return Fraction(x)


def precision(text, where):
    if text in ("int16", "int32"):
        return 1, int(text[3:]), 0
    m = re.fullmatch(r"fixdt\(\s*([01])\s*,\s*([0-9]{1,3})\s*,\s*(-?[0-9]{1,3})\s*\)", text)
    require(m, where, f"one common binary-point grid such as {PIN}")
    s, w, f = map(int, m.groups())
    require(2 <= w <= 64 and -2 <= f <= w+2, where, f"2..64 bits and F=-2..W+2, e.g. {PIN}")
    return s, w, f


class Dialog:
    def __init__(self, name, block):
        self.extended = self.library = False     # (library: fixed point, and the types are not all one: pid_inner.py)
        block = dict(block)
        self.fields = json.loads(block.pop(MIXED, "{}"))     # (the type fields that say something of their own)
        self.where = f"design.blocks.{name}."
        for k, v in block.items():
            if k == "type":
                continue
            if k not in DEFAULTS:
                near = difflib.get_close_matches(k.lower(), [x.lower() for x in DEFAULTS], 1, .85)
                suggestion = next((x for x in DEFAULTS if near and x.lower() == near[0]), None)
                self.check(False, k, f"the spelling {suggestion}" if suggestion else
                           f"removal (use Precision={PIN} for all types)" if "DataType" in k else "removal")
            self.check(isinstance(v, str), k, f"a string, e.g. {DEFAULTS[k]!r}")
        b = self.b = {**DEFAULTS, **block}
        self.values = {}
        for k, default in DEFAULTS.items():
            if k in NUMBERS:
                if k in (LOW, HIGH) and b[k] == default:
                    continue
                self.values[k] = number(b[k], self.where+k)
            elif k not in ("SampleTime", "Precision"):
                options = CHOICES.get(k, (default,))
                self.check(b[k] in options, k, " or ".join(map(repr, options)))
        self.grid = None if b["Precision"] == "Inherit" else precision(b["Precision"], self.where+"Precision")
        c = self.c = b["Controller"]
        self.ideal = b["Form"] == "Ideal"
        self.im = b["IntegratorMethod"]
        self.fm = b["FilterMethod"] if "D" in c and b["UseFilter"] == "on" else None
        self.d0 = D0 if self.fm else PREV
        self.limited = b["LimitOutput"] == "on"
        self.aw = b["AntiWindupMode"]
        self.external = b["InitialConditionSource"] == "external"
        self.reset = b["ExternalReset"]
        self.ki_ts = b["UseKiTs"] == "on"
        self.check(not self.ideal or c in ("PI", "PD", "PID"), "Form", "Parallel for "+c)
        self.check("I" in c or not self.ki_ts, "UseKiTs", "off without an integral branch")
        self.check(c != "P" or self.reset == "none", "ExternalReset", "none for P")
        self.check(c != "P" or not self.external, "InitialConditionSource", "internal for P")
        self.check(self.aw == "none" or (self.limited and c in ("PI", "PID")),
                   "AntiWindupMode", "none unless LimitOutput=on for PI or PID")
        self.ports = ["x"] + (["rst"] if self.reset != "none" else [])
        if self.external:
            self.ports.extend(k+"0" for k in "ID" if k in c)

    def check(self, ok, field, fix, *ids):
        require(ok, self.where+field, fix, *ids)

    def start_within_limits(self, fixed):
        """A state starts at 0. Where 0 is outside the output limits, the block stops while it reads its own dialog: 7 designs of PD1's request 03
        (PI, PID, and PD with a filter; the lower limit above 0; none, clamping and back-calculation). P has no state and runs (d016)."""
        if not self.limited or self.c == "P" or self.external or LOW not in self.values or HIGH not in self.values or self.values[LOW] <= 0 <= self.values[HIGH]:
            return
        above = self.values[LOW] > 0
        seen = above and fixed and ("I" in self.c or self.fm) and self.c != "I"
        self.check(False, LOW if above else HIGH, f"0 or {'less' if above else 'more'}: the states of this controller start at 0, and that must lie between the output limits"
                   +(". Simulink stops at setup" if seen else ""), *(("Simulink:Masking:Bad_Init_Commands",) if seen else ()))

    def interval(self, k, lo, hi):
        if k not in self.values or not lo <= self.values[k] <= hi:
            target = min(max(self.values.get(k, lo), lo), hi)
            self.check(False, k, f"a value in [{lo}, {hi}], e.g. {float(target)}")

    def validate(self, t, types, signals, clock_extension=False):
        """Inputs keyed by port role. No stop is issued until the other settings pass."""
        c, g, v = self.c, self.grid, self.values
        self.check(not self.ideal or c != "PD", "Form", "Parallel for PD")     # (pid_alone.py knows where it was recorded)
        direct = "D" in c and not self.fm
        clocks = TIMES + EXTRA if direct and self.ideal and c == "PID" else TIMES
        nearest = min(clocks, key=lambda p: abs(t-p))
        self.check(clock_extension or t in clocks, "SampleTime", f"one common period in {sorted(clocks)}, nearest {nearest}")
        self.period = t
        self.x = types["x"]
        rst = types.get("rst")
        wide = rst and rst[1] not in ORDINARY
        self.check(not rst or (rst[0] and rst[2] == 0 and rst[1] in ORDINARY+(24, 33, 40, 64)),
                   "ExternalReset", "a signed unscaled reset such as fixdt(1,8,0)")
        if self.limited:
            self.interval(LOW, *((-.75, -.7) if c == "P" else (-1.5, -.625)))
            self.interval(HIGH, *((1.3, 1.5) if c == "P" else (.875, 1.5)))
        if g is None:
            self.inherited(wide)
            return
        s, w, f = g
        unit = Fraction(2)**-f
        lo, hi = -(s << (w-s))*unit, ((1 << (w-s))-1)*unit
        if direct and (t in (.375, *EXTRA) or clock_extension):
            self.check(8 <= w <= (40 if clock_extension else 32), "Precision", "8..32 bits for this derivative period")
            self.check(not wide, "ExternalReset", "signed unscaled 8, 16 or 32 bits for this derivative period")
        if c == "P":
            if self.limited:
                self.check(s and w >= 8 and 4 <= f <= w-3, "Precision", f"signed W=8..64, F=4..W-3 such as {PIN}")
                self.interval("P", .1, 1.5)
            else:
                p = v["P"]
                overflow = lo-2*unit <= p <= lo-unit or hi+unit < p <= hi+3*unit
                self.check(not (overflow and 8 <= w <= 32 and 2 <= f <= w-3), "P",
                           "a representable gain such as 0", "SimulinkFixedPoint:util:fxpParameterOverflow")
                self.interval("P", -1, 4)
        else:
            self.check(w >= 6 and 2 <= f <= w-3, "Precision", f"W=6..64, F=2..W-3 such as {PIN}")
            self.check(s or not (self.fm or self.limited), "Precision", f"a signed grid such as {PIN} for filters or limits")
            for k in c:
                self.interval(k, -1.7, 1.7)
        active = self.active = list(c)
        if self.aw == BACK:
            self.interval("Kb", .1, 1.7)
            active.append("Kb")
        if self.fm:
            self.interval("N", unit/2, 2)
            active.append("N")
        if self.limited:
            active.extend((LOW, HIGH))
        for branch, k in (("I", I0), ("D", self.d0)):
            if branch not in c:
                continue
            if self.external:
                role = branch+"0"
                bound = Fraction(1, 2)
                if c == "PI" and self.im != FE and self.aw != "none":
                    bound += min(unit, Fraction(1, 8))
                self.check(types[role] == g and all(abs(x)*unit <= bound for x in signals[role]),
                           "InitialConditionSource", f"{role} on {G._tstr(g)} with magnitude at most {bound}")
            else:
                active.append(k)
        for k in active:
            self.check(lo <= v[k] <= hi, k, f"a value within [{lo}, {hi}] on {G._tstr(g)}")
        if I0 in active and self.limited and not v[LOW] <= v[I0] <= v[HIGH]:
            self.check(c == "PI" and abs(v[I0]) <= 2, I0, "a value within ±0.625")
            self.check(False, I0, "a value inside the literal output limits, e.g. 0",
                       "Simulink:Masking:Bad_Init_Commands", "Simulink:dialog:ParameterCrossValidationTripleError")
        for k in (I0, self.d0):
            if k in active:
                self.interval(k, -.625, .625)
        if self.fm in (BE, TR):
            wanted = 1 if self.fm == BE else 2
            if t != wanted:
                self.check((c == "PD" or clock_extension) and not wide, "SampleTime", f"{wanted} for {self.fm} filtering")
                self.check(False, "SampleTime", f"{wanted} for {self.fm} filtering",
                           MULTIPLE, "Simulink:DataType:InputPortDataTypeMismatch")
        if "D" in c and self.fm != FE and wide:
            fix = "signed unscaled 8, 16 or 32 bits on a delay or implicit filter"
            self.check(c == "PD" and s, "ExternalReset", fix)
            self.check(False, "ExternalReset", fix, MULTIPLE, "Simulink:DataType:InvalidResetInputDataType")

    def inherited(self, wide):
        c, (s, w, _) = self.c, self.x
        if c == "PID" and self.fm in (BE, TR):
            self.check(6 <= w <= 16, "Precision", f"X width 6..16 or Precision={PIN}")
            self.check(self.period == (1 if self.fm == BE else 2), "SampleTime",
                       "1 for Backward Euler or 2 for Trapezoidal filtering")
            self.check(self.aw != BACK, "AntiWindupMode", "none or clamping with inheritance")
            for k, low, high in (("P", .25, 1.5), ("I", .1, 1.25), ("D", .25, 1), ("N", .5, 1.7)):
                self.interval(k, low, high)
            if self.limited:
                self.interval(LOW, -1, -1)
                self.interval(HIGH, 1, 1.5)
        else:
            tip = f"one common grid such as {PIN}"
            if self.fm and self.values["N"] > 2:
                tip += " and N in (0, 2] such as N=1 (the library default is N=100)"
            self.check(c in ("I", "P"), "Precision", tip)
            self.check(8 <= w <= 32, "Precision", "X width 8..32 or a common grid such as "+PIN)
            self.check(self.extended or self.period in (.125, .25, .5, 1, 2), "SampleTime", "0.125, 0.25, 0.5, 1 or 2 with inheritance")
            self.check(not self.limited, "LimitOutput", "off for inherited P or I")
            self.interval(c, .1, 1.7)
        self.check(not wide, "ExternalReset", "signed unscaled 8, 16 or 32 bits with inheritance")
        self.check(not self.external, "InitialConditionSource", "internal with inheritance")
        self.check(not self.ki_ts, "UseKiTs", "off with inheritance")
        if "I" in c:
            self.interval(I0, 0, 0)
        if c == "PID":
            self.interval(D0, 0, 0)
            if not s:
                ids = MULTIPLE, "SimulinkBlock:Foundation:SignedOnlyPortDType"
            elif self.reset != "none":
                ids = ("Simulink:blocks:UnderspecifiedFixedPointPortDataTypes",)
            else:
                ids = MULTIPLE, "Simulink:DataType:InvDisagreeInternalRuleDType"
            self.check(False, "Precision", "a common grid such as "+PIN, *ids)
