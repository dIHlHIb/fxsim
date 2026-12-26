""
import math
import json
import re
from fractions import Fraction

INTERNAL = "\x1d"
UNTYPED = ("SignalSpecification", "Reshape", "ManualSwitch", "Assertion")
TYPED = ("Bias", "IncrementRealWorld", "DecrementRealWorld", "IncrementStoredInteger", "DecrementStoredInteger",
         "BitReduce", "Ground")
ALL = UNTYPED + TYPED + ("Math",)
DEFAULTS = {"SignalSpecification": {"Dimensions": "-1", "OutDataTypeStr": "Inherit: auto"},
            "Reshape": {"OutputDimensionality": "1-D array", "OutputDimensions": "[1,1]"},
            "ManualSwitch": {"sw": "1"},
            "Assertion": {"Enabled": "on", "AssertionFailFcn": "", "StopWhenAssertionFail": "on"},
            "Math": {"Operator": "exp", "OutDataTypeStr": "Inherit: Same as first input",
                     "SaturateOnIntegerOverflow": "on", "RndMeth": "Floor"},
            "Bias": {"Bias": "0.0", "SaturateOnIntegerOverflow": "off"},
            "IncrementRealWorld": {}, "DecrementRealWorld": {}, "IncrementStoredInteger": {},
            "DecrementStoredInteger": {},
            "BitReduce": {"mode": "AND"},
            "Ground": {},
            "TappedDelay": {"vinit": "0.0", "NumDelays": "4", "DelayOrder": "Oldest", "includeCurrent": "off",
                            "samptime": "-1"},
            "TappedDelayEnabledSynchronous": {"vinit": "0.0", "NumDelays": "4", "DelayOrder": "Oldest",
                                              "includeCurrent": "off", "samptime": "-1"},
            "BusAssignment": {"AssignedSignals": "signal1"}}
ALLOWED = {"Reshape.OutputDimensionality": ("1-D array", "Column vector (2-D)", "Row vector (2-D)",
                                           "Customize"),
           "ManualSwitch.sw": ("0", "1"), "Assertion.Enabled": ("on", "off"),
           "Assertion.StopWhenAssertionFail": ("on", "off"),
           "Math.Operator": ("conj", "mod", "square", "magnitude^2", "reciprocal", "rem", "transpose", "hermitian"),
           "Math.SaturateOnIntegerOverflow": ("on", "off"), "Bias.SaturateOnIntegerOverflow": ("on", "off"),
           "BitReduce.mode": ("AND", "OR", "XOR"), "TappedDelay.DelayOrder": ("Oldest", "Newest"),
           "TappedDelay.includeCurrent": ("on", "off"), "TappedDelayEnabledSynchronous.DelayOrder": ("Oldest", "Newest"),
           "TappedDelayEnabledSynchronous.includeCurrent": ("on", "off")}

MATH_IDENTITY = ("conj", "transpose", "hermitian")
MATH_TYPED = ("mod", "square", "magnitude^2", "reciprocal", "rem")


MATH_REJECTED = ("exp", "log", "10^u", "log10", "pow", "hypot")

MATH_L18_IN = {"square": ((1, 16, 8), (0, 8, 0)), "magnitude^2": ((1, 16, 8), (0, 8, 0)),
               "reciprocal": ((1, 16, 8), (0, 8, 0)), "transpose": ((1, 16, 8), (0, 8, 0)),
               "hermitian": ((1, 16, 8),), "rem": ((0, 8, 0),)}
MATH_L18_OUT = ("Inherit: Same as first input", "fixdt(1,24,12)")

MATH_L18_REJECTED = {("hermitian", (0, 8, 0)), ("rem", (1, 16, 8))}


def math_op(b):
    return str(b.get("Operator", "exp")).strip()


NIN = {"SignalSpecification": 1, "Reshape": 1, "ManualSwitch": 2, "Assertion": 1, "Bias": 1, "IncrementRealWorld": 1,
       "DecrementRealWorld": 1, "IncrementStoredInteger": 1, "DecrementStoredInteger": 1, "BitReduce": 1, "Ground": 0}


def _refuse(where, msg, code="UNSUPPORTED"):
    from fxgraph_lib import GraphError
    raise GraphError(code, where, msg)


def dims_of(text, where):
    ""
    t = str(text).strip()
    if t == "-1":
        return None
    body = t[1:-1] if t.startswith("[") and t.endswith("]") else t
    parts = body.replace(",", " ").split()
    if not parts or not all(x.isdigit() and int(x) >= 1 for x in parts):
        _refuse(where, "Dimensions %r: -1, or positive integer sizes" % text, "BAD_PARAM")
    return [int(x) for x in parts]


