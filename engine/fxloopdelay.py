"""Forward Euler integrators that break a feedback loop themselves. Asked only after every other route has declined.

y[k] = x[k], x[k+1] = clamp(x[k] + step(u[k])) is a Unit Delay behind a Backward Euler integrator with the same step, the same
limits and the same initial condition. The design is answered in that form, in which the Unit Delay breaks the loop and
the integrator reads its input of the same step. With a reset the output is y[k] = trigger ? initial condition : x[k]: a Switch
behind the Unit Delay, its trigger made from the boolean reset signal and its value one step before; the Backward Euler
integrator has the same reset. Written output type and internal initial condition only. The rewritten design has no
export: the package would not hold the blocks of the request.

A method or a kind of reset is open only where loop_cells.csv names a recorded design that went through it (fxdtiwide.recorded)."""
import math
import re
from copy import deepcopy
from fractions import Fraction

import fxgraph_lib as G

TAG = "__next"
PARTS = (TAG, "__last", "__was", "__not", "__trigger", "__start")
RESETS = ("none", "rising", "falling", "either", "level", "sampled level")
METHOD = {"Integration: Forward Euler": "Integration: Backward Euler",
          "Accumulation: Forward Euler": "Accumulation: Backward Euler"}
_made = frozenset()   # the integrators of the rewritten design, while it is asked
FAULTS = (G.GraphError, KeyError, ValueError, TypeError, StopIteration, ArithmeticError, AttributeError, LookupError)
FIXED = {"InitialConditionSource": "internal",
         "ShowStatePort": "off", "ShowSaturationPort": "off", "IgnoreLimit": "off"}


def loops(lines):
    """The blocks from which a walk along the lines comes back."""
    users = {}
    for w in lines:
        users.setdefault(w["src"], set()).add(w["dst"])
    found = set()
    for n in users:
        seen, todo = set(), [n]
        while todo:
            for u in users.get(todo.pop(), ()):
                if u not in seen:
                    seen.add(u)
                    todo.append(u)
        if n in seen:
            found.add(n)
    return found


def settings(name, b):
    """The integrator with its options as the one reader of options spells them (GraphError: a value that Simulink has not, or that is not read here)."""
    return dict(G.resolve_enums(b["type"], {k: v for k, v in b.items() if k != "type"}, "design.blocks." + name), type=b["type"])


def by_reader(text):
    """A scalar setting as the one reader of numbers writes it. ValueError: it is none."""
    import fxnum
    found = fxnum.canonical(str(text), "scalar")
    if isinstance(found, fxnum.NumError):
        raise ValueError(str(found))
    return found


def alone(design, b):
    """An Accumulation method in a loop is recorded as the only integrator in it, with limits or with a reset but not both, and with InitialConditionSetting Auto (PO1_11 d015 to d024)."""
    ring = loops(design["lines"])
    return sum(x.get("type") == "DiscreteIntegrator" for k, x in design["blocks"].items() if k in ring) == 1 and \
        (str(b.get("LimitOutput", "off")).strip() == "off" or str(b.get("ExternalReset", "none")).strip() == "none") and \
        str(b.get("InitialConditionSetting", "Auto")).strip() == "Auto"


def accumulates(design, n, b):
    """True for an Accumulation method as recorded in loops, with any gainval: a written output type, and what `alone` says. In a design rewritten here
    `rewrite` has already asked for its recording."""
    import fxdtiwide
    if n in _made:
        return True
    limited = str(b.get("LimitOutput", "off")).strip() != "off"
    return alone(design, b) and (not limited or fxdtiwide.recorded("loop: Accumulation, limits")) and isinstance(G.fc._named_type(str(b.get("OutDataTypeStr", "")).strip()), tuple) and \
        n in loops(design["lines"]) and fxdtiwide.recorded("loop: " + str(b["IntegratorMethod"]).strip())


