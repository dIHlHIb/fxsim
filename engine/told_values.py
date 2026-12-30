"""What a rule behind the first reading must say of its parameters, whatever rule it is: a value that its type does not hold is used otherwise than it is written, and
the reply names it (parameter_quantization); a value more than one step beyond the type's bound stops Simulink at its default setting (ParameterOverflowMsg
error), so it is no value to go on with. And what the wires of such an answer must be: every line comes out of a port that is there, and an Inport that states a type is
given words of that type. One place for all of these rules, asked before any answer of theirs goes out."""
import math
import re
from fractions import Fraction

import fxgraph_lib as G

# the value and the setting that holds its type, where the request writes one
PAIRS = {"DiscreteFilter": (("Numerator", "NumCoefDataTypeStr"), ("Denominator", "DenCoefDataTypeStr")),
         "DiscreteTransferFcn": (("Numerator", "NumCoefDataTypeStr"), ("Denominator", "DenCoefDataTypeStr")),
         "DiscreteFir": (("Coefficients", "CoefDataTypeStr"),),
         "Gain": (("Gain", "ParamDataTypeStr"),),
         "Saturation": (("UpperLimit", "OutDataTypeStr"), ("LowerLimit", "OutDataTypeStr")),
         "Constant": (("Value", "OutDataTypeStr"),),
         "Lookup1D": (("Table", "TableDataTypeStr"), ("BreakpointsForDimension1", "BreakpointsForDimension1DataTypeStr")),
         "DiscreteIntegrator": (("gainval", "ICGainDataTypeStr"),)}


def values(text):
    """the numbers of a plain list, by element, or None where it is anything else"""
    from fxrequest import _number

    def number(x):   # (MATLAB reads the text as a double)
        v = _number(x.lstrip("+-")) if re.fullmatch(r"[-+]?[^-+].*", x) else None
        return None if v is None else Fraction(float(v)) * (-1 if x[0] == "-" else 1)
    text = str(text).strip()
    parts = re.split(r"[\s,;]+", text[1:-1].strip()) if text[:1] == "[" and text[-1:] == "]" else [text]
    found = [number(x) for x in parts if x]
    return None if not found or any(x is None for x in found) else found


def biquad(b):
    """the taps of a Biquad Filter beside their types: the denominator has the first width and the second fraction"""
    w, f, g = (str(b.get(k, "")).strip() for k in ("firstCoeffWordLength", "firstCoeffFracLength", "secondCoeffFracLength"))
    if not all(re.fullmatch(r"\d+", x) for x in (w, f, g)):
        return
    rows = str(b.get("BiQuadCoeffs", "")).strip()
    for r, line in enumerate(rows[1:-1].split(";") if rows[:1] == "[" else (), 1):
        taps = values("[" + line + "]") or ()
        for c, v in enumerate(taps, 1):
            if len(taps) == 6 and c != 4:
                yield "BiQuadCoeffs[%d,%d]" % (r, c), v, (1, int(w), int(f if c < 4 else g))


def parameters(b):
    if b.get("type") == "BiquadFilter":
        yield from biquad(b)
    for key, kind in PAIRS.get(b.get("type"), ()):
        t = G.fc._named_type(str(b[kind])) if isinstance(b.get(kind), str) and key in b else None
        found = values(b[key]) if isinstance(t, tuple) and len(t) == 3 else None
        for j, v in enumerate(found or ()):
            yield G._elem_where(key, j, len(found)), v, t


def tell(q, result):
    """the notes that are missing go into the reply; what Simulink would not start with is refused"""
    notes = dict(result.get("parameter_quantization") or {})
    allowed = str((q.get("hw") or {}).get("ParameterOverflowMsg", "error")).strip().lower() in ("none", "warning")
    for n, b in q["design"]["blocks"].items():
        for at, v, (s, w, f) in parameters(b):
            where, x = "design.blocks.%s.%s" % (n, at), Fraction(v) * Fraction(2) ** f
            low, high = (-(1 << w - 1), (1 << w - 1) - 1) if s else (0, (1 << w) - 1)
            if not low - 1 < x <= high + 1 and not allowed:   # (one step beyond the upper bound is held at the bound, as in the first reading)
                raise G.GraphError("UNSUPPORTED", where, "%s is outside %s, and Simulink does not start with it at its default setting: write a type that holds it, or a "
                                   "value inside" % (G._fmt_num(v), G._tstr((s, w, f))))
            if x > high and not allowed:
                raise G.GraphError("UNSUPPORTED", where, "%s is one step above what %s holds: Simulink holds it at the bound at some blocks, and at this one it was not "
                                   "compared: write a type that holds it" % (G._fmt_num(v), G._tstr((s, w, f))))
            if where not in notes and where.split("[")[0] not in notes:
                G._param_note(v, (s, w, f), where, notes)
    result["parameter_quantization"] = notes


MATRICES = {"BiquadFilter": ("BiQuadCoeffs",), "Lookup2D": ("Table",), "LookupND": ("Table",), "DirectLookupND": ("Table",), "InterpolationUsingPrelookup": ("Table",),
            "Interpolation_n-D": ("Table",), "MATLABFunction": ("Script",)}
UNREAD = ("Name", "Description", "Tag", "AttributesFormatString")


def unproved(q):
    """What the rules behind the first reading must not take up, whichever of them would: a list written as a column (a row for each output: a filter with the column
    [1;-1] has two outputs, and these rules read lists of one signal), and a filter with a written state type beside a reset port (Simulink starts or stops by
    the type of the reset signal, which is not recorded)."""
    design = q.get("design") if isinstance(q, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict) or not all(isinstance(b, dict) and isinstance(b.get("type"), str) for b in blocks.values()):
        return True
    for b in blocks.values():
        for k, v in b.items():
            if k == "type" or k in UNREAD or not isinstance(v, str):
                continue
            if re.search(r"[\])]\s*\.?'", v) or re.search(r"\[[^\]]*\S[^\]]*[\n\r][^\]]*\S[^\]]*\]", v):   # (a transpose, brackets or none, and a line break inside brackets, also in a matrix)
                return True
            if k in MATRICES.get(b["type"], ()) or "[" not in v:
                continue
            if re.search(r"\[[^\]]*[;\n\r][^\]]*\S[^\]]*\]|\]\s*\.?'|\btranspose\s*\(", v):
                return True
        if b["type"] in ("DiscreteFilter", "DiscreteTransferFcn", "DiscreteFir") and str(b.get("ExternalReset", "None")).strip().lower() != "none" and not str(
                b.get("StateDataTypeStr", "Inherit")).strip().lower().startswith("inherit"):
            return True
    return False