def params(n, b):
    ""
    if b.get("type") == "BitReduce" and "mode" not in b:


        b = dict(b, mode="AND")
    if b.get("type") == "ManualSwitch" and "sw" not in b:


        _refuse("design.blocks.%s.sw" % n, "Manual Switch without sw: give '1' (input 1) or '0' (input 2); the "
                "library block's position is not recorded", "MISSING_FIELD")
    t = b["type"]
    where = "design.blocks." + n
    p = dict(DEFAULTS[t])
    for k, v in b.items():
        if k == "type" or k.startswith("_"):
            continue
        if k == "SampleTime":


            if str(v).strip() != "-1":
                _refuse(where + ".SampleTime", "%s with SampleTime %r: only '-1' (inherited, the library value) is "
                        "supported" % (t, v))
            continue
        if t == "Math" and k == "OutputSignalType" and str(b.get("Operator", "")).strip() == "conj":


            if str(v).strip() not in ("auto", "real"):
                _refuse(where + "." + k, "conj of a real signal with OutputSignalType %r (a complex output) is not "
                        "supported; leave it 'auto'" % v)
            continue
        if k not in DEFAULTS[t] and __import__("fxgraph_lib").DESIGN_RANGE_RE.match(k):

            if str(v).strip() not in ("[]", ""):
                _refuse(where + "." + k, "design range %s = %r is not supported: Simulink uses design minimum / "
                        "maximum values to choose types and to check parameters, which this engine does not model; "
                        "leave it '[]'" % (k, str(v).strip()))
            continue
        if k not in DEFAULTS[t]:
            _refuse(where + "." + k, "unknown parameter %s for %s" % (k, t), "BAD_PARAM")
        p[k] = str(v).strip()
    if t == "Math" and math_op(b) == "conj" and p["OutDataTypeStr"] not in (DEFAULTS["Math"]["OutDataTypeStr"],
                                                                          "Inherit: Inherit via internal rule"):



        import fxcore
        ot_ = p["OutDataTypeStr"]
        if fxcore.parse_type(ot_) is None:
            G_ = __import__("fxgraph_lib")
            if re.match(r"^\s*(Inherit:|boolean\s*$|double\s*$|single\s*$)", ot_):
                _refuse(where + ".OutDataTypeStr", "conj with OutDataTypeStr %r: only the library rule, the internal "
                        "rule and an explicit fixed-point type (none has an effect) are recorded" % ot_)
            raise G_._type_text_error(where + ".OutDataTypeStr", ot_)
    for k, v in p.items():
        al = ALLOWED.get("%s.%s" % (t, k))
        if al and v not in al:
            _refuse(where + "." + k, "%s=%r (recorded: %s)" % (k, v, ", ".join(repr(x) for x in al)))
    if t == "Reshape" and p["OutputDimensionality"] == "Customize":



        import fxvector
        dims_ = fxvector._ints(p["OutputDimensions"], where + ".OutputDimensions")
        if not dims_ or any(d_ <= 0 for d_ in dims_):
            _refuse(where + ".OutputDimensions", "Reshape OutputDimensions %s: Simulink rejects dimensions that are "
                    "not positive integers (Simulink:Engine:InvSignalDims)" % p["OutputDimensions"], "BAD_PARAM")
        if len(dims_) != 2:
            _refuse(where + ".OutputDimensions", "Reshape Customize with %d dimension(s) %s: only two dimensions were "
                    "recorded" % (len(dims_), dims_))
    if t == "Assertion" and p["AssertionFailFcn"]:
        _refuse(where + ".AssertionFailFcn", "an AssertionFailFcn (MATLAB code run on each failure) cannot run here")
    return p


def _from_complex(spec, n, seen=None):
    ""
    seen = seen if seen is not None else set()
    for ln in spec.get("lines", []):
        if ln.get("dst") != n or ln.get("src") in seen:
            continue
        s_ = ln["src"]
        seen.add(s_)
        t_ = (spec["blocks"].get(s_) or {}).get("type")
        if t_ == "RealImagToComplex":
            return True
        if t_ != "ComplexToRealImag" and _from_complex(spec, s_, seen):
            return True
    return False


def has(spec):
    return any(isinstance(b, dict) and b.get("type") in ALL for b in spec.get("blocks", {}).values())


def _num(v, where):

    import parameter_bounds
    c = parameter_bounds.number(v, where)
    try:


        return Fraction(float(str(c)))
    except OverflowError:
        _refuse(where, "a finite number required, got %r (a double overflows)" % (v,), "BAD_PARAM")
    except (ValueError, ZeroDivisionError):
        _refuse(where, "numeric literal required, got %r" % (v,), "BAD_PARAM")



def _on_cycle(n, lines):
    succ = {}
    for l in lines:
        succ.setdefault(l["src"], set()).add(l["dst"])
    seen, todo = set(), list(succ.get(n, ()))
    while todo:
        m = todo.pop()
        if m == n:
            return True
        if m not in seen:
            seen.add(m)
            todo.extend(succ.get(m, ()))
    return False


