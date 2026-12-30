"""Four things about a request, settled before and after the engine runs it; the engine itself does not know them.

- Goto and From are wires: every From is replaced by what drives its Goto;
- a Terminator ends a signal nobody reads. It has no output and no effect on types or values, so it is left out of the design, as the
  .slx reader does;
- stop_time on a single-rate design means the same as the number of steps its inputs hold, when it is exactly their last instant;
- a signal that only Constants drive is logged once by Simulink, at t = 0; the reply repeats the value at every step and says so."""
import re
from fractions import Fraction

BACK = "back propagation"
SINK = "a Terminator is taken as a sink: it has no effect on types or values and is left out of the run"
ONCE = "only a Constant drives this output: Simulink logs it once, at t = 0; the value is repeated here at every step"
MAYBE = "only Constants drive this output: Simulink may log it once, at t = 0; not verified for this path"
# blocks without a state: behind them the signal keeps the Constant's sample time (recorded in Simulink)
KEEPS = ("Gain", "DataTypeConversion", "ExtractBits", "BitSlice", "Sum", "Product", "Lookup1D", "Switch", "RelationalOperator", "Saturation",
         "Bias", "CompareToConstant", "CompareToZero", "IncrementRealWorld", "IncrementStoredInteger")   # (the last five: tests/timed_constants, 29 December 2026)
# blocks that run at the model's steps whatever drives them (recorded in Simulink)
STEPS = ("UnitDelay", "Delay", "DiscreteIntegrator", "DiscreteFir", "DiscreteFilter", "MATLABFunction", "ZeroOrderHold", "EnabledOutport",
         "Downsample", "Upsample")


def _refuse(code, where, message):
    import fxgraph_lib
    raise fxgraph_lib.GraphError(code, where, message)


def _lines(design):
    return [x for x in design.get("lines") or [] if isinstance(x, dict)] if isinstance(design.get("lines"), list) else []


def without_terminators(req):
    """(the request without its Terminator blocks, their names)"""
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    ends = sorted(n for n, b in blocks.items() if isinstance(b, dict) and b.get("type") == "Terminator") if isinstance(blocks, dict) else []
    if not ends or not isinstance(design.get("lines"), list):
        return req, []
    lines = _lines(design)
    for n in ends:
        where = "design.blocks." + n
        more = sorted(k for k in blocks[n] if k != "type")
        if more:
            _refuse("BAD_PARAM", where + "." + more[0], "a Terminator has no parameter %s" % more[0])
        if any(x.get("src") == n for x in lines):
            _refuse("BAD_CONNECTION", where, "a Terminator has no output")
        into = [x for x in lines if x.get("dst") == n]
        if len(into) != 1 or str(into[0].get("dport", 1)) != "1" or into[0].get("src") not in blocks:
            _refuse("BAD_CONNECTION", where, "a Terminator takes one line, into its port 1")
    left = [x for x in design["lines"] if not (isinstance(x, dict) and x.get("dst") in ends)]
    read = {x.get("src") for x in left if isinstance(x, dict)}
    for x in lines:
        b = blocks.get(x.get("src"))
        if x.get("dst") in ends and isinstance(b, dict) and x["src"] not in read and BACK in str(
                b.get("OutDataTypeStr", BACK if b.get("type") == "DataTypeConversion" else "")):
            _refuse("UNSUPPORTED", "design.blocks.%s.OutDataTypeStr" % x["src"], "%s takes its type by back propagation and drives a "
                    "Terminator only: the type Simulink gives it is not recorded; write its output type, or leave the block out" % x["src"])
    return dict(req, design=dict(design, blocks={n: b for n, b in blocks.items() if n not in ends}, lines=left)), ends


def plain_digits(req):
    """a digit outside 0 - 9 (a full-width 4, say) in a parameter: Simulink stops there (InvParamSetting; UNRECORDED_5)"""
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    for n, b in blocks.items() if isinstance(blocks, dict) else ():
        for k, v in b.items() if isinstance(b, dict) else ():
            if k not in ("Script", "Description", "Name", "Tag") and odd_digit(v):
                _refuse("BAD_PARAM", "design.blocks.%s.%s" % (n, k), "%r holds a digit that is none of 0 - 9: Simulink stops there" % (v,))


def odd_digit(v):
    return isinstance(v, str) and not v.isascii() and any(c.isnumeric() and not c.isascii() for c in v)


# blocks typed by back propagation into a Terminator only (native, TERM_BP_1, 41 designs): a Conversion and a Constant are double there, a
# Gain, Sum and Product have the type of their first input; a Delay, Abs or Gain between them and the Terminator changes nothing of it
ENDS = ("DataTypeConversion", "Constant", "Gain", "Sum", "Product")
BETWEEN = ENDS + ("UnitDelay", "Delay", "Abs")


def _back(b):
    return BACK in str(b.get("OutDataTypeStr", BACK if b.get("type") == "DataTypeConversion" else ""))


def ended(blocks, lines, ends, kept=()):
    """{block: what Simulink makes of it} of the blocks nothing reads but Terminators (ends), when one of them takes its type from there. No other
    signal depends on them, so they are left out of the run"""
    out, dead = {}, set()
    for x in lines:
        out.setdefault(x.get("src"), set()).add(x.get("dst"))
    more = True
    while more:
        new = {n for n, b in blocks.items() if n not in dead and n not in ends and n not in kept and isinstance(b, dict) and b.get("type") in BETWEEN
               and out.get(n) and out[n] <= dead | set(ends)}
        dead |= new
        more = bool(new)
    typed = {n: "double" if blocks[n]["type"] in ("DataTypeConversion", "Constant") else "the type of its first input" for n in dead
             if _back(blocks[n])}
    # recorded: a Conversion or a Constant with one block behind it, or any of ENDS straight into the Terminator
    fine = all(blocks[n]["type"] in ("DataTypeConversion", "Constant") or out[n] <= set(ends) for n in typed) and \
        not any(y in dead for n in dead for z in out[n] if z in dead for y in out[z])
    return {n: typed.get(n, "its signal ends there") for n in sorted(dead)} if typed and fine else {}


def without_ended(req):
    """(the request without the blocks of ended() and the Terminators behind them, what they are)"""
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict) or not isinstance(design.get("lines"), list) or not all(isinstance(b, dict) for b in blocks.values()):
        return req, {}
    ends = {n for n, b in blocks.items() if b.get("type") == "Terminator"}
    lines = _lines(design)
    asked = set(req["outputs"]) if isinstance(req.get("outputs"), list) and all(isinstance(n, str) for n in req["outputs"]) else set()
    dead = ended(blocks, lines, ends, asked) if ends else {}
    if not dead or any(x.get("dst") in dead and x.get("src") not in dead and x.get("src") in blocks and _back(blocks[x["src"]]) for x in lines):
        return req, {}
    gone = set(dead) | {n for n in ends if any(x.get("dst") == n and x.get("src") in dead for x in lines)}
    return dict(req, design=dict(design, blocks={n: b for n, b in blocks.items() if n not in gone},
                                 lines=[x for x in design["lines"] if not (isinstance(x, dict) and (x.get("src") in gone or x.get("dst") in gone))])), dead