def stated(q, result):
    """design.port_types: types that a port states of a signal. Asked of every answer on its way out, whichever path it came by: the block is there, and the type
    that the answer reports of it is the one stated. What the answer reports no type of was not compared, and is refused."""
    design = q.get("design") if isinstance(q, dict) else None
    rows = design.get("port_types") if isinstance(design, dict) else None
    if not rows:
        return
    if not isinstance(rows, list):
        raise G.GraphError("BAD_PARAM", "design.port_types", "a list of {\"block\": name, \"type\": type string} is wanted")
    known, ports = result.get("compiled_types") or {}, result.get("compiled_port_types") or {}

    def plain(t):
        try:
            return G.fc._named_type(str(t)) or str(t)
        except (ValueError, KeyError):
            return str(t)
    for i, row in enumerate(rows):
        at = str(row.get("where") or "design.port_types[%d]" % i) if isinstance(row, dict) else "design.port_types[%d]" % i
        if not isinstance(row, dict) or not isinstance(row.get("block"), str) or not isinstance(row.get("type"), str):
            raise G.GraphError("BAD_PARAM", at, "{\"block\": name, \"type\": type string} is wanted")
        n = row["block"]
        if n not in design["blocks"]:
            raise G.GraphError("BAD_PARAM", at, "no block %r in the design" % n)
        have = known.get(n, ports.get(n))
        if not isinstance(have, str):
            raise G.GraphError("UNSUPPORTED", at, "the type stated of %s cannot be compared here: this design is answered by a path that reports no type of that block; leave "
                               "the entry out" % n)
        rule = str(design["blocks"][n].get("OutDataTypeStr", "Inherit: Inherit via back propagation" if design["blocks"][n].get("type") == "DataTypeConversion" else ""))
        if plain(have) != plain(row["type"]) and "back propagation" in rule.lower():
            raise G.GraphError("UNSUPPORTED", at, "%s takes its type by back propagation, and a type that stands only in port_types is not carried back to it here: write "
                               "OutDataTypeStr %s at %s" % (n, row["type"], n))
        if plain(have) != plain(row["type"]):
            raise G.GraphError("TYPE_MISMATCH", at, "the port declares %s but its signal compiles to %s (a port does not convert: Simulink reports a data type mismatch)" % (
                row["type"], have))


def _reads(text):
    found = values(text)
    if found is None:
        try:
            import fxreal
            found = [float(fxreal.param(str(text), "double"))]
        except Exception:   # (an expression that only its own rule reads: that rule holds it)
            return None
    return found


# the pair (upper, lower) of a block, whether equal values may pass here, and what else must lie between them
BOUNDS = {"DiscreteIntegrator": ("UpperSaturationLimit", "LowerSaturationLimit", False, "InitialCondition"), "Saturation": ("UpperLimit", "LowerLimit", False, None),
          "DeadZone": ("UpperValue", "LowerValue", False, None), "RateLimiter": ("RisingSlewLimit", "FallingSlewLimit", False, None),
          "Relay": ("OnSwitchValue", "OffSwitchValue", True, None)}


def graph(q):
    """The lines as they were sent, before any rule draws the design anew (a table of sources by port keeps the last of two drivers and forgets the first): every
    block named is there, every port has one driver, signals that are joined share one period, and Inports of one period have samples of one length."""
    design, given = q["design"], q.get("inputs") if isinstance(q.get("inputs"), dict) else {}
    blocks, lines = design["blocks"], design.get("lines")
    if not isinstance(lines, list) or not all(isinstance(b, dict) for b in blocks.values()):
        return
    into = {}
    for i, x in enumerate(lines):
        if not isinstance(x, dict) or not isinstance(x.get("src"), str) or not isinstance(x.get("dst"), str):
            return   # (said by the door)
        for k in ("src", "dst"):
            if x[k] not in blocks:
                raise G.GraphError("BAD_CONNECTION", "design.lines[%d].%s" % (i, k), "unknown block %r" % x[k])
        port = re.sub(r"\.0*$", "", str(x.get("dport", 1)).strip())
        if (x["dst"], port) in into:
            raise G.GraphError("BAD_CONNECTION", "design.lines[%d]" % i, "%s input %s is driven twice" % (x["dst"], port))
        into[x["dst"], port] = x["src"]

    def periods(n, seen):
        """the periods written at the Inports that a joined signal comes from"""
        if n in seen:
            return set()
        seen.add(n)
        if blocks[n].get("type") == "Inport":
            import run_length
            text = str(blocks[n].get("SampleTime", "-1")).strip()
            return {"-1" if run_length.inherits(text) else text}
        if blocks[n].get("type") not in JOINS + ("SignalSpecification", "Goto", "From"):
            return set()
        return set().union(*(periods(s, seen) for (d, _), s in into.items() if d == n)) if any(d == n for d, _ in into) else set()
    for n, b in blocks.items():
        if b.get("type") in JOINS:
            found = periods(n, set()) - {"-1", ""}
            if len({str(_reads(t)) for t in found}) > 1:
                raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "signals of several sample times (%s) are joined here: not answered" % ", ".join(sorted(found)))
    held = {}
    for n, b in sorted(blocks.items()):
        if b.get("type") == "Inport":
            v = given.get(n) or given.get(n + "[1]")
            xs = next((v[k] for k in ("ints", "vals", "hex") if isinstance(v.get(k), list)), None) if isinstance(v, dict) else None
            if xs is not None:
                other, m = held.setdefault(str(_reads(str(b.get("SampleTime", "-1"))) or b.get("SampleTime")), (n, len(xs)))
                if m != len(xs):
                    raise G.GraphError("BAD_INPUT", "inputs.%s" % n, "%s has %d samples and %s, at the same sample time, %d: all inputs of one period must have the same length" % (
                        n, len(xs), other, m))


