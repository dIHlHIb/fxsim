""
import json
import math
import re
from fractions import Fraction

import fxfloat as F

DOUBLE, SINGLE, BOOL = "double", "single", "boolean"
FLOATS = (DOUBLE, SINGLE)
INT_NAMES = {"int8": (1, 8, 0), "uint8": (0, 8, 0), "int16": (1, 16, 0), "uint16": (0, 16, 0), "int32": (1, 32, 0),
             "uint32": (0, 32, 0)}
INHERIT_RULE = "Inherit: Inherit via internal rule"


class FloatError(Exception):
    def __init__(self, code, where, message):
        Exception.__init__(self, message)
        self.code, self.where, self.message = code, where, message


def parse_type(text):
    ""
    t = str(text).strip()
    if t in FLOATS or t == BOOL:
        return t
    if t in INT_NAMES:
        return INT_NAMES[t]
    m = re.match(r"^fixdt\(\s*([01])\s*,\s*(\d+)\s*,\s*(-?\d+)\s*\)$", t)
    if m:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if t.startswith("Inherit"):
        return t
    raise FloatError("UNSUPPORTED", None, "data type %r is not supported with floating-point signals" % t)


def tname(t):
    if t in FLOATS or t == BOOL:
        return t
    return "fixdt(%d,%d,%d)" % t


def to_float(v, t, ft):
    ""
    if t in FLOATS:
        return F.to_single(v) if ft == SINGLE else v
    if t == BOOL:
        return float(v)
    return F.fixed_to_float(v, t[2], ft)


def float_to_fixed(x, t, rnd, sat):
    ""
    s, w, f = t
    if math.isnan(x):
        return 0
    if math.isinf(x):
        if not sat:
            return 0
        lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
        return hi if x > 0 else lo
    return F.float_to_fixed(x, s, w, f, "Zero" if rnd == "Simplest" else rnd, sat)


def convert(v, t, to, rnd="Floor", sat=False):
    ""
    if to in FLOATS:
        return to_float(v, t, to)
    if to == BOOL:
        if t in FLOATS:
            return 0 if (v == 0 or math.isnan(v)) and not math.isnan(v) or v == 0 else 1
        return 1 if v != 0 else 0
    if t in FLOATS:
        return float_to_fixed(v, to, rnd, sat)
    raise FloatError("UNSUPPORTED", None, "fixed-point to fixed-point conversion is not on the float path")


def bits(v, t):
    return F.bits(v, t)


def _const_value(text):
    import fxnum
    v = fxnum.canonical(str(text), "scalar")
    if isinstance(v, fxnum.NumError):
        raise FloatError(v.code, None, v.message)
    return float(str(v))


def out_type(bt, p, ts, where):
    ""
    ot = str(p.get("OutDataTypeStr", INHERIT_RULE)).strip()
    if bt in ("Abs", "UnaryMinus"):
        ot = str(p.get("OutDataTypeStr", "Inherit: Same as input")).strip()
        if ot in ("Inherit: Same as input", INHERIT_RULE):
            return ts[0]
    t = parse_type(ot)
    if not isinstance(t, str) or t in FLOATS or t == BOOL:
        return t
    if t == "Inherit: Same as first input":
        if bt == "Gain":
            raise FloatError("BAD_TYPE", where + ".OutDataTypeStr", "Gain has no output rule 'Inherit: Same as first "
                             "input' (Simulink UdtInvInherit)")
        return ts[0]
    if t in (INHERIT_RULE, "Inherit: Same as input") or (bt == "Switch" and t.startswith("Inherit")):
        data = [ts[0], ts[2]] if bt == "Switch" else ts
        if DOUBLE in data:
            return DOUBLE
        if SINGLE in data:
            return SINGLE
        if bt == "Switch" and len(ts) == 3 and ts[1] == DOUBLE and isinstance(ts[0], tuple) and ts[0] == ts[2]:


            return ts[0]
        raise FloatError("UNSUPPORTED", where, "%s with no floating-point input is not on the float path" % bt)
    raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "%s output rule %r with floating-point signals is "
                     "not recorded" % (bt, ot))


def _arith(vals, ts, ops, to, op_fn, rnd, sat, guard=None):
    ""


    work = DOUBLE if (to not in FLOATS or DOUBLE in ts) else to




    swap = SINGLE in ts and DOUBLE in ts
    acc = None
    for v, t, o in zip(vals, ts, ops):
        x = to_float(v, t, work)
        if acc is None:
            acc = op_fn(None, x, o, work)
        elif swap and o in "+*":
            acc = op_fn(x, acc, o, work)
        else:
            acc = op_fn(acc, x, o, work)
    if to in FLOATS:
        return F.to_single(acc) if to == SINGLE else acc
    if guard is not None:
        _cdx_guard(acc, to, sat, guard)
    return float_to_fixed(acc, to, rnd, sat)


def canon_nan(x):
    ""
    return math.nan if math.isnan(x) else x


def _sum_op(acc, x, o, t):
    if acc is None:
        return x if o == "+" else F.neg(x)
    return F.add(acc, x, t) if o == "+" else F.sub(acc, x, t)


def _prod_op(acc, x, o, t):
    if acc is None:
        return x if o == "*" else F.div(1.0, x, t)
    return F.mul(acc, x, t) if o == "*" else F.div(acc, x, t)


def simulate(design, inputs, nsteps, record=()):
    ""
    import fxgraph_lib as G

    blocks = dict(design["blocks"])
    for name in inputs:
        if name in blocks and blocks[name].get("type") != "Inport":
            raise FloatError("BAD_INPUT", "inputs." + name, "an external source cannot replace a model block")
        blocks.setdefault(name, {"type": "Inport"})
    for name, b in blocks.items():
        if b.get("type") == "Inport" and name not in inputs:
            raise FloatError("BAD_INPUT", "inputs." + name, "missing external source")
    design = dict(design, blocks=blocks)
    try:
        G.check_user_design(design)
    except G.GraphError as e:
        raise FloatError(e.code, e.where, e.message)
    hw = {"ProdHWDeviceType": "ASIC/FPGA"} if _HW.get("asic") else None
    error = entry_check(design, hw)
    if error:
        raise error
    outs, types = _simulate(design, inputs, nsteps, record)
    _check_port_types(design, types)
    return outs, types


def _check_port_types(design, types):
    ""
    for i, port in enumerate(design.get("port_types") or []):
        where = str(port.get("where", "design.port_types[%d]" % i))
        try:
            declared = parse_type(port["type"])
        except FloatError as e:
            raise FloatError(e.code, where, e.message)
        if isinstance(declared, str) and declared.startswith("Inherit"):
            raise FloatError("UNSUPPORTED", where, "an explicit port type is required")
        got = types[port["block"]]
        if got != declared:
            raise FloatError("TYPE_MISMATCH", where, "the port declares %s but its signal compiles to %s"
                             % (port["type"], tname(got)))


def _simulate(design, inputs, nsteps, record=()):
    design = _lower_pl(design)
    blocks, lines = design["blocks"], design["lines"]
    src = {n: {} for n in blocks}
    for ln in lines:
        src[ln["dst"]][int(ln.get("dport", 1))] = ln["src"]
    dests = {n: [ln["dst"] for ln in lines if ln["src"] == n] for n in blocks}
    sts = {str(blocks[n].get("SampleTime", "-1")).strip() for n in inputs if n in blocks}
    sts = {"1" if x == "-1" else x for x in sts} or {"1"}
    _HW["period"] = sts.pop() if len(sts) == 1 else None
    if _has_loop(blocks, src):
        return _simulate_loop(design, inputs, nsteps, record, src, dests)
    types, vals, done = {}, {}, set()
    for n, (t, v) in inputs.items():
        types[n], vals[n] = t, v
        done.add(n)
    order = []
    pending = [n for n in blocks if n not in done]
    while pending:
        progress = False
        for n in list(pending):
            ins = [src[n][k] for k in sorted(src[n])]
            if all(i in done for i in ins):
                order.append(n)
                done.add(n)
                pending.remove(n)
                progress = True
                b = blocks[n]
                bt, where = b["type"], "design.blocks." + n
                ts = [types[i] for i in ins]
                xs = [vals[i] for i in ins]
                b = dict(lib_defaults(b["type"]), **b)
                bp = _backprop(n, b, blocks, dests[n], where, lines)
                types[n], vals[n] = _block(bt, dict(b, OutDataTypeStr=bp) if bp else b, ts, xs, nsteps, where)
        if not progress:
            raise FloatError("UNSUPPORTED", "design", "a feedback loop with floating-point signals is not recorded")
    outs = {n: (types[n], vals[n]) for n in blocks if blocks[n]["type"] == "Outport" or n in (record or ())}
    return outs, types


BACKPROP = "Inherit: Inherit via back propagation"


def _has_loop(blocks, src):
    ""
    indeg = {n: 0 for n in blocks}
    outs = {n: [] for n in blocks}
    for n in blocks:
        for m in src.get(n, {}).values():
            if m in blocks:
                indeg[n] += 1
                outs[m].append(n)
    ready = [n for n in blocks if indeg[n] == 0]
    seen = 0
    while ready:
        m = ready.pop()
        seen += 1
        for n in outs[m]:
            indeg[n] -= 1
            if indeg[n] == 0:
                ready.append(n)
    return seen < len(blocks)


def _loop_members(d, src, dests):
    ""
    def reach(start, nxt):
        got, todo = set(), [start]
        while todo:
            x = todo.pop()
            for y in nxt(x):
                if y not in got:
                    got.add(y)
                    todo.append(y)
        return got
    return reach(d, lambda x: dests.get(x, [])) & reach(d, lambda x: list(src.get(x, {}).values()))


LOOP_CUT = ("UnitDelay",)


def _simulate_loop(design, inputs, nsteps, record, src, dests):
    ""
    blocks = design["blocks"]
    cut = [n for n in blocks if blocks[n]["type"] in LOOP_CUT]
    src_c = {n: ({} if n in cut else src[n]) for n in blocks}
    if _has_loop(blocks, src_c):
        raise FloatError("UNSUPPORTED", "design", "a feedback loop with floating-point signals is recorded only "
                         "through a Unit Delay (recorded set cd2 / cs2)")
    for n, b in blocks.items():
        if b["type"] in ("Delay", "DiscreteIntegrator", "DiscreteFir") or b["type"] in LOOKUPS + (
                "Prelookup", "PrelookupF", "InterpolationUsingPrelookup"):
            raise FloatError("UNSUPPORTED", "design.blocks." + n, "a %s in a design with a feedback loop on "
                             "floating-point signals is not recorded (the recorded loops: a Sum and a Unit Delay)"
                             % b["type"])
    order, done = [], set(inputs) | set(cut)
    pending = [n for n in blocks if n not in done]
    while pending:
        n = next(x for x in pending if all(i in done for i in src_c[x].values()))
        order.append(n)
        done.add(n)
        pending.remove(n)

    def run(dtypes, n_):
        types = {n: t for n, (t, _v) in inputs.items()}
        types.update(dtypes)
        vals = {n: list(v[:n_]) for n, (_t, v) in inputs.items()}
        state, ic = {}, {}
        for d in cut:
            b = dict(lib_defaults("UnitDelay"), **blocks[d])
            t_, v_ = _block("UnitDelay", b, [dtypes[d]], [[]], 1, "design.blocks." + d)
            ic[d] = v_[0]
            state[d] = v_[0]
            vals[d] = []
        for n in order:
            vals[n] = []
        for k in range(n_):
            for d in cut:
                vals[d].append(state[d])
            for n in order:
                b = blocks[n]
                bt, where = b["type"], "design.blocks." + n
                ins = [src[n][p] for p in sorted(src[n])]
                b = dict(lib_defaults(bt), **b)
                bp = _backprop(n, b, blocks, dests[n], where, design["lines"])
                t_, v_ = _block(bt, dict(b, OutDataTypeStr=bp) if bp else b, [types[i] for i in ins],
                                [[vals[i][k]] for i in ins], 1, where)
                types[n] = t_
                vals[n].append(v_[0])
            for d in cut:
                (i,) = [src[d][p] for p in sorted(src[d])]
                if types[i] != dtypes[d]:
                    return None
                state[d] = vals[i][k]
        return types, vals
    found = None
    for combo in __import__("itertools").product((SINGLE, DOUBLE), repeat=len(cut)):
        r_ = run(dict(zip(cut, combo)), 1)
        if r_ is not None:
            found = dict(zip(cut, combo))
            break
    if found is None:
        raise FloatError("UNSUPPORTED", "design", "a feedback loop whose Unit Delay is not of one floating-point type "
                         "around the loop is not on the float path")
    types, vals = run(found, nsteps)
    for d in cut:
        for n in sorted(_loop_members(d, src, dests)):
            ins_t = [types[i] for i in src[n].values()]
            if types[n] == found[d] == DOUBLE and blocks[n]["type"] == "Sum" and\
                    _fp3_sum_loop(design, n, types) is None:
                continue
            if types[n] != found[d] or any(t != found[d] for t in ins_t):


                raise FloatError("UNSUPPORTED", "design.blocks." + n, "a feedback loop on floating-point signals is "
                                 "recorded with every signal into and around it of one type (%s here); %s %s has %s%s"
                                 % (found[d], blocks[n]["type"], n, ", ".join(tname(t) for t in ins_t + [types[n]]),
                                    ("; the one recorded loop with a fixed-point operand is not this one: " +
                                     _fp3_sum_loop(design, n, types)) if blocks[n]["type"] == "Sum" and
                                    types[n] == found[d] == DOUBLE else ""))
    outs = {n: (types[n], vals[n]) for n in blocks if blocks[n]["type"] == "Outport" or n in (record or ())}
    return outs, types


def _bp_switch_ctl_chain(n, blocks, lines):
    ""
    b = blocks.get(n) or {}
    if b.get("type") == "Constant":
        if str(b.get("OutDataTypeStr", "")).strip() != BACKPROP:
            return None
    elif b.get("type") == "DataTypeConversion":
        if str(b.get("OutDataTypeStr", BACKPROP)).strip() != BACKPROP:
            return None
    else:
        return None

    def outs(x):
        return [(ln["dst"], int(ln.get("dport", 1))) for ln in lines if ln["src"] == x]

    def ins(x):
        return [ln for ln in lines if ln["dst"] == x]
    o = outs(n)
    if len(o) != 1 or o[0][1] != 2:
        return None
    m = o[0][0]
    bm = blocks.get(m) or {}
    if bm.get("type") not in ("Sum", "MinMax") or len(ins(m)) != 2 or\
            str(bm.get("OutDataTypeStr", INHERIT_RULE)).strip() != INHERIT_RULE:
        return None
    chain = [n, m]
    x = m
    for _hop in range(2):
        o = outs(x)
        if len(o) != 1:
            return None
        d, port = o[0]
        bd = blocks.get(d) or {}
        if bd.get("type") == "Switch":
            return chain + [d] if port == 2 else None
        if _hop == 1 or bd.get("type") not in ("UnitDelay", "Abs", "Saturation", "UnaryMinus") or\
                not str(bd.get("OutDataTypeStr", "Inherit: Same as input")).strip().startswith("Inherit"):
            return None
        chain.append(d)
        x = d
    return None


def _bp_lut_double_dest(d):
    ""
    if d["type"] == "UnitDelay":
        return True
    return d["type"] in ("Gain", "Sum") and str(d.get("OutDataTypeStr", INHERIT_RULE)).strip() == INHERIT_RULE


def _backprop(n, b, blocks, dst, where, lines=None):
    ""
    if str(b.get("OutDataTypeStr", "")).strip() != BACKPROP and not (
            b["type"] == "DataTypeConversion" and "OutDataTypeStr" not in b):
        return None
    if b["type"] == "Lookup1D" and dst and all(
            (blocks[d]["type"] == "Outport" and str(blocks[d].get("OutDataTypeStr", "Inherit: auto")).strip() in
             ("Inherit: auto", BACKPROP)) or
            (blocks[d]["type"] == "DataTypeConversion" and str(blocks[d].get("OutDataTypeStr", "")).strip().startswith(
                "fixdt(")) for d in dst):



        return "double"
    if b["type"] == "Lookup1D" and len(dst) == 1 and _bp_lut_double_dest(blocks[dst[0]]):




        return "double"
    if b["type"] == "Lookup2D" and dst and all(
            blocks[d]["type"] == "Outport" and str(blocks[d].get("OutDataTypeStr", "Inherit: auto")).strip() in
            ("Inherit: auto", BACKPROP) for d in dst):


        return "double"
    if b["type"] == "LookupND" and len(dst) == 1 and blocks[dst[0]]["type"] == "Outport" and\
            str(blocks[dst[0]].get("OutDataTypeStr", "Inherit: auto")).strip() in ("Inherit: auto", BACKPROP) and\
            str(b.get("InputSameDT", "on")).strip() == "off" and\
            str(b.get("NumberOfTableDimensions", "")).strip() == "3":



        return "double"
    if b["type"] == "InterpolationUsingPrelookup" and dst and all(
            blocks[d]["type"] == "Outport" and str(blocks[d].get("OutDataTypeStr", "Inherit: auto")).strip() in
            ("Inherit: auto", BACKPROP) for d in dst):


        return "double"
    if lines is not None and _bp_switch_ctl_chain(n, blocks, lines):
        return "double"
    if not dst or any(blocks[d]["type"] != "Outport" for d in dst):
        raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "back propagation on the float path is recorded "
                         "into Outports only")
    typed = sorted({str(blocks[d].get("OutDataTypeStr", "Inherit: auto")).strip() for d in dst} -
                   {"Inherit: auto", BACKPROP})
    if len(typed) > 1:
        raise FloatError("UNSUPPORTED", where, "back propagation into Outports of different types is not recorded")
    if typed:
        return typed[0]
    if b["type"] in ("Constant", "DataTypeConversion"):
        return "double"
    raise FloatError("UNSUPPORTED", where, "%s back-propagated into an untyped Outport takes its input's type "
                     "(fixed-point path)" % b["type"])




_HW = {"asic": False, "pom": "error", "notes": None}


class CompileError(FloatError):
    ""


def _q_gain(K, t, where):
    ""
    import fxgraph_lib as _G
    try:
        _G._param_overflow(K, t, where + ".Gain", "Gain %s: Gain in ParamDataTypeStr" % where.split(".")[-1],
                           mode=_HW["pom"], notes=_HW["notes"])
    except _G.GraphError as e:
        raise CompileError(e.code, e.where, e.message)
    return _G.fc._quant_param(K, t[0], t[1], t[2])


def _same_dt(bt, b, ts, where):
    ""
    import fxgraph_lib as _G
    if bt not in ("Sum", "Product", "MinMax", "Switch", "RelationalOperator"):
        return
    data = [t for k, t in enumerate(ts) if not (bt == "Switch" and k == 1)]
    if len({tname(t) for t in data}) < 2:
        return
    if str(b.get("InputSameDT", _G.INPUT_SAME_DT_DEFAULT[bt])).strip() == "on":
        raise CompileError("PORT_TYPE_INVALID", where, "InputSameDT is on but the data inputs have different types %s "
                           "(Simulink rejects the model: InputPortDataTypeMismatch)" % ", ".join(tname(t) for t in data))
