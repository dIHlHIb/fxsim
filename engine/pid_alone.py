"""One Discrete PID Controller between Inports and an Outport, beyond the first domain of pid_dialog.py. Admission only, no arithmetic.

pid_alone_cells.csv lists the forms that a recording holds: with one written type (word 8, 16, 32) the rule is pid_step.py, with every type at the
library's rule (word library) it is pid_inner.py, and so where only some fields are written or not all with one type (word
mixed). pid_shut.csv lists the forms where a recording gave other words than the rule: they stay shut, whatever else was recorded. The column clock says at which periods: powers of two only, or any from 0.001 to 1 second. P does not
read the period."""
import csv
from fractions import Fraction
from pathlib import Path

import fxgraph_lib as G
from pid_dialog import BACK, BE, D0, FE, HIGH, I0, LOW, PREV, TR, require
from pid_inner import Circle, power
from pid_names import every, single_gain_hint, type_field

SHORTEST, LONGEST = Fraction(0.001), Fraction(1)
CONFLICT = "MATLAB:MException:MultipleErrors Simulink:DataType:InputPortDataTypeMismatch"


def shut():
    """The forms where Simulink gave other words than the rule had said beforehand. The inner blocks are the same alone and in a loop, so both are shut."""
    with Path(__file__).with_name("pid_shut.csv").open(newline="") as rows:
        return {tuple(r[:6]) for r in list(csv.reader(rows))[1:]}


def cells():
    with Path(__file__).with_name("pid_alone_cells.csv").open(newline="") as rows:
        closed = shut()
        return {tuple(r[:7]) for r in list(csv.reader(rows))[1:] if tuple(r[:6]) not in closed}


def form(d):
    word = str(d.grid[1]) if d.grid else "mixed" if d.fields else "library"
    limits = "off" if not d.limited else "on" if d.aw == "none" else d.aw
    derivative = "-" if "D" not in d.c else d.fm or "off"
    return d.c, d.b["Form"], d.im if "I" in d.c else "-", derivative, limits, word


EXAMPLE = {"8": "fixdt(1,8,4)", "16": "fixdt(1,16,8)", "32": "fixdt(1,32,16)"}


def spoken(row):
    """A row of the table in words."""
    controller, shape, method, derivative, limits, word = row[:6]
    parts = [controller, shape] + ([f"IntegratorMethod {method}"] if method != "-" else [])
    parts += ["UseFilter off"] if derivative == "off" else [f"FilterMethod {derivative}"] if derivative != "-" else []
    parts.append("LimitOutput off" if limits == "off" else "LimitOutput on" if limits == "on" else f"LimitOutput on with {limits}")
    kind = {"library": "the library's types", "mixed": "types that are not all one", "double": "double"}.get(word, f"one type of {word} bits")
    return ", ".join(parts+[kind])


def unanswered(d, row, known, place):
    """Refuse a form that is not in the table: name the setting that stands in the way and the nearest form that is there. Always raises."""
    open_ = [r[:6] for r in known if "stop" not in r and (len(r) == 6 or r[6] == "any" or power(d.period))]
    own = [w for w in ("16", "32", "8") if row[:5]+(w,) in open_]
    failed = row[:6] in shut()
    if row[5] in ("library", "mixed"):
        field = type_field(d)
        why = "with only some of the type fields written" if d.fields else "with the library's types"
        if own:
            d.check(False, field, f"{every(EXAMPLE[own[0]])}, which changes the arithmetic: this form was compared with Simulink on such a type. {why[0].upper()+why[1:]} "
                    +("Simulink gave other words than this rule in a recording of this form" if failed else f"it is outside the table of recordings {place}"))
    else:
        field = "Controller"
    # The nearest form: as few settings to change as possible, first the types, last the controller.
    cost = lambda r: sum(c for a, b, c in zip(r, row, (16, 8, 4, 4, 4, 1)) if a != b)
    near = min(sorted(r for r in open_ if r[5] in EXAMPLE), key=cost)
    d.check(False, field, f"a form that was compared with Simulink {place} and agreed. This one {'did not agree' if failed else 'is outside the table'}: {spoken(row)}. The nearest that is answered: {spoken(near)}")


def settings(d):
    """The checks that do not depend on where the block stands. Sets d.active."""
    d.active = list(d.c) + (["N"] if d.fm else []) + ([LOW, HIGH] if d.limited else []) + (["Kb"] if d.aw == BACK else [])
    d.active += ([I0] if "I" in d.c else []) + ([d.d0] if "D" in d.c else [])
    for k in d.active:
        d.check(k in d.values, k, "a finite number where LimitOutput is on")
    if d.fm:
        d.check(d.values["N"] > 0, "N", "a positive filter coefficient")
    if d.limited:
        d.check(d.values[LOW] < d.values[HIGH], LOW, "a value below UpperSaturationLimit")
        d.start_within_limits(bool(d.grid or d.library))
    for k in (D0, PREV):
        if k in d.active:
            d.check(not d.values[k], k, "0")
    if "I" in d.c and d.limited:
        d.check(not d.values[I0], I0, "0 with output limits")
    if d.grid:
        s, w, f = d.grid
        d.check(s == 1 and w in (8, 16, 32) and 0 < f < w-1, "Precision", "a signed grid of 8, 16 or 32 bits such as fixdt(1,16,8)")
        unit = Fraction(2)**-f
        low, high = -(1 << (w-1))*unit, ((1 << (w-1))-1)*unit
        for k in d.active:
            d.check(low <= d.values[k] <= high, k, f"a value within [{float(low)}, {float(high)}], the range of {G._tstr(d.grid)}")
            d.check(k in (I0, d.d0, LOW, HIGH, "D") or abs(d.values[k]) >= unit/2, k, f"a value that {G._tstr(d.grid)} does not round to 0")