def advise(q, error):
    """Name a way out on a refused integrator with a written binary-point type. Changes the text only; where the way out cannot be worked out, the refusal
    stays as it is."""
    before = error.message, dict(getattr(error, "more", None) or {})
    try:
        _advise(q, error)
    except FAULTS:
        error.message = before[0]
        if before[1] or hasattr(error, "more"):
            error.more = before[1]


def _advise(q, error):
    if error.code == "UNSUPPORTED" and str(error.message).startswith("RelationalOperator: input 1 boolean, input 2 boolean"):
        op = str(q["design"]["blocks"].get(str(error.where)[14:], {}).get("Operator", ""))
        if op in ("==", "~=") and not getattr(error, "more", {}).get("next_step"):
            error.more = dict(getattr(error, "more", {}), next_step="compare the two booleans with a Logical Operator "
                              "XOR" + (" and a Logical Operator NOT behind it" if op == "==" else ""))
        return
    m = re.fullmatch(r"design\.blocks\.([^.]+)(\.OutDataTypeStr)?", str(error.where))
    if error.code != "UNSUPPORTED" or not m or getattr(error, "more", {}).get("next_step"):
        return
    try:
        blocks, lines = q["design"]["blocks"], q["design"]["lines"]
        name = m[1]
        b = settings(name, blocks[name])
        out = G.fc._named_type(str(b.get("OutDataTypeStr", "")).strip())
        if b["type"] != "DiscreteIntegrator" or not isinstance(out, tuple) or \
                str(b.get("InitialConditionSource", "internal")) != "internal" or b.get("InitialConditionSetting", "Auto") != "Auto" or \
                b.get("IntegratorMethod", "Integration: Forward Euler").partition(": ")[2] not in ("Forward Euler", "Backward Euler", "Trapezoidal"):
            return
        clocks = {str(x["SampleTime"]).strip() for x in blocks.values() if x["type"] == "Inport" and "SampleTime" in x}
        source = next(w["src"] for w in lines if w["dst"] == name and str(w.get("dport", 1)) == "1")
        x = q.get("inputs", {}).get(source)
        it = (x["s"], x["wl"], x["fl"]) if x and "wl" in x else \
            G.fc._named_type(str(blocks[source].get("OutDataTypeStr", "")).strip())
        if len(clocks) != 1 or not isinstance(it, tuple):
            return
        import fxclock
        from fxperiod_gain import coefficients
        prefix, _, method = str(b.get("IntegratorMethod", "Integration: Forward Euler")).partition(": ")
        period = Fraction(1) if prefix == "Accumulation" else Fraction(str(fxclock.number(clocks.pop())))
        gain = by_reader(b.get("gainval", "1"))
        step = float(gain) * float(period)
        half = method == "Trapezoidal"
        step = step / 2 if half else step
        factor = coefficients([math.ldexp(step, out[2] - it[2])], it, name)[0]
        wide = isinstance(factor, float)
        if wide:
            # The stored multiplier has W - 1 + floor(log2 of the scaled step) + 1 bits. Each fraction bit less takes one.
            over = it[1] - it[0] + math.frexp(factor)[1] - 32
            keep = out[2] - max(over, 1)
            if keep < 0:
                return
            smaller = "fixdt(%d,%d,%d)" % (out[0], out[1], keep)
        cyclic = name in loops(lines)
    except FAULTS:
        return
    except Exception as e:   # fxsteps.Outside: no coefficient, so nothing to offer
        if type(e).__name__ != "Outside":
            raise
        return
    held = b.get("ExternalReset", "none")
    constant = "gainval" if prefix == "Accumulation" else "gainval * T"
    asic = str((q.get("hw") or {}).get("ProdHWDeviceType", "")).startswith("ASIC")
    tie = _beside(q, name, b, it, gain, period)
    if not cyclic and not wide and not tie:
        return
    if tie:
        error.message = ("Discrete-Time Integrator %s with a written output type: %s = %r stands next to a "
                         "carry of its stored word, and no recorded design has such a constant there"
                         % ("inside a feedback loop" if cyclic else "on ASIC / FPGA" if asic else "beside other blocks", constant, step * (2 if half else 1)))
        error.more = dict(getattr(error, "more", {}), next_step="write gainval %r: another gain, %.2g %% away, and with it this design is answered" % (
            tie, abs(tie / float(gain) - 1) * 100))
        return
    if wide:
        text = ("%s = %.6g needs a stored multiplier of more than 32 bits between %s and %s"
                % (constant, step * (2 if half else 1), G._tstr(it), G._tstr(out)))
        way = "write OutDataTypeStr %s (fewer fraction bits)" % smaller
        if not cyclic:
            error.message = "Discrete-Time Integrator: " + text + "; that is not answered in this design"
            error.more = dict(getattr(error, "more", {}), next_step=way)
            return
        way += ", then "
    else:
        text, way = "", ""
        n, f = factor
        zeros = (n & -n).bit_length() - 1   # the same number in the shortest word
        n, f = n >> zeros, f - zeros
        word = max(16, n.bit_length())
        way += ("write the integrator as blocks: a Gain of %s (Gain %r, ParamDataTypeStr fixdt(0,%d,%d), OutDataTypeStr %s), "
                % (constant + " / 2" if half else constant, step, word, f + out[2] - it[2], G._tstr(out)))
    if wide:
        way += "write the integrator as blocks: a Gain of %s with OutDataTypeStr the state type, " % (constant + " / 2" if half else constant)
    state = "the state" if held != "none" else "a Unit Delay"
    way += {"Forward Euler": "a Sum of it and %s that feeds the Unit Delay; the output is %s" % (state, "the state" if held != "none" else "the Unit Delay"),
            "Backward Euler": "a Sum of it and %s that feeds the Unit Delay; the output is the Sum" % state,
            "Trapezoidal": "a first Sum of it and %s (the output), and a second Sum of the first Sum and the Gain "
                           "that feeds the Unit Delay" % state}[method]
    way += ", all in the state type with RndMeth and SaturateOnIntegerOverflow of the integrator. The Unit Delay takes the initial condition"
    if held != "none":
        way += "; the state is a Switch behind the Unit Delay: the initial condition in the step in which the reset (%s) triggers, else the Unit Delay" % held
    if str(b.get("LimitOutput", "off")) == "on":
        way += "; a Saturation with the two limits stands behind each Sum"
    error.message = "Discrete-Time Integrator inside a feedback loop with a written output type" + (
        ": " + text if text else "") + ": this combination of input type, step constant and method is not answered in a loop"
    error.more = dict(getattr(error, "more", {}), next_step=way)


