"""Shared synchronous clock and measured coverage for new floating time products."""
import csv
from functools import lru_cache
from pathlib import Path
import re

import fxclock
from fxgraph_lib import GraphError
from fxstate_defaults import DTI, ENABLE, FE, PID, RATE, TR


@lru_cache(maxsize=1)
def counts():
    with Path(__file__).with_name("fxstate_cells.csv").open(encoding="ascii") as file:
        rows = csv.reader(file)
        next(rows)
        return {tuple(row[:-1]): int(row[-1]) for row in rows}


def cell(parent, params, width, precision):
    p = params
    if parent in (PID, RATE):
        method = p["IntegratorMethod"] if "I" in p.get("Controller", "") else "-"
        return (parent, method, "-", "-", "-", "internal", "none", "off", str(width), precision)
    return (parent, p["IntegratorMethod"], p.get("StatesWhenEnabling", "-"),
            p["InitialConditionSetting"], p.get("OutputWhenDisabled", "-"),
            p["InitialConditionSource"], p.get("ResetTriggerType", p["ExternalReset"]),
            p["LimitOutput"], str(width), precision)


def scalar_half_covered(precision, limits):
    # The earlier scalar/native path has one data port and locks the other settings.
    return counts().get((DTI, TR, "-", "Auto", "-", "internal", "none", limits, "1", precision), 0) >= 3


def check_cell(parent, params, width, precision, where, *, half=False):
    key = cell(parent, params, width, precision)
    n = counts().get(key, 0)
    if key[:4] == (ENABLE, FE, "held", "Output"):
        reason = "Held Forward Euler with Output initialization needs a confirmed re-entry rule"
    elif n < 3:
        reason = "This combination of settings needs at least three recorded designs"
    else:
        return
    if half:
        where += ".gainval"
        reason = "Trapezoidal half-step for this gain needs at least three recorded designs"
    error = GraphError("UNSUPPORTED", where, f"{reason} ({n} recorded). See fxstate_cells.csv")
    error.thin_cell = True
    raise error


def sample(value):
    if isinstance(value, str) and value.strip().startswith("["):
        match = re.fullmatch(r"\[\s*([^,\s\]]+)(?:\s*,\s*|\s+)([^,\s\]]+)\s*\]", value.strip())
        if not match or fxclock.number(match[2]) != 0:
            raise ValueError("Expected [period 0]")
        value = match[1]
    return fxclock.number(value)


def resolve(q, length, unit_recorded):
    from fxperiods import horizon
    try:
        hw = q.get("hw", {})
        periods = {fxclock.number(hw["FixedStep"])} if "FixedStep" in hw else set()
        for b in q["design"]["blocks"].values():
            t = sample(b.get("SampleTime", "1" if b["type"] == "Inport" else "-1"))
            if t != -1:
                periods.add(t)
        if not periods and unit_recorded:
            periods.add(1.)
        step, = periods
        if not fxclock.ordinary(step) and not (unit_recorded and step == 1):
            raise ValueError("Unrecorded sample time")
    except (ArithmeticError, ValueError):
        raise GraphError("UNSUPPORTED", "design", "Use one zero-offset period from 1e-6 through 0.25 seconds")
    try:
        return step, horizon(q, length, step)
    except (ArithmeticError, ValueError):
        raise GraphError("UNSUPPORTED", "stop_time" if "stop_time" in q else "nsteps",
                         "Match the stimulus and synchronous sample count")
