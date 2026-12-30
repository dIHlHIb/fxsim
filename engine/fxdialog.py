"""Scalar dialog lookups. Also gates the signed origin in the original float path.

Keep the original request intact. The checked, expanded dialog is also the
one used to build the native check, including the library's type defaults.
"""
import math
import re
from fractions import Fraction

import fxfloat as fp
import fxgraph_lib as G
from fxlanes import HOST, RULE, rounding

KINDS = ("Lookup_n-D", "Lookup1D", "Lookup2D")
FLOATS = fp.FLOAT_TYPES
FIRST = "Inherit: Same as first input"
SAME = "Inherit: Same as output"
AXIS = "Inherit: Same as corresponding input"
POINT = "Linear point-slope"
LINEAR = "Simulink:blocks:OnlyExtrapFloatAndHalf"
DUP = "Simulink:blocks:PreLookupNonMonotonicErr"
MERGE = "SimulinkBlock:Foundation:LookupNonMonotonicErrRuntimeParam"
ZERO = "Simulink:Parameters:InvParamSetting Simulink:dialog:ParameterValiditySignFinitenessErrorMessage"
CONSTANT = dict(DataSpecification="Table and breakpoints", TableSource="Dialog",
                UseOneInputPortForAllInputData="off", SupportTunableSize="off",
                SupportTunableTableSize="off", ApplyFullPrecisionForLinearInterpolation="off",
                ApplyAccurateEfficientRounding="off", RemoveProtectionInput="off",
                DiagnosticForOutOfRangeInput="None", LockScale="off", TableMin="[]",
                TableMax="[]", OutMin="[]", OutMax="[]", LookupTableObject="")
DEFAULT = dict(BreakpointsSpecification="Explicit values", IndexSearchMethod="Binary search",
               BeginIndexSearchUsingPreviousIndexResult="off", InterpMethod=POINT,
               ExtrapMethod="Linear", UseLastTableValue="off", InternalRulePriority="Speed",
               InputSameDT="on", RndMeth="Simplest", SaturateOnIntegerOverflow="off",
               FractionDataTypeStr=RULE, IntermediateResultsDataTypeStr=SAME,
               TableDataTypeStr=SAME, OutDataTypeStr=FIRST, SampleTime="-1")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def candidate(q):
    d = q.get("design") if isinstance(q, dict) else None
    blocks = d.get("blocks") if isinstance(d, dict) else None
    if not isinstance(blocks, dict):
        return False
    kinds = [b.get("type") if isinstance(b, dict) else None for b in blocks.values()]
    return any(k in KINDS for k in kinds) and all(k in (*KINDS, "Inport", "Outport") for k in kinds)


def check(ok, key, hint, stop=None):
    if not ok:
        e = G.GraphError("SIMULINK_ERROR" if stop else "UNSUPPORTED", key, f"{key}: {hint}")
        if stop:
            e.more = {"error_id": stop}
        raise e


def expect(b, key, *values):
    check(b.get(key) in values, key, "Use " + " or ".join(map(repr, values)))


def text(t):
    return t if isinstance(t, str) else G._tstr(t)


def dtype(b, key, default, inherited):
    v = b[key]
    if v == default:
        return inherited
    if v in FLOATS:
        return v
    m = re.fullmatch(r"fixdt\( *([01]) *, *([0-9]{1,3}) *, *(-?[0-9]{1,4}) *\)", v)
    integer = re.fullmatch(r"(u?)int(8|16|32|64)", v)
    if integer:
        return int(not integer[1]), int(integer[2]), 0
    t = tuple(map(int, m.groups())) if m else None
    check(t and 1+t[0] <= t[1] <= 64 and abs(t[2]) <= 4096, key,
          f"Use {default!r} or a binary-point type such as fixdt(1,16,8)")
    return t