JOINS = ("Mux", "Concatenate", "BusCreator")


def vector_integrators(q, result):
    """refuses an answered integrator on a vector, Backward Euler or Trapezoidal by the internal rule, on an input type on which the single design is refused: no recording says that a
    vector is more"""
    types, lines = result.get("compiled_types") or {}, q["design"]["lines"]
    for n, b in q["design"]["blocks"].items():
        if b.get("type") != "DiscreteIntegrator" or n + "[2]" not in types or not str(b.get("OutDataTypeStr", "Inherit: Inherit via internal rule")).startswith("Inherit: Inherit via") or \
                str(b.get("IntegratorMethod", "Integration: Forward Euler")).strip() not in ("Integration: Backward Euler", "Integration: Trapezoidal"):
            continue
        s = next((x["src"] for x in lines if x["dst"] == n and str(x.get("dport", 1)) == "1"), None)
        t = G.fc._named_type(str(types.get("%s[1]" % s, types.get(s))))
        if isinstance(t, tuple) and t not in ((1, 8, 4), *G.DTI_NEW_TYPES, *G.DTI_WIDEN_TYPES):   # (double and single have recordings of their own)
            raise G.GraphError("UNSUPPORTED", "design.blocks.%s.OutDataTypeStr" % n, "%s by the internal rule on a vector of %s: no recording of it, and the single design is refused too: "
                               "write the output type, as fixdt(1,32,16)" % (b["IntegratorMethod"], types.get("%s[1]" % s, types.get(s))))


def widths(q, result):
    """a width that an Outport states is the width of what comes out there"""
    out = result.get("outputs") or {}
    for n, b in q["design"]["blocks"].items():
        text = str(b.get("PortDimensions", "-1")).strip() if b.get("type") == "Outport" else "-1"
        if text in ("-1", "", "[-1]"):
            continue
        seen = out if n in out or n + "[1]" in out else result.get("compiled_types") or {}   # (a request may ask for other signals than this one)
        if n not in seen and n + "[1]" not in seen:
            continue
        import fxnum
        size = fxnum.dims(text)   # (as fxrequest.at_the_door reads it)
        stated_ = None if isinstance(size, fxnum.NumError) else [int(size)]
        have = 1 if n in seen else sum(re.fullmatch(re.escape(n) + r"\[[0-9]+\]", k) is not None for k in seen)
        if stated_ is None or len(stated_) != 1 or stated_[0] != have:
            raise G.GraphError("UNSUPPORTED", "design.blocks.%s.PortDimensions" % n, "PortDimensions %s, and the signal has %d element%s: Simulink compares the two, and only an equal "
                               "plain number is answered here: write PortDimensions %d, or leave it out" % (text, have, "" if have == 1 else "s", have))


PLAIN = re.compile(r"[\s\[,;]*[-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?(?:[\s,;]+[-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?)*[\s\],;]*")
WRITTEN = re.compile(r"(?<![0-9.eE])-\s*\(*\s*(?:0+\.?0*|\.0+)(?:[eE][-+]?[0-9]+)?(?![0-9.])")


