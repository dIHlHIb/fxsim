"""A setting written at its library value is the same design as the setting left out. The first reading of a request counts recordings of what is
WRITTEN, so it can refuse the one and answer the other; after such a refusal the request is asked once more with the library values taken out. And three
blocks for bits have a value in the library that this engine asks for: it is put in, and the reply names it (defaults_used).
library_defaults.json: the values Simulink's own library blocks hold (read from them, not from the built-in blocks, which differ)."""
import json
import os

# At the two ports silence has a meaning of its own here (the type of the samples, the next free number), and Simulink stops at some of these settings when
# they are written at all. Only what was recorded to change nothing (Windows, 60 models, one setting at a time) may be taken out.
PORTS = {
    "Inport": frozenset("""BusOutputAsStruct ExecSpecEvents IconDisplay Interpolate LatchByDelayingOutsideSignal LatchInputForFeedbackSignals
        LockScale OutMax OutMin OutputFunctionCall PortDimensions SampleTime SignalType Unit VarSizeSig""".split()),
    "Outport": frozenset("""BusOutputAsStruct EnsureOutportIsVirtual IconDisplay InitialOutput LockScale MustResolveToSignalObject OutDataTypeStr
        OutMax OutMin OutputFunctionCall OutputWhenDisabled OutputWhenUnConnected OutputWhenUnconnectedValue PortDimensions
        SampleTime SignalType StorageClass Unit VarSizeSig VectorParamsAs1DForOutWhenUnconnected""".split())}
# "ZeroCross" changes no value in a fixed-step run: 22 pairs of Simulink runs, on and off, across and at the thresholds, fixed point and double, each pair
# alike. At these blocks either spelling is the setting left out. (Step has one such pair only and keeps its first refusal)
ZERO_CROSS = frozenset("Abs CompareToConstant CompareToZero DeadZone MinMax RelationalOperator Saturation Signum Switch".split())
PUT_IN = {"BitRotate": ("mode", "N"), "BitSet": ("iBit",), "BitClear": ("iBit",)}
_table = None


def table():
    global _table
    if _table is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "library_defaults.json"), encoding="utf-8") as f:
            _table = json.load(f)
    return _table


def same(a, b):
    """the same text; 0 and 0.0 are the one pair of spellings taken as one (-0.0 is another value, "2.0" and "2 " keep their first refusal)"""
    a, b = str(a), str(b)
    return a == b and a.strip() != "" or {a, b} == {"0", "0.0"}   # (an empty text keeps its first refusal)


def put_in(kind):
    """the library values this module may put in for a block type"""
    return {k: table()[kind][k] for k in PUT_IN.get(kind, ())}


def without_zero_cross(q):
    """the request without ZeroCross on or off at the blocks of ZERO_CROSS, or None when there is none"""
    blocks = {n: {k: v for k, v in b.items() if not (k == "ZeroCross" and b["type"] in ZERO_CROSS and v in ("on", "off"))}
              for n, b in q["design"]["blocks"].items()}
    return dict(q, design=dict(q["design"], blocks=blocks)) if blocks != q["design"]["blocks"] else None


def without_ports(q):
    """the request with every Port turned into the order of the blocks and then left out: the first Inport written is port 1, and so on; None when no Port is
    written. (The samples of an Inport are given by its name, and the reply puts the outputs in the order that the request wrote, whatever stands here.)"""
    import fxgraph_lib as G
    blocks = q["design"]["blocks"]
    if not any("Port" in b for b in blocks.values() if b["type"] in PORTS):
        return None
    place = {}
    for kind in PORTS:
        order = iter(G.ordered_ports(blocks, kind))   # (a number that is none, or stands twice, is refused there)
        place.update({n: next(order) for n, b in blocks.items() if b["type"] == kind})
    return dict(q, design=dict(q["design"], blocks={place.get(n, n): {k: v for k, v in blocks[place.get(n, n)].items() if not (k == "Port" and n in place)}
                                                    for n in blocks}))


# settings that say nothing at the library's value, whatever else stands at the block
INERT = frozenset("SampleTime OutMin OutMax LockScale PortDimensions ZeroCross".split())


def inert(q):
    """the request without its inert settings, or None when it has none"""
    blocks = {n: {k: v for k, v in b.items() if not (k in INERT or b["type"] == "Outport" and k == "OutDataTypeStr") or b["type"] == "Inport" and k == "SampleTime"
                  or b["type"] in PORTS and k not in PORTS[b["type"]] or not same(v, table().get(b["type"], {}).get(k, "\0")) or isinstance(v, bool)}
              for n, b in q["design"]["blocks"].items()}
    return dict(q, design=dict(q["design"], blocks=blocks)) if blocks != q["design"]["blocks"] else None


def candidates(q):
    """the request without its inert settings, then without every setting at the library's value: a table reads some of those as a choice that was made"""
    first, whole = inert(q), candidate(q)
    return [x for x in (first, whole if whole != first else None) if x is not None]


def candidate(q):
    """the request with library values taken out and put in, or None when nothing changes"""
    blocks, changed = {}, False
    for n, b in q["design"]["blocks"].items():
        library, fill = dict(table().get(b["type"], {})), put_in(b["type"])
        if b["type"] in PORTS:
            library = {k: v for k, v in library.items() if k in PORTS[b["type"]]}
        row = {k: v for k, v in b.items() if k == "type" or k in fill or k not in library or isinstance(v, bool) or not same(v, library[k])}
        if b["type"] == "HDLCounter" and "CountFrom" in b and str(b["CountFrom"]).strip() != str(b.get("CountInit", library.get("CountInit", "0"))).strip():
            row["CountFrom"] = b["CountFrom"]   # (left out it follows CountInit: another design)
        if b["type"] in ZERO_CROSS and row.get("ZeroCross") in ("on", "off"):
            del row["ZeroCross"]
        row.update({k: v for k, v in fill.items() if k not in b})
        changed |= row != b
        blocks[n] = row
    return dict(q, design=dict(q["design"], blocks=blocks)) if changed else None
