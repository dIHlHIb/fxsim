"""Measured graph grammars. S16 always has the first decision."""
import re

import fxgraph_lib as G

SIMULINK_STOPS = re.compile(r"Simulink('s [A-Za-z ]{0,30})? (rejects|stops|refuses|does not run|does not compile)")

# what a refusal says when recordings speak against its own rule or leave the case open: no later rule may answer there, for none of them holds more recordings
OPEN_IN_THE_RECORDINGS = re.compile(r"(not |un)(determined|settled) (by|here)|contradict|recordings (disagree|leave)|known to differ|differs? from Simulink")


class HalfStepRefusal(G.GraphError):
    """No alternative plan can decide the rounding of this coefficient."""


def ordinary(q, read, limit, options):
    import fxordinary
    result = fxordinary.retry(q, limit)
    if result is not None:
        return options(q, result)


def floating(q, read, limit, options):
    import fxstate
    if fxstate.candidate(q):
        return options(q, fxstate.evaluate(fxstate.compile_request(q, limit)))


def composed(q, read, limit, options):
    import fxfloat_network
    if fxfloat_network.candidate(q):
        return options(q, fxfloat_network.solve(q, limit)[1])


def rates(q, read, limit, options):
    import fxrates
    if not fxrates.candidate(q):
        return
    try:
        return fxrates.answer(q, read, limit)
    except G.GraphError as error:
        if error.code != "UNSUPPORTED":
            raise
        import fxsystems
        if not fxsystems.candidate(q):
            raise
    result = fxrates.answer(q, read, limit, stages=fxsystems)
    result["export"] = dict(possible=False, code="UNSUPPORTED", where="design",
                            message="Multirate state composition has simulation only")
    return result


def lanes(q, read, limit, options):
    import fxlanes
    if fxlanes.candidate(q):
        return fxlanes.answer(q, read, limit)


def channels(q, read, limit, options):
    import fxchannels
    return fxchannels.answer(q, read, limit)


def sampled(q, read, limit, options):
    import fxsampled
    if fxsampled.candidate(q):
        return fxsampled.answer(q, read, limit)


def periods(q, read, limit, options):
    import fxperiods
    return fxperiods.answer(q, read, limit)


def scalar(q, read, limit, options):
    import fxscalar
    import fxrequest
    name = fxrequest.scalar_block(q["design"])
    if name is not None:
        from fxregion_api import plain_segment
        return fxscalar.simulate(q, name, read, limit, plain_segment)


def controlled(q, read, limit, options):
    import fxcontrolled
    name = fxcontrolled.candidate(q["design"]["blocks"])
    if name is not None:
        return fxcontrolled.simulate(q, name, read, limit)


def fixed_channels(q, read, limit, options):
    import fxfixed_channels
    return fxfixed_channels.answer(q, limit)


def laboratory(q, read, limit, options):
    import fxlab
    return options(q, fxlab.solve(q, limit)[1])


def sources(q, read, limit, options):
    import fxsource_front
    return fxsource_front.answer(q, _first, lambda req, refusal: _prior(req, refusal, read, limit, options, infer=False))


def elements(q, read, limit, options):
    import fxelements
    return fxelements.answer(q, _first, lambda req, refusal: _prior(req, refusal, read, limit, options, infer=False))


def flipflops(q, read, limit, options):
    import fxflipflop
    return fxflipflop.answer(q, _first, lambda req, refusal: _prior(req, refusal, read, limit, options, infer=False))


def buses(q, read, limit, options):
    import fxwires
    return fxwires.answer(q, _first, lambda req, refusal: _prior(req, refusal, read, limit, options, infer=False))


def controller_in_loop(q, read, limit, options):
    """The controller drawn out in basic blocks: no controller is left, so this asks the rules for those once and does not come back."""
    import pid_loop
    result = pid_loop.answer(q, _first, lambda req, refusal: _prior(req, refusal, read, limit, options))
    result["_region"] = "pid_loop"
    return result