def signed(text, narrow):
    """the double of a formula of plain numbers, with the sign of a zero; ValueError where this reader does not know"""
    import ast

    def cut(v):   # (what a single leaves of it)
        return math.copysign(0.0, v) if abs(v) < 7.1e-46 else v

    def work(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return float(n.value)
        if isinstance(n, ast.Name) and n.id in ("pi", "true", "false"):
            return {"pi": math.pi, "true": 1.0, "false": 0.0}[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = work(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp) and not (isinstance(n.op, ast.Pow) and isinstance(n.right, ast.BinOp) and isinstance(n.right.op, ast.Pow)):   # (a^b^c: MATLAB begins at the left)
            a, b = work(n.left), work(n.right)
            for kind, rule in ((ast.Add, lambda: a + b), (ast.Sub, lambda: a - b), (ast.Mult, lambda: a * b), (ast.Div, lambda: a / b), (ast.Pow, lambda: math.pow(a, b))):
                if isinstance(n.op, kind):
                    return rule()
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and len(n.args) == 1 and not n.keywords:
            v = work(n.args[0])
            if n.func.id in ("double", "sqrt"):
                return math.sqrt(v) if n.func.id == "sqrt" else v
            if n.func.id == "single":
                return cut(v)
            if re.fullmatch(r"u?int(?:8|16|32|64)|logical", n.func.id):
                return v or 0.0
        raise ValueError(text)
    text = text.strip()
    for a, b in ((".*", "*"), ("./", "/"), (".^", "**"), ("^", "**")):
        text = text.replace(a, b)
    try:
        v = work(ast.parse(text, mode="eval").body)
    except (SyntaxError, ArithmeticError, RecursionError, MemoryError) as e:
        raise ValueError(text) from e
    return cut(v) if narrow else v


def minus_zero(text, narrow):
    """whether a formula in a dialog, a number or a plain list of them, comes out as -0; where this reader does not know its words: whether a -0 is written in it"""
    text = text.strip()
    parts, depth, now = [], 0, ""
    for c in text[1:-1] if text[:1] == "[" and text[-1:] == "]" else text:
        depth += (c in "([") - (c in ")]")
        if text[:1] == "[" and not depth and c in " ,;\t\n":
            parts.append(now)
            now = ""
        else:
            now += c
    try:
        found = [signed(x, narrow) for x in parts + [now] if x.strip()]
    except ValueError:
        return bool(WRITTEN.search(text))
    return any(v == 0 and math.copysign(1.0, v) < 0 for v in found)


def off_the_grid(q, result):
    """Two parameters that a fixed-point type has to hold beside floating data: the Threshold of a Switch whose control is fixed-point and whose data are not, and the limits of a
    Saturation from a floating signal into a fixed-point type. Simulink writes them in that type first: the threshold one step above the largest value becomes the largest value, and a
    limit between two steps is rounded by itself. The rules here do not in every case (tests/off_the_grid): refused where the type does not hold them exactly"""
    types, found = result.get("compiled_types") or {}, []

    def kind(name):
        text = str(types.get(name, types.get("%s[1]" % name)))
        return text if text in ("double", "single") else G.fc._named_type(text)

    def held(text, t):
        rows = values(text) if isinstance(text, (str, int, float)) else None
        lo, hi = (-(1 << t[1] - 1), (1 << t[1] - 1) - 1) if t[0] else (0, (1 << t[1]) - 1)
        steps = None if not rows else [Fraction(float(v)) * Fraction(2) ** t[2] for v in rows]
        return steps is not None and all(v.denominator == 1 and lo <= v <= hi for v in steps)
    for n, b in q["design"]["blocks"].items():
        if not isinstance(b, dict) or b.get("type") not in ("Switch", "Saturation"):
            continue
        ins = {str(x.get("dport", 1)): kind(x["src"]) for x in q["design"]["lines"] if x.get("dst") == n}
        if b["type"] == "Switch":
            t = ins.get("2")
            if isinstance(t, tuple) and str(b.get("Criteria", "u2 >= Threshold")).strip() != "u2 ~= 0" and (kind(n) in ("double", "single") or any(
                    ins.get(k) in ("double", "single") for k in "13")) and not held(b.get("Threshold", "0"), t):
                found.append((n, "Threshold", b.get("Threshold", "0"), t, "its control"))
        elif ins.get("1") in ("double", "single") and isinstance(kind(n), tuple):
            found += [(n, k, b.get(k, d), kind(n), "its output") for k, d in (("UpperLimit", "0.5"), ("LowerLimit", "-0.5")) if not held(b.get(k, d), kind(n))]
    for n, b in q["design"]["blocks"].items():   # an integrator into a type whose slope is no power of two: limit 0.25 at slope 0.1 is 3 steps in Simulink, 2 here; the initial value is right
        if not isinstance(b, dict) or b.get("type") != "DiscreteIntegrator" or str(b.get("LimitOutput", "off")).strip() != "on":
            continue
        text = str(types.get(n, types.get("%s[1]" % n)))
        m = re.fullmatch(r"fixdt\([01],[0-9]+,([^,]+),([^,]+)\)", text)
        if not m and "_S" not in text and "_B" not in text:
            continue
        name = re.fullmatch(r"[su]fix[0-9]+_S([0-9]*)p([0-9]+)", text)   # Simulink's own name for it: sfix8_Sp1 has slope 0.1
        slope, bias = m.groups() if m else ("%s.%s" % (name[1] or "0", name[2]), "0") if name else (None, None)
        for k in ("UpperSaturationLimit", "LowerSaturationLimit"):
            rows = re.split(r"[\s,;]+", str(b.get(k, "inf")).strip().strip("[] "))
            try:   # (by what is written, 1 is ten steps of 0.1; the doubles are not)
                good = all(v.lstrip("+-").lower() == "inf" or slope and (Fraction(v) - Fraction(bias)) / Fraction(slope) % 1 == 0 for v in rows)
            except (ValueError, ZeroDivisionError):
                good = False
            if not good:
                raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, k), "%s %s of an integrator into %s, a type whose slope is no power of two, is no whole number of its steps: "
                                   "on which step it falls in Simulink is not settled: write a limit that the type holds" % (k, str(b[k])[:40], text))
    for n, b in q["design"]["blocks"].items():   # (tests/off_the_grid: edge06_078 and 120, Simulink gives -0 at every step on such a limit, +0 here; edge04_001, single((-0)^1) is -0 there, +0 here)
        texts = [(k, v) for k, v in b.items() if isinstance(v, str) and k not in ("type", "Name")] if isinstance(b, dict) else ()
        limits = ("UpperSaturationLimit", "LowerSaturationLimit") if texts and b["type"] == "DiscretePIDController" and str(b.get("LimitOutput", "off")).strip() == "on" else ()
        texts = [(k, v) for k, v in texts if k in limits or not PLAIN.fullmatch(v) and re.search("[0-9]", v) and "fixdt(" not in v]
        if not texts:
            continue
        kinds = [kind(n)] + [kind(x["src"]) for x in q["design"]["lines"] if x.get("dst") == n]
        if not {"double", "single"} & {t for t in kinds if isinstance(t, str)}:
            continue   # (a fixed-point type has no minus zero)
        for k, v in texts:
            if minus_zero(v, "single" in kinds):
                raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, k), "%s %s of a %s in floating point comes out as a minus zero, whose sign is not carried here as Simulink "
                                   "carries it: write 0" % (k, v[:40], b["type"]))
    for n, k, text, t, whose in found:
        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, k), "%s %s of a %s beside floating-point signals is no value of the type of %s, fixdt(%d,%d,%d): what Simulink makes "
                           "of it there is not settled: write a value that this type holds" % (k, str(text)[:40], q["design"]["blocks"][n]["type"], whose, *t[:3]))


