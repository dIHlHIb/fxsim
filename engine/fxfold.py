"""Double-precision blocks between sources and the first typed block, computed over the whole run and put back as samples.

A source block's samples are known before the design runs. A block whose inputs are all such double signals of one period
can then be computed by itself, one IEEE operation per sample, and stand in the design as a further source. A block
that is not in the list below (a filter, a lookup table) is run by the engine on its own, between an Inport and an
Outport, where that shape is recorded. A Mux makes a vector; the blocks work on each element, and a cast of the vector
is cast by element and joined after. A loop, a second period, a class other than double, or a parameter outside the
lists below leaves the design as it is (the recordings: blind models, 17 digits). Used only for designs the
engine refuses otherwise."""
import math
import struct

import fxgraph_lib as G

INHERIT = "Inherit: Inherit via internal rule"
_OUT = {"OutDataTypeStr": (INHERIT, "double", "Inherit: Same as input", "Inherit: Same as first input")}
_ROUND = {"RndMeth": None, "SaturateOnIntegerOverflow": None}
_ANY = {"SampleTime": ("-1",), "OutMin": ("[]",), "OutMax": ("[]",), "IconShape": None, "InputSameDT": None,
        "LockScale": None, "ZeroCross": None}
# type -> parameters it may write: the values that change nothing, or None for one that is read below or has no effect
TAKEN = {
    "Gain": {"Gain": None, "ParamDataTypeStr": (INHERIT, "double"), "Multiplication": ("Element-wise(K.*u)",)},
    "Sum": {"Inputs": None, "AccumDataTypeStr": (INHERIT, "double")},
    "Product": {"Inputs": None, "Multiplication": ("Element-wise(.*)",)},
    "MinMax": {"Inputs": None, "Function": None},
    "Abs": {}, "UnaryMinus": {}, "Signum": {},
    "Bias": {"Bias": None},
    "Saturation": {"UpperLimit": None, "LowerLimit": None, "LinearizeAsGain": None},
    "DeadZone": {"UpperValue": None, "LowerValue": None, "LinearizeAsGain": None, "SaturateOnIntegerOverflow": None},
    "Rounding": {"Operator": None},
    "Math": {"Operator": None, "OutputSignalType": ("auto", "real")},
    "Sqrt": {"Operator": ("sqrt",), "OutputSignalType": ("real",), "IntermediateResultsDataTypeStr": None,
             "AlgorithmType": None},
    "Switch": {"Criteria": None, "Threshold": None},
    "DataTypeConversion": {"ConvertRealWorld": ("Real World Value (RWV)",)},
    "UnitDelay": {"InitialCondition": None, "InputProcessing": ("Elements as channels (sample based)",)},
    "Delay": {"DelayLength": None, "InitialCondition": None, "InputProcessing": ("Elements as channels (sample based)",)},
    "Memory": {"InitialCondition": None},
    "DiscreteIntegrator": {"gainval": None, "InitialCondition": None, "IntegratorMethod": ("Integration: Forward Euler",),
                           "LimitOutput": ("off",), "ExternalReset": ("none",), "InitialConditionSource": ("internal",),
                           "ShowSaturationPort": ("off",), "ShowStatePort": ("off",)},
    "ZeroOrderHold": {"SampleTime": None},
    "RateTransition": {"OutPortSampleTime": None, "OutPortSampleTimeOpt": ("Specify", "Inherit")},
}
INPUTS = {"Sum": None, "Product": 2, "MinMax": None, "Switch": 3}
CRITERIA = {"u2 >= Threshold": lambda u, t: u >= t, "u2 > Threshold": lambda u, t: u > t, "u2 ~= 0": lambda u, t: u != 0}


class Left(Exception):
    """this block stays as it is"""


def _allowed(b, readers):
    more = TAKEN[b["type"]]
    for k, v in b.items():
        if k in ("type", "Position", "Name", "Description", "Tag"):
            continue
        if b["type"] == "DataTypeConversion" and k == "OutDataTypeStr":
            known = ("double", "Inherit: Inherit via back propagation")
        else:
            known = more[k] if k in more else _OUT[k] if k in _OUT else _ROUND[k] if k in _ROUND else _ANY.get(k, ())
        if known is not None and str(v).strip() not in known:
            raise Left
    if b["type"] == "DataTypeConversion" and str(b.get("OutDataTypeStr", "Inherit")).strip() != "double" and any(
            r.get("type") != "Outport" and not _typed(r) for r in readers):
        raise Left   # (the output type comes from behind: from nothing there, it is the input's)