def numbers(b, key, matrix=False):
    s = b.get(key, "").strip()
    check(s.isascii() and all(c.isprintable() or c=="\t" for c in s), key, "Use a single line of decimal literals")
    hint = "Supply finite decimal literals in brackets, with spaces between columns and ; between rows"
    if s.startswith("[") and s.endswith("]"):
        s = s[1:-1].strip()
    else:
        check(NUMBER.fullmatch(s), key, hint)
    result = []
    for row in s.split(";"):
        items = re.split(r"(?:[ \t]*,[ \t]*|[ \t]+)", row.strip())
        check(all(NUMBER.fullmatch(x) for x in items), key, hint)
        data = list(map(float, items))
        check(all(map(math.isfinite, data)), key, hint)
        check(not result or len(result[0]) == len(data), key, "Make every row the same length")
        result.append(data)
    if matrix:
        return result
    check(len(result) == 1 or len(result[0]) == 1, key, "Supply one vector")
    return result[0] if len(result) == 1 else [r[0] for r in result]


def dialog(block, ts):
    dim = len(ts)
    short = {"Lookup1D": 1, "Lookup2D": 2}.get(block["type"], dim)
    check(dim in (1, 2) and dim == short, "NumberOfTableDimensions",
          f"Wire {short if short in (1,2) else 'one or two'} scalar axis input(s)")
    b = dict(NumberOfTableDimensions=str(dim), **CONSTANT, **DEFAULT)
    fixed = dict(CONSTANT, NumberOfTableDimensions=str(dim))
    axes = [f"BreakpointsForDimension{i+1}" for i in range(dim)]
    allowed = {"type", "Table", "MaximumIndicesForEachDimension"}
    for i, k in enumerate(axes, 1):
        fixed.update({k+"Source": "Dialog", k+"Min": "[]", k+"Max": "[]"})
        b[k+"DataTypeStr"] = AXIS
        allowed.update((k, k+"Spacing", k+"FirstPoint", f"N{i}"))
    b.update(fixed)
    for key, v in block.items():
        if key == "type":
            continue
        check(key in allowed or key in b, key, "Remove this field and use dialog data on the active axes only")
        check(type(v) in (str, int, float), key, "Write the dialog value as text")
        b[key] = str(v).strip()
    for key, value in fixed.items():
        expect(b, key, value)
    for key in ("InputSameDT", "UseLastTableValue", "BeginIndexSearchUsingPreviousIndexResult"):
        expect(b, key, "off", "on")
    if len(set(ts)) > 1:
        expect(b, "InputSameDT", "off")
    expect(b, "BreakpointsSpecification", "Explicit values", "Even spacing")
    expect(b, "IndexSearchMethod", "Binary search", "Linear search", "Evenly spaced points")
    expect(b, "InterpMethod", POINT, "Nearest", "Flat")
    expect(b, "ExtrapMethod", "Clip", "Linear")
    expect(b, "SampleTime", "-1", "1")
    expect(b, "InternalRulePriority", "Speed", "Precision")
    rounding(b)
    out = dtype(b, "OutDataTypeStr", FIRST, ts[0])
    table = dtype(b, "TableDataTypeStr", SAME, out)
    mat = numbers(b, "Table", True)
    if dim == 1 and len(mat) == 1:
        mat = [[v] for v in mat[0]]
    shape = (len(mat), len(mat[0]))[:dim]
    check(min(shape) >= 2 and (dim == 2 or len(mat[0]) == 1), "Table",
          "Supply a vector for one axis or a matrix for two, with at least two cells per axis")
    if "MaximumIndicesForEachDimension" in b:
        check(numbers(b, "MaximumIndicesForEachDimension") == [n-1 for n in shape],
              "MaximumIndicesForEachDimension", "Omit it to use the final indices of Table")
    raw, grids = [], []
    even = b["BreakpointsSpecification"] == "Even spacing"
    native_fixed = not any(t in FLOATS for t in (*ts, out, table))
    for i, (k, n, t) in enumerate(zip(axes, shape, ts), 1):
        if f"N{i}" in b:
            expect(b, f"N{i}", str(n))
        grids.append(dtype(b, k+"DataTypeStr", AXIS, t))
        # Inactive controls can accompany a fully materialized dialog.
        if even:
            start, delta = numbers(b, k+"FirstPoint"), numbers(b, k+"Spacing")
            check(len(start) == 1, k+"FirstPoint", "Write a scalar first point")
            check(len(delta) == 1, k+"Spacing", "Write one positive scalar spacing")
            check(delta[0] > 0, k+"Spacing", "Choose a positive breakpoint quantum", ZERO if native_fixed else None)
            raw.append(([start[0]], delta[0]))
            if k in b:
                check(numbers(b, k) == list(range(n)), k, "Omit the inactive vector for Even spacing")
        else:
            z = numbers(b, k)
            check(len(z) == n, k, f"Supply {n} breakpoints to match Table")
            check(all(x < y for x,y in zip(z,z[1:])), k, "Increase spacing for strictly increasing knots", DUP if native_fixed else None)
            raw.append((z, None))
            for suffix in ("FirstPoint", "Spacing"):
                if k+suffix in b:
                    expect(b, k+suffix, "1")
    return b, out, table, grids, mat, raw


