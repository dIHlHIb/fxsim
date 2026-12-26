"""One Discrete-Time Integrator at any single period, with output limits, resets and an initial condition together (
). Integers only; the types and the step constant are those of ref/fxcore.py (_dti_type, dti_step, dti_word_gain).
fxgraph_lib uses it only where its own rules refuse (Design._dti_wide_form). Equal to all 2,189 public native
integrators of period 1 (a test, dti_reset_grid); periods: DTI_PERIOD_1. Limits: DTI_LIMIT_1."""
from fractions import Fraction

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


class Integrator:
    """The step function: v = [input, reset (if any), external initial condition (if any)] as stored integers."""

    def __init__(self, p, it, start, limits):
        self.method = fc.dti_method(p)
        self.s, self.w, f, slope = fc._dti_type(p, it)
        explicit = isinstance(fc._named_type(str(p["OutDataTypeStr"]).strip()), tuple)
        k = fc.dti_gain(p) if explicit else fc.dti_step(p)
        half = 2 if self.method == "TR" else 1
        if explicit and not power_of_two(fc.dti_gain(p)):
            n, gf, _w = fc.dti_word_gain(p, it)   # already halved for Trapezoidal
            self.k = n * Fraction(2) ** (-gf)
        else:
            self.k = k / half / Fraction(2) ** it[2] / slope
        self.rm = str(p.get("RndMeth", "Floor")).strip()
        self.om = "Saturate" if str(p.get("SaturateOnIntegerOverflow", "off")).strip() == "on" else "Wrap"
        self.reset_mode = str(p.get("ExternalReset", "none")).strip()
        self.external = str(p.get("InitialConditionSource", "internal")).strip() == "external"
        self.start, self.limits = start, limits
        self.reset()

    def reset(self):
        self.x, self.last = None, 0

    def clamp(self, x):
        return max(self.limits[0], min(self.limits[1], x)) if self.limits else x

    def add(self, x, h):
        return self.clamp(fc._overflow(x + h, self.s, self.w, self.om))

    def __call__(self, v):
        start = v[-1] if self.external else self.start
        if self.x is None:
            self.x = self.clamp(start)
        if self.reset_mode != "none":
            if TRIGGER[self.reset_mode](self.last, v[1]):
                self.x = self.clamp(start)
            self.last = v[1]
        h = fc._overflow(rounded(self.k * v[0], self.rm), self.s, self.w, self.om)
        if self.method == "FE":
            y, self.x = self.x, self.add(self.x, h)
        elif self.method == "BE":
            y = self.x = self.add(self.x, h)
        else:
            y = self.add(self.x, h)
            self.x = self.add(y, h)
        return y