def lower_untyped(spec, info):
    ""
    blocks = dict(spec["blocks"])
    lines = list(spec.get("lines", []))
    src = {(l["dst"], int(l.get("dport", 1))): (l["src"], int(l.get("sport", 1))) for l in lines}
    alias = {}
    removed = set()
    replaced = False
    for n, b in spec["blocks"].items():
        if not isinstance(b, dict) or b.get("type") not in UNTYPED + ("Math",):
            continue
        t = b["type"]
        if t == "Math" and math_op(b) in MATH_REJECTED:
            _refuse("design.blocks.%s.Operator" % n, "Math Function %s takes floating-point inputs only: Simulink "
                    'R2026b rejects it on fixed-point and integer inputs (Simulink:blocks:PortValidationInputError'
                    '), and the engine has no double signals' % math_op(b), "PORT_TYPE_INVALID")
        if t == "Math" and math_op(b) in MATH_TYPED:
            continue
        p = params(n, b)
        where = "design.blocks." + n
        nin = NIN.get(t, 1)
        for k in range(1, nin + 1):
            if (n, k) not in src:
                _refuse(where, "input %d is not connected" % k, "BAD_CONNECTION")
        for (d_, dp), _s in src.items():
            if d_ == n and dp > nin:
                _refuse(where, "input port %d does not exist" % dp, "BAD_CONNECTION")
        for l in lines:
            if l["src"] == n and int(l.get("sport", 1)) != 1:
                _refuse(where, "output port %s does not exist" % l.get("sport"), "BAD_CONNECTION")
        del blocks[n]
        removed.add(n)
        if t == "SignalSpecification":

            dims = dims_of(p["Dimensions"], where + ".Dimensions")
            if dims is not None and math.prod(dims) != 1:
                _refuse(where + ".Dimensions", "Dimensions %s on a scalar signal (Simulink: PortDimsMismatch)"
                        % p["Dimensions"], "TYPE_MISMATCH")
            if p["OutDataTypeStr"] != "Inherit: auto":
                info.setdefault("declared", []).append((n, src[(n, 1)], p["OutDataTypeStr"]))
                if _on_cycle(n, lines):




                    blocks[n] = {"type": "DataTypeConversion", "OutDataTypeStr": p["OutDataTypeStr"],
                                 "RndMeth": "Floor", "SaturateOnIntegerOverflow": "off"}
                    removed.discard(n)
                    replaced = True
                    continue
            alias[n] = src[(n, 1)]
        elif t == "Reshape":
            alias[n] = src[(n, 1)]
        elif t == "ManualSwitch":
            info.setdefault("equal_types", []).append((n, src[(n, 1)], src[(n, 2)]))
            alias[n] = src[(n, 1)] if p["sw"] == "1" else src[(n, 2)]
        elif t == "Math" and math_op(b) == "conj":
            info.setdefault("conj_real", []).append((n, src[(n, 1)]))
            alias[n] = src[(n, 1)]
        elif t == "Math":

            if p["OutDataTypeStr"] not in MATH_L18_OUT and math_op(b) != "transpose":


                _refuse(where + ".OutDataTypeStr", "Math Function %s with OutDataTypeStr %r: recorded with %s only "
                        "(it keeps the input's type)" % (math_op(b), p["OutDataTypeStr"], " / ".join(MATH_L18_OUT)))
            info.setdefault("math_identity", []).append((n, src[(n, 1)], math_op(b)))
            alias[n] = src[(n, 1)]
        elif t == "Assertion":
            if any(l["src"] == n for l in lines):
                _refuse(where, "an Assertion has no output port", "BAD_CONNECTION")
            if p["Enabled"] == "on":
                o = INTERNAL + "assert/" + n
                blocks[o] = {"type": "Outport"}
                lines.append(dict({"src": src[(n, 1)][0], "dst": o}, **({"sport": src[(n, 1)][1]}
                                                                         if src[(n, 1)][1] != 1 else {})))
                info.setdefault("assertions", []).append((n, o, p["StopWhenAssertionFail"] == "on"))
    if not removed and not replaced:
        return spec

    def res(s):
        seen = 0
        while s[0] in alias:
            s = alias[s[0]]
            seen += 1
            if seen > 10000:
                _refuse("design.lines", "a loop of identity blocks", "ALGEBRAIC_LOOP")
        return s
    out = []
    for l in lines:
        if l["dst"] in removed:
            continue
        if l["src"] in alias:
            s_, sp = res((l["src"], int(l.get("sport", 1))))
            l = {k: v for k, v in l.items() if k != "sport"}
            l["src"] = s_
            if sp != 1:
                l["sport"] = sp
        out.append(l)
    info.setdefault("alias", {}).update({k: res(v) for k, v in alias.items()})
    for key in ("declared", "equal_types", "conj_real", "math_identity"):
        info[key] = [tuple(res(x) if isinstance(x, tuple) else x for x in e) for e in info.get(key, [])]
    return dict(spec, blocks=blocks, lines=out)


def declared_on_cycle(src, info):
    ""
    def preds(n):
        out = []
        for x in src.get(n) or []:
            if x is not None:
                out.append(x[0] if isinstance(x, tuple) else x)
        return out
    for n, s, _txt in info.get("declared", []):
        start = s[0]
        seen, todo = set(), list(preds(start))
        while todo:
            m = todo.pop()
            if m == start:
                return n
            if m in seen:
                continue
            seen.add(m)
            todo.extend(preds(m))
    return None


def post_compile(d, info, port_block):
    import fxgraph_lib as G
    for n, s, txt in info.get("declared", []):
        t = d.otype.get(port_block(s[0], s[1], "design.blocks." + n))
        want = G.BOOL if txt == "boolean" else G._fixdt(txt, "design.blocks.%s.OutDataTypeStr" % n)
        if want is None:
            _refuse("design.blocks.%s.OutDataTypeStr" % n, "Signal Specification type %r (fixdt, an integer type or "
                    "boolean)" % txt)
        if t != want:
            _refuse("design.blocks." + n, "Signal Specification declares %s, the input is %s (Simulink: "
                    "InputPortDataTypeMismatch)" % (txt, d.type_str(port_block(s[0], s[1], "design.blocks." + n))),
                    "TYPE_MISMATCH")
    for n, a, b in info.get("equal_types", []):
        ta = d.otype.get(port_block(a[0], a[1], "design.blocks." + n))
        tb = d.otype.get(port_block(b[0], b[1], "design.blocks." + n))
        if ta != tb:
            _refuse("design.blocks." + n, "Manual Switch inputs of the types %s and %s: the output type rule for "
                    "different input types is not determined by the recordings"
                    % (G._tstr(ta) if ta not in (None, G.BOOL) else ta, G._tstr(tb) if tb not in (None, G.BOOL) else tb))
    for n, s in info.get("conj_real", []):
        t = d.otype.get(port_block(s[0], s[1], "design.blocks." + n))
        if t == G.BOOL or (t is not None and not t[0]):
            _refuse("design.blocks." + n, "Math Function conj of an unsigned or boolean input (Simulink: "
                    "PortValidationInputError)", "PORT_TYPE_INVALID")
    for n, s, op in info.get("math_identity", []):
        t = d.otype.get(port_block(s[0], s[1], "design.blocks." + n))
        _math_l18_type(n, op, t)