def source(v, name):
    key = "inputs."+name
    check(isinstance(v, dict), key, "Supply scalar typed samples")
    t = v.get("type")
    if t not in FLOATS:
        from fxregion_api import _inputs
        from types import SimpleNamespace
        types, data, _ = _inputs({"inputs": {name:v}}, SimpleNamespace(inports=[name], multirate=False))
        t = types[name]
        check(t != G.BOOL and t[1] <= 64 and abs(t[2]) <= 4096, key, "Use a real binary-point input up to 64 bits")
        return t, data[name]
    field = "hex" if "hex" in v else "vals"
    xs = v.get(field)
    check(set(v) == {"type", field} and isinstance(xs, list), key, "Use type and one list of vals or hex words")
    if field == "hex":
        pattern = re.compile(r"[0-9a-fA-F]{%d}" % (8 if t == "single" else 16))
        check(all(isinstance(x,str) and pattern.fullmatch(x) for x in xs), key+".hex",
              f"Use one {t} IEEE hex word per tick")
        return t, [fp.from_hex(x,t) for x in xs]
    check(all(type(x) in (float,int) and math.isfinite(x) for x in xs), key+".vals",
          "Supply finite numbers or use hex for nonfinite words")
    return t, [fp.to_single(float(x)) if t == "single" else float(x) for x in xs]


def pack(t, xs):
    if t in FLOATS:
        return dict(type=t, vals=[v if math.isfinite(v) else None for v in xs],
                    hex=[fp.bits(v,t) for v in xs])
    return dict(type=text(t), s=t[0], wl=t[1], fl=t[2], ints=xs)