def _value(b, key, default):
    import fxsources
    try:
        v, _ = fxsources.number(b.get(key, default), key)
    except G.GraphError:
        raise Left from None
    if not math.isfinite(v):
        raise Left
    return v


def _signs(b, n, default):
    s = str(b.get("Inputs", default)).replace("|", "").replace(" ", "")
    if s.isdigit():
        s = default[0] * int(s)
    if len(s) != n:
        raise Left
    return s


def _rounded(x, how):
    # a zero result keeps the sign of x, as the IEEE functions do: ceil and fix of a value in (-1, 0) are -0 (R10 M2,
    # ms_04_ceil, ms_m04_fix ...), floor of -0 is -0
    if how in ("floor", "ceil", "fix"):
        y = float((math.floor if how == "floor" else math.ceil if how == "ceil" else math.trunc)(x))
        return math.copysign(0.0, x) if y == 0 else y
    if how == "round":
        return math.copysign(float(math.floor(abs(x) + 0.5)) if abs(x) < 2.0 ** 52 and abs(x) != 0.49999999999999994 else
                             0.0 if abs(x) < 1 else abs(x), x)
    raise Left


def compute(b, xs, count, period):
    """the output samples of block b on the lists xs of input samples"""
    t = b["type"]
    if t == "DiscreteIntegrator":   # y + (gain * T) * u, the gain times the period first
        k, y, out = _value(b, "gainval", "1.0") * period, _value(b, "InitialCondition", "0"), []
        if k <= 0:   # Simulink stops on a negative gain (doubles/dd_005, dc_010)
            raise Left
        for x in xs[0]:
            out.append(y)
            y = y + k * x
        return out
    if t == "Gain":
        k = _value(b, "Gain", "1")
        return [x * k for x in xs[0]]
    if t == "Sum":
        s = _signs(b, len(xs), "++")
        if "+" not in s or set(s) - set("+-") or not 2 <= len(s) <= 3:
            raise Left
        first, out = s.index("+"), []
        for row in zip(*xs):
            a = row[first]
            for j, x in enumerate(row):
                if j != first:
                    a = a + x if s[j] == "+" else a - x
            out.append(a)
        return out
    if t == "Product":
        s = _signs(b, 2, "**")
        if s == "**":
            return [x * y for x, y in zip(*xs)]
        if s != "*/" or 0.0 in xs[1]:
            raise Left
        return [x / y for x, y in zip(*xs)]
    if t == "MinMax":
        if str(b.get("Inputs", "1")).strip() != str(len(xs)) or not 2 <= len(xs) <= 4:
            raise Left
        f = {"min": min, "max": max}.get(str(b.get("Function", "min")))
        if f is None or any(0.0 in r and any(math.copysign(1, v) < 0 for v in r if v == 0) for r in zip(*xs)):
            raise Left   # (which zero comes out is not recorded)
        return [f(r) for r in zip(*xs)]
    x = xs[0]
    if t == "Abs":
        return [abs(v) for v in x]
    if t == "UnaryMinus":
        return [-v for v in x]
    if t == "Signum":
        return [1.0 if v > 0 else -1.0 if v < 0 else 0.0 for v in x]
    if t == "Bias":
        k = _value(b, "Bias", "0")
        return [v + k for v in x]
    if t in ("Saturation", "DeadZone"):
        ends = ("LowerLimit", "UpperLimit") if t == "Saturation" else ("LowerValue", "UpperValue")
        lo, hi = _value(b, ends[0], "-0.5"), _value(b, ends[1], "0.5")
        if lo > hi:
            raise Left
        if t == "Saturation":
            # a value equal to a limit gives the limit, so a zero takes the limit's sign (nat zs_sat_*: -0 at a lower
            # or upper limit 0 is 0, +0 at a limit -0 is -0; R10 mz_z_sat)
            return [hi if v >= hi else lo if v <= lo else v for v in x]   # (the upper limit is asked first: seen where both are zeros of unlike sign, 30 December 2026)
        return [v - hi if v > hi else v - lo if v < lo else 0.0 for v in x]
    if t == "Rounding":
        return [_rounded(v, str(b.get("Operator", "floor"))) for v in x]
    if t == "Math":
        if str(b.get("Operator", "exp")) not in ("square", "magnitude^2"):
            raise Left
        return [v * v for v in x]
    if t == "Sqrt":
        if min(x) < 0:
            raise Left
        return [math.sqrt(v) + 0.0 for v in x]   # (+0 for -0, as recorded)
    if t == "Switch":
        test, limit = CRITERIA.get(str(b.get("Criteria", "u2 >= Threshold"))), _value(b, "Threshold", "0")
        if test is None:
            raise Left
        return [u if test(c, limit) else v for u, c, v in zip(*xs)]
    if t in ("UnitDelay", "Delay", "Memory"):
        n = _value(b, "DelayLength", "2") if t == "Delay" else 1
        if n != int(n) or not 1 <= n <= 4096:
            raise Left
        return ([_value(b, "InitialCondition", "0")] * int(n) + x)[:count]
    return list(x)   # a conversion to double, a hold at the signal's own period