PL_F = "\x1df"


def _lower_pl(design):
    ""
    if not any(isinstance(b, dict) and b.get("type") == "Prelookup" for b in design.get("blocks", {}).values()):
        return design
    import fxgraph_lib as _G
    blocks, lines = _G._lower_prelookup(design["blocks"], design["lines"])
    return dict(design, blocks=blocks, lines=lines)


def _prelookup_kf(b, t, v):
    ""
    import fxgraph_lib as _G
    s_, w_, f_ = t
    n = int(v) & ((1 << w_) - 1)
    case = {"params": b, "ins": [{"s": s_, "wl": w_, "fl": f_, "bin": format(n, "0%db" % w_)}],
            "hw": {"ProdHWDeviceType": "ASIC/FPGA->ASIC/FPGA"} if _HW["asic"] else None}
    return _G.fc._prelookup_kf(case)


REL_OPS = {"==": lambda a, c: a == c, "~=": lambda a, c: a != c, "<": lambda a, c: a < c,
           "<=": lambda a, c: a <= c, ">": lambda a, c: a > c, ">=": lambda a, c: a >= c}
LOGIC_OPS = {"AND": lambda r: 1 if all(r) else 0, "OR": lambda r: 1 if any(r) else 0,
             "NAND": lambda r: 0 if all(r) else 1, "NOR": lambda r: 0 if any(r) else 1,
             "XOR": lambda r: sum(1 for x in r if x) % 2}


PROTO_LIB = {
    "Saturation": {"OutputSaturationStatus": "off", "LinearizeAsGain": "on", "ZeroCross": "on", "SampleTime": "-1",
                   "OutMin": "[]", "OutMax": "[]", "LockScale": "off", "RndMeth": "Floor"},
    "RelationalOperator": {"InputSameDT": "off", "ZeroCross": "on", "SampleTime": "-1", "RndMeth": "Simplest",
                           "OutDataTypeStr": "boolean"},
    "LogicalOperator": {"SampleTime": "-1", "AllPortsSameDT": "on", "OutDataTypeStr": "boolean"},
    "DiscreteIntegrator": {"IntegratorMethod": "Integration: Forward Euler", "ExternalReset": "none",
                           "InitialConditionSource": "internal", "InitialConditionSetting": "Auto",
                           "OutMin": "[]", "OutMax": "[]", "OutDataTypeStr": INHERIT_RULE, "LockScale": "off",
                           "RndMeth": "Floor", "SaturateOnIntegerOverflow": "off", "ShowSaturationPort": "off",
                           "ShowStatePort": "off", "IgnoreLimit": "off", "StateName": "",
                           "StateMustResolveToSignalObject": "off", "StateStorageClass": "Auto",
                           "RTWStateStorageTypeQualifier": "", "LimitOutput": "off",
                           "UpperSaturationLimit": "inf", "LowerSaturationLimit": "-inf", "SampleTime": "-1"},
    "DiscreteFir": {"CoefSource": "Dialog parameters", "FilterStructure": "Direct form",
                    "InputProcessing": "Elements as channels (sample based)", "ExternalReset": "None",
                    "ShowEnablePort": "off", "InitialStates": "0", "SampleTime": "-1", "CoefMin": "[]", "CoefMax": "[]",
                    "OutMin": "[]", "OutMax": "[]", "TapSumDataTypeStr": INHERIT_RULE,
                    "CoefDataTypeStr": "Inherit: Same word length as input", "ProductDataTypeStr": INHERIT_RULE,
                    "AccumDataTypeStr": INHERIT_RULE, "StateDataTypeStr": "Inherit: Same as accumulator",
                    "OutDataTypeStr": "Inherit: Same as input", "LockScale": "off", "RndMeth": "Floor",
                    "SaturateOnIntegerOverflow": "off", "StateName": "", "StateMustResolveToSignalObject": "off",
                    "StateStorageClass": "Auto", "RTWStateStorageTypeQualifier": ""}}


def _lock_params(bt, b, where, free):
    ""
    dflt = dict(lib_defaults(bt), **PROTO_LIB.get(bt, {}))
    for k in sorted(b):
        if k == "type" or k in free:
            continue
        v = str(b[k]).strip()
        if k in dflt and v == str(dflt[k]).strip():
            continue
        raise FloatError("UNSUPPORTED", where + "." + k, "%s on floating-point signals is recorded with %s %s only "
                         "(the library default); %r is not recorded" % (bt, k, dflt.get(k, "left out"), v))


def _period(b, where):
    ""
    base = _HW.get("period", "1")
    st = str(b.get("SampleTime", "-1")).strip()
    if st == "-1":
        if base is None:
            raise FloatError("UNSUPPORTED", where, "Inports at different sample times: not on the float path")
        return base
    if base is not None and st != base:
        raise FloatError("UNSUPPORTED", where + ".SampleTime", "the block at %s and its Inports at %s: a multirate "
                         "design is not on the float path" % (st, base))
    return st




DTI_TUPLES = {(DOUBLE, "off", "1"), (DOUBLE, "on", "1"), (DOUBLE, "off", "0.1"), (SINGLE, "off", "1")}


def _dti_float(b, ts, xs, where):
    ""
    t = ts[0]
    _lock_params("DiscreteIntegrator", b, where, ("gainval", "InitialCondition", "LimitOutput", "UpperSaturationLimit",
                                                 "LowerSaturationLimit", "SampleTime"))
    lim = str(b.get("LimitOutput", "off")).strip()
    T = _period(b, where)
    if (t, lim, T) not in DTI_TUPLES:
        raise FloatError("UNSUPPORTED", where, "Discrete-Time Integrator on a %s signal with LimitOutput %s at period "
                         "%s is not recorded (recorded: %s)" % (t, lim, T, "; ".join(
                             "%s, LimitOutput %s, period %s" % x for x in sorted(DTI_TUPLES))))
    K, ic = _const_value(b.get("gainval", "1.0")), _const_value(b.get("InitialCondition", "0"))
    hi, lo = _const_value(b.get("UpperSaturationLimit", "inf")), _const_value(b.get("LowerSaturationLimit", "-inf"))
    if not (math.isfinite(K) and math.isfinite(ic)) or (lim == "on" and not (math.isfinite(hi) and math.isfinite(lo)
                                                                            and lo < hi and lo <= ic <= hi)):
        raise FloatError("UNSUPPORTED", where, "Discrete-Time Integrator on floating-point signals: a finite gain and "
                         "initial condition (with LimitOutput: finite limits, the initial condition inside) only")

    def r(v):
        return F.to_single(v) if t == SINGLE else v
    kt = F.mul(r(K), r(float(Fraction(T))), t)
    hi, lo = r(hi), r(lo)
    x, out = r(ic), []
    for u in xs[0]:
        out.append(x)
        x = F.add(F.mul(kt, u, t), x, t)
        if lim == "on" and not math.isnan(x):
            x = lo if x < lo else hi if x > hi else x
    return t, out


FIR_TAPS = {DOUBLE: 3, SINGLE: 4}


def _fir_float(b, ts, xs, where):
    ""
    t = ts[0]
    _lock_params("DiscreteFir", b, where, ("Coefficients",))
    try:
        import fxnum
        cs = fxnum.canonical(str(b.get("Coefficients", "[0.5 0.5]")), "vector")
        if isinstance(cs, fxnum.NumError):
            raise ValueError(cs.message)
        cs = [float(x) for x in re.split(r"[\s,;]+", str(cs).strip().strip("[]")) if x]
    except (ValueError, TypeError):
        raise FloatError("UNSUPPORTED", where + ".Coefficients", "the coefficients must be a numeric vector")
    if len(cs) != FIR_TAPS[t] or not all(math.isfinite(c) for c in cs):
        raise FloatError("UNSUPPORTED", where + ".Coefficients", "Discrete FIR Filter on a %s signal is recorded with "
                         "%d finite coefficients only (recorded set)" % (t, FIR_TAPS[t]))
    cs = [F.to_single(c) if t == SINGLE else c for c in cs]
    u, out = list(xs[0]), []
    for n in range(len(u)):
        acc = None
        for j, c in enumerate(cs):
            p = F.mul(c, u[n - j] if n - j >= 0 else 0.0, t)
            acc = p if acc is None else F.add(p, acc, t)
        out.append(acc)
    return t, out


def _block(bt, b, ts, xs, nsteps, where):
    rnd = str(b.get("RndMeth", "Floor"))
    sat = str(b.get("SaturateOnIntegerOverflow", "off")) == "on"
    if bt in ("Prelookup", "PrelookupF"):
        t = ts[0]
        if not isinstance(t, tuple):
            raise FloatError("UNSUPPORTED", where, "a Prelookup on a %s signal is not on the float path" % tname(t))
        try:
            kfs = [_prelookup_kf(b, t, v) for v in xs[0]] or [_prelookup_kf(b, t, 0)]
        except ValueError as e:
            raise FloatError("UNSUPPORTED", where, str(e))
        if bt == "Prelookup":
            return (0, 32, 0), [k for k, _f, _t in kfs][:len(xs[0])]
        return tuple(kfs[0][2]), [f for _k, f, _t in kfs][:len(xs[0])]
    if bt == "InterpolationUsingPrelookup":
        return _interp_pl_double(b, ts, xs, where)
    if bt == "Outport":
        ot = str(b.get("OutDataTypeStr", "Inherit: auto")).strip()
        if ot not in ("Inherit: auto", "Inherit: Inherit via back propagation"):
            t = parse_type(ot)
            if t != ts[0]:
                raise FloatError("PORT_TYPE_INVALID", where, "Outport typed %s on a %s signal" % (tname(t), tname(ts[0])))
        return ts[0], xs[0]
    if bt == "Constant":
        v = _const_value(b.get("Value", "1"))
        ot = str(b.get("OutDataTypeStr", "Inherit: Inherit from 'Constant value'")).strip()
        t = DOUBLE if ot in ("Inherit: Inherit from 'Constant value'", "Inherit: Inherit via back propagation")\
            else parse_type(ot)
        if t in FLOATS:
            return t, [F.to_single(v) if t == SINGLE else v] * nsteps
        if isinstance(t, tuple) and where.split(".")[-1] in (_HW.get("bpk") or ()):

            return t, [_q_param(v, t, where + ".Value")] * nsteps
        raise FloatError("UNSUPPORTED", where, "a fixed-point Constant is not on the float path")
    if bt == "DataTypeConversion":
        ot = str(b.get("OutDataTypeStr", "Inherit: Inherit via back propagation")).strip()
        t = DOUBLE if ot == "Inherit: Inherit via back propagation" else parse_type(ot)
        if isinstance(t, str) and t.startswith("Inherit"):
            raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "DTC output rule %r is not recorded" % ot)
        si = str(b.get("ConvertRealWorld", "Real World Value (RWV)")).startswith("Stored")
        out = []
        for v in xs[0]:
            if si:
                out.append(_convert_si(v, ts[0], t, rnd, sat))
            else:
                out.append(_convert(v, ts[0], t, rnd, sat))
        return t, out
    if bt == "Gain":
        to = out_type(bt, b, ts, where)
        K = _const_value(b.get("Gain", "1"))
        pt = str(b.get("ParamDataTypeStr", INHERIT_RULE)).strip()
        work = DOUBLE if (to not in FLOATS or ts[0] == DOUBLE) else to
        if isinstance(ts[0], tuple) and str(b.get("OutDataTypeStr", "")).strip() == DOUBLE and pt == INHERIT_RULE:




            t_, n_ = gdo_param(K, ts[0], where)
            import fxgraph_lib as _G
            _G._param_note(K, t_, where + ".Gain", _HW["notes"])
            Kp = float(Fraction(n_) / (Fraction(2) ** t_[2]))
            return to, [F.mul(to_float(v, ts[0], DOUBLE), Kp, DOUBLE) for v in xs[0]]
        Kp = to_float(K, DOUBLE, work) if pt.startswith("Inherit") else to_float(K, DOUBLE, parse_type(pt))\
            if parse_type(pt) in FLOATS else None
        if Kp is None and ts[0] == DOUBLE and work == DOUBLE and isinstance(parse_type(pt), tuple):




            t_ = parse_type(pt)
            Kp = float(Fraction(_q_gain(K, t_, where)) / (Fraction(2) ** t_[2]))
        if Kp is None:
            raise FloatError("UNSUPPORTED", where + ".ParamDataTypeStr", "a fixed-point gain parameter with "
                             "floating-point signals is not recorded")
        out = []
        for v in xs[0]:
            y = F.mul(to_float(v, ts[0], work), Kp, work)
            out.append((F.to_single(y) if to == SINGLE else y) if to in FLOATS else
                       float_to_fixed(y, to, rnd, sat))
        return to, out
    _same_dt(bt, b, ts, where)
    if bt in ("Sum", "Product"):
        to = out_type(bt, b, ts, where)
        ops = str(b.get("Inputs", "++" if bt == "Sum" else "**")).replace("|", "").strip()
        if ops.isdigit():
            ops = ("+" if bt == "Sum" else "*") * int(ops)
        if bt == "Product" and any(o == "/" and t not in FLOATS for o, t in zip(ops, ts)):


            raise FloatError("UNSUPPORTED", where, "Product dividing by a fixed-point input on the float path is not "
                             "settled by the recordings; convert the divisor to double first")
        fn = _sum_op if bt == "Sum" else _prod_op
        g_ = (_HW.get("cdx_guard") or {}).get(where)
        out = []
        for k in range(nsteps):
            try:
                out.append(_arith([x[k] for x in xs], ts, ops, to, fn, rnd, sat, g_))
            except FloatError as e:
                raise FloatError(e.code, where, "at step %d: %s" % (k, e.message))
        return to, out
    if bt in ("Abs", "UnaryMinus"):
        to = out_type(bt, b, ts, where)
        out = []
        for v in xs[0]:
            x = to_float(v, ts[0], to) if to in FLOATS else None
            if x is None:
                raise FloatError("UNSUPPORTED", where, "%s into a fixed-point type on the float path" % bt)

            out.append(math.fabs(x) if bt == "Abs" else F.neg(x))
        return to, out
    if bt == "MinMax":
        to = out_type(bt, b, ts, where)
        fn = str(b.get("Function", "min"))
        out = []
        work = to if to in FLOATS else DOUBLE
        g_ = (_HW.get("cdx_guard") or {}).get(where) if to not in FLOATS else None
        mixed_ = len({t for t in ts if t in FLOATS}) > 1
        for k in range(nsteps):
            cand = [to_float(x[k], t, work) for x, t in zip(xs, ts)]
            if mixed_ and any(c == 0 for c in cand) and\
                    len({math.copysign(1.0, c) for c in cand if c == 0 and not math.isnan(c)}) > 1:




                raise FloatError("UNSUPPORTED", where, "at step %d: a +0 / -0 tie between inputs of mixed double / "
                                 "single classes in a MinMax is not determined by the recordings" % k)
            best = cand[0]
            for c in cand[1:]:


                if math.isnan(best) or ((c <= best) if fn == "min" else (c >= best)):
                    best = c
            if to not in FLOATS:


                if g_ is not None:
                    try:
                        _cdx_guard(best, to, sat, g_)
                    except FloatError as e:
                        raise FloatError(e.code, where, "at step %d: %s" % (k, e.message))
                best = float_to_fixed(best, to, rnd, sat)
            out.append(best)
        return to, out
    if bt == "Switch":
        to = out_type(bt, b, ts, where)
        crit = str(b.get("Criteria", "u2 >= Threshold"))
        th = _const_value(b.get("Threshold", "0"))
        if ts[1] == SINGLE:


            th = F.to_single(th)
        out = []
        for k in range(nsteps):
            c = to_float(xs[1][k], ts[1], DOUBLE)
            take1 = c >= th if crit == "u2 >= Threshold" else c > th if crit == "u2 > Threshold" else c != 0
            j = 0 if take1 else 2


            out.append(to_float(xs[j][k], ts[j], to) if to in FLOATS else xs[j][k] if to == ts[j] else
                       _convert(xs[j][k], ts[j], to, rnd, sat) if ts[j] in FLOATS or ts[j] == BOOL else
                       float_to_fixed(to_float(xs[j][k], ts[j], DOUBLE), to, rnd, sat))
        return to, out
    if bt == "Saturation" and ts and ts[0] in FLOATS:





        ot_ = str(b.get("OutDataTypeStr", "Inherit: Same as input")).strip()
        to_ = ts[0] if ot_ == "Inherit: Same as input" else parse_type(ot_) if ts[0] == DOUBLE else None
        if not isinstance(to_, tuple) and to_ != ts[0]:
            raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "Saturation on a %s signal is recorded with "
                             "the inherited output type%s only" % (ts[0], " or a fixed-point one" if ts[0] == DOUBLE
                                                                    else ""))
        _lock_params(bt, b, where, ("UpperLimit", "LowerLimit", "OutDataTypeStr") +
                     (("RndMeth",) if isinstance(to_, tuple) else ()))
        hi = _const_value(b.get("UpperLimit", "0.5"))
        lo = _const_value(b.get("LowerLimit", "-0.5"))
        if any(math.isnan(v) or math.isinf(v) for v in (lo, hi)) or lo > hi:
            raise FloatError("UNSUPPORTED", where, "Saturation on a %s signal: finite limits with LowerLimit <= "
                             "UpperLimit only" % ts[0])
        if ts[0] == SINGLE:
            hi, lo = F.to_single(hi), F.to_single(lo)
        clamp = [x if math.isnan(x) else lo if x < lo else hi if x > hi else x for x in xs[0]]
        if isinstance(to_, tuple):


            s_, w_, f_ = to_
            rlo, rhi = (-(2.0 ** (w_ - 1 - f_)), 2.0 ** (w_ - 1 - f_)) if s_ else (0.0, 2.0 ** (w_ - f_))
            if not (rlo <= lo and hi < rhi):
                raise FloatError("UNSUPPORTED", where, "Saturation into %s: limits outside the output's range are not "
                                 "recorded" % tname(to_))
            if any(math.isnan(x) or math.isinf(x) for x in clamp):
                raise FloatError("UNSUPPORTED", where, "Saturation into %s of a non-finite double is not recorded"
                                 % tname(to_))
            return to_, [float_to_fixed(x, to_, str(b.get("RndMeth", "Floor")).strip(), True) for x in clamp]
        return ts[0], clamp
    if bt == "RelationalOperator" and ts and all(t in FLOATS for t in ts) and len(ts) == 2:


        ot = str(b.get("OutDataTypeStr", "boolean")).strip()
        if ot != "boolean":
            raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "Relational Operator on floating-point "
                             "signals is recorded with the boolean output only")
        _lock_params(bt, b, where, ("Operator", "OutDataTypeStr"))
        op = str(b.get("Operator", "<=")).strip()
        fn = REL_OPS.get(op)
        if fn is None:
            raise FloatError("BAD_PARAM", where + ".Operator", "unknown Operator %r" % op)
        return BOOL, [1 if fn(to_float(a, ts[0], DOUBLE), to_float(c, ts[1], DOUBLE)) else 0
                      for a, c in zip(xs[0], xs[1])]
    if bt == "LogicalOperator" and ts and all(t == BOOL for t in ts):

        _lock_params(bt, b, where, ("Operator", "Inputs"))
        op = str(b.get("Operator", "AND")).strip()
        if op not in LOGIC_OPS or len(ts) != int(str(b.get("Inputs", "2")).strip() or 0):
            raise FloatError("UNSUPPORTED", where + ".Operator", "Logical Operator %r with %d inputs is not on the "
                             "float path" % (op, len(ts)))
        return BOOL, [LOGIC_OPS[op](row) for row in zip(*xs)]
    if bt == "DiscreteIntegrator" and ts and ts[0] in FLOATS:
        return _dti_float(b, ts, xs, where)
    if bt == "DiscreteFir" and ts and ts[0] in FLOATS:
        return _fir_float(b, ts, xs, where)
    if bt in LOOKUPS:
        return _lookup(bt, b, ts, xs, nsteps, where)
    if bt == "Delay" and str(b.get("DelayLengthSource", "Dialog")).strip() == "Input port" and len(ts) == 2 and\
            ts[1] in FLOATS:
        return _delay_float_length(b, ts, xs, where)
    if bt in ("UnitDelay", "Delay") and ts and ts[0] in FLOATS:


        extra = sorted(k for k in b if k not in ("type", "InitialCondition", "DelayLength") and
                       str(b[k]).strip() != str(lib_defaults(bt).get(k, "\x00")).strip())





        L = 1 if bt == "UnitDelay" else str(b.get("DelayLength", "2")).strip()
        lens = ("2", "3") if ts[0] == DOUBLE else ("3",)
        if extra or (bt == "Delay" and L not in lens):
            raise FloatError("UNSUPPORTED", where, "%s on a %s signal is recorded with InitialCondition%s only "
                             "(recorded set, recorded set, recorded set)"
                             % (bt, ts[0], "" if bt == "UnitDelay" else " and DelayLength " + " or ".join(lens)))
        L = int(L)
        ic = _const_value(b.get("InitialCondition", "0"))
        if not isinstance(ic, float) or math.isnan(ic) or math.isinf(ic):
            raise FloatError("UNSUPPORTED", where + ".InitialCondition", "a scalar finite initial condition only")
        if ts[0] == SINGLE:
            ic = F.to_single(ic)
        return ts[0], ([ic] * L + list(xs[0]))[:nsteps]
    raise FloatError("UNSUPPORTED", where, "%s with floating-point signals is not recorded" % bt)