def without_tags(req):
    """(the request with every From replaced by what drives its Goto, {From: Goto's driver}): Goto and From carry a signal and do nothing to
    it (native, SCRIPT_1B_1 h046 - h054)"""
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    kinds = {n: b["type"] for n, b in blocks.items() if isinstance(b, dict) and b.get("type") in ("Goto", "From")} if isinstance(blocks, dict) else {}
    if not kinds or not isinstance(design.get("lines"), list):
        return req, {}
    lines, tags = _lines(design), {}
    for i, x in enumerate(design["lines"]):
        for k in ("src", "dst"):
            if isinstance(x, dict) and k not in x:
                _refuse("BAD_CONNECTION", "design.lines[%d].%s" % (i, k), "a line needs src and dst")
    for n in sorted(kinds):
        where, b = "design.blocks." + n, blocks[n]
        for k in sorted(b):
            if k not in ("type", "GotoTag", "IconDisplay") and not (k == "TagVisibility" and kinds[n] == "Goto"):
                _refuse("BAD_PARAM", where + "." + k, "a %s has no parameter %s" % (kinds[n], k))
        if b.get("TagVisibility", "local") not in ("local", "global"):
            _refuse("UNSUPPORTED", where + ".TagVisibility", "TagVisibility %r is not supported: local or global" % (b["TagVisibility"],))
        into, tag = [x for x in lines if x.get("dst") == n], str(b.get("GotoTag", "A"))
        if kinds[n] == "From":
            if into:
                _refuse("BAD_CONNECTION", where, "a From has no input")
            continue
        if any(x.get("src") == n for x in lines):
            _refuse("BAD_CONNECTION", where, "a Goto has no output")
        if len(into) != 1 or str(into[0].get("dport", 1)) != "1" or into[0].get("src") not in blocks:
            _refuse("BAD_CONNECTION", where, "a Goto takes one line, into its port 1")
        if tag in tags:
            _refuse("BAD_PARAM", where + ".GotoTag", "two Goto blocks have the tag %s: Simulink stops there" % tag)
        tags[tag] = into[0]

    def source(x):
        passed = set()
        while kinds.get(x["src"]) == "From":
            n, tag = x["src"], str(blocks[x["src"]].get("GotoTag", "A"))
            if n in passed:
                _refuse("BAD_CONNECTION", "design.blocks." + n, "this From reads a Goto that it drives itself")
            away = sorted(g for g, k in kinds.items() if k == "Goto" and str(blocks[g].get("GotoTag", "A")) == tag and
                          g.rpartition("/")[0] != n.rpartition("/")[0])
            if away:   # a local tag is not seen there, and a global one does not pass the border of an enabled or triggered subsystem
                _refuse("UNSUPPORTED", "design.blocks." + n + ".GotoTag", "the Goto of the tag %s, %s, is in another subsystem: only a Goto and a "
                        "From of one level are supported; draw the line" % (tag, away[0]))
            if tag not in tags:
                _refuse("UNSUPPORTED", "design.blocks." + n + ".GotoTag", "no Goto has the tag %s: Simulink gives 0 there, which is not "
                        "supported" % tag)
            if str(x.get("sport", 1)) != "1":
                _refuse("BAD_CONNECTION", "design.blocks." + n, "a From has one output")
            passed.add(n)
            x = tags[tag]
        return x
    new = []
    for x in design["lines"]:
        if not isinstance(x, dict) or kinds.get(x.get("dst")) == "Goto":
            if not isinstance(x, dict):
                new.append(x)
            continue
        s = source(x) if x.get("src") in kinds else x
        y = dict(x, src=s["src"])
        if "sport" in s or "sport" in y:
            y["sport"] = s.get("sport", 1)
        new.append(y)
    # a Goto that no From reads ends its signal, as a Terminator does (TERM_BP_1 t039)
    unread = {x["dst"]: x for t, x in tags.items() if not any(k == "From" and str(blocks[n].get("GotoTag", "A")) == t for n, k in kinds.items())}
    for n, x in sorted(unread.items()):
        s = source(x)
        new.append(dict(x, src=s["src"], sport=s.get("sport", 1)))
    named_ = [n for n in (req.get("outputs") if isinstance(req.get("outputs"), list) else ()) if n in kinds]
    if named_:
        _refuse("UNSUPPORTED", "outputs", "%s is a %s: ask for the block that drives the signal" % (named_[0], kinds[named_[0]]))
    return dict(req, design=dict(design, blocks={n: {"type": "Terminator"} if n in unread else b for n, b in blocks.items() if n not in kinds or n in unread}, lines=new)), \
        {n: source({"src": n})["src"] for n in sorted(kinds) if kinds[n] == "From"}


def _number(text):
    text = str(text).strip()
    return Fraction(text) if re.fullmatch(r"\d+(?:\.\d*)?(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?|\d+/[1-9]\d*", text) else None


def without_stop_time(req, refusal):
    """The request without stop_time when the engine refused it as single-rate and it is the last instant of the inputs; else None"""
    if (refusal.code, refusal.where) != ("BAD_PARAM", "stop_time") or "only for multirate" not in refusal.message:
        return None
    if "nsteps" in req:   # (both given: engine/run_length.py holds them against each other, and names both where they differ)
        import run_length
        both = run_length.forms(req)[1]
        return both if "stop_time" not in both else None
    ports = [b for b in req["design"]["blocks"].values() if isinstance(b, dict) and b.get("type") == "Inport"]
    hw = req.get("hw") if isinstance(req.get("hw"), dict) else {}
    own = {str(b["SampleTime"]).strip() for b in ports if str(b.get("SampleTime", "-1")).strip() not in ("-1", "")}
    step = _number(own.pop() if len(own) == 1 else hw.get("FixedStep", "1")) if len(own) < 2 else None
    inputs = req.get("inputs") if isinstance(req.get("inputs"), dict) else {}
    counts = {len(v.get("ints", v.get("hex", v.get("vals", ())))) for v in inputs.values() if isinstance(v, dict)}
    stop = _number(req["stop_time"])
    if not ports or step is None or step <= 0 or stop is None or len(counts) != 1 or not min(counts):
        return None
    count = counts.pop()
    if stop < (count - 1) * step and (stop / step).denominator == 1:
        return dict({k: v for k, v in req.items() if k != "stop_time"}, nsteps=int(stop / step) + 1)
    if stop != (count - 1) * step:
        _refuse("BAD_PARAM", "stop_time", "this design has one rate: its inputs hold %d samples at period %s, up to t = %s, and stop_time is "
                "%s; give nsteps for fewer steps, or inputs of the right length (stop_time of another length is only for multirate designs)"
                % (count, step, (count - 1) * step, req["stop_time"]))
    return {k: v for k, v in req.items() if k != "stop_time"}


# blocks with a state or a clock of their own, beside STEPS: what they give is sampled whatever drives them
CLOCKED = STEPS + ("DiscreteTransferFcn", "BiquadFilter", "TappedDelay", "RateLimiter", "RateTransition", "Repeat", "NCO", "CounterLimited", "CounterFreeRunning",
                   "BitRotate", "BitShift")   # (behind a Constant Simulink logs those two at every step)
WIRING = ("Mux", "Demux", "Selector", "BusCreator", "BusSelector", "SignalSpecification", "Reshape", "Concatenate")


def _whole_numbers(text):
    """[3, 1] of '[3 1]' or '3', else None"""
    text = str(text).strip()
    body = text[1:-1] if text.startswith("[") and text.endswith("]") else text
    parts = [x for x in re.split(r"[\s,;]+", body.strip()) if x]
    return [int(x) for x in parts] if parts and all(re.fullmatch(r"\d+", x) for x in parts) else None