def _first(req):
    """the answer of the first reading, whole, or its refusal"""
    from fxregion_api import established
    from fxcopy import request as deepcopy
    _, _, result, hit, refusal = established(deepcopy(req), None)
    if hit or refusal:
        raise G.GraphError("UNSUPPORTED", "design", "not answered at the first reading")
    return result


def time_products(q, read, limit, options):
    """Retry only the elapsed-time cases missed by preceding simulation routes."""
    import fxstate
    if not fxstate.candidate(q, timed=True):
        return
    plan = fxstate.compile_request(q, limit, timed=True)
    result = options(q, fxstate.evaluate(plan))
    if "stop_time" in q:
        from fxclock import stamps
        times = stamps(plan.step, plan.n)
        for out in result["outputs"].values():
            out["t"] = times
    return result


# (the rule for tables of a written fraction type, fxdialog, is out: 9 recorded designs of a test and a test
# came out with other words than Simulink's; it comes back cell by cell, each held against the recordings)
RULES = (
    scalar,
    controlled,
    lanes,
    sampled,
    floating,
    rates,
    composed,
    fixed_channels,
    channels,
    periods,
    ordinary,
    laboratory,
    time_products,   # (before the three behind it: what it answers, fxexport can write)
    sources,
    elements,
    flipflops,
    buses,
)


def biquad(q, read, limit):
    import fxsos
    result = fxsos.route(q, read, limit, None)
    result["_region"] = "biquad"
    return result


