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
        if t == ft:
            return v
        if ft == SINGLE:
            return F.to_single(v)
        return F.quiet_nan(v) if math.isnan(v) else v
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
        raise FloatError("UNSUPPORTED", where, "%s with no floating-point input is not on the float path" % bt)
    raise FloatError("UNSUPPORTED", where + ".OutDataTypeStr", "%s output rule %r with floating-point signals is "
                     "not recorded" % (bt, ot))


def _arith(vals, ts, ops, to, op_fn, rnd, sat):
    ""


    work = DOUBLE if (to not in FLOATS or DOUBLE in ts) else to
    acc = 0.0 if op_fn is _sum_op and "+" not in ops else None
    for v, t, o in zip(vals, ts, ops):
        x = to_float(v, t, work)
        if acc is None:
            acc = op_fn(None, x, o, work)
        else:
            acc = op_fn(acc, x, o, work)
    if to in FLOATS:
        return F.to_single(acc) if to == SINGLE else acc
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


def _check_arithmetic_nan(bt, b, xs, out, where):
    ""
    for i, value in enumerate(out):
        if not math.isnan(value):
            continue
        if bt == "UnaryMinus":
            reason = "the sign of a negated NaN is platform-dependent"
        else:
            operands = [values[i] for values in xs]
            nan_ports = [port for port, x in enumerate(operands) if math.isnan(x)]
            if bt == "Gain" and nan_ports:

                continue
            if len(nan_ports) == 1 and len(operands) == 2:
                ops = _norm(bt, "Inputs", b["Inputs"])
                if bt == "Sum" and ops[nan_ports[0]] == "+":
                    continue
                if bt == "Product" and (ops == "**" or (ops == "*/" and operands[1] != 0)):
                    continue
            reason = ("invalid arithmetic can produce different native NaN signs" if not nan_ports else
                      "a common native NaN sign and payload is not established for this operand order")
        raise FloatError("UNSUPPORTED", where, "%s at sample %d: %s" % (bt, i, reason))


def _evaluate_block(name, block, blocks, dests, ports, types, inputs, nsteps, check_values, overflow_mode):
    bt = block["type"]
    where = "design.blocks." + name
    params = dict(lib_defaults(bt), **block)
    if bt in ("Sum", "Product", "MinMax", "Switch"):
        _check_float_ports(bt, params, ports, where)
    if bt == "DiscreteIntegrator" and types and types[0] in FLOATS:
        return _dti_float(block, types, inputs, where)
    bp = _backprop(name, params, blocks, dests, where)
    if bp:
        params["OutDataTypeStr"] = bp
    if bt in LOOKUPS:
        return _lookup(bt, params, types, inputs, nsteps, where, check_values)
    if bt == "DirectLookupND":
        return _direct_lookup(params, types, inputs, ports, where)
    out_type, values = _block(bt, params, types, inputs, nsteps, where, overflow_mode)
    if check_values and out_type in FLOATS and bt in ("Sum", "Product", "Gain", "UnaryMinus"):
        _check_arithmetic_nan(bt, params, inputs, values, where)
    return out_type, values


def simulate(design, inputs, nsteps, clock=None, *, check_values=True, overflow_mode="error"):
    ""
    design = _lower_pl(design)
    if clock is not None:
        return _simulate_clocked(design, inputs, clock["stop"], check_values, overflow_mode)
    blocks, lines = design["blocks"], design["lines"]
    _HW["period"] = _single_period(blocks)
    _HW["dti_only"] = all(b.get("type") in ("Inport", "Outport", "DiscreteIntegrator") for b in blocks.values())
    src = {n: {} for n in blocks}
    for ln in lines:
        src[ln["dst"]][int(ln.get("dport", 1))] = ln["src"]
    dests = {n: [ln["dst"] for ln in lines if ln["src"] == n] for n in blocks}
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
                ts = [types[i] for i in ins]
                xs = [vals[i] for i in ins]
                types[n], vals[n] = _evaluate_block(n, b, blocks, dests[n], sorted(src[n]), ts, xs,
                                                    nsteps, check_values, overflow_mode)
        if not progress:
            raise FloatError("UNSUPPORTED", "design", "a feedback loop with floating-point signals is not recorded")
    outs = {n: (types[n], vals[n]) for n in blocks if blocks[n]["type"] == "Outport"}
    return outs, types


def _st_parse(b, n, inport=False):
    ""
    import fxgraph_lib as _G
    import fxmultirate as _MR
    v = str(b.get("SampleTime", "inf" if b.get("type") == "Constant" else "-1")).strip()
    if v in ("inf", "Inf"):
        if b.get("type") != "Constant":
            raise FloatError("BAD_PARAM", "design.blocks.%s.SampleTime" % n, "infinite sample time on %s: Simulink "
                             "accepts inf on constant blocks only (InvTsParamSetting_Constant)" % b.get("type"))
        return None
    try:
        t, o = _MR._sample_time(b, "design.blocks." + n, with_offset=True)
    except _G.GraphError as e:
        raise FloatError(e.code, e.where, e.message)
    if t is None:
        return None
    if o and not inport:
        raise FloatError("UNSUPPORTED_RATE", "design.blocks.%s.SampleTime" % n, "a sample-time offset on %s on the "
                         "floating-point path is not recorded (Inports only)" % b.get("type"))
    return t, o


