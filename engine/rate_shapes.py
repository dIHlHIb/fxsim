"""Designs of more than one rate are answered only in the shapes in which native was recorded equal; everything else is refused by name.

- own: a block writes a SampleTime that is not the rate of each of its inputs;
- meet: signals of different rates meet in one block that inherits its rate;
- a conditional subsystem (enabled, triggered, resettable, an action, or with a State Control block), with everything inside it at any depth and every
  signal that enters it or controls it, runs at one rate;
- a block with a state and a control input, a MATLAB Function and a block of the HDL library take all their inputs at one rate.

The rate changers (Upsample, Downsample, Rate Transition, the multirate filters) have their own checks in fxmultirate.py. The recordings behind each
shape stand in docs/en/GRAPH.md."""
from fractions import Fraction

SEEN = None   # a list: nothing is refused, the shapes are appended (the program that writes the list below)
SCOPES = ("EnablePort", "TriggerPort", "ResetPort", "ActionPort", "StateControl")
# shape: how many designs of which recording equal native at every sample and time, with inputs that change between the hits; under 5: not on the list
RECORDED = {
    ('meet', 'Sum', 'slower', 'inner'): '53 hunt2_delay_rate',
    ('meet', 'Sum', 'slower', 'root'): '6 clock_receipts_v011',
    ('own', 'Delay', 'faster', 'root'): '24 hunt2_delay_rate',
    ('own', 'Delay', 'slower', 'root'): '8 hunt2_delay_rate',
    ('own', 'Gain', 'faster', 'inner'): '10 hunt2_delay_rate',
    ('own', 'Gain', 'slower', 'inner'): '6 hunt2_delay_rate',
    ('own', 'UnitDelay', 'slower', 'root'): '39 RATE_OWN_1, 1 multirate_receipts_native',
    ('own', 'ZeroOrderHold', 'slower', 'root'): '47 RATE_OWN_1',
}


def relation(own, fed):
    r = Fraction(own) / Fraction(fed)
    return ("slower" if r > 1 else "faster") + ("" if r.denominator == 1 or r.numerator == 1 else ", not a whole ratio")


def refuse(where, message):
    import fxgraph_lib as G
    raise G.GraphError("UNSUPPORTED_RATE", where, message)


def judge(shape, where, message):
    if SEEN is not None:
        SEEN.append(shape)
    elif shape not in RECORDED:
        refuse(where, message)


def floating(kind, own, fed, where):
    """a block on the floating-point path at its own period behind an input at another"""
    judge(("floating", kind, relation(own, fed)), where + ".SampleTime", "a %s in double or single at period %s behind an input at period %s is outside "
          "the recorded shapes: bring the input to one rate first" % (kind, own, fed))


def check(design, d, per):
    """design: as the request holds it; per: {block of the lowered design d: period, None for a constant}"""
    import fxgraph_lib as G
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict):
        return
    lines = [x for x in design.get("lines") or [] if isinstance(x, dict) and x.get("src") in blocks and x.get("dst") in blocks]
    offsets = getattr(d, "mr_offsets", None) or {}

    def rate(n):
        """(period, offset) of the signal of a block; None for a constant, "?" where the lowering left no block of the name"""
        for k in (n, n + "[1]"):
            if k in per:
                return None if per[k] is None else (per[k], offsets.get(k, 0))
        return "?"

    def written(b, n):
        text = str(b.get("SampleTime", "-1")).strip()
        if text in ("-1", "", "inf", "Inf", "[inf 0]", "[Inf 0]"):
            return None
        parts = text.strip("[]").replace(",", " ").split()
        p = G.period_value(parts[0], "design.blocks.%s.SampleTime" % n) if parts else None
        return None if p is None or p <= 0 else (p, G.period_value(parts[1], n) if len(parts) == 2 else 0)
    fed = {}
    for x in lines:
        fed.setdefault(x["dst"], []).append(x["src"])
    # ---- conditional subsystems: one rate
    for n, b in blocks.items():
        if not isinstance(b, dict) or b.get("type") not in SCOPES or "/" not in n:
            continue
        inside = n.rsplit("/", 1)[0] + "/"
        found = {}
        for m, c in blocks.items():
            if m.startswith(inside) and isinstance(c, dict) and c.get("type") not in SCOPES:
                for r in (rate(m), written(c, m)):
                    if r not in (None, "?"):
                        found.setdefault(r, m)
        for x in lines:
            if x["dst"].startswith(inside):
                r = rate(x["src"])
                if r not in (None, "?"):
                    found.setdefault(r, x["src"])
        if len(found) > 1:
            if SEEN is not None:
                SEEN.append(("conditional", b["type"]))
                continue
            (p, a), (q, c) = list(found.items())[:2]
            refuse("design.blocks." + n, "the subsystem %s runs at more than one rate (%s at %s, %s at %s): a conditional subsystem is answered with "
                   "its control, its inputs and all its blocks at one rate" % (inside[:-1], a, p[0], c, q[0]))
    # ---- a written sample time, and rates that meet
    for n, b in blocks.items():
        if not isinstance(b, dict) or b.get("type") in SCOPES or b.get("type") in G.MR_BLOCKS or b.get("type") == "Inport":
            continue
        kind, ins = b.get("type"), [(s, rate(s)) for s in fed.get(n, [])]
        ins = [(s, r) for s, r in ins if r is not None]
        if not ins:
            continue
        root = "root" if all(blocks[s].get("type") == "Inport" for s, _ in ins) else "inner"
        own = written(b, n)
        if own is not None:
            for s, r in ins:
                if r == "?":
                    judge(("own", kind, "unknown", root), "design.blocks.%s.SampleTime" % n, "%s writes its SampleTime, and the rate of its input %s "
                          "is not known here" % (kind, s))
                elif r != own:
                    shape = ("own", kind, relation(own[0], r[0]) if own[0] != r[0] else "shifted", root)
                    judge(shape, "design.blocks.%s.SampleTime" % n, "a %s at period %s behind %s at period %s is outside the recorded shapes: leave "
                          "SampleTime -1 and change the rate with a Rate Transition block" % (kind, own[0], s, r[0]))
            continue
        known = [(s, r) for s, r in ins if r != "?"]
        if len(ins) > 1 and len({r for _, r in known}) > 1:
            (s, p), (t, q) = known[0], next((s_, r_) for s_, r_ in known if r_ != known[0][1])
            shape = ("meet", kind, relation(max(p[0], q[0]), min(p[0], q[0])) if p[0] != q[0] else "shifted", root)
            judge(shape, "design.blocks." + n, "a %s with inputs at different rates (%s at %s, %s at %s) is outside the recorded shapes: bring them to "
                  "one rate with Rate Transition blocks" % (kind, s, p[0], t, q[0]))
        elif len(ins) > 1 and len(known) < len(ins) and known:
            judge(("meet", kind, "unknown", root), "design.blocks." + n, "the rates of the inputs of this %s are not all known here" % kind)
