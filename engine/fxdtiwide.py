"""One Discrete-Time Integrator at any single period, with output limits, resets and an initial condition together (
). Integers only; the types and the step constant are those of ref/fxcore.py (_dti_type, dti_step, dti_word_gain).
fxgraph_lib uses it only where its own rules refuse (Design._dti_wide_form). Equal to all 2,189 public native
integrators of period 1 (a test, dti_reset_grid); periods: DTI_PERIOD_1. Limits: DTI_LIMIT_1."""
import csv
import math
from fractions import Fraction
from pathlib import Path

import fxcore as fc

MARK = "an integrator at a period other than 1, with output limits or behind another block: "

TRIGGER = {"rising": lambda a, b: a <= 0 < b, "falling": lambda a, b: a > 0 >= b,
           "either": lambda a, b: a <= 0 < b or a > 0 >= b, "level": lambda a, b: b != 0 or a != 0,
           "sampled level": lambda a, b: b != 0}


def rounded(v, rm):
    v = Fraction(v)
    return fc._round_quot(v.numerator, v.denominator, "Floor" if rm == "Simplest" else rm)


def stored(text, slope):
    """A parameter in the state's stored integers, or None where exact and double division round apart (a tie: which one
    Simulink takes is not decided by a public record)."""
    x = float(str(text).strip())
    a, b = rounded(Fraction(x) / slope, "Nearest"), rounded(Fraction(x / float(slope)), "Nearest")
    return a if a == b else None


def power_of_two(k):
    return k > 0 and not (k.numerator & (k.numerator - 1) or k.denominator & (k.denominator - 1))


_cells = None


def recorded(*branches):
    """True where loop_cells.csv names, for each of these branches, recorded designs that went through it and came out right. The table is
    counted by tools/loop_cells.py; a branch that is not in it is refused."""
    global _cells
    if _cells is None:
        with Path(__file__).with_name("loop_cells.csv").open(newline="", encoding="utf-8") as f:
            _cells = {row["branch"] for row in csv.DictReader(f)}
    return all(b in _cells for b in branches)


def branches(p, it, factor, cyclic, host, reset):
    """The branches of this module that an integrator in a loop, or one with a step constant that dti_word_gain does not give, goes through"""
    word = fc.dti_word_gain(p, it)[2]
    if power_of_two(fc.dti_gain(p)):
        constant = "a power of two" + ("" if 2 <= word <= 32 else " beyond 32 bits" if word > 32 else ", less than two bits")
    elif on_the_carry(p, it):   # recorded in loops, and on ASIC / FPGA, at one place only: exactly half a code below a power of two, in words of 17 to 24 bits
        half = power_of_two(Fraction(sampled_value(p, it)) * 2 ** (it[1] - it[0]) + Fraction(1, 2))
        constant = "half a code below a power of two" if half and 17 <= word <= 24 else "next to a carry elsewhere"
    elif factor is None:
        constant = "a stored word"
    elif isinstance(factor, float):
        constant = "a binary64 product"
    else:
        constant = "of more fraction bits" if word < 2 else \
            "a long stored word" if isinstance(sampled_factor(p, it), float) else "a longer word that reduces"
    out = ["%s: %s: constant %s" % ("loop" if cyclic else "open", "host" if host else "ASIC / FPGA", constant)]
    if isinstance(factor, float):
        out.append("binary64 product: " + str(p.get("RndMeth", "Floor")).strip())
    if cyclic:
        out += ["loop: " + str(p["IntegratorMethod"]).strip(), "loop: reset " + reset, "loop: " + ("limits" if str(p.get("LimitOutput", "off")).strip() == "on" else "no limits")]
    return out


def sampled_factor(p, it):
    """The step constant of a written output type where fxcore.dti_word_gain does not hold: (n, f) for n * 2^-f with more
    fraction bits (a small constant), or a float for one binary64 product (a word beyond 32 bits). The rule is that of
    fxperiod_gain.coefficients (recorded with FX82: single integrators, enabled and resettable subsystems, PID)."""
    from fxperiod_gain import coefficients
    return coefficients([sampled_value(p, it)], it, "")[0]


def sampled_value(p, it):
    """The step constant in codes of the state per code of the input, formed in binary64."""
    v = float(fc.dti_gain(p) / period_factor(p)) * float(period_factor(p))   # (the first factor is gainval itself)
    return math.ldexp(v / (2 if fc.dti_method(p) == "TR" else 1), fc._dti_type(p, it)[2] - it[2])


def near_gains(p, it):
    """The gainval whose constant is the nearest code itself, and those of the codes beside it, no more than one percent away"""
    f = it[1] - it[0]
    n = rounded(Fraction(sampled_value(p, it)) * 2 ** f, "Nearest")
    unit = Fraction(2) ** (it[2] - fc._dti_type(p, it)[2] - f) * (2 if fc.dti_method(p) == "TR" else 1) / period_factor(p)
    gain = fc.dti_gain(p) / period_factor(p)
    return [float(m * unit) for m in (n, n - 1, n + 1, n - 2, n + 2) if m > 0 and abs(m * unit - gain) * 100 <= gain]