def _simulate_clocked(design, inputs, stop, check_values, overflow_mode):
    ""
    from fractions import Fraction as _Fr
    blocks, lines = design["blocks"], design["lines"]
    _HW["period"] = None
    src = {n: {} for n in blocks}
    for ln in lines:
        src[ln["dst"]][int(ln.get("dport", 1))] = ln["src"]
    dests = {n: [ln["dst"] for ln in lines if ln["src"] == n] for n in blocks}
    types, vals, clk, done = {}, {}, {}, set()

    def hits(P, o):
        out, t = [], o
        while t <= stop:
            out.append(t)
            t += P
        return out

    for n, (t, v) in inputs.items():
        P, o = _st_parse(blocks[n], n, inport=True) or (_Fr(1), _Fr(0))
        hs = hits(P, o)
        if len(v) < len(hs):
            raise FloatError("BAD_INPUT", "inputs." + n, "input %s has %d samples; its period %s up to stop_time %s "
                             "needs %d" % (n, len(v), P, stop, len(hs)))
        types[n], vals[n], clk[n] = t, v[:len(hs)], (P, o, hs)
        done.add(n)
    pending = [n for n in blocks if n not in done]
    while pending:
        progress = False
        for n in list(pending):
            ins = [src[n][k] for k in sorted(src[n])]
            if not all(i in done for i in ins):
                continue
            done.add(n)
            pending.remove(n)
            progress = True
            b = blocks[n]
            bt, where = b["type"], "design.blocks." + n
            own = None if any(ch in n for ch in "\x1d\x1e\x1f") else _st_parse(b, n)
            if own is not None and bt == "Constant":
                raise FloatError("UNSUPPORTED_RATE", where + ".SampleTime", "a Constant with its own sample time on "
                                 "the floating-point path is not recorded (inf / inherited only)")
            rin = sorted({clk[i][:2] for i in ins if clk[i] is not None})
            if own is None:
                if len(rin) > 1:
                    raise FloatError("UNSUPPORTED_RATE", where, "%s inherits its rate from inputs at different sample "
                                     "times (%s); on the floating-point path that is not recorded -- give the block "
                                     "its own SampleTime or bring the inputs to one rate" % (
                                         bt, ", ".join("[%s %s]" % r for r in rin)))
                own = rin[0] if rin else None
            else:
                for i in ins:
                    if clk[i] is None:
                        continue
                    Pi, oi, _h = clk[i]
                    if oi != own[1] or ((own[0] / Pi).denominator != 1):
                        raise FloatError("UNSUPPORTED_RATE", where, "%s at period %s reads %s at [%s %s]: the input has "
                                         "no sample at each of the block's hits (Simulink would hold it); that is "
                                         "not recorded on the floating-point path -- bring the input to the block's "
                                         "rate first" % (bt, own[0], i, Pi, oi))
            hs = hits(*own) if own is not None else [None]
            xs = []
            for i in ins:
                if clk[i] is None:
                    xs.append([vals[i][0]] * len(hs))
                else:
                    Pi, oi, _h = clk[i]
                    xs.append([vals[i][int((t_ - oi) / Pi)] for t_ in hs])
            ts = [types[i] for i in ins]
            types[n], vals[n] = _evaluate_block(n, b, blocks, dests[n], sorted(src[n]), ts, xs,
                                                len(hs), check_values, overflow_mode)
            clk[n] = (own[0], own[1], hs) if own is not None else None
        if not progress:
            raise FloatError("UNSUPPORTED", "design", "a feedback loop with floating-point signals is not recorded")
    outs = {}
    for n in blocks:
        if blocks[n]["type"] != "Outport":
            continue
        if clk[n] is None:
            raise FloatError("UNSUPPORTED_RATE", "design.blocks." + n, "an output fed by constants only in a multirate "
                             "design on the floating-point path is not recorded")
        outs[n] = (types[n], vals[n], clk[n])
    return outs, types


BACKPROP = "Inherit: Inherit via back propagation"


def _backprop(n, b, blocks, dst, where):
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
    if b["type"] == "InterpolationUsingPrelookup" and dst and all(
            blocks[d]["type"] == "Outport" and str(blocks[d].get("OutDataTypeStr", "Inherit: auto")).strip() in
            ("Inherit: auto", BACKPROP) for d in dst):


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


_HW = {"asic": False}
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


def _check_float_ports(bt, b, ports, where):
    import blockspec
    import fxnum
    if bt == "Switch":
        count = 3
    else:
        raw = str(b["Inputs"]).strip()
        signs = blockspec.PORT_COUNTS[bt][1]
        if bt in ("Sum", "Product") and raw and set(raw) <= set("+-*/|") and set(raw) - set(signs):
            raise FloatError("BAD_PARAM", where + ".Inputs", "%s does not accept this combination of "
                             "port operators: %r" % (bt, raw))
        if bt == "Product" and "|" in raw:
            raise FloatError("UNSUPPORTED", where + ".Inputs", "Product port separators are not recorded")
        value = fxnum.port_count(raw, signs)
        if isinstance(value, fxnum.NumError):
            raise FloatError(value.code, where + ".Inputs", value.message)
        count = int(value) if value.isdigit() else len(value.replace("|", ""))
        if not count or (bt == "MinMax" and not value.isdigit()):
            raise FloatError("BAD_PARAM", where + ".Inputs", "Expected a positive input count")
        b["Inputs"] = value
    if len(ports) != count or any(port != i for i, port in enumerate(ports, 1)):
        raise FloatError("UNSUPPORTED", where, "%s requires connections to ports 1 through %d for this setting"
                         % (bt, count))


def _single_parameter(value, where, mode):
    rounded = F.to_single(value)
    if math.isinf(rounded) and mode == "error":
        raise FloatError("PORT_TYPE_INVALID", where, "Parameter exceeds the single range "
                         "(SimulinkFixedPoint:util:fxpParameterOverflow)")
    return rounded


def _switch_threshold(b, control, where, mode):
    import fxgraph_lib as G
    value = _const_value(b.get("Threshold", "0"))
    if not math.isfinite(value):
        raise FloatError("BAD_PARAM", where, "An active Switch Threshold must be finite "
                         "(Simulink:dialog:ParameterValiditySignFinitenessErrorMessage)")
    if control == SINGLE:
        return _single_parameter(value, where, mode)
    if isinstance(control, tuple):
        try:
            G._param_overflow(value, control, where, "Switch threshold", mode=mode)
        except G.GraphError as e:
            raise FloatError(e.code, e.where, e.message) from e

        return G._quant_param(value, *control)
    if control == BOOL:
        raise FloatError("UNSUPPORTED", where, "Threshold quantization for a boolean control is outside the supported floating-point shapes")
    return value