# what keeps an output going at every step behind Constants (recorded in Simulink): blocks with a state; and the sources with samples of their own
STATES = ("UnitDelay", "Delay", "DiscreteIntegrator", "DiscreteFir", "DiscreteFilter", "DiscreteTransferFcn", "BiquadFilter", "RateLimiter", "DetectChange",
          "DetectIncrease", "DetectDecrease", "DetectRisePositive", "DetectRiseNonnegative", "DetectFallNegative", "DetectFallNonpositive")
SAMPLED = ("Inport", "CounterLimited", "CounterFreeRunning", "HDLCounter", "Step", "Sin", "Sine", "SineWave", "DiscretePulseGenerator", "PulseGenerator", "Ramp",
           "RepeatingSequenceStair", "RepeatingSequenceInterpolated")


# What a design may hold in which a sample time written on the way of an output of Constants is answered: a list of what is let in. Blocks that run at the one period whatever they do
LET_IN = frozenset(("Inport", "Outport", "Constant", "Gain", "Sum", "Product", "DataTypeConversion", "UnitDelay", "Delay", "DiscreteIntegrator", "DiscreteFir", "DiscreteFilter",
                    "DiscreteTransferFcn", "Saturation", "Switch", "RelationalOperator", "LogicalOperator", "CompareToConstant", "CompareToZero", "Abs", "MinMax", "Bias", "Signum",
                    "UnaryMinus", "DeadZone", "Lookup1D", "Lookup2D", "Mux", "Demux", "Selector"))
OUTER = {"ShowEnablePort": "off", "ExternalReset": "none", "InitialConditionSource": ("internal", "dialog"), "InitialStatesSource": "dialog", "DelayLengthSource": "dialog"}


OPEN = [False]   # (the door of let_in: a request is read with it shut, as ever, and once more with it open only when it was refused. What was answered before goes its old way)


def opens(req):
    """whether a refused request is one that let_in could let in"""
    shut, OPEN[0] = OPEN[0], True
    try:
        beyond_a_double(req)   # (refused for such a number: nothing may read it again)
        return bool(let_in(without_tags(req)[0]["design"], req.get("hw"))[1])
    except Exception:   # (no design that can be read: it stays refused by its own words)
        return False
    finally:
        OPEN[0] = shut


def let_in(design, hw=None):
    """(the period, {Outport: the Constants before it}) of the outputs that Constants alone drive and that Simulink logs at every step, because the period is written on their way; (None, {})
    where nothing is of the kind. Recorded (tests/timed_constants, 127 designs): every Inport writes the period, nothing writes another, and the time stands at every Constant that leads
    to the output, whatever wiring is between; or at the Outport, the one Gain or the one Data Type Conversion between a single Constant and the output"""
    import run_length
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not OPEN[0] or not isinstance(blocks, dict) or not all(isinstance(b, dict) and b.get("type") in LET_IN for b in blocks.values()):
        return None, {}
    into = {}
    for x in _lines(design):
        into.setdefault(x.get("dst"), []).append(x.get("src"))
    times = run_length.written(design)
    period = set().union(*times.values())
    step = (hw or {}).get("FixedStep")
    ins = [n for n, b in blocks.items() if b["type"] == "Inport"]
    if len(period) != 1 or not period.isdisjoint((None, 0)) or not ins or not all(n in times for n in ins) or step is not None and _number(step) not in period:
        return None, {}
    if any(str(b.get(k, "")).strip().lower() not in (v if isinstance(v, tuple) else (v,)) for b in blocks.values() for k, v in OUTER.items() if k in b) or any(
            n not in into for n, b in blocks.items() if b["type"] not in ("Inport", "Constant")) or any(
            "SampleTime" in b and n not in times and str(b["SampleTime"]).strip().lower() != "inf" for n, b in blocks.items() if b["type"] == "Constant"):
        return None, {}
    found = {}
    for n, b in blocks.items():
        if b["type"] != "Outport":
            continue
        way, todo = {n}, [n]
        while todo:
            for k in into.get(todo.pop(), ()):
                if k not in way:
                    way.add(k)
                    todo.append(k)
        kinds = [blocks[k]["type"] for k in way if k != n]
        by, here = [k for k in way if blocks[k]["type"] == "Constant"], [k for k in way if k in times]
        if not by or not here or not set(kinds) <= {"Constant", "Gain", "DataTypeConversion", "Sum", "Mux", "Demux", "Selector"} or any("SampleTime" in blocks[k] and k not in times
                and blocks[k]["type"] != "Constant" for k in way):
            continue
        if all(k in times for k in by) and all(blocks[k]["type"] in ("Constant", "Outport") for k in here) or len(by) == 1 and len(here) == 1 and (
                here[0] == n or blocks[here[0]]["type"] in ("Gain", "DataTypeConversion")) and sorted(kinds) in (["Constant"], ["Constant", "Gain"], ["Constant", "DataTypeConversion"]):
            found[n] = sorted(by)
    return next(iter(period)), found


def constant_outputs(design, types):
    """the Outports that hang on Constants alone: none of STATES and SAMPLED stands anywhere on their ways back; or one does, and yet no element that
    arrives depends on it"""
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict):
        return []
    fed = {}
    for x in _lines(design):
        fed.setdefault(x.get("dst"), []).append(x.get("src"))
    found, every = set(), let_in(design)[1]
    for n, b in blocks.items():
        if isinstance(b, dict) and b.get("type") == "Outport":
            seen, todo = set(), list(fed.get(n, ()))
            while todo:
                k = todo.pop()
                if k not in seen and isinstance(blocks.get(k), dict):
                    seen.add(k)
                    todo += fed.get(k, ())
            if not any(blocks[k].get("type") in STATES + SAMPLED for k in seen) and n not in every:
                found.add(n)
    try:
        found |= set(logged_once(design, types))
    except Exception as e:   # (an element that is not followed: the reply of fxgraph refuses it by its own words)
        if getattr(e, "code", None) is None:
            raise
    return sorted(found)


def written_times(design, types, hw=None):
    """refuses a sample time written on the way of an output that hangs, or has an element that hangs, on Constants alone, but in the designs of let_in: whether Simulink logs such an
    output once or at every step turns on it"""
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict) or not any(isinstance(b, dict) and "SampleTime" in b for b in blocks.values()):
        return
    still = logged_once(design, types, True)
    every = let_in(design, hw)[1]
    if every and all(n in every or not _way_timed(blocks, design, n) for n in still if blocks[n]["type"] == "Outport"):
        return
    for n in sorted(still):
        b = blocks[n]
        text = str(b.get("SampleTime", ""))
        if "SampleTime" in b and not (b["type"] == "Constant" and text.strip().lower() == "inf"):
            _refuse("UNSUPPORTED", "design.blocks.%s.SampleTime" % n, "SampleTime %r on the way of an output that only Constants drive: Simulink logs such an output "
                    "once or at every step by it. Answered is the one period of the design, written at every Inport and at every Constant that leads to the output" % text[:40])


def _way_timed(blocks, design, port):
    """whether a sample time is written on the way to an Outport"""
    seen, todo = {port}, [port]
    while todo:
        n = todo.pop()
        for x in _lines(design):
            if x.get("dst") == n and x.get("src") not in seen:
                seen.add(x.get("src"))
                todo.append(x.get("src"))
    return any("SampleTime" in blocks.get(n, {}) and str(blocks[n]["SampleTime"]).strip().lower() != "inf" for n in seen)


