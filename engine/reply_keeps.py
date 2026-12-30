"""What a reply holds. An answer is cut down to this list just before it is written, on the way out and into the full_result file alike: every field here was
compared with Simulink, or repeats the request. The list says what stays; whatever else the engine works out for its own use is left out, by any name.
A refusal or an error is not touched."""
SUMMARY = frozenset(("type", "steps", "min", "max", "last", "ones"))                                 # of each output, in summary.outputs
SAMPLES = frozenset(("type", "s", "wl", "fl", "ints", "bool", "vals", "hex", "t", "slope"))                # of each output, in outputs
WHOLE = frozenset(("status", "compiled_types", "compiled_port_types", "parameter_quantization", "hw", "hw_default", "input_sha256", "full_result", "warnings", "reckoned"))


def _slope(v):
    """a type with a slope: the value of a sample is its integer times this number"""
    from fractions import Fraction
    return float(Fraction(v)) if isinstance(v, str) else v


BORN = {"double": "fff8000000000000", "single": "ffc00000"}   # the one form of a NaN that the run itself made


def _one_nan(rows, req):
    """The sign and the payload of a NaN that an operation makes are the processor's (recorded: negative on Windows x86-64, positive on Apple silicon), so
    they are not claimed and the reply writes such a NaN in one form on every machine. A NaN that comes in with the request is handed through with the
    bits it came with: where the request holds one, nothing is rewritten."""
    if not isinstance(rows, dict) or not any(isinstance(r, dict) and r.get("type") in BORN and r.get("hex") for r in rows.values()):
        return rows
    if "nan" in str(req.get("design")).lower() if isinstance(req, dict) else True:
        return rows
    for v in (req.get("inputs") or {}).values():
        if isinstance(v, dict) and (any(x is None or x != x for x in v.get("vals") or ()) or any(_is_nan(h) for h in v.get("hex") or ())):
            return rows
    return {n: dict(r, hex=[BORN[r["type"]] if _is_nan(h) else h for h in r["hex"]]) if isinstance(r, dict) and r.get("type") in BORN and r.get("hex") else r
            for n, r in rows.items()}


def _in_order(rows, req):
    """the outputs in the order in which the request names them, whichever rule answered"""
    blocks = (req.get("design") or {}).get("blocks") if isinstance(req, dict) and isinstance(req.get("design"), dict) else None
    if not isinstance(rows, dict) or not isinstance(blocks, dict):
        return rows
    asked = [str(n) for n in (req["outputs"] if isinstance(req.get("outputs"), list) else blocks)]
    ports = {n: str(b.get("Port")).strip() for n, b in blocks.items() if isinstance(b, dict) and b.get("type") == "Outport" and "Port" in b}
    if ports and not isinstance(req.get("outputs"), list) and all(v.isdigit() for v in ports.values()):   # (written port numbers are the order of the model;
        taken, number = {int(v) for v in ports.values()}, {}                                               # an Outport without one has the lowest free number)
        for n in asked:
            if isinstance(blocks.get(n), dict) and blocks[n].get("type") == "Outport":
                number[n] = int(ports[n]) if n in ports else min(k for k in range(1, len(blocks) + 2) if k not in taken)
                taken.add(number[n])
        asked.sort(key=lambda n: number.get(n, 0))
    place = {n: i for i, n in enumerate(asked)}
    return dict(sorted(rows.items(), key=lambda x: place.get(x[0], place.get(x[0].rsplit("[", 1)[0], len(place)))))


def for_the_door(res):
    """what the Python library and fxsim-matlab need beside the reply to lay the samples on their time axis: not a part of any reply"""
    rows = res.get("outputs") if isinstance(res.get("outputs"), dict) else {}
    return {"metrics": res.get("metrics") or {}, "clock_grid": res.get("clock_grid"), "log": res.get("_facade_log"),
            "outputs": {n: {k: v for k, v in r.items() if k not in SAMPLES} for n, r in rows.items() if isinstance(r, dict)}}


def _is_nan(word):
    w = str(word)
    n = int(w, 16) if len(w) in (8, 16) else 0
    return n & 0x7fffffff > 0x7f800000 if len(w) == 8 else n & 0x7fffffffffffffff > 0x7ff0000000000000


def _as_written(period, blocks):
    """a period as the request writes it, where it does; else the shortest decimal of its double"""
    from fractions import Fraction
    from fxrequest import _number
    p = Fraction(str(period))
    for b in blocks.values() if isinstance(blocks, dict) else ():
        for k in ("SampleTime", "tsamp", "samptime") if isinstance(b, dict) else ():
            text = str(b.get(k, "")).strip()
            v = _number(text)
            if v and (v == p or float(v) == float(p)):
                return text
    return _short(p)