def _block(bt, b, ts, xs, nsteps, where, overflow_mode):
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
        if not math.isfinite(K):
            raise FloatError("BAD_PARAM", where + ".Gain", "Gain must be finite "
                             "(Simulink:dialog:ParameterValiditySignFinitenessErrorMessage)")
        pt = str(b.get("ParamDataTypeStr", INHERIT_RULE)).strip()
        work = DOUBLE if (to not in FLOATS or ts[0] == DOUBLE) else to
        pt = work if pt.startswith("Inherit") else parse_type(pt)
        if pt not in FLOATS:
            raise FloatError("UNSUPPORTED", where + ".ParamDataTypeStr", "a fixed-point gain parameter with "
                             "floating-point signals is not recorded")
        Kp = _single_parameter(K, where + ".Gain", overflow_mode) if pt == SINGLE else K
        out = []
        for v in xs[0]:
            y = F.mul(to_float(v, ts[0], work), Kp, work)
            out.append((F.to_single(y) if to == SINGLE else y) if to in FLOATS else
                       float_to_fixed(y, to, rnd, sat))
        return to, out
    if bt in ("Sum", "Product"):
        to = out_type(bt, b, ts, where)
        ops = str(b.get("Inputs", "++" if bt == "Sum" else "**")).replace("|", "").strip()
        if ops.isdigit():
            ops = ("+" if bt == "Sum" else "*") * int(ops)
        if bt == "Product" and any(o == "/" and t not in FLOATS for o, t in zip(ops, ts)):


            raise FloatError("UNSUPPORTED", where, "Product dividing by a fixed-point input on the float path is not "
                             "settled by the recordings; convert the divisor to double first")
        if bt == "Product" and len(ts) > 2 and all(isinstance(t, tuple) for t in ts[:2]) and any(t in FLOATS for t in ts):
            raise FloatError("UNSUPPORTED", where, "Product with two leading fixed-point inputs can retain a "
                             "fixed-point accumulator and output; that precision is not modeled on the float path")
        if bt == "Product" and ops.count("/") > 1:
            raise FloatError("UNSUPPORTED", where, "Product with multiple divisors has a native rounding order "
                             "that is not modeled by sequential floating-point divisions")
        first_op = "+" if bt == "Sum" else "*"
        first = ops.find(first_op)
        if first > 0:


            order = [first] + [i for i in range(len(ops)) if i != first]
            xs, ts = [xs[i] for i in order], [ts[i] for i in order]
            ops = "".join(ops[i] for i in order)
        fn = _sum_op if bt == "Sum" else _prod_op
        return to, [_arith([x[k] for x in xs], ts, ops, to, fn, rnd, sat) for k in range(nsteps)]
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
        fn = str(b.get("Function", "min")).strip().lower()
        if fn not in ("min", "max"):
            raise FloatError("BAD_PARAM", where + ".Function", "MinMax Function must be min or max")
        same_type = all(t == to for t in ts)
        work = DOUBLE if DOUBLE in ts else to
        out = []
        for k in range(nsteps):
            cand = [to_float(x[k], t, work) for x, t in zip(xs, ts)]
            best = cand[0]
            for c in cand[1:]:


                if math.isnan(best):
                    if same_type or not math.isnan(c):
                        best = c
                elif (c < best if fn == "min" else c > best) or (same_type and c == best):
                    best = c
            out.append(to_float(best, work, to))
        return to, out
    if bt == "Switch":
        to = out_type(bt, b, ts, where)
        crit = str(b.get("Criteria", "u2 >= Threshold")).strip().lower()
        if crit not in ("u2 >= threshold", "u2 > threshold", "u2 ~= 0"):
            raise FloatError("BAD_PARAM", where + ".Criteria", "Unrecognized Switch criterion")
        th = None if crit == "u2 ~= 0" else _switch_threshold(b, ts[1], where + ".Threshold", overflow_mode)
        out = []
        for k in range(nsteps):
            c = xs[1][k]
            take1 = c != 0 if th is None else (c >= th if crit == "u2 >= threshold" else c > th)
            j = 0 if take1 else 2
            out.append(to_float(xs[j][k], ts[j], to) if to in FLOATS else _convert(xs[j][k], ts[j], to, rnd, sat))
        return to, out
    if bt in ("RelationalOperator", "CompareToZero", "Saturation", "Signum"):
        raise FloatError("UNSUPPORTED", where, "Floating-point evaluation of %s is not implemented" % bt)
    raise FloatError("UNSUPPORTED", where, "%s with floating-point signals is not recorded" % bt)



























def _single_period(blocks):
    ""
    per = {str(b.get("SampleTime", "-1")).strip() for b in blocks.values() if isinstance(b, dict) and
           b.get("type") != "Constant"} - {"-1", "", "inf", "Inf"}
    return "1" if not per else per.pop() if len(per) == 1 else None




PROTO_LIB = {
    "DiscreteIntegrator": {"IntegratorMethod": "Integration: Forward Euler", "ExternalReset": "none",
                           "InitialConditionSource": "internal", "InitialConditionSetting": "Auto",
                           "OutMin": "[]", "OutMax": "[]", "OutDataTypeStr": INHERIT_RULE, "LockScale": "off",
                           "RndMeth": "Floor", "SaturateOnIntegerOverflow": "off", "ShowSaturationPort": "off",
                           "ShowStatePort": "off", "IgnoreLimit": "off", "StateName": "",
                           "StateMustResolveToSignalObject": "off", "StateStorageClass": "Auto",
                           "RTWStateStorageTypeQualifier": "", "LimitOutput": "off",
                           "UpperSaturationLimit": "inf", "LowerSaturationLimit": "-inf", "SampleTime": "-1"}}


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







DTI_METHODS = {"Integration: Forward Euler": "FE", "Integration: Backward Euler": "BE", "Integration: Trapezoidal": "TR"}
DTI_PERIODS = ("1", "0.1")
DTI_KEY_PARAMS = [INHERIT_RULE, "", "Floor", "off", "", "", "", ""]


def _dti_float_span(t, meth, lim, T):
    ""
    if T not in DTI_PERIODS:
        return "period %s is not recorded (recorded: 1 and 0.1)" % T
    alone = _HW.get("dti_only")
    if _HW.get("asic"):
        if (meth, lim, T) == ("FE", "off", "1") and alone:
            return None
        return ("on ASIC/FPGA only Forward Euler with LimitOutput off at period 1, the integrator alone between an "
                "Inport and an Outport, is recorded")
    if alone or (meth, lim, T) == ("FE", "off", "1") or (t, meth, lim, T) == (DOUBLE, "FE", "on", "1"):
        return None
    return ("with other blocks in the design only Forward Euler at period 1 (LimitOutput off; on for double) is "
            "recorded; every method, LimitOutput and period 1 / 0.1 is recorded for the integrator alone between an "
            "Inport and an Outport")


def _dti_float(b, ts, xs, where):
    ""
    t = ts[0]
    if len(ts) != 1:
        raise FloatError("UNSUPPORTED", where, "Discrete-Time Integrator on floating-point signals: one input port "
                         "only (recorded)")
    _lock_params("DiscreteIntegrator", b, where, ("gainval", "InitialCondition", "LimitOutput", "UpperSaturationLimit",
                                                 "LowerSaturationLimit", "SampleTime", "IntegratorMethod"))
    meth_s = str(b.get("IntegratorMethod", "Integration: Forward Euler")).strip()
    meth = DTI_METHODS.get(meth_s)
    if meth is None:
        raise FloatError("UNSUPPORTED", where + ".IntegratorMethod", "Discrete-Time Integrator on floating-point "
                         "signals: %r is not recorded (recorded: %s)" % (meth_s, ", ".join(sorted(DTI_METHODS))))
    lim = str(b.get("LimitOutput", "off")).strip()
    T = _HW.get("period")
    why = "the sample periods of the design differ" if T is None else _dti_float_span(t, meth, lim, T)
    if why:
        raise FloatError("UNSUPPORTED", where, "Discrete-Time Integrator on a %s signal (%s, LimitOutput %s, period "
                         "%s%s) is not recorded: %s" % (tname(t), meth_s, lim, T,
                                                        ", ASIC/FPGA" if _HW.get("asic") else "", why))
    K, ic = _const_value(b.get("gainval", "1.0")), _const_value(b.get("InitialCondition", "0"))
    hi, lo = _const_value(b.get("UpperSaturationLimit", "inf")), _const_value(b.get("LowerSaturationLimit", "-inf"))
    if not (math.isfinite(K) and math.isfinite(ic)) or (lim == "on" and not (math.isfinite(hi) and math.isfinite(lo)
                                                                            and lo < hi and lo <= ic <= hi)):
        raise FloatError("UNSUPPORTED", where, "Discrete-Time Integrator on floating-point signals: a finite gain and "
                         "initial condition (with LimitOutput: finite limits, the initial condition inside) only")

    def r(v):
        return F.to_single(v) if t == SINGLE else v
    g = K * float(Fraction(T))
    g = r(g / 2 if meth == "TR" else g)
    hi, lo = r(hi), r(lo)

    def clamp(v):
        return v if lim != "on" or math.isnan(v) else lo if v < lo else hi if v > hi else v
    x, out = r(ic), []
    for u in xs[0]:
        inc = F.mul(g, u, t)
        if meth == "FE":
            out.append(x)
            x = clamp(F.add(inc, x, t))
        else:
            y = clamp(F.add(inc, x, t))
            out.append(y)
            x = y if meth == "BE" else clamp(F.add(inc, y, t))
    return t, out