_asking = False


def _beside(q, name, b, it, gain, period):
    """Where the step constant lies next to a carry: a gainval close by with which this whole request is answered, or None. It is asked, not assumed."""
    global _asking
    import fxdtiwide as W
    p = dict(b, IntegratorMethod=str(b.get("IntegratorMethod", "Integration: Forward Euler")), gainval=gain, _DtiT=str(period))
    if _asking or W.power_of_two(G.fc.dti_gain(p)) or not W.on_the_carry(p, it):
        return None
    _asking = True
    try:
        for near in W.near_gains(p, it):
            new = deepcopy(q)
            new["design"]["blocks"][name]["gainval"] = repr(near)
            if _is_answered(new):
                return near
    finally:
        _asking = False
    return None


def _is_answered(q):
    import fxregion_api as A
    import fxroutes
    try:
        found = A.established(deepcopy(q), None)
        if found[3] is None and found[4] is None:
            return found[2].get("status") == "ok"
        original = found[4] or found[3]
    except G.GraphError as e:
        original = e
    if not isinstance(original, G.GraphError):
        return False
    try:
        return fxroutes.resolve(q, original, A._inputs, A.MAX_WORK, A.float_options).get("status") == "ok"
    except G.GraphError:
        return False


def rewrite(q):
    """(the request with every such integrator split, their names), or None."""
    import fxdtiwide
    design = q["design"]
    blocks, lines = design["blocks"], design["lines"]
    if any(not isinstance(w, dict) or not isinstance(w.get("src"), str) or not isinstance(w.get("dst"), str) or
           set(w) - {"src", "dst", "sport", "dport"} for w in lines):
        return None
    cyclic = loops(lines)
    names, read = [], {}
    for n, b in blocks.items():
        if b["type"] != "DiscreteIntegrator" or n not in cyclic:
            continue
        b = read[n] = settings(n, b)
        out = G.fc._named_type(str(b.get("OutDataTypeStr", "")).strip())
        if b.get("IntegratorMethod", "Integration: Forward Euler") in METHOD and all(b.get(k, v) == v for k, v in FIXED.items()) and \
                (b.get("InitialConditionSetting", "Auto") == "Auto" or b["InitialConditionSetting"] == "Output" and
                 b.get("LimitOutput", "off") == "off" and b.get("ExternalReset", "none") in ("none", "rising", "sampled level") and
                 fxdtiwide.recorded("rewrite: InitialConditionSetting Output")) and b.get("ExternalReset", "none") in RESETS and isinstance(out, tuple) and len(out) == 3 and out[0] == 1:
            if str(b.get("IntegratorMethod", "")).startswith("Accumulation") and not alone(design, b):
                return None
            names.append(n)
    if not names or any(n + tag in blocks or "/" in n for n in names for tag in PARTS):
        return None
    if len(names) > 1 and not fxdtiwide.recorded("rewrite: %s integrators at once%s" % (
            "two" if len(names) == 2 else "more than two", "" if all(read[n].get("ExternalReset", "none") == "none" for n in names) else ", with a reset")):
        return None
    new = deepcopy(q)
    blocks, lines = new["design"]["blocks"], new["design"]["lines"]
    for n in names:
        b = read[n]
        method, mode = b.get("IntegratorMethod", "Integration: Forward Euler"), b.get("ExternalReset", "none")
        limited = ["rewrite: %s, limits" % method] if method.startswith("Accumulation") and b.get("LimitOutput", "off") == "on" else []
        if not fxdtiwide.recorded("rewrite: " + method, "rewrite: reset " + mode, *limited):
            return None
        # (Forward Euler puts out the initial condition in the step that loads it, and adds that step to the state, with either InitialConditionSetting)
        blocks[n + TAG] = dict(b, IntegratorMethod=METHOD[method], InitialConditionSetting="Auto")
        delay = {"type": "UnitDelay", "InitialCondition": by_reader(b.get("InitialCondition", "0")), "SampleTime": "-1"}
        signal = next((w for w in lines if w["dst"] == n and str(w.get("dport", 1)) == "2"), None)
        for w in lines:
            if w["dst"] == n:
                w["dst"] = n + TAG
        if mode == "none":
            blocks[n] = delay
            lines.append({"src": n + TAG, "sport": 1, "dst": n, "dport": 1})
        elif signal is None or not _output_with_reset(blocks, lines, n, b, mode, signal, delay):
            return None
    return new, names


