"""How a request writes the Discrete PID Controller: read once, at the entrance, before any rule looks.

One name for the block, one spelling for each value, one type for its insides. Every setting goes through the shared readers: menus and flags
through fxgraph_lib.resolve_enums, numbers through fxnum.canonical, types through fxcore._type_key. An unknown value is refused also where the
setting has no effect. The block has 52 type fields. `Precision` is a word of this engine and not of Simulink: a short form that fills them
all. A request may write the fields, the short form, or both where they agree. The rules behind this module see one name and `Precision`."""
import json

import fxgraph_lib as G
import fxnum

NAME = "DiscretePIDController"          # every table and rule of the engine knows this one
SPELLINGS = ("Discrete PID Controller", NAME, "DiscretePID", "Discrete PID")
INTERNAL, BACK = "Inherit: Inherit via internal rule", "Inherit: Inherit via back propagation"
FIELDS = {k+"DataTypeStr": INTERNAL for k in """
    PParam PGainOut PProdOut IParam IGainOut IProdOut DParam DGainOut DProdOut NParam NGainOut NProdOut KbParam KbOut KtParam KtOut
    IntegratorOut FilterOut UngainTsProdOut UintegralTsProdOut UdiffTsProdOut NTsProdOut ReciprocalOut DivideOut DifferentiatorOut
    SumOut SumAccum SumDOut SumDAccum SumI1Out SumI1Accum SumI2Out SumI2Accum SumI3Out SumI3Accum SumI4Out SumI4Accum
    SumDenOut SumDenAccum SumNumOut SumNumAccum FilterDiffNumAccum FilterDiffNumProductOutput FilterDiffDenAccum FilterDiffDenProductOutput
    FilterDiffOutCoef""".split()}
FIELDS.update({k+"DataTypeStr": BACK for k in ("PCopyOut", "NCopyOut", "ClampingZeroOut", "FilterDenConstantOut")})
FIELDS.update(SaturationOutDataTypeStr="Inherit: Same as input", ExternalSaturationOutDataTypeStr="Inherit: Same as second input")
# Read only with output limits from outside, which every rule refuses.
UNUSED = "ExternalSaturationOutDataTypeStr"
# Settings the rules do not know, at the only value that changes nothing.
QUIET = dict(LimitIntegrator="off", UseExternalDerivativeSource="off", TunerSelectOption="Transfer Function Based (PID Tuner App)")
BOUNDS = [k+m for m in ("Max", "Min") for k in """
    ClampingZeroOut DOut DParam DifferentiatorOut DivideOut FilterDenConstantOut FilterDiffOutCoef FilterOut IOut IParam IntegratorOut
    KbOut KbParam KtOut KtParam NCopyOut NOut NParam NTsProdOut PCopyOut POut PParam ReciprocalOut SaturationOut SumDOut SumDenOut
    SumI1Out SumI2Out SumI3Out SumI4Out SumNumOut SumOut UdiffTsProdOut UintegralTsProdOut UngainTsProdOut""".split()]
# Carries type fields that are not all one from here to pid_dialog.py. No request may write it.
MIXED = "_TypeFields"
SAME, FIRST = "Inherit: Same as input", "Inherit: Same as first input"
METHODS = ("Forward Euler", "Backward Euler", "Trapezoidal")
MENUS = dict(Controller=("PID", "PI", "PD", "P", "I"), Form=("Parallel", "Ideal"), TimeDomain=("Continuous-time", "Discrete-time"),
             IntegratorMethod=METHODS, FilterMethod=METHODS, ControllerParametersSource=("internal", "external"),
             InitialConditionSource=("internal", "external"), ExternalReset=("none", "rising", "falling", "either", "level"),
             AntiWindupMode=("none", "back-calculation", "clamping"), SatLimitsSource=("internal", "external"),
             InitialConditionSetting=("Auto", "Output"), TunerSelectOption=(QUIET["TunerSelectOption"], "Frequency Response Based"))
MENUS.update(dict.fromkeys("""UseExternalTs UseExternalDerivative UseExternalDerivativeSource UseKiTs UseFilter LimitOutput LimitIntegrator
    LimitIntegratorOutput TrackingMode ZeroCross IgnoreLimit LinearizeAsGain SaturateOnIntegerOverflow LockScale
    IntegratorStateMustResolveToSignalObject FilterStateMustResolveToSignalObject""".split(), ("on", "off")))
