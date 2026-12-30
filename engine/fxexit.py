"""The exit: fixed-point signals that end in conversions to double or single. After the entrance's pattern, before the index-only clock.

Every such conversion feeds Outports only. The design without them is asked through the public
chain, then each stored word is converted here: the exact value word * 2^-fraction, rounded once
to nearest, ties to even. Native words agree for every written width up to 63 bits
(docs/en/GRAPH.md, "Conversions that end in floating point"). A 64-bit word into a vector of
singles is different in Simulink on one of two hosts and is left out here.
"""
from fxcopy import request as deepcopy
from fractions import Fraction
import re
import struct

import fxgraph_lib as G
from fxindexed import KEYS, Outside, chain, spelling, need, period

FLOATS = {"double": (">d", 53), "single": (">f", 24)}
IDLE = {"ConvertRealWorld": "Real World Value (RWV)", "OutMin": "[]", "OutMax": "[]", "LockScale": "off", "SampleTime": "-1"}
ROUNDINGS = ("Ceiling", "Convergent", "Floor", "Nearest", "Round", "Simplest", "Zero")
WIDTHS = {8, 12, 16, 24, 32}
FRACTIONS = {-2, 0, 1, 3, 4, 5, 6, 7, 8, 10, 12, 14, 15, 16, 30}


def floating(value, kind):
    """The nearest double or single of an exact value, as hex. One rounding, also on the way to single."""
    text, bits = FLOATS[kind]
    if value:
        e = abs(value).numerator.bit_length() - value.denominator.bit_length()
        unit = Fraction(2) ** (e - (abs(value) < Fraction(2) ** e) - bits + 1)
        value = round(value / unit) * unit
    return struct.pack(text, float(value)).hex()


def leaves(design):
    """The terminal conversions, each with its source, and the design in which their readers read the source."""
    blocks, lines = design["blocks"], design["lines"]
    need(all(isinstance(x, dict) and set(x) <= {"src", "dst", "sport", "dport"} for x in lines))
    exits = {n for n, b in blocks.items() if b["type"] == "DataTypeConversion" and b.get("OutDataTypeStr") in FLOATS}
    need(exits)
    source = {}
    for n in exits:
        b = blocks[n]
        need(all(k in ("type", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow") or IDLE.get(k) == v for k, v in b.items()))
        need(b.get("RndMeth", "Floor") in ROUNDINGS and b.get("SaturateOnIntegerOverflow", "off") in ("on", "off"))
        fed = [x for x in lines if x["dst"] == n]
        need(len(fed) == 1 and fed[0].get("dport", 1) == 1 and fed[0]["src"] not in exits)
        source[n] = fed[0]
        readers = [x["dst"] for x in lines if x["src"] == n]
        need(readers and all(blocks[r]["type"] == "Outport" and blocks[r].get("OutDataTypeStr", "Inherit: auto") == "Inherit: auto" for r in readers))
        need(all(x.get("sport", 1) == 1 for x in lines if x["src"] == n))
    rest, ends = [], {}
    for x in lines:
        if x["dst"] in exits:
            continue
        if x["src"] in exits:
            ends[x["dst"]] = x["src"]
            old = source[x["src"]]
            x = dict(x, src=old["src"], **({"sport": old["sport"]} if "sport" in old else {}))
        rest.append(x)
    return dict(design, blocks={n: b for n, b in blocks.items() if n not in exits}, lines=rest), ends, source


def base(key):
    return re.sub(r"\[\d+\]$", "", key)


def solve(q, read, limit):
    need(isinstance(q, dict) and q.keys() <= KEYS and q.get("engine", "auto") in ("auto", "python") and "detail" not in q)
    need(q.get("outputs", "outports") == "outports")
    d = q["design"]
    need(isinstance(d, dict) and d.keys() == {"blocks", "lines"} and isinstance(d["blocks"], dict) and isinstance(d["lines"], list))
    need(all(isinstance(b, dict) and isinstance(b.get("type"), str) and all(isinstance(v, str) for v in b.values()) for b in d["blocks"].values()))
    hw = q.get("hw", {})
    need(isinstance(hw, dict))
    t, _ = period(d["blocks"], hw)
    rest, ends, source = leaves(d)
    result = chain(dict(q, design=rest), read, limit, stop=route)
    compiled = result["compiled_types"]
    widths = {}
    for key, row in result["outputs"].items():
        if base(key) not in ends:
            continue
        node = ends[base(key)]
        kind = d["blocks"][node]["OutDataTypeStr"]
        if row["type"] == "boolean":
            step = Fraction(1)
        else:
            need(row.get("wl") in WIDTHS and row.get("fl") in FRACTIONS and "slope" not in row and "bias" not in row)
            step = Fraction(2) ** -row["fl"]
        words = [floating(int(v) * step, kind) for v in row.get("ints", row.get("bool"))]
        text = FLOATS[kind][0]
        result["outputs"][key] = dict({"type": kind, "hex": words, "vals": [struct.unpack(text, bytes.fromhex(h))[0] for h in words]},
                                      **({"t": row["t"]} if "t" in row else {}))
        lane = key[len(base(key)):]
        compiled[node + lane] = compiled[key] = kind
        widths.setdefault(node, []).append(lane)
    need(set(widths) == set(source) and all(k in result["outputs"] or base(k) not in ends for k in compiled))
    result["export"] = dict(possible=False, code="UNSUPPORTED", where="design",
                            message="A conversion that ends in floating point has simulation only")
    return result


def route(q, read, limit, writer=None):
    if writer is not None or read is None:
        return None
    try:
        spelling(q)
        return solve(deepcopy(q), read, limit)
    except (Outside, G.GraphError, ArithmeticError, ValueError, TypeError, AttributeError, LookupError):
        return None   # the established diagnosis stands