def _short(x):
    """a number whose shortest decimal reads back to the same double"""
    v = float(x)
    return int(v) if v == int(v) and abs(v) < 2**53 else v


def _logged(times, period):
    """The times as Simulink logs them: sample k at offset + k * period, each step in double, so 3 times 0.003 is 0.009000000000000001 (Native: stop_time_native,
    rate_output_period_native). A row that is no even grid of its period is written as it runs."""
    from fractions import Fraction
    from fxrequest import _number
    exact = [Fraction(str(t)) for t in times]
    step = _number(str(period)) if period is not None else None
    if not step or not exact:
        return [_short(t) for t in exact]
    first, step = exact[0], Fraction(step)
    return [_short(float(first) + k * float(step)) if t == first + k * step else _short(t) for k, t in enumerate(exact)]


def _in_decimals(rows, whole, req):
    """the times of the samples as decimals, and the period once; "times": "exact" in the request keeps the exact fractions"""
    from fractions import Fraction
    if not isinstance(rows, dict):
        return rows
    blocks = (req.get("design") or {}).get("blocks") if isinstance(req, dict) and isinstance(req.get("design"), dict) else None
    for n, row in rows.items():
        if isinstance(row, dict) and isinstance(row.get("t"), (list, tuple)):
            own = (whole.get(n) or {}).get("period")
            if own is None and len(row["t"]) > 1:   # (a rule that gives the times alone: the base period of the request, where the times say the same)
                import run_length
                own = run_length.base(req)
                own = own if own is not None and float(own) == float(Fraction(str(row["t"][1]))) else None
            if own not in (None, "constant"):
                row["period"] = str(_as_written(own, blocks))
            if not EXACT_TIMES[0]:
                row["t"] = _logged(row["t"], row.get("period"))
    return rows


EXACT_TIMES = [False]   # (set by the entrance for the request it reads)


def _rows(x, keys):
    return {n: {k: v if k != "slope" else _slope(v) for k, v in row.items() if k in keys} if isinstance(row, dict) else row for n, row in x.items()} if isinstance(x, dict) else x


def summary(v, req):
    return {"outputs": _in_order(_rows(v["outputs"], SUMMARY), req)} if "outputs" in v else {}


def _pulse_steps(res, req):
    """The step of each time-based pulse. Simulink takes it from Period, PulseWidth and PhaseDelay where FixedStep is auto; a SampleTime written beside
    them is not active (native: ten settings, with and without it, the compiled sample time read)."""
    from fractions import Fraction
    blocks = (req.get("design") or {}).get("blocks") if isinstance(req, dict) and isinstance(req.get("design"), dict) else None
    out = {}
    for n, s in (res.get("sources") or {}).items() if isinstance(blocks, dict) else ():
        b = blocks.get(n)
        if s.get("type") == "DiscretePulseGenerator" and s.get("period") and isinstance(b, dict) and \
                str(b.get("PulseType", "Time based")).strip().lower() == "time based":
            out[n] = _short(Fraction(str(s["period"])))
    return out


def kept(res, req):
    """the answer res of the request req with the fields of the list only, in the order they had"""
    if not isinstance(res, dict) or res.get("status") != "ok":
        return res
    out = {}
    for k, v in res.items():
        if k in WHOLE or k == "diagnostics" and isinstance(req, dict) and req.get("diagnostics"):
            out[k] = v
        elif k == "summary" and isinstance(v, dict):
            out[k] = summary(v, req)
        elif k == "outputs":
            out[k] = _in_order(_in_decimals(_one_nan(_rows(v, SAMPLES), req), v, req), req)
    pulses = _pulse_steps(res, req)
    if pulses:
        out["source_sample_times"] = pulses
    import defaults_used
    from fxrequest import ONCE
    once = {n: s for n, s in (res.get("simulink_logs_once") or {}).items() if s == ONCE}   # (what is not recorded on this path is not claimed)
    if once:
        out["simulink_logs_once"] = once
        import port_list
        out = {"status": out.pop("status"), "port_warning": port_list.warnings(req, once), **out}   # (said in front too: beside the repeated values nobody saw it)
    row = defaults_used.used(req, res)
    if row:
        out["defaults_used"] = row   # (what the request left out and this answer rests on)
    return out