def _math_l18_type(n, op, t):
    ""
    import fxgraph_lib as G
    where = "design.blocks." + n
    if t is None:
        _refuse(where, "the input type of Math Function %s is not known" % op)
    if (op, t) in MATH_L18_REJECTED or (op == "hermitian" and (t == G.BOOL or not t[0])):
        _refuse(where, "Math Function %s of %s: Simulink R2026b rejects this input type "
                "(Simulink:blocks:PortValidationInputError)"
                % (op, "boolean" if t == G.BOOL else G._tstr(t)), "PORT_TYPE_INVALID")
    if op == "transpose":
        return
    if op in ("square", "magnitude^2", "reciprocal") and t != G.BOOL:
        return
    if op == "rem":


        if t == G.BOOL or t[2] != 0 or t[1] not in (8, 16, 32):
            _refuse(where, "Math Function rem of %s: Simulink accepts the integer classes int8 .. uint32 only "
                    "(PortValidationInputError)" % ("boolean" if t == G.BOOL else G._tstr(t)), "PORT_TYPE_INVALID")
        return
    if t not in MATH_L18_IN[op]:
        _refuse(where, "Math Function %s of %s: recorded for %s only"
                % (op, "boolean" if t == G.BOOL else G._tstr(t), ", ".join(G._tstr(x) for x in MATH_L18_IN[op])))



def typed_blocks(spec):
    return [n for n, b in spec.get("blocks", {}).items() if isinstance(b, dict) and (
        b.get("type") in TYPED or (b.get("type") == "Math" and math_op(b) in MATH_TYPED))]


def provisional(spec):
    ""
    blocks = dict(spec["blocks"])
    for n in typed_blocks(spec):
        t = blocks[n]["type"]
        if t == "Ground":
            blocks[n] = {"type": "Constant", "Value": "0", "OutDataTypeStr": "fixdt(1,8,0)"}
        elif t == "Math" and math_op(blocks[n]) in ("mod", "rem"):
            blocks[n] = {"type": "Sum", "Inputs": "++", "OutDataTypeStr": "Inherit: Same as first input"}
        elif t == "Math":
            od = str(blocks[n].get("OutDataTypeStr", "Inherit: Same as first input")).strip()
            blocks[n] = {"type": "Gain", "Gain": "1", "OutDataTypeStr": "Inherit: Same as input"
                         if od == "Inherit: Same as first input" else od}
        elif t == "BitReduce":

            blocks[n] = {"type": "DataTypeConversion", "OutDataTypeStr": "fixdt(0,1,0)", "RndMeth": "Floor",
                         "SaturateOnIntegerOverflow": "off"}
        else:
            blocks[n] = {"type": "Gain", "Gain": "1", "OutDataTypeStr": "Inherit: Same as input"}
    return dict(spec, blocks=blocks)


def _fx(t):
    return "fixdt(%d,%d,%d)" % t


def _const(nm, v, t):
    ""
    v = Fraction(v)
    if v == 0:
        return {"type": "Constant", "Value": "0", "OutDataTypeStr": _fx(t)}
    e = 0
    while v.denominator != 1:
        v *= 2
        e -= 1
    m = v.numerator
    while m % 2 == 0:
        m //= 2
        e += 1
    if abs(m) >= 1 << 53:
        _refuse("design.blocks." + nm, "a constant with more than 53 significant bits (its literal would not be "
                "exact)")
    return {"type": "Constant", "Value": "%d*2^%d" % (m, e) if e else str(m), "OutDataTypeStr": _fx(t)}


def _loop_unanchored(blocks, lines, n):
    ""
    fwd, bwd = {}, {}
    for l in lines:
        fwd.setdefault(l["src"], set()).add(l["dst"])
        bwd.setdefault(l["dst"], set()).add(l["src"])

    def reach(start, nxt):
        seen, stack = set(), list(nxt.get(start, ()))
        while stack:
            y = stack.pop()
            if y in seen:
                continue
            seen.add(y)
            stack += list(nxt.get(y, ()))
        return seen
    loop = reach(n, fwd) & reach(n, bwd)
    if n not in loop:
        return False
    for y in loop - {n}:
        od = str((blocks.get(y) or {}).get("OutDataTypeStr", "Inherit")).strip()
        if od and not od.startswith("Inherit"):
            return False




    others = sorted(loop - {n}, key=lambda y: (blocks.get(y) or {}).get("type", ""))
    kinds = [(blocks.get(y) or {}).get("type") for y in others]
    if kinds == ["Sum", "UnitDelay"]:
        sm, dl = others
        sb = blocks[sm]
        od = str(sb.get("OutDataTypeStr", "Inherit: Inherit via internal rule")).strip()
        into = {(l["dst"], int(l.get("dport", 1))): l["src"] for l in lines}
        wired = (str(sb.get("Inputs", "++")).strip() == "++" and into.get((sm, 2)) == dl and
                 into.get((sm, 1)) not in loop and into.get((n, 1)) == sm and into.get((dl, 1)) == n)


        db_ = blocks[dl]


        import fxgraph_lib as G
        sdef = dict(G.DEFAULTS["Sum"], InputSameDT="off")
        extra = {k for k in sb if k not in ("type", "Inputs", "OutDataTypeStr")}
        wired = wired and all(k in sdef and str(sb[k]).strip() == sdef[k] for k in extra) and\
            set(db_) <= {"type", "InitialCondition", "SampleTime"} and\
            str(db_.get("InitialCondition", "0")).strip() in ("0", "0.0") and\
            str(db_.get("SampleTime", "-1")).strip() in ("-1", "1")
        if wired and od in ("Inherit: Inherit via internal rule", "Inherit: Same as first input"):
            return od
    return True