def _dti_key(k):
    ""
    kk = json.loads(k)
    return kk[0] == "DiscreteIntegrator" and len(kk) == 5 and len(kk[1]) == 1 and kk[1][0] in FLOATS and\
        kk[2] == DTI_KEY_PARAMS and all(d == "Inherit: auto" for d in kk[4])

DTI_SUM_KEYS = [["Sum", [c, c], [INHERIT_RULE, "++", "Floor", "off", "", "", "", ""], False, []]
                for c in ("double", "single")]


def _typed_const_key(k):
    ""
    kk = json.loads(k)
    return kk[0] == "Constant" and kk[1] == [] and kk[2] in (["double"] + [""] * 7, ["single"] + [""] * 7) and\
        kk[3] is False and kk[4] == []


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
    tv_ = _lookup_nums(b["Table"], where + ".Table")
    T = [Fraction(_q_param(v, tt, where + ".Table", tie_up=True, loc=_loc(where + ".Table", j, len(tv_)))) /
         Fraction(2) ** tt[2] for j, v in enumerate(tv_)]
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


_NUM_LIT = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")
_NONFINITE_LIT = re.compile(r"^[+-]?(Inf|inf|NaN|nan)$")



DLUT_INHERIT = "Inherit: Inherit from 'Table data'"


def dlut_double(b):
    ""
    return isinstance(b, dict) and b.get("type") == "DirectLookupND" and\
        str(b.get("TableDataTypeStr", DLUT_INHERIT)).strip() == DLUT_INHERIT


_DLUT_RESHAPE = re.compile(r"^reshape\(\s*(\[[^\[\]]*\]|[+-]?\d+\s*:\s*[+-]?\d+)\s*,\s*(\[[^\[\]]*\]|[^\[\]()]*)\s*\)$")
DLUT_OOR_CHECKED = "_OorChecked"


def dlut_table(text, nd):
    ""
    t = str(text).strip()
    if nd == 3:
        m = _DLUT_RESHAPE.match(t)
        if not m:
            raise ValueError(("UNSUPPORTED", "%r: a 3-D Direct Lookup table is answered as reshape([values], d1, d2, d3) "
                              "or reshape(a:b, d1, d2, d3) (recorded forms)" % t[:60]))
        src, dims = m.group(1), m.group(2).strip().strip("[]")
        if src.startswith("["):
            words = [x for x in re.split(r"[ \t,]+", src[1:-1].strip()) if x]
        else:
            a, b_ = (int(x) for x in src.split(":"))
            words = [str(v) for v in range(a, b_ + 1)]
        ds = [x for x in re.split(r"[ \t,]+", dims) if x]
        if not all(re.match(r"^\d+$", x) for x in ds):
            raise ValueError(("UNSUPPORTED", "%r: the reshape sizes must be integer literals" % t[:60]))
        shape = [int(x) for x in ds]
        if len(shape) != 3:
            raise ValueError(("UNSUPPORTED", "%r: a 3-D table needs three reshape sizes" % t[:60]))
        rows = [words]
    else:
        if not (t.startswith("[") and t.endswith("]")) or "[" in t[1:-1] or "]" in t[1:-1]:
            raise ValueError(("UNSUPPORTED", "%r: a %d-D Direct Lookup table is answered as a bracketed numeric matrix "
                              "literal" % (t[:60], nd)))
        rows = [[x for x in re.split(r"[ \t,]+", r.strip()) if x] for r in t[1:-1].split(";")]
        rows = [r for r in rows if r]
        shape = None
    for r in rows:
        for v in r:
            if not _NUM_LIT.match(v):
                raise ValueError(("UNSUPPORTED", "%r: only finite numeric literals are taken in a Direct Lookup table "
                                  "(%r is not one)" % (t[:60], v)))
    if nd == 3:
        vals = [float(v) for v in rows[0]]
        if shape[0] * shape[1] * shape[2] != len(vals):
            raise ValueError(("BAD_PARAM", "%r: reshape source and sizes have different numbers of elements" % t[:60]))
    elif nd == 1:
        if len(rows) != 1 and not all(len(r) == 1 for r in rows):
            raise ValueError(("BAD_PARAM", "a 1-D table must be a vector"))
        vals = [float(v) for r in rows for v in r]
        shape = [len(vals)]
    else:
        if not rows or any(len(r) != len(rows[0]) for r in rows):
            raise ValueError(("BAD_PARAM", "rows of different lengths"))
        shape = [len(rows), len(rows[0])]
        vals = [float(rows[i][j]) for j in range(shape[1]) for i in range(shape[0])]
    if any(d < 2 for d in shape):
        raise ValueError(("UNSUPPORTED", "a table dimension with fewer than 2 elements is not recorded"))
    return shape, vals


def dlut_mode(b):
    ""
    nd_text = str(b.get("NumberOfTableDimensions", "2")).strip()
    sel = str(b.get("InputsSelectThisObjectFromTable", "Element")).strip()
    if nd_text not in ("1", "2", "3"):
        raise ValueError(("UNSUPPORTED", "a %s-D Direct Lookup Table is not recorded (1-D, 2-D and 3-D tables were)"
                          % nd_text))
    nd = int(nd_text)
    if sel == "Element":
        return nd, sel, nd
    if sel == "Column" and nd == 2:
        return nd, sel, 1
    raise ValueError(("UNSUPPORTED", "%r with a %d-D table: a Direct Lookup Table is answered for Element (1-D / 2-D / "
                      "3-D) and Column (2-D) only" % (sel, nd)))


def dlut_diag(b):
    ""
    diag = str(b.get("DiagnosticForOutOfRangeInput", "Warning")).strip()
    if diag in ("None", "Warning") or (diag == "Error" and str(b.get(DLUT_OOR_CHECKED, "")) == "on"):
        return diag
    if diag == "Error":
        raise ValueError(("UNSUPPORTED", "'Error' (it stops the run on an out-of-range index) is answered only when "
                          "every index port comes straight from a root Inport whose integer data is checked in range "
                          "(recorded); otherwise use Warning / None"))
    raise ValueError(("BAD_PARAM", "DiagnosticForOutOfRangeInput %r: None, Warning or Error" % diag))


def _dlut_call(fn, args, where):
    try:
        return fn(*args)
    except ValueError as e:
        raise FloatError(e.args[0][0], where, e.args[0][1])


