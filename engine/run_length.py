"""The length of a run in one meaning for every rule: N steps end at t = (N - 1) * base, base being the greatest step of which every written
period is a multiple (hw.FixedStep where no period is written, 1 where neither is). Some rules read nsteps, some stop_time: each gets the form it
takes, and a request that gives both must say the same twice."""
import re
from fractions import Fraction

import fxgraph_lib as G
import fxnum

PERIODS = ("SampleTime", "tsamp", "samptime")
LEFT_TO_OTHERS = ("", "-1", "inf", "[-1 0]", "[inf 0]", "[-1,0]", "[inf,0]")


def _number(text):
    from fxrequest import _number as read
    return read(text)


def inherits(text):
    """whether a sample time is the inherited one, in whatever way it is written: left out, -1, -1.0, [-1 0]"""
    row = fxnum.canonical(text or "-1", "vector")
    parts = () if isinstance(row, fxnum.NumError) else str(row).strip("[] ").replace(",", " ").split()
    try:
        return len(parts) in (1, 2) and float(parts[0]) == -1 and (len(parts) == 1 or float(parts[1]) == 0)
    except ValueError:
        return False


def read(design):
    """the blocks from which a way leads to an Outport: only what they do is seen in an answer"""
    blocks, lines = design["blocks"], design.get("lines") or ()
    need, more = {n for n, b in blocks.items() if b.get("type") == "Outport"}, True
    while more:
        new = {x.get("src") for x in lines if x.get("dst") in need} & set(blocks) - need
        need |= new
        more = bool(new)
    return need


def written(design):
    """{block: its written periods}, numbers, or None where the text has an offset or is no plain number; a block that inherits is not in it"""
    found = {}
    driven = {x.get("dst") for x in design.get("lines") or () if isinstance(x, dict)}
    for n, b in design["blocks"].items():
        # (an HDL Counter without a line into it runs by its own clock; with one it takes the period of what drives it)
        for k in PERIODS + (("CountSampTime",) if b.get("type") == "HDLCounter" and n not in driven else ()):
            text = str(b.get(k, "-1")).strip()
            if text.lower() not in LEFT_TO_OTHERS and not inherits(text):
                e = re.fullmatch(r"\[\s*(\S+?)\s*[\s,]\s*0(?:\.0*)?\s*\]", text)
                found.setdefault(n, set()).add(_number(e[1] if e else text))
    return found


def one_clock(req):
    """The request with the period of the design written at every Inport that inherits one, for a rule that takes the design apart: a part that holds no
    period of its own would run at 1 s beside the others. Where the Inports write one period and nothing else writes another, every Inport runs at it, also
    where the one that writes it is read by nobody (HF4_LAST d001 to d012, with the compiled sample times). A block with a period of its own does not say what
    an Inport inherits (recordings show both a block that holds its output and an Outport that follows it): such a design is refused, but at 1 s, the period of
    a design that writes none, where every part runs at it as it stands (d037 to d039)."""
    blocks, seen = req["design"]["blocks"], read(req["design"])
    loose = [n for n, b in blocks.items() if n in seen and b["type"] == "Inport" and inherits(b.get("SampleTime"))]
    found = written(req["design"])
    if not loose or not found:
        return req
    step, periods = base(req), set().union(*found.values())
    givers = [n for n in found if blocks[n]["type"] == "Inport"]
    if len(periods) == 1 and step in periods and givers:
        if not any(n in seen for n in found) and not any(b["type"] == "RateLimiter" for b in blocks.values()):
            return forms(req)[1]   # (nothing that is read writes a period, and no words hang on it: only the length of the run does)
        given = blocks[givers[0]]["SampleTime"]
        return dict(req, design=dict(req["design"], blocks={n: dict(b, SampleTime=given) if n in loose else b for n, b in blocks.items()}))
    # (several periods, or none at an Inport: what is read must say one alone, and what nobody reads may not matter. It sets the steps of the model, in which the
    # length of the run is counted, and a rate limiter may move by them; the first step is at t = 0 whatever the steps are)
    inside = set().union(*(p for n, p in found.items() if n in seen))
    first = req.get("nsteps", 1) == 1 and ("stop_time" not in req or _number(req["stop_time"]) == 0)
    counted = periods - inside and (not first and not (step and step in inside) or any(b["type"] == "RateLimiter" for b in blocks.values()))
    givers = [n for n in givers if n in seen]
    if None in inside or len(inside) > 1 or inside and not givers and inside != {1} or counted:
        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.SampleTime" % loose[0], "%s inherits its sample time, and the design does not say which one: write it" % loose[0])
    if not givers:
        return req
    given = blocks[givers[0]]["SampleTime"]
    return dict(req, design=dict(req["design"], blocks={n: dict(b, SampleTime=given) if n in loose else b for n, b in blocks.items()}))


def base(req):
    """the base period, or None where a written period has an offset, is no plain number, or FixedStep is another step"""
    found = set().union(*written(req["design"]).values())
    fixed = (req.get("hw") or {}).get("FixedStep")
    fixed = None if fixed is None or str(fixed).strip().lower() == "auto" else _number(fixed)
    if None in found or 0 in found:
        return None
    if not found:
        return fixed or (Fraction(1) if "FixedStep" not in (req.get("hw") or {}) or fixed is None and str(req["hw"]["FixedStep"]).strip().lower() == "auto" else None)
    step = None
    for p in found:
        step = p if step is None else Fraction(_gcd(step.numerator * p.denominator, p.numerator * step.denominator), step.denominator * p.denominator)
    return step if fixed in (None, step) else None


def _gcd(a, b):
    while b:
        a, b = b, a % b
    return a


def text(x):
    """a decimal where there is an exact one, else a fraction"""
    d, tens = x.denominator, 0
    while d % 2 == 0 or d % 5 == 0:
        d, tens = d // (2 if d % 2 == 0 else 5), tens + 1
    if d != 1:
        return str(x)
    whole = str(x.numerator * 10 ** tens // x.denominator).rjust(tens + 1, "0")
    return (whole[:-tens] + "." + whole[-tens:]).rstrip("0").rstrip(".") if tens else whole


def forms(req):
    """(the request with its length as stop_time, the same with nsteps); a form that cannot be worked out is the request as it is. Two lengths that
    do not agree are refused"""
    n, stop = req.get("nsteps"), req.get("stop_time")
    if n is None and stop is None:
        return req, req
    step, end = base(req), None if stop is None else _number(stop)
    if n is not None and (type(n) is not int or n < 1) or stop is not None and end is None or step is None:
        if n is not None and stop is not None:
            raise G.GraphError("BAD_PARAM", "stop_time", "nsteps and stop_time are both given, and here they cannot be held against each other: give one of them")
        return req, req
    rest = {k: v for k, v in req.items() if k not in ("nsteps", "stop_time")}
    if n is not None and stop is not None and end != (n - 1) * step:
        raise G.GraphError("BAD_PARAM", "stop_time", "nsteps %d and stop_time %s do not say the same: %d steps of the base period %s end at t = %s; give one of them" % (
            n, stop, n, text(step), text((n - 1) * step)))
    if n is not None:
        end = (n - 1) * step
    whole = (end / step).denominator == 1
    return dict(rest, stop_time=text(end) if stop is None else stop), dict(rest, nsteps=int(end / step) + 1) if whole else req