def period_factor(p):
    """What gainval is multiplied by: the period, or 1 for the Accumulation methods."""
    return Fraction(1) if str(p["IntegratorMethod"]).startswith("Accumulation") else Fraction(str(p.get("_DtiT", "1")))


def gain_note(p, used, type_, text):
    """The report on a gainval not used as written. The type holds the step constant gainval * T; written and used are
    both given as gainval, so that the value used can be written back into the block."""
    T, K = period_factor(p), fc.dti_gain(p)
    return {"written": text(K / T), "type": type_, "used": text(used / T), "why": "rounded to the type's precision" if T == 1 else
            "gainval * T = %s is stored as %s in this type" % (text(K), text(used))}


def on_the_carry(p, it):
    """fxcore.dti_on_the_carry; for a constant of less than two bits, which always lies within one code of a power of two, only exactly half a code below one,
    in codes of the precision that fxperiod_gain.coefficients takes for it (from 1 up to 2 codes, so that is one and a half)"""
    if fc.dti_word_gain(p, it)[2] >= 2:
        return fc.dti_on_the_carry(p, it)
    v = sampled_value(p, it)
    return power_of_two(Fraction(v) * 2 ** max(it[1] - it[0], 1 - math.frexp(v)[1]) + Fraction(1, 2))


def long_factor(v, it):
    """ASIC / FPGA beyond 32 bits: the constant v stored with the fraction bits of the rule and no limit of its length."""
    f = it[1] - it[0]
    return math.floor(Fraction(v) * 2 ** f + Fraction(1, 2)), f


class Integrator:
    """The step function: v = [input, reset (if any), external initial condition (if any)] as stored integers."""

    def __init__(self, p, it, start, limits, factor=None):
        self.method = fc.dti_method(p)
        self.s, self.w, f, slope = fc._dti_type(p, it)
        explicit = isinstance(fc._named_type(str(p["OutDataTypeStr"]).strip()), tuple)
        k = fc.dti_gain(p) if explicit else fc.dti_step(p)
        half = 2 if self.method == "TR" else 1
        self.real = factor if isinstance(factor, float) else None
        if self.real is not None:
            self.k = Fraction(factor)
        elif factor:
            self.k = Fraction(factor[0]) / 2 ** factor[1]
        elif explicit and not power_of_two(fc.dti_gain(p)):
            n, gf, _w = fc.dti_word_gain(p, it)   # already halved for Trapezoidal
            self.k = n * Fraction(2) ** (-gf)
        else:
            self.k = k / half / Fraction(2) ** it[2] / slope
        self.rm = str(p.get("RndMeth", "Floor")).strip()
        self.om = "Saturate" if str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "on" else "Wrap"
        self.reset_mode = str(p.get("ExternalReset", "none")).strip()
        self.external = str(p.get("InitialConditionSource", "internal")).strip() == "external"
        self.start, self.limits = start, limits
        self.output_ic = p.get("InitialConditionSetting") == "Output"
        self.reset()

    def reset(self):
        self.x, self.last = None, 0

    def clamp(self, x):
        return max(self.limits[0], min(self.limits[1], x)) if self.limits else x

    def add(self, x, h):
        return self.clamp(fc._overflow(x + h, self.s, self.w, self.om))

    def __call__(self, v):
        self.begin(v[1] if self.reset_mode != "none" else 0, v[-1])
        return self.advance(v[0])

    def begin(self, control, ic, restart=False):
        """A numerical restart keeps the last executed control sample."""
        load = restart or self.x is None
        if self.reset_mode != "none":
            if TRIGGER[self.reset_mode](self.last, control):
                load = True
            self.last = control
        if load:
            self.x = self.clamp(ic if self.external else self.start)
        self.publish_ic = load and self.output_ic
        return self.x

    def advance(self, x):
        if self.real is None:
            h = rounded(self.k * x, self.rm)
        else:   # one binary64 product; Simplest rounds a floating-point value toward zero
            h = rounded(Fraction(self.real * x), "Zero" if self.rm == "Simplest" else self.rm)
        h = fc._overflow(h, self.s, self.w, self.om)
        if self.publish_ic and self.method == "BE":
            return self.x
        if self.method == "FE" or self.publish_ic:
            # Output at a trapezoidal start carries only the second half.
            y, self.x = self.x, self.add(self.x, h)
        elif self.method == "BE":
            y = self.x = self.add(self.x, h)
        else:
            y = self.add(self.x, h)
            self.x = self.add(y, h)
        return y