_IR, _SF = "Inherit: Inherit via internal rule", "Inherit: Same as first input"
_INT8, _S12E4, _INT16 = (1, 8, 0), (1, 12, 4), (1, 16, 0)
_LOOP_RECORDED = set()
for _t in ("Bias", "IncrementRealWorld", "IncrementStoredInteger", "DecrementRealWorld", "DecrementStoredInteger"):
    _pp = (Fraction(1), "off") if _t == "Bias" else None
    for _m in (_IR, _SF):
        _LOOP_RECORDED.add((_t, _m, _INT8, _pp))
    _LOOP_RECORDED.add((_t, _SF, _S12E4, _pp))
for _m in (_IR, _SF):
    _LOOP_RECORDED.update({("Math", _m, _INT8, Fraction(5)), ("Math", _m, _INT16, Fraction(5))})
for _ty in ((0, 8, 0), (0, 16, 0), (1, 16, 0), (1, 16, 8)):
    for _m in (_IR, _SF):
        _LOOP_RECORDED.update({("Bias", _m, _ty, (Fraction(1), "off")), ("IncrementStoredInteger", _m, _ty, None)})
_LOOP_RECORDED.update({("Bias", _SF, (1, 10, 3), (Fraction(1), "off")), ("IncrementStoredInteger", _SF, (1, 10, 3), None)})
for _bv in (Fraction(-3), Fraction(2), Fraction(1, 2)):
    _LOOP_RECORDED.add(("Bias", _IR, _INT8, (_bv, "off")))
_LOOP_RECORDED.add(("Bias", _IR, _INT8, (Fraction(1), "on")))
_LOOP_RECORDED.update({("Math", _IR, (0, 8, 0), Fraction(5)), ("Math", _IR, _INT8, Fraction(3)),
                       ("Math", _IR, _INT16, Fraction(7))})


def _recorded_loop(where, t, b, ty, mode, blocks, lines, n):
    ""
    if t == "Bias":
        par = (_num(b.get("Bias", "0"), where + ".Bias"), str(b.get("SaturateOnIntegerOverflow", "off")))
    elif t == "Math":
        dsrc = next((l["src"] for l in lines if l["dst"] == n and int(l.get("dport", 1)) == 2), None)
        db = blocks.get(dsrc, {}) if dsrc else {}
        par = _num(db.get("Value", ""), where) if db.get("type") == "Constant" else None
    else:
        par = None
    ok_ = (t, mode, ty, par) in _LOOP_RECORDED
    if not ok_:
        import fxgraph_lib as G
        _refuse(where, ('%s of %s in a loop typed by inheritance only '
            '(Sum %s): this configuration was not recorded; '
            'give a block in the loop an explicit output type') % (t, G._tstr(ty), mode))