def tables_apart(q, result):
    """Three kinds of Lookup Table where a recording of Simulink differs from the rules here in the last digit, or by a wrap: refused, a little wider than the
    recorded differences are (tests/lut_vector_ties). By the compiled types, so also inside a design"""
    types = result.get("compiled_types") or {}
    design = q.get("design") or {}
    blocks, lines = design.get("blocks") or {}, design.get("lines") or ()

    def read(name):
        text = types.get(name, types.get("%s[1]" % name))
        m = re.fullmatch(r"fixdt\(([01]),([0-9]+),(-?[0-9]+)\)", str(text))
        return tuple(int(x) for x in m.groups()) if m else None

    def written(text):
        try:
            t = G.fc._named_type(str(text).strip())
            return tuple(t) if isinstance(t, (tuple, list)) else None   # (double and single go another road)
        except (G.GraphError, KeyError, TypeError, ValueError, AttributeError):
            return None   # (inherited: the output's)
    for n, b in blocks.items():
        if not isinstance(b, dict) or b.get("type") not in ("Lookup1D", "Lookup2D") or not str(b.get("InterpMethod", "Linear point-slope")).startswith("Linear"):
            continue
        out = read(n)
        if out is None:
            continue
        table, mid = written(b.get("TableDataTypeStr")) or out, written(b.get("IntermediateResultsDataTypeStr")) or out
        on = {k: str(b.get(k, "off")).strip() == "on" for k in ("UseLastTableValue", "SaturateOnIntegerOverflow")}
        text = b.get("Table")
        rows = [values("[%s]" % r) for r in str(text).strip().strip("[]").split(";")] if isinstance(text, str) else [None]
        if None in rows or len({len(r) for r in rows}) != 1:
            rows = None   # (a table that is not a plain list is taken as one that falls and spans its type)
        steps = None if rows is None else [y - x for r in rows + ([list(c) for c in zip(*rows)] if len(rows) > 1 else []) for x, y in zip(r, r[1:])]
        where, say = "design.blocks." + n, None
        flat = b["type"] == "Lookup1D" and not on["SaturateOnIntegerOverflow"]
        word = max(table[1], mid[1], out[1])
        if on["UseLastTableValue"] and (word > 32 or word == 32 and not flat) and any((read(x.get("src")) or (0, 64, 0))[1] > 32 for x in lines if x.get("dst") == n):
            say = "a table, intermediate or output type of 32 bits or more, UseLastTableValue on and an input of more than 32 bits: the last digit is not settled"
        elif not flat and table[1] >= 32 and (steps is None or any(abs(d) * Fraction(2) ** table[2] >= Fraction(31, 32) * 2 ** table[1] for d in steps)):
            say = "a table of 32 bits or more whose neighbouring values lie almost the whole range of its type apart is not settled"
        elif b["type"] == "Lookup1D" and on["SaturateOnIntegerOverflow"] and table[:2] == (1, 32) and mid[1] < 32 and mid[2] >= table[2] and (
                steps is None or any(abs(d) * Fraction(2) ** table[2] >= 2 ** 31 for d in steps)):
            # (recorded: wrong in every rounding, only where the step leaves 32 bits and the intermediate type is narrower with the table's fraction)
            say = "a signed 32-bit table whose neighbouring values lie half the range of its type apart, with a narrower intermediate type of the same fraction, is not settled"
        elif b["type"] == "Lookup2D" and not on["SaturateOnIntegerOverflow"] and str(b.get("RndMeth", "Simplest")).strip() in ("Floor", "Simplest") and any(
                x[0] == 0 and x[1] not in (8, 16, 32) for x in (mid, out)) and table[0] == 0 and (
                steps is None or any(d < 0 for d in steps) and min(map(min, rows)) < Fraction(8) / Fraction(2) ** min(mid[2], out[2])):
            say = "a falling unsigned 2-D table with values near zero, rounded down in an unsigned type of a width other than 8, 16 and 32 bits, is not settled"
        if say:
            raise G.GraphError("UNSUPPORTED", where, say + ". Write another type, or change that setting")


def bounds(q):
    """Values that contradict each other, compared as they are written and before any of them is rounded into a type: Simulink stops at setup (recorded: an initial
    condition of an integrator just above its upper limit, ParameterCrossValidationFailure). What no recording shows to run is refused with them."""
    for n, b in q["design"]["blocks"].items():
        row = BOUNDS.get(b.get("type")) if isinstance(b, dict) else None
        if row is None or b["type"] == "DiscreteIntegrator" and str(b.get("LimitOutput", "off")).strip().lower() != "on":
            continue
        high, low, equal, inside = row
        import library_defaults   # (a limit that is not written stands at the library's value; where that is not known here, nothing is compared)
        table = dict(library_defaults.table().get(b["type"], {}), **G.DEFAULTS.get(b["type"], {}))
        got = {k: _reads(b[k] if k in b else table[k]) if k in b or k in table else None for k in (high, low) + ((inside,) if inside else ())}
        if any(v is None for v in got.values()):
            continue
        m = max(map(len, got.values()))
        if any(len(v) not in (1, m) for v in got.values()):
            continue
        for i in range(m):
            v = {k: x[i if len(x) > 1 else 0] for k, x in got.items()}
            wrong = v[high] < v[low] or v[high] == v[low] and not equal
            if wrong or b["type"] == "RateLimiter" and (v[high] < 0 or v[low] > 0):
                raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, high), "%s %s and %s %s of %s contradict each other, or leave nothing between them: this is not answered "
                                   "here" % (high, b.get(high, table.get(high)), low, b.get(low, table.get(low)), b["type"]))
            if inside and not v[low] <= v[inside] <= v[high]:
                raise G.GraphError("BAD_PARAM", "design.blocks.%s.%s" % (n, inside), "%s %s is outside the limits %s and %s: Simulink stops at setup "
                                   "(ParameterCrossValidationFailure)" % (inside, b.get(inside, table.get(inside)), b.get(low, table.get(low)), b.get(high, table.get(high))))


def pid_in_loop(q):
    """a PID block that its own output comes back to, or None"""
    import pid_dialog
    blocks, lines = q["design"]["blocks"], [x for x in q["design"]["lines"] if isinstance(x, dict)]
    for n, b in sorted(blocks.items()):
        if isinstance(b, dict) and b.get("type") in pid_dialog.TYPES:
            seen, todo = set(), [n]
            while todo:
                at = todo.pop()
                for x in lines:
                    if x.get("src") == at and x.get("dst") not in seen:
                        seen.add(x.get("dst"))
                        todo.append(x.get("dst"))
            if n in seen:
                return n
    return None


