"""Request-level admission for the public held-clock, fixed accumulator and clock spelling recordings."""
import json
import math
import re
from collections import defaultdict
from fractions import Fraction
from functools import lru_cache
import os

import fxgraph_lib as G
import fxiir
import fxnum
import fxmultirate as MR
import fxfloat as dispatch

HOST = "Intel->x86-64 (Windows64)"


def _recorded(filename):
    with open(os.path.join(os.path.dirname(os.path.realpath(__file__)), filename), "rb") as stream:
        return json.loads(stream.read())


def _unsupported(where, why):
    raise G.GraphError("UNSUPPORTED", where, why)


def _lines(design):
    """Validate endpoints and port tokens before duplicate detection or graph lowering."""
    blocks = design["blocks"]
    for name, block in blocks.items():
        if not isinstance(block, dict) or not isinstance(block.get("type"), str):
            raise G.GraphError("MISSING_FIELD", "design.blocks.%s.type" % name, "block type is required")
    if not isinstance(design.get("lines"), list):
        raise G.GraphError("MISSING_FIELD", "design.lines", "lines list is required")
    for i, line in enumerate(design["lines"]):
        where = "design.lines[%d]" % i
        if not isinstance(line, dict) or any(not isinstance(line.get(k), str) or line[k] not in blocks
                                             for k in ("src", "dst")):
            raise G.GraphError("BAD_CONNECTION", where, "src and dst must name existing blocks")
        for k in ("sport", "dport"):
            if k not in line:
                continue
            v = line[k]
            if k == "sport" and isinstance(v, str) and v.strip().lower() == "state":
                line[k] = "state"
                continue
            if isinstance(v, str) and re.fullmatch(r"[+]?[0-9]+", v.strip()):
                try:
                    v = int(v)
                except ValueError:
                    raise G.GraphError("BAD_CONNECTION", where, "port number exceeds the supported range")
            if type(v) is not int or v < 1:
                raise G.GraphError("BAD_CONNECTION", where,
                                   "src, dst (and optional sport, dport as whole port numbers from 1) required")
            line[k] = v
        src, dst = line["src"], line["dst"]
        sk, dk = blocks[src]["type"], blocks[dst]["type"]
        sp, dp = line.get("sport", 1), line.get("dport", 1)
        if sk == "Outport":
            raise G.GraphError("BAD_CONNECTION", where, "%s has no output port" % src)
        if sk in ("Inport", "Constant", "Sum", "Gain", "MinMax", "Switch", "Abs", "UnaryMinus") and sp != 1:
            raise G.GraphError("BAD_CONNECTION", where, "%s %s has no output port %s" % (sk, src, sp))
        if dk in ("Inport", "Constant"):
            raise G.GraphError("BAD_CONNECTION", where, "%s has no input port %d" % (dst, dp))
        if dp > 1 and dk in dispatch.SINGLE_INPUT_BLOCKS:
            raise G.GraphError("BAD_CONNECTION", where, "%s %s has no input port %d" % (dk, dst, dp))
        if dp > 1 and dk in ("Sum", "Product", "Switch", "MinMax"):
            params = dict(G.DEFAULTS.get(dk, {}), **blocks[dst])
            if dp > G._ninputs(dk, params, "design.blocks." + dst):
                raise G.GraphError("BAD_CONNECTION", where, "%s has no input port %d" % (dst, dp))
    occupied = {}
    for i, line in enumerate(design["lines"]):
        port = line["dst"], line.get("dport", 1)
        if port in occupied:
            raise G.GraphError("BAD_CONNECTION", "design.lines[%d]" % i, "%s input %d is driven twice "
                               "(lines %d and %d; Simulink cannot connect a second line to an input port)"
                               % (*port, occupied[port], i))
        occupied[port] = i