DFL_PARAMS = {"DelayLengthSource": ("Input port",), "DelayLengthUpperLimit": ("8",),
              "DiagnosticForDelayLength": ("None",), "InitialCondition": ("0",), "InitialConditionSource": ("Dialog",),
              "ShowEnablePort": ("off",), "ExternalReset": ("None",), "PreventDirectFeedthrough": ("off",),
              "UseCircularBuffer": ("off",), "InputProcessing": ("Elements as channels (sample based)", "Inherited"),
              "SampleTime": ("-1",), "RemoveDelayLengthCheckInGeneratedCode": ("off",),


              "StateMustResolveToSignalObject": ("off",)}
DFL_IGNORED = ("type", "DelayLength", "StateName", "StateStorageClass",
               "CodeGenStateStorageTypeQualifier")


def _dfl_shape_why(b, ts):
    ""
    t0 = ts[0]
    if not (isinstance(t0, tuple) and t0[0] == 1 and t0[1] == 16 and 0 <= t0[2] <= 8):
        return "data %s (recorded: int16 and sfix16_En8, signed 16 bits with a fraction of 0 .. 8)" % tname(t0)
    if _HW["asic"]:
        return "ASIC / FPGA hardware (recorded on the host only)"
    if str(b.get("DelayLengthUpperLimit", "100")).strip() != "8":
        return "DelayLengthUpperLimit %r (recorded: 8)" % b.get("DelayLengthUpperLimit", "100")
    for k, v in b.items():
        if k in DFL_IGNORED:
            continue
        ok = DFL_PARAMS.get(k)
        if ok is None or str(v).strip() not in ok:
            return "%s %r (recorded: %s)" % (k, v, " / ".join(ok) if ok else "the library value")
    return None


def _delay_float_length(b, ts, xs, where):
    why = _dfl_shape_why(b, ts)
    if why:
        raise FloatError("UNSUPPORTED", where, "Delay with a %s length port: %s; not supported "
                         "yet" % (tname(ts[1]), why))
    lim = int(str(b.get("DelayLengthUpperLimit")).strip())
    u, ln = xs[0], xs[1]
    out, first = [], None
    for k, x in enumerate(ln):
        if math.isnan(x) or math.isinf(x):
            raise FloatError("UNSUPPORTED", where, "at step %d: Delay length %r from the %s port is not finite: not "
                             "recorded" % (k, x, tname(ts[1])))
        nk = int(math.trunc(x))
        if first is None and nk != x:
            first = (k, x)
        nk = min(max(nk, 0), lim)
        out.append(u[k - nk] if k - nk >= 0 else 0)
    if first is not None and _HW.get("warn") is not None:
        _HW["warn"].append({"block": where.split(".", 2)[2], "id": "SimulinkBlocks:Delay:DelayLengthValueIsNotInteger",
                            "when": "run", "first_step": first[0], "length_value": repr(first[1])})
    return ts[0], out


def _delay_float_length_blocks(design, inputs, asic):
    ""
    blocks, lines = design["blocks"], design["lines"]
    acc = set()
    for n, b in blocks.items():
        if not isinstance(b, dict) or b.get("type") != "Delay" or\
                str(b.get("DelayLengthSource", "Dialog")).strip() != "Input port":
            continue
        srcs = {int(ln.get("dport", 1)): ln["src"] for ln in lines if ln["dst"] == n}
        if set(srcs) != {1, 2} or any((blocks.get(s_) or {}).get("type") != "Inport" for s_ in srcs.values()):
            continue
        if (inputs.get(srcs[2]) or (None,))[0] not in FLOATS or (inputs.get(srcs[1]) or (None,))[0] in FLOATS:
            continue
        outs = [ln for ln in lines if ln["src"] == n]
        if not outs or any((blocks.get(ln["dst"]) or {}).get("type") != "Outport" or
                           str(blocks[ln["dst"]].get("OutDataTypeStr", "Inherit: auto")).strip() != "Inherit: auto"
                           for ln in outs):
            continue
        acc |= {n} | {ln["dst"] for ln in outs}
    return acc



























LOOKUPS = ("Lookup1D", "Lookup2D", "LookupND")
LOOKUP_PS_IT = ("double", "fixdt(1,32,20)", "fixdt(1,40,30)")
LOOKUP_KEY_PARAMS = ("InterpMethod", "ExtrapMethod", "UseLastTableValue", "TableDataTypeStr", "RndMeth",
                     "SaturateOnIntegerOverflow")
LOOKUP_FREE = {"Table", "NumberOfTableDimensions", "InterpMethod", "ExtrapMethod", "UseLastTableValue",
               "TableDataTypeStr", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "SampleTime", "type"} |\
    {"BreakpointsForDimension%d" % k for k in range(1, 31)}
LOOKUP_FIXED = {"BreakpointsSpecification": "Explicit values", "IndexSearchMethod": "Binary search",
                "BeginIndexSearchUsingPreviousIndexResult": "off", "DiagnosticForOutOfRangeInput": "None",
                "RemoveProtectionInput": "off", "ApplyFullPrecisionForLinearInterpolation": "off",
                "IntermediateResultsDataTypeStr": "Inherit: Same as output", "TableSource": "Dialog",
                "DataSpecification": "Table and breakpoints", "UseOneInputPortForAllInputData": "off",
                "SupportTunableTableSize": "off", "TableMin": "[]", "TableMax": "[]", "OutMin": "[]", "OutMax": "[]",
                "LockScale": "off", "InputSameDT": "on"}


def _interp_pl_double(b, ts, xs, where):
    ""
    if str(b.get("OutDataTypeStr", "")).strip() != "double":
        raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "Interpolation Using Prelookup on the float path is "
                         "recorded with a back-propagated (double) output only")
    if str(b.get("NumberOfTableDimensions", "1")).strip() != "1" or len(ts) != 2:
        raise FloatError("UNSUPPORTED", where, "Interpolation Using Prelookup on the float path: 1-D only")
    tk, tf = ts
    if tk != (0, 32, 0) or not isinstance(tf, tuple):
        raise FloatError("UNSUPPORTED", where, "Interpolation Using Prelookup on the float path: inputs from a Prelookup")
    tt = parse_type(str(b.get("TableDataTypeStr", "")))
    if not isinstance(tt, tuple):
        raise FloatError("UNSUPPORTED", where + ".TableDataTypeStr", "a fixed-point table type is required here")
    T = [Fraction(_q_param(v, tt, where + ".Table", tie_up=True)) / Fraction(2) ** tt[2]
         for v in _lookup_nums(b["Table"], where + ".Table")]
    interp = str(b.get("InterpMethod", "Linear point-slope")).strip()
    out = []
    for k, fn in zip(xs[0], xs[1]):
        k = int(k)
        if not 0 <= k < len(T):
            raise FloatError("UNSUPPORTED", where, "index %d outside the table" % k)
        t0, t1 = float(T[k]), float(T[min(k + 1, len(T) - 1)])
        f = float(Fraction(int(fn)) / Fraction(2) ** tf[2])
        if interp == "Linear point-slope":
            out.append(t0 + f * (t1 - t0))
        elif interp == "Flat":
            out.append(t1 if f >= 1 else t0)
        else:
            raise FloatError("UNSUPPORTED", where + ".InterpMethod", "InterpMethod %s is not recorded here" % interp)
    return DOUBLE, out


def _lookup_nums(text, where):
    t = str(text).strip()
    if not (t.startswith("[") and t.endswith("]")) or "[" in t[1:-1] or ";" in t:
        raise FloatError("UNSUPPORTED", where, "%r: on the float path only a bracketed list of numbers is recorded" % t[:60])
    try:
        return [float(v) for v in re.split(r"[\s,]+", t[1:-1].strip()) if v]
    except ValueError:
        raise FloatError("UNSUPPORTED", where, "%r: only numeric literals are taken on the float path" % t[:60])


def _lookup_table(text, nd, where):
    t = str(text).strip()
    if t.startswith("reshape"):
        import fxcore
        try:
            vals, shape = fxcore.lutnd_reshape(t)
        except ValueError as e:
            raise FloatError("UNSUPPORTED" if "written as" in str(e) else "BAD_PARAM", where, str(e))
    elif nd == 1:
        vals = _lookup_nums(text, where)
        shape = [len(vals)]
    else:
        raise FloatError("UNSUPPORTED", where, "an n-D table on the float path is recorded as reshape([...],[...]) only")
    n = 1
    for d in shape:
        n *= d
    if len(shape) != nd or n != len(vals) or any(d < 2 for d in shape):
        raise FloatError("BAD_PARAM", where, "the table's shape %s does not fit %d dimensions" % (shape, nd))
    return vals, shape


def _q_param(v, t, where, tie_up=False):
    ""
    s, w, f = t
    q = Fraction(v) * (Fraction(2) ** f) if f >= 0 else Fraction(v) / (Fraction(2) ** -f)
    fl = q.numerator // q.denominator
    d = q - fl
    n = fl + 1 if d >= Fraction(1, 2) else fl
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    if not lo <= n <= hi:
        raise FloatError("BAD_PARAM", where, "breakpoint %r overflows %s (Simulink stops with fxpParameterOverflow)"
                         % (v, tname(t)))
    return n


def _lk_pre(u, bp, extrap, ultv, r):
    n = len(bp)
    if extrap == "Linear":
        if u <= bp[0]:
            i = 0
        elif u < bp[-1]:
            i = _lk_bs(u, bp)
        else:
            i = n - 2
        return i, r(r(u - bp[i]) / r(bp[i + 1] - bp[i])), False
    if u <= bp[0]:
        return 0, 0.0, False
    if u < bp[-1]:
        i = _lk_bs(u, bp)
        return i, r(r(u - bp[i]) / r(bp[i + 1] - bp[i])), False
    if ultv == "on":
        return n - 1, 0.0, True
    return n - 2, 1.0, False


def _lk_bs(u, bp):
    lo, hi = 0, len(bp) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if u < bp[mid]:
            hi = mid
        else:
            lo = mid
    return lo




PS_SAME_TABLES = ("double", (1, 16, 2), (1, 16, 8))
PS_SAME_RND = ("Floor", "Ceiling", "Nearest", "Zero", "Convergent", "Simplest", "Round")


PS_SAME_ASIC_RND = ("Floor", "Nearest", "Simplest")


def _ps_same_out_outside(bt, ti, tt, to, rnd, extrap, ultv, b, nd):
    ""
    sat_ = str(b.get("SaturateOnIntegerOverflow", "off")).strip()
    nd3_old = nd == 3 and ti == DOUBLE and tt == DOUBLE and to == (1, 16, 6) and rnd == "Simplest" and\
        extrap == "Clip" and sat_ == "off"


    nd3_new = nd == 3 and ti == SINGLE and tt == (1, 16, 8) and to in ((1, 32, 20), (0, 8, 4)) and\
        rnd in ("Floor", "Nearest", "Convergent") and extrap == "Clip" and ultv == "off"
    if bt not in ("Lookup1D", "Lookup2D") and not (nd3_old or nd3_new):


        return "a table of %d dimensions with these types (recorded: 1-D and 2-D; 3-D only double into fixdt(1,16,6) " \
               "with Simplest and saturation off, or single with a fixdt(1,16,8) table into fixdt(1,32,20) / " \
               "fixdt(0,8,4) with Floor / Nearest / Convergent)" % nd
    if tt not in PS_SAME_TABLES:
        return "table type %s (recorded: double, fixdt(1,16,2), fixdt(1,16,8))" % tname(tt)
    s, w, f = to
    if not ((s, w) == (1, 16) and 2 <= f <= 12 or to in ((0, 8, 4), (0, 12, 4), (1, 32, 20))):
        return "output type %s (recorded: fixdt(1,16,2..12), fixdt(0,8,4), fixdt(0,12,4), fixdt(1,32,20))" % tname(to)
    if rnd not in PS_SAME_RND or (nd == 3 and rnd == "Round"):
        return "RndMeth %s" % rnd
    if extrap != "Clip":
        return "ExtrapMethod %s" % extrap

    for d in range(nd):
        n = len(_lookup_nums(b.get("BreakpointsForDimension%d" % (d + 1), ""), "design"))
        if not (2 <= n <= 9 if nd == 1 else 2 <= n <= 9 if nd == 2 else (n in (3, 5) if nd3_old else 3 <= n <= 5)):
            return "%d breakpoints in dimension %d (recorded: %s)" % (n, d + 1, "2..9" if nd < 3 else "3 or 5" if
                                                                       nd3_old else "3..5")
    return None


def _fit(n, t, sat):
    s, w, _f = t
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    if lo <= n <= hi:
        return n
    if sat:
        return min(max(n, lo), hi)
    n &= (1 << w) - 1
    return n - (1 << w) if s and n >= 1 << (w - 1) else n


def _lk_ps_same_out(us, bps, tb, shape, ultv, r, wk, to, rnd, sat, same, tfix=False):
    ""
    nd = len(bps)
    pre = [_lk_pre(u, bp, "Clip", ultv, r) for u, bp in zip(us, bps)]
    strides = [1]
    for d in range(1, nd):
        strides.append(strides[-1] * shape[d - 1])
    sc = 2.0 ** to[2]
    wide = (1, 256, to[2])




    tc = to if sat else (to[0], next(c for c in (8, 16, 32, 64, 128) if c >= to[1]), to[2])

    def rec(d, idx):
        if d < 0:
            v = tb[sum(i * s_ for i, s_ in zip(idx, strides))]


            return v, float_to_fixed(v, tc, "Floor" if (tfix and rnd == "Simplest") else rnd, sat)
        i, f, end = pre[d]
        i0 = list(idx)
        i0[d] = i
        if end:


            v_, vT_ = rec(d - 1, i0)
            return vT_ / sc, vT_
        i1 = list(idx)
        i1[d] = i + 1
        (a, aT), (b_, _bT) = rec(d - 1, i0), rec(d - 1, i1)

        pf = wk(wk(wk(b_) - wk(a)) * f)
        pT = float_to_fixed(pf, wide, rnd, False) if same else float_to_fixed(pf, tc, rnd, sat)
        yT = _fit(aT + pT, tc, sat)
        return yT / sc, yT
    return _fit(rec(nd - 1, [0] * nd)[1], to, sat)


def _lk_eval(us, bps, tb, shape, interp, extrap, ultv, r):
    nd = len(bps)
    pre = [_lk_pre(u, bp, extrap if interp not in ("Flat", "Nearest") else "Clip", ultv, r) for u, bp in zip(us, bps)]
    strides = [1]
    for d in range(1, nd):
        strides.append(strides[-1] * shape[d - 1])

    def at(idx):
        return tb[sum(i * s for i, s in zip(idx, strides))]

    if interp == "Flat":
        return at([len(bp) - 1 if end else (i + 1 if f == 1.0 else i) for (i, f, end), bp in zip(pre, bps)])
    if interp == "Nearest":



        return at([len(bp) - 1 if end else (i if r(u - bp[i]) < r(bp[i + 1] - u) else i + 1)
                   for (i, f, end), bp, u in zip(pre, bps, us)])
    base = [len(bp) - 1 if end else i for (i, f, end), bp in zip(pre, bps)]

    def rec(d, idx):
        if d < 0:
            return at(idx)
        i, f, end = pre[d]
        i0 = list(idx)
        i0[d] = base[d]
        if end:
            return rec(d - 1, i0)
        i1 = list(idx)
        i1[d] = base[d] + 1
        a, b_ = rec(d - 1, i0), rec(d - 1, i1)
        if interp == "Linear point-slope":
            return r(r(r(b_ - a) * f) + a)
        return r(r(r(1.0 - f) * a) + r(f * b_))
    return rec(nd - 1, [0] * nd)


