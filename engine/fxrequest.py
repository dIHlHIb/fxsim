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
KEEPS = ("Gain", "DataTypeConversion", "ExtractBits", "BitSlice", "Sum", "Product", "Lookup1D", "Switch", "RelationalOperator", "Saturation")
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
    it (native, the recordings - h054)"""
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
    if (refusal.code, refusal.where) != ("BAD_PARAM", "stop_time") or "only for multirate" not in refusal.message or "nsteps" in req:
        return None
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
SAMPLED = ("Inport", "CounterLimited", "CounterFreeRunning", "HDLCounter")


def constant_outputs(design, types):
    """the Outports that hang on Constants alone: none of STATES and SAMPLED stands anywhere on their ways back; or one does, and yet no element that
    arrives depends on it"""
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict):
        return []
    fed = {}
    for x in _lines(design):
        fed.setdefault(x.get("dst"), []).append(x.get("src"))
    found = set()
    for n, b in blocks.items():
        if isinstance(b, dict) and b.get("type") == "Outport":
            seen, todo = set(), list(fed.get(n, ()))
            while todo:
                k = todo.pop()
                if k not in seen and isinstance(blocks.get(k), dict):
                    seen.add(k)
                    todo += fed.get(k, ())
            if not any(blocks[k].get("type") in STATES + SAMPLED for k in seen):
                found.add(n)
    try:
        found |= set(logged_once(design, types))
    except Exception as e:   # (an element that is not followed: the reply of fxgraph refuses it by its own words)
        if getattr(e, "code", None) is None:
            raise
    return sorted(found)


def written_times(design, types):
    """refuses a sample time written on the way of an output that hangs, or has an element that hangs, on Constants alone: whether Simulink logs such an
    output once or at every step turns on it"""
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict) or not any(isinstance(b, dict) and "SampleTime" in b for b in blocks.values()):
        return
    still = logged_once(design, types, True)
    for n in sorted(still):
        b = blocks[n]
        text = str(b.get("SampleTime", ""))
        if "SampleTime" in b and not (b["type"] == "Constant" and text.strip().lower() == "inf"):
            _refuse("UNSUPPORTED", "design.blocks.%s.SampleTime" % n, "SampleTime %r on the way of an output that only Constants drive: Simulink logs such an output "
                    "once or at every step by it, which is not decided here: leave SampleTime out" % text[:40])


def logged_once(design, types=None, ways=False):
    """{Outport: sentence} for the outputs of which no element depends on an Inport or on a block with a state or a sample time: Simulink logs them once.
    Followed element by element through the blocks that are wiring; every other block runs whole as soon as one of its inputs does.
    types: the compiled types of the answer, which tell how many elements a signal has. ways: sample times that are written are passed over, and the
    blocks are given, the Outport among them, that lead to an output of which some element is such"""
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict):
        return {}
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
    out = {}
    for n, b in sorted(blocks.items()):
        if isinstance(b, dict) and b.get("type") == "Outport" and "1" in into.get(n, {}):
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


def settings_warning(left):
    return [{"code": "MODEL_SETTINGS_IGNORED", "message": "the saved model sets %s; fxsim does not read %s, and Simulink may give other values, record "
             "other samples or stop" % (", ".join("%s = %s" % kv for kv in sorted(left.items())), "it" if len(left) == 1 else "them")}] if left else []


def tell(res, left):
    if left and isinstance(res, dict) and res.get("status") == "ok" and "members" not in res:
        res["warnings"] = list(res.get("warnings") or []) + settings_warning(left)
    return res


def answer(req, handle, refusal_type, direct):
    """handle(req) for the command line; direct: not started by the fxsim library, which settles its StopTime itself by the engine's own
    refusal"""
    plain_digits(req)
    if not direct:
        return handle(req)
    q, tags = without_tags(req)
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