def logged_once(design, types=None, ways=False):
    """{Outport: sentence} for the outputs of which no element depends on an Inport or on a block with a state or a sample time: Simulink logs them once.
    Followed element by element through the blocks that are wiring; every other block runs whole as soon as one of its inputs does.
    types: the compiled types of the answer, which tell how many elements a signal has. ways: sample times that are written are passed over, and the
    blocks are given, the Outport among them, that lead to an output of which some element is such"""
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict) or {str(b.get("type")) for b in blocks.values() if isinstance(b, dict)}.isdisjoint(("Constant", "Ground", "BusCreator", "BusSelector", "BusAssignment")):
        return {}   # (without a Constant every element is sampled; a bus is followed all the same: some are not decided)
    into, width = {}, {}
    for x in _lines(design):
        into.setdefault(x.get("dst"), {})[str(x.get("dport", 1))] = (x.get("src"), str(x.get("sport", 1)))
    for k in types or ():
        e = re.fullmatch(r"(.*)\[([0-9]+)\]", k, re.S)
        if e and e[1] in blocks:
            width[e[1]] = max(width.get(e[1], 1), int(e[2]))
    kinds = {}

    def undecided(n):
        _refuse("UNSUPPORTED", "design.blocks.%s" % n, "whether Simulink logs the signal behind this block once or at every step is not decided here: a Constant "
                "and a sampled signal meet in it")

    def of(source, seen):
        """[whether it is sampled] of the elements of a signal; of a bus, one such list for each of its signals"""
        n, port = source
        if (n, port) in kinds:
            return kinds[n, port]
        b = blocks.get(n)
        t = b.get("type") if isinstance(b, dict) else None
        w = width.get(n, 1)
        own = str(b.get("SampleTime", "-1" if t != "Constant" else "inf")).strip().lower() if b and not ways else "-1"
        ports = [into.get(n, {})[k] for k in sorted(into.get(n, {}), key=lambda k: (len(k), k))]
        if t in ("Constant", "Ground") and own in ("-1", "inf", ""):
            r = [False] * w
        elif t is None or n in seen or not ports or t in CLOCKED or t.startswith(("Detect", "HDL", "CIC", "FIR")) or own not in ("-1", "", "inf"):
            r = [True] * w
        else:
            ins = [of(x, seen | {n}) for x in ports]
            flat = [y for x in ins for y in (x if not x or isinstance(x[0], bool) else [z for u in x for z in u])]
            if len(set(flat)) == 1:
                r = [flat[0]] * (len(flat) if t in ("Mux", "Concatenate") else w)
                if t == "BusCreator":
                    r = ins
            elif t in ("Mux", "Concatenate"):
                r = flat
            elif t == "BusCreator":
                r = ins
            elif t == "SignalSpecification":
                r = ins[0]
            elif t == "Reshape":
                undecided(n)
            elif t == "Selector":
                at = _whole_numbers(b.get("Indices", b.get("Elements", "1")))
                if at is None or len(ports) > 1 or "one" not in str(b.get("IndexMode", "One-based")).lower() or not all(1 <= x <= len(flat) for x in at):
                    undecided(n)
                r = [flat[x - 1] for x in at]
            elif t == "Demux":
                parts = _whole_numbers(b.get("Outputs", "2"))
                if parts is not None and not str(b.get("Outputs", "2")).strip().startswith("["):   # so many ports, the first ones take what is over
                    parts = [len(flat) // parts[0] + (k < len(flat) % parts[0]) for k in range(parts[0])] if parts[0] else None
                if parts is None or sum(parts) != len(flat) or not port.isdigit() or not 1 <= int(port) <= len(parts):
                    undecided(n)
                k = sum(parts[:int(port) - 1])
                r = flat[k:k + parts[int(port) - 1]]
            elif t == "BusSelector":
                names = [x.strip() for x in str(b.get("OutputSignals", "")).split(",")]
                e = re.fullmatch(r"signal(\d+)", names[int(port) - 1]) if port.isdigit() and 0 < int(port) <= len(names) else None
                if not e or not isinstance(ins[0][0], list) or not 1 <= int(e[1]) <= len(ins[0]):
                    undecided(n)
                r = ins[0][int(e[1]) - 1]
            else:
                r = [True] * w
        kinds[n, port] = r
        return r

    def plain(source):
        """whether every block between the Constants and here is one whose record shows the single log"""
        n = source[0]
        t = blocks[n].get("type")
        return t in ("Constant", "Ground") or t in KEEPS + WIRING and all(plain(x) for x in into.get(n, {}).values())
    def some(r):
        return any(some(x) if isinstance(x, list) else not x for x in r)
    out, every = {}, let_in(design)[1] if ways is not True else ()
    for n, b in sorted(blocks.items()):
        if isinstance(b, dict) and b.get("type") == "Outport" and "1" in into.get(n, {}) and n not in every:
            r = of(into[n]["1"], frozenset())
            if ways:
                todo = [into[n]["1"]] if some(r) else []
                out.update({n: ""} if todo else {})
                while todo:
                    x = todo.pop()
                    if x[0] not in out and isinstance(blocks.get(x[0]), dict) and some(of(x, frozenset())):
                        out[x[0]] = ""
                        todo += into.get(x[0], {}).values()
                continue
            if not any(any(x) if isinstance(x, list) else x for x in r):
                out[n] = ONCE if plain(into[n]["1"]) else MAYBE
    return out


def rates_told(req, res):
    """{field: sentence} for a design of several rates whose shortest input ends the run before the others"""
    periods = res.get("sample_times")
    if not isinstance(periods, dict):
        return {}
    blocks, inputs = req["design"]["blocks"], req.get("inputs") if isinstance(req.get("inputs"), dict) else {}
    ends = {}
    for n, b in blocks.items():
        v, p = inputs.get(n), _number(periods.get(n, ""))
        if isinstance(b, dict) and b.get("type") == "Inport" and isinstance(v, dict) and p:
            count = len(v.get("ints", v.get("hex", v.get("vals", ()))))
            if count:
                ends[n] = (count - 1) * p
    out = {}
    end = _number((res.get("metrics") or {}).get("stop_time", ""))
    if "stop_time" not in req and "nsteps" not in req and ends and end is not None and end < max(ends.values()):
        first = sorted(n for n in ends if ends[n] == min(ends.values()))
        out["run_ended_early"] = ("no stop_time is given: the run ends at t = %s, the last sample of Inport %s; other inputs hold samples up "
                                  "to t = %s. Give stop_time to run further" % (end, ", ".join(first), max(ends.values())))
    return out


def named(ends):
    return {n: SINK for n in ends}


def offset_needs_stop(req):
    """an input with a sample-time offset and no stop time: the run would end at the shortest input without the offset, short of its last sample"""
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict) or "stop_time" in req or "nsteps" in req or not isinstance(req.get("inputs"), dict):
        return
    for n, b in blocks.items():
        if isinstance(b, dict) and b.get("type") == "Inport" and n in req["inputs"]:
            parts = str(b.get("SampleTime", "-1")).strip().strip("[]").replace(",", " ").split()
            if len(parts) == 2 and not re.fullmatch(r"[+-]?0*\.?0*(?:[eE][+-]?\d+)?", parts[1]):
                _refuse("MISSING_FIELD", "stop_time", "stop_time is required: the Inport %s samples with an offset, %s, and the time of its last sample "
                        "is offset + (samples - 1) * period; give the stop time" % (n, b["SampleTime"]))