def _direct_lookup(b, ts, xs, ports, where):
    ""
    nd, sel, nports = _dlut_call(dlut_mode, (b,), where + ".NumberOfTableDimensions")
    _dlut_call(dlut_diag, (b,), where + ".DiagnosticForOutOfRangeInput")
    shape, vals = _dlut_call(dlut_table, (b.get("Table", ""), nd), where + ".Table")
    if str(b.get("RemoveProtectionInput", "off")).strip() != "off":
        raise FloatError("UNSUPPORTED", where + ".RemoveProtectionInput", "only off (clamping) is recorded")
    if str(b.get("SampleTime", "-1")).strip() != "-1":
        raise FloatError("UNSUPPORTED", where + ".SampleTime", "a double Direct Lookup Table is recorded with an "
                         "inherited sample time (-1) only")
    if list(ports) != list(range(1, nports + 1)):
        raise FloatError("BAD_CONNECTION", where, "this %d-D %s Direct Lookup Table takes %d index port(s); ports %s "
                         "are connected" % (nd, sel, nports, list(ports)))
    for k, t in enumerate(ts):
        if t == BOOL:
            continue
        if t in FLOATS or not isinstance(t, tuple):
            raise FloatError("UNSUPPORTED", where, "index port %d is %s: a double Direct Lookup Table is answered for "
                             "integer or boolean index ports only" % (k + 1, tname(t)))
        if t[2] != 0:
            raise FloatError("PORT_TYPE_INVALID", where, "Direct Lookup index port %d has type %s; it must be an "
                             "integer type (Simulink:blocks:DirectLookupNdInvIndexPortType)" % (k + 1, tname(t)))
        if t[1] > 32:
            raise FloatError("UNSUPPORTED", where, "index port %d of %d bits: wider than 32 bits is not answered here"
                             % (k + 1, t[1]))

    def at(v, size):
        return 0 if v < 0 else size - 1 if v > size - 1 else int(v)
    n = min(len(x) for x in xs)
    if sel == "Column":
        R, C = shape
        return DOUBLE, [tuple(vals[r + R * at(xs[0][i], C)] for r in range(R)) for i in range(n)]
    out = []
    for i in range(n):
        lin, stride = 0, 1
        for k, size in enumerate(shape):
            lin += at(xs[k][i], size) * stride
            stride *= size
        out.append(vals[lin])
    return DOUBLE, out


def _lookup_nums(text, where):
    ""
    t = str(text).strip()
    bad = [ch for ch in t if ord(ch) > 126 or (ord(ch) < 32 and ch not in "\t\n\r")]
    if bad:
        raise FloatError("BAD_PARAM", where, "%r has the character U+%04X outside printable ASCII: Simulink cannot "
                         "evaluate the parameter" % (t[:60], ord(bad[0])))
    if not (t.startswith("[") and t.endswith("]")) or "[" in t[1:-1] or ";" in t or "\n" in t or "\r" in t:
        raise FloatError("UNSUPPORTED", where, "%r: on the float path only a bracketed list of numbers is recorded" % t[:60])
    out = []
    for v in (x for x in re.split(r"[ \t,]+", t[1:-1].strip()) if x):
        if _NUM_LIT.match(v) or _NONFINITE_LIT.match(v):
            out.append(float(v))
        elif "_" in v and re.match(r"^[+-]?[\d.]", v):
            raise FloatError("BAD_PARAM", where, "%r: '_' in the number %r is an illegal character in MATLAB "
                             "(Simulink cannot evaluate the parameter: MATLAB:m_illegal_character)" % (t[:60], v))
        else:
            raise FloatError("UNSUPPORTED", where, "%r: only numeric literals are taken on the float path (%r is "
                             "not one)" % (t[:60], v))
    return out


def _lookup_table(text, nd, where):
    t = str(text).strip()
    if t.startswith("reshape"):
        import fxcore
        try:
            words, shape = fxcore.lutnd_reshape(t)
        except ValueError as e:
            raise FloatError("UNSUPPORTED" if "written as" in str(e) else "BAD_PARAM", where, str(e))
        vals = [float(word) for word in words]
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




NOTES = {}


def _q_param(v, t, where, tie_up=False, loc=None):
    ""
    s, w, f = t
    q = Fraction(v) * (Fraction(2) ** f) if f >= 0 else Fraction(v) / (Fraction(2) ** -f)
    fl = q.numerator // q.denominator
    d = q - fl
    n = fl + 1 if d >= Fraction(1, 2) else fl
    lo, hi = (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)
    if lo <= n <= hi:
        if loc is not None and Fraction(n) != q:
            NOTES[loc] = {"written": _num(Fraction(v)), "type": "fixdt(%d,%d,%d)" % t,
                          "used": _num(Fraction(n) * Fraction(2) ** -f), "why": "rounded to the type's precision"}
        return n



    what = "table value" if where.endswith(".Table") else "breakpoint"
    if q <= lo - 1 or q > hi + 1:
        if _HW.get("overflow", "error") != "error":
            raise FloatError("UNSUPPORTED", where, "%s %r is outside %s: with ParameterOverflowMsg %r Simulink "
                             "saturates it, which the float path does not take (recorded with the default 'error')"
                             % (what, v, tname(t), _HW.get("overflow")))
        raise FloatError("BAD_PARAM", where, "%s %r overflows %s by one LSB or more below its minimum or more than one "
                         "LSB above its maximum (Simulink stops with fxpParameterOverflow under its default "
                         "diagnostics)" % (what, v, tname(t)))
    n = max(lo, min(hi, n))
    if loc is not None:
        NOTES[loc] = {"written": _num(Fraction(v)), "type": "fixdt(%d,%d,%d)" % t,
                      "used": _num(Fraction(n) * Fraction(2) ** -f), "why": "saturated to the type's bound"}
    return n


def _num(v):
    return str(v.numerator) if v.denominator == 1 else repr(float(v))


def _loc(where, j, n):
    return where if n == 1 else "%s[%d]" % (where, j + 1)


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


def _lk_eval(us, bps, tb, shape, interp, extrap, ultv, r, where, sample):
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
        left = r(r(1.0 - f) * a)
        right = r(f * b_)
        value = r(left + right)
        if where is not None and extrap == "Linear" and math.isnan(value):


            bp = bps[d]
            invalid_fraction = math.isnan(f) and not any(math.isnan(v) for v in (us[d], bp[i], bp[i + 1]))
            invalid_left = math.isnan(left) and not (math.isnan(f) or math.isnan(a))
            invalid_right = math.isnan(right) and not (math.isnan(f) or math.isnan(b_))
            invalid_sum = not (math.isnan(left) or math.isnan(right))
            if invalid_fraction or invalid_left or invalid_right or invalid_sum:
                raise FloatError("UNSUPPORTED", where, "Linear Lagrange at sample %d: extrapolation generated "
                                 "a NaN whose sign is platform-dependent" % sample)
        return value
    return rec(nd - 1, [0] * nd)