def _lookup(bt, b, ts, xs, nsteps, where):
    nd = 1 if bt == "Lookup1D" else 2 if bt == "Lookup2D" else int(str(b.get("NumberOfTableDimensions", "3")).strip())
    if len(ts) != nd:
        raise FloatError("BAD_CONNECTION", where, "%s with %d table dimensions needs %d inputs" % (bt, nd, nd))
    for k, v in b.items():
        if k in LOOKUP_FREE or k.startswith("_") or (k.startswith("BreakpointsForDimension") and
                                                       (k.endswith("DataTypeStr") and str(v).strip() ==
                                                        "Inherit: Same as corresponding input" or
                                                        k.endswith(("FirstPoint", "Spacing", "Source", "Min", "Max"))
                                                        and (not k.endswith("Source") or str(v).strip() == "Dialog"))):
            continue
        if k in LOOKUP_FIXED and str(v).strip() == LOOKUP_FIXED[k]:
            continue
        if k == "InputSameDT" and bt == "Lookup2D" and str(v).strip() == "off" and\
                str(b.get("OutDataTypeStr", "")).strip() == "double" and all(t not in FLOATS and t != BOOL for t in ts):
            continue
        if k == "InputSameDT" and bt == "LookupND" and nd == 3 and str(v).strip() == "off" and\
                str(b.get("OutDataTypeStr", "")).strip() == "double" and all(t not in FLOATS and t != BOOL for t in ts):
            continue
        if k == "IntermediateResultsDataTypeStr" and str(v).strip() in LOOKUP_PS_IT:
            continue
        if k in ("InternalRulePriority", "FractionDataTypeStr"):
            continue
        raise FloatError("UNSUPPORTED", where + "." + k, "%s %s = %r on the float path is not recorded" % (bt, k, v))
    interp = str(b.get("InterpMethod", "Linear point-slope")).strip()
    extrap = str(b.get("ExtrapMethod", "Linear")).strip()
    ultv = str(b.get("UseLastTableValue", "off")).strip()
    rnd = str(b.get("RndMeth", "Simplest")).strip()
    sat = str(b.get("SaturateOnIntegerOverflow", "off")).strip()
    if interp not in ("Linear point-slope", "Linear Lagrange", "Flat", "Nearest"):
        raise FloatError("UNSUPPORTED", where + ".InterpMethod", "%s InterpMethod %r on the float path is not "
                         "recorded" % (bt, interp))
    if extrap not in ("Linear", "Clip") or ultv not in ("on", "off"):
        raise FloatError("UNSUPPORTED", where + ".ExtrapMethod", "%s ExtrapMethod %r is not recorded" % (bt, extrap))
    ot = str(b.get("OutDataTypeStr", "Inherit: Same as first input")).strip()
    to = ts[0] if ot == "Inherit: Same as first input" else parse_type(ot)
    if isinstance(to, str) and to not in FLOATS:
        raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "%s output rule %r on the float path is not "
                         "recorded" % (bt, ot))
    tt_ = str(b.get("TableDataTypeStr", "Inherit: Same as output")).strip()
    tt = to if tt_ == "Inherit: Same as output" else parse_type(tt_)
    isd_off = bt in ("Lookup2D", "LookupND") and str(b.get("InputSameDT", "on")).strip() == "off"
    if any(t not in FLOATS for t in ts) and not (all(t == ts[0] for t in ts)) and not isd_off:
        raise FloatError("UNSUPPORTED", where, "%s with inputs of different types is not recorded" % bt)
    linear = interp not in ("Flat", "Nearest")
    if linear and extrap == "Linear" and not (all(t in FLOATS for t in ts) and tt in FLOATS and to in FLOATS):
        raise FloatError("PORT_TYPE_INVALID", where + ".ExtrapMethod", "Simulink rejects linear extrapolation unless "
                         "the input, table and output are all floating point (Simulink:blocks:OnlyExtrapFloatAndHalf); "
                         "set ExtrapMethod to Clip")
    ti = ts[0]
    if ti in FLOATS and tt == ti and to == ti:
        form, work = "float", ti
    elif ti not in FLOATS and ti != BOOL and tt == DOUBLE and to == DOUBLE:
        form, work = "fixed_in", DOUBLE
    elif bt == "Lookup1D" and ti not in FLOATS and ti != BOOL and to == DOUBLE and tt not in FLOATS and tt != BOOL:



        why = _fixed_table_double_outside(ti, tt, interp, extrap, ultv)
        if why:
            raise FloatError("UNSUPPORTED", where, "Lookup1D from %s with table %s into double: %s is not recorded"
                             % (tname(ti), tname(tt), why))
        form, work = "fixed_in", DOUBLE
    elif bt == "Lookup2D" and all(t not in FLOATS and t != BOOL for t in ts) and to == DOUBLE and tt not in FLOATS\
            and tt != BOOL:



        why = _fixed_table_double2_outside(ts, tt, interp, extrap, ultv)
        if why:
            raise FloatError("UNSUPPORTED", where, "Lookup2D from %s with table %s into double: %s is not recorded"
                             % (" / ".join(tname(t) for t in ts), tname(tt), why))
        form, work = "fixed_in", DOUBLE
    elif bt == "LookupND" and nd == 3 and isd_off and all(t not in FLOATS and t != BOOL for t in ts) and\
            to == DOUBLE and tt not in FLOATS and tt != BOOL:



        why = _fixed_table_double3_outside(ts, tt, interp, extrap, ultv, b)
        if why:
            raise FloatError("UNSUPPORTED", where, "LookupND from %s with table %s into double: %s is not recorded"
                             % (" / ".join(tname(t) for t in ts), tname(tt), why))
        form, work = "fixed_in", DOUBLE
    elif isd_off:
        raise FloatError("UNSUPPORTED", where + ".InputSameDT", "%s InputSameDT 'off' is recorded on the float "
                         "path only with fixed-point inputs, a fixed-point table and a double output" % bt)
    elif ti == DOUBLE and tt == DOUBLE and to not in FLOATS and to != BOOL and interp != "Linear point-slope" and\
            rnd == "Simplest" and sat == "off":
        form, work = "fixed_out", DOUBLE
    elif ti in FLOATS and to not in FLOATS and to != BOOL and interp == "Linear point-slope" and\
            str(b.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip() in LOOKUP_PS_IT and\
            (tt == DOUBLE or (tt not in FLOATS and tt != BOOL)):
        form, work = "ps_fixed_out", ti
    elif ti in FLOATS and to not in FLOATS and to != BOOL and interp == "Linear point-slope" and\
            str(b.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip() == "Inherit: Same as output"\
            and (tt == DOUBLE or (tt not in FLOATS and tt != BOOL)) and all(t == ti for t in ts):
        form, work = "ps_same_out", ti
    else:
        raise FloatError("UNSUPPORTED", where, "%s with input %s, table %s, output %s and InterpMethod %s is not "
                         "recorded on the float path" % (bt, tname(ti), tname(tt), tname(to), interp))
    if form == "ps_same_out":
        why = _ps_same_out_outside(bt, ti, tt, to, rnd, extrap, ultv, b, nd)
        if why:
            raise FloatError("UNSUPPORTED", where, "%s Linear point-slope from %s into %s with the intermediate type "
                             "'Inherit: Same as output': %s is not recorded" % (bt, tname(ti), tname(to), why))
    r = (lambda v: v) if work == DOUBLE else F.to_single
    bps = []
    for d in range(nd):
        raw = _lookup_nums(b.get("BreakpointsForDimension%d" % (d + 1), ""), where + ".BreakpointsForDimension%d" % (d + 1))
        if form == "fixed_in":
            td_ = ts[d] if len(ts) == nd else ti
            s_, w_, f_ = td_
            vs = [_q_param(v, td_, where) for v in raw]
            raw = [float(Fraction(n) / (Fraction(2) ** f_)) if f_ >= 0 else float(n * 2 ** -f_) for n in vs]
        else:
            raw = [r(v) for v in raw]
        if len(raw) < 2 or any(raw[i] >= raw[i + 1] for i in range(len(raw) - 1)):
            raise FloatError("BAD_PARAM", where + ".BreakpointsForDimension%d" % (d + 1), "breakpoints must be "
                             "strictly increasing (after quantisation)")
        bps.append(raw)
    vals, shape = _lookup_table(b.get("Table", ""), nd, where + ".Table")
    if shape != [len(bp) for bp in bps]:
        raise FloatError("BAD_PARAM", where + ".Table", "the table's shape %s does not match the breakpoints %s"
                         % (shape, [len(bp) for bp in bps]))
    if form in ("ps_fixed_out", "ps_same_out") or (form == "fixed_in" and tt != DOUBLE):

        tb = [float(Fraction(_q_param(v, tt, where + ".Table", tie_up=True)) / (Fraction(2) ** tt[2])) if tt != DOUBLE
              else v for v in vals]
    else:
        tb = [r(v) for v in vals]
    out = []
    for k in range(nsteps):
        us = [to_float(x[k], t, DOUBLE) if form == "fixed_in" else x[k] for x, t in zip(xs, ts)]
        if form == "ps_same_out":
            out.append(_lk_ps_same_out(us, bps, tb, shape, ultv, r, F.to_single if (tt != DOUBLE and ti == SINGLE)
                                       else (lambda v: v), to, rnd, sat == "on", tt == to, tt != DOUBLE))
            continue
        y = _lk_eval(us, bps, tb, shape, interp, extrap, ultv, r)
        if form == "fixed_out":
            y = float_to_fixed(y, to, "Zero", False)
        elif form == "ps_fixed_out":
            y = float_to_fixed(y, to, rnd, sat == "on")
        out.append(y)
    return to, out


def _convert(v, t, to, rnd, sat):
    if to in FLOATS:
        return to_float(v, t, to)
    if to == BOOL:
        return 0 if (t not in FLOATS and v == 0) or (t in FLOATS and v == 0) else 1
    if t in FLOATS:
        return float_to_fixed(v, to, rnd, sat)
    raise FloatError("UNSUPPORTED", None, "fixed-point to fixed-point conversion is not on the float path")


def _convert_si(v, t, to, rnd, sat):
    ""
    if t in FLOATS and to not in FLOATS and to != BOOL:
        return float_to_fixed(v, (to[0], to[1], 0), rnd, sat)
    if t not in FLOATS and t != BOOL and to in FLOATS:
        return to_float(v, (t[0], t[1], 0), to)
    return _convert(v, t, to, rnd, sat)



KEY_PARAMS = ("OutDataTypeStr", "Inputs", "RndMeth", "SaturateOnIntegerOverflow", "ParamDataTypeStr",
              "ConvertRealWorld", "Criteria", "Function")


KEY_DEFAULTS = {
    "Sum": {"OutDataTypeStr": INHERIT_RULE, "Inputs": "++", "RndMeth": "Floor", "SaturateOnIntegerOverflow": "off"},
    "Product": {"OutDataTypeStr": INHERIT_RULE, "Inputs": "**", "RndMeth": "Zero", "SaturateOnIntegerOverflow": "off"},
    "Gain": {"OutDataTypeStr": INHERIT_RULE, "RndMeth": "Floor", "SaturateOnIntegerOverflow": "off",
             "ParamDataTypeStr": INHERIT_RULE},
    "Abs": {"OutDataTypeStr": "Inherit: Same as input", "RndMeth": "Floor", "SaturateOnIntegerOverflow": "on"},
    "UnaryMinus": {"SaturateOnIntegerOverflow": "on"},
    "MinMax": {"OutDataTypeStr": "Inherit: Same as first input", "Inputs": "1", "RndMeth": "Floor",
               "SaturateOnIntegerOverflow": "off", "Function": "min"},
    "Switch": {"OutDataTypeStr": "Inherit: Inherit via internal rule", "RndMeth": "Floor",
               "SaturateOnIntegerOverflow": "off", "Criteria": "u2 >= Threshold"},
    "Constant": {"OutDataTypeStr": "Inherit: Inherit from 'Constant value'"},
    "DataTypeConversion": {"OutDataTypeStr": BACKPROP, "RndMeth": "Zero", "SaturateOnIntegerOverflow": "off",
                           "ConvertRealWorld": "Real World Value (RWV)"},
    "Outport": {"OutDataTypeStr": "Inherit: auto"}}


def lib_defaults(bt):
    ""
    import blockspec as _bs
    d = dict(KEY_DEFAULTS.get(bt, {}))
    d.update(_bs.DEFAULTS.get(bt, {}))
    d.update(_bs.JSON_LIBRARY_DEFAULTS.get(bt, {}))
    return d


def _norm(bt, k, v):
    v = str(v).strip()
    if k == "Inputs":
        v = v.replace("|", "")
        if v.isdigit():
            v = ("+" if bt == "Sum" else "*") * int(v) if bt in ("Sum", "Product") else v
    return v


PROTO_EXTRA = {"RelationalOperator": ("Operator",), "LogicalOperator": ("Operator", "Inputs"),
               "DiscreteIntegrator": ("IntegratorMethod", "LimitOutput"), "DiscreteFir": ("FilterStructure",)}


def block_key(bt, b, ts, asic, dst_types):
    ""
    dflt = lib_defaults(bt)
    if bt in PROTO_EXTRA:
        dflt = dict(dflt, **PROTO_LIB.get(bt, {}))
    key = [bt, [tname(t) for t in ts], [_norm(bt, k, b.get(k, dflt.get(k, ""))) for k in KEY_PARAMS], bool(asic),
           dst_types]
    if bt in LOOKUPS:
        key.append([_norm(bt, k, b.get(k, dflt.get(k, ""))) for k in LOOKUP_KEY_PARAMS] +
                   [str(b.get("NumberOfTableDimensions", dflt.get("NumberOfTableDimensions", ""))).strip()
                    if bt == "LookupND" else ""])
        it_ = str(b.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip()
        if it_ != "Inherit: Same as output":
            key.append(["IntermediateResultsDataTypeStr", it_])
    elif bt in PROTO_EXTRA:
        key.append(["%s %s" % (k, _norm(bt, k, b.get(k, dflt.get(k, "")))) for k in PROTO_EXTRA[bt]])
    return key


def design_keys(design, inputs, asic):
    ""
    _HW["asic"] = bool(asic)
    design = _lower_pl(design)
    blocks = design["blocks"]
    zeros = {n: (t, [0.0 if t in FLOATS else 0]) for n, (t, _v) in inputs.items()}
    _outs, types = _simulate(design, zeros, 1)
    _HW["key_types"] = types
    src = {n: {} for n in blocks}
    for ln in design["lines"]:
        src[ln["dst"]][int(ln.get("dport", 1))] = ln["src"]
    keys = []
    for n, b in blocks.items():
        if b["type"] in ("Inport",):
            continue
        ins = [src[n][k] for k in sorted(src[n])]
        dst = sorted(str(blocks[ln["dst"]].get("OutDataTypeStr", "Inherit: auto"))
                     for ln in design["lines"] if ln["src"] == n and blocks[ln["dst"]]["type"] == "Outport")
        keys.append((n, json.dumps(block_key(b["type"], b, [types[i] for i in ins], asic, dst))))
    return keys


_DOMAIN = None


def domain():
    ""
    global _DOMAIN
    if _DOMAIN is None:
        import os
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "float_domain.json")
        _DOMAIN = {json.dumps(k) for k in json.load(open(p))} if os.path.exists(p) else set()
    return _DOMAIN










BPK_CONST_TYPES = ("fixdt(1,16,8)",)


def _bpk_consts(design, asic):
    ""
    blocks, lines = design.get("blocks") or {}, design.get("lines") or []
    if not isinstance(blocks, dict) or not all(isinstance(ln, dict) for ln in lines):
        return {}
    out = {}
    for n, b in blocks.items():
        if not isinstance(b, dict) or b.get("type") != "Constant" or\
                not str(b.get("OutDataTypeStr", "")).strip().startswith("fixdt("):
            continue
        dst = [ln for ln in lines if ln.get("src") == n]
        if len(dst) != 1 or (blocks.get(dst[0].get("dst")) or {}).get("type") != "Sum":
            continue
        s = dst[0]["dst"]
        src = {int(ln.get("dport", 1)): ln.get("src") for ln in lines if ln.get("dst") == s}
        lk = blocks.get(src.get(1)) or {}
        if lk.get("type") != "Lookup1D" or str(lk.get("OutDataTypeStr", "")).strip() != BACKPROP:
            continue
        sb = dict(lib_defaults("Sum"), **blocks[s])
        sd = [ln.get("dst") for ln in lines if ln.get("src") == s]
        why = None
        if str(b["OutDataTypeStr"]).strip() not in BPK_CONST_TYPES:
            why = "the Constant's type %s (recorded: %s)" % (str(b["OutDataTypeStr"]).strip(), ", ".join(BPK_CONST_TYPES))
        elif str(b.get("SampleTime", "inf")).strip() != "inf":
            why = "the Constant's sample time %s (recorded: inf)" % b.get("SampleTime")
        elif asic:
            why = "ASIC / FPGA hardware (recorded on the host only)"
        elif sorted(src) != [1, 2] or src[2] != n or [ln.get("dst") for ln in lines if ln.get("src") == src[1]] != [s]:
            why = "the wiring (recorded: the Lookup alone on the Sum's port 1, the Constant on port 2)"
        elif (str(sb.get("Inputs")).strip(), str(sb.get("OutDataTypeStr")).strip(), str(sb.get("RndMeth")).strip(),
              str(sb.get("SaturateOnIntegerOverflow")).strip()) != ("++", INHERIT_RULE, "Floor", "off") or\
                any(k not in ("type", "Inputs", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow")
                    for k in blocks[s]):
            why = "the Sum's parameters (recorded: Inputs '++' at its library defaults)"
        elif len(sd) != 1 or (blocks.get(sd[0]) or {}).get("type") != "Outport" or\
                str(blocks[sd[0]].get("OutDataTypeStr", "Inherit: auto")).strip() != "Inherit: auto":
            why = "the Sum's destination (recorded: one untyped Outport)"
        else:
            try:
                v = _const_value(b.get("Value", "1"))
            except FloatError:
                v = None
            t = parse_type(str(b["OutDataTypeStr"]).strip())
            q = None if v is None or not math.isfinite(v) else Fraction(v) * 2 ** t[2]
            lo, hi = (-(1 << (t[1] - 1)), (1 << (t[1] - 1)) - 1)
            if q is None or (q - math.floor(q)) == Fraction(1, 2) or not lo <= round(q) <= hi:
                why = "the Constant's value %s (recorded: finite, inside the type, not at a rounding tie)" %\
                      b.get("Value")
        out[n] = why
    return out


def in_domain(design, inputs, asic):
    ""
    _HW["cdx_guard"] = {}
    bpk_ = _bpk_consts(design, asic)
    for n_, why_ in sorted(bpk_.items()):
        if why_:
            _HW["bpk"] = ()
            return False, ("design.blocks." + n_, "a fixed-point Constant beside a back-propagated double 1-D Lookup "
                           "is answered only on the recorded tuple; here " + why_)
    _HW["bpk"] = tuple(bpk_)
    try:
        keys = design_keys(design, inputs, asic)
    except CompileError:
        raise
    except _GdoNoType as e:
        return False, _gdo_stop(design, inputs, e)
    except FloatError as e:
        return False, (e.where, e.message, e.code)
    ps = {n for n, k in keys if k not in domain() and _ps_same_out_key(k) and (not asic or _ps_same_asic_ok(k))}
    ps |= _ipl_double_blocks(design, inputs, asic)
    ps |= _delay_float_length_blocks(design, inputs, asic)
    ps |= {n for n, k in keys if k not in domain() and _mixed_double_key(k)}
    ps |= set(_HW.get("bpk") or ())
    ps |= {n for n, k in keys if not asic and json.dumps(json.loads(k)) in FAMILY3_KEYS}
    ps |= {n for n, k in keys if asic and json.dumps(json.loads(k)) in CONSTDBL_ASIC_KEYS}
    types_ = _HW.get("key_types") or {}

    def float_ok(k_):
        return k_ in domain() or _proto_key(k_)

    def chain_ok(n_, k_):
        return types_.get(n_) in FLOATS + (BOOL,) and _chain_key(k_, float_ok)
    cdy_ok, cdy_bad, cdy_struct = set(), {}, set()
    for n, k in keys:
        if k in domain():
            continue
        sh_ = _cdy_shape(n, design, asic)
        if sh_ is None:
            continue
        if sh_[2]:
            cdy_struct.add(n)
        why_ = sh_[2] or _cdy_covered(sh_[0], sh_[1])
        if why_:
            cdy_bad[n] = why_ if why_.startswith(design["blocks"][n]["type"]) else "%s %s: %s" % (
                design["blocks"][n]["type"], n, why_)
        else:
            cdy_ok.add(n)
    ps |= cdy_ok
    cdx_, cdx_bad = {}, {}
    for n, k in keys:
        kk = json.dumps(json.loads(k))
        if n in cdy_struct:
            continue
        if kk in CONSTDBL_FIXED_KEYS and k not in domain() and n not in cdy_ok:
            wire_, guard_ = CONSTDBL_FIXED_KEYS[kk]
            bad_ = _cdx_wiring(n, design, wire_)
            if bad_:



                cdx_bad[n] = bad_
                continue
            cdx_["design.blocks." + n] = guard_
            ps.add(n)
    _HW["cdx_guard"] = cdx_
    bpsw_ = _bp_switch_blocks(design)
    for n, k in keys:
        if n in bpsw_ and json.dumps(json.loads(k)) not in BPSW_KEYS:


            return False, ("design.blocks." + n, "back propagation into a Switch control port: this block's shape is "
                           "outside the recorded span (recorded set): " + k[:160])
    ps |= bpsw_
    ftd = {n for n, k in keys if k not in domain() and (not asic or _fixed_table_double_asic_ok(k) or
                                                         json.loads(k)[0] == "Lookup2D") and _fixed_table_double_key(k)}
    ps |= ftd
    src = {ln["dst"]: ln["src"] for ln in design["lines"]}

    dtc_ = {n for n, k in keys if k not in domain() and src.get(n) in ftd and k in FTD_DTC_KEYS}
    ps |= dtc_

    ps |= {n for n, k in keys if k not in domain() and src.get(n) in dtc_ and design["blocks"][n]["type"] == "Outport"
           and str(design["blocks"][n].get("OutDataTypeStr", "Inherit: auto")).strip() == "Inherit: auto"}
    fp3_ok, fp3_bad = _fp3_blocks(design, keys, asic, types_)
    ps |= fp3_ok
    gdo_ok, gdo_bad = _gdo_blocks(design, keys, types_)
    ps |= gdo_ok
    for n, k in keys:
        if n in gdo_bad:
            return False, ("design.blocks." + n, gdo_bad[n])
        if k in domain() or n in ps or (not asic and (_proto_key(k) or chain_ok(n, k))):
            continue
        if n in fp3_bad:
            return False, ("design.blocks." + n, fp3_bad[n])
        if n in cdy_bad:
            return False, ("design.blocks." + n, cdy_bad[n])
        if n in cdx_bad:
            return False, ("design.blocks." + n, cdx_bad[n])
        b = design["blocks"][n]
        if b["type"] == "Outport" and src.get(n) in ps and str(b.get("OutDataTypeStr", "Inherit: auto")).strip() ==\
                "Inherit: auto":
            continue
        return False, ("design.blocks." + n, "this block's floating-point shape is not recorded: " + k[:160])
    return True, None
















_PK_R = [INHERIT_RULE, "", "Floor", "off", "", "", "", ""]
_SAT_R = ["", "", "Floor", "", "", "", "", ""]
_SAT_R2 = ["Inherit: Same as input", "", "Floor", "", "", "", "", ""]
_REL_R = ["boolean", "", "Simplest", "", "", "", "", ""]
_O = ["Inherit: auto"]
PROTO_KEYS = {json.dumps(k_) for k_ in (
    ["Sum", ["single", "double", "single"], [INHERIT_RULE, "+++"] + _PK_R[2:], False, _O],
    ["Product", ["single", "double", "single"], [INHERIT_RULE, "***"] + _PK_R[2:], False, _O],
    ["MinMax", ["double", "single", "double"], [INHERIT_RULE, "3"] + _PK_R[2:7] + ["max"], False, _O],
    ["Sum", ["single", "double"], [INHERIT_RULE, "++"] + _PK_R[2:], False, _O],
    ["Saturation", ["double"], _SAT_R, False, _O], ["Saturation", ["single"], _SAT_R, False, _O],
    ["Saturation", ["double"], _SAT_R2, False, _O], ["Saturation", ["single"], _SAT_R2, False, _O],
    ["Switch", ["double", "boolean", "double"], _PK_R[:6] + ["u2 ~= 0", ""], False, _O],
    ["UnitDelay", ["single"], [""] * 8, False, _O], ["Delay", ["single"], [""] * 8, False, _O],

    ["UnitDelay", ["double"], [""] * 8, False, _O], ["Delay", ["double"], [""] * 8, False, _O],
    ["Outport", ["boolean"], ["Inherit: auto"] + [""] * 7, False, []],
    ["LogicalOperator", ["boolean", "boolean"], ["boolean", "2"] + [""] * 6, False, _O,
     ["Operator AND", "Inputs 2"]],
    ["DiscreteIntegrator", ["double"], [INHERIT_RULE, "", "Floor", "off", "", "", "", ""], False, _O,
     ["IntegratorMethod Integration: Forward Euler", "LimitOutput off"]],
    ["DiscreteIntegrator", ["double"], [INHERIT_RULE, "", "Floor", "off", "", "", "", ""], False, _O,
     ["IntegratorMethod Integration: Forward Euler", "LimitOutput on"]],
    ["DiscreteIntegrator", ["single"], [INHERIT_RULE, "", "Floor", "off", "", "", "", ""], False, _O,
     ["IntegratorMethod Integration: Forward Euler", "LimitOutput off"]],
    ["DiscreteFir", ["double"], ["Inherit: Same as input", "", "Floor", "off", "", "", "", ""], False, _O,
     ["FilterStructure Direct form"]],
    ["DiscreteFir", ["single"], ["Inherit: Same as input", "", "Floor", "off", "", "", "", ""], False, _O,
     ["FilterStructure Direct form"]]) +
    tuple(["RelationalOperator", ts_, _REL_R, False, _O, ["Operator " + op_]] for ts_, op_ in (
        (["double", "double"], "<="), (["double", "double"], ">"), (["double", "double"], "<"),
        (["single", "single"], ">"), (["single", "double"], "==")))}


def _proto_key(k):
    ""
    kk = json.loads(k)
    if json.dumps(kk) in PROTO_KEYS:
        return True
    bt, ts, ps, asic, dst = kk[:5]
    if asic or dst != _O or len(kk) != 5 or len(set(ts)) != 1 or ts[0] not in FLOATS:
        return False
    out, inp, rnd, sat, _pt, _crw, crit, fn = ps
    if out != INHERIT_RULE or (rnd, sat) != ("Floor", "off"):
        return False
    if bt == "Sum":
        return bool(re.match(r"^\+[+-]{1,3}$", inp)) and len(inp) == len(ts)
    if bt == "Product":
        return bool(re.match(r"^\*[*/]{1,2}$", inp)) and inp.count("/") <= 1 and len(inp) == len(ts)
    if bt == "MinMax":
        return inp in ("2", "3", "4") and int(inp) == len(ts) and fn in ("min", "max")
    if bt == "Switch":
        return len(ts) == 3 and (crit in ("u2 >= Threshold", "u2 > Threshold") or (crit == "u2 ~= 0" and
                                                                                  ts[0] == SINGLE))
    return False


CHAIN_DEFAULT_PARAMS = ("OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "ParamDataTypeStr", "ConvertRealWorld")


def _chain_key(k, accepted):
    ""
    kk = json.loads(k)
    if kk[0] in ("Outport", "Inport") or any(d != "Inherit: auto" for d in kk[4]) or kk[4] == _O:
        return False
    if kk[2][0] == BACKPROP or (kk[0] == "DataTypeConversion" and kk[2][0] in ("", BACKPROP)):
        return False



    dflt = lib_defaults(kk[0])
    if kk[0] in PROTO_EXTRA:
        dflt = dict(dflt, **PROTO_LIB.get(kk[0], {}))
    for i, name in enumerate(KEY_PARAMS):
        if name in CHAIN_DEFAULT_PARAMS and kk[2][i] != _norm(kk[0], name, dflt.get(name, "")):
            return False
    k2 = json.dumps(kk[:4] + [_O] + kk[5:])
    return accepted(k2)


_IPL_DOMAIN = None


def _ipl_domain():
    ""
    global _IPL_DOMAIN
    if _IPL_DOMAIN is None:
        import os
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ipl_double_domain.json")
        _IPL_DOMAIN = {json.dumps(k) for k in json.load(open(p))} if os.path.exists(p) else set()
    return _IPL_DOMAIN


IPL_OWN = {"NumberOfTableDimensions", "Table", "TableDataTypeStr", "OutDataTypeStr", "InterpMethod", "ExtrapMethod"}
PL_OWN = {"BreakpointsData", "ExtrapMethod"}


def _ipl_double_blocks(design, inputs, asic):
    ""
    blocks, lines = design["blocks"], design["lines"]
    acc = set()
    for n, b in blocks.items():
        if not isinstance(b, dict) or b.get("type") != "InterpolationUsingPrelookup" or\
                str(b.get("OutDataTypeStr", "")).strip() != BACKPROP:
            continue
        srcs = {int(ln.get("dport", 1)): (ln["src"], str(ln.get("sport", 1)).strip()) for ln in lines if ln["dst"] == n}
        if set(srcs) != {1, 2} or srcs[1][0] != srcs[2][0] or srcs[1][1] not in ("1", "") or srcs[2][1] != "2":
            continue
        pn = srcs[1][0]
        pb = blocks.get(pn) or {}
        if pb.get("type") != "Prelookup":
            continue
        dl = lib_defaults("InterpolationUsingPrelookup")
        if any(k not in IPL_OWN and k != "type" and str(v).strip() != str(dl.get(k, v)).strip() for k, v in b.items()):
            continue
        dp = lib_defaults("Prelookup")
        if any(k not in PL_OWN and k != "type" and str(v).strip() != str(dp.get(k, v)).strip() for k, v in pb.items()):
            continue
        if str(b.get("NumberOfTableDimensions", "")).strip() != "1" or str(b.get("ExtrapMethod", "Linear")) != "Clip"\
                or str(pb.get("ExtrapMethod", "Linear")) != "Clip":
            continue
        pin = [ln["src"] for ln in lines if ln["dst"] == pn]
        if len(pin) != 1 or (blocks.get(pin[0]) or {}).get("type") != "Inport" or pin[0] not in inputs:
            continue
        t = inputs[pin[0]][0]
        if not isinstance(t, tuple):
            continue
        try:
            npts = len(_lookup_nums(pb["BreakpointsData"], "bp"))
            ntab = len(_lookup_nums(b["Table"], "table"))
        except (FloatError, KeyError):
            continue
        key = json.dumps([str(b.get("InterpMethod", "Linear point-slope")).strip(), list(t), bool(asic), npts,
                          str(b.get("TableDataTypeStr", "")).strip()])
        if npts != ntab or key not in _ipl_domain():
            continue
        outs = [ln["dst"] for ln in lines if ln["src"] in (n, pn) and ln["dst"] != n]
        if not outs or any((blocks.get(d) or {}).get("type") != "Outport" or str(
                blocks[d].get("OutDataTypeStr", "Inherit: auto")).strip() not in ("Inherit: auto", BACKPROP) for d in outs):
            continue
        acc |= {n, pn, pn + PL_F} | set(outs)
    return acc


def _fixed_table_double_outside(ti, tt, interp, extrap, ultv):
    ""
    if tuple(ti) == (1, 24, 0) and tuple(tt) == (1, 16, 10) and interp == "Nearest" and extrap == "Clip":



        return None
    if not (8 <= ti[1] <= 18 and 0 <= ti[2] <= ti[1]):
        return "input %s (recorded: 8 to 18 bits, fraction 0 to the word length; and sfix24 with the table " \
               "fixdt(1,16,10), Nearest, Clip)" % tname(ti)
    if not (10 <= tt[1] <= 32 and 0 <= tt[2] <= tt[1]):
        return "table %s (recorded: 10 to 32 bits, fraction 0 to the word length)" % tname(tt)
    if interp not in ("Flat", "Nearest", "Linear point-slope"):
        return "InterpMethod %s" % interp
    if extrap != "Clip" and interp == "Linear point-slope":
        return "ExtrapMethod %s" % extrap
    if ultv not in ("off", "on"):

        return "UseLastTableValue %s" % ultv
    return None


FTD_DTC_KEYS = {json.dumps(["DataTypeConversion", ["double"], [t_, "", "Floor", "off", "", "Real World Value (RWV)", "",
                                                               ""], False, ["Inherit: auto"]])
                for t_ in ("fixdt(1,24,12)", "fixdt(1,16,14)")}


FTD_DTC_KEYS |= {json.dumps(["DataTypeConversion", ["double"], [t_, "", r_, s_, "", "Real World Value (RWV)", "", ""], False,
                             ["Inherit: auto"]])
                 for t_ in ("fixdt(0,16,8)", "fixdt(1,32,16)") for r_ in ("Floor", "Nearest", "Zero") for s_ in ("off", "on")}


def _mixed_double_key(k):
    ""
    kk = json.loads(k)
    if kk[0] not in ("Sum", "Product", "MinMax", "Switch") or "double" not in kk[1] or "single" in kk[1] or\
            all(t == "double" for t in kk[1]):
        return False
    if kk[0] == "Switch" and (len(kk[1]) != 3 or "double" not in (kk[1][0], kk[1][2]) or
                              all(t == "double" for t in (kk[1][0], kk[1][2]))):
        return False
    if str(kk[2][0]) != INHERIT_RULE:
        return False
    for t in kk[1]:
        if t == "double":
            continue
        m = re.match(r"^fixdt\(([01]),(\d+),(-?\d+)\)$", str(t))
        if not m or not (6 <= int(m.group(2)) <= 32 and 0 <= int(m.group(3)) <= int(m.group(2))):


            return False
    return True


def _fixed_table_double2_outside(ts, tt, interp, extrap, ultv):
    ""
    for t in ts:
        if not (t[0] == 1 and 8 <= t[1] <= 18 and 0 <= t[2] <= t[1]):
            return "input %s (recorded: signed, 8 to 18 bits, fraction 0 to the word length)" % tname(t)
    if not (tt[0] == 1 and 10 <= tt[1] <= 28 and 0 <= tt[2] <= tt[1]):
        return "table %s (recorded: signed, 10 to 28 bits, fraction 0 to the word length)" % tname(tt)
    if interp != "Linear point-slope":
        return "InterpMethod %s (recorded: Linear point-slope)" % interp
    if extrap != "Clip":
        return "ExtrapMethod %s (recorded: Clip)" % extrap
    if ultv not in ("off", "on"):
        return "UseLastTableValue %s" % ultv
    return None





ND3_FTD_TUPLES = {
    (("fixdt(1,18,13)", "fixdt(1,9,3)", "fixdt(1,14,4)"), "fixdt(1,26,21)", "off"),
    (("fixdt(1,11,5)", "fixdt(1,17,15)", "fixdt(1,18,2)"), "fixdt(1,22,1)", "off"),
    (("fixdt(1,9,2)", "fixdt(1,16,11)", "fixdt(1,12,0)"), "fixdt(1,23,10)", "off"),
    (("fixdt(1,17,2)", "fixdt(1,15,5)", "fixdt(1,9,1)"), "fixdt(1,27,20)", "off"),
    (("fixdt(1,12,2)", "fixdt(1,8,3)", "fixdt(1,13,6)"), "fixdt(1,20,4)", "off"),
    (("fixdt(1,13,1)", "fixdt(1,16,2)", "fixdt(1,12,0)"), "fixdt(1,22,12)", "on"),
    (("fixdt(1,11,5)", "fixdt(1,10,2)", "fixdt(1,17,1)"), "fixdt(1,23,1)", "off"),
    (("fixdt(1,11,1)", "fixdt(1,14,3)", "fixdt(1,18,11)"), "fixdt(1,14,6)", "on")}


def _fixed_table_double3_outside(ts, tt, interp, extrap, ultv, b):
    ""
    if _HW.get("asic"):
        return "ASIC / FPGA hardware (recorded: host only)"
    if (tuple(tname_fixdt(t) for t in ts), tname_fixdt(tt), ultv) not in ND3_FTD_TUPLES:
        return "input types %s, table %s, UseLastTableValue %s (recorded: the 8 tuples of golden lb_12..19)" % (
            " / ".join(tname_fixdt(t) for t in ts), tname_fixdt(tt), ultv)
    if interp != "Linear point-slope":
        return "InterpMethod %s (recorded: Linear point-slope)" % interp
    if extrap != "Clip":
        return "ExtrapMethod %s (recorded: Clip)" % extrap
    for d in (1, 2, 3):
        try:
            nb = len(_lookup_nums(b.get("BreakpointsForDimension%d" % d, ""), "design"))
        except FloatError:
            nb = None
        if nb != 3:
            return "%s breakpoints in dimension %d (recorded: 3 per dimension)" % (nb, d)
    return None


def tname_fixdt(t):
    ""
    return "fixdt(%d,%d,%d)" % tuple(t)


def _fixed_table_double_key(k):
    ""
    kk = json.loads(k)
    if kk[0] == "Lookup2D" and len(kk) == 6 and len(kk[1]) == 2 and kk[2][0] in (BACKPROP, "double") and\
            all(str(t).startswith("fixdt(") for t in kk[1]) and str(kk[5][3]).startswith("fixdt("):

        return True
    if kk[0] == "LookupND" and len(kk) == 6 and len(kk[1]) == 3 and kk[2][0] in (BACKPROP, "double") and\
            not kk[3] and (tuple(kk[1]), str(kk[5][3]), str(kk[5][2] or "off")) in ND3_FTD_TUPLES:

        return True
    if not (kk[0] == "Lookup1D" and len(kk) == 6 and len(kk[1]) == 1 and str(kk[1][0]).startswith("fixdt(") and
            kk[2][0] in (BACKPROP, "double") and (str(kk[5][3]).startswith("fixdt(") or kk[5][3] in (
                "Inherit: Same as output", "double"))):
        return False
    ti = parse_type(kk[1][0])
    tt = parse_type(kk[5][3]) if str(kk[5][3]).startswith("fixdt(") else (1, 16, 8)

    return _fixed_table_double_outside(ti, tt, kk[5][0], "Clip", str(kk[5][2] or "off")) is None






FAMILY3_KEYS = {json.dumps(k_) for k_ in (
    ["Switch", ["single", "single", "single"], [INHERIT_RULE, "", "Floor", "off", "", "", "u2 >= Threshold", ""], False,
     ["Inherit: auto"]],
    ["Sum", ["single", "fixdt(1,32,30)", "double"], [INHERIT_RULE, "+++", "Floor", "off", "", "", "", ""], False,
     ["Inherit: auto"]],
    ["Sum", ["fixdt(1,8,4)", "double"], ["fixdt(1,16,2)", "++", "Floor", "off", "", "", "", ""], False, ["Inherit: auto"]],
    ["Sum", ["fixdt(1,8,4)", "double"], ["fixdt(1,16,2)", "++", "Nearest", "off", "", "", "", ""], False,
     ["Inherit: auto"]],
    ["Sum", ["fixdt(1,32,30)", "double"], ["fixdt(1,32,3)", "++", "Floor", "off", "", "", "", ""], False,
     ["Inherit: auto"]],
    ["Gain", ["double"], [INHERIT_RULE, "", "Floor", "off", "fixdt(1,16,14)", "", "", ""], False, ["Inherit: auto"]],
    ["Sum", ["double", "double"], [INHERIT_RULE, "++", "Floor", "off", "", "", "", ""], False, []],
    ["UnitDelay", ["double"], ["", "", "", "", "", "", "", ""], False, ["Inherit: auto"]],
    ["Delay", ["double"], ["", "", "", "", "", "", "", ""], False, ["Inherit: auto"]])}












FP3_TYPES = ("fixdt(1,16,8)", "fixdt(1,12,4)", "fixdt(0,8,4)")
_FP3_DTC_R = ["", "Floor", "off", "", "Real World Value (RWV)", "", ""]
_FP3_GAIN = ["Gain", ["double"], [INHERIT_RULE, "", "Floor", "off", INHERIT_RULE, "", "", ""]]
_FP3_UD = ["UnitDelay", ["double"], [""] * 8]
FP3_LUT_GAIN = ["Gain", ["double"], [INHERIT_RULE, "", "Floor", "off", "fixdt(1,16,14)", "", "", ""], True, ["Inherit: auto"]]

FP3_LUT_ASIC = {
    ("fixdt(1,11,7)", "fixdt(1,10,0)", "off"): ["DataTypeConversion", ["double"], ["fixdt(0,16,8)", "", "Nearest", "off", "",
                                                "Real World Value (RWV)", "", ""], True, ["Inherit: auto"]],
    ("fixdt(1,9,0)", "fixdt(1,17,11)", "off"): ["DataTypeConversion", ["double"], ["fixdt(0,16,8)", "", "Zero", "off", "",
                                                "Real World Value (RWV)", "", ""], True, ["Inherit: auto"]],
    ("fixdt(1,14,6)", "fixdt(1,26,0)", "off"): FP3_LUT_GAIN,
    ("fixdt(1,18,14)", "fixdt(1,10,1)", "on"): FP3_LUT_GAIN,
    ("fixdt(1,13,11)", "fixdt(1,31,1)", "on"): FP3_LUT_GAIN}
FP3_PARAMS = {"DataTypeConversion": ("OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "ConvertRealWorld"),
              "Gain": ("Gain", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "ParamDataTypeStr"),
              "Sum": ("Inputs", "OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow"), "UnitDelay": (),
              "Lookup1D": ("OutDataTypeStr", "TableDataTypeStr", "InterpMethod", "ExtrapMethod", "UseLastTableValue",
                           "Table", "BreakpointsForDimension1", "RndMeth", "SaturateOnIntegerOverflow"),
              "Outport": ("OutDataTypeStr",), "Inport": ("OutDataTypeStr", "SampleTime")}


def _fp3_params(design, n):
    ""
    b = design["blocks"][n]
    dflt = dict(CDY_NOOP_ALL, **lib_defaults(b["type"]))
    for k in sorted(b):
        if k == "type" or k in FP3_PARAMS.get(b["type"], ()):
            continue
        if k in dflt and str(b[k]).strip() == str(dflt[k]).strip():
            continue
        return "%s %s: parameter %s %r is not recorded for this shape" % (b["type"], n, k, str(b[k]).strip())
    return None


def _fp3_wires(design):
    blocks, lines = design["blocks"], design["lines"]
    src = {n: {} for n in blocks}
    for ln in lines:
        src[ln["dst"]][int(ln.get("dport", 1))] = ln["src"]
    return src, {n: [ln["dst"] for ln in lines if ln["src"] == n] for n in blocks}


def _fp3_untyped_out(design, n):
    b = design["blocks"].get(n) or {}
    return b.get("type") == "Outport" and str(b.get("OutDataTypeStr", "Inherit: auto")).strip() == "Inherit: auto"


def _fp3_dtc(design, n, kmap, asic):
    ""
    kk = kmap[n]
    if kk[:3] not in (["DataTypeConversion", [t_], ["double"] + _FP3_DTC_R] for t_ in FP3_TYPES):
        return None
    blocks = design["blocks"]
    src, dests = _fp3_wires(design)
    rec = "recorded (recorded set E): straight from an Inport into one untyped Outport, or into a " \
          "default Gain and a conversion back to the input's type (Nearest, saturation off) before one untyped Outport"
    if blocks[src[n].get(1)]["type"] != "Inport":
        return None, "a fixed-point to double conversion fed by a %s; %s" % (blocks[src[n][1]]["type"], rec)
    ds = dests[n]
    if len(ds) == 1 and _fp3_untyped_out(design, ds[0]):
        got = [n, ds[0]]
    else:
        if len(ds) != 1 or blocks[ds[0]]["type"] != "Gain":
            return None, "a fixed-point to double conversion driving %s; %s" % (
                ", ".join(sorted(blocks[d]["type"] + " " + d for d in ds)) or "nothing", rec)
        g = ds[0]
        if kmap[g] != _FP3_GAIN + [bool(asic), []]:
            return None, "the Gain %s after the conversion is not at its defaults with a double output; %s" % (g, rec)
        cs = dests[g]
        if len(cs) != 1 or kmap[cs[0]] != ["DataTypeConversion", ["double"], [kk[1][0], "", "Nearest", "off", "",
                                           "Real World Value (RWV)", "", ""], bool(asic), ["Inherit: auto"]]:
            return None, "the Gain %s after the conversion does not drive one conversion back to %s (Nearest, " \
                         "saturation off); %s" % (g, kk[1][0], rec)
        ys = dests[cs[0]]
        if len(ys) != 1 or not _fp3_untyped_out(design, ys[0]):
            return None, "the conversion back %s does not drive one untyped Outport; %s" % (cs[0], rec)
        got = [n, g, cs[0], ys[0]]
    for m in got:
        why = _fp3_params(design, m)
        if why:
            return None, why
    return got, None


def _fp3_sum_loop(design, n, types):
    ""
    blocks = design["blocks"]
    src, dests = _fp3_wires(design)
    b = blocks[n]
    if str(b.get("OutDataTypeStr", "")).strip() != "double" or _norm("Sum", "Inputs", b.get("Inputs", "++")) != "++":
        return "the Sum is recorded typed double with Inputs '++'"
    if str(b.get("RndMeth", "Floor")).strip() != "Floor" or str(b.get("SaturateOnIntegerOverflow", "off")).strip() != "off":
        return "the Sum is recorded with RndMeth Floor and saturation off"
    x, d = src[n].get(1), src[n].get(2)
    if blocks[x]["type"] != "Inport" or not isinstance(types.get(x), tuple) or tname(types[x]) not in FP3_TYPES:
        return "port 1 is recorded as an Inport of %s (here %s %s)" % (
            " / ".join(FP3_TYPES), blocks[x]["type"], tname(types[x]) if x in types else "")
    if blocks[d]["type"] != "UnitDelay" or src[d].get(1) != n or dests[d] != [n]:
        return "port 2 is recorded as a Unit Delay of the Sum's own output, feeding only the Sum"
    outs = [y for y in dests[n] if y != d]
    if len(outs) != 1 or not _fp3_untyped_out(design, outs[0]):
        return "the Sum is recorded driving the Unit Delay and one untyped Outport"
    for m in (n, d, outs[0]):
        why = _fp3_params(design, m)
        if why:
            return why
    return None


def _fp3_lut_asic(design, n, kmap):
    ""
    kk = kmap[n]
    if not (kk[0] == "Lookup1D" and kk[3] is True and len(kk) == 6 and kk[2][0] == BACKPROP and
            str(kk[1][0]).startswith("fixdt(") and str(kk[5][3]).startswith("fixdt(")):
        return None
    rec = "on ASIC / FPGA the back-propagated double 1-D Lookup is recorded on five tuples only (recorded set" \
          " g14 lb_22 / 24 / 33 / 34 / 35: input type, table type, UseLastTableValue, destination)"
    want = FP3_LUT_ASIC.get((kk[1][0], kk[5][3], str(kk[5][2] or "off")))
    std = ["Lookup1D", kk[1], [BACKPROP, "", "Simplest", "off", "", "", "", ""], True, [],
           ["Linear point-slope", "Clip", kk[5][2], kk[5][3], "Simplest", "off", ""]]
    if want is None or kk != std:
        return None, "input %s, table %s, UseLastTableValue %s, %s / %s; %s" % (
            kk[1][0], kk[5][3], kk[5][2] or "off", kk[5][0], kk[5][1], rec)
    src, dests = _fp3_wires(design)
    if design["blocks"][src[n].get(1)]["type"] != "Inport":
        return None, "the Lookup is recorded fed by an Inport; " + rec
    ds = dests[n]
    if len(ds) != 1 or kmap.get(ds[0]) != want:
        return None, "this Lookup tuple is recorded driving one %s (%s); %s" % (
            want[0], "parameter type fixdt(1,16,14), internal-rule output" if want[0] == "Gain" else
            "to %s, RndMeth %s, saturation off" % (want[2][0], want[2][2]), rec)
    ys = dests[ds[0]]
    if len(ys) != 1 or not _fp3_untyped_out(design, ys[0]):
        return None, "the %s after the Lookup is recorded driving one untyped Outport; %s" % (want[0], rec)
    got = [n, ds[0], ys[0]]
    for m in got:
        why = _fp3_params(design, m)
        if why:
            return None, why
    return got, None


def _fp3_blocks(design, keys, asic, types):
    ""
    kmap = {n: json.loads(k) for n, k in keys}
    ok, bad = set(), {}
    for n, kk in kmap.items():
        r = _fp3_dtc(design, n, kmap, asic)
        if r is None and asic:
            r = _fp3_lut_asic(design, n, kmap)
        if r is None and kk[0] == "Sum" and kk[2][0] == "double" and len(kk[1]) == 2 and kk[1][1] == "double" and\
                str(kk[1][0]).startswith("fixdt(") and design["blocks"].get(
                    {int(l_.get("dport", 1)): l_["src"] for l_ in design["lines"] if l_["dst"] == n}.get(2), {}).get(
                        "type") == "UnitDelay":
            why = _fp3_sum_loop(design, n, types)
            d_ = [l_["src"] for l_ in design["lines"] if l_["dst"] == n and int(l_.get("dport", 1)) == 2]
            r = (None, why) if why else ([n] + d_ + [l_["dst"] for l_ in design["lines"] if l_["src"] == n and
                                                    _fp3_untyped_out(design, l_["dst"])], None)
        if r is None:
            continue
        if r[0] is None:
            bad[n] = "%s %s: %s" % (design["blocks"][n]["type"], n, r[1]) if not r[1].startswith(
                design["blocks"][n]["type"] + " ") else r[1]
        else:
            ok |= set(r[0])
    return ok, bad
















GDO_SPAN = {"fixdt(1,16,8)": {(1, 0), (1, 1), (1, -10), (1, 16), (-1, 0)},
            "fixdt(0,8,4)": {(1, 0), (1, 1), (1, -10)},
            "fixdt(1,32,16)": {(1, 0), (1, -10), (-1, 0)},
            "fixdt(1,8,0)": {(1, 0), (1, 1)},
            "fixdt(1,12,4)": {(1, 0)}}
GDO_OVERFLOW_TYPES = ("fixdt(0,8,4)",)
_GDO_REC = "recorded (recorded set, recorded set E): an Inport of %s straight into " \
           "the Gain (OutDataTypeStr double, the internal-rule parameter type, everything else at the library " \
           "default) and one untyped Outport" % " / ".join(sorted(GDO_SPAN))


class _GdoNoType(FloatError):
    ""


def gdo_param(K, t, where="design"):
    ""
    import fxgraph_lib as _G
    s, w = t[0], t[1]
    if K != K or K in (float("inf"), float("-inf")):
        raise FloatError("BAD_PARAM", where + ".Gain", "the gain must be finite")
    f = _G.fc.gain_param_fl(K, s, w, _HW["asic"])
    if f == _G.fc._BEST_PREC_FL_UNREPRESENTABLE:
        raise _GdoNoType("UNSUPPORTED", where + ".Gain", "a Gain of 0 with a fixed-point input and a double output is "
                         "not recorded" if K == 0 else "a negative Gain on an unsigned input with a double output is "
                         "recorded only where Simulink stops (fxpParameterOverflow: input %s, ParameterOverflowMsg "
                         "'error', the recorded wiring); %s" % (" / ".join(GDO_OVERFLOW_TYPES), _GDO_REC))
    return (s, w, f), _G.fc._quant_param(K, s, w, f)


def _gdo_shape(design, n, types):
    ""
    blocks = design["blocks"]
    src, dests = _fp3_wires(design)
    b = blocks[n]
    x = src[n].get(1)
    if x is None or blocks[x]["type"] != "Inport":
        return "the Gain is fed by %s; %s" % ("a " + blocks[x]["type"] if x is not None else "nothing", _GDO_REC)
    if len(dests[x]) != 1:
        return "the Inport %s also feeds other blocks; %s" % (x, _GDO_REC)
    if str(blocks[x].get("SampleTime", "-1")).strip() not in ("-1", "1"):
        return "the Inport %s has sample time %s (recorded: 1); %s" % (x, str(blocks[x]["SampleTime"]).strip(), _GDO_REC)
    if len(dests[n]) != 1 or not _fp3_untyped_out(design, dests[n][0]):
        return "the Gain drives %s; %s" % (", ".join(sorted(blocks[d]["type"] + " " + d for d in dests[n])) or
                                           "nothing", _GDO_REC)
    if str(b.get("RndMeth", "Floor")).strip() != "Floor" or str(b.get("SaturateOnIntegerOverflow", "off")).strip() != "off":
        return "RndMeth %s, saturation %s; recorded with RndMeth Floor and saturation off" % (
            str(b.get("RndMeth", "Floor")).strip(), str(b.get("SaturateOnIntegerOverflow", "off")).strip())
    if str(b.get("Multiplication", "Element-wise(K.*u)")).strip() != "Element-wise(K.*u)":
        return "Multiplication %s is not recorded for this shape" % str(b["Multiplication"]).strip()
    for m in (n, dests[n][0]):
        why = _fp3_params(design, m)
        if why:
            return why
    for k in sorted(blocks[x]):
        if k not in ("type", "SampleTime", "OutDataTypeStr"):
            return "Inport %s: parameter %s is not recorded for this shape" % (x, k)
    return None


def _gdo_form(b, t):
    return b.get("type") == "Gain" and isinstance(t, tuple) and str(b.get("OutDataTypeStr", "")).strip() == DOUBLE and\
        str(b.get("ParamDataTypeStr", INHERIT_RULE)).strip() == INHERIT_RULE


def _gdo_blocks(design, keys, types):
    ""
    blocks = design["blocks"]
    ok, bad = set(), {}
    src, dests = _fp3_wires(design)
    for n, _k in keys:
        if n not in blocks:
            continue
        b = blocks[n]
        x = src[n].get(1)
        if not _gdo_form(b, types.get(x)):
            continue
        t = types[x]
        why = None
        if tname(t) not in GDO_SPAN:
            why = "input type %s; %s" % (tname(t), _GDO_REC)
        why = why or _gdo_shape(design, n, types)
        if why is None:
            K = _const_value(b.get("Gain", "1"))
            pt, _n = gdo_param(K, t, "design.blocks." + n)
            cls = (1 if K > 0 else -1, t[1] - t[0] - 1 - pt[2])
            if cls not in GDO_SPAN[tname(t)]:
                why = "a %s gain of binade %d (parameter type %s) is not recorded for the input type %s; recorded " \
                      "there: %s (the binade is 0 for a gain in [1, 2), 1 for [2, 4), -10 for 0.001, 16 for 100001; " \
                      "recorded set)" % (
                          "positive" if K > 0 else "negative", cls[1], tname(pt), tname(t), ", ".join(
                              "%s binade %d" % ("positive" if s_ > 0 else "negative", e_)
                              for s_, e_ in sorted(GDO_SPAN[tname(t)], key=lambda c_: (-c_[0], c_[1]))))
        if why is None:
            ok |= {n, dests[n][0]}
        else:
            bad[n] = why if why.startswith("Gain ") else "Gain %s: a fixed-point input with a double output: %s" % (n, why)
    return ok, bad


def _gdo_stop(design, inputs, e):
    ""
    blocks = design["blocks"]
    n = next((m for m in blocks if e.where == "design.blocks.%s.Gain" % m), None)
    if n is None:
        return (e.where, e.message, "UNSUPPORTED")
    b = blocks[n]
    src, _dests = _fp3_wires(design)
    x = src[n].get(1)
    types = {k: t for k, (t, _v) in inputs.items()}
    K = _const_value(b.get("Gain", "1"))
    if K < 0 and x in types and isinstance(types[x], tuple) and tname(types[x]) in GDO_OVERFLOW_TYPES and\
            _gdo_form(b, types[x]) and _gdo_shape(design, n, types) is None:
        if _HW["pom"] != "error":
            return (e.where, "Gain %s: a negative gain on the unsigned input %s with a double output is recorded only "
                    "under ParameterOverflowMsg 'error' (Simulink stops there, fxpParameterOverflow); what it "
                    "computes under %r is not recorded" % (n, tname(types[x]), _HW["pom"]), "UNSUPPORTED")
        import fxgraph_lib as _G
        raise CompileError("PORT_TYPE_INVALID", e.where, "Gain %s: Gain %s does not fit the parameter type of the "
                           "internal rule, which is unsigned like the input %s (Simulink stops with "
                           "fxpParameterOverflow under its default diagnostics: the value would saturate to 0); "
                           "write a non-negative gain or use a signed input"
                           % (n, _G._fmt_num(K), tname(types[x])))
    return (e.where, "Gain %s: %s" % (n, e.message), "UNSUPPORTED")






CONSTDBL_ASIC_KEYS = {json.dumps(k_) for k_ in (
    ["Constant", [], ["Inherit: Inherit from 'Constant value'", "", "", "", "", "", "", ""], True, []],
    ["Outport", ["double"], ["Inherit: auto", "", "", "", "", "", "", ""], True, []],
    ["Delay", ["double"], ["", "", "", "", "", "", "", ""], True, ["Inherit: auto"]])}













_CDX_O = ["Inherit: auto"]
CONSTDBL_FIXED_KEYS = {json.dumps(k_): v_ for k_, v_ in (
    (["Sum", ["fixdt(1,16,8)", "double"], ["fixdt(1,16,8)", "++", "Floor", "off", "", "", "", ""], False, _CDX_O],
     ("const", "wrap1")),
    (["Sum", ["fixdt(1,16,8)", "double"], ["fixdt(1,16,8)", "+-", "Floor", "off", "", "", "", ""], False, _CDX_O],
     ("const", "wrap1")),
    (["Sum", ["fixdt(1,16,8)", "double"], ["fixdt(1,16,8)", "++", "Floor", "on", "", "", "", ""], False, _CDX_O],
     ("const", "sat")),
    (["Sum", ["fixdt(1,16,8)", "double"], ["fixdt(1,16,8)", "++", "Nearest", "off", "", "", "", ""], False, _CDX_O],
     ("const", "wrap1")),
    (["Sum", ["fixdt(1,16,0)", "double"], ["fixdt(1,16,0)", "++", "Floor", "on", "", "", "", ""], True, _CDX_O],
     ("const", "sat")),
    (["Outport", ["fixdt(1,16,0)"], ["Inherit: auto", "", "", "", "", "", "", ""], True, []],
     ("outport", None)),
    (["Product", ["fixdt(1,16,8)", "double"], ["fixdt(1,16,8)", "**", "Floor", "off", "", "", "", ""], False, _CDX_O],
     ("const", "nowrap")),
    (["Product", ["fixdt(1,16,8)", "double"], ["fixdt(1,16,8)", "**", "Nearest", "on", "", "", "", ""], False, _CDX_O],
     ("const", "sat")),
    (["Gain", ["double"], [INHERIT_RULE, "", "Floor", "off", INHERIT_RULE, "", "", ""], False, []],
     ("const", None)),
    (["Switch", ["fixdt(1,16,8)", "double", "fixdt(1,16,8)"], [INHERIT_RULE, "", "Floor", "off", "", "", "u2 >= Threshold",
                                                              ""], False, _CDX_O], ("sum_const", None)),
    (["Switch", ["fixdt(1,16,8)", "double", "fixdt(1,16,8)"], [INHERIT_RULE, "", "Floor", "off", "", "", "u2 > Threshold",
                                                              ""], True, _CDX_O], ("sum_const", None)),
    (["Saturation", ["double"], ["Inherit: Same as input", "", "Floor", "", "", "", "", ""], False, _CDX_O],
     ("sum_const", None)),
    (["Lookup1D", ["double"], ["Inherit: Same as first input", "", "Simplest", "off", "", "", "", ""], False, [],
      ["Linear point-slope", "Linear", "off", "Inherit: Same as output", "Simplest", "off", ""]],
     ("sum_const", None)))}
CONST_DEFAULT_TYPES = ("Inherit: Inherit from 'Constant value'",)


def _is_default_double_const(b):
    ""
    if not isinstance(b, dict) or b.get("type") != "Constant" or\
            str(b.get("OutDataTypeStr", CONST_DEFAULT_TYPES[0])).strip() not in CONST_DEFAULT_TYPES:
        return False
    try:
        _const_value(b.get("Value", "1"))
    except FloatError:
        return False
    return True











CDX_DTC = {"types": ("fixdt(1,16,8)",), "tuples": (("Floor", "off"), ("Nearest", "on")),
           "ConvertRealWorld": ("Real World Value (RWV)",)}


def _exact_decimal(q, f):
    ""
    neg, q = q < 0, abs(q)
    if f <= 0:
        return ("-" if neg and q else "") + str(q << -f)
    d = str(q * 5 ** f).rjust(f + 1, "0")
    t = (d[:-f] + "." + d[-f:]).rstrip("0").rstrip(".")
    return ("-" if neg and q else "") + t


def fold_const_dtc(req, design, asic):
    ""
    blocks, lines = design.get("blocks") or {}, design.get("lines") or []
    dcs = [n for n, b in blocks.items() if _is_default_double_const(b)]
    if not dcs or not all(isinstance(ln, dict) for ln in lines):
        return None, None
    new_b, vals = dict(blocks), {}
    for n in dcs:
        dsts = [ln.get("dst") for ln in lines if ln.get("src") == n]
        if not dsts or any((blocks.get(d) or {}).get("type") != "DataTypeConversion" for d in dsts):
            return None, None
        b = blocks[n]
        v = _const_value(b.get("Value", "1"))
        for d in dsts:
            c = dict(lib_defaults("DataTypeConversion"), **blocks[d])
            ot, rnd = str(c.get("OutDataTypeStr", "")).strip(), str(c.get("RndMeth", "")).strip()
            sat = str(c.get("SaturateOnIntegerOverflow", "")).strip()
            why = None
            if ot not in CDX_DTC["types"]:
                why = "OutDataTypeStr %s (recorded: %s)" % (ot, ", ".join(CDX_DTC["types"]))
            elif (rnd, sat) not in CDX_DTC["tuples"]:
                why = "RndMeth %s with saturation %s (recorded: %s)" % (rnd, sat, ", ".join(
                    "%s / %s" % t_ for t_ in CDX_DTC["tuples"]))
            elif str(c.get("ConvertRealWorld", "")).strip() not in CDX_DTC["ConvertRealWorld"]:
                why = "ConvertRealWorld %s (recorded: Real World Value (RWV))" % c.get("ConvertRealWorld")
            elif asic:
                why = "ASIC / FPGA hardware (recorded on the host only)"
            elif str(b.get("SampleTime", "inf")).strip() != "inf":
                why = "the Constant's sample time %s (recorded: inf)" % b.get("SampleTime")
            elif not math.isfinite(v):
                why = "a non-finite value %r" % v
            if why is None:
                t_ = parse_type(ot)
                q = float_to_fixed(v, t_, rnd, sat == "on")
                if sat != "on" and float_to_fixed(v, t_, rnd, True) != q:
                    why = "a value that wraps in %s with saturation off (not recorded)" % tname(t_)
            if why:
                return None, ("the Data Type Conversion %s of the double Constant %s is answered only on the recorded "
                              "conversions; here %s" % (d, n, why))
            qs = {_exact_decimal(q, t_[2])}
        if len({blocks[d]["OutDataTypeStr"].strip() + "|" + str(blocks[d].get("RndMeth")) + "|" +
                str(blocks[d].get("SaturateOnIntegerOverflow")) for d in dsts}) != 1:
            return None, ("the double Constant %s feeds conversions with different settings: not recorded" % n)
        new_b[n] = dict(b, OutDataTypeStr=str(blocks[dsts[0]]["OutDataTypeStr"]).strip(), Value=qs.pop())
        vals[n] = v
    low = dict(design, blocks=new_b)
    if looks_float(req, low):
        return None, None
    return low, vals


def _cdx_wiring(n, design, wire):
    ""
    if wire == "outport":
        return None
    blocks, lines = design["blocks"], design["lines"]
    src = {int(ln.get("dport", 1)): ln["src"] for ln in lines if ln["dst"] == n}
    port = 2 if blocks[n]["type"] == "Switch" else None
    dbl = [src[p] for p in sorted(src) if (port is None or p == port) and
           (_is_default_double_const(blocks[src[p]]) or blocks[src[p]]["type"] == "Sum")]
    what = "%s %s: its double operand is recorded only " % (blocks[n]["type"], n)

    def const_ok(c):
        return _is_default_double_const(blocks[c]) and str(blocks[c].get("SampleTime", "inf")).strip() == "inf" and\
            math.isfinite(_const_value(blocks[c].get("Value", "1")))
    if wire == "const":
        if len(dbl) == 1 and const_ok(dbl[0]):
            return None
        return what + "straight from a Constant left at its library type (sample time inf, a finite value)"
    if len(dbl) == 1 and blocks[dbl[0]]["type"] == "Sum":
        ss = [ln["src"] for ln in lines if ln["dst"] == dbl[0]]
        if len(ss) == 2 and sum(blocks[x]["type"] == "Inport" for x in ss) == 1 and sum(const_ok(x) for x in ss) == 1:
            return None
    return what + "from a Sum of one fixed-point Inport and a Constant left at its library type (sample time inf)"


def _cdx_guard(acc, to, sat, guard):
    ""
    s_, w_, f_ = to
    if not math.isfinite(acc):
        raise FloatError("UNSUPPORTED", None, "a non-finite double result (%r) into %s is not recorded for this shape"
                         % (acc, tname(to)))
    if sat or guard == "sat":
        return
    lo, hi = (-(2.0 ** (w_ - 1 - f_)), 2.0 ** (w_ - 1 - f_)) if s_ else (0.0, 2.0 ** (w_ - f_))
    period = 2.0 ** (w_ - f_)
    if guard == "nowrap" and not lo <= acc < hi:
        raise FloatError("UNSUPPORTED", None, "the double result %r overflows %s with saturation off: wrapping is not "
                         "recorded for this shape (turn saturation on, or keep the result in range)" % (acc, tname(to)))
    if guard == "wrap1" and not lo - period <= acc < hi + period:
        raise FloatError("UNSUPPORTED", None, "the double result %r is more than one period outside %s: wrapping "
                         "is recorded only just past the range" % (acc, tname(to)))










CDY_AXES = {"G4": ("B", "T", "O", "R", "S", "P", "K", "H"), "SAT": ("T", "O", "R", "P", "K", "H")}




CDY_STD = {"Sum": "++", "Product": "**", "MinMax": "max|2", "Switch": "u2 >= Threshold|0|control fixdt(1,16,0)"}
CDY_TEXT = {"B": "block", "T": "fixed-point operand type", "O": "output type", "R": "RndMeth", "S": "saturation",
            "P": "structure", "K": "constant value class", "H": "hardware"}

CDY_NOOP = {"Sum": {"AccumDataTypeStr": INHERIT_RULE}, "Product": {"Multiplication": "Element-wise(.*)"},
            "MinMax": {}, "Switch": {"InputSameDT": "off", "ZeroCross": "on"},
            "Saturation": {"ZeroCross": "on"}}
CDY_NOOP_ALL = {"SampleTime": "-1", "OutMin": "[]", "OutMax": "[]", "LockScale": "off"}
_CDY = None


def _cdy_table():
    global _CDY
    if _CDY is None:
        import os
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "constdbl_cross.json")
        _CDY = json.load(open(p)) if os.path.exists(p) else {"regions": {}}
    return _CDY


def cdy_const_class(text):
    ""
    import fxnum
    from fractions import Fraction
    c = fxnum.canonical(str(text), "scalar")
    if isinstance(c, fxnum.NumError):
        raise FloatError(c.code, None, c.message)
    v = float(str(c))
    exact = Fraction(str(c)) == Fraction(v) if math.isfinite(v) else False
    fb = 0
    if exact:
        q = Fraction(v)
        while q.denominator > 1:
            q, fb = q * 2, fb + 1
    return ("integer" if exact and fb == 0 else "exact fraction" if exact else "non-representable"), v, fb


def _cdy_params(bt, b, axis_params):
    ""
    ok = dict(CDY_NOOP_ALL, **CDY_NOOP.get(bt, {}))
    for k in sorted(b):
        if k in ("type",) or k in axis_params:
            continue
        v = str(b[k]).strip()
        if k in ok and v == ok[k]:
            continue
        return "parameter %s %r is not recorded for this shape%s" % (k, v, (" (recorded: %s)" % ok[k]) if k in ok else "")
    return None


def _cdy_shape(n, design, asic):
    ""
    blocks, lines = design["blocks"], design["lines"]
    types = _HW.get("key_types") or {}
    b0 = blocks.get(n)
    if not isinstance(b0, dict):
        return None
    bt = b0.get("type")
    if bt not in ("Sum", "Product", "MinMax", "Switch", "Saturation"):
        return None
    b = dict(lib_defaults(bt), **b0)
    src = {int(ln.get("dport", 1)): ln["src"] for ln in lines if ln["dst"] == n}
    outs = [ln["dst"] for ln in lines if ln["src"] == n]

    def dconst(c):
        return c in blocks and _is_default_double_const(blocks[c])

    def fixed_in(c):
        return c in blocks and blocks[c].get("type") == "Inport" and isinstance(types.get(c), tuple)

    def out_why(blk):
        if len(outs) == 1 and blocks[outs[0]].get("type") == "Outport" and\
                str(blocks[outs[0]].get("OutDataTypeStr", "Inherit: auto")).strip() == "Inherit: auto":
            return None
        return "%s %s feeds %s; recorded: only an untyped Outport" % (blocks[blk]["type"], blk, ", ".join(
            "%s %s" % (blocks[d].get("type"), d) for d in outs) or "nothing")

    def const_axes(c):
        kb = blocks[c]
        if str(kb.get("SampleTime", "inf")).strip() != "inf":
            return None, "the Constant %s has sample time %s (recorded: sample time inf)" % (c, kb.get("SampleTime"))
        cls, v, fb = cdy_const_class(kb.get("Value", "1"))
        if not math.isfinite(v):
            return None, "the Constant %s is not finite" % c
        return (cls, (str(kb.get("Value", "1")).strip(), v, fb)), None
    H = "ASIC" if asic else "host"
    if bt in ("Sum", "Product", "MinMax", "Switch"):
        to = parse_type(str(b.get("OutDataTypeStr", INHERIT_RULE)).strip())
        if not isinstance(to, tuple):
            return None
        ports = sorted(src)
        if bt == "Switch":
            if ports != [1, 2, 3] or not any(dconst(src[p]) for p in (1, 3)):
                return None
            k_, c_, x_ = src[1], src[2], src[3]
            if not (dconst(k_) and fixed_in(x_) and fixed_in(c_)):
                return "G4", None, ("Switch %s: recorded only with the double Constant on data port 1, a fixed-point "
                                    "Inport on the control port 2 and one on data port 3" % n)
            P = "%s|%s|control %s" % (str(b.get("Criteria")).strip(), str(b.get("Threshold")).strip(),
                                      tname(types[c_]))
            axp = ("OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "Criteria", "Threshold")
        else:
            if ports != [1, 2] or not any(dconst(src[p]) for p in ports):
                return None
            x_, k_ = src[1], src[2]
            if not (fixed_in(x_) and dconst(k_)):
                return "G4", None, ("%s %s: recorded only with a fixed-point Inport on port 1 and the double Constant "
                                    "on port 2" % (bt, n))
            ops = str(b.get("Inputs")).replace("|", "").strip()
            if bt in ("Sum", "Product") and ops.isdigit():
                ops = ("+" if bt == "Sum" else "*") * int(ops)
            P = ops if bt != "MinMax" else "%s|%s" % (str(b.get("Function")).strip(), ops)
            axp = ("OutDataTypeStr", "RndMeth", "SaturateOnIntegerOverflow", "Inputs", "Function")
        why = _cdy_params(bt, b, axp) or out_why(n)
        ka, kw = const_axes(k_)
        why = why or kw
        if why:
            return "G4", None, "%s %s: %s" % (bt, n, why) if not why.startswith(bt) else why
        return "G4", {"B": bt, "T": tname(types[x_]), "O": tname(to), "R": str(b.get("RndMeth")).strip(),
                      "S": str(b.get("SaturateOnIntegerOverflow")).strip(), "P": "std" if CDY_STD[bt] == P else P, "K": ka[0], "H": H,
                      "_k": ka[1]}, None
    if bt == "Saturation":
        s_ = src.get(1)
        if sorted(src) != [1] or s_ not in blocks or blocks[s_].get("type") != "Sum" or types.get(s_) != DOUBLE:
            return None
        ot = str(b.get("OutDataTypeStr", "Inherit: Same as input")).strip()
        to = parse_type(ot) if ot != "Inherit: Same as input" else ot
        if not (isinstance(to, tuple) or to == "Inherit: Same as input"):
            return None
        sb = dict(lib_defaults("Sum"), **blocks[s_])
        ss = {int(ln.get("dport", 1)): ln["src"] for ln in lines if ln["dst"] == s_}
        if sorted(ss) != [1, 2] or not (fixed_in(ss[1]) and dconst(ss[2])):
            return "SAT", None, ("Saturation %s: recorded only after a Sum of a fixed-point Inport (port 1) and a "
                                 "double Constant (port 2)" % n)
        so = [ln["dst"] for ln in lines if ln["src"] == s_]
        why = _cdy_params("Sum", sb, ("OutDataTypeStr", "Inputs", "RndMeth", "SaturateOnIntegerOverflow"))
        why = ("the Sum %s: %s" % (s_, why)) if why else None
        if not why and so != [n]:
            why = "the Sum %s also feeds other blocks (not recorded)" % s_
        why = why or _cdy_params(bt, b, ("OutDataTypeStr", "RndMeth", "UpperLimit", "LowerLimit")) or out_why(n)
        ka, kw = const_axes(ss[2])
        why = why or kw
        if why:
            return "SAT", None, "Saturation %s: %s" % (n, why)
        P = "Sum %s|%s|%s|%s" % (str(sb.get("Inputs")).strip(), str(sb.get("OutDataTypeStr")).strip(),
                                 str(sb.get("RndMeth")).strip(), str(sb.get("SaturateOnIntegerOverflow")).strip())
        return "SAT", {"T": tname(types[ss[1]]), "O": to if isinstance(to, str) else tname(to),
                       "R": str(b.get("RndMeth")).strip(), "P": P, "K": ka[0], "H": H, "_k": ka[1]}, None
    return None


def cdy_pairs(region, designs):
    ""
    ax = CDY_AXES[region]
    out = set()
    for d in designs:
        for i, X in enumerate(ax):
            for Y in ax[i + 1:]:
                out.add(json.dumps([X, d[X], Y, d[Y]]))
    return out


def _cdy_covered(region, axes):
    ""
    reg = _cdy_table()["regions"].get(region)
    if not reg:
        return "this shape has no recorded controlled cross"
    lit, v, fb = axes["_k"]
    kb = reg["k"].get(axes["K"])
    if kb is None:
        return "a constant of class '%s' (%s) is not in a recorded cross (recorded: %s)" % (
            axes["K"], lit, ", ".join("%s up to %s" % (c, x[0]) for c, x in sorted(reg["k"].items())))
    if not 0 < v <= kb[0] or fb > kb[1]:
        return "the constant %s is outside its class '%s' as recorded (positive, at most %r, at most %d fraction " \
               "bits)" % (lit, axes["K"], kb[0], kb[1])
    pairs = {tuple(json.loads(p)) for p in reg["pairs"]}
    ax = CDY_AXES[region]
    for i, X in enumerate(ax):
        for Y in ax[i + 1:]:
            if (X, axes[X], Y, axes[Y]) in pairs:
                continue
            seen = sorted({p[3] for p in pairs if p[:3] == (X, axes[X], Y)})
            return "%s %s with %s %s is not recorded together in a controlled cross (recorded with %s %s: %s)" % (
                CDY_TEXT[X], axes[X], CDY_TEXT[Y], axes[Y], CDY_TEXT[X], axes[X], ", ".join(seen) or "nothing")
    return None






_BPSW_R = [INHERIT_RULE, "", "Floor", "off", "", "", "", ""]
BPSW_KEYS = {json.dumps(k_) for a_ in (False, True) for k_ in (
    ["Constant", [], [BACKPROP, "", "", "", "", "", "", ""], a_, []],
    ["DataTypeConversion", ["fixdt(1,16,4)"], [BACKPROP, "", "Floor", "off", "", "Real World Value (RWV)", "", ""], a_,
     []],
    ["Sum", ["fixdt(1,17,0)", "double"], [INHERIT_RULE, "++", "Floor", "off", "", "", "", ""], a_, []],
    ["MinMax", ["fixdt(1,17,0)", "double"], [INHERIT_RULE, "2", "Floor", "off", "", "", "", "max"], a_, []],
    ["UnitDelay", ["double"], ["", "", "", "", "", "", "", ""], a_, []],
    ["Abs", ["double"], ["Inherit: Same as input", "", "Floor", "off", "", "", "", ""], a_, []],
    ["Saturation", ["double"], ["", "", "Floor", "", "", "", "", ""], a_, []],
    ["UnaryMinus", ["double"], ["", "", "", "off", "", "", "", ""], a_, []],
    ["Switch", ["fixdt(1,8,0)", "double", "fixdt(1,8,0)"], _BPSW_R[:6] + ["u2 > Threshold", ""], a_,
     ["Inherit: auto"]],
    ["Outport", ["fixdt(1,8,0)"], ["Inherit: auto", "", "", "", "", "", "", ""], a_, []])}


def _bp_switch_blocks(design):
    ""
    blocks, lines = design["blocks"], design["lines"]
    out = set()
    for n in blocks:
        ch = _bp_switch_ctl_chain(n, blocks, lines)
        if ch:
            out |= set(ch)
            out |= {ln["dst"] for ln in lines if ln["src"] == ch[-1] and blocks[ln["dst"]]["type"] == "Outport"}
    return out


def _fixed_table_double_asic_ok(k):
    ""
    kk = json.loads(k)
    return kk[0] == "Lookup1D" and len(kk) == 6 and kk[1] == ["fixdt(1,24,0)"] and\
        [str(x or d_) for x, d_ in zip(kk[5][:5], ("", "Clip", "off", "", "Simplest"))] in (["Nearest", "Clip", "off", "fixdt(1,16,10)", r_] for r_ in ("Nearest", "Floor"))


def _ps_same_asic_ok(k):
    ""
    kk = json.loads(k)
    m = re.match(r"^fixdt\(([01]),(\d+),(-?\d+)\)$", str(kk[2][0]).replace(" ", ""))
    return kk[0] in ("Lookup1D", "Lookup2D") and m is not None and int(m.group(2)) in (8, 16, 32) and\
        str(kk[5][4]) in PS_SAME_ASIC_RND


def _ps_same_out_key(k):
    ""
    kk = json.loads(k)
    if kk[0] not in ("Lookup1D", "Lookup2D", "LookupND") or len(kk) != 6:
        return False
    return all(t in FLOATS for t in kk[1]) and str(kk[2][0]).startswith("fixdt(") and kk[5][0] == "Linear point-slope"


def _float_inputs(req, design):
    ""
    import struct as _st
    out = {}
    for n, b in design["blocks"].items():
        if b.get("type") != "Inport":
            continue
        v = (req.get("inputs") or {}).get(n)
        if not isinstance(v, dict):
            raise FloatError("BAD_INPUT", "inputs." + n, "input %s is required" % n)
        t = v.get("type")
        if t in FLOATS:
            if "hex" in v:
                fmt = ">d" if t == DOUBLE else ">f"
                for k_, h_ in enumerate(v["hex"]):




                    b_ = int(str(h_), 16)
                    ew, mw = (11, 52) if t == DOUBLE else (8, 23)
                    e_, m_ = (b_ >> mw) & ((1 << ew) - 1), b_ & ((1 << mw) - 1)
                    if e_ == (1 << ew) - 1 and m_ and not (m_ >> (mw - 1)) & 1:
                        raise FloatError("UNSUPPORTED", "inputs.%s.hex[%d]" % (n, k_), "a signalling NaN input (%s): "
                                         "Simulink quietens it in some blocks and not in others; give a quiet NaN "
                                         "(quiet bit set) or a number" % h_)
                xs = [_st.unpack(fmt, bytes.fromhex(str(h)))[0] for h in v["hex"]]
            else:
                xs = [float(x) for x in v.get("vals", [])]
            out[n] = (t, [F.to_single(x) if t == SINGLE else x for x in xs])
        elif t == BOOL:
            out[n] = (BOOL, [1 if x else 0 for x in v.get("ints", [])])
        else:
            tt = t if isinstance(t, dict) else v
            out[n] = ((int(tt["s"]), int(tt["wl"]), int(tt["fl"])), [int(x) for x in v.get("ints", [])])
    return out


def _float_record(req, design):
    ""
    import fxgraph_lib as _G
    blocks = design["blocks"]
    outports = sorted(n for n, b in blocks.items() if b.get("type") == "Outport")
    want = req.get("outputs", "outports")
    if want == "outports":
        return outports
    if want == "all":
        return sorted(n for n, b in blocks.items() if b.get("type") != "Outport" and
                      not any(ch in n for ch in _G.RESERVED_CHARS)) + outports
    if isinstance(want, list) and all(isinstance(x, str) for x in want):
        for x in want:
            if x not in blocks:
                raise FloatError("BAD_PARAM", "outputs", "unknown block %r" % x)
        return list(dict.fromkeys(want))
    raise FloatError("BAD_PARAM", "outputs", "outports, all, or a list of block names")


def looks_float(req, design):
    ""
    for v in (req.get("inputs") or {}).values():
        if isinstance(v, dict) and v.get("type") in FLOATS:
            return True
    for b in design.get("blocks", {}).values():
        if not isinstance(b, dict):
            continue
        for k in ("OutDataTypeStr", "ParamDataTypeStr"):
            if str(b.get(k, "")).strip() in FLOATS:
                return True
        if b.get("type") in ("Constant", "DataTypeConversion") and "OutDataTypeStr" not in b:
            return True
        if str(b.get("OutDataTypeStr", "")).strip() == BACKPROP:
            return True
    return False



def _key_text(k):
    ""
    kk = json.loads(k)
    bt, ts, ps = kk[0], kk[1], kk[2]
    parts = ["inputs " + ", ".join(ts)] if ts else []
    parts += ["%s %s" % (name, v) for name, v in zip(KEY_PARAMS, ps) if v not in ("", None)]
    if len(kk) > 5:
        parts += ["%s %s" % (name, v) for name, v in zip(LOOKUP_KEY_PARAMS, kk[5]) if v not in ("", None)]
    parts.append("ASIC / FPGA" if kk[3] else "host")
    return bt + " (" + "; ".join(parts) + ")"


def const_double_cause(design, why, fold_why=None):
    ""
    blocks = design.get("blocks") or {}
    if not any(_is_default_double_const(b) for b in blocks.values()):
        return None
    if fold_why:
        return {"code": "UNSUPPORTED", "where": None, "tail": ": " + fold_why}
    if not why:
        return None
    where, msg = why[0], str(why[1])
    code = why[2] if len(why) > 2 else None
    n = where.split(".")[2] if str(where or "").startswith("design.blocks.") and len(where.split(".")) > 2 else None
    b = blocks.get(n) or {}
    if code not in (None, "UNSUPPORTED"):


        return {"code": code, "where": where, "message": "%s; the signal is double because a Constant left at its "
                "library type compiles to double and the blocks it feeds inherit it" % msg}
    if n is not None and _is_default_double_const(b):
        where = None
    head = ": the blocks it feeds compute in double, and the floating-point path answers only the recorded shapes " \
           "(docs GRAPH.md, Floating-point signals); "
    if msg.startswith("this block's floating-point shape is not recorded: ") and n is not None:
        k = msg.split(": ", 1)[1]
        try:
            txt = _key_text(k)
        except ValueError:
            txt = k
        return {"code": "UNSUPPORTED", "where": where, "tail": head + "%s %s is not one of them: %s" % (b.get(
            "type"), n, txt)}
    if "with no floating-point input is not on the float path" in msg or "fixed-point Constant is not on the float"\
            in msg:
        return {"code": "UNSUPPORTED", "where": where, "tail": head + "here %s %s computes on fixed-point signals "
                "only, and a design that goes on in fixed point after a double part is answered only for a double "
                "Constant straight into the recorded Data Type Conversions" % (b.get("type"), n)}
    return {"code": "UNSUPPORTED", "where": where, "tail": head + "here " + msg}


FLOAT_PERIODS = ("1",)
FLOAT_PERIOD_DTI = "0.1"


def _entry_own(where, msg):
    e = FloatError("UNSUPPORTED", where, msg)
    e.float_entry = True
    return e


def entry_check(design, hw):
    ""
    import fxgraph_lib as _G
    import fxvector as _V
    try:
        _G.check_line_drivers(design)
        for n, b in design["blocks"].items():
            if b.get("type") == "Outport" and b.get("PortDimensions") not in (None, "") and _V._dims2(b, n)[0] > 1:
                return _entry_own("design.blocks." + n + ".PortDimensions",
                                  "a vector Outport on floating-point signals is not implemented")
            period = str(b.get("SampleTime", "-1")).strip()
            if period.startswith("[") != period.endswith("]"):
                return FloatError("BAD_PARAM", "design.blocks." + n + ".SampleTime", "unbalanced sample-time brackets")
            if not period.startswith("[") and ("," in period or len(period.split()) > 1):
                return _entry_own("design.blocks." + n + ".SampleTime",
                                  "use a scalar sample period or a bracketed [period offset] pair")
        _V.check_ports(design)
        if _V.has_vectors(design):
            n_ = next((n for n, b in sorted(design["blocks"].items()) if isinstance(b, dict) and (
                b.get("type") in _V.STRUCT or _V._dims2(b, n)[0] > 1 or any(
                    k in b and _V._pmat(b[k]) for k in _V.VECPARAM.get(b.get("type"), ())))), None)
            return _entry_own("design.blocks." + n_ if n_ else "design", "vector signals (a port "
                              "width above 1, a vector parameter or a structural block such as Mux) with "
                              "floating-point signals are not implemented: every float recording is scalar")
        d = _G.Design(design, hw)
    except _G.GraphError as e:
        if e.code == "UNSUPPORTED" and str(e.where or "").endswith(".SampleTime"):
            return _entry_own(e.where, e.message)
        return FloatError(e.code, e.where, e.message)
    blocks = design["blocks"]
    if d.multirate:
        return _entry_own("design.blocks", "a multirate design (blocks at different sample times, or a "
                          "sample-time offset) with floating-point signals is not implemented: every float recording "
                          "runs at one period")
    per = set()
    for n, b in sorted(blocks.items()):
        v = str(b.get("SampleTime", "-1")).strip()
        if v in ("-1", "", "inf", "Inf"):
            continue
        m = re.match(r"^\[?\s*([^\s,\]]+)\s*(?:[ ,]\s*[^\s\]]+)?\s*\]?$", v)
        per.add((float(m.group(1)) if m else v, n))
    ps = {p for p, _n in per}
    if ps and ps != {1.0}:
        p, n = sorted(per, key=lambda x: str(x))[0]
        dti_only = all(b.get("type") in ("Inport", "Outport", "DiscreteIntegrator") for b in blocks.values())
        if not (ps == {float(FLOAT_PERIOD_DTI)} and dti_only):
            return _entry_own("design.blocks.%s.SampleTime" % n, "sample period %s with floating-point "
                              "signals is not recorded (recorded: period 1; period 0.1 only for a Discrete-Time "
                              "Integrator between Inport and Outport)" % blocks[n].get("SampleTime"))
    return None


def handle(req, design, asic):
    ""
    _HW["why"] = None
    try:
        ins = _float_inputs(req, design)
    except FloatError as e:
        if e.code == "UNSUPPORTED" and "signalling NaN" in str(e.message):
            raise
        return None
    except (KeyError, TypeError, ValueError):
        return None
    import fxgraph_lib as _G
    try:
        _G._check_hw(req.get("hw"))
    except _G.GraphError as e:
        raise FloatError(e.code, e.where, e.message)
    _HW["pom"] = str((req.get("hw") or {}).get("ParameterOverflowMsg", _G.PARAM_OVERFLOW_DEFAULT)).strip()
    _HW["notes"] = None

    float_in = any(t in FLOATS for t, _v in ins.values())
    chk = entry_check(design, req.get("hw")) if float_in else None
    if chk is not None:
        raise chk
    ok, why = in_domain(design, ins, asic)
    _HW["why"] = None if ok else why
    if not ok and len(why) > 2 and why[2] not in ("UNSUPPORTED", None) and str(why[0] or "").startswith(
            "design.blocks.") and (design.get("blocks", {}).get(str(why[0]).split(".")[2]) or {}).get("type") ==\
            "Lookup1D" and str(design["blocks"][str(why[0]).split(".")[2]].get("OutDataTypeStr", "")).strip() == BACKPROP:


        raise FloatError(why[2], why[0], why[1])
    if not ok:
        named = any(str(b.get(k, "")).strip() in FLOATS for b in design.get("blocks", {}).values()
                    if isinstance(b, dict) for k in ("OutDataTypeStr", "ParamDataTypeStr"))
        if named or float_in:
            if not float_in:
                chk = entry_check(design, req.get("hw"))
            if chk is not None and (chk.code != "UNSUPPORTED" or getattr(chk, "float_entry", False)):


                raise chk




            if len(why) > 2 and why[2] not in ("UNSUPPORTED", None):


                raise FloatError(why[2], why[0] or "design", why[1])
            raise FloatError("UNSUPPORTED", why[0] or "design", "%s; floating-point signals are answered only on "
                             "the recorded shapes (the recorded forms)" % why[1])
        return None
    if not float_in:
        chk = entry_check(design, req.get("hw"))
    if chk is not None:
        raise chk
    lens = {len(v) for _t, v in ins.values()}
    n_in = min(lens) if lens else None
    n = req.get("nsteps", n_in)
    if n is None:
        raise FloatError("MISSING_FIELD", "nsteps", "nsteps is required when the design has no Inport")
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= _G.MAX_STEPS:
        raise FloatError("LIMIT_EXCEEDED", "nsteps", "1..%d steps" % _G.MAX_STEPS)
    if n_in is not None and n > n_in:
        raise FloatError("BAD_INPUT", "nsteps", "nsteps exceeds the input length %d" % n_in)

    ins = {k: (t, v[:n]) for k, (t, v) in ins.items()}
    _HW["notes"] = {}
    _HW["warn"] = []
    try:
        outs, types = _simulate(design, ins, n, record=_float_record(req, design))
    except CompileError:
        raise
    except FloatError as e:
        if not float_in:
            _HW["why"] = (e.where, e.message, e.code)
            return None
        raise
    finally:
        _HW["cdx_guard"] = {}
    notes, _HW["notes"] = _HW["notes"], None
    warns, _HW["warn"] = _HW["warn"], None
    if not any(t in FLOATS for t in types.values()):



        return None
    _check_port_types(design, types)
    eng = req.get("engine", "auto")
    if eng not in ("auto", "c", "python"):
        raise FloatError("BAD_PARAM", "engine", "auto, c or python")
    if eng == "c":
        raise FloatError("UNSUPPORTED_WIDTH", "engine", "floating-point signals run on the Python engine only (no "
                         "C-core form); use engine auto or python")

    for k, what in (("diagnostics", "per-block overflow / saturation diagnostics"), ("cost", "the hardware cost report")):
        if k in req and not isinstance(req[k], bool):
            raise FloatError("BAD_PARAM", k, "true or false")
        if req.get(k) is True:
            raise FloatError("UNSUPPORTED", k, "%s are not implemented on the floating-point path (designs with double "
                             "/ single signals); leave %s out or false" % (what, k))
    if "stop_time" in req:
        raise FloatError("BAD_PARAM", "stop_time", "only for multirate designs (use nsteps)")
    rec = _float_record(req, design)
    res = {}
    nan_out = {}
    for o in rec:
        t, vs = outs[o]
        if t in FLOATS and any(math.isnan(x) for x in vs):


            nan_out[o] = [k for k, x in enumerate(vs) if math.isnan(x)]
        if t in FLOATS:
            res[o] = {"type": t, "vals": [None if (math.isnan(x) or math.isinf(x)) else x for x in vs],
                      "hex": [bits(x, t) for x in vs]}
        elif t == BOOL:
            res[o] = {"type": "boolean", "bool": vs}
        else:
            res[o] = {"type": tname(t), "s": t[0], "wl": t[1], "fl": t[2], "ints": vs}
    extra_ = {}
    if nan_out:


        extra_["nan_outputs"] = {"steps": nan_out, "message": "these output samples are NaN; their bit patterns follow "
                                 "Simulink on x86-64 (Windows); on ARM (Mac) the sign of a NaN from 0/0, x - NaN or -NaN "
                                 "differs -- compare NaN samples by value (isnan) when checking on another platform"}
    return dict(extra_, **{"status": "ok", "compiled_types": {b: tname(t) for b, t in sorted(types.items()) if PL_F not in b},
            "parameter_quantization": {k: v for k, v in sorted(notes.items())},
            "outputs": res,


            **({"simulink_warnings": {"expected": sorted(warns, key=lambda e: (e["block"], e["id"])), "unchecked": []}}
               if any(design["blocks"][x].get("type") == "Delay" and
                      str(design["blocks"][x].get("DelayLengthSource", "Dialog")).strip() == "Input port"
                      for x in design["blocks"]) else {}),
            "metrics": {"nsteps": n, "nblocks": len(design["blocks"]), "engine": "python-float"},
            "note": "floating-point signals: values in vals (null for NaN / Inf), exact IEEE bit patterns in hex"})