SCALAR = ("Relay", "RateLimiter", "DiscreteTransferFcn")


def scalar_block(design):
    """Find a possible scalar extension after the usual path refused."""
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if isinstance(blocks, dict):
        return next((n for n, b in blocks.items() if isinstance(b, dict) and b.get("type") in SCALAR), None)


def model_settings(req):
    """(the request with its design free of `ignored_settings`, which fxslx writes beside the blocks; those settings)"""
    import parameter_door
    design = req.get("design") if isinstance(req, dict) else None
    parameter_door.check(design)   # (every program reads a request through here first)
    parameter_door.check_request(req)
    offset_needs_stop(req)
    left = design.get("ignored_settings") if isinstance(design, dict) else None
    if not isinstance(left, dict):
        return req, {}
    return dict(req, design={k: v for k, v in design.items() if k != "ignored_settings"}), left


SKIPPED = {"fxgraph": ("name", "out"), "fxexport": ("blockers", "cost", "detail", "diagnostics", "outputs", "times")}   # what only the other of the two commands uses


def one_name(req):
    """The request with every other name of a block (FIR, DiscreteFIRFilter) as the one name of it, for the export: what fxgraph answers under either name is written
    alike. Where the shorthand asks for more than its name, a signed input say, the request stays, and the rule that answers it writes the script"""
    import request_aliases
    from fxgraph_lib import GraphError
    blocks = (req.get("design") or {}).get("blocks") if isinstance(req.get("design"), dict) else None
    for n in blocks if isinstance(blocks, dict) else ():
        notes = []
        try:
            form = request_aliases.candidate(req, GraphError("UNSUPPORTED", "design.blocks.%s" % n, ""), notes)
        except (GraphError, KeyError, TypeError, ValueError):
            return req
        if form is not None:
            return req if any("required_input_sign" in x for x in notes) else form
    return req


# (Simulink stops where the setting is written and names no object, as [], the library's own text, or as an empty text: 30 December 2026, 16 designs and 12)
NO_OBJECT = ("UnitDelay", "Delay", "Memory", "DiscreteFir", "DiscreteIntegrator")


# a number whose exponent is 1000 or more, up or down: made exact it has as many digits as its exponent says, and the program is busy without an end (30 December 2026: Gain 1e-99999999)
_LONG = re.compile(r"(?<![A-Za-z0-9_.])([0-9]+\.?[0-9]*|\.[0-9]+)[eEdD]([-+]?)0*([1-9][0-9]{3,})")


def beyond_a_double(req):
    """refuses such a number in any setting, in hw and in stop_time, before a rule makes it exact, where a double does not hold it. What it is there says the double itself, read from the whole text, digits
    and exponent together: 1e-0005 and 0.00001e310 are plain numbers, and so is a long row of zeros with a large exponent behind it"""
    design = req.get("design")
    blocks = design.get("blocks") if isinstance(design, dict) else None
    texts = [("design.blocks.%s.%s" % (n, k), v) for n, b in (blocks.items() if isinstance(blocks, dict) else ()) if isinstance(b, dict) for k, v in b.items() if k not in ("type", "Script", "Description", "Name", "Tag")]
    texts += [("hw." + str(k), v) for k, v in (req["hw"].items() if isinstance(req.get("hw"), dict) else ())] + [("stop_time", req.get("stop_time"))]
    for where, v in texts:
        for m in _LONG.finditer(v) if isinstance(v, str) else ():
            x = float("%se%s%s" % m.groups())
            if x and x != float("inf"):
                continue
            number = m[0] if len(m[0]) <= 60 else m[0][:28] + "..." + m[0][-28:]
            if not m[1].strip("0."):
                _refuse("UNSUPPORTED", where, "%s is 0, and its exponent is not worked out here: write 0" % number)
            _refuse("UNSUPPORTED", where, "%s is a number that no double holds: it is %s there. Write %s" % (number, "Inf" if x else "0", "a number up to 1.797e308" if x else
                                                                                                    "0, or a number from 2.23e-308 up"))


# (a period written so small: Simulink runs at 1e-310 s and stops at 1e-320, 5e-324 and half of that, FixedStepNEFundStep: 84 recordings of 30 December 2026)
SHORTEST_TIME, TIMES = 1e-310, ("SampleTime", "tsamp", "samptime", "CountSampTime", "Ts")


def too_short(req):
    """refuses a period, in a block or in hw, below the shortest that ran in Simulink. (A plain 0 is no period, and has its own words)"""
    design = req.get("design")
    blocks = design.get("blocks") if isinstance(design, dict) else None
    times = [("design.blocks.%s.%s" % (n, k), b[k]) for n, b in (blocks.items() if isinstance(blocks, dict) else ()) if isinstance(b, dict) for k in TIMES if k in b]
    times += [("hw.FixedStep", req["hw"]["FixedStep"])] if isinstance(req.get("hw"), dict) and "FixedStep" in req["hw"] else []
    for where, v in times:
        m = re.fullmatch(r"[\[\s]*\+?((?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?)(?:[\s,].*|\])?", v.strip(), re.S) if isinstance(v, str) else None
        if m and re.search("[1-9]", re.split("[eE]", m[1])[0]) and float(m[1]) < SHORTEST_TIME:
            _refuse("UNSUPPORTED", where, "a period of %s s: from 1e-310 up it was compared with Simulink, and at 1e-320 and below Simulink stops (FixedStepNEFundStep)" % m[1][:40])


def one_name_twice(req):
    """refuses a block that has the name of a subsystem level: S beside S/g. Simulink stops there, BlockAlreadyExists (30 December 2026); fxexport refused it already"""
    design = req.get("design")
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict):
        return
    levels = {}
    for n in blocks:
        parts = n.split("/")
        for k in range(1, len(parts)):
            levels.setdefault("/".join(parts[:k]), n)
    for n in sorted(set(levels) & set(blocks)):
        _refuse("BAD_PARAM", "design.blocks." + n, "the block %s has the name of the subsystem in which %s stands: Simulink stops there (BlockAlreadyExists); give one of them another name" % (n[:60], levels[n][:60]))


def ports_in_a_level(req):
    """refuses an Inport or an Outport whose name puts it inside a subsystem, A/v: signals enter and leave at the top level. An Inport of a subsystem with no line to it
    gives 0 in Simulink, whatever samples are told for it, and an Outport of a subsystem is no output of the model; earlier versions took both for ports of the model (18
    Inports of the native runs of 30 December 2026: 16 with other values, 2 where Simulink stops). An EnabledOutport is another block and stays as it is"""
    design = req.get("design")
    blocks = design.get("blocks") if isinstance(design, dict) else None
    for n, b in sorted(blocks.items()) if isinstance(blocks, dict) else ():
        if isinstance(b, dict) and b.get("type") in ("Inport", "Outport") and "/" in n:
            level = n.rpartition("/")[0]
            _refuse("UNSUPPORTED", "design.blocks." + n, "the Inport %s stands inside the subsystem %s: a signal enters at the top level; name it without a slash and draw the line "
                    "to the block inside" % (n, level) if b["type"] == "Inport" else "the Outport %s stands inside the subsystem %s: a signal leaves at the top level; name it "
                    "without a slash and draw the line from the block inside, or from the EnabledOutport of a subsystem that is enabled, triggered or reset" % (n, level))


