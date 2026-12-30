"""Which block feeds which: for every line of a design (the type of its source with the output port, the type of its target, the part the input port
plays), and the same past blocks that are wiring only. engine/pairs.json, written by a program from recordings, holds the ones that stood in a design
Simulink ran and this engine equalled; missing() names the first that is not there. What the walk does not know counts as not there."""
import functools
import json
import os

WIRE = {"Mux", "Demux", "Selector", "SignalSpecification", "Goto", "From", "BusCreator", "BusSelector"}
LONGEST, MOST = 60, 2000   # wiring blocks in a row, and ways into one, that are followed
ALIKE = ("BusCreator", "Mux", "LogicalOperator", "BitwiseOperator", "MinMax", "Concatenate", "BitConcat", "DataTypeDuplicate", "ManualSwitch", "RelationalOperator",
         "Lookup2D", "DirectLookupND")   # their inputs beyond the first are one


class Unknown(Exception):
    pass


def role(b, j):
    t = b["type"]
    if t == "Switch":
        if j not in (1, 2, 3):
            raise Unknown
        return {1: "data1", 2: "control", 3: "data3"}[j]
    if t == "MultiportSwitch":
        return "control" if j == 1 else "data"
    if t == "Sum":
        s = str(b.get("Inputs", "++")).replace("|", "")
        if s.isdigit():
            return "+"
        return s[j - 1] if j <= len(s) else "?"
    if t == "Product":
        s = str(b.get("Inputs", "2"))
        if s.strip().isdigit():
            return "x1" if s.strip() == "1" else "*"
        return s[j - 1] if j <= len(s) else "?"
    return str(min(j, 2)) if t in ALIKE else str(j)


def source(b, s):
    t = b["type"]
    return t if s == 1 or t == "Demux" else t + ":%d" % s


def _port(x):
    x = str(x).strip()
    if x.endswith(".0"):
        x = x[:-2]
    if not x.isascii() or not x.isdigit() or int(x) < 1:
        raise Unknown
    return int(x)


def lines(design):
    return [(x["src"], _port(x.get("sport", 1)), x["dst"], _port(x.get("dport", 1))) for x in design.get("lines") or ()]


def walk(design):
    """([(source, target, role, name of the target)], [(source, way, target, role, name of the target)])"""
    import meeting
    blocks, rows = {n: dict(b, type=meeting.SAME_BLOCK.get(b["type"], b["type"])) for n, b in design["blocks"].items()}, lines(design)
    direct = [(source(blocks[a], s), blocks[d]["type"], role(blocks[d], j), d) for a, s, d, j in rows]
    into = {}
    for a, s, d, j in rows:
        into.setdefault(d, []).append((a, s))
    tag = {}
    for n, b in blocks.items():
        if b["type"] == "Goto":
            tag.setdefault(b.get("GotoTag", "A"), []).append(n)
    known, open_ = {}, set()

    def back(n):
        """every source behind the wiring block n, each with the wiring on the way; Unknown where that cannot be told in full: a ring of wiring alone, a
        chain of more than LONGEST, more than MOST ways, a From without its one Goto"""
        if n in known:
            return known[n]
        if n in open_ or len(open_) >= LONGEST:
            raise Unknown
        open_.add(n)
        t = blocks[n]["type"]
        if t == "From":
            g = tag.get(blocks[n].get("GotoTag", "A"), ())
            if len(g) != 1:
                raise Unknown
            out = {(a, ("Goto/From",) + w) for a, w in back(g[0])}
        else:
            out = set()
            for a, s in into.get(n, ()):
                if blocks[a]["type"] in WIRE:
                    out |= {(x, ((t,) if t != "Goto" else ()) + w) for x, w in back(a)}
                else:
                    out.add((source(blocks[a], s), (t,) if t != "Goto" else ()))
        if not out or len(out) > MOST or any(len(w) > LONGEST for _, w in out):
            raise Unknown
        open_.discard(n)
        known[n] = out
        return out
    through = [(x, ">".join(w[::-1]), blocks[d]["type"], role(blocks[d], j), d) for a, s, d, j in rows if blocks[a]["type"] in WIRE and blocks[d]["type"] not in WIRE
               for x, w in back(a)]
    return direct, through


@functools.lru_cache(maxsize=1)
def table():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pairs.json"), encoding="utf-8") as f:
        t = json.load(f)
    return frozenset(map(tuple, t["pairs"])), frozenset(map(tuple, t["through"])), frozenset(t.get("kinds") or ())


def _port_words(target, part):
    return "port %s" % part if part.isdigit() else "the port '%s'" % part


def joined(a, way, b, part, pairs, kinds):
    """whether an unseen way through wiring may pass: its wiring is of a kind that was compared on ways like it, its two ends, as if joined directly, are
    a pair, and a bus on it goes straight into its selector.
    (Each of its single lines is asked for itself, as every line of the design is)"""
    w = way.split(">")
    return way in kinds and (a, b, part) in pairs and all((k != "BusCreator" or w[i + 1:i + 2] == ["BusSelector"]) and (k != "BusSelector" or i and w[i - 1] == "BusCreator")
                                         for i, k in enumerate(w))


def missing(design):
    """(the target block, the words) of the first pair or way that no recording holds, or None"""
    try:
        direct, through = walk(design)
    except (Unknown, KeyError, TypeError, ValueError, AttributeError, IndexError):
        return None, "this release has not compared a line of this kind with Simulink"
    pairs, ways, kinds = table()
    for a, b, part, n in sorted(direct, key=lambda x: x[3]):
        if (a, b, part) not in pairs:
            between = a != "DataTypeConversion" and (a, "DataTypeConversion", "1") in pairs and ("DataTypeConversion", b, part) in pairs
            return n, "this release has not compared a %s feeding %s of a %s with Simulink%s" % (a, _port_words(b, part), b, "" if not between else
                                                                                                 ": a Data Type Conversion that writes the signal's own type may "
                                                                                                 "stand between them")
    for a, way, b, part, n in sorted(through, key=lambda x: x[4]):
        if (a, way, b, part) not in ways and not joined(a, way, b, part, pairs, kinds):
            return n, "this release has not compared a %s feeding %s of a %s through %s with Simulink" % (a, _port_words(b, part), b, way.replace(">", ", "))
    return None
