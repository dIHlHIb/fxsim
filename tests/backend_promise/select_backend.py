"""Classify fxgraph JSONL requests before execution. All imports refer to the product tree whose digests registry.json pins."""
import ast
import hashlib
import json
import re
from bisect import bisect_right
from copy import deepcopy
import math
import runpy
import sys
from functools import lru_cache
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
CLI = runpy.run_path(str(ROOT / "engine/fxgraph"))  # load parsers only, never main/handle/run
import fxfloatsim as F
import fxgraph_lib as G
import fxhdl
import fxmultirate as MR
import fxvector
from lookup_plan import has_plan


def terminal_plan(design, ins):
    """The forced-C double-lookup program for terminal lookups (besides the two of lookup_plan.py): one 1-D / 2-D dialog lookup with fixed inputs and table straight
    into automatic Outports (fxlookup_double_c.terminal_layout), within the C program's table-size limits. Static:
    the table text is parsed, no trace is evaluated."""
    import fxlookup_double_c as LC
    layout = LC.terminal_layout(design, ins)
    if not layout:
        return False
    block = design["blocks"][layout[0]]
    try:
        values, shape = F.terminal_values(block["Table"], len(layout[1]), "design.blocks.%s.Table" % layout[0])
    except F.FloatError:
        return False
    return not (any(size > 4096 for size in shape) or len(values) > 65536)

BOTH = {"backend": "both"}
FLOAT_MSG = "this floating-point design has no C-core form; use engine auto or python"
MR_MSG = "multirate diagnostics are computed on the Python path only; use engine auto or python"
WIDTH_MSG = "needs > 126-bit intermediates (or fraction lengths beyond the C core's range)"
CAUSE = {
    "width": WIDTH_MSG,
    "extract_below0": "an Extract Bits field below bit 0, which the C core does not take",
    "lut_double_table": "a double table type (no integer steps for the C core)",
    "lut_unsigned_falling": "a falling lookup segment with this unsigned intermediate has no C-core form",
    "ports": "more inputs than the C core holds (a Multiport Switch: 1023 data ports, a Logical Operator: 1024 inputs)",
    "no_form": "a block type without a C-core form (Python path only)",
}


@lru_cache(maxsize=1)
def verify_pin():
    pins = json.loads((HERE/"registry.json").read_text())
    doc = (ROOT/"docs/en/GRAPH.md").read_bytes()
    start = doc.index(b"### Python path only\n")
    stop = doc.index(b"\n### ", start + len(b"### Python path only\n")) + 1
    if hashlib.sha256(doc[start:stop]).hexdigest() != pins["section_sha256"]:
        raise RuntimeError("backend contract section digest mismatch")
    for path, expected in pins["files"].items():
        actual = hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError("backend contract digest mismatch for " + path)
    return pins


@lru_cache(maxsize=1)
def width_expressions():
    path = ROOT/"engine/fxgraph_lib.py"
    source = path.read_text()
    return {node.lineno: ast.unparse(node.args[1]) for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "_vm_need"
            and len(node.args) == 3 and isinstance(node.args[2], ast.Constant) and node.args[2].value == "width"}


class TypedPlan(G.Design):
    """Retain the input-derived arithmetic test at the first rejected width, including wrapper calls."""
    def _vm_need(self, n, ok, why):
        if self.vm_ok and not ok and why == "width":
            frame = sys._getframe(1)
            site = frame.f_lineno
            detail = width_expressions().get(site, "integer width constraint")
            if frame.f_code.co_name == "width":
                detail = "required %s bits, maximum %s" % (frame.f_locals["bits"], G.VM_BITS)
                site = frame.f_back.f_lineno
            elif frame.f_code.co_name == "ct":
                args = frame.f_locals
                detail = "cast from word %s fraction %s to %s exceeds the integer cast limits" % (
                    args["wl_from"],args["fl_from"],args["t"])
                site = frame.f_back.f_lineno
            self.width_cause = "engine/fxgraph_lib.py:%d (%s)" % (site,detail)
        return super()._vm_need(n, ok, why)


def python_only(rule, where, reason, message, code="UNSUPPORTED_WIDTH"):
    return dict(backend="python", predicate=rule, where=where, reason=reason, code=code, message=message)