def _layout(design):
    """Port-ordered traversal from the numbered Outports. Repeated edges retain the same node index."""
    blocks = design["blocks"]
    outputs = [n for n, b in blocks.items() if b["type"] == "Outport"]
    if not outputs or len(blocks) > 8:
        return None, []
    if len(outputs) > 1:
        outputs = G.ordered_ports(blocks, "Outport")
    incoming = defaultdict(list)
    for line in design["lines"]:
        incoming[line["dst"]].append((line.get("dport", 1), line.get("sport", 1), line["src"]))
    names = outputs[:]
    indices = {n: i for i, n in enumerate(outputs)}
    shape = []
    for name in names:
        edges = []
        for dp, sp, src in sorted(incoming[name]):
            if src not in indices:
                indices[src] = len(names)
                names.append(src)
            edges.append((dp, sp, indices[src]))
        shape.append((blocks[name]["type"], tuple(edges)))
    return (tuple(shape) if len(names) == len(blocks) else None), names


@lru_cache(maxsize=None)
def _defaults(kind):
    import fxfloatsim as F
    defaults = dict(F.lib_defaults(kind))
    defaults["SampleTime"] = "inf" if kind == "Constant" else "-1"
    if kind in ("Inport", "Outport"):
        defaults.update(PortDimensions="-1", OutDataTypeStr="Inherit: auto")
    if kind == "DiscreteFilter":
        defaults.update(fxiir.DEFAULTS)
    if kind in F.CDY_NOOP or kind in ("Gain", "Constant"):
        defaults.update(F.CDY_NOOP.get(kind, {}))
        allowed = G.LIB_DIALOG_PARAMS.get(kind, ())
        defaults.update({k: v for k, v in F.CDY_NOOP_ALL.items() if k in allowed and k != "SampleTime"})
    return defaults


def _value(kind, key, value, where=None):
    import fxfloatsim as F
    text = str(value).strip()
    if key.endswith("DataTypeStr") and (text.startswith("fixdt(") or text in F.INT_NAMES):
        try:
            return F.tname(F.parse_type(text))
        except F.FloatError:
            return text
    if key == "Inputs" and kind == "Sum" and (text.replace("|", "") == "++" or re.fullmatch(r"0*2", text)):
        return "++"
    if kind == "DiscreteFilter" and key in ("Numerator", "Denominator"):
        return tuple(fxiir._vals(text, where or key))
    if key == "PortDimensions" and fxnum.dims(text) in ("1", "-1"):
        return "-1"
    if key in ("Value", "Gain", "Threshold", "InitialCondition", "InitialStates", "UpperLimit", "LowerLimit"):
        try:
            # Use the evaluator's scalar reader; keep the sign bit of zero.
            return float.hex(F.cdy_const_class(text)[1])
        except (F.FloatError, ValueError, OverflowError):
            pass
    return text