def inherits_a_type(req):
    """refuses a root Inport that WRITES Inherit: auto beside samples that are not double: it is double in Simulink, which stops there, LoadingDataTypeMismatch (27 December 2026, W102 case 83; what was
    recorded on 30 December had the setting replaced by the recorder). Left out, the setting is the type of the samples here"""
    design, inputs = req.get("design"), req.get("inputs")
    blocks = design.get("blocks") if isinstance(design, dict) else None
    for n, b in sorted(blocks.items()) if isinstance(blocks, dict) and isinstance(inputs, dict) else ():
        if isinstance(b, dict) and b.get("type") == "Inport" and str(b.get("OutDataTypeStr", "")).strip() == "Inherit: auto" and any(
                isinstance(v, dict) and v.get("type") != "double" for k, v in inputs.items() if k == n or re.fullmatch(re.escape(n) + r"\[[0-9, ]+\]", k)):
            _refuse("UNSUPPORTED", "design.blocks.%s.OutDataTypeStr" % n, "OutDataTypeStr Inherit: auto written at an Inport whose samples are not double: Simulink stops there (LoadingDataTypeMismatch); "
                    "leave the setting out, or write the type of the samples")


def inherits_a_width(req):
    """refuses a root Inport that WRITES PortDimensions -1 beside samples of several elements: Simulink takes it for one element and stops (DatasetRootInportError; 30 December 2026, 3 kinds of design).
    Left out, the width is that of the samples here; beside one element -1 changes nothing"""
    design, inputs = req.get("design"), req.get("inputs")
    blocks = design.get("blocks") if isinstance(design, dict) else None
    for n, b in sorted(blocks.items()) if isinstance(blocks, dict) and isinstance(inputs, dict) else ():
        if isinstance(b, dict) and b.get("type") == "Inport" and re.fullmatch(r"\[?\s*-\s*1(\.0*)?\s*\]?", str(b.get("PortDimensions", "")).strip()):
            wide = sum(re.fullmatch(re.escape(n) + r"\[[0-9, ]+\]", str(k)) is not None for k in inputs)
            if wide > 1:
                _refuse("UNSUPPORTED", "design.blocks.%s.PortDimensions" % n, "PortDimensions -1 written at an Inport with %d elements: Simulink stops there (DatasetRootInportError); write the number of "
                        "elements, PortDimensions %d, or leave the setting out" % (wide, wide))


def type_of_an_open_input(req):
    """refuses the two forms in which the type of a Sum hangs on an input that has no line. Simulink gives that input a type of its own; here the Sum is reckoned as a Sum of the
    other input alone. (445 Sums of 30 December 2026: 5 of 26 with other values in the first form, 4 of 20 with another type in the second, 399 beside them all equal)
    1. input 1 open, the accumulator 'Same as first input', the output's type written (or taken from what the Sum feeds, of which there is no recording);
    2. either input open, the accumulator by the internal rule, the output 'Same as accumulator': with a minus at the open input Simulink's accumulator is signed"""
    import fxnum
    design = req.get("design")
    blocks = design.get("blocks") if isinstance(design, dict) else None

    def rule(b, k):   # (the long spelling and the short one, whatever its capitals)
        return re.sub(r"^inherit:\s*", "", str(b.get(k) or "Inherit: Inherit via internal rule").strip().lower())
    internal, first, whole = "inherit via internal rule", "same as first input", "same as accumulator"
    sums = {}
    for n, b in blocks.items() if isinstance(blocks, dict) else ():
        if isinstance(b, dict) and b.get("type") == "Sum":
            accum, out = rule(b, "AccumDataTypeStr"), rule(b, "OutDataTypeStr")
            if accum == first and out not in (internal, first, whole) or accum == internal and out == whole:
                sums[n] = accum == first
    into = {}
    for x in _lines(design) if sums else ():
        try:
            into.setdefault(x.get("dst"), set()).add(int(x.get("dport", 1)))
        except (TypeError, ValueError):   # (another refusal names such a port)
            return
    for n in sorted(sums):
        many = fxnum.port_count(blocks[n].get("Inputs", "++"), "+-|")
        if not isinstance(many, str) or not into.get(n):
            continue
        loose = [k for k in range(1, (int(many) if many.isdigit() else len(many.replace("|", ""))) + 1) if k not in into[n]]
        if loose and (loose[0] == 1 or not sums[n]):
            _refuse("UNSUPPORTED", "design.blocks.%s.AccumDataTypeStr" % n, "its input %d has no line, and the accumulator takes its type from it: connect it (a Constant 0 of a written "
                    "type), or write AccumDataTypeStr; the values can differ with the type" % loose[0])


def at_the_door(req):
    """What no rule may pass over in silence, asked before any of them reads the design: PortDimensions that is no plain width (a matrix of one row or column is no vector in Simulink:
    MC of 30 December 2026, it stops at 120 of 335 designs with [2 1] or [1 2]); port numbers that leave a gap, are 0 or stand twice; a StateSignalObject that names nothing"""
    design = req.get("design")
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict):
        return
    import fxnum
    for n, b in blocks.items():
        if not isinstance(b, dict):
            continue
        if "PortDimensions" in b:
            text = str(b["PortDimensions"]).strip()
            row = fxnum.canonical(text, "vector")   # (a text such as --2 or 2+2 is the number it gives)
            if isinstance(fxnum.dims(text), fxnum.NumError) or isinstance(row, fxnum.NumError) or len(row.strip("[]").split()) != 1:
                two = re.fullmatch(r"\[[\s,;]*([0-9]+)[\s,;]+([0-9]+)[\s,;]*\]", text)
                _refuse("UNSUPPORTED", "design.blocks.%s.PortDimensions" % n, "PortDimensions %s is %s: write the number of elements, as PortDimensions %d" % ((text[:60],) + (
                    ("a matrix of %s by %s, which Simulink tells from a vector, and is not answered" % two.groups(), int(two[1]) * int(two[2]) or 1) if two else ("no positive whole number", 2))))
        if b.get("type") in NO_OBJECT and re.fullmatch(r"(\[\s*\])?", str(b.get("StateSignalObject", "-")).strip()):
            _refuse("BAD_PARAM", "design.blocks.%s.StateSignalObject" % n, "StateSignalObject %s names no object: Simulink stops there; leave the setting out" % (
                str(b["StateSignalObject"]).strip() or "with an empty text"))
    if any(isinstance(b, dict) and "Port" in b and b.get("type") in ("Inport", "Outport") for b in blocks.values()):
        import fxgraph_lib
        for kind in ("Inport", "Outport"):
            fxgraph_lib.ordered_ports(blocks, kind)


