import json
import re
from fractions import Fraction

import fxgraph_lib as G

INTERNAL = "\x1d"
PL_DEFAULTS = {"BreakpointsSpecification": "Explicit values", "BreakpointsData": "[10:10:110]",
               "BreakpointsFirstPoint": "10", "BreakpointsSpacing": "10", "BreakpointsNumPoints": "11",
               "BreakpointDataTypeStr": "Inherit: Same as input", "IndexDataTypeStr": "uint32",
               "FractionDataTypeStr": None, "ExtrapMethod": "Linear", "UseLastBreakpoint": "off", "RndMeth": "Floor"}
IP_DEFAULTS = {"NumberOfTableDimensions": "2", "Table": None, "InterpMethod": "Linear point-slope",
               "ExtrapMethod": "Linear", "TableDataTypeStr": None, "OutDataTypeStr": None,
               "IntermediateResultsDataTypeStr": "Inherit: Inherit via internal rule", "RndMeth": "Floor",
               "InternalRulePriority": "Speed", "SaturateOnIntegerOverflow": "off"}
INDEX_TYPES = {"uint8": (0, 8, 0), "uint32": (0, 32, 0)}
ROUNDINGS = ("Floor", "Nearest", "Zero")

MAPB_BP = "fixdt(1,8,4)"
MAPB_INPUTS = ((1, 12, 6), (1, 16, 12))
MAPB_FT = ((0, 16, 4), (0, 8, 2), (0, 8, 4), (0, 16, 15))
MAPB_RND = ("Nearest", "Floor", "Round")


def has(spec):
    return isinstance(spec, dict) and isinstance(spec.get("blocks"), dict) and any(
        isinstance(b, dict) and b.get("type") in ("PreLookup", "Interpolation_n-D") for b in spec["blocks"].values())


def _refuse(where, msg, code="UNSUPPORTED"):
    raise G.GraphError(code, where, msg)


def _params(n, b, defaults):
    p = dict(defaults)
    for k, v in b.items():
        if k in ("type", "InputPortMap"):
            continue
        if k not in p:
            _refuse("design.blocks.%s.%s" % (n, k), "unknown parameter %s for %s (accepted: %s)"
                    % (k, b["type"], ", ".join(sorted(defaults))), "BAD_PARAM")
        p[k] = str(v).strip()
    return p


def _nums(text, where):
    v = str(text).strip()
    if not (v.startswith("[") and v.endswith("]")):
        _refuse(where, "a row of numeric literals, e.g. '[0 1 2 4]'", "BAD_PARAM")
    out = []
    for e in v[1:-1].replace(",", " ").replace(";", " ").split():
        try:
            out.append(Fraction(e))
        except (ValueError, ZeroDivisionError):
            _refuse(where, "%r is not a numeric literal (expressions are not evaluated)" % e)
    return out


def _rows(text, where):
    v = str(text).strip()
    if v.startswith("reshape"):
        import fxcore
        try:
            words, shape = fxcore.lutnd_reshape(v)
        except ValueError as e:
            _refuse(where, str(e), "UNSUPPORTED" if "written as" in str(e) else "BAD_PARAM")
        if len(shape) != 2:
            _refuse(where, "a two-dimensional interpolation table is required", "BAD_PARAM")
        n1, n2 = shape
        if not n1 or not n2:
            _refuse(where, "an empty interpolation table is unsupported")
        vals = [Fraction(word) for word in words]
        return [[vals[i + n1 * j] for j in range(n2)] for i in range(n1)]
    if not (v.startswith("[") and v.endswith("]")):
        _refuse(where, "a matrix of numeric literals, e.g. '[0 1; 2 3]'", "BAD_PARAM")
    return [_nums("[%s]" % r, where) for r in v[1:-1].split(";") if r.strip()]


