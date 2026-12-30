"""Admission by controller and plant settings only. No sample or design lookups."""
import math
import re
import sys
from fractions import Fraction

import fxgraph_lib as G
from pid_dialog import BE, FE, TR, I0, D0, LOW, HIGH, MULTIPLE, number, require

# Disjoint extensions to the original domain. A disabled extension never
# changes an earlier answer. No request key or environment switch can opt in.
ENABLED = {
    "unit_pi": True, "unit_lag": True, "unit_inherited": True,
    "zero_derivative": True, "default_conflict": True,
    "pinned_p": True, "inherited_p": True, "inherited_pi": True,
    "inherited_pid_stop": True, "inherited_i": False,
    "pinned_pi": True, "pinned_pd": True, "pinned_pid": True,
    "clock_p": False, "clock_i": False, "clock_pi": False,
    "clock_direct": False, "clock_filter": False,
    "implicit_stop": False, "clamping": True, "back-calculation": True,
    "first_order": True, "second_order": True,
    "first_clamping": True, "second_clamping": True,
    "first_back-calculation": True, "second_back-calculation": True,
}
PERIODS = (1, .1, .02, .01, .005, .001, .0001, 1/8000)
PROBES = PERIODS + (.05, 1/44100, 1/48000, 1/20000)
GRID = (1, 32, 16)


# Tested period centres. The two adjacent binary64 periods are part of
# each interval. Construct boundaries with integer arithmetic so a carry
# or a tie cannot move when a period is parsed.
def publication_clocks():
    def neighbours(t):
        return (math.nextafter(t, 0), t, math.nextafter(t, math.inf))

    clocks = {}
    def add(w, f, t):
        clocks.setdefault((1, w, f), set()).update(neighbours(t))

    fractions = (0, 9, 11, 12)
    for i, t in enumerate((.1, .02, .01, .005, .001, .0001, 1/8000, .05)):
        for f in (fractions[i % 4], fractions[(i+1) % 4]):
            add(16, f, t)
    for i, t in enumerate((.1, .099, .09, .02, .015, .01, .005, .003, .001, .0005, .000125, .0001)):
        places = 31 - math.frexp(t)[1]
        add(16, fractions[i % 4], math.ldexp(int(math.ldexp(t, places)) + .5, -places))
    for i, places in enumerate((34, 35, 36, 37, 40, 43)):
        add(16, (11, 12, 0)[i % 3], math.ldexp(2**31 - .5, -places))
    for k in (3, 5, 7, 9, 11, 12):
        add(16, 12, (2**k - .5)/2**15)
    for t, f in ((.1, 0), (.01, 10), (.001, 12), (.005, 16)):
        add(32, f, t)
    clocks[1, 16, 11].add(.1)
    return clocks


PUBLICATION = publication_clocks()


def seconds(value, where):
    if type(value) in (float, int):
        value = str(value)
    if isinstance(value, str) and re.fullmatch(r"[0-9]+/[0-9]+", value):
        a, b = map(float, value.split("/"))
        require(math.isfinite(a) and math.isfinite(b) and b > 0, where, "finite operands and a positive denominator")
        t = a/b
        require(math.isfinite(t) and t >= sys.float_info.min, where, "a positive normal period such as 1/8000")
        return Fraction(t)
    return number(value, where)