def clocks_valid(design, ins, stop):
    """Prove all hits from periods, offsets and input lengths, without computing a sample."""
    blocks = design["blocks"]
    clocks = {}
    for name, (_, words) in ins.items():
        period, off = F._st_parse(blocks[name], name, inport=True) or (Fraction(1), Fraction(0))
        if max(0, (stop - off) // period + 1) > len(words):
            return False
        clocks[name] = period, off
    for name in topological(design):
        if name in clocks:
            continue
        b = blocks[name]
        own = F._st_parse(b, name)
        sources = {clocks[l["src"]] for l in design["lines"] if l["dst"] == name} - {None}
        if own is None:
            if len(sources) > 1:
                return False
            own = next(iter(sources), None)
        elif b["type"] == "Constant" or any(off != own[1] or own[0] % p for p, off in sources):
            return False
        if own is None and b["type"] == "Outport":
            return False
        clocks[name] = own
    return True


def topological(design):
    from graphlib import TopologicalSorter
    sorter = TopologicalSorter()
    for n in design["blocks"]:
        sorter.add(n)
    for l in design["lines"]:
        sorter.add(l["dst"], l["src"])
    return sorter.static_order()


def valid_float_records(records):
    for row in records.values():
        t = row.get("type")
        if t in F.FLOATS:
            if set(row) == {"type", "hex"}:
                digits = 16 if t == F.DOUBLE else 8
                if not isinstance(row["hex"], list) or any(not isinstance(v, str) or not re.fullmatch(
                        r"[0-9a-fA-F]{%d}" % digits, v) for v in row["hex"]):
                    return False
            elif (set(row) != {"type", "vals"} or not isinstance(row["vals"], list)
                  or any(type(v) not in (int, float) or not math.isfinite(v) for v in row["vals"])):
                return False
        elif t == "boolean" and (set(row) != {"type", "ints"} or not isinstance(row["ints"], list)
                                 or any(type(x) is not int or x not in (0, 1) for x in row["ints"])):
            return False
    return True


def constraints_fit(design, types):
    for e in design.get("port_types", []):
        if not isinstance(e, dict) or not isinstance(e.get("type"), str):
            return False
        n = e["block"]
        try:
            want = F.parse_type(e["type"])
        except F.FloatError:
            want = None
        if not isinstance(want, tuple) and want not in (F.DOUBLE, F.SINGLE, G.BOOL):
            want = G._binary_slope_type(e["type"]) if G.TYPE_SLOPE_RE.fullmatch(e["type"]) else None
        if want is None or types.get(n) != want:
            return False
    return True


def float_selection(q, design, receipt):
    """Type pass on synthetic zeros only. None means no floating signal was established."""
    if not F.looks_float(q, design):
        return None
    if not valid_float_records(q.get("inputs", {})):
        return BOTH
    flat = F.elementwise_design(q, design)
    ins = F._float_inputs(q, flat)
    hw = q.get("hw") or {}
    overflow = str(hw.get("ParameterOverflowMsg", G.PARAM_OVERFLOW_DEFAULT)).strip()
    F._entry_checks(flat, ins)
    F._HW.clear()
    F._HW.update(asic=G.fc._asic(hw), overflow=overflow, hw=hw)
    dti_clock = F._IntegratorClock(hw.get("FixedStep", "auto"))
    if not F.in_domain(flat, ins, F._HW["asic"], overflow, dti_clock, receipt)[0]:
        explicit = any(t in F.FLOATS for t, _ in ins.values()) or any(
            any(b.get(k) in F.FLOATS for k in ("OutDataTypeStr", "ParamDataTypeStr")) or F.dlut_double(b)
            for b in flat["blocks"].values())
        return BOTH if explicit else None
    zeros = {n: (t, [0]) for n, (t, _) in ins.items()}
    outs, types = F.simulate(flat, zeros, 1, check_values=False, overflow_mode=overflow, dti_clock=dti_clock)
    if not constraints_fit(design, types):
        return BOTH
    if not any(t in F.FLOATS for t in types.values()):
        return None
    clocked, stop, steps, _ = F._run_plan(q, flat, ins, dti_clock.period, receipt)
    if clocked:
        if not clocks_valid(flat, ins, stop):
            return BOTH
    elif steps > G.MAX_STEPS or any(len(v) < steps for _, v in ins.values()):
        return BOTH
    kinds = {b["type"] for b in flat["blocks"].values()}
    if "DiscreteIntegrator" in kinds:
        step = str(hw.get("FixedStep", "auto")).strip()
        # An all-inherited constant-driven graph keeps its default period of one; other unanchored steps stay both.
        if clocked or (step != "auto" and
                       Fraction(step) != F._IntegratorClock("1").resolve(flat["blocks"], "design")):
            return BOTH
    # Runtime-dependent NaN arithmetic and earned clock/type evidence must never be waived by a float token.
    for n, b in flat["blocks"].items():
        k = b["type"]
        if k in {"Sum", "Gain", "Product", "UnaryMinus"}:
            # For one or two finite operands a single add/multiply can overflow but cannot create a NaN.
            # Require nonzero divisors and finite converted parameters. Computed operands without a
            # static finiteness proof keep both obligations.
            feeds = sorted((int(l.get("dport", 1)), l["src"]) for l in flat["lines"] if l["dst"] == n)
            if not 1 <= len(feeds) <= 2:
                return BOTH
            work = F.DOUBLE if any(types[x] == F.DOUBLE for _, x in feeds) or types[n] != F.SINGLE else F.SINGLE
            if k == "Gain" and not math.isfinite(F.to_float(F._const_value(b.get("Gain", "1")), F.DOUBLE, work)):
                return BOTH
            for _, x in feeds:
                if x in ins:
                    t, vals = ins[x]
                    vals = [F.to_float(v, t, work) for v in vals]
                elif flat["blocks"][x]["type"] == "Constant" and types[x] in F.FLOATS:
                    v = F._const_value(flat["blocks"][x].get("Value", "1"))
                    vals = [F.to_float(F.to_float(v, F.DOUBLE, types[x]), types[x], work)]
                else:
                    return BOTH
                if not all(math.isfinite(v) for v in vals):
                    return BOTH
                if k == "Product" and "/" in str(b.get("Inputs", "2")) and 0 in vals:
                    return BOTH
        if k in F.LOOKUPS and b.get("InterpMethod") == "Linear Lagrange" and b.get("ExtrapMethod", "Linear") == "Linear":
            return BOTH
        if k == "DirectLookupND" and F.dlut_diag(b) not in ("None", "Warning"):
            return BOTH
    if q.get("diagnostics", False) or q.get("cost", False):
        return BOTH
    names = set()
    for n, (_, values, *_) in outs.items():
        if values and isinstance(values[0], tuple):
            names.update("%s[%d]" % (n, i + 1) for i in range(len(values[0])))
        else:
            names.add(n)
    want = q.get("outputs", "outports")
    if want != "outports" and not (isinstance(want, list) and want and all(v in names for v in want)):
        return BOTH
    if not clocked and has_plan(q, flat, ins):
        return BOTH
    if not clocked and terminal_plan(flat, ins):
        return BOTH
    return python_only("float-plan", "engine", "floating signals outside the forced-C lookup plans", FLOAT_MSG)


# These normalized operations have compile-time types. Conditional sample domains are checked below.
FIXED = set("""Inport Outport Constant UnitDelay Delay DelayPort Abs DataTypeConversion Gain Sum MinMax
UnaryMinus Saturation CompareToConstant CompareToZero LogicalOperator Switch MultiportSwitch
ExtractBits Lookup1D Lookup2D LookupND Sqrt DeadZone WrapToZero RateLimiter Trigonometry
DiscreteIntegrator ShiftArithmetic Downsample Upsample RateTransition FIRDecimation FIRInterpolation
CICDecimation CICInterpolation Prelookup PrelookupF InterpolationUsingPrelookup Product DiscreteFir
RelationalOperator CounterLimited CounterFreeRunning DetectChange DetectIncrease DetectDecrease Signum
BitwiseOperator BitShift BitSet BitClear BitSlice Hold Gate""".split())


def carry_safe(d, p, xt, words):
    """Prove that an otherwise refused fraction-round-to-one event cannot occur."""
    ff = G.fc._named_type(d._lut1d_frac(p, xt))[2]
    bps, bp_type, *_ = G.fc._lut_setup(p, xt)
    if G.fc.lut1d_frac_carry(p, ff, bp_type, G.fc._asic(d.hw)) != "refuse":
        return True
    if words is None:
        return False
    for v in words:
        x = min(max(v * Fraction(2) ** -xt[2], bps[0]), bps[-1])
        if x == bps[-1] and p.get("UseLastTableValue") == "on":
            continue
        i = min(bisect_right(bps, x) - 1, len(bps) - 2)
        scaled = (x - bps[i]) * 2**ff / (bps[i+1] - bps[i])
        if G.fc._round_quot(scaled.numerator, scaled.denominator, p["RndMeth"]) >= 2**ff:
            return False
    return True


def fixed_domain(d, ints, nsteps):
    for n in d.names:
        bt, p = d.btype[n], d.params[n]
        if bt not in FIXED:
            return False
        if bt in ("Lookup1D", "Lookup2D") and G.lut_ports(p):
            # Port tables and breakpoints must originate at public root inputs. Check that each request
            # record is in the supported per-step domain without using its simulated output.
            src = d.src[n]
            if any(x not in ints for x in src):
                return False
            ts = [d.otype[x] for x in src]
            for step in range(nsteps):
                records = [G.fc._out(*t, ints[x][step]) for t, x in zip(ts, src)]
                dim = 2 if bt == "Lookup2D" else 1
                lp = G.lut_ports(p)
                pos = dim + lp.get("T", 0)
                for field in ("B", "C"):
                    points = [ints[x][step] for x in src[pos:pos+lp.get(field, 0)]]
                    if any(a >= b for a,b in zip(points,points[1:])):
                        return False
                    pos += len(points)
                sample_params = d._lutport_check(n, ts, records, step)
                if bt == "Lookup1D" and p["InterpMethod"] == "Linear point-slope":
                    if not carry_safe(d, sample_params, ts[0], [ints[src[0]][step]]):
                        return False
        if bt == "Lookup1D" and p["InterpMethod"] == "Linear point-slope" and not G.lut_ports(p):
            x = d.src[n][0]
            if not carry_safe(d, p, d.otype[x], ints[x][:nsteps] if x in ints else None):
                return False
        if bt == "DelayPort" and p.get("DelayLengthSource") == "Input port":
            # Only the ordinary clamped length is data-total. An excessive length or a reset at zero can decline.
            x = d.src[n][1]
            if (p.get("ExternalReset", "None") not in ("None","none") or x not in ints or
                    any(min(int(p["DelayLengthUpperLimit"]), v) > 64 for v in ints[x][:nsteps])):
                return False
        if bt == "Product" and "/" in str(p.get("Inputs", "2")):
            return False
        if bt == "Sqrt" and p["Operator"] == "sqrt":
            x = d.src[n][0]
            if d.otype[x][0] and (x not in ints or any(v < 0 for v in ints[x][:nsteps])):
                return False
        if bt == "Trigonometry" and p["Operator"] in ("sin", "cos"):
            x = d.src[n][0]
            if x not in ints:
                return False
            s, w, f = d.otype[x]
            for v in ints[x][:nsteps]:
                # beyond +-2 pi Simulink stops; a reduced angle is answered on the supported input types only
                if abs(v) * Fraction(2) ** -f > Fraction(2 * math.pi):
                    return False
                if G.fc._cordic_reduce(v, w, f) is not None and (s != 1 or w - f not in G.fc.CORDIC_RED_INT):
                    return False
        if bt == "MultiportSwitch" and p.get("DiagnosticForDefault") == "Error":
            x = d.src[n][0]
            if x not in ints or p["DataPortOrder"] != "Specify indices":
                return False
            keys = set(G.fc.mps_indices(p))
            if any(v * Fraction(2) ** -d.otype[x][2] not in keys for v in ints[x][:nsteps]):
                return False
        if bt == "ShiftArithmetic" and p.get("BitShiftNumberSource") == "Input port":
            x = d.src[n][1]
            if x not in ints:
                return False
            bounds = p.get("_ShiftRange")
            for v in ints[x][:nsteps]:
                if v > 2147483647:
                    return False
                if p.get("CheckOORBitShift") == "on" and p.get("DiagnosticForOORShift") == "Error":
                    if not (-31 if p["BitShiftDirection"] == "Bidirectional" else 0) <= v <= 31:
                        return False
                if not p.get("_ShiftGeneral"):
                    if bounds:
                        lo, hi = map(int, bounds.split())
                        if not lo <= v <= hi:
                            return False
                    elif abs(v) > 7 or abs(v) >= d.otype[d.src[n][0]][1]:
                        return False
    return True


def fixed_selection(q, design):
    design = fxhdl.expand_dlut_column(design)
    fxvector.check_ports(design)
    if fxvector.has_vectors(design):
        design, _ = fxvector.scalarise(design)
    d = TypedPlan(design, q.get("hw"))
    types, ints, length = CLI["_inputs"](q, d)
    d.allow_runtime_diag = True
    d.compile(types)
    want = q.get("outputs", "outports")
    if want not in ("outports", "all") and not (isinstance(want, list) and all(s in d.btype for s in want)):
        return BOTH
    if not constraints_fit(q["design"], d.otype):
        return BOTH
    if d.multirate:
        if q.get("cost") or "nsteps" in q or not q.get("diagnostics"):
            return BOTH
        per = MR.rates(d)
        fxhdl.check_control_rates(design, per, d.mr_offsets)
        st = Fraction(str(q["stop_time"])) if "stop_time" in q else min((len(ints[n])-1)*per[n] for n in ints)
        # At unequal rates a computed port-table stream cannot be indexed on one shared clock.
        if st < 0 or d.same_types or any(G.lut_ports(p) for p in d.params.values()):
            return BOTH
        MR.precheck(d, ints, st)
        if not fixed_domain(d, ints, max((len(v) for v in ints.values()), default=1)):
            return BOTH
        return python_only("multirate-diagnostics", "engine", "diagnostics at each block's own clock", MR_MSG, "UNSUPPORTED")
    steps = q.get("nsteps", length)
    if ("stop_time" in q or type(steps) is not int or not 1 <= steps <= G.MAX_STEPS
            or length is not None and steps > length or steps*len(d.slots) > CLI["MAX_WORK"]):
        return BOTH
    if d.vm_ok or not d.vm_why or not fixed_domain(d, ints, steps):
        return BOTH
    n, tag = d.vm_why
    # Unlocated fallback, internal compiler names, unsupported guards and alternate NCO plans stay both.
    if n not in design["blocks"] or n not in q["design"]["blocks"] or tag not in CAUSE:
        return BOTH
    bt, p = d.btype[n], d.params[n]
    rule, why = tag, CAUSE[tag]
    if tag == "width":
        why = bt + ": " + d.width_cause
    if tag == "no_form":
        if bt == "LookupND" and str(p["NumberOfTableDimensions"]).strip() == "3":
            rule, why = "three-dimensional-table", "admitted three-dimensional fixed-point dialog table"
        elif bt in ("Lookup1D", "Lookup2D") and G.lut_ports(p):
            rule, why = "lookup-ports", "quantized table or breakpoints supplied on data ports"
        elif bt == "MultiportSwitch" and p["DataPortOrder"] == "Specify indices":
            ix = G.fc.mps_indices(p)
            if p.get("DiagnosticForDefault") != "Error" or max(ix)-min(ix)+1 == len(set(ix)):
                return BOTH
            rule, why = "indexed-switch", "strict default diagnostic with a gap in the specified indices"
        elif bt in {"DeadZone","WrapToZero","RateLimiter","Trigonometry","Sqrt"}:
            rule, why = "unemitted-operation", bt + " has no integer instruction for these resolved parameters and port types"
        else:
            return BOTH
    if tag == "ports" and (bt != "MultiportSwitch" or len(d.src[n])-1 != 1024):
        return BOTH
    message = "engine c: block %s: %s; use engine auto or python" % (n, CAUSE[tag])
    return python_only(rule, "design.blocks." + n, why, message)


def classify(request):
    verify_pin()
    try:
        if not isinstance(request, dict):
            return BOTH
        q = deepcopy(request)
        G.check_request_fields(q, ("design","inputs","hw","nsteps","engine","outputs","stop_time","diagnostics","cost","detail"))
        if (q.get("engine", "auto") not in ("auto","c","python") or q.get("detail", "full") != "full"
                or any(type(q.get(k, False)) is not bool for k in ("cost","diagnostics"))
                or "nsteps" in q and type(q["nsteps"]) is not int):
            return BOTH
        import recorded_restore
        if recorded_restore.match(dict(q, engine="python")) is not None:   # the whole design is a listed one
            return python_only("recorded-design", "engine", "a listed design (whole-design match)",
                               recorded_restore.C_MESSAGE, "UNSUPPORTED")
        G._check_hw(q.get("hw"))
        design = q["design"]
        G.check_user_design(design)
        if not isinstance(design["lines"], list) or not isinstance(design.get("port_types", []), list):
            return BOTH
        import fxreceipts
        design, receipt, step_error = fxreceipts.prepare(q, design)
        if step_error is not None:
            return BOTH
        if not isinstance(q.get("inputs", {}), dict) or not all(isinstance(v, dict) for v in q.get("inputs", {}).values()):
            return BOTH
        if any(G.fc.table_readings(b["Table"], b["type"]) for _, _, b in G._table_blocks(design)):
            return BOTH  # the release check compares two complete executions for those literals
        design = fxhdl.dlut_entry(q, design)
        q = dict(q, design=design)
        design, _ = CLI["_input_dimensions"](q, design)
        floated = float_selection(q, design, receipt)
        return floated if floated is not None else fixed_selection(q, design)
    except (G.GraphError, F.FloatError, KeyError, ValueError, IndexError, ArithmeticError, TypeError, RecursionError, AttributeError):
        return BOTH


if __name__ == "__main__":
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except ValueError:
            req = None
        print(json.dumps(classify(req), sort_keys=True))