def _alone(run, n, b, xs, p):
    """the samples of a block the engine answers by itself, between an Inport and an Outport"""
    if set(b) & {"Position", "Name"} or not xs or str(b.get("SampleTime", "-1")).strip() != "-1":
        raise Left
    ends = {"zz_u%d" % k: {"type": "Inport", "SampleTime": p.text()} for k in range(1, len(xs) + 1)}
    r = {"design": {"blocks": dict(ends, **{n: dict(b), "zz_y": {"type": "Outport", "Port": "1"}}),
                    "lines": [{"src": "zz_u%d" % k, "dst": n, "dport": k} for k in range(1, len(xs) + 1)] +
                    [{"src": n, "dst": "zz_y"}]},
         "inputs": {"zz_u%d" % k: run.floats(x, "double", "inputs") for k, x in enumerate(xs, 1)}, "outputs": "outports",
         "nsteps": len(xs[0])}
    hw = {k: v for k, v in run.hw.items() if k != "FixedStep"}
    try:
        row = run.handle(dict(r, hw=hw) if hw else r)["outputs"]["zz_y"]
        if row.get("type") != "double" or len(row["hex"]) != len(xs[0]):
            raise Left
        return [struct.unpack(">d", bytes.fromhex(h))[0] for h in row["hex"]]
    except (G.GraphError, KeyError, TypeError, ValueError):
        raise Left from None


def _typed(b):
    return b.get("type") == "DataTypeConversion" and str(b.get("OutDataTypeStr", "")).replace(" ", "").startswith("fixdt(")