def region(d, t, x, plant):
    """Most specific shape first. A narrow measured shape does not depend on a broader switch."""
    c, v, g = d.c, d.values, d.grid
    base = (x in ((1, 16, 0), (1, 32, 0)) and not d.external and d.reset == "none" and not d.limited
            and not d.ideal and d.im == FE and not d.ki_ts and v["P"] == v["I"] == 1 and v[I0] == 0
            and d.b["RndMeth"] == "Floor" and d.b["SaturateOnIntegerOverflow"] == "off")
    default = c == "PID" and d.fm == FE and v["D"] == v[D0] == 0 and v["N"] == 100
    if base and t in (.001, .01, .125):
        if not plant and g is None and (t != .125 or x[1] == 16):
            if c == "PI":
                return "unit_inherited"
            if default:
                return "default_conflict"
        if t != .125 and g == GRID:
            if c == "PI":
                if not plant:
                    return "unit_pi"
                if plant.measured(t):
                    return "unit_lag"
            if default and not plant and x[1] == (16 if t == .001 else 32):
                return "zero_derivative"
    if not plant and c == "PI" and g is None and t in PUBLICATION.get(x, ()):
        return "inherited_pi"
    if t not in PROBES:
        return None
    if plant:
        if t not in PERIODS or c == "I":
            return None
        if d.limited and d.aw == "none":
            return None
        prefix = "first_" if len(plant.stages) == 1 else "second_"
        return prefix + (d.aw if d.limited else "order")
    if g is None:
        if t not in PERIODS and c != "I":
            return None
        return {"P": "inherited_p", "PI": "inherited_pi", "I": "inherited_i",
                "PID": "inherited_pid_stop" if default else None}.get(c)
    # Separate the period-only test on the original narrow parameter
    # intervals from extensions to gains, limits and graph topology.
    if t != 1 and g == x and 8 <= x[1] <= 40 and x[2] == x[1]-4:
        if d.fm in (BE, TR):
            return "implicit_stop"
        if "D" in c:
            return "clock_filter" if d.fm else "clock_direct"
        return "clock_"+c.lower()
    if t not in PERIODS or c == "I" or d.fm in (BE, TR):
        return None
    if d.aw != "none":
        return d.aw
    return None if d.limited else "pinned_"+c.lower()


def measured_loop_hint(d, t, x, plant):
    """Name the first field that takes this loop outside the measured servo."""
    require(len(plant.stages) == 1, "design.lines", "one delayed first-order lag")
    require(x in ((1, 16, 0), (1, 32, 0)), "inputs."+plant.reference, "int16 or int32 with no fraction")
    d.check(t in (.001, .01), "SampleTime", "a common period of 0.001 or 0.01")
    change = plant.stages[0][2]
    require(plant.measured(t), "design.blocks."+change+".Gain", "0.015625" if t == .001 else "0.15625")
    for key, value in (("Controller", "PI"), ("Form", "Parallel"), ("IntegratorMethod", FE),
                       ("UseKiTs", "off"), ("LimitOutput", "off"), ("InitialConditionSource", "internal"),
                       ("ExternalReset", "none"), ("RndMeth", "Floor"), ("SaturateOnIntegerOverflow", "off")):
        d.check(d.b[key] == value, key, value)
    d.check(d.grid == GRID, "Precision", "fixdt(1,32,16)")
    for key, value in (("P", 1), ("I", 1), (I0, 0)):
        d.interval(key, value, value)