G.ENUM_OPTIONS.update({(NAME, k): v for k, v in MENUS.items()})
# Not known to be the whole menu: another text is not supported, and is not called wrong.
G.INCOMPLETE_ENUMS.update((NAME, k) for k in ("ExternalReset", "InitialConditionSetting", "TunerSelectOption", "IntegratorMethod", "FilterMethod"))
NUMBERS = dict(P="1", I="1", D="0", N="100", Kb="1", Kt="1", InitialConditionForIntegrator="0", InitialConditionForFilter="0",
               DifferentiatorICPrevScaledInput="0", LowerSaturationLimit="-Inf", UpperSaturationLimit="Inf",
               LowerIntegratorSaturationLimit="-Inf", UpperIntegratorSaturationLimit="Inf", SampleTime="-1")


def every(kind="fixdt(1,16,8)"):
    """The one spelling that sets every inner type, in the words of the block's dialog."""
    return (f"{kind} in every field of this block whose name ends in DataTypeStr (PParamDataTypeStr, PGainOutDataTypeStr, IntegratorOutDataTypeStr, "
            "SumOutDataTypeStr and the others)")


def single_gain_hint(d, loop=False):
    """For P or I, never suggest a grid on which the active gain overflows."""
    if d.c not in ("P", "I"):
        return every()
    gain = d.values[d.c]
    if loop and not gain:
        return f"a nonzero {d.c}, for example 1, and {every()}. This changes the controller"
    # Prefer the usual grid, then try other binary points on the same word.
    for f in (8, *range(7, 0, -1), *range(9, 15)):
        scaled = gain * (1 << f)
        if -32768 <= scaled <= 32767 and (not gain or 2*abs(scaled) >= 1):
            return every(f"fixdt(1,16,{f})")+". This changes the arithmetic"
    return f"a gain that fits the chosen grid, for example {d.c}=1 with {every()}. This changes the controller"


def type_field(d):
    """The field that a refusal of the inner types names: the first one written, or the output of the first gain."""
    return next(iter(d.fields), "Precision" if d.grid else d.c[0]+"GainOutDataTypeStr")


def refuse(name, field, why):
    raise G.GraphError("UNSUPPORTED", f"design.blocks.{name}.{field}", why)


def number(name, field, text, kind="scalar"):
    value = fxnum.canonical(text, kind)
    if isinstance(value, fxnum.NumError):
        raise G.GraphError(value.code, f"design.blocks.{name}.{field}", f"{field}: {value.message}")
    return value


def read(name, block):
    """Every setting in its one spelling. What is no text at all is left for the refusal of pid_dialog.py."""
    where = f"design.blocks.{name}"
    if MIXED in block:
        refuse(name, MIXED, "there is no such setting; write the type fields themselves")
    b = {k: G.param_text_rules(NAME, k, v, where) if isinstance(v, str) and k != "type" else v for k, v in block.items()}
    b = G.resolve_enums(NAME, b, where)
    for k, library in NUMBERS.items():
        if isinstance(b.get(k), str):
            b[k] = number(name, k, b[k])
            if float(b[k]) == float(library):
                b[k] = library
    for k in BOUNDS:
        if k in b and number(name, k, b[k], "any") != "[]":
            refuse(name, k, f"{k} is answered only at the library's value []")
        b.pop(k, None)
    for k in FIELDS.keys() | {"Precision"}:
        if isinstance(b.get(k), str):
            b[k] = G.fc._type_key(b[k])
    return b


def said(value):
    return G._tstr(value) if isinstance(value, tuple) else str(value)


def coupled(name, fields):
    """XGainOutDataTypeStr and XProdOutDataTypeStr are two names of one value of the dialog (request 04: written on the gain, it was read back on the
    product in all 229 places). Under the name of the gain from here on; two values are refused."""
    fields = dict(fields)
    for x in "PIDN":
        gain, product = x+"GainOutDataTypeStr", x+"ProdOutDataTypeStr"
        if product in fields:
            v = fields.pop(product)
            v = SAME if isinstance(v, str) and len(v) >= len(FIRST) and G.resolve_option(v, (FIRST,)) else v
            if gain in fields and fields[gain] != v:
                refuse(name, product, f"{gain} says {said(fields[gain])} and {product} says {said(v)}: in Simulink they are one setting under two names, so write one of the two, or the same in both")
            fields[gain] = v
    return fields