def _dcsum_row(req, design, host=False, edge=0):
    """The class of a recording (R2026b): ASIC / FPGA named, one Sum of one or two fixed-point Inports and one
    double Constant, straight into the Outport. Decided by the wiring, the types and the settings; the Constant may
    have any finite value and the samples are not read. The design's own settings as one row, the form the matching
    below compares every written field with, or None when it is not of the class."""
    import fxfloatsim as F
    blocks = design["blocks"]
    kinds = sorted(b.get("type") for b in blocks.values())
    device = str((req.get("hw") or {}).get("ProdHWDeviceType", "")).strip()
    if kinds not in (["Constant", "Inport", "Outport", "Sum"], ["Constant", "Inport", "Inport", "Outport", "Sum"]) or             device not in (("ASIC/FPGA", "ASIC/FPGA->ASIC/FPGA") if not host else
                       ("", HOST)):
        return None
    role = {b["type"]: n for n, b in blocks.items() if b["type"] != "Inport"}
    const, total, out = role["Constant"], role["Sum"], role["Outport"]
    ports = [ln["src"] for ln in sorted((ln for ln in design["lines"] if ln["dst"] == total),
                                        key=lambda ln: ln.get("dport", 1))]
    s, c = dict(F.lib_defaults("Sum"), **blocks[total]), dict(F.lib_defaults("Constant"), **blocks[const])
    if len(ports) != len(blocks) - 2 or set(ports) != set(blocks) - {total, out} or             not re.fullmatch(r"[|+-]+", str(s["Inputs"])) or len(str(s["Inputs"]).replace("|", "")) != len(ports) or             [ln["src"] for ln in design["lines"] if ln["dst"] == out] != [total] or len(design["lines"]) != len(ports) + 1:
        return None

    def fixed(text):
        try:
            t = F.parse_type(text)
        except F.FloatError:
            return False
        return isinstance(t, tuple) and 4 <= t[1] <= 32 and -edge <= t[2] <= t[1] + edge
    types, sizes = _signal_info(req, design)
    if not all(fixed(t) for t in types.values()) or             not (str(s["AccumDataTypeStr"]).strip() in (F.INHERIT_RULE, "Inherit: Same as first input") or fixed(str(s["AccumDataTypeStr"]))) or             not (str(s["OutDataTypeStr"]).strip() in (F.INHERIT_RULE, "Inherit: Same as first input") or fixed(str(s["OutDataTypeStr"]))) or             str(s["RndMeth"]).strip() not in ("Ceiling", "Convergent", "Floor", "Nearest", "Round", "Simplest", "Zero") or             str(s["SaturateOnIntegerOverflow"]).strip() not in ("on", "off") or             str(c["OutDataTypeStr"]).strip() not in ("double", "Inherit: Inherit from 'Constant value'") or             not re.fullmatch(r"[-+*/^(). 0-9eE]*(pi)?", str(c["Value"]).strip()):
        return None   # (a value written with a class, single(1) or true, is not a double Constant)
    try:
        value = F._const_value(c["Value"])
    except (F.FloatError, TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None
    if type(value) is not float or not math.isfinite(value) or value == 0 and math.copysign(1, value) < 0:
        return None
    row = {const: {k: c[k] for k in ("type", "Value", "OutDataTypeStr")}, out: {"type": "Outport"},
           total: {k: s[k] for k in ("type", "Inputs", "AccumDataTypeStr", "OutDataTypeStr", "RndMeth",
                                     "SaturateOnIntegerOverflow")}}
    row.update({n: {"type": "Inport"} for n in types})
    return dict(design=dict(blocks=row, lines=design["lines"]), inputs=types, hw=device, steps=max(sizes.values()))


def dcsum_host(req, design):
    """ Whether the request is a host Sum of one or two fixed-point Inports and one double Constant with the
    accumulator GIVEN -- written as fixdt, or 'Inherit: Same as first input' with a fixed-point first operand -- and
    the output written or as the first input, that no older path answers. The steps are those of fxfloatsim._dcsum. Left
    out: 'Simplest' where rounding the Constant into the accumulator toward zero and down differ (no record decides)."""
    import fxfloatsim as F
    try:
        row = _dcsum_row(req, design, host=True)
        if row is None:
            return False
        types = {x: F.parse_type(t) if isinstance(t, str) else t for x, t in row["inputs"].items()}
        blocks = row["design"]["blocks"]
        types.update({x: F.DOUBLE for x, b in blocks.items() if b["type"] != "Inport"})
        name, acc, out, rnd, _sat, _terms = F.dcsum_form(row["design"], types)
        given = str(blocks[name]["AccumDataTypeStr"]).strip() != F.INHERIT_RULE and \
            str(blocks[name]["OutDataTypeStr"]).strip() != F.INHERIT_RULE
        if not given or not isinstance(acc, tuple) or not isinstance(out, tuple):
            return False
        value, = [F._const_value(b["Value"]) for b in blocks.values() if b["type"] == "Constant"]
        wide = (1, 128, acc[2])
        if rnd == "Simplest" and F.float_to_fixed(value, wide, "Zero", False) != F.float_to_fixed(value, wide, "Floor", False):
            return False
        try:
            _match(req, design, "accumulator")
            return False   # a recorded tuple of the older path
        except G.GraphError as e:
            if "-step grid" in e.message or "recorded time axis" in e.message:
                return False   # one of its recorded tuples asked for more steps: it keeps its own limit
        if F.dcsum_answered_before(req, design, asic=False):
            return False
        _match(req, design, "dcsum", own=_index([dict(row, hw=HOST)], "dcsum"))
    except (G.GraphError, F.FloatError, ValueError, KeyError, TypeError):
        return False
    return True


def dcsum_internal(req, design):
    """Whether the request is a Sum of one or two fixed-point Inports and one double Constant with the accumulator by the
    internal rule -- a double -- on the host or on ASIC / FPGA, that the older paths refuse as UNSUPPORTED: the output
    written, as a fixed-point first input, or by the internal rule too (double). Types of 4 to 32 bits with a fraction
    length from -1 to one more than the word. Left out: the output 'Same as first input' with the Constant first."""
    import fxfloatsim as F
    try:
        asic = G.fc._asic(req.get("hw"))
        row = _dcsum_row(req, design, host=not asic, edge=1)
        if row is None:
            return False
        types = {x: F.parse_type(t) if isinstance(t, str) else t for x, t in row["inputs"].items()}
        blocks = row["design"]["blocks"]
        types.update({x: F.DOUBLE for x, b in blocks.items() if b["type"] != "Inport"})
        name, _acc, out, _rnd, _sat, _terms = F.dcsum_form(row["design"], types)
        if str(blocks[name]["AccumDataTypeStr"]).strip() != F.INHERIT_RULE or \
                not isinstance(out, tuple) and str(blocks[name]["OutDataTypeStr"]).strip() != F.INHERIT_RULE:
            return False
        _match(req, design, "dcsum", own=_index([row if asic else dict(row, hw=HOST)], "dcsum"))
        return F.dcsum_refused_before(req, design, asic)
    except (G.GraphError, F.FloatError, ValueError, KeyError, TypeError):
        return False   # the earlier path keeps its own answer or refusal


def dcsum_recorded(req, design):
    """Whether the request is an ASIC double-Constant Sum of the class of _dcsum_row."""
    import fxfloatsim as F
    try:
        row = _dcsum_row(req, design)
        if row is None:
            return False
        s, = [b for b in row["design"]["blocks"].values() if b["type"] == "Sum"]
        if str(s["Inputs"]).replace("|", "") == "--+" and str(s["AccumDataTypeStr"]).strip() == F.INHERIT_RULE:
            return False   # a double accumulator adds the plus operand first in Simulink: other words
        _match(req, design, "dcsum", own=_index([row], "dcsum"))
    except G.GraphError:
        return False   # the earlier path keeps its own answer or refusal
    return True


def _fields(design, names, inputs, family):
    """Fields keyed by role index, never by the user's block names."""
    result = {}
    for i, name in enumerate(names):
        block = design["blocks"][name]
        kind = block["type"]
        defaults = _defaults(kind)
        for key, raw in block.items():
            if key in G.COSMETIC_COMMON or key == "type":
                continue
            value = (MR.canonical_sample_time(block, "design.blocks." + name) if key == "SampleTime"
                     else _value(kind, key, raw, "design.blocks.%s.%s" % (name, key)))
            if key == "SampleTime" and kind == "Inport" and family in ("accumulator", "dcsum") and value == "1":
                # No other periodic block, scalar feed-forward addition, unit solver step.
                value = "-1"
            if key == "InputSameDT" and kind == "Sum" and family == "dcsum" and value == "off":
                continue   # the library value, written out by the exporter
            if key == "Port" and kind in ("Inport", "Outport"):
                # The wire format binds stimuli and returns signals by name. Numbered
                # roots are checked against their recorded graph role in _match.
                continue
            if key == "OutDataTypeStr" and kind == "Constant" and value == "double" and family != "dcsum":
                # Every recorded Constant with its default output type has a scalar double literal.
                value = _value(kind, key, defaults[key])
            if key not in defaults or value != _value(kind, key, defaults[key]):
                result[i, key] = value
        if kind == "Inport":
            result[i, "@input"] = inputs.get(name)
    return result


def _accumulator_rows():
    for t, value, acc, out, rnd, sat, steps in _recorded("float_fixed_accum_recorded.json")["tuples"]:
        blocks = {"u": {"type": "Inport", "SampleTime": "1"}, "k": {"type": "Constant", "Value": value},
                  "s": {"type": "Sum", "AccumDataTypeStr": acc, "OutDataTypeStr": out, "Inputs": "++",
                        "RndMeth": rnd, "SaturateOnIntegerOverflow": sat}, "y": {"type": "Outport"}}
        lines = [{"src": "u", "dst": "s"}, {"src": "k", "dst": "s", "dport": 2}, {"src": "s", "dst": "y"}]
        yield dict(design=dict(blocks=blocks, lines=lines), inputs={"u": t}, hw=HOST, steps=steps)


@lru_cache(maxsize=4)
def _rows(family, legacy_comma):
    if family == "accumulator":
        rows = _accumulator_rows()
    else:
        filename = "float_held_const_recorded.json" if family == "held" else "sample_time_receipts.json"
        table = _recorded(filename)
        rows = table["designs"]
        if legacy_comma:
            rows = rows + table["baseline_edge_comma"]
    return _index(rows, family)


def _index(rows, family):
    index = defaultdict(list)
    for row in rows:
        shape, names = _layout(row["design"])
        assert shape
        fields = _fields(row["design"], names, row["inputs"], family)
        ports = {names.index(name): str(i) for kind in ("Inport", "Outport")
                 for i, name in enumerate(G.ordered_ports(row["design"]["blocks"], kind), 1)}
        period = MR._frac(row.get("source_period", 1), "SampleTime")
        index[shape].append((fields, ports, row["hw"], row["steps"], period))
    return index


def _signal_info(req, design):
    """Only port type and available sample count enter the decision."""
    import fxfloatsim as F
    ports = {n for n, b in design["blocks"].items() if b["type"] == "Inport"}
    data = req.get("inputs", {})
    if not isinstance(data, dict) or ports != set(data):
        raise G.GraphError("BAD_INPUT", "inputs", "Supply one typed scalar record for every Inport")
    types, sizes = {}, {}
    for n, s in data.items():
        where = "inputs." + n
        if not isinstance(s, dict):
            raise G.GraphError("BAD_INPUT", where, "Expected a typed scalar record")
        t = s.get("type", s)
        if isinstance(t, dict):
            fields = ("s", "wl", "fl")
            if not all(type(t.get(k)) is int for k in fields):
                raise G.GraphError("BAD_INPUT", where, "Expected integer s, wl and fl")
            if isinstance(s.get("type"), dict) and set(t) != set(fields):
                raise G.GraphError("BAD_INPUT", where + ".type", "Expected only s, wl and fl")
            t = F.tname(tuple(t[k] for k in fields))
            keys = {"type", "ints"} if "type" in s else {*fields, "ints"}
            word = "ints"
        elif t in F.FLOATS:
            word = "hex" if "hex" in s else "vals"
            keys = {"type", word}
        else:
            word, keys = "ints", {"type", "ints"}
        if s.keys() != keys or not isinstance(s.get(word), list) or not s[word]:
            raise G.GraphError("BAD_INPUT", where, "Expected one non-empty scalar sample array with its declared type")
        if word == "hex":
            digits = 16 if t == F.DOUBLE else 8
            if any(not isinstance(x, str) or re.fullmatch("[0-9a-fA-F]{%d}" % digits, x) is None for x in s[word]):
                raise G.GraphError("BAD_INPUT", where + ".hex", "Expected %d hex digits per sample" % digits)
        elif word == "vals":
            try:
                if any(type(x) not in (int, float) for x in s[word]):
                    raise ValueError
                for value in s[word]:
                    float(value)
            except (ValueError, OverflowError):
                raise G.GraphError("BAD_INPUT", where + ".vals", "Expected numeric scalar samples convertible to binary64")
        types[n], sizes[n] = t, len(s[word])
    return types, sizes


def _stop(req):
    if "stop_time" not in req:
        return None
    stop = MR.stop_value(req["stop_time"])
    if "nsteps" in req:
        raise G.GraphError("BAD_PARAM", "stop_time", "give nsteps or stop_time, not both")
    return stop


def _horizon(req, stop, sizes, limit, period):
    if stop is not None:
        index = round(stop / period)
        if index >= limit or (stop != index * period and stop != Fraction(float(index * period))):
            _unsupported("stop_time", "recorded time axis is 0 through %s in increments of %s" %
                         ((limit - 1) * period, period))
        n = int(index) + 1
    else:
        n = req.get("nsteps", min(sizes.values()))
        if n > limit:
            _unsupported("nsteps" if "nsteps" in req else "inputs", "recorded time axis contains %d steps" % limit)
    maximum = max(sizes.values())
    for name, size in sizes.items():
        if size < n:
            raise G.GraphError("BAD_INPUT", "inputs." + name, "time prefix needs %d samples, received %d" % (n, size))
        if size > limit or size != maximum:
            _unsupported("inputs." + name, "supply a common input prefix on the recorded %d-step grid" % limit)


def _receipt_ports(design):
    blocks = design["blocks"]
    connected = defaultdict(set)
    counts = {}
    for n, b in blocks.items():
        kind = b["type"]
        if kind in ("Sum", "MinMax", "Switch", "Inport", "Constant", "Outport"):
            params = dict(G.DEFAULTS.get(kind, {}), **b)
            counts[n] = G._ninputs(kind, params, "design.blocks." + n)
    for i, line in enumerate(design["lines"]):
        src, dst, dp = line["src"], line["dst"], line.get("dport", 1)
        if blocks[src]["type"] == "Outport":
            raise G.GraphError("BAD_CONNECTION", "design.lines[%d]" % i, "%s has no output port" % src)
        if dst in counts and dp > counts[dst]:
            raise G.GraphError("BAD_CONNECTION", "design.lines[%d]" % i, "%s has no input port %d" % (dst, dp))
        connected[dst].add(dp)
    for n, count in counts.items():
        if len(connected[n]) != count:
            missing = next(i for i in range(1, count + 1) if i not in connected[n])
            _unsupported("design.blocks." + n, "input port %d is not connected in the supplied design" % missing)


def _match(req, design, family, legacy_comma=False, own=None):
    import fxfloatsim as F
    types, sizes = _signal_info(req, design)
    constraints = design.get("port_types", [])
    if not isinstance(constraints, list):
        raise G.GraphError("BAD_PARAM", "design.port_types", "expected a list of port type constraints")
    for i, entry in enumerate(constraints):
        loc = "design.port_types[%d]" % i
        if (not isinstance(entry, dict) or not isinstance(entry.get("block"), str)
                or not isinstance(entry.get("type"), str) or entry.keys() - {"block", "type", "where"}):
            raise G.GraphError("BAD_PARAM", loc, "expected a block name and declared type")
        node = entry["block"]
        if node not in design["blocks"]:
            raise G.GraphError("BAD_PARAM", loc, "constraint names an unknown block")
        if node not in types:
            _unsupported("design.port_types", "only a constraint on a recorded input can be verified here")
        declared = _value("Inport", "OutDataTypeStr", entry["type"])
        if types[node] != declared:
            raise G.GraphError("TYPE_MISMATCH", str(entry.get("where", loc)),
                               "Input %s must match the declared port type %s." % (node, entry["type"]))
    shape, names = _layout(design)
    # A bad edge changes the layout itself. Validate the physical ports even when that edge
    # prevents an exact match; otherwise a malformed Gain would be blamed on its clock.
    clock_kinds = {kind for layout in _rows("clock", False) for kind, edges in layout} if family == "clock" else set()
    if family != "clock" or all(b["type"] in clock_kinds for b in design["blocks"].values()):
        G.ordered_ports(design["blocks"], "Inport")
        G.ordered_ports(design["blocks"], "Outport")
        _receipt_ports(design)
        # DF II uses the filter's own parameters, including DenAccumDataTypeStr. Its complete
        # public parameter set is compared below and the filter validates it when running.
        for name, block in design["blocks"].items():
            if block["type"] != "DiscreteFilter":
                G._check_params(block["type"], {k: v for k, v in block.items() if k != "type"}, "design.blocks." + name)
        try:
            F._entry_checks(design, F._float_inputs(req, design))
        except F.FloatError as e:
            raise G.GraphError(e.code, e.where, e.message) from e
    stop = _stop(req)
    if family != "clock" and stop is not None and stop.denominator != 1:
        _unsupported("stop_time", "only integer stop times on this design's recorded time grid are supported")
    rows = (_rows(family, legacy_comma) if own is None else own).get(shape)
    if not rows and own is not None:
        _unsupported("design.lines", "the wiring is not that of the recorded Sums")
    if not rows:
        for other in _rows(family, legacy_comma):
            if shape and [edges for _, edges in other] == [edges for _, edges in shape]:
                diff = [names[i] for i in range(len(shape)) if shape[i][0] != other[i][0]]
                if len(diff) == 1:
                    _unsupported("design.blocks.%s.type" % diff[0], "this block type differs from the recorded %s design" % family)
        _unsupported("design.lines", "the complete directed wiring and block types do not match a recorded %s design" % family)
    fields = _fields(design, names, types, family)
    hw = req.get("hw") or {}
    device = hw.get("ProdHWDeviceType", HOST)
    if family != "clock" and G.fixed_step(hw) not in (None, 1):
        _unsupported("hw.FixedStep", "this design was recorded with fixed step 1")
    if str(hw.get("SolverMode", "SingleTasking")).strip() != "SingleTasking":
        _unsupported("hw.SolverMode", "this design was recorded with SingleTasking")
    for key, value in hw.items():
        if key in ("FixedStep", "SolverMode", "ProdHWDeviceType"):
            continue
        recorded = G.PARAM_OVERFLOW_DEFAULT if key == "ParameterOverflowMsg" else G.HW_RECORDED[key][0]
        if str(value).strip() != recorded:
            _unsupported("hw." + key, "this setting differs from the recorded hardware configuration")
    best = None
    explicit = {i: str(design["blocks"][n]["Port"]).strip() for i, n in enumerate(names)
                if "Port" in design["blocks"][n] and design["blocks"][n]["type"] in ("Inport", "Outport")}
    for expected, ports, target, limit, period in rows:
        differences = sorted(k for k in fields.keys() | expected.keys() if fields.get(k) != expected.get(k))
        differences.extend((i, "Port") for i in explicit if explicit[i] != ports[i])
        score = len(differences) + (target != device)
        if score == 0:
            break
        if best is None or score < best[0]:
            best = score, differences, target
    else:
        _, differences, target = best
        if not differences:
            _unsupported("hw.ProdHWDeviceType", "this design was recorded on %s" % target)
        i, key = differences[0]
        where = "inputs." + names[i] if key == "@input" else "design.blocks.%s.%s" % (names[i], key)
        _unsupported(where, "the effective %s differs from the recorded %s design" %
                     ("input type" if key == "@input" else key, family))
    if G.fixed_step(hw) not in (None, period):
        _unsupported("hw.FixedStep", "this design was recorded on the %s solver grid" % period)
    _horizon(req, stop, sizes, limit, period)


def _held_clock(design):
    """A slower, time-invariant branch alongside a signal source. Same-rate graphs use their ordinary plan."""
    import fxfloatsim as F
    blocks = design["blocks"]
    clocks = {n: b.get("SampleTime", "inf" if b["type"] == "Constant" else "-1") for n, b in blocks.items()}
    finite = {t for t in clocks.values() if t not in ("inf", "-1")}
    if not finite or finite == {"1"}:
        return False
    if len(finite) == 1 and all(clocks[n] in finite for n, b in blocks.items() if b["type"] == "Inport"):
        return False
    constant = {n for n, b in blocks.items() if b["type"] == "Constant"}
    parents = defaultdict(set)
    for line in design["lines"]:
        parents[line["dst"]].add(line["src"])
    while True:
        nxt = {n for n, b in blocks.items() if b["type"] in F.HELD_STATELESS and parents[n] and parents[n] <= constant}
        if nxt <= constant:
            break
        constant.update(nxt)
    return any(clocks[n] not in ("inf", "-1", "1") for n in constant)


def prepare(req, design):
    """Shared pre-lowering decision for execution and backend classification; never consult case IDs or samples."""
    _lines(design)
    design = G.bind_root_input_types(design, req.get("inputs"))
    hw = req.get("hw")
    if isinstance(hw, dict) and "SolverMode" in hw and str(hw["SolverMode"]).strip() not in ("SingleTasking", "Auto", "MultiTasking"):
        raise G.GraphError("BAD_PARAM", "hw.SolverMode", "SolverMode %r: Simulink accepts SingleTasking, "
                           "MultiTasking or Auto" % hw["SolverMode"])
    G._check_hw(hw)
    if "nsteps" in req and (type(req["nsteps"]) is not int or req["nsteps"] < 1):
        raise G.GraphError("BAD_PARAM", "nsteps", "nsteps %r: a whole number of steps from 1 is required" % req["nsteps"])
    blocks = {}
    changed = {}
    if req.get("inputs") is not None and not isinstance(req["inputs"], dict):
        raise G.GraphError("BAD_INPUT", "inputs", "expected an object mapping Inports to typed samples")
    kinds = {b["type"] for b in design["blocks"].values()}
    integrator_clock = "DiscreteIntegrator" in kinds and dispatch.looks_float(req, design)
    if not integrator_clock:
        G.fixed_step(hw)
    for name, b in design["blocks"].items():
        blocks[name] = b
        # A floating-point integrator resolves its own recorded scalar/bracket grammar
        # with the solver step, including native diagnostics on an invalid integrator clock.
        if integrator_clock and b["type"] == "DiscreteIntegrator":
            continue
        if "SampleTime" in b:
            where = "design.blocks." + name
            clock = MR.canonical_sample_time(b, where)
            if clock != b["SampleTime"]:
                changed[name] = clock
                blocks[name] = dict(b, SampleTime=clock)
    canonical = dict(design, blocks=blocks)
    if not changed and {"Constant", "Sum"} <= kinds:
        if dcsum_recorded(req, canonical) or dcsum_host(req, canonical) or dcsum_internal(req, canonical):
            return canonical, "dcsum", None
    family = None
    if "Inport" in kinds and "Constant" in kinds and dispatch.looks_float(req, design) and not kinds.intersection(G.MR_BLOCKS):
        import fxfloatsim as F
        # Do not displace a purely fixed-point path just because a Constant uses fi(...).
        floating = (F._double_source(blocks, design["lines"]) or any(
            b.get("OutDataTypeStr") in F.FLOATS or b.get("ParamDataTypeStr") in F.FLOATS or
            (b["type"] == "Constant" and b.get("OutDataTypeStr") == F.BACKPROP) for b in blocks.values()) or
            any(isinstance(v, dict) and v.get("type") in F.FLOATS for v in (req.get("inputs") or {}).values()))
        if floating:
            for b in blocks.values():
                if b["type"] == "Sum" and "AccumDataTypeStr" in b:
                    try:
                        if isinstance(F.parse_type(b["AccumDataTypeStr"]), tuple):
                            family = "accumulator"
                    except F.FloatError:
                        pass  # The ordinary type reader reports the bad type.
            if not family and "DiscreteIntegrator" not in kinds and _held_clock(canonical):
                family = "held"
    step_error = None
    try:
        G.fixed_step_check(hw, blocks)
    except G.GraphError as e:
        if "DiscreteIntegrator" not in kinds and (family != "held" or e.code == "BAD_PARAM"):
            raise
        step_error = e
    if family:
        _match(req, canonical, family)
        return canonical, family, step_error
    if changed:
        # Old paths keep their own supported spellings. Only a complete recording can enable new syntax
        # by replacing the text before dispatch (notably Direct form II inherited sample times).
        special = [name for name in changed if MR.receipt_expression(design["blocks"][name]["SampleTime"])]
        legacy_comma = (len(special) == 1 and blocks[special[0]]["type"] == "Gain" and
                        MR.edge_comma(design["blocks"][special[0]]["SampleTime"]) and
                        all("/" not in str(design["blocks"][n]["SampleTime"]) for n in changed))
        try:
            _match(req, canonical, "clock", legacy_comma)
        except G.GraphError as e:
            if e.code == "BAD_CONNECTION" and e.where.startswith("design.lines["):
                raise
            for name in changed:
                if MR.receipt_expression(design["blocks"][name]["SampleTime"]) or (
                        blocks[name]["type"] == "DiscreteFilter" and changed[name] == "-1"):
                    if e.where != "design.lines":
                        raise
                    _unsupported("design.blocks.%s.SampleTime" % name,
                                 "this sample-time expression requires an exact recorded design")
        else:
            return canonical, "clock", step_error
    # Before recording-based admission the public planner normalized scalar and vector
    # literals on this path. Its integer-ratio reader consumes the original spelling.
    if not changed:
        return design, None, step_error
    ordinary = dict(design["blocks"])
    for name, clock in changed.items():
        raw = str(design["blocks"][name]["SampleTime"])
        if "/" not in raw or (clock == "-1" and kinds.intersection(G.MR_BLOCKS) and
                              ordinary[name]["type"] != "Inport" and re.fullmatch(MR._RATIO, raw.strip())):
            ordinary[name] = blocks[name]
        elif clock == "-1":
            _unsupported("design.blocks.%s.SampleTime" % name,
                         "this spelling of the inherited clock is outside the recorded design")
    return dict(design, blocks=ordinary), None, step_error