def words(q):
    """Every input of the request, whatever block it feeds, holds only words of its type: the first reading looks at them last, and a design that it has refused before
    comes to the later rules with inputs that nobody has read (a reset of type uint8 took the word 256 for a reset)."""
    given = q.get("inputs") if isinstance(q, dict) else None
    if given is None:
        return
    if not isinstance(given, dict):
        raise G.GraphError("BAD_INPUT", "inputs", "a table of names and samples is wanted")
    design = q.get("design") if isinstance(q.get("design"), dict) else {}
    blocks = design.get("blocks") if isinstance(design.get("blocks"), dict) else {}
    lengths = {}
    for name in sorted(given, key=lambda x: (len(str(x)), str(x))):
        v, where = given[name], "inputs.%s" % name
        if not isinstance(v, dict):
            raise G.GraphError("BAD_INPUT", where, "an input is a table with its type and its samples")
        t = v.get("type")
        if t is None or isinstance(t, dict):
            row = t if isinstance(t, dict) else v
            if not all(type(row.get(k)) is int for k in ("s", "wl", "fl")):
                raise G.GraphError("BAD_INPUT", where, "the type is missing: s, wl and fl, whole numbers, or \"type\"")
            t = (row["s"], row["wl"], row["fl"])
            if t[0] not in (0, 1) or not 1 + t[0] <= t[1] <= G.MAX_WL:
                raise G.GraphError("BAD_TYPE", where, "s is 0 or 1, and a word has 1 to %d bits, a signed one 2 at least" % G.MAX_WL)
        else:
            try:
                t = G.fc._named_type(t) if isinstance(t, str) else None
            except (ValueError, KeyError):
                t = None
            if t is None:
                raise G.GraphError("BAD_TYPE", where + ".type", "%r is no type of an input" % (v["type"],))
        if t in ("double", "single"):
            key = "hex" if v.get("hex") is not None else "vals"
            xs, digits = v.get(key), 16 if t == "double" else 8
            plain = key == "vals" and isinstance(xs, list) and set(map(type, xs)) <= {int, float, type(None)}
            good = plain or isinstance(xs, list) and all(
                isinstance(x, str) and re.fullmatch("[0-9a-fA-F]{%d}" % digits, x) if key == "hex" else x is None or type(x) in (int, float) or
                isinstance(x, str) and x.strip().lower().lstrip("+-") in ("nan", "inf", "infinity") for x in xs)
            if not good:
                raise G.GraphError("BAD_INPUT", "%s.%s" % (where, key), "samples of type %s: numbers in vals, or words of %d hex digits in hex" % (t, digits))
        else:
            xs = v.get("ints")
            low, high = (0, 1) if t == "boolean" else (-(1 << t[1] - 1), (1 << t[1] - 1) - 1) if t[0] else (0, (1 << t[1]) - 1)
            if not isinstance(xs, list) or xs and (set(map(type, xs)) != {int} or min(xs) < low or max(xs) > high):
                raise G.GraphError("BAD_INPUT", where + ".ints", "stored integer out of range or not an integer: %s holds %d to %d" % (
                    "boolean" if t == "boolean" else G._tstr(t), low, high))
        if not xs:
            raise G.GraphError("BAD_INPUT", where, "an input needs one sample at least")
        port = re.sub(r"\[[0-9, ]+\]$", "", str(name))
        first = lengths.setdefault(port, (name, len(xs), t))
        if first[1:] != (len(xs), t):   # (the elements of one signal; what several Inports hold is looked at with their sample times)
            raise G.GraphError("BAD_INPUT", where, "%s and %s are elements of one input: the same type and the same number of samples" % (first[0], name))
        if blocks and (blocks.get(port) or blocks.get(name) or {}).get("type") != "Inport":
            raise G.GraphError("BAD_INPUT", where, "there is no Inport %s in the design" % port)


def wires(q):
    """asked before any rule behind the first reading: the ports are there, and what comes in has the type that its Inport states"""
    import parameter_door
    design = q.get("design") if isinstance(q, dict) else None
    if not isinstance(design, dict) or not isinstance(design.get("blocks"), dict):
        return
    words(q)
    if all(isinstance(b, dict) for b in design["blocks"].values()):
        graph(q)
    parameter_door.check_sources(design, every=True)
    bounds(q)
    given = q.get("inputs") if isinstance(q.get("inputs"), dict) else {}
    for n, b in design["blocks"].items():
        text = b.get("OutDataTypeStr") if isinstance(b, dict) and b.get("type") == "Inport" else None
        want = G.fc._named_type(text) if isinstance(text, str) else None
        if want is None:
            continue
        for k, v in given.items():
            if (k == n or re.fullmatch(re.escape(n) + r"\[[0-9, ]+\]", k)) and isinstance(v, dict):
                have = v.get("type", v)
                have = tuple(int(have[x]) for x in ("s", "wl", "fl")) if isinstance(have, dict) and {"s", "wl", "fl"} <= have.keys() else G.fc._named_type(have) if isinstance(have, str) else None
                if have is not None and have != want:
                    raise G.GraphError("TYPE_MISMATCH", "design.blocks.%s.OutDataTypeStr" % n, "Inport declares %s but inputs.%s supplies %s" % (
                        text, k, have if isinstance(have, str) else G._tstr(have)))