def forms(req, tool, not_used):
    """The request as the engine reads it: without the fields that only the other command uses (their names go into not_used, sorted, for the reply), and
    with an input's type written by its name, int8 or fixdt(1,16,8), as s, wl and fl. One request serves fxgraph and fxexport"""
    if not isinstance(req, dict):
        return req
    beyond_a_double(req)   # (first of all: any reader may make a number exact)
    req = own_table_names(req)
    import fxreader
    import parameter_door
    if not parameter_door.trusted():
        req = fxreader.read(req, canonical=tool == "fxexport")   # (every setting and port number of the design, before any path is asked)
        if tool == "fxexport":
            req = one_name(req)
    too_short(req)
    one_name_twice(req)
    ports_in_a_level(req)
    inherits_a_type(req)
    inherits_a_width(req)
    type_of_an_open_input(req)
    at_the_door(req)
    from fxgraph_lib import GraphError
    if tool == "fxgraph":
        for k, say in (("name", "model name: a letter then letters, digits or _ (at most 50)"), ("out", "output directory required (a new directory inside the project, e.g. runs/export/<name>)")):
            if k in req and (not isinstance(req[k], str) or not req[k]):
                raise GraphError("BAD_PARAM" if k == "name" else "MISSING_FIELD", k, say)
    not_used += sorted(k for k in SKIPPED[tool] if k in req)
    if not_used:
        req = {k: v for k, v in req.items() if k not in not_used}
    import pid_names
    req = pid_names.request(req)   # (one name and one type field for the controller, before any rule looks at it)
    if not isinstance(req.get("inputs"), dict):
        return req
    new = {}
    for n, v in req["inputs"].items():
        t = v.get("type") if isinstance(v, dict) and "kind" not in v else None
        if not isinstance(t, str) or t in ("double", "single", "boolean"):
            new[n] = v
            continue
        m = re.fullmatch(r"(u?)int(8|16|32|64)", t)
        m = (int(not m[1]), int(m[2]), 0) if m else re.fullmatch(r"\s*fixdt\(\s*([01])\s*,\s*(\d{1,4})\s*,\s*(-?\d{1,4})\s*\)\s*", t, re.A)
        if not m:
            raise GraphError("BAD_INPUT", "inputs.%s.type" % n, "type %r of an input is not read here: write int8 to int64, uint8 to uint64, fixdt(s,w,f) with three "
                             'integers, boolean, double or single, or {"s": 1, "wl": 16, "fl": 8}' % t[:60])
        both = [k for k in ("s", "wl", "fl") if k in v]
        if both:
            raise GraphError("BAD_INPUT", "inputs.%s.%s" % (n, both[0]), "the type of this input is written twice, as %s and as s, wl, fl: write it once" % t)
        if "vals" in v or "hex" in v:
            k = "vals" if "vals" in v else "hex"
            raise GraphError("BAD_INPUT", "inputs.%s.%s" % (n, k), "%s are for double and single; an input of type %s takes its stored integers as ints" % (k, t))
        s, wl, fl = m if isinstance(m, tuple) else map(int, m.groups())
        new[n] = dict({"s": s, "wl": wl, "fl": fl}, **{k: x for k, x in v.items() if k != "type"})
    return dict(req, inputs=new)


def _goes_on(q, run):
    """whether a request with the types written gets past its loops: asked as a user would ask it; a refusal for another reason is the next step"""
    import meeting
    try:
        q.pop("stop_time", None)
        q, _ = model_settings(q)
        meeting.check(q, run(q))
    except Exception as e:
        return not str(getattr(e, "message", "inherited")).startswith(("inherited", "this loop"))
    return True


def _ports_in_the_way(q, run):
    """the Outports whose written type is another than the one that reaches them once the loop has its type: a port does not convert, so the
    refusal of the loop names them"""
    import meeting
    q, ports = dict(q), []
    q.pop("stop_time", None)
    for _ in range(8):
        try:
            r, _more = model_settings(dict(q))
            meeting.check(r, run(r))
            return ports
        except Exception as e:
            m = re.fullmatch(r"design\.blocks\.(.+?)(?:\[\d+\])?\.OutDataTypeStr", str(getattr(e, "where", "")))
            if not m or m[1] in ports or not str(getattr(e, "message", "")).startswith("the port declares") or m[1] not in q["design"]["blocks"]:
                return ports
            ports.append(m[1])
            b = dict(q["design"]["blocks"])
            b[m[1]] = {k: v for k, v in b[m[1]].items() if k != "OutDataTypeStr"}
            q["design"] = dict(q["design"], blocks=b)
    return ports


_told = {}


def loop_type(req, e, run):
    """_loop_type, worked out once: on the way of one refusal several rules ask for the same loop of the same request"""
    if getattr(e, "loop_at", None) is None:
        return e
    import json
    try:
        key = json.dumps([req.get(k) for k in ("design", "hw", "inputs")] + [e.code, e.where, e.loop_at, str(e.message)])
    except (TypeError, ValueError, AttributeError):
        return _loop_type(req, e, run)
    if key not in _told:
        if len(_told) > 16:
            _told.clear()
        _told[key] = _loop_type(req, e, run)
    new = _told[key]
    if new.message == e.message:   # (nothing better was found: the refusal itself, not the one of an earlier call)
        return e
    return new


def _loop_type(req, e, run):
    """The refusal e of a loop without a written type, with a type to write: the one this engine works out there. run: the engine's own answer to a
    request. It is asked for the first two samples only, and nothing of that answer goes out but the types. Where the loop's own blocks give one type
    and a block behind the loop another, both are told; where there is none, e stays as it is"""
    import parameter_door
    if getattr(e, "loop_at", None) is None or parameter_door.trusted():
        return e
    try:
        two = {n: {k: v[:2] if isinstance(v, list) else v for k, v in x.items()} for n, x in req["inputs"].items()}
        count = min((len(v) for x in two.values() for v in x.values() if isinstance(v, list)), default=2)
        try:
            with parameter_door.own_design():
                ways = [run(dict({k: req[k] for k in ("design", "hw") if k in req}, inputs=two, nsteps=count))["compiled_types"]]
        except type(e) as below:
            ways = getattr(below, "loop_types", None)
            if not ways:
                return e
        lines, told, starts, ways = req["design"].get("lines"), [], ways, []
        for types in starts:
            blocks, found, at, way = dict(req["design"]["blocks"]), [], e.loop_at, []
            while at is not None and len(found) < 8:   # (one for each circle that has none yet)
                t = types.get(at)
                if not isinstance(t, str) or not parameter_door._TYPE.fullmatch(t) or t in ("double", "single", "boolean"):
                    found = []
                    break
                found.append("%s at %s" % (t, at))
                way.append(parameter_door.at_block(at, "OutDataTypeStr", value=t))
                blocks[at], at = dict(blocks[at], OutDataTypeStr=t), None
                try:
                    parameter_door._check_loops(blocks, lines, "design")
                except type(e) as more:
                    at = getattr(more, "loop_at", None)
            ports = _ports_in_the_way(dict(req, design=dict(req["design"], blocks=blocks), inputs=two, nsteps=count), run) if found else []
            if ports:   # (text only: the ports whose own type the written one would meet)
                found = [" and ".join(found) + ", and leave OutDataTypeStr of %s out" % " and ".join("Outport " + n for n in ports)]
                way += [parameter_door.at_block(n, "OutDataTypeStr", leave_out=True) for n in ports]
                blocks.update({n: {k: v for k, v in blocks[n].items() if k != "OutDataTypeStr"} for n in ports})
            if found and " and ".join(found) not in told and _goes_on(dict(req, design=dict(req["design"], blocks=blocks), inputs=two, nsteps=count), run):
                told.append(" and ".join(found))
                ways.append(way)
        if not told:
            return e
        head = "this loop has no written type, and Simulink may take its type from any block around it: write OutDataTypeStr, "
        new = type(e)(e.code, e.where, head + ("for example %s (the type this engine works out there; Simulink's own choice may be another, a written "
                      "type is the same in both)" % told[0] if len(told) == 1 else "either %s, or %s (the first is what the loop's own blocks give, the second "
                      "what a block behind the loop asks for; which of them Simulink takes is not known, a written type is the same in both)" % tuple(told)))
        new.loop_at = e.loop_at
        return parameter_door.offer(new, *ways)
    except Exception:   # (whatever stops this run, the refusal is the answer)
        return e


