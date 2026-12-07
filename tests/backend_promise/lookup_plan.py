"""Static eligibility of the two C-core double-lookup programs. No evaluation of a trace."""
import math

import fxfloatsim as F
import fxgraph_lib as G
from fxlookup_double_c import defaults_only, domain


def has_plan(q, design, inputs):
    if set(design) != {"blocks", "lines"} or len(inputs) != 1 or q.get("outputs", "outports") != "outports":
        return False
    if set(q) - {"design", "inputs", "hw", "nsteps", "stop_time", "engine", "outputs"}:
        return False
    hw = q.get("hw") or {}
    target = hw.get("ProdHWDeviceType", "Intel->x86-64 (Windows64)")
    if set(hw) - {"ProdHWDeviceType"} or target not in ("Intel->x86-64 (Windows64)", "ASIC/FPGA", "ASIC/FPGA->ASIC/FPGA"):
        return False
    asic = target.startswith("ASIC")
    blocks = design["blocks"]
    names = {}
    for name, b in blocks.items():
        names.setdefault(b["type"], []).append(name)
    pre = "Prelookup" in names
    op = "InterpolationUsingPrelookup" if pre else "Lookup1D"
    cast = not pre and "DataTypeConversion" in names
    kinds = {"Inport", "Outport", op} | ({"Prelookup"} if pre else set()) | ({"DataTypeConversion"} if cast else set())
    if set(names) != kinds or any(len(v) != 1 for k, v in names.items() if k != "Outport"):
        return False
    src, lut = names["Inport"][0], names[op][0]
    xt = inputs[src][0]
    if not isinstance(xt, tuple) or not defaults_only(blocks[src], set()):
        return False
    outputs = names["Outport"]
    if len(outputs) != (3 if pre else 1) or not all(defaults_only(blocks[n], set()) for n in outputs):
        return False
    b = blocks[lut]
    field = "BreakpointsData" if pre else "BreakpointsForDimension1"
    allowed = {"Table", "TableDataTypeStr", "InterpMethod", "ExtrapMethod", "OutDataTypeStr",
               "NumberOfTableDimensions" if pre else field}
    if b.get("OutDataTypeStr") != F.BACKPROP or not defaults_only(b, allowed):
        return False
    pre_name = names["Prelookup"][0] if pre else None
    c = names["DataTypeConversion"][0] if cast else None
    if c and not defaults_only(blocks[c], {"OutDataTypeStr"}):
        return False
    bp = blocks[pre_name or lut]
    if pre and (b.get("NumberOfTableDimensions") != "1" or bp.get("ExtrapMethod") != "Clip"
                or not defaults_only(bp, {field, "ExtrapMethod"})):
        return False
    inside = {(src, 1, pre_name or lut, 1)}
    if pre:
        inside.update({(pre_name, 1, lut, 1), (pre_name, 2, lut, 2)})
    if c:
        inside.add((lut, 1, c, 1))
    ports = {(c or lut, 1)} | ({(pre_name, 1), (pre_name, 2)} if pre else set())
    edges = [(l["src"], int(l.get("sport", 1)), l["dst"], int(l.get("dport", 1))) for l in design["lines"]]
    terminal = [e for e in edges if e[2] in outputs and e[3] == 1]
    if (set(edges) != inside | set(terminal) or len(edges) != len(inside) + len(ports)
            or {e[:2] for e in terminal} != ports or {e[2] for e in terminal} != set(outputs)):
        return False
    where = "design.blocks." + lut
    values = F._lookup_nums(b["Table"], where)
    tt = b.get("TableDataTypeStr", "Inherit: Same as output")
    signature = ("asic" if asic else "host", xt, tt, b.get("InterpMethod", "Linear point-slope"),
                 b.get("ExtrapMethod", "Linear"), len(values), blocks[c].get("OutDataTypeStr", "") if c else "")
    if signature not in domain()["prelookup" if pre else "lookup"]:
        return False
    if tt == "Inherit: Same as output" and not all(0.0877 <= abs(v) <= 3.011977 for v in values):
        return False
    raw = F._lookup_nums(bp[field], where)
    lo = -(xt[0] << (xt[1] - 1))
    hi = (1 << (xt[1] - xt[0])) - 1
    if not all(math.ldexp(lo, -xt[2]) <= x <= math.ldexp(hi, -xt[2]) for x in raw):
        return False
    if pre:
        points, _ = G.fc._prelookup_setup(dict(F.lib_defaults("Prelookup"), **bp), xt, asic)
        words = [int(x * (1 << xt[2])) for x in points]
    else:
        words = [F._q_param(x, xt, where) for x in raw]
    return len(words) == len(values) and all(a < b for a, b in zip(words, words[1:]))