def evaluate(q, max_work):
    G.check_request_fields(q, ("design","inputs","hw","outputs","engine","nsteps","detail",
                               "cost","diagnostics","stop_time"))
    check(q.get("engine","auto") in ("auto","python"), "engine", "Choose auto or python")
    for key in ("cost","diagnostics"):
        check(q.get(key,False) is False, key, "Omit this option for dialog tables")
    hw = q.get("hw", {})
    check(isinstance(hw,dict), "hw", "Omit hw for the Intel target")
    for k,v in hw.items():
        check(k in ("ProdHWDeviceType","FixedStep","ParameterOverflowMsg"), "hw."+k, "Omit this hardware override")
        if k == "ProdHWDeviceType":
            expect(hw, k, HOST)
        elif k == "ParameterOverflowMsg":
            expect(hw, k, "error")
        else:
            check(str(v) in ("1","1.0"), "hw.FixedStep", "Use the unit clock")
    d = q["design"]
    blocks = d["blocks"]
    check(set(d)=={"blocks","lines"} and isinstance(d["lines"],list) and len(blocks)<=G.MAX_BLOCKS,
          "design", "Use blocks and lines within the graph size limit")
    ins, outs = [G.ordered_ports(blocks,k) for k in ("Inport","Outport")]
    wires = {n:{} for n in blocks}
    for line in d["lines"]:
        check(isinstance(line,dict) and set(line)<={"src","dst","sport","dport"} and
              all(isinstance(line.get(k),str) and line[k] in blocks for k in ("src","dst")),
              "design.lines", "Connect existing src and dst blocks")
        x, y = line["src"], line["dst"]
        i, j = line.get("sport",1), line.get("dport",1)
        check(type(i) is int and i==1 and type(j) is int and j in (1,2) and j not in wires[y],
              "design.lines", "Use sport 1 and connect each dport exactly once from 1")
        check(y not in ins and (x in ins if y not in outs else blocks[x]["type"] in KINDS),
              "design.lines", "Wire scalar Inports to lookup axes and lookup results to Outports")
        wires[y][j] = x
    check(isinstance(q.get("inputs"),dict) and set(q["inputs"])==set(ins) and ins,
          "inputs", "Supply one scalar stream per Inport, without lane suffixes")
    signals = {n: source(q["inputs"][n],n) for n in ins}
    length = len(signals[ins[0]][1])
    ticks = q.get("nsteps",length)
    check(all(len(xs)==length for t,xs in signals.values()), "inputs", "Make all streams equally long")
    check(type(ticks) is int and 1<=ticks<=min(length,G.MAX_STEPS) and ticks*len(blocks)<=max_work,
          "nsteps", "Use a positive count within the stream length and graph work limit")
    if "stop_time" in q:
        check("FixedStep" in hw or all(blocks[n].get("SampleTime") in ("1","1.0",1) for n in ins),
              "stop_time", "Write SampleTime=1 on each Inport or use nsteps")
        check("nsteps" not in q and Fraction(str(q["stop_time"])) == ticks-1, "stop_time",
              "Use nsteps alone or the last sample time")
    dialogs = {}
    for n in ins+outs:
        for k in blocks[n]:
            if k not in ("type","Port","SampleTime","PortDimensions","OutDataTypeStr"):
                check(False, f"design.blocks.{n}.{k}", "Omit this port field")
        check(str(blocks[n].get("SampleTime","-1")) in ("-1","1","1.0"), f"design.blocks.{n}.SampleTime",
              "Use one shared period of 1")
        check(str(blocks[n].get("PortDimensions","-1")) in ("-1","1"), f"design.blocks.{n}.PortDimensions",
              "Wire separate scalar inputs and outputs")
    for n, block in blocks.items():
        check(re.fullmatch("[A-Za-z][A-Za-z0-9_]*", n), "design.blocks", "Use simple block names starting with a letter")
        if n in ins or n in outs:
            continue
        try:
            ports = wires[n]
            check(set(ports)==set(range(1,len(ports)+1)), "dport", "Wire axis ports from 1")
            args = [signals[ports[i+1]] for i in range(len(ports))]
            ts = [t for t,xs in args]
            b, out, table, grids, mat, raw = dialog(block, ts)
            dialogs[n] = b
            if any(t in FLOATS for t in (*ts,out,table,*grids)):
                import fxdialog_float as numeric
            else:
                import fxdialog_fixed as numeric
            data = [xs[:ticks] for t,xs in args]
            signals[n] = out, numeric.trace(b,ts,out,table,grids,mat,raw,data)
        except G.GraphError as e:
            e.where = "design.blocks."+n+("."+e.where if e.where else "")
            raise
    for n in ins+outs:
        p = blocks[n]
        if n in outs:
            check(set(wires[n])=={1}, "design.lines", f"Wire one lookup to {n} port 1")
            signals[n] = signals[wires[n][1]]
        expected = text(signals[n][0])
        check(p.get("OutDataTypeStr","Inherit: auto") in ("Inherit: auto",expected),
              f"design.blocks.{n}.OutDataTypeStr", f"Omit it or use {expected}")
    want = q.get("outputs","outports")
    names = outs if want=="outports" else list(signals) if want=="all" else want
    check(isinstance(names,list) and names and all(isinstance(n,str) and n in signals for n in names),
          "outputs", "Wire an Outport or list available block names")
    result = dict(status="ok", compiled_types={n:text(t) for n,(t,_) in signals.items()},
                  compiled_port_types={}, outputs={n:pack(signals[n][0],signals[n][1][:ticks]) for n in names},
                  hw={"ProdHWDeviceType": HOST}, hw_default="ProdHWDeviceType" not in hw,
                  metrics=dict(nsteps=ticks,nblocks=len(blocks),engine="python"))
    return result, dialogs, signals


def answer(q, max_work):
    try:
        result, _, _ = evaluate(q, max_work)
    except (OverflowError, ValueError, ZeroDivisionError) as exc:
        raise G.GraphError("BAD_PARAM","design",f"Use finite literals and a unit clock ({exc})") from exc
    if any(b["type"]=="Outport" for b in q["design"]["blocks"].values()):
        result["export"] = dict(possible=True, format="script",
                                next_step="Run fxexport with mode=script, a model name and a fresh output directory")
    else:
        result["export"] = dict(possible=False,code="UNSUPPORTED",where="design",message="Wire an Outport for script export")
    return result