def _lookup(bt, b, ts, xs, nsteps, where, check_values):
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
    if any(t not in FLOATS for t in ts) and not (all(t == ts[0] for t in ts)):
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
            s_, w_, f_ = ti
            bpw_ = where + ".BreakpointsForDimension%d" % (d + 1)
            vs = [_q_param(v, ti, where, loc=_loc(bpw_, j, len(raw))) for j, v in enumerate(raw)]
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

        tb = [float(Fraction(_q_param(v, tt, where + ".Table", tie_up=True, loc=_loc(where + ".Table", j, len(vals))))
                    / (Fraction(2) ** tt[2])) if tt != DOUBLE else v for j, v in enumerate(vals)]
    else:
        tb = [r(v) for v in vals]
    out = []
    for k in range(nsteps):
        us = [to_float(x[k], t, DOUBLE) if form == "fixed_in" else x[k] for x, t in zip(xs, ts)]
        if form == "ps_same_out":
            out.append(_lk_ps_same_out(us, bps, tb, shape, ultv, r, F.to_single if (tt != DOUBLE and ti == SINGLE)
                                       else (lambda v: v), to, rnd, sat == "on", tt == to, tt != DOUBLE))
            continue
        y = _lk_eval(us, bps, tb, shape, interp, extrap, ultv, r, where if check_values else None, k)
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