def _output_with_reset(blocks, lines, n, b, mode, signal, delay):
    """Block n becomes the Switch that gives the initial condition at a trigger and the state otherwise."""
    import fxdtiwide
    out = str(b["OutDataTypeStr"])
    fraction = G.fc._named_type(out.strip())[2]
    start = fxdtiwide.stored(delay["InitialCondition"], Fraction(2) ** -fraction)
    if start is None:
        return False
    reset = (signal["src"], signal.get("sport", 1))
    last, was, no, trigger, ic = (n + tag for tag in PARTS[1:])

    def put(name, kind, *sources, **p):
        blocks[name] = dict(type=kind, **p)
        lines.extend({"src": s, "sport": k, "dst": name, "dport": i} for i, (s, k) in enumerate(sources, 1))
        return name, 1

    def logic(name, op, *sources):
        count = {} if op == "NOT" else {"Inputs": "2"}
        return put(name, "LogicalOperator", *sources, Operator=op, OutDataTypeStr="boolean", **count)
    hit = reset
    if mode != "sampled level":
        before = put(was, "UnitDelay", reset, InitialCondition="0", SampleTime="-1")
        if mode == "rising":
            hit = logic(trigger, "AND", reset, logic(no, "NOT", before))
        elif mode == "falling":
            hit = logic(trigger, "AND", before, logic(no, "NOT", reset))
        else:
            hit = logic(trigger, "XOR" if mode == "either" else "OR", reset, before)
    value = put(ic, "Constant", Value=repr(math.ldexp(start, -fraction)), OutDataTypeStr=out)
    state = put(last, "UnitDelay", (n + TAG, 1), **{k: v for k, v in delay.items() if k != "type"})
    put(n, "Switch", value, hit, state, Criteria="u2 ~= 0", OutDataTypeStr=out)
    return True