def _round(v, mode):
    if mode == "Floor":
        return v.numerator // v.denominator
    if mode == "Zero":
        return int(v)
    if mode == "Round" and v < 0:
        return -_round(-v, "Nearest")
    if mode == "Ceiling":
        return -((-v).numerator // (-v).denominator)
    return (v + Fraction(1, 2)).numerator // (v + Fraction(1, 2)).denominator


def _breakpoints(n, p):
    where = "design.blocks.%s" % n
    if p["BreakpointsSpecification"] == "Explicit values":
        bp = _nums(p["BreakpointsData"], where + ".BreakpointsData")
    elif p["BreakpointsSpecification"] == "Even spacing":
        try:
            f0, sp, k = Fraction(p["BreakpointsFirstPoint"]), Fraction(p["BreakpointsSpacing"]), int(p["BreakpointsNumPoints"])
        except (ValueError, ZeroDivisionError):
            _refuse(where, "Even spacing: numeric first point, spacing and number of points", "BAD_PARAM")
        bp = [f0 + i * sp for i in range(k)]
    else:
        _refuse(where + ".BreakpointsSpecification", "Explicit values or Even spacing (supported)")
    if len(bp) < 2 or any(b2 <= b1 for b1, b2 in zip(bp, bp[1:])):
        _refuse(where, "breakpoints must be at least two strictly increasing values", "BAD_PARAM")
    return bp


def rewrite(spec, info):
    blocks = dict(spec["blocks"])
    lines = [dict(ln) for ln in spec.get("lines", [])]
    checks = info.setdefault("prelookup_checks", [])
    into = {(ln["dst"], int(ln.get("dport", 1))): ln for ln in lines}
    pls = {}
    for n, b in list(blocks.items()):
        if b.get("type") != "PreLookup":
            continue
        where = "design.blocks." + n
        p = _params(n, b, PL_DEFAULTS)
        bp = _breakpoints(n, p)
        if p["ExtrapMethod"] != "Clip":
            _refuse(where + ".ExtrapMethod", "Prelookup with ExtrapMethod %r%s: Simulink refuses linear extrapolation "
                    "of fixed-point data (Simulink:blocks:PreLookupExtrapMethodError); write 'Clip'"
                    % (p["ExtrapMethod"], " (the library default, left out)" if "ExtrapMethod" not in b else ""),
                    "TYPE_MISMATCH")
        if p["UseLastBreakpoint"] != "off":
            _refuse(where + ".UseLastBreakpoint", "UseLastBreakpoint on was not supported yet")
        mapb = p["BreakpointDataTypeStr"] == MAPB_BP
        if p["RndMeth"] not in (MAPB_RND if mapb else ROUNDINGS):
            _refuse(where + ".RndMeth", "RndMeth %r: supported modes for these breakpoints are %s" % (
                p["RndMeth"], ", ".join(MAPB_RND if mapb else ROUNDINGS)))
        if p["IndexDataTypeStr"] not in INDEX_TYPES:
            _refuse(where + ".IndexDataTypeStr", "index type %r: uint8 or uint32 supported" % p["IndexDataTypeStr"])
        if not p["FractionDataTypeStr"]:
            _refuse(where + ".FractionDataTypeStr", "give the fraction type explicitly, e.g. fixdt(0,16,15) (its "
                    "library default was not supported yet)")
        ft = G._fixdt(p["FractionDataTypeStr"], where + ".FractionDataTypeStr")
        if not isinstance(ft, tuple):
            _refuse(where + ".FractionDataTypeStr", "a fixdt fraction type")
        if ft[2] > ft[1] - (2 if ft[0] else 1):
            _refuse(where + ".FractionDataTypeStr", "fraction type %s cannot hold 1.0 (the fraction on the last "
                    "breakpoint): Simulink:blocks:PreLookupFractionOverflow -- use fraction length <= word length - %d"
                    % (p["FractionDataTypeStr"], 2 if ft[0] else 1), "TYPE_MISMATCH")
        if p["BreakpointDataTypeStr"] != "Inherit: Same as input" and not mapb:
            _refuse(where + ".BreakpointDataTypeStr", "Use the input type or %s for breakpoints." % MAPB_BP)
        if mapb:
            if tuple(ft) not in MAPB_FT or p["IndexDataTypeStr"] != "uint32":
                _refuse(where, "Prelookup with breakpoints %s, fraction %s and index %s: use a uint32 index "
                        "and one of these fraction types: %s" % (MAPB_BP, p["FractionDataTypeStr"],
                        p["IndexDataTypeStr"], ", ".join(G._tstr(t) for t in MAPB_FT)))
            if any((x * 16).denominator != 1 or not -128 <= x * 16 <= 127 for x in bp):
                _refuse(where + ".BreakpointsData", "breakpoints not exact in %s (not supported yet)" % MAPB_BP)
        src = into.get((n, 1))
        if src is None:
            _refuse(where, "input port 1 is not connected", "BAD_CONNECTION")
        par = {"bp": [str(x) for x in bp], "rnd": p["RndMeth"], "it": INDEX_TYPES[p["IndexDataTypeStr"]], "ft": list(ft)}
        if mapb:
            par["mapb"] = True


        X = INTERNAL + n + "/"
        blocks[n] = {"type": "PLCore", "Params": json.dumps(dict(par, part="index"), sort_keys=True)}
        blocks[X + "fraction"] = {"type": "PLCore", "Params": json.dumps(dict(par, part="fraction"), sort_keys=True)}
        lines.append({"src": src["src"], "sport": int(src.get("sport", 1)), "dst": X + "fraction", "dport": 1})
        checks.append(("prelookup", n, (src["src"], int(src.get("sport", 1))), [str(x) for x in bp], mapb,
                       p["BreakpointsSpecification"]))
        pls[n] = (n, X + "fraction", len(bp), par)
    for ln in lines:
        if ln["src"] in pls:
            k = int(ln.get("sport", 1))
            if k not in (1, 2):
                _refuse("design.lines", "Prelookup %s has output ports 1 (index) and 2 (fraction)" % ln["src"],
                        "BAD_CONNECTION")
            if k == 2:
                ln["src"] = pls[ln["src"]][1]
            ln.pop("sport", None)
    for n, b in list(blocks.items()):
        if b.get("type") != "Interpolation_n-D":
            continue
        where = "design.blocks." + n
        p = _params(n, b, IP_DEFAULTS)
        dims = p["NumberOfTableDimensions"]
        if dims not in ("1", "2"):
            _refuse(where + ".NumberOfTableDimensions", "Interpolation Using Prelookup with %s table dimensions: one or "
                    "two are answered" % dims)
        if p["ExtrapMethod"] != "Clip":
            _refuse(where + ".ExtrapMethod", "Interpolation Using Prelookup with ExtrapMethod %r%s: Simulink refuses "
                    "linear extrapolation of fixed-point data (Simulink:blocks:CannotExtrapData); write 'Clip'"
                    % (p["ExtrapMethod"], " (the library default, left out)" if "ExtrapMethod" not in b else ""),
                    "TYPE_MISMATCH")
        if p["InterpMethod"] not in ("Linear point-slope", "Flat", "Nearest"):
            _refuse(where + ".InterpMethod", "Linear point-slope, Flat or Nearest")
        if p["RndMeth"] not in ("Floor", "Nearest", "Round", "Zero", "Ceiling"):
            _refuse(where + ".RndMeth", "RndMeth %r: use Floor or Nearest. Round requires the supported "
                    "fixed-point table configuration. Zero and Ceiling require an unsigned table." % p["RndMeth"])
        if p["IntermediateResultsDataTypeStr"] == "Inherit: Same as output" and\
                str(p["TableDataTypeStr"]).replace(" ", "").startswith("fixdt(0,"):
            pass
        elif p["IntermediateResultsDataTypeStr"] not in ("Inherit: Inherit via internal rule", "fixdt(1,32,20)"):
            _refuse(where + ".IntermediateResultsDataTypeStr", "the internal rule or fixdt(1,32,20) (supported)")
        if p["InternalRulePriority"] != "Speed" or p["SaturateOnIntegerOverflow"] != "off":
            _refuse(where, "InternalRulePriority Speed and SaturateOnIntegerOverflow off supported")
        if not p["TableDataTypeStr"] or not p["OutDataTypeStr"] or p["TableDataTypeStr"] != p["OutDataTypeStr"]:
            _refuse(where + ".OutDataTypeStr", "give the table and output types explicitly and equal (supported)")
        tt = G._fixdt(p["TableDataTypeStr"], where + ".TableDataTypeStr")
        umode = None
        if isinstance(tt, tuple) and tt[0] == 0:




            if tt not in ((0, 8, 4), (0, 16, 8)) or dims != "1" or p["InterpMethod"] != "Linear point-slope":
                _refuse(where + ".TableDataTypeStr", "an unsigned table %s (%s, %s-D): supported with fixdt(0,8,4) / "
                        "fixdt(0,16,8), 1-D, Linear point-slope; this configuration is not supported yet (not verified against MATLAB)"
                        % (p["TableDataTypeStr"], p["InterpMethod"], dims))
            same_ = p["IntermediateResultsDataTypeStr"] == "Inherit: Same as output"
            if not same_ and p["IntermediateResultsDataTypeStr"] != "Inherit: Inherit via internal rule":
                _refuse(where + ".IntermediateResultsDataTypeStr", "an unsigned table with intermediate type %s: the "
                        "internal rule or 'Inherit: Same as output' supported"
                        % p["IntermediateResultsDataTypeStr"])
            umode = "mag" if (same_ or tt[1] == 16) else "once"
        elif p["RndMeth"] in ("Zero", "Ceiling") or p["IntermediateResultsDataTypeStr"] == "Inherit: Same as output":
            _refuse(where, 'RndMeth %s / intermediate %s with a signed table: supported with unsigned tables only'
                    "" % (p["RndMeth"], p["IntermediateResultsDataTypeStr"]))
        if dims == "2":




            if p["InterpMethod"] == "Linear point-slope":
                if p["IntermediateResultsDataTypeStr"] == "fixdt(1,32,20)":
                    stage = 20
                elif p["TableDataTypeStr"] == "fixdt(1,16,10)":
                    stage = 10
                else:
                    stage = "undetermined"
            else:
                stage = None
        table = _nums(p["Table"] or "", where + ".Table") if dims == "1" else\
            [v for row in _rows(p["Table"] or "", where + ".Table") for v in row]
        lo, hi = (-(1 << (tt[1] - 1)), (1 << (tt[1] - 1)) - 1) if tt[0] else (0, (1 << tt[1]) - 1)
        tq = []
        ncol_ = len(_rows(p["Table"] or "", where + ".Table")[0]) if dims != "1" else 0
        for j_, v in enumerate(table):


            q = min(max(_round(v * (Fraction(2) ** tt[2]), "Nearest"), lo), hi)

            loc_ = G._elem_where(where + ".Table", j_, len(table)) if dims == "1" else\
                "%s.Table[%d,%d]" % (where, j_ // ncol_ + 1, j_ % ncol_ + 1)
            info.setdefault("prelookup_overflow", []).append((v, tuple(tt), where + ".Table", "table value",
                                                              loc_, Fraction(q) / Fraction(2) ** tt[2]))
            tq.append(q)
        owners = []
        for d_ in range(int(dims)):
            a, f = into.get((n, 2 * d_ + 1)), into.get((n, 2 * d_ + 2))
            if a is None or f is None:
                _refuse(where, "inputs %d (index) and %d (fraction) must be connected" % (2 * d_ + 1, 2 * d_ + 2),
                        "BAD_CONNECTION")
            ow = [o for o, v in pls.items() if v[0] == a["src"] and v[1] == f["src"]]
            if not ow:
                _refuse(where, "inputs %d and %d must be the index and fraction outputs of one Prelookup (supported)"
                        % (2 * d_ + 1, 2 * d_ + 2))
            owners.append(ow[0])
        sizes = [pls[o][2] for o in owners]
        if dims == "2":
            rows = _rows(p["Table"] or "", where + ".Table")
            if len(rows) != sizes[0] or any(len(r_) != sizes[1] for r_ in rows):
                _refuse(where + ".Table", "a %d x %d table is needed for %d and %d breakpoints"
                        % (sizes[0], sizes[1], sizes[0], sizes[1]), "BAD_PARAM")
        elif len(tq) != sizes[0]:
            _refuse(where + ".Table", "table of %d values for %d breakpoints" % (len(tq), sizes[0]), "BAD_PARAM")
        if len({json.dumps(pls[o][3]["ft"]) for o in owners}) != 1:
            _refuse(where, "Prelookups with different fraction types (not supported yet)")
        pp = pls[owners[0]][3]
        if stage == "undetermined" if dims == "2" else False:
            if all(pls[o][3].get("mapb") for o in owners):
                stage = tt[2]
            else:
                _refuse(where + ".IntermediateResultsDataTypeStr", "2-D linear interpolation of a %s table with "
                        "the internal-rule intermediate type: not supported yet -- give "
                        "IntermediateResultsDataTypeStr fixdt(1,32,20)" % p["TableDataTypeStr"])
        if any(pls[o][3].get("mapb") for o in owners) or (p["RndMeth"] == "Round" and umode is None):

            if tuple(tt) != (1, 16, 8) or not all(pls[o][3].get("mapb") for o in owners) or\
                    p["IntermediateResultsDataTypeStr"] != "Inherit: Inherit via internal rule":
                _refuse(where, "For breakpoints %s or Round interpolation, use explicit %s breakpoints on "
                        "every input, a sfix16_En8 table and output, and the internal-rule intermediate type."
                        % (MAPB_BP, MAPB_BP))
        if dims == "2" and p["InterpMethod"] == "Flat" and any(pls[o][3]["rnd"] == "Nearest" for o in owners) and\
                not all(pls[o][3].get("mapb") for o in owners):


            _refuse(where, "2-D Flat interpolation fed by a Prelookup with RndMeth Nearest: not supported yet (1-D is); "
                    "use Floor on the Prelookup or this configuration is not supported yet (not verified against MATLAB)")
        blocks[n] = {"type": "PLInterp", "Params": json.dumps(
            {"tq": tq, "tt": list(tt), "method": p["InterpMethod"], "rnd": p["RndMeth"], "ft": pp["ft"],
             "it": pp["it"], "dims": int(dims), "cols": sizes[-1], "stage": stage if dims == "2" else None,
             "umode": umode},
            sort_keys=True)}
    for ln in lines:
        if ln.get("sport") == 1:
            ln.pop("sport")
    import parameter_bounds
    pk = dict(spec.get(parameter_bounds.PORT_KEY) or {})
    for n_, v_ in pls.items():
        pk["%s|2" % n_] = [v_[1], 1]
    out = dict(spec, blocks=blocks, lines=lines)
    if pk:
        out[parameter_bounds.PORT_KEY] = pk
    return out


def _bp_range(c, bt, mode):
    where = "design.blocks." + c[1]
    lo, hi = (-(1 << (bt[1] - 1)), (1 << (bt[1] - 1)) - 1) if bt[0] else (0, (1 << bt[1]) - 1)
    bp = [Fraction(x) for x in c[3]]
    sc = Fraction(2) ** bt[2]
    even = len(c) > 5 and c[5] == "Even spacing"
    for i, x in enumerate(bp):
        if even:
            if i == 0:
                G._param_overflow(x, bt, where + ".BreakpointsFirstPoint", "Prelookup %s first breakpoint" % c[1],
                                  mode=mode)
            if not lo <= x * sc <= hi:
                _refuse(where, "evenly spaced breakpoint %s outside the breakpoint type %s: Simulink rejects it "
                        "(PreLookupBreakpointsValueOutOfRange)" % (x, G._tstr(bt)), "PORT_TYPE_INVALID")
        else:
            G._param_overflow(x, bt, where + ".BreakpointsData", "Prelookup %s breakpoint" % c[1], mode=mode)
    sat = [min(max(x * sc, lo), hi) / sc for x in bp]
    if any(b2 <= b1 for b1, b2 in zip(sat, sat[1:])):
        _refuse(where + ".BreakpointsData", "breakpoints %s saturated into %s are no longer increasing (not "
                "supported)" % ([str(x) for x in bp], G._tstr(bt)))
    return sat


def post_compile(d, info, port_block):
    mode = (getattr(d, "hw", None) or {}).get("ParameterOverflowMsg", G.PARAM_OVERFLOW_DEFAULT)
    notes_ = d.__dict__.setdefault("_rel_pnotes", {})
    for ov_ in info.get("prelookup_overflow", []):
        v, tt, where, what = ov_[:4]
        G._param_overflow(v, tt, where, what, mode=mode)
        if len(ov_) > 5 and Fraction(ov_[5]) != Fraction(float(v)):
            lo_, hi_ = (-(1 << (tt[1] - 1)), (1 << (tt[1] - 1)) - 1) if tt[0] else (0, (1 << tt[1]) - 1)
            x_ = Fraction(v) * Fraction(2) ** tt[2]
            notes_[ov_[4]] = {"written": G._fmt_num(v), "type": G._tstr(tuple(tt)), "used": G._fmt_num(ov_[5]),
                              "why": "saturated to the type's bound" if x_ < lo_ or x_ > hi_ else
                              "rounded to the type's precision"}
    for c in info.get("prelookup_checks", []):
        s = port_block(info, c[2][0], c[2][1], "design.blocks." + c[1])
        t = d.otype.get(s)
        if len(c) > 4 and c[4]:
            if t not in MAPB_INPUTS:
                _refuse("design.blocks." + c[1], "Prelookup input of type %s with breakpoints %s: use "
                        "sfix12_En6 or sfix16_En12." % (d.type_str(s) if s in d.otype else "?", MAPB_BP))
            _bp_range(c, (1, 8, 4), mode)
            continue
        if isinstance(t, tuple):
            _bp_range(c, t, mode)
        if t != (1, 16, 8):
            _refuse("design.blocks." + c[1], 'Prelookup input of type %s: supported with sfix16_En8 only'
                    "" % (d.type_str(s) if s in d.otype else "?"))
        for x in c[3]:
            if (Fraction(x) * (Fraction(2) ** t[2])).denominator != 1:
                _refuse("design.blocks." + c[1], "breakpoint %s is not exact in the input type %s (not supported yet)"
                        % (x, d.type_str(s)))


def out_type(bt, p, ts, where):
    par = json.loads(p["Params"])
    if bt == "PLCore":
        return tuple(par["it"] if par["part"] == "index" else par["ft"])
    return tuple(par["tt"])


def kernel(bt, p, ts):
    par = json.loads(p["Params"])
    if bt == "PLCore":
        t = ts[0]
        sc = Fraction(2) ** t[2]
        bp = [Fraction(x) for x in par["bp"]]
        ff = Fraction(2) ** par["ft"][2]
        index = par["part"] == "index"
        rnd = par["rnd"]



        bt = (1, 8, 4) if par.get("mapb") else t
        blo, bhi = (-(1 << (bt[1] - 1)), (1 << (bt[1] - 1)) - 1) if bt[0] else (0, (1 << bt[1]) - 1)
        bsc = Fraction(2) ** bt[2]
        bp = [min(max(x * bsc, blo), bhi) / bsc for x in bp]

        def k_pl(v):
            x = Fraction(v[0]) / sc
            x = min(max(x, bp[0]), bp[-1])
            k = max(i for i in range(len(bp) - 1) if bp[i] <= x)
            if index:
                return k
            return _round((x - bp[k]) / (bp[k + 1] - bp[k]) * ff, rnd)
        return k_pl
    tq = par["tq"]
    one = 1 << par["ft"][2]
    method, rnd = par["method"], par["rnd"]
    if par.get("dims") == 2:
        cols = par["cols"]
        T = [tq[r * cols:(r + 1) * cols] for r in range(len(tq) // cols)]
        sc = Fraction(2) ** ((par["stage"] or par["tt"][2]) - par["tt"][2])

        def k_ip2(v):
            i, f1, j, f2 = int(v[0]), Fraction(int(v[1]), one), int(v[2]), Fraction(int(v[3]), one)
            i, j = min(max(i, 0), len(T) - 2), min(max(j, 0), cols - 2)
            if method == "Flat":
                return T[i + (1 if f1 >= 1 and i == len(T) - 2 else 0)][j + (1 if f2 >= 1 and j == cols - 2 else 0)]
            if method == "Nearest":
                return T[i + (1 if 2 * f1 >= 1 else 0)][j + (1 if 2 * f2 >= 1 else 0)]
            if rnd == "Round":



                a0 = Fraction(T[i][j]) * sc + _round(f1 * (T[i + 1][j] - T[i][j]) * sc, rnd)
                a1 = T[i][j + 1] * sc + _round(f1 * (T[i + 1][j + 1] - T[i][j + 1]) * sc, rnd)
                y0 = a0 / sc
                return int(y0) + _round(f2 * (a1 - a0) / sc, rnd) if y0.denominator == 1 else\
                    _round(y0 + f2 * (a1 - a0) / sc, rnd)
            a0 = _round((T[i][j] + f1 * (T[i + 1][j] - T[i][j])) * sc, rnd)
            a1 = _round((T[i][j + 1] + f1 * (T[i + 1][j + 1] - T[i][j + 1])) * sc, rnd)
            return _round((a0 + f2 * (a1 - a0)) / sc, rnd)
        return k_ip2

    def k_ip(v):
        k, f = int(v[0]), int(v[1])
        k = min(max(k, 0), len(tq) - 2)
        if method == "Flat":


            return tq[k + 1] if f >= one and k == len(tq) - 2 else tq[k]
        if method == "Nearest":
            return tq[k + 1] if 2 * f >= one else tq[k]
        if par.get("umode") == "mag" and tq[k + 1] < tq[k]:
            return tq[k] - _round(Fraction(f, one) * (tq[k] - tq[k + 1]), rnd)
        if par.get("umode") == "once":
            return _round(tq[k] + Fraction(f, one) * (tq[k + 1] - tq[k]), rnd)
        if rnd == "Round":
            return tq[k] + _round(Fraction(f, one) * (tq[k + 1] - tq[k]), rnd)
        return _round(tq[k] + Fraction(f, one) * (tq[k + 1] - tq[k]), rnd)
    return k_ip