def block_key(bt, b, ts, asic, dst_types):
    ""
    dflt = lib_defaults(bt)
    key = [bt, [tname(t) for t in ts], [_norm(bt, k, b.get(k, dflt.get(k, ""))) for k in KEY_PARAMS], bool(asic),
           dst_types]
    if bt in LOOKUPS:
        key.append([_norm(bt, k, b.get(k, dflt.get(k, ""))) for k in LOOKUP_KEY_PARAMS] +
                   [str(b.get("NumberOfTableDimensions", dflt.get("NumberOfTableDimensions", ""))).strip()
                    if bt == "LookupND" else ""])
        it_ = str(b.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip()
        if it_ != "Inherit: Same as output":
            key.append(["IntermediateResultsDataTypeStr", it_])
    return key


def design_keys(design, inputs, asic, overflow_mode="error"):
    ""
    _HW["asic"] = bool(asic)
    design = _lower_pl(design)
    blocks = design["blocks"]
    zeros = {n: (t, [0.0 if t in FLOATS else 0]) for n, (t, _v) in inputs.items()}
    _outs, types = simulate(design, zeros, 1, check_values=False, overflow_mode=overflow_mode)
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


def in_domain(design, inputs, asic, overflow_mode="error"):
    ""
    try:
        keys = design_keys(design, inputs, asic, overflow_mode)
    except FloatError as e:
        return False, (e.where, e.message, e.code)
    ps = {n for n, k in keys if k not in domain() and _ps_same_out_key(k) and (not asic or _ps_same_asic_ok(k))}
    ps |= _ipl_double_blocks(design, inputs, asic)
    ps |= {n for n, k in keys if k not in domain() and _mixed_double_key(k)}
    dti_ = {n for n, k in keys if k not in domain() and _dti_key(k)}
    ps |= dti_


    ps |= {n for n, k in keys if k not in domain() and not asic and json.loads(k) in DTI_SUM_KEYS and all(
        ln["dst"] in dti_ for ln in design["lines"] if ln["src"] == n)}


    ps |= {n for n, k in keys if k not in domain() and not asic and _typed_const_key(k) and all(
        design["blocks"][ln["dst"]]["type"] == "Sum" for ln in design["lines"] if ln["src"] == n)}

    dl = {n for n, _k in keys if dlut_double(design["blocks"].get(n))}
    if dl and _multirate(design):
        return False, ("design.blocks." + sorted(dl)[0], "a double Direct Lookup Table in a design with more than one "
                       "rate is not recorded", "UNSUPPORTED")
    for n in sorted(dl):
        if str(design["blocks"][n].get("InputsSelectThisObjectFromTable", "Element")).strip() != "Column":
            continue
        dst = [ln["dst"] for ln in design["lines"] if ln["src"] == n]
        if not dst or any(design["blocks"][x]["type"] != "Outport" or str(design["blocks"][x].get(
                "OutDataTypeStr", "Inherit: auto")).strip() != "Inherit: auto" or "PortDimensions" in design["blocks"][x]
                for x in dst):


            return False, ("design.blocks." + n, "a double Column Direct Lookup Table (a vector) is answered only "
                           "straight into untyped Outports (recorded)", "UNSUPPORTED")
    ps |= dl
    dtcd_ = {n for n, k in keys if k not in domain() and _dtc_double_key(k)}
    ps |= dtcd_
    ps |= {n for n, k in keys if k not in domain() and _abs_double_key(k)}



    kd_ = dict(keys)
    ps |= {n for n, k in keys if k not in domain() and json.loads(k)[:3] == DTC_DBL_GAIN and not json.loads(k)[4] and
           all((ln["dst"] in dtcd_ or (kd_.get(ln["dst"]) in domain() and design["blocks"][ln["dst"]]["type"] ==
                                       "DataTypeConversion")) and json.loads(kd_[ln["dst"]])[1] == ["double"]
               for ln in design["lines"] if ln["src"] == n) and any(ln["src"] == n for ln in design["lines"])}
    ftd = {n for n, k in keys if k not in domain() and not asic and _fixed_table_double_key(k)}
    ps |= ftd
    src = {ln["dst"]: ln["src"] for ln in design["lines"]}

    dtc_ = {n for n, k in keys if k not in domain() and src.get(n) in ftd and k in FTD_DTC_KEYS}
    ps |= dtc_

    ps |= {n for n, k in keys if k not in domain() and src.get(n) in dtc_ and
           (design["blocks"].get(n) or {}).get("type") == "Outport"
           and str(design["blocks"][n].get("OutDataTypeStr", "Inherit: auto")).strip() == "Inherit: auto"}
    for n, k in keys:
        if k in domain() or n in ps:
            continue
        b = design["blocks"][n]
        if b["type"] == "Outport" and src.get(n) in ps and str(b.get("OutDataTypeStr", "Inherit: auto")).strip() ==\
                "Inherit: auto":
            continue
        return False, ("design.blocks." + n, "this block's floating-point shape is not recorded: " + k[:160])
    return True, None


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
    if not (8 <= ti[1] <= 18 and 0 <= ti[2] <= ti[1]):
        return "input %s (recorded: 8 to 18 bits, fraction 0 to the word length)" % tname(ti)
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


















DTC_DBL_WORDS = {False: {1: (8, 12, 16, 32, 40, 64), 0: (8, 16, 32)},
                 True: {1: (8, 12, 16, 24, 32, 64), 0: (8, 16, 32, 64)}}
DTC_DBL_RND = ("Ceiling", "Convergent", "Floor", "Nearest", "Round", "Simplest", "Zero")
DTC_DBL_GAIN = ["Gain", ["double"], [INHERIT_RULE, "", "Floor", "off", INHERIT_RULE, "", "", ""]]


def _dtc_fixed_ok(t, to_fixed):
    m = re.match(r"^fixdt\(([01]),(\d+),(-?\d+)\)$", str(t))
    b_ = re.match(r"^(u?)int(8|16|32)$", str(t))
    if m:
        s_, w_, f_ = int(m.group(1)), int(m.group(2)), int(m.group(3))
    elif b_:
        s_, w_, f_ = int(not b_.group(1)), int(b_.group(2)), 0
    else:
        return False
    if w_ not in DTC_DBL_WORDS[to_fixed][s_]:
        return False
    if not to_fixed:
        return 0 <= f_ <= 20
    return -2 <= f_ <= 20 or (w_ == 64 and 0 <= f_ <= 32)


def _dtc_double_key(k):
    ""
    kk = json.loads(k)
    if kk[0] != "DataTypeConversion" or len(kk) != 5 or len(kk[1]) != 1:
        return False
    p_ = kk[2]
    if p_[1] != "" or p_[4] != "" or p_[6] != "" or p_[7] != "" or p_[2] not in DTC_DBL_RND or\
            p_[3] not in ("on", "off") or any(d != "Inherit: auto" for d in kk[4]):
        return False
    if p_[5] != "Real World Value (RWV)" and (p_[5] != "Stored Integer (SI)" or kk[3]):
        return False
    if p_[0] == "double" and _dtc_fixed_ok(kk[1][0], False):
        return True
    return kk[1][0] == "double" and _dtc_fixed_ok(p_[0], True)


def _abs_double_key(k):
    ""
    kk = json.loads(k)
    if kk[0] != "Abs" or len(kk) != 5 or len(kk[1]) != 1 or kk[3] or not kk[4] or\
            any(d != "Inherit: auto" for d in kk[4]):
        return False
    p_ = kk[2]
    if p_[0] != "double" or p_[3] not in ("on", "off") or any(x != "" for x in p_[4:]):
        return False
    m = re.match(r"^fixdt\(([01]),(\d+),(-?\d+)\)$", str(kk[1][0]))
    b_ = re.match(r"^(u?)int(8|16|32)$", str(kk[1][0]))
    if b_:
        return True
    return bool(m) and 8 <= int(m.group(2)) <= 32 and 0 <= int(m.group(3)) <= 32


def _fixed_table_double_key(k):
    ""
    kk = json.loads(k)
    if not (kk[0] == "Lookup1D" and len(kk) == 6 and len(kk[1]) == 1 and str(kk[1][0]).startswith("fixdt(") and
            kk[2][0] in (BACKPROP, "double") and (str(kk[5][3]).startswith("fixdt(") or kk[5][3] in (
                "Inherit: Same as output", "double"))):
        return False
    ti = parse_type(kk[1][0])
    tt = parse_type(kk[5][3]) if str(kk[5][3]).startswith("fixdt(") else (1, 16, 8)

    return _fixed_table_double_outside(ti, tt, kk[5][0], "Clip", str(kk[5][2] or "off")) is None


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
                xs = [F.from_hex(str(h), t) for h in v["hex"]]
            else:
                xs = [F.to_single(float(x)) if t == SINGLE else float(x) for x in v.get("vals", [])]
            out[n] = (t, xs)
        elif t == BOOL:
            out[n] = (BOOL, [1 if x else 0 for x in v.get("ints", [])])
        else:
            tt = t if isinstance(t, dict) else v
            out[n] = ((int(tt["s"]), int(tt["wl"]), int(tt["fl"])), [int(x) for x in v.get("ints", [])])
    return out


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
        if dlut_double(b):
            return True
        if str(b.get("OutDataTypeStr", "")).strip() == BACKPROP:
            return True
    return False


def handle(req, design, asic):
    ""
    try:
        ins = _float_inputs(req, design)
    except (FloatError, KeyError, TypeError, ValueError):
        return None


    for name, block in design["blocks"].items():
        if (block.get("type") == "Delay" and str(block.get("DelayLengthSource", "")).strip().lower() == "input port"
                and str(block.get("StateMustResolveToSignalObject", "")).strip().lower() == "on"):
            raise FloatError("UNSUPPORTED", "design.blocks." + name + ".StateMustResolveToSignalObject",
                             "Cannot resolve Delay state %r to a Simulink.Signal in this design "
                             "(Simulink:Data:UDDSigResolverErr9)." % block.get("StateName", ""))
    import fxgraph_lib as G
    hw = req.get("hw") if isinstance(req.get("hw"), dict) else {}
    overflow_mode = str(hw.get("ParameterOverflowMsg", G.PARAM_OVERFLOW_DEFAULT)).strip()
    if overflow_mode not in ("error", "warning", "none"):
        raise FloatError("BAD_PARAM", "hw.ParameterOverflowMsg", "Expected error, warning or none")
    _HW["overflow"] = overflow_mode
    _entry_checks(design, ins)
    ok, why = in_domain(design, ins, asic, overflow_mode)
    if not ok and len(why) > 2 and why[2] not in ("UNSUPPORTED", None) and str(why[0] or "").startswith(
            "design.blocks.") and (design.get("blocks", {}).get(str(why[0]).split(".")[2]) or {}).get("type") ==\
            "Lookup1D" and str(design["blocks"][str(why[0]).split(".")[2]].get("OutDataTypeStr", "")).strip() == BACKPROP:


        raise FloatError(why[2], why[0], why[1])
    if not ok:
        named = any(str(b.get(k, "")).strip() in FLOATS for b in design.get("blocks", {}).values()
                    if isinstance(b, dict) for k in ("OutDataTypeStr", "ParamDataTypeStr")) or\
            any(dlut_double(b) for b in design.get("blocks", {}).values())
        if named or any(t in FLOATS for t, _v in ins.values()):




            if len(why) > 2 and why[2] not in ("UNSUPPORTED", None):


                raise FloatError(why[2], why[0] or "design", why[1])
            raise FloatError("UNSUPPORTED", why[0] or "design", "%s; floating-point signals are answered only on "
                             "the recorded shapes" % why[1])
        return None
    float_in = any(t in FLOATS for t, _v in ins.values())
    NOTES.clear()
    try:
        clocked, stop, n = _run_plan(req, design, ins)
    except FloatError:
        if not float_in:
            return None
        raise
    c_lookup = None
    if req.get("engine") == "c" and not clocked:
        import fxlookup_double_c
        c_lookup = fxlookup_double_c.run(req, design, ins, n)
    try:
        if c_lookup is not None:
            outs, types = c_lookup
        else:
            outs, types = simulate(design, ins, n, clock={"stop": stop} if clocked else None, overflow_mode=overflow_mode)
    except FloatError:
        if not float_in:
            return None
        raise
    if not any(t in FLOATS for t in types.values()):



        return None
    if req.get("engine") == "c" and c_lookup is None:
        raise FloatError("UNSUPPORTED_WIDTH", "engine", "this floating-point design has no recorded C-core form; "
                         "use engine auto or python")
    res = {}
    for o_, (t_, vs_, *ck_) in sorted(outs.items()):
        if vs_ and isinstance(vs_[0], tuple):


            del outs[o_]
            for k in range(len(vs_[0])):
                outs["%s[%d]" % (o_, k + 1)] = (t_, [v[k] for v in vs_], *ck_)
                types["%s[%d]" % (o_, k + 1)] = t_
            types.pop(o_, None)
    for o, (t, vs, *ck) in sorted(outs.items()):
        if t in FLOATS:
            res[o] = {"type": t, "vals": [None if (math.isnan(x) or math.isinf(x)) else x for x in vs],
                      "hex": [bits(x, t) for x in vs]}
        elif t == BOOL:
            res[o] = {"type": "boolean", "bool": vs}
        else:
            res[o] = {"type": tname(t), "s": t[0], "wl": t[1], "fl": t[2], "ints": vs}
        if ck:

            P, off, hs = ck[0]
            res[o].update(t=[str(x) for x in hs], period=str(P))
            if off:
                res[o]["offset"] = str(off)
    if clocked:
        return {"status": "ok", "compiled_types": {b: tname(t) for b, t in sorted(types.items()) if PL_F not in b},
                "outputs": res,
                "metrics": {"stop_time": str(stop), "nblocks": len(design["blocks"]), "engine": "python-float"},
                "simulink_warnings": {"expected": [], "unchecked": [{"block": "design", "why": "the floating-point path does not evaluate Simulink warnings"}]},
                "note": "floating-point signals: values in vals (null for NaN / Inf), exact IEEE bit patterns in hex; "
                        "each output at its own sample times (t, period, offset)"}
    return {"status": "ok", "compiled_types": {b: tname(t) for b, t in sorted(types.items()) if PL_F not in b},
            "outputs": res, "parameter_quantization": dict(sorted(NOTES.items())),
            "simulink_warnings": {"expected": [], "unchecked": [{"block": "design", "why": "the floating-point path does not evaluate Simulink warnings"}]},
            "metrics": {"nsteps": n, "nblocks": len(design["blocks"]), "engine": "c" if c_lookup is not None else "python-float"},
            "note": "floating-point signals: values in vals (null for NaN / Inf), exact IEEE bit patterns in hex"}


def _run_plan(req, design, ins):
    ""
    clocked = _multirate(design)
    stop = None
    if "stop_time" in req:
        from fractions import Fraction as _Fr
        try:
            stop = _Fr(str(req["stop_time"]))
        except (ValueError, ZeroDivisionError):
            raise FloatError("BAD_PARAM", "stop_time", "number or rational string required")
        if stop < 0:
            raise FloatError("BAD_PARAM", "stop_time", "must be >= 0")
    if clocked:

        if "nsteps" in req:
            raise FloatError("BAD_PARAM", "nsteps", "multirate designs take stop_time (seconds), not nsteps")
        mode = str((req.get("hw") or {}).get("SolverMode", "SingleTasking")).strip()\
            if isinstance(req.get("hw"), dict) else "SingleTasking"
        if mode != "SingleTasking":
            raise FloatError("UNSUPPORTED", "hw.SolverMode", "SolverMode %r in a multirate floating-point design is "
                             "not recorded (SingleTasking is)" % mode)
        if stop is None:
            if not ins:
                raise FloatError("MISSING_FIELD", "stop_time", "stop_time is required")
            stop = min(o + (len(v) - 1) * P for (P, o), (_t, v) in
                       (((_st_parse(design["blocks"][x], x, inport=True) or (1, 0)), ins[x]) for x in ins))
            if stop < 0:
                raise FloatError("BAD_INPUT", "inputs", "an input has no samples")
        n = None
    else:
        lens = {len(v) for _t, v in ins.values()}
        n = req.get("nsteps")
        if stop is not None:

            if n is not None:
                raise FloatError("BAD_PARAM", "stop_time", "give nsteps or stop_time, not both")
            per = [_st_parse(design["blocks"][x], x, inport=x in ins) for x in design["blocks"]
                   if not any(ch in x for ch in "\x1d\x1e\x1f")]
            P, o = next((r for r in per if r is not None), (1, 0))
            if any(r is not None and r[1] for r in per):
                raise FloatError("UNSUPPORTED_RATE", "stop_time", "an Inport sample-time offset with stop_time on "
                                 "the floating-point path is not recorded")
            n = int((stop - o) // P) + 1 if stop >= o else 0
            short = sorted(x for x, (_t, v) in ins.items() if len(v) < n)
            if short:
                raise FloatError("BAD_INPUT", "inputs." + short[0], "input %s has %d samples; period %s up to "
                                 "stop_time %s needs %d" % (short[0], len(ins[short[0]][1]), P, stop, n))
        elif n is None:
            n = min(lens) if lens else None
        if not isinstance(n, int) or n < 1:
            raise FloatError("MISSING_FIELD", "nsteps", "nsteps is required when the design has no Inport")
    return clocked, stop, n


def _multirate(design):
    ""
    import fxgraph_lib as _G
    bl = {n: b for n, b in design["blocks"].items() if isinstance(b, dict)}
    return _G._block_rates_differ({n: b.get("type") for n, b in bl.items()}, bl, list(bl))


FLOAT_BLOCKS = ("Inport", "Outport", "Constant", "DataTypeConversion", "Gain", "Sum", "Product", "Abs", "UnaryMinus",
                "MinMax", "Switch", "Prelookup", "InterpolationUsingPrelookup", "DirectLookupND") + LOOKUPS


def _entry_checks(design, ins):
    ""
    import fxgraph_lib as _G
    for n, b in design["blocks"].items():
        if not isinstance(b, dict) or any(ch in n for ch in _G.RESERVED_CHARS):
            continue
        bt, where = b.get("type"), "design.blocks." + n
        for k, v in b.items():
            if bt not in FLOAT_BLOCKS or k == "type" or k.startswith("_"):


                continue
            try:
                _G._check_params(bt, {k: v}, where)
            except _G.GraphError as e:
                if e.code == "BAD_PARAM" and (e.message.startswith("unknown parameter") or
                                              " is not a parameter of " in e.message):
                    raise FloatError(e.code, e.where, e.message + " (Simulink:Commands:ParamUnknown)")
        if bt == "Inport" and n in ins and "OutDataTypeStr" in b:
            dt = str(b["OutDataTypeStr"]).strip()
            if dt.startswith("Inherit"):
                continue
            try:
                want = parse_type(dt)
            except FloatError:
                continue
            got = ins[n][0]
            if want != got:
                raise FloatError("TYPE_MISMATCH", where + ".OutDataTypeStr", "Inport %s declares %s but its input "
                                 "data is %s (a port does not convert: Simulink reports a data type mismatch, "
                                 "InputPortDataTypeMismatch); give the input as %s or leave OutDataTypeStr out"
                                 % (n, tname(want), tname(got), tname(want)))