def inner(d, known, place, is_open):
    """The rule of the inner blocks for this dialog; a form that is not open is refused as such, before its values are looked at.
    Where the types go round in a circle Simulink stops: the rows with the word stop."""
    import pid_branches
    try:
        return pid_branches.watched(d)
    except G.GraphError:
        if is_open:
            raise
    except Circle:
        row = form(d)
        stop = any(r[:3] == row[:3] and r[3] == "stop" and r[4:6] == row[4:6] for r in known) and d.x[0] == 1
        first = "Simulink:blocks:DiscInvDisagreeInternalRuleDType" if d.c == "PD" else "Simulink:DataType:InvDisagreeInternalRuleDType"
        ids = "MATLAB:MException:MultipleErrors", first+" Simulink:DataType:PropForwardDataTypeError"
        what, field = ("the derivative filter", "NGainOutDataTypeStr") if d.fm else ("back-calculation", "IntegratorOutDataTypeStr")
        here = any(r[:5] == row[:5] and r[5] == "mixed" for r in known)
        d.check(False, field if d.fields else type_field(d), f"{f'a type such as fixdt(1,32,20) at {field}, or ' if here else ''}{every()}. "
                f"With {what} the library's rules for the inner types go round in a circle, and Simulink stops at setup",
                *(ids if stop else ()))


def plain_cells():
    with Path(__file__).with_name("pid_plain_cells.csv").open(newline="") as rows:
        return {(r[0], r[1], int(r[2]), r[3], int(r[4])) for r in list(csv.reader(rows))[1:]}


def recorded_plain(d, x, where):
    """A plain PI on this very input: the method, the word, the rounding and the fraction length stand together in pid_plain_cells.csv."""
    return (d.c == "PI" and d.b["Form"] == "Parallel" and not d.grid and not d.fields and not d.limited and x[0] == 1
            and (where, d.im, x[1], d.b["RndMeth"], x[2]) in plain_cells())


def plain(d, rule, known, where="alone"):
    """With every type at the library's rule: no inner word beyond 32 bits. Inside this every recording was right, outside some were wrong (REPORT.md of PD1,
    the table of the fence). Forward Euler on a signed input of 16 bits is open as a whole; every other input and method only where it was recorded."""
    if d.fields:
        return
    word, name = max((t[0], n) for n, t in rule.types.items())
    row = form(d)[:5]
    kind = EXAMPLE[next((w for w in ("16", "32", "8") if any(r[:6] == row+(w,) for r in known)), "16")]
    but = "with the library's types this controller was compared with Simulink for "
    if not (d.im == FE and d.x[:2] == (1, 16)) and not recorded_plain(d, d.x, where):
        here = sorted(f for a, im, w, r, f in plain_cells() if (a, im, w, r) == (where, d.im, d.x[1], d.b["RndMeth"]) and d.x[0] == 1)
        if here:
            places = f"{d.im}, RndMeth {d.b['RndMeth']} and a signed input of {d.x[1]} bits at the fraction lengths {', '.join(map(str, here))} only; here the input is {G._tstr(d.x)}"
            d.check(False, type_field(d), f"{every(kind)}, which changes the arithmetic: {but}{places}")
        first = f"IntegratorMethod {FE} with a signed input of 16 bits such as fixdt(1,16,8)" if d.im != FE else "a signed input of 16 bits such as fixdt(1,16,8)"
        d.check(False, type_field(d), f"{first}, or {every(kind)}: {but}other methods and inputs one by one (engine/pid_plain_cells.csv); here {d.im}, RndMeth {d.b['RndMeth']}, stands with an input of {G._tstr(d.x)}")
    d.check(word <= 32, type_field(d), f"{every(kind)}: {but}inner words of at most 32 bits; here the {name} would have {word} bits")


def admit(d, t, types):
    """Set the dialog up for its rule, or say which setting is outside the recordings. The form comes first, then its values."""
    d.period, d.x, d.extended = t, types["x"], True
    s, w, f = d.x
    row, known = form(d), cells()
    is_open = row+("any",) in known or (power(t) or d.c == "P") and row+("binary",) in known
    place = "outside a loop"+(" at this period" if row+("binary",) in known else "")
    library = d.library = d.grid is None
    if library:
        settings(d)
        d.check(d.fields or d.c in ("PI", "PD", "PID"), type_field(d), single_gain_hint(d))      # (P and I have their own rule in pid_step.py)
        rule = inner(d, known, place, is_open)
        if is_open:
            plain(d, rule, known)
    stops = d.grid and d.fm in (BE, TR) and t != (1 if d.fm == BE else 2)
    if stops:
        d.check(any(r[:3] == row[:3] and r[3] == "stop" and r[4:6] == row[4:6] for r in known), "FilterMethod", f"{FE} for a filter in fixed point at this period")
    elif not is_open:
        unanswered(d, row, known, place)
    d.check(SHORTEST <= t <= LONGEST, "SampleTime", "a period from 0.001 to 1 second")
    d.check(s == 1 and 6 <= w <= 32 and (0 <= f <= w+2 or recorded_plain(d, d.x, "alone")), type_field(d), f"a signed input of 6 to 32 bits; it is {G._tstr(d.x)}")
    settings(d)
    d.check(not stops, "FilterMethod", f"{FE}: at this period Simulink stops at setup, the types inside the filter disagree", *CONFLICT.split())