def control_request(q):
    design = q.get("design") if isinstance(q, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    return isinstance(blocks, dict) and any(
        isinstance(b, dict) and (b.get("type") in
        ("EnablePort", "ResetPort", "TriggerPort", "HDLCounter", "Switch",
         "UnitDelayEnabledResettableSynchronous") or b.get("ShowEnablePort") == "on"
        or b.get("ExternalReset", "None") not in ("None", "none"))
        for b in blocks.values())


def filter_dialog_check(q):
    """Give the invalid dialog field precedence over generic control refusals."""
    design = q.get("design") if isinstance(q, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict):
        return
    for name, b in blocks.items():
        kind = b.get("type") if isinstance(b, dict) else None
        if kind not in ("DiscreteFir", "DiscreteFilter", "DiscreteTransferFcn"):
            continue
        keys = ("StateDataTypeStr",)
        if kind == "DiscreteFir":
            keys += ("CoefDataTypeStr", "ProductDataTypeStr", "AccumDataTypeStr",
                     "TapSumDataTypeStr", "OutDataTypeStr")
        for key in keys:
            value = str(b.get(key, "")).strip()
            integer_state = key == "StateDataTypeStr" and value in (
                "int8", "int16", "int32", "int64", "uint8", "uint16", "uint32", "uint64")
            if integer_state or value in ("single", "double", "half", "boolean"):
                err = G.GraphError("PORT_TYPE_INVALID", f"design.blocks.{name}.{key}",
                                   f"{kind} rejects {key}={value} at setup. For this field, leave it out "
                                   "and use the inherited dialog setting.")
                err.more = {"next_step": f"Remove {key} from {name} and leave it out for inherited precision.",
                            "native_ids": ["SimulinkBlock:Foundation:UdtInvalidValue",
                                           "SimulinkBlock:Foundation:UdtInvBuiltin"]}
                raise err


def table_request(q):
    design = q.get("design") if isinstance(q, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    return isinstance(blocks, dict) and any(
        isinstance(b, dict) and b.get("type") in
        ("DirectLookupND", "Lookup1D", "Lookup2D", "InterpolationUsingPrelookup")
        for b in blocks.values())


def whole(q):
    """The request holds a design at all: a later rule may read its blocks and lines"""
    design = q.get("design") if isinstance(q, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    return isinstance(blocks, dict) and bool(blocks) and all(isinstance(b, dict) and isinstance(b.get("type"), str) for b in blocks.values()) \
        and isinstance(design.get("lines"), list)


def reckoned(q, form, names, original, read, limit, options):
    """the answer to the design with its formulas as numbers (engine/fxformula.py): the first reading's, or a later rule's"""
    from copy import deepcopy
    from fxregion_api import established
    import parameter_door
    parameter_door.spelling(q["design"])
    try:
        _, _, result, hit, refusal = established(deepcopy(form), None)
        if hit or refusal:
            raise refusal or original
        result["_region"] = "formula"
    except G.GraphError as prior:
        result = resolve(form, prior, read, limit, options)
    result["_form"] = result.get("_form") or form
    result["reckoned"] = ["%s.%s" % (n, k) for n, k, _, _ in names]
    result["_texts"] = names   # (a check script holds the text of the request, so that Simulink reckons it itself)
    return result


# what engine/fxrates.py takes, said at once: an agent met its conditions one block after the other
SEVERAL_RATES = ("a design of several sample rates is answered in the shapes that were compared with Simulink, and this is none of them. Taken are: between the rates a Rate "
                 "Transition with OutPortSampleTimeOpt Specify, a Zero-Order Hold, or a Downsample, Upsample or Repeat by 2 to 20 with InputProcessing '%s'; beside them only "
                 "Unit Delay, Gain by 0.25, 0.5, 1 or 2, Sum of two inputs, Data Type Conversion and a Discrete FIR that averages two or four samples in double; Inports of one width, one to "
                 "four; fixed-point types up to 32 bits with 0 to 16 fraction bits. Put everything else into a design of one rate of its own and give it the samples"
                 % "Elements as channels (sample based)")


def _once(q, result):
    """whether some output of this answer is one that Constants alone drive"""
    import fxrequest
    return bool(fxrequest.logged_once(fxrequest.without_tags(q)[0].get("design"), result.get("compiled_types")))


def resolve(q, original, read, limit, options, *, infer=True, stop=None):
    """The answer of a later rule, or the first refusal unchanged. No answer goes out over a misspelled name: a port written Dport must not become port 1."""
    if SIMULINK_STOPS.search(str(original)):   # (recorded: Simulink itself does not run this design, so no other rule may answer it)
        raise original
    if not whole(q):   # (no design, no blocks, no lines: the first reading has said what is missing)
        raise original
    import told_values
    if "below the smallest normal number of" in str(original) or told_values.FROM_BEHIND in str(original) or told_values.NOT_ALIKE in str(original):   # (no other rule knows better, and a later one would only name another cause)
        raise original
    if infer and stop is None:   # (a port that is not there, an input of another type than its Inport states: no rule answers over them)
        try:
            told_values.wires(q)
        except G.GraphError:
            import parameter_door
            if isinstance(q, dict) and isinstance(q.get("design"), dict) and isinstance(q["design"].get("lines"), list):
                parameter_door.spelling(q["design"])   # (a misspelled name is told first)
            raise
    try:
        result = _resolve(q, original, read, limit, options, infer=infer, stop=stop)
        written = "on the way of an output that only Constants drive" in str(original) and _once(q, result)
    except G.GraphError as refusal:
        if not infer or stop is not None:
            raise
        if original.where not in BESIDE:   # (no rule answers it as it is written)
            import fxformula
            made = fxformula.numbers(q, str(original.where))   # (it raises where a last bit would matter)
            if made:
                return reckoned(q, *made, original, read, limit, options)
        why = getattr(original, "several_rates", None)
        if refusal is not original or why is not None:   # (a misspelled name is told before any rule gives a reason of its own)
            import parameter_door
            parameter_door.spelling(q["design"])
        import pid_names
        pid_names.explain(q, refusal)
        if refusal is original:
            long = told_values.long_into_single(q)
            if long:
                raise long from None
            two = told_values.table_of_two_types(q, original)
            if two:
                raise two from None
            ring = told_values.pid_in_loop(q)
            if ring:
                raise G.GraphError("UNSUPPORTED", "design.blocks." + ring, "a PID block in a feedback loop is answered in one recorded arrangement only, a PI with a written Precision and a plant of one lag, and this is another: draw it, a Gain for P, a Gain and a "
                                   "DiscreteIntegrator for I, a Sum of the two") from None
            for_the_request(q, original, read, limit, options)
            _not_finite(q, original, read, limit, options)
            hold = why is not None and _hold_at_one_rate(q)
            if hold:
                raise G.GraphError("UNSUPPORTED", "design.blocks." + hold, "a ZeroOrderHold in a design of one sample rate is not answered in this version. In the recorded designs it hands its input on unchanged there: leave it out, or write a "
                                   "SampleTime slower than that of its input") from None
            if why is not None:   # (the first reading knows one rate only; the rule for several rates has read this design and says what is outside its shapes)
                raise G.GraphError("UNSUPPORTED", why.where, "%s. Here: %s" % (SEVERAL_RATES, why.message)) from None
        raise
    if written:   # (a sample time written there: once or at every step is not recorded, whatever rule has an answer)
        raise original
    import parameter_door
    parameter_door.spelling(q["design"])
    if infer and stop is None:   # (what the request holds, not what a rule has made of it)
        import library_defaults
        try:   # (a setting that changes nothing and stands at the library's value is no slip)
            bare = library_defaults.inert(q) or q
        except (G.GraphError, ValueError, LookupError, TypeError):
            bare = q
        parameter_door.wording(bare["design"], answered=True)
        told_values.from_behind(q, result)
        told_values.three_of_unlike(q, result)
        told_values.widths(q, result)
        told_values.vector_integrators(q, result)
        import fxwires
        told_values.off_the_grid(fxwires.seen_from(q), result)
        told_values.control_types(q, result)
        told_values.mixed_loop(q, result)
        if result.get("_region") in ("pid", "pid_loop"):
            _times(q, result)
        if result.get("_region") in TOLD:
            told_values.tell(q, result)
        if result.get("_region") in ("pid", "indexed"):
            import fxanswer_evidence
            fxanswer_evidence.check(q, result["_region"])
    return result


CHANGES_RATE = {"RateTransition", "DownSample", "Downsample", "UpSample", "Upsample", "Repeat", "FIRDecimation", "FIRInterpolation"}


def _not_finite(q, original, read, limit, options):
    """A design refused for a NaN or an Inf in its inputs and for nothing else: the refusal names that sample. Asked, not guessed: with 0 in its place it is answered."""
    import math
    inputs = q.get("inputs")
    place, clean = None, {}
    for n, v in inputs.items() if isinstance(inputs, dict) else ():
        clean[n] = v
        if not isinstance(v, dict) or v.get("type") not in ("double", "single"):
            continue
        digits, top = (16, 0x7ff0000000000000) if v["type"] == "double" else (8, 0x7f800000)
        for key in ("hex", "vals"):
            row = v.get(key)
            if not isinstance(row, list):
                continue
            wrong = [k for k, x in enumerate(row) if (isinstance(x, str) and re.fullmatch("[0-9a-fA-F]{%d}" % digits, x) and int(x, 16) & top == top if key == "hex"
                                                      else x is None or isinstance(x, float) and not math.isfinite(x))]
            if wrong:
                place = place or (n, wrong[0])
                clean[n] = dict(v, **{key: [("0" * digits if key == "hex" else 0.0) if k in set(wrong) else x for k, x in enumerate(row)]})
    from fxcopy import request as deepcopy
    try:
        if place is None:
            raise original
        _resolve(deepcopy(dict(q, inputs=clean)), original, read, limit, options)
    except G.GraphError:   # (not the values, then, but the form)
        kinds = {str(v.get("type")) for v in clean.values() if isinstance(v, dict)}   # (a type may be written as {"s", "wl", "fl"})
        if "is read in fixed point there" in str(original.message) and kinds & {"double", "single"} and kinds <= {"double", "single", "boolean"}:
            raise G.GraphError("UNSUPPORTED", "design", "a design whose inputs are double or single, and this one is not among the forms of it that were compared with Simulink: "
                               "ask its blocks one at a time to see which one stands in the way, or write fixed-point inputs") from None
        return
    raise G.GraphError("UNSUPPORTED", "inputs." + place[0], "sample %d is NaN or Inf: this design is answered on finite values only; with 0 in the place of every such sample it is answered" % place[1])


def _hold_at_one_rate(q):
    """a ZeroOrderHold where the design names one sample period or none, and no other block that changes the rate; or None"""
    import run_length
    blocks = q["design"]["blocks"]
    if not isinstance(blocks, dict):
        return None
    kinds = {n: b["type"] for n, b in blocks.items() if isinstance(b, dict) and isinstance(b.get("type"), str)}
    if set(kinds.values()) & CHANGES_RATE:
        return None
    periods = set().union(*run_length.written(q["design"]).values())
    return next((n for n, t in kinds.items() if t == "ZeroOrderHold"), None) if len(periods) <= 1 else None


def _times(q, result):
    """the times of the samples, as the first reading gives them where the one period is not 1"""
    import run_length
    step = run_length.base(q)
    blocks = q["design"]["blocks"].values()
    if step in (None, 1) or len(set().union(*run_length.written(q["design"]).values())) > 1 or any(b.get("type") in CHANGES_RATE for b in blocks if isinstance(b, dict)):
        return
    once = result.get("simulink_logs_once") or ()
    for n, out in result["outputs"].items():
        if n in once:
            continue
        row = next((out[k] for k in ("ints", "hex", "vals", "bool") if isinstance(out.get(k), list)), None)
        if row is not None and "t" not in out:
            # Native single-rate ticks are k times the binary64 period (PD1_05).
            # Exact mode needs JSON-safe fractions of those rounded products.
            import fxclock
            out["t"] = fxclock.stamps(float(step), len(row))


# the rules that do not all name what they round (the others do, each held against the recordings)
TOLD = ("time_products", "steps", "tables", "control_cells", "everyday", "hf3", "ideal", "indexed", "pid", "pid_loop", "explicit", "biquad", "loop")


BESIDE = ("stop_time", "nsteps", "outputs", "detail", "engine", "diagnostics", "cost")   # what a request may hold beside the design, its inputs and hw


def _whole_length(q):
    """nsteps says what the inputs say already: with it or without it the request is the same"""
    lengths = {len(x) for v in (q.get("inputs") or {}).values() if isinstance(v, dict) for k, x in v.items() if k in ("ints", "vals", "hex") and isinstance(x, list)}
    return lengths == {q.get("nsteps")}


def for_the_request(q, original, read, limit, options):
    """A design that a later rule answers, refused for a field beside it: the refusal names that field, not a cause in the design that is none.
    Asked, not guessed: the same design without the field is answered."""
    if not isinstance(q, dict) or not str(original.where).startswith("design"):
        return
    beside = [k for k in BESIDE if k in q and not (k == "nsteps" and _whole_length(q)) and not (k == "engine" and q[k] == "auto") and not (k == "detail" and q[k] == "full")]

    def answered(left_out):
        from fxcopy import request as deepcopy
        try:
            _resolve(deepcopy({k: v for k, v in q.items() if k not in left_out}), original, read, limit, options)
            return True
        except G.GraphError:
            return False
    if not beside or not answered(beside):
        return
    k = next((k for k in beside if answered([k])), beside[0])
    if k == "diagnostics":
        raise G.GraphError("UNSUPPORTED", k, "the rule that answers this design counts no overflows")
    say = {"stop_time": "leave it out, the run then goes to the last sample that every input holds; a shorter run ends at one of the steps",
           "nsteps": "leave it out, the run then goes to the last sample that every input holds",
           "outputs": "leave it out, the reply then holds every Outport", "engine": "leave it out", "detail": "leave it out", "cost": "leave it out"}[k]
    raise G.GraphError("UNSUPPORTED", k, "this design is answered, but not with %s %s: %s" % (k, str(q[k])[:60], say))


# the form in which a rule reads the length of the run (engine/run_length.py); the others read both, one at a time
READS_STOP_TIME = (rates,)
READS_BOTH = (periods, laboratory, time_products)


def without_library_values(q):
    """what the first reading gives for the design without its inert settings, where it then answers without a word; else None. (Only those: a refusal that
    stands on a recording may read any other setting, and must not be got round by leaving it out.)"""
    import library_defaults
    from fxcopy import request as deepcopy
    from fxregion_api import established
    try:
        reading = library_defaults.inert(q)
        found = established(deepcopy(reading), None) if reading is not None else (None,) * 5
        if reading is not None and found[3] is None and found[4] is None:
            return found
    except (G.GraphError, ValueError, LookupError, TypeError, ArithmeticError):
        pass
    return None


def _resolve(q, original, read, limit, options, *, infer=True, stop=None):
    """Ordinary fixed steps get only refusals from the complete S16 dispatcher."""
    try:
        return _prior(q, original, read, limit, options, infer=infer)
    except G.GraphError as prior:
        if not infer:  # Do not extend the grammar inside a speculative loop rewrite.
            raise
        # (what Simulink stops at, and what the recordings leave open, no rule may answer: as before the list of rules, so behind it)
        import told_values
        if SIMULINK_STOPS.search(str(original)) or OPEN_IN_THE_RECORDINGS.search(str(original)) or told_values.unproved(q):
            raise
        if stop is not None:
            return _beyond(q, original, prior, read, limit, options, stop)
        # a rule behind the list reads the design as it is written, then without the settings that change nothing
        refused = None
        for form in _readings(q):
            try:
                result = _beyond(form, original, prior, read, limit, options, stop)
            except G.GraphError as error:
                refused = refused or error
                continue
            except (ArithmeticError, ValueError, LookupError, TypeError):
                if form is q:
                    raise
                continue
            if form is not q:
                result["_form"] = result.get("_form") or form
            return result
        import fxhf3   # (after every reading of this file, never inside a speculative rewrite)
        try:
            return fxhf3.last(q, original, refused, read, limit, options)
        except fxhf3.Broken as error:   # (a sample time with an offset, [0.003 0.001], is no slip: it is not answered, and the refusal before says so)
            if error.where.endswith(".SampleTime") and re.search(r"got '\s*\[[^\]]*[\s,][^\]]*\]", error.message):
                raise refused from None
            raise


def _readings(q):
    """the design as written; then, where it holds any, without its port numbers in order and its inert settings"""
    import library_defaults
    out = [q]
    try:
        bare = library_defaults.without_ports(q) or q
        for form in (bare, library_defaults.inert(bare)):
            if form is not None and form not in out:
                out.append(form)
    except (G.GraphError, ValueError, LookupError, TypeError):
        pass
    return out


def _beyond(q, original, prior, read, limit, options, stop):
    """the rules behind the list; `prior` is what the list said"""
    for failure in (original, prior):
        if (isinstance(failure, HalfStepRefusal)
                or failure.code in ("UNSUPPORTED_WIDTH", "LIMIT_EXCEEDED", "BAD_JSON", "SIMULINK_ERROR")
                or getattr(failure, "more", {}).get("error_id")):
            raise prior
    import fxsteps
    result = fxsteps.answer(q, read, limit)
    if result is not None:
        result["_region"] = "steps"
        return result
    if table_request(q) and all(err.code in ("UNSUPPORTED", "UNSUPPORTED_PARAM")
                                for err in (original, prior)):
        import fxtables
        result = fxtables.retry(q, limit)
        if result is not None:
            result["_region"] = "tables"
            return result
    if control_request(q):
        import fxcontrol_cells
        result = fxcontrol_cells.route(q, limit, None)
        if result is not None:
            result["_region"] = "control_cells"
            return result
        filter_dialog_check(q)
    # HF1 has no FX100 dependency. Do not open new filter cells by
    # projecting a request onto a different clock inside that compiler.
    if stop is None and not getattr(prior, "more", {}).get("native_ids"):
        import fxeveryday
        try:
            result = fxeveryday.answer(q, read, limit)
        except (G.GraphError, ArithmeticError, LookupError, TypeError, ValueError, AttributeError):
            result = None
        if result is not None:
            result["_region"] = "everyday"
            return result
    if original.where not in ("outputs", "detail", "diagnostics", "cost", "engine", "hw"):
        import fxideal
        found = fxideal.solve(q, limit)
        if found:
            result = options(q, found[1])
            result["_region"] = "ideal"
            return result
    if not getattr(prior, "more", {}).get("native_ids"):
        import fxexit
        import fxreset
        import fxindexed
        # Recursive calls are strictly downstream of the rule requesting a simpler graph.
        rules = (fxexit.route, fxreset.route, fxindexed.route)
        for rule in rules[rules.index(stop)+1 if stop else 0:]:
            result = rule(q, read, limit, best=prior) if rule is fxindexed.route else rule(q, read, limit)
            if result is not None:
                result["_region"] = "indexed"
                return result
    if stop is None:
        import fxloopdelay
        result = fxloopdelay.answer(q, prior)
        if result is not None:
            result["_region"] = "loopdelay"
            return result
        fxloopdelay.advise(q, prior)
    raise prior


def _prior(q, original, read, limit, options, *, infer=True):
    """A failed retry must leave even the location of the first refusal intact."""
    if not isinstance(q, dict):
        raise original
    d = q.get("design")
    if not isinstance(d, dict) or set(d) != {"blocks", "lines"}:
        raise original
    b = d["blocks"]
    if (not isinstance(b, dict) or not 1 <= len(b) <= G.MAX_BLOCKS
            or any(not isinstance(row, dict) or not isinstance(row.get("type"), str) for row in b.values())
            or not isinstance(d["lines"], list) or not isinstance(q.get("inputs", {}), dict)):
        raise original
    import told_values
    taken = not told_values.unproved(q)   # (not by the rules that came last: the older ones hold their own limits)
    sos = (taken and original.code != "SIMULINK_ERROR" and not getattr(original, "more", {}).get("error_id")
           and any(row["type"] == "BiquadFilter" and ("prodOutputMode" in row or "accumWordLength" in row)
                   for row in b.values()))
    if sos and q.get("engine") == "c" and original.code not in ("LIMIT_EXCEEDED", "BAD_JSON"):
        return biquad(q, read, limit)
    if isinstance(original, HalfStepRefusal) or original.code in ("UNSUPPORTED_WIDTH", "LIMIT_EXCEEDED", "BAD_JSON"):
        raise original
    if SIMULINK_STOPS.search(str(original)):   # (recorded: Simulink itself does not run this design, so no other rule may answer it)
        raise original
    import pid_dialog
    import pid_loop
    controller = pid_dialog.controller(q) if taken else None
    looped = taken and pid_loop.candidate(q)
    if looped and controller is None:   # (a loop in double)
        return controller_in_loop(q, read, limit, options)
    if controller is not None:
        import fxpid
        try:
            result = fxpid.answer(q, controller, read, limit)
        except G.GraphError as error:
            if looped and error.code == "UNSUPPORTED":
                return controller_in_loop(q, read, limit, options)
            raise
        result["_region"] = "pid"
        return result
    if q.get("engine", "auto") not in ("auto", "python"):
        raise original
    import parameter_door
    import fxrequest
    try:
        fxrequest.plain_digits(q)
        try:
            parameter_door.check_request(q)
        except G.GraphError as limit_error:
            # A synchronous HDL counter has its own mask and clock proof.
            # Only this compiler can extend S16's 1/2/3/4 second gate.
            if limit_error.code == "UNSUPPORTED" and limit_error.where.endswith(".CountSampTime"):
                import run_length
                result = periods(run_length.forms(q)[0] if "nsteps" in q and "stop_time" in q else q, read, limit, options)
                if result is not None:
                    result["_region"] = "periods"
                    return result
            raise
    except G.GraphError:
        raise original
    # Keep shorthand out of export. The original request, including its
    # spelling, must independently pass the script writer.
    import request_aliases
    import run_length
    by_time, by_steps = run_length.forms(q)
    notes, whole, kept = [], q, q
    if "stop_time" in q and "stop_time" not in by_steps:
        q = by_steps   # (the first reading of a design of one rate counts steps)
    # (then the same design with the library's own values left out, or put in where this engine asks for them)
    import library_defaults
    from fxcopy import request as deepcopy
    from fxregion_api import established
    try:
        first = library_defaults.inert(q)
        readings = [q] + ([first] if first is not None else [])
    except (ValueError, LookupError, TypeError):
        readings = [q]
    if OPEN_IN_THE_RECORDINGS.search(str(original)):   # (what the recordings leave open is open however it is written: only the inert settings are looked past)
        readings = readings[1:]
    else:
        try:
            readings += [x for x in library_defaults.candidates(q) if x not in readings]
        except (ValueError, LookupError, TypeError):
            pass
    for reading in readings:
        for region in ("spelling", "library"):
            try:
                notes.clear()
                form = request_aliases.candidate(reading, original, notes) if region == "spelling" else reading if reading is not q else None
                if form is None:
                    continue
                _, _, result, hit, refusal = established(deepcopy(form), None)
                if not hit and not refusal:
                    result["_region"] = region
                    result["_form"] = form   # (a script is written from the block's one name)
                    return request_aliases.checked(form, result, notes) if region == "spelling" else result
            except (G.GraphError, ValueError, LookupError, TypeError, ArithmeticError):
                pass
    if OPEN_IN_THE_RECORDINGS.search(str(original)):
        raise original

    # (ZeroCross changes no value in a fixed-step run: the rules below read the design without it, whichever way it is spelled)
    whole = library_defaults.without_zero_cross(whole)
    if whole is not None:
        q, (by_time, by_steps) = whole, run_length.forms(whole)
    else:
        q = kept
    # Port is an order, not a value; and a setting that says what Simulink's library says is no setting: what no rule takes as written is asked once more
    # without them (library_defaults.json holds the library's own values; at the two ports only what was recorded to change nothing)
    forms, last = [q], None
    try:
        q = library_defaults.without_ports(q) or q
        forms = [q]
        forms += library_defaults.candidates(q)
    except (G.GraphError, ValueError, LookupError, TypeError):
        pass
    for q in forms:
        by_time, by_steps = run_length.forms(q)
        for rule in RULES:
            if rule is time_products and not taken:
                continue
            ways = [by_time] if rule in READS_STOP_TIME else [by_steps] if rule not in READS_BOTH else [by_time, by_steps] if "stop_time" in q else [q]
            if rule is laboratory and original.where in ("outputs", "detail", "diagnostics", "cost", "engine", "hw"):
                continue
            result = None
            try:
                for form in ways:
                    try:
                        result = rule(form, read, limit, options)
                    except (G.GraphError, ArithmeticError, ValueError, LookupError, TypeError):
                        if form is ways[-1]:
                            raise
                    if result is not None:
                        break
            except G.GraphError as e:
                if getattr(e, "more", {}).get("error_id"):
                    break
                if rule is time_products and getattr(e, "thin_cell", False):
                    # Keep the established external IC refusal when coverage is sparse.
                    if not any(row.get("InitialConditionSource") == "external" for row in b.values()):
                        raise
                if rule is rates and str(original).startswith("this release answers designs with one sample rate"):
                    original.several_rates = e
                if rule is laboratory and getattr(e, "open_point", False):
                    raise
                if rule is elements and (getattr(e, "final", False) or e.code == "BAD_INPUT"):
                    raise
                if rule in (flipflops, buses):   # (these blocks are drawn out by this rule alone: its reason is the reason)
                    raise
                continue
            except (ArithmeticError, ValueError, LookupError, TypeError):
                # Unrecognised literals, topology or input representation.
                continue
            if result is not None:
                result["_region"], result["_form"] = rule.__name__, form
                return result
    q = forms[0]
    if not taken:
        raise original
    if infer and original.code == "UNSUPPORTED" and original.message.startswith("this loop has no written type"):
        import fxlooptypes
        try:
            result = fxlooptypes.answer(q, original, read, limit)
        except G.GraphError as err:
            if err.code == "TYPE_MISMATCH":
                raise
        except (ArithmeticError, ValueError, LookupError, TypeError):
            pass
        else:
            if result is not None:
                result["_region"] = "loop"
                return result
    if any(row["type"] in ("DiscreteFilter", "DiscreteTransferFcn") for row in b.values()):
        import fxexplicit_graph
        result = fxexplicit_graph.route(q, read, limit, None)
        if result is not None:
            result["_region"] = "explicit"
            return result
    if sos:
        return biquad(q, read, limit)
    raise original
