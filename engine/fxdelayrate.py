"""Delay and Unit Delay between sample rates without a Rate Transition block, SingleTasking (native separate set
a recording).

Every block runs at its own period: a written SampleTime, else the greatest common divisor of its inputs' periods. A
block that does not run holds its last output, and whoever reads it reads that. A delay reads its input after every
block of the step has run; a delay of length 0 is a wire at its own period. An edge of a Rising reset is seen at the
delay's own runs. Simulink stops (SimulinkBlocks:Delay:RTModeInDelay) where a Delay block of length exactly 1 without
an enable or reset port directly feeds a block with a shorter period.

On ASIC / FPGA hardware Simulink ran the six recorded designs of that stop: refused there, not claimed as a stop.

Lowered before the engine sees the design: a hold (Rate Transition, Integrity and Deterministic off) on every line
between two periods, so that each block has one rate."""
import re
from fractions import Fraction
from math import gcd

KINDS = {"Inport": ("SampleTime",),
         "Outport": (),
         "Sum": ("Inputs", "OutDataTypeStr", "AccumDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "InputSameDT"),
         "Gain": ("Gain", "ParamDataTypeStr", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "SampleTime"),
         "UnitDelay": ("InitialCondition", "SampleTime"),
         "Delay": ("DelayLength", "InitialCondition", "SampleTime", "ShowEnablePort", "ExternalReset",
                   "DelayLengthSource", "InitialConditionSource")}
LENGTH = (0, 5)    # delay lengths of the native sets
RATIO = 6          # the slowest period over the fastest


def _text(b, k, default):
    return str(b.get(k, default)).strip()


def _length(b):
    return 1 if b["type"] == "UnitDelay" else int(_text(b, "DelayLength", "2"))


def _plan(spec, hw):
    """{block: period} of a design of this class, or None"""
    blocks, lines = spec.get("blocks"), spec.get("lines")
    if not isinstance(blocks, dict) or not isinstance(lines, list) or \
            str((hw or {}).get("SolverMode", "SingleTasking")).strip() != "SingleTasking" or \
            not all(isinstance(b, dict) and b.get("type") in KINDS for b in blocks.values()) or \
            not any(b["type"] in ("Delay", "UnitDelay") for b in blocks.values()):
        return None
    src = {n: {} for n in blocks}
    for ln in lines:
        if not isinstance(ln, dict) or ln.get("src") not in blocks or ln.get("dst") not in blocks or \
                str(ln.get("sport", 1)) != "1" or str(ln.get("dport", 1)) not in ("1", "2", "3"):
            return None
        src[ln["dst"]][int(ln.get("dport", 1))] = ln["src"]
    own = {}
    for n, b in blocks.items():
        if set(b) - {"type"} - set(KINDS[b["type"]]):
            return None
        t = _text(b, "SampleTime", "-1")
        if t != "-1":
            if not re.fullmatch(r"[1-9]\d{0,3}", t):
                return None
            own[n] = int(t)
        elif b["type"] == "Inport":
            return None
        ports = 0 if b["type"] == "Inport" else 1
        if b["type"] == "Sum":
            s = _text(b, "Inputs", "++").replace("|", "")
            if s not in ("++", "+-", "-+"):
                return None
            ports = 2
        if b["type"] == "Delay":
            if _text(b, "DelayLengthSource", "Dialog") != "Dialog" or \
                    _text(b, "InitialConditionSource", "Dialog") != "Dialog" or \
                    _text(b, "ShowEnablePort", "off") not in ("on", "off") or \
                    _text(b, "ExternalReset", "None") not in ("None", "Rising") or \
                    not re.fullmatch(r"\d{1,2}", _text(b, "DelayLength", "2")) or \
                    not LENGTH[0] <= int(_text(b, "DelayLength", "2")) <= LENGTH[1]:
                return None
            ports += (_text(b, "ShowEnablePort", "off") == "on") + (_text(b, "ExternalReset", "None") != "None")
            if ports > 1 and _length(b) == 0:
                return None
        if sorted(src[n]) != list(range(1, ports + 1)):
            return None
    per, busy = {}, set()

    def period(n):
        if n in busy:
            raise ValueError   # a feedback loop: not in the native sets
        if n not in per:
            busy.add(n)
            up = [period(s) for s in src[n].values()]
            per[n] = own[n] if n in own else gcd(*up)
            busy.discard(n)
        return per[n]
    try:
        for n in blocks:
            period(n)
    except (ValueError, RecursionError):
        return None
    base = min(per.values())
    if any(p % base or p > RATIO * base for p in per.values()):
        return None
    if len(set(per.values())) == 1 and not any(
            b["type"] == "Delay" and _length(b) == 0 for b in blocks.values()):
        return None
    return per


def rewrite(spec, hw):
    return lowered(spec, hw)[0]


def lowered(spec, hw):
    """(the design with its holds, {delay: its initial value where the length is 0, else None}); (spec, {}) for any other
    design. The delays are looked at again by check() once the types are known."""
    import fxgraph_lib as G
    from fxhdl import INTERNAL, _num
    per = _plan(spec, hw) if isinstance(spec, dict) and G.NEW_RULES[0] else None
    if per is None:
        return spec, {}
    seen = {}
    for n, b in spec["blocks"].items():
        if b["type"] in ("Delay", "UnitDelay"):
            ic = _num(b.get("InitialCondition", "0"), "design.blocks.%s.InitialCondition" % n)
            seen[n] = ic if _length(b) == 0 else None
    blocks = {n: dict(b) for n, b in spec["blocks"].items()}
    lines = []
    for ln in spec["lines"]:
        s, d = ln["src"], ln["dst"]
        b = blocks[s]
        if b["type"] == "Delay" and per[d] < per[s] and _length(b) == 1 and \
                _text(b, "ShowEnablePort", "off") == "off" and _text(b, "ExternalReset", "None") == "None":
            if G.fc._asic(hw or {}):
                raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + s, "%s, a Delay of length 1, drives %s at a "
                                   "shorter period on ASIC / FPGA hardware: not answered (on x86-64 Simulink stops there); "
                                   "put a Rate Transition block there, or use a Unit Delay" % (s, d))
            raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + s, "%s (sample time %s) drives %s (sample time "
                               "%s): the Delay performs a slow-to-fast rate transition, and Simulink stops "
                               "(SimulinkBlocks:Delay:RTModeInDelay); put a Rate Transition block there, or use a Unit "
                               "Delay" % (s, per[s], d, per[d]))
        if per[s] == per[d]:
            lines.append(ln)
            continue
        h = INTERNAL + d + "/hold%d" % int(ln.get("dport", 1))
        blocks[h] = {"type": "RateTransition", "Integrity": "off", "Deterministic": "off", "InitialCondition": "0",
                     "OutPortSampleTimeOpt": "Specify", "OutPortSampleTime": str(per[d])}
        lines += [{"src": s, "dst": h}, dict(ln, src=h)]
    for n, b in blocks.items():
        if n in per and b["type"] != "Inport":
            b.pop("SampleTime", None)   # its inputs run at its period now
            if b["type"] == "Delay" and _length(b) == 0:
                blocks[n] = {"type": "SignalSpecification"}
    return dict(spec, blocks=blocks, lines=lines), seen


def check(d, seen):
    """After the types are known: fixed-point data only, as recorded; the initial value of a delay of length 0, which has
    no part in the answer, must at least fit its signal."""
    import fxgraph_lib as G
    for n, ic in seen.items():
        t = d.otype.get(n)
        if t is None:   # a delay of length 0 is a wire: the type of the signal it carries
            t = d.otype.get((((getattr(d, "hdl_info", None) or {}).get("alias") or {}).get(n) or (None,))[0])
        where = "design.blocks." + n
        if not isinstance(t, tuple):
            raise G.GraphError("UNSUPPORTED", where, "a delay between sample rates is recorded with fixed-point data only")
        if ic is not None:
            lo, hi = (-(1 << (t[1] - 1)), (1 << (t[1] - 1)) - 1) if t[0] else (0, (1 << t[1]) - 1)
            if not lo <= ic * Fraction(2) ** t[2] <= hi:
                raise G.GraphError("UNSUPPORTED", where + ".InitialCondition", "the initial condition of a delay of length "
                                   "0 lies outside its signal's type %s: not recorded" % G._tstr(t))