def admit(d, t, types, signals, plant):
    """Validate all ports and settings before reporting even a known native stop."""
    original = None
    if plant is None and d.b["Precision"] not in ("int16", "int32"):
        try:
            d.validate(t, types, signals)
            return "original"
        except G.GraphError as exc:
            if exc.code != "UNSUPPORTED":
                raise
            original = exc
    x = types["x"]
    key = region(d, t, x, plant)
    # Keep base diagnostics outside the ordinary input and selector widths.
    if original and (not x[0] or x[1] not in (16, 32) or not 0 <= x[2] <= 16
                     or (d.grid and (not d.grid[0] or d.grid[1] not in (16, 32)))) and not (
                         key and (key.startswith("clock_") or key in ("implicit_stop", "inherited_i"))):
        raise original
    if not ENABLED.get(key, False):
        if original:
            raise original
        if plant:
            measured_loop_hint(d, t, x, plant)
            require(False, "design.lines", "an admitted first-order PI loop at 0.001 or 0.01 s, or direct controller wiring")
        d.check(False, "Precision", "a common fixed grid such as fixdt(1,32,16)")
    d.period, d.x = t, x
    d.extended = True
    c, v, g = d.c, d.values, d.grid
    rst = types.get("rst")
    d.check(not rst or rst in ((1, 8, 0), (1, 16, 0), (1, 32, 0)), "ExternalReset",
            "signed unscaled 8, 16 or 32 bits")
    if g is None:
        if c == "P":
            d.check(x[0] and x[1] in (16, 32) and 0 <= x[2] <= 16, "Precision",
                    "signed 16 or 32 bits with 0..16 fractional bits")
        if c in ("P", "I"):
            d.validate(t, types, signals, clock_extension=True)
            return key
        d.check(c in ("PI", "PID") and x[0] and x[1] in (16, 32) and 0 <= x[2] <= 16,
                "Precision", "a signed 16- or 32-bit input for inherited PI or default PID")
        d.check(d.reset == "none", "ExternalReset", "none for an inherited PI or PID")
        d.check(not d.external, "InitialConditionSource", "internal")
        d.check(not d.ideal, "Form", "Parallel")
        d.check(not d.limited, "LimitOutput", "off")
        d.check(not d.ki_ts, "UseKiTs", "off")
        d.check(d.im == FE, "IntegratorMethod", FE)
        d.interval(I0, 0, 0)
        d.check(d.b["RndMeth"] == "Floor", "RndMeth", "Floor")
        d.check(d.b["SaturateOnIntegerOverflow"] == "off", "SaturateOnIntegerOverflow", "off")
        if c == "PID":
            d.check(not plant and d.fm == FE and v["N"] == 100 and not v["D"] and not v[D0],
                    "Precision", "a common grid for an active filter")
            d.check(d.reset == "none", "ExternalReset", "none")
            d.interval("P", 1, 1)
            d.interval("I", 1, 1)
            d.check(False, "Precision", "a common grid such as fixdt(1,32,16) for N=100",
                    MULTIPLE, "Simulink:DataType:InvDisagreeInternalRuleDType")
        d.interval("P", 1, 1)
        d.interval("I", 1, 1)
        d.stored_publication = not plant and t in PUBLICATION.get(x, ())
        return key

    if key.startswith("clock_") or key == "implicit_stop":
        # Separate extrapolation on the original scalar parameter intervals.
        d.check(not plant, "Precision", "a signed 16- or 32-bit controller and sensor")
        d.validate(t, types, signals, clock_extension=True)
        return key
    s, w, f = g
    d.check(t in PERIODS, "SampleTime", "one of the ordinary periods")
    d.check(not d.external, "InitialConditionSource", "internal")
    d.check(c != "I" and d.fm not in (BE, TR), "Controller", "P, PI, PD or PID with forward or no filter")
    d.check(s and w in (16, 32), "Precision", "signed 16 or 32 bits")
    d.check(x[1] in (16, 32) and x[0] and 0 <= x[2] <= 16, "Precision", "a signed input with 0..16 fraction bits")
    d.check(0 <= f <= w-3, "Precision", "0..W-3 fraction bits")
    d.active = list(c)
    for field in c:
        d.interval(field, -8, 8)
    if d.fm:
        d.interval("N", Fraction(1, 2 << f), 100)
        d.active.append("N")
    if d.limited:
        d.interval(LOW, -1000, -.5)
        d.interval(HIGH, .5, 1000)
        d.active.extend([LOW, HIGH])
    if d.aw == "back-calculation":
        d.interval("Kb", .1, 8)
        d.active.append("Kb")
    for branch, field in (("I", I0), ("D", d.d0)):
        if branch in c:
            d.interval(field, -.5, .5)
            d.active.append(field)
    for field in d.active:
        d.interval(field, -(1 << (w-1-f)), Fraction((1 << (w-1))-1, 1 << f))
    return key