def typed_rewrite(spec, probe, hw=None):
    ""
    import fxgraph_lib as G
    tb = typed_blocks(spec)
    if not tb:
        return spec
    blocks = dict(spec["blocks"])
    lines = list(spec.get("lines", []))
    import parameter_bounds
    pnotes = dict(spec.get(parameter_bounds.NOTES_KEY) or {})
    for n in tb:
        b = blocks[n]
        t = b["type"]
        where = "design.blocks." + n
        cur = dict(spec, blocks=blocks, lines=lines)
        src = {int(l.get("dport", 1)): (l["src"], int(l.get("sport", 1))) for l in lines if l["dst"] == n}
        x = INTERNAL + n + "/b/"
        new, nl = {}, []
        probed = []
        shape = _loop_unanchored(blocks, lines, n) if t != "Ground" else False
        if shape is True:
            _refuse(where, "%s inside a feedback loop whose types come from inheritance only (no block in the loop "
                    "has an explicit output type): not recorded; give a block in the loop an "
                    "explicit output type" % t)

        def w(s_, d_, port=1):
            if isinstance(s_, tuple):
                nl.append(dict({"src": s_[0], "dst": d_, "dport": port}, **({"sport": s_[1]} if s_[1] != 1 else {})))
            else:
                nl.append({"src": s_, "dst": d_, "dport": port})
        if t == "Ground":
            users = [l for l in lines if l["src"] == n]
            ok_ = len(users) == 1 and blocks.get(users[0]["dst"], {}).get("type") == "Sum"
            if not ok_:
                _refuse(where, "Ground feeding anything but one Sum input: its type comes from back-propagation, "
                        "recorded only into a Sum")
            s_ = users[0]["dst"]
            others = sorted(int(l.get("dport", 1)) for l in lines if l["dst"] == s_ and l["src"] != n)
            if not others:
                _refuse(where, "Ground into a Sum without another input")
            sb = blocks[s_]
            sins = str(sb.get("Inputs", "++")).strip()
            if (len(sins) if not sins.isdigit() else int(sins)) != 2 or\
                    str(sb.get("OutDataTypeStr", "Inherit: Inherit via internal rule")).strip() !=\
                    "Inherit: Inherit via internal rule":


                _refuse(where, ('Ground into a Sum other than two-input with an inherited '
                    'output type (only that configuration was recorded)'))
            up, stack = set(), [l["src"] for l in lines if l["dst"] == s_ and l["src"] != n]
            while stack:
                y = stack.pop()
                if y in up:
                    continue
                up.add(y)
                stack += [l["src"] for l in lines if l["dst"] == y]
            if s_ in up:
                _refuse(where, "Ground into a Sum inside a feedback loop (not recorded)")
            ts = probe(cur, [(s_, others[0])])
            if not ts or ts[0] is None or ts[0] == G.BOOL:
                _refuse(where, "the type of the Sum's other input is not known")
            new[n] = _const(n, 0, ts[0])
        elif t == "Math" and math_op(b) == "mod":
            ts = probe(cur, [(n, 1), (n, 2)])
            if not ts or None in ts:
                _refuse(where, "the input types of Math mod are not known before its rewrite (a source typed by "
                        "back propagation or an internal rule resolved later, or a loop whose "
                        "types depend on the order of resolution); give the source an explicit output type")
            for tt in ts:
                if tt == G.BOOL or tt[2] != 0 or tt[1] not in (8, 16, 32):
                    _refuse(where, "Math Function mod of %s: only the integer classes int8 .. uint32 are accepted "
                            "(Simulink: PortValidationInputError)" % (tt,), "PORT_TYPE_INVALID")
            if ts[0] != ts[1]:
                _refuse(where, "Math Function mod of %s and %s (one integer class recorded)"
                        % (G._tstr(ts[0]), G._tstr(ts[1])), "TYPE_MISMATCH")
            probed = [(1, ts[0]), (2, ts[1])]
            if isinstance(shape, str):
                _recorded_loop(where, t, b, ts[0], shape, blocks, lines, n)
            dsrc = src.get(2)
            db = blocks.get(dsrc[0], {}) if dsrc else {}
            if db.get("type") != "Constant":


                dv = None
            else:
                dv = _num(db.get("Value", ""), "design.blocks.%s.Value" % dsrc[0])
                if dv.denominator != 1:
                    _refuse(where, "a non-integer divisor")
            p = params(n, b)


            ty = ts[0]
            s, wl = ty[0], ty[1]
            if dv == 0:
                new[n] = {"type": "DataTypeConversion", "OutDataTypeStr": _fx(ty), "RndMeth": "Floor",
                          "SaturateOnIntegerOverflow": "off"}
                w(src[1], n)
            elif dv is None:
                q, pr, r, rc, nz = x + "q", x + "p", x + "r", x + "rc", x + "nz"
                new[q] = {"type": "Product", "Inputs": "*/", "OutDataTypeStr": _fx((1, wl + 2, 0)), "RndMeth": "Floor",
                          "SaturateOnIntegerOverflow": "off"}
                w(src[1], q, 1)
                w(dsrc, q, 2)
                new[pr] = {"type": "Product", "Inputs": "**", "OutDataTypeStr": _fx((1, 2 * wl + 3, 0)),
                           "RndMeth": "Floor", "SaturateOnIntegerOverflow": "off"}
                w(dsrc, pr, 1)
                w(q, pr, 2)
                new[r] = {"type": "Sum", "Inputs": "+-", "OutDataTypeStr": _fx((1, 2 * wl + 4, 0)),
                          "AccumDataTypeStr": _fx((1, 2 * wl + 4, 0)), "RndMeth": "Floor",
                          "SaturateOnIntegerOverflow": "off"}
                w(src[1], r, 1)
                w(pr, r, 2)
                new[rc] = {"type": "DataTypeConversion", "OutDataTypeStr": _fx(ty), "RndMeth": "Floor",
                           "SaturateOnIntegerOverflow": "off"}
                w(r, rc)
                new[nz] = {"type": "CompareToConstant", "relop": "~=", "const": "0", "OutDataTypeStr": "boolean"}
                w(dsrc, nz)
                new[n] = {"type": "Switch", "Criteria": "u2 ~= 0", "Threshold": "0"}
                w(rc, n, 1)
                w(nz, n, 2)
                w(src[1], n, 3)
            else:
                q, pr, r = x + "q", x + "p", x + "r"
                new[q] = {"type": "Product", "Inputs": "*/", "OutDataTypeStr": _fx((1, wl + 2, 0)), "RndMeth": "Floor",
                          "SaturateOnIntegerOverflow": "off"}
                w(src[1], q, 1)
                w(dsrc, q, 2)
                new[pr] = {"type": "Product", "Inputs": "**", "OutDataTypeStr": _fx((1, 2 * wl + 3, 0)),
                           "RndMeth": "Floor", "SaturateOnIntegerOverflow": "off"}
                w(dsrc, pr, 1)
                w(q, pr, 2)
                new[r] = {"type": "Sum", "Inputs": "+-", "OutDataTypeStr": _fx((1, 2 * wl + 4, 0)),
                          "AccumDataTypeStr": _fx((1, 2 * wl + 4, 0)), "RndMeth": "Floor",
                          "SaturateOnIntegerOverflow": "off"}
                w(src[1], r, 1)
                w(pr, r, 2)
                new[n] = {"type": "DataTypeConversion", "OutDataTypeStr": _fx(ty), "RndMeth": "Floor",
                          "SaturateOnIntegerOverflow": "off"}
                w(r, n)
                _ = s
        elif t == "Math":
            op = math_op(b)
            nin = 2 if op == "rem" else 1
            for k in range(1, nin + 1):
                if k not in src:
                    _refuse(where, "input %d is not connected" % k, "BAD_CONNECTION")
            ts = probe(cur, [(n, k) for k in range(1, nin + 1)])
            if (not ts or None in ts) and _from_complex(cur, n):


                _refuse(where, "Math Function %s of a complex signal is not supported (complex signals: Sum, Product, "
                        "Gain, Unit Delay, conj and the Real-Imag blocks)" % op)
            if not ts or None in ts:
                _refuse(where, "the input types of Math Function %s are not known before its rewrite (a source "
                        "typed by back propagation or an internal rule resolved later, or a loop "
                        "whose types depend on the order of resolution); give the source an explicit output type" % op)
            for tt in ts:
                _math_l18_type(n, op, tt)
            if op == "rem" and ts[1] != ts[0]:
                _refuse(where, "Math Function rem of %s and %s (recorded with one type on both inputs)"
                        % (G._tstr(ts[0]), G._tstr(ts[1])))
            probed = [(k + 1, tt) for k, tt in enumerate(ts)]
            if isinstance(shape, str):
                _recorded_loop(where, t, b, ts[0], shape, blocks, lines, n)
            p = params(n, b)
            rnd, sat = p["RndMeth"], p["SaturateOnIntegerOverflow"]


            od = p["OutDataTypeStr"]
            ty = ts[0]
            internal = od == "Inherit: Inherit via internal rule"
            if od not in MATH_L18_OUT and not internal and G._fixdt(od, where + ".OutDataTypeStr") is None:
                _refuse(where + ".OutDataTypeStr", "Math Function %s with OutDataTypeStr %r: recorded with %s, an "
                        "explicit fixdt or the internal rule" % (op, od, " / ".join(MATH_L18_OUT)))

            out = ty if od == "Inherit: Same as first input" or op == "rem" else None if internal else\
                G._fixdt(od, where + ".OutDataTypeStr")
            if internal and op == "reciprocal":



                out = (ty[0], ty[1], ty[1] - 1 - ty[0] - ty[2])



                words = [w_ for w_ in G.hw_words(hw) if w_ >= ty[1]]
                if words:
                    out = (ty[0], min(words), out[2])
            if op in ("square", "magnitude^2"):


                new[n] = {"type": "Product", "Inputs": "**", "OutDataTypeStr": "Inherit: Inherit via internal rule"
                          if out is None else _fx(out), "RndMeth": rnd, "SaturateOnIntegerOverflow": sat}
                w(src[1], n, 1)
                w(src[1], n, 2)
            elif op == "reciprocal":


                one = x + "one"
                new[one] = _const(one, 1, (0, 1, 0))
                new[n] = {"type": "Product", "Inputs": "*/", "OutDataTypeStr": "Inherit: Inherit via internal rule"
                          if out is None else _fx(out), "RndMeth": rnd, "SaturateOnIntegerOverflow": sat}
                w(one, n, 1)
                w(src[1], n, 2)
            else:
                wl = ty[1]
                q, pr, r, rc, z, nz = x + "q", x + "p", x + "r", x + "rc", x + "zero", x + "nz"

                new[q] = {"type": "Product", "Inputs": "*/", "OutDataTypeStr": _fx((1, wl + 2, 0)), "RndMeth": "Zero",
                          "SaturateOnIntegerOverflow": "off"}
                w(src[1], q, 1)
                w(src[2], q, 2)
                new[pr] = {"type": "Product", "Inputs": "**", "OutDataTypeStr": _fx((1, 2 * wl + 3, 0)),
                           "RndMeth": "Floor", "SaturateOnIntegerOverflow": "off"}
                w(src[2], pr, 1)
                w(q, pr, 2)
                new[r] = {"type": "Sum", "Inputs": "+-", "OutDataTypeStr": _fx((1, 2 * wl + 4, 0)),
                          "AccumDataTypeStr": _fx((1, 2 * wl + 4, 0)), "RndMeth": "Floor",
                          "SaturateOnIntegerOverflow": "off"}
                w(src[1], r, 1)
                w(pr, r, 2)
                new[rc] = {"type": "DataTypeConversion", "OutDataTypeStr": _fx(ty), "RndMeth": "Floor",
                           "SaturateOnIntegerOverflow": "off"}
                w(r, rc)
                new[z] = _const(z, 0, ty)
                new[nz] = {"type": "CompareToConstant", "relop": "~=", "const": "0", "OutDataTypeStr": "boolean"}
                w(src[2], nz)
                new[n] = {"type": "Switch", "Criteria": "u2 ~= 0", "Threshold": "0"}
                w(rc, n, 1)
                w(nz, n, 2)
                w(z, n, 3)
        else:
            ts = probe(cur, [(n, 1)])
            if not ts or ts[0] is None:


                _refuse(where, "the input type of %s is not known before its rewrite: its source takes its type from "
                        "back propagation or an internal rule resolved later (or a loop whose types depend on the order "
                        "of resolution); give the source an explicit output type" % t)
            ty = ts[0]
            if ty == G.BOOL:
                _refuse(where, "%s of a boolean input (not recorded)" % t)
            probed = [(1, ty)]
            if isinstance(shape, str):
                _recorded_loop(where, t, b, ty, shape, blocks, lines, n)
            s, wl, fl = ty
            lsb = Fraction(1, 2 ** fl) if fl >= 0 else Fraction(2 ** -fl)
            lo, hi = (-(1 << (wl - 1)), (1 << (wl - 1)) - 1) if s else (0, (1 << wl) - 1)
            p = params(n, b)
            if t == "BitReduce":
                mode = p["mode"]
                cmp = x + "c"
                if mode in ("AND", "OR"):
                    allones = -1 if s else (1 << wl) - 1
                    cv = (allones if mode == "AND" else 0) * lsb
                    new[cmp] = {"type": "CompareToConstant", "relop": "==" if mode == "AND" else "~=",
                                "const": repr(float(cv)), "OutDataTypeStr": "boolean"}
                    w(src[1], cmp)
                else:

                    pat = x + "pat"
                    new[pat] = {"type": "DataTypeConversion", "OutDataTypeStr": "fixdt(0,%d,0)" % wl,
                                "ConvertRealWorld": "Stored Integer (SI)", "RndMeth": "Floor",
                                "SaturateOnIntegerOverflow": "off"}
                    w(src[1], pat)
                    bits = []
                    for k in range(wl):
                        e, z = x + "e%d" % k, x + "z%d" % k
                        new[e] = {"type": "ExtractBits", "bitsToExtract": "Range of bits",
                                  "bitIdxRange": "[%d %d]" % (k, k), "outScalingMode": "Treat bit field as an integer"}
                        w(pat, e)
                        new[z] = {"type": "CompareToConstant", "relop": "~=", "const": "0",
                                  "OutDataTypeStr": "boolean"}
                        w(e, z)
                        bits.append(z)
                    if len(bits) == 1:
                        cmp = bits[0]
                    else:
                        new[cmp] = {"type": "LogicalOperator", "Operator": "XOR", "Inputs": str(len(bits))}
                        for k, z in enumerate(bits):
                            w(z, cmp, k + 1)
                new[n] = {"type": "DataTypeConversion", "OutDataTypeStr": "fixdt(0,1,0)", "RndMeth": "Floor",
                          "SaturateOnIntegerOverflow": "off"}
                w(cmp, n)
            else:
                sat = "off"
                if t == "Bias":
                    bv = _num(p["Bias"], where + ".Bias")
                    q_ = bv / lsb


                    qi = (q_.numerator * 2 + q_.denominator) // (2 * q_.denominator)





                    G._param_overflow(bv, ty, where + ".Bias", "Bias %s: Bias" % n,
                                      mode=(hw or {}).get("ParameterOverflowMsg", G.PARAM_OVERFLOW_DEFAULT))



                    out_ = qi < lo or qi > hi
                    qi = min(max(qi, lo), hi)
                    delta = qi * lsb
                    if delta != bv:
                        pnotes[where + ".Bias"] = {"written": G._fmt_num(bv), "type": G._tstr(tuple(ty)),
                                                   "used": G._fmt_num(delta),
                                                   "why": "saturated to the type's bound" if out_ else
                                                   "rounded to the type's precision"}
                    sat = p["SaturateOnIntegerOverflow"]
                    sign = "+"
                elif t in ("IncrementRealWorld", "DecrementRealWorld"):




                    q_ = Fraction(1) / lsb
                    if q_ > hi + 1 and (hw or {}).get("ParameterOverflowMsg", G.PARAM_OVERFLOW_DEFAULT) == "error":
                        _refuse(where, ("%s of %s: 1.0 is beyond the input type's maximum + 1 "
                            'LSB, where Simulink stops (fxpParameterOverflow under '
                            'the default diagnostics); give the input integer bits') % (t, G._tstr(ty)), "PORT_TYPE_INVALID")
                    qi = min((q_.numerator * 2 + q_.denominator) // (2 * q_.denominator), hi)
                    delta = qi * lsb
                    sign = "+" if t.startswith("Increment") else "-"
                else:
                    delta = lsb
                    sign = "+" if t.startswith("Increment") else "-"
                k_ = x + "k"
                new[k_] = _const(n, delta, ty)
                new[n] = {"type": "Sum", "Inputs": "+" + sign, "OutDataTypeStr": _fx(ty), "RndMeth": "Floor",
                          "SaturateOnIntegerOverflow": sat}
                w(src[1], n, 1)
                w(k_, n, 2)


        for port, pt in probed:
            if pt is None or pt == G.BOOL or port not in src:
                continue
            chk, ref = x + "chk%d" % port, x + "ref%d" % port
            new[ref] = _const(ref, 0, pt)
            new[chk] = {"type": "DataTypeDuplicate", "NumInputPorts": "2"}
            w(src[port], chk, 1)
            w(ref, chk, 2)
        lines = [l for l in lines if l["dst"] != n] + nl
        blocks.update(new)
    return dict(spec, blocks=blocks, lines=lines, **({parameter_bounds.NOTES_KEY: pnotes} if pnotes else {}))