def settled(name, block):
    """The block with one name, and with `Precision` in place of its type fields."""
    b = read(name, dict(block, type=NAME))
    for k, v in QUIET.items():
        if b.pop(k, v) != v:
            refuse(name, k, f"{k} is answered only at the library's value {v}")
    fields = coupled(name, {k: b.pop(k) for k in FIELDS if k in b})
    typed, own = {}, {}
    for k, v in fields.items():
        if isinstance(v, tuple):
            typed[k] = v
        elif G.resolve_option(v, (FIELDS[k],)) is None or len(str(v)) < len(FIELDS[k]):
            other = SAME if k.endswith("GainOutDataTypeStr") else FIRST if k.startswith("Sum") else None
            if other is None or G.resolve_option(v, (other,)) is None or len(str(v)) < len(other):
                refuse(name, k, f"{k} is {said(v)!r}; answered are the library's own {FIELDS[k]!r}{f', {other!r}' if other else ''}, or a type such as fixdt(1,16,12)")
            own[k] = other
    short = b.get("Precision", "Inherit")
    if isinstance(short, tuple):
        b["Precision"] = said(short)
    elif short != "Inherit":
        refuse(name, "Precision", f"Precision is {said(short)!r}; write one type such as fixdt(1,16,12), or leave it out for the library's rule")
    if isinstance(short, tuple):
        for k in sorted(fields.keys()-typed.keys()-own.keys()):
            refuse(name, "Precision", f"Precision says {said(short)} and {k} says {said(fields[k])}: Precision is a short form for one type in every field that ends in "
                                      f"DataTypeStr, so leave {k} out, or write the same type in both")
    if not typed and not own:
        return b          # (all at the library's rule, or only Precision)
    if isinstance(short, tuple):
        for k, v in {**typed, **own}.items():
            if v != short:
                refuse(name, "Precision", f"Precision says {said(short)} and {k} says {said(v)}: Precision is a short form for one type in every field that ends in DataTypeStr, so write "
                                          "one of the two, or the same type in both")
        return b
    left = [k for k in FIELDS if k not in typed and k != UNUSED and k[1:] != "ProdOutDataTypeStr"]
    kinds = set(typed.values())
    if not left and not own and len(kinds) == 1:
        b["Precision"] = said(kinds.pop())
        return b
    b[MIXED] = json.dumps({**{k: said(v) for k, v in typed.items()}, **own}, sort_keys=True)
    return b


def request(req):
    """The request with every such block settled; the same object where there is none."""
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict):
        return req
    new = {n: settled(n, b) for n, b in blocks.items() if isinstance(b, dict) and b.get("type") in SPELLINGS}
    return dict(req, design=dict(design, blocks={**blocks, **new})) if new else req


def explain(q, refusal):
    """The block exists. Where the last word was that it does not, say which of its settings or what beside it stands in the way."""
    blocks = q["design"]["blocks"]
    names = [n for n, b in blocks.items() if isinstance(b, dict) and b.get("type") == NAME]
    if refusal.code != "UNKNOWN_BLOCK_TYPE" or not names or refusal.where not in {f"design.blocks.{n}.type" for n in names}:
        return
    import pid_loop
    from pid_dialog import D0, I0, PREV, Dialog
    name = names[0]
    d = Dialog(name, blocks[name])          # (names a setting or a value that no rule reads)
    if len(names) > 1:
        refuse(name, "type", f"one Discrete PID Controller in a design is answered; here stand {len(names)}: {', '.join(names)}")
    if pid_loop.candidate(q):
        return
    given = [v.get("type") for v in (q.get("inputs") or {}).values() if isinstance(v, dict)]
    if "double" in given or "single" in given:
        d.check(d.grid is None, "Precision", f"Inherit for an input of {given[0]}: a written type was compared with Simulink on fixed-point inputs only")
        d.check(d.c != "I", "Controller", "P, PI, PD or PID on a double or single input")
        d.check(not d.limited, "LimitOutput", "off on a double or single input: limits were compared with Simulink in fixed point only")
        d.check(not d.ki_ts, "UseKiTs", "off on a double or single input")
        d.check(d.reset == "none", "ExternalReset", "none on a double or single input")
        d.check(not d.external, "InitialConditionSource", "internal")
        for k in (I0, D0, PREV):
            d.check(not d.values[k], k, "0 on a double or single input")
        d.check("D" not in d.c or not d.fm or d.values["N"] > 0, "N", "a positive filter coefficient")
    others = [n for n, b in blocks.items() if n != name and isinstance(b, dict) and b.get("type") not in ("Inport", "Outport")]
    beside = f"; here stands {others[0]} ({blocks[others[0]].get('type')}) beside it" if others else ""
    refuse(name, "type", f"this controller is answered between one Inport and one Outport, or in one feedback loop{beside}")