def settings_warning(left):
    return [{"code": "MODEL_SETTINGS_IGNORED", "message": "the saved model sets %s; fxsim does not read %s, and Simulink may give other values, record "
             "other samples or stop" % (", ".join("%s = %s" % kv for kv in sorted(left.items())), "it" if len(left) == 1 else "them")}] if left else []


def tell(res, left):
    if left and isinstance(res, dict) and res.get("status") == "ok" and "members" not in res:
        res["warnings"] = list(res.get("warnings") or []) + settings_warning(left)
    return res


HANDED_ON = ("Mux", "Demux", "Selector", "SignalSpecification", "Reshape", "Concatenate", "BusCreator", "BusSelector", "From", "Goto")   # wires: every sample goes on as it is
CONVERTS = HANDED_ON + ("DataTypeConversion",)


def small_samples(req):
    """A sample of a double or single input that is not zero, on its way into a written fixed-point type of negative fraction length, under the smallest normal number of its type once
    it is scaled by 2^fraction: the refusal, given before any rule reads it, or None. What Simulink rounds there is not recorded. (What the blocks work out themselves is looked at where it is converted: fxfloat.falls.)"""
    inputs, design = req.get("inputs"), req.get("design")
    floats = {} if not isinstance(inputs, dict) or not isinstance(design, dict) else {
        k: v for k, v in inputs.items() if isinstance(v, dict) and v.get("type") in ("double", "single")}
    if not floats:
        return
    import entrance
    import fxcore
    blocks, onward = design["blocks"], {}
    for x in design["lines"]:
        onward.setdefault(x["src"], []).append(x["dst"])
    for k, v in floats.items():
        small = entrance.NORMAL[v["type"]][0]
        steps = req.get("nsteps")
        row = (entrance._samples(v) or [])[:steps if type(steps) is int and steps > 0 else None]   # (a sample that is not reached is not looked at)
        sample = min((x for x in row if x), key=abs, default=None)
        low = small * 2.0 ** 256 if sample is None else abs(sample)
        if not low < small * 2.0 ** 256:   # (no fraction length of a type goes below -256 here: those are refused)
            continue
        todo, seen = [k.split("[")[0]], set()
        while todo:
            n = todo.pop()
            for m in onward.get(n, ()):
                b = blocks.get(m) or {}
                if m in seen or b.get("type") not in CONVERTS:
                    continue
                seen.add(m)
                t = fxcore._named_type("".join(str(b.get("OutDataTypeStr", "")).split()))
                stored = "Stored Integer" in str(b.get("ConvertRealWorld", ""))   # (then the fraction length has no part in it)
                if isinstance(t, tuple) and len(t) >= 3 and t[2] < 0 and not stored and low * 2.0 ** t[2] < small:
                    return ("UNSUPPORTED", "inputs." + k, "a sample, %r, goes into %s at %s: it, scaled by 2^%d, lies below the smallest normal number of %s, and what Simulink "
                            "rounds there is not recorded: write 0, or a value of at least %r in size" % (sample, b["OutDataTypeStr"], m, t[2], v["type"], small * 2.0 ** -t[2]))
                if b["type"] in HANDED_ON:
                    todo.append(m)


def _looked_at(req):
    try:
        found = small_samples(req)
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        return   # (no request of the ordinary form: its reader says so)
    if found:
        _refuse(*found)


def own_table_names(req):
    """a table written by the name of its .slx block type, in one or two dimensions, is the block Lookup1D or Lookup2D: one name, one rule (tests/lut_vector_ties)"""
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict) or not any(isinstance(b, dict) and b.get("type") == "Lookup_n-D" for b in blocks.values()):
        return req
    new = {}
    for n, b in blocks.items():
        if isinstance(b, dict) and b.get("type") == "Lookup_n-D" and str(b.get("NumberOfTableDimensions", "")).strip() in ("1", "2"):
            b = dict(b, type="Lookup%sD" % str(b["NumberOfTableDimensions"]).strip())
            del b["NumberOfTableDimensions"]
            if str(b.get("InputSameDT", "off")).strip() == "off":
                b.pop("InputSameDT", None)
        new[n] = b
    return dict(req, design=dict(design, blocks=new))


def answer(req, handle, refusal_type, direct):
    """handle(req) for the command line; direct: not started by the fxsim library, which settles its StopTime itself by the engine's own
    refusal"""
    plain_digits(req)
    _looked_at(req)
    if not direct:
        return handle(req)
    q, tags = without_tags(req)
    if tags:
        _looked_at(q)
    whole = q
    q, dead = without_ended(q)
    q, ends = without_terminators(q)
    if dead:   # Simulink checks those blocks too: the design with an Outport for every Terminator runs first, and what it refuses is refused
        blocks_ = whole["design"]["blocks"]
        seen = dict(whole, design=dict(whole["design"], blocks={n: {"type": "Outport"} if b.get("type") == "Terminator" else b for n, b in blocks_.items()}))
        seen.pop("outputs", None)
        try:
            handle(seen)
        except refusal_type as e:
            again = without_stop_time(seen, e)
            if again is None:
                raise
            handle(again)
    try:
        res = handle(q)
    except refusal_type as e:
        q = without_stop_time(q, e)
        if q is None:
            raise
        res = handle(q)
    if isinstance(res, dict) and res.get("status") == "ok" and isinstance(q, dict):
        if ends:
            res["terminators"] = named(ends)
        if dead:
            res["left_out"] = {n: "ends in a Terminator, left out of the run; Simulink gives it " + s if s != "its signal ends there" else
                               "ends in a Terminator, left out of the run" for n, s in dead.items()}
        if tags:
            res["goto_from"] = {n: "a From is the signal of %s, behind its Goto" % s for n, s in tags.items()}
        once = logged_once(q.get("design"), res.get("compiled_types"))
        if once:
            res["simulink_logs_once"] = once
        res.update(rates_told(q, res))
    return res


def export(request, run, direct, refusal_type):
    """(files, summary) of an export: Terminators left out of the model, which the manifest and the reply say; stop_time as above"""
    import json
    _looked_at(request)
    if not direct:
        return run(request)
    if without_tags(request)[1]:
        _refuse("UNSUPPORTED", "design.blocks", "Goto and From blocks are not exported: draw the lines")
    request, ends = without_terminators(request)
    try:
        files, summary = run(request)
    except refusal_type as e:
        request = without_stop_time(request, e)
        if request is None:
            raise
        files, summary = run(request)
    if ends:
        note = "Terminators of the request, not in the exported model: the signals that ended in them are left unconnected there"
        manifest = json.loads(files["manifest.json"])
        manifest["terminators_left_out"] = {"blocks": ends, "note": note}
        files = dict(files, **{"manifest.json": (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode()})
        summary = dict(summary, terminators_left_out={"blocks": ends, "note": note})
    return files, summary