def long_into_single(q):
    """the reason a Data Type Conversion of a long word into single is refused (engine/fxreal.py asks the same of every rule), or None"""
    import fxfloatsim
    blocks, inputs = q["design"]["blocks"], q.get("inputs")
    lines = q["design"].get("lines")
    for line in lines if isinstance(blocks, dict) and isinstance(lines, list) else ():
        if not isinstance(line, dict) or not isinstance(line.get("dst"), str) or not isinstance(line.get("src"), str):
            continue
        b, x = blocks.get(line.get("dst")), (inputs.get(line["src"]) or inputs.get(line["src"] + "[1]")) if isinstance(inputs, dict) else None
        if isinstance(b, dict) and b.get("type") == "DataTypeConversion" and b.get("OutDataTypeStr") == "single" and isinstance(x, dict) and all(type(x.get(k)) is int for k in ("s", "wl", "fl")):
            if x["wl"] - x["s"] > 53:
                width = max(1, sum(k.startswith(line["src"] + "[") for k in inputs))
                if x["wl"] == 64 and x["fl"] in (0, 4) and width <= 3 and b.get("ConvertRealWorld", "Real World Value (RWV)") == "Real World Value (RWV)":
                    import run_length
                    step = run_length.base(q)
                    if step in (None, 1):
                        return None   # (the conversion itself is answered: something else stands in the way)
                    return G.GraphError("UNSUPPORTED", "design.blocks.%s.SampleTime" % line["src"], "a 64-bit word into single is answered at the sample time 1 only, as it was compared with Simulink; the "
                                        "conversion has no state, so its words do not hang on the period: ask with SampleTime 1")
                return G.GraphError("UNSUPPORTED", "design.blocks." + line["dst"], fxfloatsim.LONG_TO_SINGLE % ("fixdt(%d,%d,%d)" % (x["s"], x["wl"], x["fl"])))
    return None


def table_of_two_types(q, original):
    """The refusal of a 2-D table whose intermediate or fraction type is left out and whose two inputs have different types, with the way out; else None.
    The rules behind such a type are recorded for equal types; at the library's InputSameDT, on, Simulink itself stops at two types."""
    m = re.fullmatch(r"design\.blocks\.(.+)\.FractionDataTypeStr", str(original.where))
    blocks = q["design"]["blocks"]
    b = blocks.get(m[1]) if m else None
    if not isinstance(b, dict) or b.get("type") != "Lookup2D" or not str(b.get("FractionDataTypeStr", "Inherit")).startswith("Inherit"):
        return None
    given = q.get("inputs") if isinstance(q.get("inputs"), dict) else {}
    types = []
    for port in (1, 2):
        x = next((l.get("src") for l in q["design"]["lines"] if l.get("dst") == m[1] and l.get("dport", 1) == port), None)
        d = blocks.get(x) or {}
        v = given.get(x) if d.get("type") == "Inport" else None
        t = d.get("OutDataTypeStr") if v is None else v.get("type") or "fixdt(%s,%s,%s)" % (v.get("s"), v.get("wl"), v.get("fl")) if isinstance(v, dict) else None
        types.append(str(t))
    if types[0] == types[1] or "None" in types or any(t.startswith("Inherit") for t in types):
        return None
    return G.GraphError("UNSUPPORTED", "design.blocks.%s" % m[1], "the two inputs of this 2-D table have different types, %s and %s, and its types inside are left to Simulink's own rule, which was "
                        "compared for inputs of one type: put a Data Type Conversion to one type of 16 bits, say fixdt(1,16,8), in front of both%s" % (
                            types[0], types[1], "" if str(b.get("InputSameDT", "on")).strip().lower() == "off" else
                            " (InputSameDT stands at on, the library's value: with it Simulink itself stops at two types)"))


CONTROL_TYPES = ("boolean", "int8", "fixdt(1,8,0)")
# block and port -> further types that were recorded there and ran right (NATIVE_REQ_WIN_FB3_03C d151 double, d153 single, d162 and d168 uint8; FB3_02B d110, d111, d116,
# d129 int16 and int32)
# and NATIVE_REQ_WIN_N3_CTLTYPES, 94 designs: every whole-number type of 8, 16 and 32 bits at these ports
WHOLE = tuple(t % w if "%" in t else t for w in (8, 16, 32) for t in ("int%d", "uint%d", "fixdt(1,%d,0)", "fixdt(0,%d,0)"))
MORE_CONTROL_TYPES = {("Delay", "reset"): ("double", "single") + WHOLE, ("Delay", "enable"): WHOLE, ("DiscreteIntegrator", "reset"): WHOLE,
                      ("DiscreteFir", "enable"): WHOLE,
                      **{(t, "reset"): WHOLE for t in ("Discrete PID Controller", "DiscretePIDController", "DiscretePID", "DiscreteFilter", "DiscreteTransferFcn", "DiscreteFir")}}


def control_types(q, result):
    """No answer over a reset or enable signal of a type that was not recorded there. Boolean and int8 were (N2_CTRL, N2_INTEGR: 114 designs of Delay and Discrete-Time
    Integrator). At a type with fraction bits Simulink stops (InvalidResetInputDataType, FB3_03: 18 designs)."""
    blocks, types = q["design"]["blocks"], result.get("compiled_types") or {}
    for x in q["design"]["lines"]:
        b = blocks.get(x.get("dst")) if isinstance(x, dict) else None
        if not isinstance(b, dict):
            continue
        port = x.get("dport", 1)
        enable = str(b.get("ShowEnablePort", "off")).strip().lower() == "on"
        reset = str(b.get("ExternalReset", "none")).strip().lower() not in ("none", "")
        name = "enable" if enable and port == 2 else "reset" if reset and port == (3 if enable else 2) else None
        if name is None:
            continue
        t = str(types.get(x["src"], types.get("%s[1]" % x["src"], "")))
        m = re.fullmatch(r"fixdt\(\d+,\d+,(-?\d+)\)", t.replace(" ", ""))
        if t and t.replace(" ", "") not in CONTROL_TYPES + MORE_CONTROL_TYPES.get((b.get("type"), name), ()):
            raise G.GraphError("UNSUPPORTED", "design.blocks.%s" % x["dst"], "the %s signal of %s, port %s, is %s: only %s were compared with Simulink there%s. Put a CompareToZero with relop ~= "
                               "in front, or give the signal as boolean" % (name, x["dst"], port, t, "boolean, the whole-number types of 8, 16 and 32 bits" + (", double and single" if (b.get("type"), name) == ("Delay", "reset") else "") if (b.get("type"), name) in
                                   MORE_CONTROL_TYPES else "boolean and int8", " (at a type with fraction bits Simulink itself stops)" if m and int(m[1]) else ""))