def fold(run, stop):
    """Replaces what can be computed in run.blocks / lines / inputs / period; {name of an added part: its block}, or None
    when nothing was."""
    import fxsources
    P, blocks, inputs = fxsources.Period, run.blocks, run.inputs
    if any(not isinstance(b, dict) for b in blocks.values()) or any(not isinstance(l, dict) for l in run.lines):
        return None
    into, readers = {}, {}
    for l in run.lines:
        into.setdefault(l.get("dst"), {})[fxsources.port(l)] = l.get("src")
        readers.setdefault(l.get("src"), []).append(l.get("dst"))
    known, still, period = {}, {}, dict(run.period)   # known: a list of elements, each a list of samples
    for n in run.period:
        d = inputs.get(n)
        if blocks.get(n, {}).get("type") == "Inport" and isinstance(d, dict) and d.get("type") == "double" and "hex" in d:
            xs = [struct.unpack(">d", bytes.fromhex(h))[0] for h in d["hex"]]
            if all(map(math.isfinite, xs)):
                known[n] = [xs]
    consts = set()
    for n, b in blocks.items():
        if b.get("type") == "Constant" and not \
                set(b) - {"type", "Value", "SampleTime", "OutDataTypeStr", "VectorParams1D", "Position"} and \
                str(b.get("OutDataTypeStr", "double")).strip() in ("double", "Inherit: Inherit from 'Constant value'"):
            try:
                v, q = _value(b, "Value", "1"), run.written_period(b.get("SampleTime", "inf"), n)
            except (Left, G.GraphError):
                continue
            if q == "constant":
                still[n] = v
            elif isinstance(q, P) and not q.offset:
                known[n], period[n] = [[v] * q.count(stop)], q
            else:
                continue
            consts.add(n)
    done, again = set(), True
    while again:
        again = False
        for n, b in blocks.items():
            t = b.get("type")
            src = into.get(n, {})
            if t in ("Inport", "Outport", "Constant", "Demux", "Selector", "RealImagToComplex") or n in known or not src or \
                    any(s not in known and s not in still for s in src.values()) or \
                    set(src) != set(range(1, len(src) + 1)) or \
                    t in TAKEN and len(src) != (INPUTS[t] or len(src) if t in INPUTS else 1):
                continue
            src = [src[k] for k in range(1, len(src) + 1)]
            clocks = {period[s].exact: period[s] for s in src if s in known}
            if len(clocks) != 1:   # constants alone, or two rates
                continue
            p = next(iter(clocks.values()))
            count = len(known[next(s for s in src if s in known)][0])
            try:
                if any(len(x) != count for s in src if s in known for x in known[s]):
                    raise Left
                xs = [known[s] if s in known else [[still[s]] * count] for s in src]
                if t == "Mux":
                    if set(b) - {"type", "Inputs", "DisplayOption", "Position"} or str(b.get("Inputs", "2")) != str(len(src)):
                        raise Left
                    known[n] = [x for v in xs for x in v]
                else:
                    if t in TAKEN:
                        _allowed(b, [blocks[d] for d in readers.get(n, [])])
                    if t == "Memory" and run.base.exact != p.exact:
                        raise Left
                    if t in ("ZeroOrderHold", "RateTransition"):
                        q = run.written_period(b.get("SampleTime" if t[0] == "Z" else "OutPortSampleTime", "-1"), n)
                        if q != "inherited" and not (isinstance(q, P) and q.exact == p.exact and not q.offset):
                            raise Left
                    wide = max(map(len, xs))
                    if any(len(v) not in (1, wide) for v in xs) or wide > 1 and t not in TAKEN:
                        raise Left
                    ys = []
                    for k in range(wide):
                        row = [v[k if len(v) > 1 else 0] for v in xs]
                        ys.append(compute(b, row, count, p.value) if t in TAKEN else _alone(run, n, b, row, p))
                    if not all(math.isfinite(v) for y in ys for v in y):
                        raise Left
                    known[n] = ys
            except Left:
                continue
            period[n], again = p, True
            done.add(n)
    vectors = {n for n in done if len(known[n]) > 1}
    if not done or any(d not in done and not _typed(blocks.get(d, {})) for n in vectors for d in readers.get(n, [])):
        return None
    parts = {}
    for n in done | {n for n in consts if n in known}:
        xs = known[n]
        run.period[n] = period[n]
        if n not in vectors:
            blocks[n] = {"type": "Inport", "SampleTime": period[n].text()}
            inputs[n] = run.floats(xs[0], "double", "design.blocks.%s." % n)
            continue
        del blocks[n]
        for d in [d for d in readers.get(n, []) if d not in done]:   # the cast of a vector: its elements cast, then joined
            for k, x in enumerate(xs, 1):
                u, e = "%s/in%d" % (d, k), "%s/e%d" % (d, k)
                blocks[u], run.period[u] = {"type": "Inport", "SampleTime": period[n].text()}, period[n]
                inputs[u] = run.floats(x, "double", "design.blocks.%s." % n)
                blocks[e] = dict(blocks[d])
                parts[u] = parts[e] = d
                run.lines += [{"src": u, "dst": e}, {"src": e, "dst": d, "dport": k}]
            blocks[d] = {"type": "Mux", "Inputs": str(len(xs))}
    run.lines = [l for l in run.lines if l.get("dst") not in done and l.get("src") not in vectors]
    for n in still:   # constants that fed only what is computed now
        if not any(l.get("src") == n for l in run.lines):
            del blocks[n]
    return parts