def answer(q, prior):
    want = q.get("outputs", "outports")
    if q.get("diagnostics", False) is not False or q.get("cost", False) is not False or \
            prior.code != "UNSUPPORTED" or q.get("engine", "auto") not in ("auto", "python") or \
            isinstance(want, list) and len(set(map(str, want))) != len(want):
        return None
    try:
        found = rewrite(q)
    except FAULTS:
        return None   # a setting that is not read here: the first refusal says it
    # Only where the integrator itself was refused: any other fault of the request keeps its own error.
    if found is None or not any(str(prior.where).startswith("design.blocks." + n) for n in found[1]):
        return None
    global _made
    from fxregion_api import established
    new, names = found
    before, _made = _made, frozenset(n + TAG for n in names)
    made = set(new["design"]["blocks"]) - set(q["design"]["blocks"])   # blocks that the request does not have, so nobody may ask for them
    if isinstance(want, list) and any(str(k).split("[")[0] in made for k in want):
        return None
    try:
        _, _, result, hit, refusal = established(new, None)
    except G.GraphError as e:
        where = str(e.where).split(".")
        if e.code == "UNSUPPORTED" and len(where) > 2 and where[2] in q["design"]["blocks"] and where[2] not in names:
            raise e from None   # the loop is answered; another block of the design is not
        return None
    except (ValueError, LookupError, TypeError, ArithmeticError):
        return None
    finally:
        _made = before
    if hit or refusal or result.get("status") != "ok":
        return None
    signals = [w["src"] for w in q["design"]["lines"] if w["dst"] in names and str(w.get("dport", 1)) == "2"]
    if any(str((result.get("compiled_types") or {}).get(s)) != "boolean" for s in signals):
        return None   # recorded with a boolean reset signal only
    for key in ("outputs", "compiled_types", "compiled_port_types", "assumed_defaults"):
        part = result.get(key)
        if isinstance(part, dict):
            if key == "assumed_defaults":   # (under an integrator's name stands now what the block in its place left out: told is what the integrator left out)
                part = dict({k: v for k, v in part.items() if k not in names}, **{n: part[n + TAG] for n in names if n + TAG in part})
            result[key] = {k: v for k, v in part.items() if k.split("[")[0] not in made}
    notes = result.get("parameter_quantization")
    if isinstance(notes, dict):   # what the integrator rounds is told under its own name, what the blocks made here round is the same value once more
        own = {"design.blocks." + n + TAG: "design.blocks." + n for n in names}
        told = {}
        for k, v in notes.items():
            block, _, field = k.rpartition(".")
            if block in own:
                told[own[block] + "." + field] = v
            elif block[len("design.blocks."):] not in made and block[len("design.blocks."):] not in names:
                told[k] = v
        result["parameter_quantization"] = told
    if isinstance(result.get("overflow"), list):   # the update of step k is the output of step k + 1
        result["overflow"] = [dict(e, block=e["block"][:-len(TAG)]) if str(e.get("block")) in {n + TAG for n in names} else e
                              for e in result["overflow"]]
    if isinstance(result.get("metrics"), dict) and "nblocks" in result["metrics"]:
        result["metrics"]["nblocks"] = len(q["design"]["blocks"])
    result["export"] = dict(possible=False, code="UNSUPPORTED", where="design.blocks." + names[0],
                            message="A loop broken by a Forward Euler integrator has simulation only")
    return result