def mixed_loop(q, result):
    """No answer to a loop between single and double inputs whose types the recorded rule of loops does not give (h032: a loop typed single where Simulink makes it double)"""
    given = q.get("inputs") if isinstance(q.get("inputs"), dict) else {}
    if not {"single", "double"} <= {v.get("type") for v in given.values() if isinstance(v, dict) and isinstance(v.get("type"), str)}:
        return
    import fxlooptypes as T
    try:
        circle = T.Net.__new__(T.Net)
        circle.b, circle.use = q["design"]["blocks"], {n: [] for n in q["design"]["blocks"]}
        for x in q["design"]["lines"]:
            circle.use[x["src"]].append((x["dst"], x.get("dport", 1), 1))
        loop = circle._loops()
    except (KeyError, TypeError, AttributeError):
        return
    if not loop:
        return
    joined, todo = set(loop), list(loop)   # (all that hangs together with the loop, up or down the lines)
    while todo:
        n = todo.pop()
        for x in q["design"]["lines"]:
            for a, b in ((x["src"], x["dst"]), (x["dst"], x["src"])):
                if a == n and b not in joined:
                    joined.add(b)
                    todo.append(b)
    if not {"single", "double"} <= {v.get("type") for k, v in given.items() if re.sub(r"\[[0-9, ]+\]$", "", k) in joined and isinstance(v, dict) and isinstance(v.get("type"), str)}:
        return
    try:
        _, types = T.resolve(q)
        got = result.get("compiled_types") or {}
        if all(str(got.get(n, T.text(t))).replace(" ", "") == T.text(t).replace(" ", "") for n, t in types.items()):
            return
    except (T.Outside, T.Contradiction, G.GraphError):
        pass
    raise G.GraphError("UNSUPPORTED", "design.blocks.%s" % sorted(loop)[0], "single and double inputs meet around this loop, and which of the two Simulink gives the loop was not recorded for it: "
                       "convert the inputs to one type first, or write OutDataTypeStr at a Sum of the loop")


FROM_BEHIND = "write single or double here: this block takes its type from what it feeds"


def from_behind(q, result):
    """Refuses an answer in which a block without a type of its own, one that inherits by back propagation (a Data Type Conversion with nothing written, a Constant), came out
    double while single stands somewhere in the design. Simulink takes the type that the blocks behind it ask for, through a Unit Delay and a Gain too, and that is single
    where their other inputs or their own written type are single; this engine says double without asking. On the Mac's Simulink, 28 December 2026: 64 of 197 designs"""
    design = q.get("design") if isinstance(q, dict) else None
    blocks, types = (design or {}).get("blocks"), result.get("compiled_types") or {}
    if not isinstance(blocks, dict) or result.get("status", "ok") != "ok":
        return
    back = "Inherit: Inherit via back propagation"
    at = [n for n, b in sorted(blocks.items()) if isinstance(b, dict) and str(b.get("OutDataTypeStr", back if "".join(str(b.get("type")).split()) == "DataTypeConversion" else "")).strip() == back
          and "double" in (types.get(n), types.get("%s[1]" % n))]
    if not at:
        return
    given = q.get("inputs") if isinstance(q.get("inputs"), dict) else {}
    if any(isinstance(v, dict) and v.get("type") == "single" for v in given.values()) or "single" in types.values() or any(
            re.search(r"\bsingle\b", str(v)) for b in blocks.values() if isinstance(b, dict) for k, v in b.items() if k not in ("Tag", "Description")):
        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.OutDataTypeStr" % at[0], "%s, and with single in the design that may be either; Simulink's choice is not worked out" % FROM_BEHIND)


_MINMAX = []
NOT_ALIKE = "write a Data Type Conversion before each input so that all have one type"   # (the end of the refusal below)


def three_of_unlike(q, result):
    """Refuses a MinMax of three inputs or more whose fractions are not all alike, but for the types, rounding and hardware of recorded designs (minmax_recorded.json). Simulink takes
    the inputs in turn, each step in a type of its own that is not worked out here for all of them: min of 400 and 5 at fixdt(1,12,6) and fixdt(1,8,6) and 2 at fixdt(1,32,16) gave 0
    and here 2; min of 600000, 700000, 506528.4375 and 1000000 gave 506528 and here 506529, in every order of the ports (the original on a Mac, 28 December 2026)."""
    design = q.get("design") if isinstance(q, dict) else None
    if not isinstance(design, dict) or not isinstance(design.get("blocks"), dict) or result.get("status", "ok") != "ok" or not any(
            isinstance(b, dict) and b.get("type") in ("MinMax", "Min Max") for b in design["blocks"].values()):
        return
    import fxrequest
    design, types = fxrequest.without_tags(q)[0]["design"], result.get("compiled_types") or {}

    def named(n):
        t = types.get(n) or types.get("%s[1]" % n) or ""
        return (0, 1, 0) if t == "boolean" else G.fc._named_type(t)
    for n, b in sorted(design["blocks"].items()):
        if b.get("type") not in ("MinMax", "Min Max"):
            continue
        into = [named(s) for _, s in sorted((int(str(x.get("dport", 1))), x["src"]) for x in design["lines"] if x["dst"] == n)]
        if len(into) < 3 or any(t in ("double", "single") for t in into) or len({t[2] if isinstance(t, tuple) and len(t) == 3 else None for t in into}) == 1:
            continue
        kinds = into + [named(n)]
        if all(isinstance(t, tuple) and len(t) == 3 for t in kinds):
            if not _MINMAX:
                import json
                import os
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "minmax_recorded.json"), encoding="utf-8") as f:
                    _MINMAX.append(frozenset(json.load(f)["settings"]))
            if " ".join("%d,%d,%d" % t for t in kinds) + " " + str(b.get("RndMeth", "Floor")).strip() + (" asic" if G.fc._asic(q.get("hw")) else "") in _MINMAX[0]:
                continue
        raise G.GraphError("UNSUPPORTED", "design.blocks." + n, "a MinMax of %d inputs with unlike fractions: Simulink compares them in turn and rounds on the way, by a rule that is not "
                           "followed here: write a Data Type Conversion before each input so that all have one type" % len(into))
