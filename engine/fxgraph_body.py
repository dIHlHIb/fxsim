# Executed by engine/fxgraph in its own namespace. See tools/move_body.py.
def _ts_text(d, x, v):
    """a block's sample time as reported: the period, or "[period offset]" (Simulink's notation) with an offset --
    recordings: Inport SampleTime [0.3 0.1] was reported as 3/10 and the export check expected 0.3."""
    if v is None:
        return "constant"
    o = getattr(d, "mr_offsets", {}).get(x)
    o = (getattr(d, "mr_native_offset", None) or {}).get(o, o)
    v = (getattr(d, "mr_native_clock", None) or {}).get(v, v)
    return "[%s %s]" % (v, o) if o else str(v)

def _element_lengths(req, design):
    """The elements u[1], u[2] ... of one vector Inport are one signal: as many samples on each."""
    first, blocks = {}, design.get("blocks") if isinstance(design, dict) else None
    data = req.get("inputs")
    for name, v in data.items() if isinstance(data, dict) and isinstance(blocks, dict) else ():
        port, bracket, _ = name.partition("[")
        key = next((k for k in ("ints", "hex", "vals") if isinstance(v, dict) and isinstance(v.get(k), list)), None)
        if not bracket or key is None or not isinstance(blocks.get(port), dict) or blocks[port].get("type") != "Inport":
            continue
        n = len(v[key])
        name1, n1 = first.setdefault(port, (name, n))
        if n != n1:
            raise G.GraphError("BAD_INPUT", "inputs.%s.%s" % (name, key), "the elements of the vector input %s need the "
                               "same number of samples: %s has %d, %s has %d" % (port, name1, n1, name, n))


def _what_to_write(d, name, v, data):
    """the samples of an Inport are missing or in no form that is read: what is wrong with them, and an example in the type of that port"""
    params = getattr(d, "params", {}).get(name) or {}
    written = str(params.get("OutDataTypeStr", "")).replace(" ", "")
    m = re.fullmatch(r"fixdt\(([01]),(\d+),(-?\d+)\)", written)
    e = re.fullmatch(r"(u?)int(8|16|32|64)", written)
    s, w, f = map(int, m.groups()) if m else (int(not e[1]), int(e[2]), 0) if e else (1, 16, 8)
    one = 1 << f if 0 <= f < w - s else 1
    example = '"%s": {"s": %d, "wl": %d, "fl": %d, "ints": [0, %d, %d]}' % (name, s, w, f, one, one // 2)
    port = name.partition("[")[0]
    if v is None and name != port and port in data:
        why = "%s is a signal of several elements: write each as an input of its own, %s[1], %s[2] and so on, not one %s" % (port, port, port, port)
    elif v is None:
        why = "the request holds no samples for the Inport %s" % name
    elif isinstance(v, (list, int, float)):
        why = "the samples of %s stand there without their type" % name
    elif isinstance(v, dict) and v.get("type") in ("double", "single"):
        why = "%s is given as %s, and this design is read in fixed point there" % (name, v["type"])
    elif isinstance(v, dict) and "ints" not in v:
        why = "%s has no \"ints\"" % name
    elif isinstance(v, dict) and any(k not in v for k in ("s", "wl", "fl")):
        why = "%s lacks %s" % (name, ", ".join('"%s"' % k for k in ("s", "wl", "fl") if k not in v))
    else:
        why = "the samples of %s are in no form that is read" % name
    return why + ". Write inputs: {%s}: s 1 for signed, wl the word length, fl the fraction length, ints the stored integers (value x 2^fl)%s" % (
        example, "" if m or e else "; the type here is an example, take your signal's")


def _inputs(req, d):
    data = req.get("inputs")
    if d.inports and not isinstance(data, dict):
        raise G.GraphError("MISSING_FIELD", "inputs", _what_to_write(d, next(iter(d.inports)), None, {}))
    types, ints, n = {}, {}, None
    for name in d.inports:
        v = data.get(name)
        where = "inputs." + name
        if isinstance(v, dict) and v.get("type") == "boolean":
            # recorded: boolean Inports (enable / valid signals) as {"type": "boolean", "ints": [0, 1, ...]}
            extra = sorted(set(v) - {"type", "ints"})
            if extra:
                raise G.GraphError("BAD_INPUT", where + "." + extra[0], "unknown field %s; a boolean input is "
                                   "{\"type\": \"boolean\", \"ints\": [0, 1, ...]}" % extra[0])
            xs = v.get("ints")
            if not isinstance(xs, list) or not (set(map(type, xs)) == {int} and min(xs) >= 0 and max(xs) <= 1) and any(
                    x not in (0, 1) or isinstance(x, bool) for x in xs):
                raise G.GraphError("BAD_INPUT", where + ".ints", "a boolean input takes the integers 0 and 1")
            if n is not None and len(xs) != n and not d.multirate:
                raise G.GraphError("BAD_INPUT", where + ".ints", "all inputs must have the same length")
            n = len(xs)
            types[name], ints[name] = G.BOOL, list(xs)
            continue
        if isinstance(v, dict) and isinstance(v.get("type"), dict) and not ({"s", "wl", "fl"} & set(v)):
            # fxopt's form {"type": {s, wl, fl}, "ints"} is accepted too
            extra = sorted(set(v["type"]) - {"s", "wl", "fl"})
            if extra:   # "ints" written inside type would take the place of the samples beside it
                raise G.GraphError("BAD_INPUT", where + ".type." + extra[0], "unknown field %s; a type is "
                                   "{\"s\": 1, \"wl\": 16, \"fl\": 14}, the samples \"ints\" stand beside it" % extra[0])
            v = dict({k: x for k, x in v.items() if k != "type"}, **v["type"])
        if not isinstance(v, dict) or not isinstance(v.get("ints"), list):
            raise G.GraphError("MISSING_FIELD", where, _what_to_write(d, name, v, data))
        extra = sorted(set(v) - {"s", "wl", "fl", "ints"})
        if extra:
            raise G.GraphError("BAD_INPUT", where + "." + extra[0], "unknown field %s; an input is {\"s\": 1, \"wl\": 16, "
                               "\"fl\": 14, \"ints\": [...]} or {\"type\": {\"s\": 1, \"wl\": 16, \"fl\": 14}, "
                               "\"ints\": [...]}, or {\"type\": \"boolean\", \"ints\": [0, 1, ...]}" % extra[0])
        for k in ("s", "wl", "fl"):  # integers only; no truthiness, no truncation of 8.9
            if k not in v:
                raise G.GraphError("MISSING_FIELD", where + "." + k, _what_to_write(d, name, v, data))
            if not isinstance(v[k], int) or isinstance(v[k], bool):
                raise G.GraphError("BAD_TYPE", where + "." + k, "%s must be an integer, got %r" % (k, v[k]))
        if v["s"] not in (0, 1):
            raise G.GraphError("BAD_TYPE", where + ".s", "s must be 0 or 1, got %r" % v["s"])
        t = (v["s"], v["wl"], v["fl"])
        if not (1 <= t[1] <= G.MAX_WL) or (t[0] and t[1] < 2):
            raise G.GraphError("BAD_TYPE", where, "word length out of range")
        lo, hi = (-(1 << (t[1] - 1)), (1 << (t[1] - 1)) - 1) if t[0] else (0, (1 << t[1]) - 1)
        # The runners only read the samples. Validate even the tail past nsteps.
        xs = v["ints"]
        # Test types before ordering, including on internal and rewritten rows
        # that have not necessarily been through the public parameter checks.
        if len(xs) >= 256:
            if set(map(type, xs)) != {int} or min(xs) < lo or max(xs) > hi:
                raise G.GraphError("BAD_INPUT", where + ".ints", "stored integer out of range or not an integer")
        else:
            for x in xs:
                if type(x) is not int or not (lo <= x <= hi):
                    raise G.GraphError("BAD_INPUT", where + ".ints", "stored integer out of range or not an integer")
        # (a multirate design: every Inport has samples at its own period, so lengths may differ -- fxopt accepts
        # such inputs, and its solution must replay here too)
        if n is not None and len(xs) != n and not d.multirate:
            raise G.GraphError("BAD_INPUT", where + ".ints", "all inputs must have the same length")
        n = len(xs)
        types[name], ints[name] = t, xs
    for name in (data or {}):
        if name not in d.inports:
            raise G.GraphError("BAD_INPUT", "inputs." + name, "no Inport named %s" % name)
    return types, ints, n


def _value(d, name, vs):
    t = d.otype[name]
    if t == G.BOOL:
        return {"type": "boolean", "bool": vs}
    sl = getattr(d, "slope_types", {}).get(name)
    if sl is not None:
        # a slope type (sfix24_S1p5): real value = stored integer * slope exactly; fl is the fraction length Simulink
        # logs for it, -floor(log2 slope), not a scaling
        return {"type": d.type_str(name), "s": t[0], "wl": t[1], "fl": t[2], "slope": str(sl), "ints": vs}
    return {"type": d.type_str(name), "s": t[0], "wl": t[1], "fl": t[2], "ints": vs}


def _compiled_types(d, vinfo=None):
    """Compiled type of every block; an identity block the lowering removed (Signal Specification, Reshape, Manual
    Switch, conj of a real signal: engine/block_lowering.py) has the type of the signal it passes on; a Mux / Selector the
    vector pass removed has its elements' type when they all share one (otherwise none is reported)."""
    out = {x: d.type_str(x) for x in d.names}
    info = getattr(d, "hdl_info", None) or {}
    import fxhdl

    def typ(s_, sp, where):
        try:
            b = fxhdl._port_block(info, s_, sp, where)
        except G.GraphError:
            return None
        return d.type_str(b) if b in d.otype else None
    for a in info.get("first") or {}:   # a lowered block whose port 1 is carried by an internal block (fxhdl)
        t = typ(a, 1, "design.blocks." + a)
        if t is not None:
            out[a] = t
    for a, (s_, sp) in (info.get("alias") or {}).items():
        t = typ(s_, sp, "design.blocks." + a)
        if t is not None:
            out[a] = t
    # a complex block (engine/fxhdl.py _complex) is carried as two real signals; Simulink's compiled type of a
    # complex signal is its element type, the same for both parts
    for c, prs in (info.get("cplx_parts") or {}).items():
        ts = {typ(s_, sp, "design.blocks." + c) for s_, sp in prs if s_ is not None}
        if len(ts) == 1 and None not in ts and c not in out:
            out[c] = ts.pop()
    for m, els in ((vinfo or {}).get("struct") or {}).items():
        ts = {typ(s_, sp, "design.blocks." + m) for s_, sp in els}
        if len(ts) == 1 and None not in ts and m not in out:
            out[m] = ts.pop()
    # the user's blocks only -- the lowerings' internal blocks (names with a reserved control
    # character) are not part of the design the caller wrote
    return {x: v for x, v in out.items() if not any(ch in x for ch in G.RESERVED_CHARS)}
def _compiled_port_types(d, design, ct=None):
    """recordings: the compiled type of every output port k >= 2 a line of the request leaves from
    ({block: {"k": type or None}}; None when the engine cannot name the block carrying that port, so the exporter
    cannot claim the type was checked)."""
    info = getattr(d, "hdl_info", None) or {}
    import fxhdl
    ct = ct or {}
    out = {}
    for ln in (design or {}).get("lines", []) if isinstance(design, dict) else []:
        try:
            s_, sp = ln.get("src"), int(ln.get("sport", 1))
        except (TypeError, ValueError, AttributeError):
            continue
        if sp < 2 or not isinstance(s_, str):
            continue
        try:
            b = fxhdl._port_block(info, s_, sp, "design.blocks." + s_)
        except G.GraphError:
            b = None
        t = d.type_str(b) if b is not None and b in d.otype else None
        if (design.get("blocks") or {}).get(s_, {}).get("type") == "Demux":
            t = ct.get(s_) or t   # (each output carries an element of the input. The block behind may be drawn out, and its input is then an inner signal)
        dst, dp = ln.get("dst"), ln.get("dport", 1)
        if t is None and isinstance(dst, str) and dst in getattr(d, "src", {}):
            # the block the line drives, as compiled: its input port is fed by the engine block carrying the port
            # (a MATLAB Function's later outputs are compiled into engine blocks of other names, engine/fxmlgen.py)
            try:
                b = d.src[dst][int(dp) - 1]
            except (IndexError, TypeError, ValueError):
                b = None
            t = d.type_str(b) if b is not None and b in d.otype else None
        if t is None and isinstance(dst, str) and dst + "[1]" in getattr(d, "src", {}):
            # a port carrying a vector (a Bus Selector's vector element) reaches the vector pass's
            # elements of the block it drives -- its type when every element has the same one
            ts_ = set()
            k_ = 1
            while dst + "[%d]" % k_ in d.src:
                try:
                    bb_ = d.src[dst + "[%d]" % k_][int(dp) - 1]
                except (IndexError, TypeError, ValueError):
                    bb_ = None
                ts_.add(d.type_str(bb_) if bb_ is not None and bb_ in d.otype else None)
                k_ += 1
            if len(ts_) == 1 and None not in ts_:
                t = ts_.pop()
        if t is None and design.get("blocks", {}).get(s_, {}).get("type") == "Demux":
            # the vector pass removed the Demux: every output port carries an element of its input, whose one
            # element type _compiled_types reports for the Demux (none when the elements differ)
            t = ct.get(s_)
        out.setdefault(s_, {})[str(sp)] = t
    # a Demux's unconnected outputs are ports Simulink compiles too -- each carries an element
    # of the input, so every output port takes the Demux's element type (none when _compiled_types has none)
    for s_, b_ in ((design or {}).get("blocks") or {}).items() if isinstance(design, dict) else []:
        if not isinstance(b_, dict) or b_.get("type") != "Demux" or any(ch in s_ for ch in G.RESERVED_CHARS):
            continue
        txt = str(b_.get("Outputs", "2")).strip()
        try:
            k_ = len(txt.strip("[]").replace(",", " ").split()) if txt.startswith("[") else int(float(txt))
        except ValueError:
            continue
        for sp in range(2, k_ + 1):
            out.setdefault(s_, {}).setdefault(str(sp), ct.get(s_))
    # an output port no line leaves (an HDL FIFO's unconnected Empty / Full) is still a port
    # Simulink compiles and the check types -- every further port a lowered block has is reported too
    further = {s_: list(p_) for s_, p_ in (info.get("ports") or {}).items() if isinstance(p_, dict)}
    for s_ in (info.get("port2") or {}):
        further.setdefault(s_, []).append(2)
    for s_, ports in further.items():
        if any(ch in s_ for ch in G.RESERVED_CHARS):
            continue
        for k in ports:
            try:
                b = fxhdl._port_block(info, s_, int(k), "design.blocks." + s_)
            except (G.GraphError, ValueError):
                continue
            if b in d.otype:
                out.setdefault(s_, {}).setdefault(str(k), d.type_str(b))
    # an HDL NCO's output ports no line leaves (typically valid) are ports Simulink compiles -- without
    # them the exported check has no expected type for such a port and ends INCOMPLETE; valid is boolean, sine / cosine
    # take the output type
    import fxhdlnco
    for n_, b_ in (((design or {}).get("blocks") or {}).items() if isinstance(design, dict) else ()):
        if not isinstance(b_, dict) or b_.get("type") != "HDLNCO" or any(ch in n_ for ch in G.RESERVED_CHARS):
            continue
        try:
            p_ = dict(fxhdlnco.DEFAULTS, **{k: str(v) for k, v in b_.items() if k != "type"})
            sels_ = fxhdlnco.ports(p_)
            otype_ = "fixdt(1,%s,%s)" % (p_["OutputWL"].strip(), p_["OutputFL"].strip())
        except Exception:   # noqa: BLE001
            continue
        for k_, sel_ in enumerate(sels_):
            if k_ == 0 or str(k_ + 1) in (out.get(n_) or {}):
                continue
            t_ = "boolean" if sel_ == "valid" else otype_ if sel_ in ("sin", "cos") else None
            if t_ is not None:
                out.setdefault(n_, {})[str(k_ + 1)] = t_
    # a Complex to Real-Imag's port 2 (into a Real-Imag to Complex, or left open) is the imaginary
    # part of its input -- the complex pass removed the block, so the port had no engine block and was 'unknown'
    for c_, prs in (info.get("cplx_parts") or {}).items():
        b_ = ((design or {}).get("blocks") or {}).get(c_) if isinstance(design, dict) else None
        if not isinstance(b_, dict) or b_.get("type") != "ComplexToRealImag" or len(prs) < 2 or \
                any(ch in c_ for ch in G.RESERVED_CHARS):
            continue
        s2 = prs[1]
        if s2 and s2[0] is not None:
            try:
                bb_ = fxhdl._port_block(info, s2[0], s2[1], "design.blocks." + c_)
            except G.GraphError:
                bb_ = None
            if bb_ in d.otype and out.get(c_, {}).get("2") is None:
                out.setdefault(c_, {})["2"] = d.type_str(bb_)
    # A Prelookup exposes its fraction whether or not a downstream line consumes it.
    # Both lowering paths compile an actual scalar node for this output.
    for name, block in (design or {}).get("blocks", {}).items():
        if block.get("type") not in ("Prelookup", "PreLookup"):
            continue
        for node in (name + "\x1df", "\x1d" + name + "/fraction"):
            if node in d.otype and d.btype[node] in ("PrelookupF", "PLCore"):
                out.setdefault(name, {})["2"] = d.type_str(node)
                break
    return out


def design_cost(d):
    """Hardware cost of the design as given: hwbits per block -- the same counting as fxopt's hwbits
    and baseline.hwbits -- and the resource prediction of the whole design."""
    import fxgopt_lib as GL
    import hwcost as H
    per, total = {}, 0
    skip, hooked = GL.cost_hooks(d)   # blocks a lowering replaced, costed by their owner (fxgopt_lib.cost_hooks)
    for o, v in sorted(hooked.items()):
        bits = GL.hook_cost(d, v)
        per[o] = {"output_bits": 0, "inner_bits": bits, "hwbits": bits, "explanation": v[1]}
        total += bits
    for b in d.names:
        bt = d.btype[b]
        if bt == "Outport" or b in skip:
            continue
        t = d.otype[b]
        k = int(d.params[b].get("DelayLength", "1")) if bt == "Delay" else 1
        ob = k * (1 if t == G.BOOL else t[1])
        ib = GL.GraphProblem.inner_wl(d, b)
        per[b] = {"output_bits": ob, "inner_bits": ib, "hwbits": ob + ib}
        total += ob + ib
    est = None
    try:
        inv = H.design_inventory(d)
        ab = H.preadd_absorbed(d, inv, H.load_model()["dsp_rule"]) if isinstance(inv, dict) else {}
        p = H.predict(inv, absorbed_bits=sum(ab.values())) if ab else H.predict(inv)
        est = {"dsp48e1": p["dsp"], "lut": round(p["lut_dsp"]), "ff": p["ff_dsp"], "lut_nodsp": round(p["lut_nodsp"]),
               "generic_gates": round(p["gates"]), "dff": p["features"]["reg_bits"],
               "status": "predicted, not synthesised",
               "accuracy": "Resource estimates only. Validation data are outside this package. Synthesise your design to measure resource use."}
    except (G.GraphError, KeyError, TypeError, ValueError) as e:
        est = {"status": "unavailable", "reason": str(e)[:200]}
    # cost by the user's design -- a lowering's helper blocks ('<name>\x1d...',
    # '\x1e', '\x1f') and the elements of a vector block ('G[1]', 'G[2]' ...) are reported under the user block
    # (recorded sweep of 693 exported designs found these listed on their own); the total is unchanged
    users = {}
    for b_, v_ in per.items():
        o_ = G.user_block_of(b_, d.names)
        u_ = users.setdefault(o_, {"output_bits": 0, "inner_bits": 0, "hwbits": 0})
        for k_ in ("output_bits", "inner_bits", "hwbits"):
            u_[k_] += v_[k_]
        if "explanation" in v_:
            u_["explanation"] = v_["explanation"]
        if o_ != b_:
            u_["parts"] = u_.get("parts", 0) + 1
    return {"hwbits": total, "by_block": dict(sorted(users.items())), "hw_estimate": est,
            "counting": "hwbits = every block's output word length (x the length of a Delay; Outports not counted) + "
                        "the word lengths inside it: Gain parameter, Sum accumulator, Discrete FIR coefficient x taps + "
                        "product x taps + accumulator x (1 + states when the state type is the accumulator's), lookup "
                        "breakpoints x entries + table x entries, multirate FIR coefficient / product x taps + "
                        "accumulator + input delay line, CIC sections + M x combs; the same counting as fxopt's "
                        "hwbits and baseline.hwbits"}


def _assumed(d, req):
    """The parameters each of the model's own blocks left out, with the values assumed. Internal blocks of a lowering
    (names with reserved characters) are not listed; a block that a lowering replaces (recorded HDL blocks, engine/
    fxhdl.py) is listed under its own name with its own dialog parameters."""
    # a user block a lowering replaced by an engine block of another type under the same name (a Bias
    # becomes a Sum) lists its own dialog parameters (below), not the engine block's (AccumDataTypeStr, which Simulink's
    # Bias does not have)
    utypes = {x: b.get("type") for x, b in ((req.get("design") or {}).get("blocks") or {}).items()
              if isinstance(b, dict)} if isinstance(req.get("design"), dict) else {}
    out = {x: dict(v) for x, v in d.assumed_defaults.items() if v and not any(ch in x for ch in G.RESERVED_CHARS)
           and utypes.get(x, d.btype.get(x)) == d.btype.get(x)}
    if isinstance(req.get("design"), dict):   # structural blocks, gone after scalarisation (Selector)
        import fxvector
        for x, v in fxvector.structural_assumed(req["design"]).items():
            out.setdefault(x, {}).update(v)
    try:
        import fxhdl
        extra = getattr(fxhdl, "ext_assumed_defaults", None)
    except ImportError:
        extra = None
    if extra is not None and isinstance(req.get("design"), dict):
        for x, v in (extra(req["design"]) or {}).items():
            if v:
                out.setdefault(x, {}).update(v)
    return {x: out[x] for x in sorted(out)}


# Prelookup and interpolation each have two supported spellings with different coverage.
# Try the other spelling when it supports the requested configuration.
PL_SPELLINGS = ({"PreLookup": "Prelookup", "Interpolation_n-D": "InterpolationUsingPrelookup"},
                {"Prelookup": "PreLookup", "InterpolationUsingPrelookup": "Interpolation_n-D"})


def _pl_other(req):
    d = req.get("design") if isinstance(req, dict) else None
    if not isinstance(d, dict) or not isinstance(d.get("blocks"), dict):
        return None
    ts = {b.get("type") for b in d["blocks"].values() if isinstance(b, dict)}
    for m in PL_SPELLINGS:
        if ts & set(m) and not ts & set(m.values()):
            blocks = {n: (dict(b, type=m[b["type"]]) if isinstance(b, dict) and b.get("type") in m else b)
                      for n, b in d["blocks"].items()}
            return dict(req, design=dict(d, blocks=blocks))
    return None


def _strip(res):
    """An answer without what legitimately differs between two spellings of one table: the request digest and the
    literal as written."""
    r = json.loads(json.dumps(res))
    r.pop("input_sha256", None)
    r.pop("timing_ms", None)   # wall-clock time of the run
    m = r.get("metrics")
    if isinstance(m, dict):
        for k in ("time_s", "elapsed_s", "wall_s"):
            m.pop(k, None)
    for q in (r.get("parameter_quantization") or {}).values():
        if isinstance(q, dict):
            q.pop("written", None)
    return r


def _table_type(b, res, n):
    """The table's actual type: its TableDataTypeStr, or -- 'Inherit: Same as output' -- the block's compiled output
    type; None when it cannot be told."""
    t = str(b.get("TableDataTypeStr", "Inherit: Same as output")).strip()
    if t == "double":
        return "double"
    if t == "Inherit: Same as output":
        t = str((res.get("compiled_types") or {}).get(n, "")).strip()
        if t == "double":
            return "double"
    try:
        return G.fc._named_type(t)
    except Exception:
        return None


def table_reading_check(req, res):
    """Revision 4 item 1 (lookup): for each table literal whose reading by this block's table reader, a, differs from
    b, its binary64 value (two spellings of one double compare by the literal itself), the answer stands only when,
    with the actual table type tt, _quant_param(a, *tt) == _quant_param(b, *tt) for a fixed-point table (a == b for a
    double table), and the request with b written out gives the same answer -- status, refusal, sign / overflow /
    parameter-quantisation diagnostics and outputs. Else refused, with the cause."""
    d = req.get("design") if isinstance(req, dict) else None
    for w, n, b in (G._table_blocks(d) if isinstance(d, dict) else ()):
        ties = G.fc.table_single_ties(b["Table"], b["type"])
        if ties and _table_type(b, res, n) in ("single", None):
            # the n-D readers store every literal as its double (as MATLAB); a single table holding a literal whose
            # exact decimal rounds to another binary32 word is not recorded
            raise G.GraphError("UNSUPPORTED", w + ".Table", "%s: %s" % (b["type"],
                                                                     G.fc.table_single_tie_reason(ties[0])))
    hits = [(w, n, b, G.fc.table_readings(b["Table"], b["type"])) for w, n, b in G._table_blocks(d)] \
        if isinstance(d, dict) else []
    hits = [h for h in hits if h[3]]
    if not hits:
        return res
    dec = G.fc._exact_decimal
    for w, n, b, bad in hits:
        tt = _table_type(b, res, n)
        for pos, tok, a, binary in bad:
            head = "%s: table value %d (%s) is read here as the decimal %s, while Simulink uses its nearest double %s" % (
                b["type"], pos, tok, dec(a), dec(binary))
            if tt is None:
                raise G.GraphError("UNSUPPORTED", w + ".Table", head + ", and the table type is not resolved here to "
                                   "tell whether the two store the same value; write the value as that double")
            if tt == "double":
                raise G.GraphError("UNSUPPORTED", w + ".Table", head + ", and the table is double, so the two are "
                           "different table values; write the value as that double")
            if tt == "single":
                import fxfloat
                qa = fxfloat.bits(fxfloat._fraction_to_single(a), fxfloat.SINGLE)
                qb = fxfloat.bits(fxfloat._fraction_to_single(binary), fxfloat.SINGLE)
                if qa != qb:
                    raise G.GraphError("UNSUPPORTED", w + ".Table", head + ", which single stores as %s and %s; "
                                       "write the value as that double" % (qa, qb))
                continue
            if not isinstance(tt, tuple):
                raise G.GraphError("UNSUPPORTED", w + ".Table", head + ", and the comparison of those two readings "
                                   "is not recorded for table type %s; write the value as that double" % tt)
            qa, qb = G.fc._quant_param(a, *tt), G.fc._quant_param(binary, *tt)
            if qa != qb:
                raise G.GraphError("UNSUPPORTED", w + ".Table", head + ", which %s stores as the integer %d, not %d; "
                                   "write the value as that double" % (G._tstr(tt), qb, qa))
    twin = json.loads(json.dumps(req))
    for w, n, b in G._table_blocks(twin.get("design")):
        b["Table"] = G.fc.table_binary_text(b["Table"], b["type"])
    try:
        alt = _handle_readings(twin)
    except G.GraphError as e:
        alt = {"status": "error", "code": e.code, "where": e.where, "message": e.message}
    if _strip(alt) != _strip(res):
        w, n, b, bad = hits[0]
        pos, tok, a, binary = bad[0]
        what = "refuses it (%s)" % alt.get("code") if alt.get("status") != "ok" else \
            "gives another answer or diagnostic"
        stored = "single value" if _table_type(b, res, n) == "single" else "integer"
        raise G.GraphError("UNSUPPORTED", w + ".Table", "%s: table value %d (%s) is read here as the decimal %s, while "
                           "Simulink uses its nearest double %s; both store the same %s, but with that double "
                           "written out the engine %s; write the value as that double"
                           % (b["type"], pos, tok, dec(a), dec(binary), stored, what))
    return res


def handle(req):
    """The request's reply; a design whose inherited-address RAMs all take their write address straight from a root
    Inport is run a second time with the port-free address probe only when the first run (the earlier probe)
    refused, and only an answer of that second run replaces the first refusal (recorded RAM designs; every other
    outcome, location and text stays the first run's)."""
    try:
        return _handle_entered(req)
    except G.GraphError as e:
        # which block a refusal names must not hang on the order of the JSON: beside floating-point or vector signals the design is asked once more
        # with its blocks and lines in the order of their names, and that refusal stands
        design = req.get("design") if isinstance(req, dict) else None
        if not str(e.where).startswith("design.blocks.") or not isinstance(design, dict) or not isinstance(design.get("blocks"), dict) or \
                not isinstance(design.get("lines"), list) or not ("vector" in e.message or any(
                    isinstance(v, dict) and v.get("type") in ("double", "single") for v in (req.get("inputs") or {}).values())):
            raise
        same = dict(design, blocks=dict(sorted(design["blocks"].items())), lines=sorted(design["lines"], key=lambda x: json.dumps(x, sort_keys=True)))
        try:
            _handle_entered(dict(req, design=same))
        except G.GraphError as other:
            raise other from None
        raise


def _handle_entered(req):
    import entrance   # floating-point inputs that end in conversions at once: converted here, the rest is fixed-point
    res = entrance.run(req, _handle_first)
    return _handle_first(req) if res is None else res


def _handle_first(req):
    import fxhdl
    try:
        return _handle_once(req)
    except G.GraphError as first:
        if not fxhdl.ram_portfree_shape(req.get("design") if isinstance(req, dict) else None):
            raise
        fxhdl.RAM_PORTFREE[0] = True
        try:
            return _handle_once(req)
        except G.GraphError:
            raise first
        finally:
            fxhdl.RAM_PORTFREE[0] = False


def _handle_once(req):
    G.TABLE_READINGS_CHECKED[0] = True
    try:
        res = _handle_readings(req)
    finally:
        G.TABLE_READINGS_CHECKED[0] = False
    G.TABLE_READINGS_CHECKED[0] = True
    try:
        return _overflow_warnings(req, table_reading_check(req, res))
    finally:
        G.TABLE_READINGS_CHECKED[0] = False


# Simulink's run-time overflow warnings (default diagnostics: IntegerOverflowMsg / IntegerSaturationMsg 'warning'), from
# the engine's own overflow events (diagnostics). Simulink warns once per overflowing operation of a block and names
# the block (a wrap warning that names '<model>/<block>' as its source); an entry here is one per block
# and id. Ground truth: golden/rc10_f_crossings_native (472 designs: accumulator Sum, boolean Sum, Discrete-Time
# Integrator with an external reset) and every other answered golden recording that logs its warnings per block
# (engine/check_overflow_warn.py replays them). A block warns if and only if the engine counts an event in it, for the
# block types below; elsewhere the engine's count and Simulink's warning differ in some recording, or no recording
# shows the warning, and the block is listed as unchecked instead.
OVF_WRAP = "SimulinkFixedPoint:util:Overflowoccurred"
OVF_WRAP_INT = "Simulink:DataType:WarningOverFlowDetected"   # a Sum of builtin integers of one type
OVF_SAT = "SimulinkFixedPoint:util:Saturationoccurred"
OVF_EXACT = {"wrap": ("Sum", "DiscreteIntegrator", "DataTypeConversion", "Gain", "Switch", "MultiportSwitch",
                      "ShiftArithmetic", "FIRDecimation", "FIRInterpolation"),
             "saturation": ("Sum", "Gain", "FIRDecimation")}
# block types Simulink warns on in some recording although the engine counts no event of that kind there
OVF_UNCOUNTED = {"wrap": ("InterpolationUsingPrelookup",), "saturation": ("ShiftArithmetic", "MinMax")}
OVF_BREAK = ("UnitDelay", "Delay", "Memory")   # a conditional input branch does not reach back through these


def _ovf_fixdt(t):
    m = re.match(r"^fixdt\((\d),(\d+),(-?\d+)\)$", t) if isinstance(t, str) else None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def _ovf_branch_blocks(blocks, lines):
    """The blocks with a direct (delay-free) path into a data port of a Switch or a Multiport Switch. Simulink runs
    such a block only on the steps the switch selects its branch (conditional input branch execution, on by default):
    in the recordings its warning comes later than the engine's first event, or not at all. Which blocks Simulink
    takes into the branch is not recorded, so all of them are left unchecked."""
    out = {}
    for ln in lines:
        if isinstance(ln, dict) and isinstance(ln.get("src"), str) and isinstance(ln.get("dst"), str):
            try:
                out.setdefault(ln["src"], []).append((ln["dst"], int(ln.get("dport", 1))))
            except (TypeError, ValueError):
                out.setdefault(ln["src"], []).append((ln["dst"], 0))
    hit = set()

    def btype(x):
        return (blocks.get(x) or {}).get("type") if isinstance(blocks.get(x), dict) else None
    for b in blocks:
        seen, todo, found = set(), [b], False
        while todo and not found:
            for dst, dp in out.get(todo.pop(), ()):
                t = btype(dst)
                if (t == "Switch" and dp != 2) or (t == "MultiportSwitch" and dp != 1):
                    found = True
                    break
                if dst not in seen and t not in OVF_BREAK:
                    seen.add(dst)
                    todo.append(dst)
        if found:
            hit.add(b)
    return hit


def _lookup_output_casts(dg, blocks, levels, branch):
    """(the diagnostics records without them, {(block, warning id): (key, first)}): the overflows of internal-rule
    linear lookups on conversion into the output type, for which Simulink's warning is recorded (ref/fxcore.py
    LUT_OUTPUT_CAST). Where a block's warnings are not evaluated for another reason its record stays whole."""
    out, casts, pressed = dict(dg), {}, {}
    for b, r in dg.items():
        n = r.get("output_cast_overflows") if isinstance(r, dict) else None
        m = r.get("silent_cast_wraps") if isinstance(r, dict) else None
        if m and isinstance(blocks.get(b), dict) and not levels and b not in branch:
            r = out[b] = dict(r, wraps=r["wraps"] - m)   # wraps without a Simulink warning (ref/fxcore.py LUT_SILENT_CAST)
        k = r.get("pressed_fractions_silent") if isinstance(r, dict) else None
        if k and isinstance(blocks.get(b), dict) and not levels and b not in branch:
            r = out[b] = dict(r, saturations=r["saturations"] - k)   # kept below one without a Simulink warning
        k = r.get("pressed_fractions") if isinstance(r, dict) else None
        if k and isinstance(blocks.get(b), dict) and not levels and b not in branch:
            key = "first_step" if "first_pressed_fractions_step" in r else "first_time"
            pressed[b] = (key, r["first_pressed_fractions_" + key[6:]])
            r = out[b] = dict(r, saturations=r["saturations"] - k)   # listed below (ref/fxcore.py LUT_PRESS_CAST)
        if not n or not isinstance(blocks.get(b), dict) or levels or b in branch:
            continue
        kind = "saturation" if r.get("saturations", 0) >= n and not r.get("wraps", 0) >= n else "wrap"
        key = "first_step" if "first_output_cast_overflow_step" in r else "first_time"
        casts[b, OVF_SAT if kind == "saturation" else OVF_WRAP] = (key, r["first_output_cast_overflow_" + key[6:]])
        out[b] = dict(r, **{kind + "s": r[kind + "s"] - n})
    for b, (key, first) in pressed.items():
        old = casts.get((b, OVF_SAT))
        if old is None or Fraction(str(first)) < Fraction(str(old[1])):
            casts[b, OVF_SAT] = (key, first)
    for b, r in dg.items():   # start values whose warning is not settled: left to be named, unless the block warns of a wrap
        k = r.get("start_cast_wraps") if isinstance(r, dict) else None
        if k and out[b] is not r and (b, OVF_WRAP) not in casts:
            out[b] = dict(out[b], wraps=out[b]["wraps"] + k)
    return out, casts


def _same_output_table_rounded(req, blocks, ct, lines, notes):
    """(lab1 WIN-236) x86-64 host 3-D lookup tables with the intermediate type 'Same as output' and either inputs other than
    three of one type of 6 to 20 or 32 bits, or a breakpoint type written out, that have a table value their type cannot
    hold exactly (parameter_quantization). Simulink reports a parameter precision loss there (all 13 recorded designs of these
    forms, and no other); the engine predicts no such message for a lookup, so it is named as not evaluated. Decided by the types and by that property."""
    out = set()
    if G.fc._asic(req.get("hw")):
        return out
    for b, blk in blocks.items():
        if not isinstance(blk, dict) or blk.get("type") != "LookupND" or \
                str(blk.get("NumberOfTableDimensions", "")).strip() != "3" or \
                str(blk.get("IntermediateResultsDataTypeStr", "Inherit: Same as output")).strip() != "Inherit: Same as output" or \
                not any(str(k).startswith("design.blocks.%s.Table" % b) for k in notes):
            continue
        ts = set(_ovf_fixdt(ct.get(ln.get("src"))) for ln in lines if isinstance(ln, dict) and ln.get("dst") == b)
        t = next(iter(ts)) if len(ts) == 1 else None
        if any(str(blk.get("BreakpointsForDimension%dDataTypeStr" % k, "")).strip().startswith("fixdt") for k in (1, 2, 3)) or \
                t is None or not (6 <= t[1] <= 20 or t[1] == 32):
            out.add(b)
    return out


def _overflow_warnings(req, res):
    """Adds Simulink's overflow warnings to res["simulink_warnings"] (see OVF_EXACT above). They are evaluated from
    the overflow events, so only when the request asks for diagnostics: "overflow_evaluated" says whether they were.
    expected: {"block", "id", "when": "run", "first_step" | "first_time"} (the engine's first event; Simulink's
    fixed-point message names no step). unchecked: the blocks whose warning is not predicted, with the reason."""
    sw = res.get("simulink_warnings") if isinstance(res, dict) else None
    if not isinstance(sw, dict) or res.get("status") != "ok":
        return res
    if sw.get("overflow_evaluated") is True:
        return res   # (lab1 WIN-102) the floating-point path evaluated them (fxlookup_double_c.warning_free)
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    dg = (res.get("diagnostics") or {}).get("blocks")
    if not isinstance(dg, dict) or not isinstance(blocks, dict):
        sw["overflow_evaluated"] = False
        return res
    lines = design.get("lines") if isinstance(design.get("lines"), list) else []
    ct = res.get("compiled_types") or {}
    levels = any("/" in str(b) for b in blocks)
    branch = _ovf_branch_blocks(blocks, lines)
    dg, casts = _lookup_output_casts(dg, blocks, levels, branch)
    feeds = {}
    for ln in lines:
        if isinstance(ln, dict) and isinstance(ln.get("dst"), str):
            feeds.setdefault(ln["dst"], []).append(ln.get("src"))
    ev = {}   # (block, kind) -> [first, by element]
    exp, unch = [], {}
    falling = {}   # host lookup: the first falling slope term beyond its signed 32-bit type (Simulink reports a wrap)
    limited = {}   # n-D Lookup Table: the first fraction kept below 1 (Simulink reports that limit as a saturation)
    for x, r in dg.items():
        own = x if x in blocks else str(x).split("[")[0]
        if own == x and isinstance(r, dict) and r.get("fraction_limited"):
            limited[own] = r.get("first_fraction_limited_step", r.get("first_fraction_limited_time"))
            if r.get("saturations", 0) > r["fraction_limited"]:   # it saturates elsewhere too: not evaluated, as before
                unch[own] = ["the block saturates (engine diagnostics) also apart from the fraction it keeps below 1; "
                             "whether Simulink warns of that as well is not evaluated"]
        if own == x and isinstance(r, dict) and r.get("falling_term_wrapped"):
            falling[own] = r.get("first_falling_term_wrapped_step", r.get("first_falling_term_wrapped_time"))
            if r.get("wraps", 0) > r["falling_term_wrapped"]:   # it wraps elsewhere too: not evaluated, as before
                unch[own] = unch.get(own, []) + ["the block wraps (engine diagnostics) also apart from its falling "
                                                 "slope terms; whether Simulink warns of that as well is not evaluated"]
        for kind in ("wrap", "saturation"):
            if isinstance(r, dict) and r.get(kind + "s"):
                first = r.get("first_%s_step" % kind) if "first_%s_step" % kind in r else r.get("first_%s_time" % kind)
                e = ev.setdefault((own, kind), [None, False, "first_%s_step" % kind in r])
                e[1] = e[1] or own != x
                if first is not None and (e[0] is None or Fraction(str(first)) < Fraction(str(e[0]))):
                    e[0] = first

    def tyof(x):
        # a block on a vector signal has one compiled type per element ("G[1]", "G[2]"): its type if they agree
        if x in ct or not isinstance(x, str):
            return ct.get(x) if isinstance(x, str) else None
        els = set(v for k, v in ct.items() if k.startswith(x + "[") and k.endswith("]"))
        return els.pop() if len(els) == 1 else None

    def word(kind):
        return "wraps" if kind == "wrap" else "saturates"
    for (b, kind), (first, element, steps) in sorted(ev.items()):
        blk = blocks.get(b) if isinstance(blocks.get(b), dict) else None
        bt = blk.get("type") if blk else None
        ts = [tyof(b)] + [tyof(s) for s in feeds.get(b, [])]
        fx = [_ovf_fixdt(t) for t in ts]
        builtin = [f is not None and f[2] == 0 and f[1] in (8, 16, 32, 64) for f in fx]
        why = wid = None
        if blk is None or levels:
            why = "in a model with subsystem levels"
        elif bt not in OVF_EXACT[kind] and not (kind == "saturation" and b in limited) and \
                not (kind == "wrap" and b in falling) and not (
                # lab1 be2 (isolated, unsigned): the saturation warning of a Backward Euler integrator with an explicit
                # fixdt output and no output limits follows the engine's saturation count (increment conversion and
                # every accumulation): DTIRST_1 / _CHECK_1 limit-free explicit BE, 65 / 65 presence and kind (lab2
                # T347_BE_VERIFY section 350) and the 6 entry keys d154 d267 d341 d478 d064 d150
                kind == "saturation" and bt == "DiscreteIntegrator"
                and str(blk.get("IntegratorMethod", "")).strip() in ("Integration: Backward Euler", "Accumulation: Backward Euler")
                and str(blk.get("OutDataTypeStr", "")).strip().startswith("fixdt")
                and str(blk.get("LimitOutput", "off")).strip() == "off"):
            why = "a %s block: Simulink's warning does not follow the engine's count in the recordings, or is not " \
                "recorded" % bt
        elif element and bt != "Gain":
            why = "on a vector signal (recorded for a Gain only)"
        elif b in branch:
            why = "feeds a data port of a Switch / Multiport Switch: Simulink runs it only when the switch selects " \
                "it (conditional input branch execution), so it warns later or not at all"
        elif len(ts) < 2 or any(f is None and t != "boolean" for f, t in zip(fx, ts)):
            why = "with a port that is not fixed-point or boolean"
        elif all(builtin) and kind == "saturation" and b in limited:
            wid = OVF_SAT   # an n-D Lookup Table gives the fixed-point warning with builtin ports too (15 recordings)
        elif all(builtin):
            # a Sum of builtin integers: one type on every port gives the integer warning (17 recordings), mixed
            # types the fixed-point one (golden/rc10_f_crossings_native, 32-bit inputs into a uint16 accumulator)
            if kind == "wrap" and bt == "Sum":
                wid = OVF_WRAP_INT if len(set(fx)) == 1 else OVF_WRAP
            elif kind == "wrap" and bt == "ShiftArithmetic":
                wid = OVF_WRAP
            else:
                why = "with builtin integer ports only: which of Simulink's two warnings (integer / fixed-point) " \
                    "it gives is recorded for a Sum and a Shift Arithmetic only"
        else:
            wid = OVF_WRAP if kind == "wrap" else OVF_SAT
        if why:
            unch.setdefault(b, []).append("the block %s (engine diagnostics) %s; whether Simulink warns is not "
                                          "evaluated" % (word(kind), why))
        else:
            exp.append({"block": b, "id": wid, "when": "run", ("first_step" if steps else "first_time"):
                        limited[b] if kind == "saturation" and b in limited else
                        falling[b] if kind == "wrap" and b in falling else first})
    for b, blk in sorted(blocks.items()):
        for kind in ("wrap", "saturation"):
            if isinstance(blk, dict) and blk.get("type") in OVF_UNCOUNTED[kind] and (b, kind) not in ev:
                unch.setdefault(b, []).append("a %s block can warn of a %s the engine does not count (recorded); "
                                              "whether Simulink warns is not evaluated"
                                              % (blk.get("type"), "wrap" if kind == "wrap" else "saturation"))
    for (b, wid), (key, first) in sorted(casts.items()):
        same = [e for e in exp if (e["block"], e["id"]) == (b, wid)]
        if not same:
            exp.append({"block": b, "id": wid, "when": "run", key: first})
        elif Fraction(str(first)) < Fraction(str(same[0][key])):   # one entry per block and id, the earliest event
            same[0][key] = first
    for b in sorted(_same_output_table_rounded(req, blocks, ct, lines, res.get("parameter_quantization") or {})):
        unch.setdefault(b, []).append("a table value is rounded to the table's type; whether Simulink warns of a parameter "
                                      "precision loss is not evaluated")
    for b, why in (res["diagnostics"].get("not_counted") or {}).items():
        unch.setdefault(b, []).append(why + "; whether Simulink warns is not evaluated")
    old = {u.get("block"): u for u in sw.get("unchecked") or []}
    for b, v in unch.items():
        if b in old:
            old[b]["why"] = "; ".join([str(old[b].get("why"))] + v)
        else:
            old[b] = {"block": b, "why": "; ".join(v)}
    sw["expected"] = sorted(list(sw.get("expected") or []) + exp, key=lambda e: (str(e.get("block")), str(e.get("id"))))
    sw["unchecked"] = sorted(old.values(), key=lambda u: str(u.get("block")))
    sw["overflow_evaluated"] = not res["diagnostics"].get("not_counted")
    return res


def _explicit_clock_count(req):
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    blocks = blocks if isinstance(blocks, dict) else {}
    return len({str(b.get("SampleTime")).strip() for b in blocks.values() if isinstance(b, dict)
                and str(b.get("SampleTime", "-1")).strip() not in ("-1", "", "inf", "Inf")})


def _float_reason_text(req, design, where, message):
    """review T334 #3: the float path is taken for the whole design when any source is floating-point (a separate
    double Constant too); its generic refusal named a block as if its own signals were floating-point. State the
    design's own condition instead."""
    import fxfloatsim
    bn_ = str(where or "").split(".")[-1]
    blocks = (design or {}).get("blocks") if isinstance(design, dict) else None
    if not (isinstance(blocks, dict) and bn_ in blocks and isinstance(blocks[bn_], dict) and
            str(message).startswith("%s with floating-point signals is not recorded" % blocks[bn_].get("type"))):
        return message
    srcs_ = sorted(k_ for k_, b_ in blocks.items() if isinstance(b_, dict) and
                   fxfloatsim.looks_float({}, {"blocks": {k_: b_}}))
    fin_ = sorted(k_ for k_, v_ in (req.get("inputs") or {}).items()
                  if isinstance(v_, dict) and v_.get("type") in ("single", "double")) \
        if isinstance(req.get("inputs"), dict) else []
    return ("%s %s on the floating-point path is not recorded; this design takes that path because of its "
            "floating-point %s" % (blocks[bn_].get("type"), bn_, "inputs " + ", ".join(fin_) if fin_ else
                                   "or default-typed blocks " + ", ".join(srcs_)))


def _handle_readings(req):
    try:
        return _handle(req)
    except G.GraphError as e:
        if e.code == "UNSUPPORTED":
            # a lookup table that automatic Outports resolve to double: asked only where every other path refused
            import fxlookup_exit
            exit_ = fxlookup_exit.answer(req, e)
            if exit_ is None:
                exit_ = fxlookup_exit.beside(req, e, _handle)
            if exit_ is not None:
                return _float_options(req, exit_)
        hw_ = req.get("hw") if isinstance(req, dict) else None
        mode_ = str((hw_ if isinstance(hw_, dict) else {}).get("SolverMode", "SingleTasking")).strip()
        if (e.code == "PORT_TYPE_INVALID" and "does not fit" in e.message and mode_ in ("Auto", "MultiTasking")
                and _explicit_clock_count(req) >= 2):
            # review T328 (native receipts V012_CLK3 / CLK4: c3_bli_242, c4_bli_289, c4_nei_155, c4_nei_224): in an
            # Auto / MultiTasking design on two or more explicit clocks native may stop first for an illegal rate
            # crossing (Simulink:DataTransfer:IllegalIPortRateTrans) rather than for the parameter overflow - which
            # error comes first is not established here: refused instead of claiming one
            raise G.GraphError("UNSUPPORTED_RATE", e.where, "this multirate design has a parameter that does not fit "
                               "its type and possibly an illegal rate crossing; which error Simulink reports first is "
                               "not recorded") from None
        # (a parameter one rule set's table does not list -- the engine's Prelookup dialog names the recorded one does not
        # take -- is a refusal of that rule set, not of the request)
        alt = _pl_other(req) if e.code == "UNSUPPORTED" or (e.code == "BAD_PARAM" and "unknown parameter" in
                                                             e.message) else None
        if alt is None:
            raise
        try:
            res = _handle(alt)
        except G.GraphError:
            raise e
        pl_ = {n for n, b in alt["design"]["blocks"].items() if isinstance(b, dict) and b.get("type") in (
            "PreLookup", "Interpolation_n-D", "Prelookup", "InterpolationUsingPrelookup")}
        if any(n.split("\x1d")[0] in pl_ for n in (res.get("ignored_parameters") or {})):
            # the other rule set took a parameter it does not use as ignored (PortDimensions,
            # InternalRulePriority on a Prelookup ...) -- Simulink refuses those; the first refusal stands
            raise e
        return res


def _input_dimensions(req, design):
    inferred = {}
    if isinstance(design, dict) and isinstance(design.get("blocks"), dict) and isinstance(req.get("inputs"), dict):
        # an Inport without PortDimensions fed as x[1] .. x[w] (w >= 2, nothing under x itself) is a vector input of
        # width w -- as Simulink takes a From Workspace's width from its data; a model read from .slx carries none
        keys = set(req["inputs"])
        blocks = None
        for n_, b in design["blocks"].items():
            if not isinstance(b, dict) or b.get("type") != "Inport" or "PortDimensions" in b or n_ in keys:
                continue
            w = 0
            while "%s[%d]" % (n_, w + 1) in keys:
                w += 1
            if w >= 2:
                blocks = blocks or dict(design["blocks"])
                blocks[n_] = dict(b, PortDimensions=str(w))
                inferred[n_] = w
        if blocks is not None:
            design = dict(design, blocks=blocks)
    return design, inferred


def _fold_patch(res, design, fv):
    """The answer of a folded design (fxfloatsim.fold_const_dtc): each folded Constant is reported as Simulink compiles
    it -- double, with its double value."""
    import fxfloatsim
    if not isinstance(res, dict) or res.get("status") != "ok":
        return res
    for n, v in fv.items():
        if n in (res.get("compiled_types") or {}):
            res["compiled_types"][n] = "double"
        o = (res.get("outputs") or {}).get(n)
        if isinstance(o, dict):
            k = len(o.get("ints") or [])
            res["outputs"][n] = {"type": "double", "vals": [v] * k, "hex": [fxfloatsim.bits(v, "double")] * k}
        if "OutDataTypeStr" not in design["blocks"][n]:
            res.setdefault("assumed_defaults", {}).setdefault(n, {})["OutDataTypeStr"] = \
                "Inherit: Inherit from 'Constant value'"
    res["double_constants_folded"] = sorted(fv)
    return res


def _short_integer_run(d, nsteps):
    """A helper launch costs more than a few hundred simple scalar operations.
    Use the paired Python kernels from the same compile. Only ordinary fixed
    casts, products, sums and unit delays, without runtime diagnostics.
    """
    if (nsteps > 128 or nsteps * len(d.slots) > 768 or d.hdl_info or
            not d.vm_ok or not d.vm_fast or d.vm_wide or d.runtime_diag):
        return False
    for n in d.names:
        bt = d.btype[n]
        if d.otype[n] == G.BOOL or bt not in ("Inport", "Outport", "UnitDelay", "Gain",
                                             "Product", "DataTypeConversion", "Sum"):
            return False
        if bt in ("Sum", "Product") and len(d.src[n]) != 2:
            return False
        if bt == "Product" and str(d.params[n]["Inputs"]).strip() not in ("2", "**"):
            return False
    return True


_SHORT = 0   # Enabled for the primary CLI simulation and its optional overflow check.
SHORT = 1500
# (kinds with run-time rules of their own keep the road they had)
_NOT_SHORT = re.compile("Lookup|Prelookup|Interpolation|Integrator|Counter|HDL|NCO|RAM")


def _short_run(d, nsteps):
    """Keep the selected engine for any plan that can stop at run time.
    C and Python can identify the same failure with different messages.
    """
    return (nsteps * len(d.slots) <= _SHORT and not d.hdl_info and not d.runtime_diag
            and not any(map(_NOT_SHORT.search, set(d.btype.values()))))


# say.beside asks every short design a second time, with its overflow events counted. The counting run gives the same words, so it is made first and once:
# AHEAD[0] is on while main() works out an answer that say.beside will look at, MADE holds the counted replies of this request, by what was asked.
AHEAD = [False]
MADE = []
_ASKED = ("design", "inputs", "hw", "nsteps", "stop_time")


def _asked(req):
    return {k: req[k] for k in _ASKED if k in req}


def _apart(out):
    """a reply of its own: what a later step writes into one does not show in the other"""
    out = {k: dict(v) if isinstance(v, dict) else list(v) if isinstance(v, list) else v for k, v in out.items()}
    out["outputs"] = {n: dict(v) for n, v in out["outputs"].items()}
    if "simulink_warnings" in out:
        out["simulink_warnings"] = {k: [dict(w) if isinstance(w, dict) else w for w in v] if isinstance(v, list) else v for k, v in out["simulink_warnings"].items()}
    return out


def _handle(req):
    if MADE and isinstance(req, dict) and req.get("diagnostics") == "optional" and not set(req) - set(_ASKED) - {"diagnostics"}:
        mine = _asked(req)
        for asked, made in MADE:
            if asked == mine:
                return _apart(made)
    if not AHEAD[0] or not isinstance(req, dict) or set(req) - set(_ASKED) - {"detail"}:
        return _handle_plain(req)
    asked = _asked(req)
    out = _handle_plain(req)
    if "metrics" in out and "schedule" not in out and "diagnostics" not in out:   # (the road of floating-point signals: it counts nothing, asked or not)
        MADE.append((asked, _apart(out)))
    return out


def _handle_plain(req, ahead=True):
    if not isinstance(req, dict):
        raise G.GraphError("BAD_JSON", "stdin", "request must be a JSON object")
    if req.get("catalogue") is True:   # machine-readable block catalogue
        G.check_request_fields(req, ("catalogue",))
        return {"status": "ok", "blocks": G.catalogue(),
                "note": "parameter names as accepted in design JSON; defaults = the value of a parameter left out; "
                        "required = no default; must_write = left out, the library default is refused"}
    G.check_request_fields(req, G.REQUEST_FIELDS)
    t0 = time.monotonic()
    design = req.get("design")
    if not parameter_door.trusted():
        # user JSON may not carry reserved names, internal parameters or internal block types;
        # fxopt's own re-simulation of its lowered / scalarised solution is the one trusted caller
        G.check_user_design(design)
    if isinstance(design, dict):
        design = G.rewrite_const_values(design)
        req = dict(req, design=design)
    step_refusal = receipt = None
    if isinstance(design, dict) and isinstance(design.get("blocks"), dict):
        import fxreceipts
        design, receipt, step_refusal = fxreceipts.prepare(req, design)
        req = dict(req, design=design)
    import fxhdl as _fxh_dl
    # Direct Lookup 'Error': the run's index data checked at entry (stops like Simulink, else answered)
    design = _fxh_dl.dlut_entry(req, design)
    float_reason = []
    inferred = {}
    if isinstance(design, dict) and isinstance(design.get("blocks"), dict):
        req = dict(req, design=design)
        # Read-back constraints on root data sources apply before dispatch to
        # floating, vector or HDL engines, which may rename or lower the ports.
        for constraint in design.get("port_types") or []:
            if not isinstance(constraint, dict) or not isinstance(constraint.get("block"), str):
                continue
            port = constraint["block"]
            block = design["blocks"].get(port)
            if not isinstance(block, dict) or block.get("type") != "Inport":
                continue
            inputs = req.get("inputs")
            if not isinstance(inputs, dict):
                continue
            records = [inputs[port]] if port in inputs else [
                row for key, row in inputs.items() if key.startswith(port + "[") and
                key.endswith("]") and key[len(port)+1:-1].isdecimal()]
            for record in records:
                if not isinstance(record, dict):
                    continue
                dtype = record.get("type", record)
                actual = tuple(dtype.get(k) for k in ("s", "wl", "fl")) if isinstance(dtype, dict) else dtype
                declared = constraint.get("type")
                want = G._parse_fixdt(declared) if isinstance(declared, str) else None
                if want is None and isinstance(declared, str) and G.TYPE_SLOPE_RE.fullmatch(declared):
                    want = G._binary_slope_type(declared)
                    if want is None:
                        raise G.GraphError("UNSUPPORTED", str(constraint.get("where", port)),
                                           "Root input constraint requires slope/bias scaling outside "
                                           "the binary-point input format")
                if want is None and declared != "boolean":
                    continue  # other subsystem constraints are checked at compile time
                if actual != (want or "boolean"):
                    raise G.GraphError("TYPE_MISMATCH", str(constraint.get("where", port)),
                                       "Input %s must match the declared port type %s." % (port, declared))
        # floating-point signals: designs inside the recorded domain run on the float
        # path (Python only); everything else goes on to the fixed-point engine as before
        design, inferred = _input_dimensions(req, design)
        import fxfloat as dispatch
        import fxconst
        design = fxconst.singles(design)
        for k_, v_ in (req.get("inputs") or {}).items() if isinstance(req.get("inputs"), dict) else ():
            if isinstance(v_, dict) and v_.get("type") in ("single", "double") and isinstance(v_.get("hex"), list):
                want_ = 8 if v_["type"] == "single" else 16
                if any(not isinstance(h_, str) or len(h_) != want_ for h_ in v_["hex"]):
                    raise G.GraphError("BAD_INPUT", "inputs.%s.hex" % k_, "%s samples are %d hex digits each"
                                       % (v_["type"], want_))
        _element_lengths(req, design)
        if dispatch.looks_float(req, design):
            import fxfloatsim
            try:
                float_design = fxfloatsim.elementwise_design(req, design)
                # lab1 inc7 (isolated candidate): "optional" diagnostics are not a field the floating-point path
                # takes; it sees the request exactly as without the key (its C plan refuses any diagnostics key)
                freq_ = {k_: v_ for k_, v_ in req.items() if not (k_ == "diagnostics" and v_ == "optional")}
                fr = fxfloatsim.handle(freq_, float_design, G.fc._asic(req.get("hw")), float_reason, receipt=receipt)
            except fxfloatsim.FloatError as e:
                msg_ = _float_reason_text(req, design, e.where, e.message)
                raise G.GraphError(e.code, e.where or "design", msg_)
            if fr is not None:
                if receipt == "dcsum":
                    fxfloatsim.dcsum_report(req, fr)
                if step_refusal is not None and not any(
                        isinstance(b_, dict) and b_.get("type") == "DiscreteIntegrator"
                        for b_ in float_design.get("blocks", {}).values()):
                    raise step_refusal
                if inferred:
                    fr["inferred_port_dimensions"] = inferred
                return _float_options(req, fr)
            # recordings of a default (double) Constant into recorded Data Type Conversions only -- folded into a
            # fixed-point Constant of the converted value, then simulated as usual
            low_, fv_ = fxfloatsim.fold_const_dtc(req, design, G.fc._asic(req.get("hw")))
            if isinstance(fv_, dict):
                return _fold_patch(_handle(dict(req, design=low_)), design, fv_)
    if step_refusal is not None:
        raise step_refusal   # the fixed-point path: the step must be the design's base period
    design = _fxh_dl.expand_dlut_column(design)   # a fixed-point Column Direct Lookup: a Mux of row lookups
    design = G.rule_forms(design)
    if isinstance(design, dict):
        import block_lowering
        block_lowering.check_type_givers(design)
        block_lowering.check_constant_times(design, req.get("hw"))
    import fxvector
    if isinstance(design, dict) and isinstance(design.get("blocks"), dict) and \
            not parameter_door.trusted():
        fxvector.check_ports(design)
        _bl = design["blocks"]
        for n_, b_ in _bl.items():
            if isinstance(b_, dict) and b_.get("type") == "BusAssignment" and "SampleTime" in b_:
                # Bus Assignment has no SampleTime (Simulink set_param: ParamUnknown); it was ignored
                raise G.GraphError("BAD_PARAM", "design.blocks.%s.SampleTime" % n_, "Bus Assignment has no parameter "
                                   "SampleTime (Simulink rejects it); it inherits its rate")
        if any(isinstance(b_, dict) and b_.get("type") == "BusAssignment" for b_ in _bl.values()) and any(
                isinstance(b_, dict) and (b_.get("type") in G.MR_BLOCKS or str(b_.get("SampleTime", "-1")).strip()
                                          not in ("-1", "1", "", "[1 0]", "[1,0]")) for b_ in _bl.values()):
            # an assigned signal at another period than the element it replaces stops Simulink
            # (BusComp_SampleTimeError); Bus Assignment was recorded single-rate only
            raise G.GraphError("UNSUPPORTED", "design.blocks." + sorted(n_ for n_, b_ in _bl.items() if isinstance(
                b_, dict) and b_.get("type") == "BusAssignment")[0], "a Bus Assignment in a design with more than one "
                               "rate: an assigned signal at another period stops Simulink (BusComp_SampleTimeError); "
                               "Bus Assignment was recorded single-rate only")
        import fxhdl as _fxh
        _fxh.complex_consumer_check(design)
    _vinfo = None
    if isinstance(design, dict) and isinstance(design.get("blocks"), dict) and (fxvector.has_vectors(design) or (
            fxvector.vec_const_outport(design) is not None and not G.fc._asic(req.get("hw")))):
        # (the recorded vector Constant into the one Outport, host: one Constant per element)
        import fxhdl as _fxhdl
        _fxhdl.complex_mix_check(design)   # recordings (before the vector pass)
        design, _vinfo = fxvector.scalarise(design)   # vector signals: element k of block B is "B[k]"
    d = G.Design(design, req.get("hw"))
    types, ints, n = _inputs(req, d)
    if _vinfo and any(b.get("type") == "Abs" and b.get("OutDataTypeStr") == G.fc._INHERIT_RULE
                      for b in design["blocks"].values()):
        by_port = {}
        for name, signal_type in types.items():
            source = _vinfo["element"].get(name, (name,))[0]
            if source in by_port and signal_type != by_port[source]:
                raise G.GraphError("TYPE_MISMATCH", "inputs." + source, "Vector elements must have the same data type")
            by_port[source] = signal_type
    nsteps = req.get("nsteps", n)
    if nsteps is None and "stop_time" in req:
        # recorded / recordings (a counter -> Downsample, no Inport): the request was told to give nsteps here and
        # stop_time by the multirate branch -- a design without Inports could not run at all. With stop_time the
        # multirate branch decides; a single-rate design is told to use nsteps there
        nsteps = 1
    if nsteps is None:
        raise G.GraphError("MISSING_FIELD", "nsteps", "nsteps is required when the design has no Inport (stop_time for "
                           "a multirate design)")
    if not isinstance(nsteps, int) or isinstance(nsteps, bool) or not (1 <= nsteps <= G.MAX_STEPS):
        raise G.GraphError("LIMIT_EXCEEDED", "nsteps", "1..%d steps" % G.MAX_STEPS)
    if n is not None and nsteps > n:
        raise G.GraphError("BAD_INPUT", "nsteps", "nsteps exceeds the input length %d" % n)
    # count the expanded slots (Discrete FIR taps, Delay(N) stages, helper slots), not only the blocks
    if nsteps * len(d.slots) > MAX_WORK:
        raise G.GraphError("LIMIT_EXCEEDED", "nsteps", "steps x expanded slots (%d) exceeds %d (FXGRAPH_MAX_WORK)"
                           % (len(d.slots), MAX_WORK))
    d.allow_runtime_diag = True   # a Multiport Switch that stops Simulink stops this run too
    d.slope_ok = True   # a non-binary integrator slope is answered here, with its slope
    try:
        d.compile(types)
    except G.GraphError as e:
        if float_reason and e.code == "UNSUPPORTED" and (
                "output type (the library default" in e.message or
                (float_reason[0] == e.where and float_reason[1].startswith("Fixed-to-double conversion"))):
            where, message = float_reason[:2]
            message = _float_reason_text(req, design, where, message)
            code = float_reason[2] if len(float_reason) > 2 else "UNSUPPORTED"
            raise G.GraphError(code or "UNSUPPORTED", where or e.where, message) from e
        raise
    want = req.get("outputs", "outports")
    # the hidden Outports of Assertion blocks (engine/block_lowering.py) are internal: their failures are reported in
    # assertion_failures, not as outputs
    user_outs = [x for x in d.outports if not x.startswith("\x1d")]
    if want == "outports":
        rec = user_outs
    elif want == "all":
        # recordings: internal blocks of a lowering (names with reserved characters, e.g. "\x1dDe1/d1") are
        # not the model's own and are not listed
        rec = [x for x in d.names if d.btype[x] != "Outport" and not any(ch in x for ch in G.RESERVED_CHARS)] + \
            user_outs
    elif isinstance(want, list) and all(isinstance(x, str) for x in want):
        for x in want:
            if x not in d.btype:
                els = [y for y in d.btype if y.startswith(x + "[") and y[len(x) + 1:-1].isdigit() and y.endswith("]")]
                if els:
                    # a review: a block with a vector output (a Column Direct Lookup Table, a vector Gain) is
                    # recorded element by element, as outputs "all" lists it
                    raise G.GraphError("BAD_PARAM", "outputs", "block %r has a vector output: name its elements "
                                       "%r .. %r" % (x, x + "[1]", "%s[%d]" % (x, len(els))))
                raise G.GraphError("BAD_PARAM", "outputs", "unknown block %r" % x)
        rec = want
    else:
        raise G.GraphError("BAD_PARAM", "outputs", "outports, all, or a list of block names")
    diag_on = req.get("diagnostics", False)
    if diag_on == "optional":   # lab1 T401-MAC-345 (isolated candidate): this single-rate path computes them
        diag_on = True
    if not isinstance(diag_on, bool):
        raise G.GraphError("BAD_PARAM", "diagnostics", "true, false or \"optional\"")
    cost_on = req.get("cost", False)
    if not isinstance(cost_on, bool):
        raise G.GraphError("BAD_PARAM", "cost", "true or false")
    if not d.multirate:
        # (a rate-changing block that changes nothing: the written periods are the design's)
        G.fixed_step_check(req.get("hw"), (req.get("design") or {}).get("blocks"), rate_blocks="check",
                           lines=(req.get("design") or {}).get("lines"))
    if d.multirate:
        if cost_on:
            raise G.GraphError("UNSUPPORTED", "cost", "the cost report is for single-rate designs only (fxopt's "
                               "baseline.hwbits costs a multirate design as given)")
        return _handle_multirate(req, d, ints, n, rec, t0, _vinfo, design, types)
    if "stop_time" in req:
        raise G.GraphError("BAD_PARAM", "stop_time", "only for multirate designs (use nsteps)")
    eng = req.get("engine", "auto")
    if eng not in ("auto", "c", "python"):
        raise G.GraphError("BAD_PARAM", "engine", "auto, c or python")
    # recorded item 0: diagnostics on the C core wherever the design runs there -- equal
    # to the Python reference on every design of the lane corpora (the regression check: 2,893 designs, outputs,
    # compiled types and every diagnostics field); engine python keeps the reference
    use_c = eng != "python" and d.vm_ok and os.path.exists(G.CORE)
    if use_c and eng == "auto" and not diag_on and _short_integer_run(d, nsteps):
        use_c = False
    if use_c and eng == "auto" and _SHORT and MAX_WORK >= 300_000_000 and req.get("diagnostics", False) in (False, "optional") and _short_run(d, nsteps):
        use_c = False
    nco_plan = None
    if eng == "c" and not use_c and os.path.exists(G.CORE) and any(
            b.get("type") == "HDLNCO" for b in design["blocks"].values()):
        import fxnco_c
        nco_plan = fxnco_c.plan(req, types, ints, rec, nsteps)
        use_c = nco_plan is not None
    if eng == "c" and not use_c:
        # recordings (the error reporting contract): the cause and the block, one at a time -- the first block that
        # keeps the design off the C core (the diagnostic uses "> 126-bit intermediates" for the width cause)
        if not os.path.exists(G.CORE):
            raise G.GraphError("UNSUPPORTED_WIDTH", "engine", "the C core is not built: run sh engine/build.sh once")
        vw = getattr(d, "vm_why", None)
        if vw and not any(ch in vw[0] for ch in G.RESERVED_CHARS):
            raise G.GraphError("UNSUPPORTED_WIDTH", "design.blocks." + vw[0], "engine c: block %s: %s; use engine "
                               "auto or python" % (vw[0], G.Design.VM_WHY.get(vw[1], vw[1])))
        if vw:   # an internal block of a lowering: named by the user's block it belongs to
            # an internal name either follows its block ("B\x1dprev") or leads with the marker ("\x1eB/d1", recorded)
            own = vw[0].split("\x1d")[0].split("\x1e")[0].split("\x1f")[0].split("[")[0] or \
                vw[0].lstrip("".join(G.RESERVED_CHARS)).split("/")[0].split("\x1d")[0].split("[")[0]
            raise G.GraphError("UNSUPPORTED_WIDTH", "design.blocks." + own, "engine c: block %s (its internal "
                               "part): %s; use engine auto or python" % (own, G.Design.VM_WHY.get(vw[1], vw[1])))
        raise G.GraphError("UNSUPPORTED_WIDTH", "engine", "engine c: this design runs on the Python path only; "
                           "use engine auto or python")
    d.c_only = eng == "c"
    if use_c and diag_on and nco_plan is None:
        # the same work limit on the slots the C run really gets: its diagnostics add some (engine auto does not
        # change to the Python path for it: the request states a run that is over the limit)
        added = G.diagnostic_slots(d)
        if added and nsteps * (len(d.slots) + added) > MAX_WORK and req.get("diagnostics") == "optional":
            diag_on = False   # not asked for by the user: answered without them (overflow_evaluated stays false)
        elif added and nsteps * (len(d.slots) + added) > MAX_WORK:
            raise G.GraphError("LIMIT_EXCEEDED", "nsteps", "steps x expanded slots (%d, %d of them for the diagnostics "
                               "on the C core) exceeds %d (FXGRAPH_MAX_WORK)" % (len(d.slots) + added, added, MAX_WORK))
    t1 = time.monotonic()
    diag = early = None
    watch = _mps_ctrl_watch(d)
    rec_user, rec = rec, list(rec) + [x for x in dict.fromkeys(watch.values()) if x not in rec]
    if ahead and AHEAD[0] and not diag_on and nco_plan is None and not set(req) - set(_ASKED) - {"detail"}:
        early = _counted(req, d, ints, nsteps, rec)
        if early is None:   # (the counting run stopped or went another way: the design is worked out from its beginning, as if it had not been tried)
            return _handle_plain(req, False)
    if early:
        logs = early[0]
    elif nco_plan is not None:
        logs = fxnco_c.run(nco_plan, TIMEOUT_S)
    elif use_c and diag_on:
        logs, diag = d.run_diagnostics_c(ints, nsteps, rec, TIMEOUT_S)
        # (as on the Python path: a lowering's internal blocks reported under the user's block)
        diag = _fold_internal_blocks(d, diag, (req.get("design") or {}).get("blocks") or {})
    elif use_c:
        logs, _ = G.run_fast(d, ints, nsteps, rec, TIMEOUT_S)
    elif diag_on:
        logs, diag = d.run_diagnostics(ints, nsteps, rec)
        diag = _fold_internal_blocks(d, diag, (req.get("design") or {}).get("blocks") or {})
    else:
        logs = d.run(ints, nsteps, rec)
    t2 = time.monotonic()
    ctrl_logs = {x: logs[x] for x in watch.values()}
    rec = rec_user
    out = {"status": "ok",
           "compiled_types": _compiled_types(d, _vinfo),
           "compiled_port_types": _compiled_port_types(d, req.get("design"), _compiled_types(d, _vinfo)),
           # accepted Simulink parameters without effect here: check them if one was meant to matter
           "ignored_parameters": {x: v for x, v in sorted(d.ignored_params.items()) if v},
           # the parameters each block left out and the values assumed (Simulink library defaults for JSON designs)
           "assumed_defaults": _assumed(d, req),   # the model's own blocks only
           # the error reporting contract: parameters not used as written (rounded to their type, or saturated; Simulink warns)
           "parameter_quantization": _pq(d, req),
           # the warnings Simulink gives on this design (recorded rules), and shapes not yet recorded
           "simulink_warnings": _user_warnings(_sim_warnings(d, ctrl_logs), req),
           "accumulator_types": {x: "fixdt(%d,%d,%d)" % t for x, t in sorted(getattr(d, "acc_types", {}).items())
                                 if not any(ch in x for ch in G.RESERVED_CHARS)   # never a lowering's internal block
                                 and ((req.get("design") or {}).get("blocks", {}).get(x) or {}).get("type", "Sum") == "Sum"},
           # a Discrete FIR's types inside the block
           # (one coefficient: the accumulator is not used and there are no states)
           "internal_types": {x: {k_: v_ for k_, v_ in zip(("coefficient", "product", "accumulator", "state"),
                                                         ("fixdt(%d,%d,%d)" % tuple(t) for t in ts))
                                  if len(d.param_record(x).coefs) > 1 or k_ in ("coefficient", "product")}
                              for x, ts in sorted(getattr(d, "fir_types", {}).items())
                              if not any(ch in x for ch in G.RESERVED_CHARS)},
           "schedule": _user_schedule(d, req),
           "outputs": _with_period({x: _value(d, x, logs[x]) for x in rec}, req),
           "metrics": {"nsteps": nsteps, "nblocks": _nblocks(d, req), "engine": "c" if use_c and not getattr(d, "c_fallback", False) else "python"},
           # the target the inheritance rules used
           # (passable back as "hw" unchanged; hw_default says it was not given -- recorded: a marker inside broke export)
           "hw": dict(req.get("hw") or {}) or {"ProdHWDeviceType": "Intel->x86-64 (Windows64)"},
           "hw_default": not req.get("hw"),
           "timing_ms": {"compile": round((t1 - t0) * 1e3, 3), "run": round((t2 - t1) * 1e3, 3)}}
    if getattr(d, "assert_events", None) is not None and (getattr(d, "hdl_info", None) or {}).get("assertions"):
        # Assertion blocks that do not stop the run (StopWhenAssertionFail off): the steps whose input was zero, as
        # often as Simulink warns
        out["assertion_failures"] = {x: v for x, v in sorted(d.assert_events.items())}
    if inferred:
        out["inferred_port_dimensions"] = inferred   # Inport widths taken from the input data (see handle)
    if cost_on:
        out["cost"] = design_cost(d)
        bare = {n: "a %s block: %s" % (b.get("type"), "its inside is not estimated" if "Lookup" not in str(b.get("type")) else
                                       "hw_estimate does not count it") for n, b in
                ((req.get("design") or {}).get("blocks") or {}).items() if isinstance(b, dict) and b.get("type") in (
                    "Lookup1D", "Lookup2D", "LookupND", "DirectLookupND", "PreLookup", "Interpolation_n-D", "DiscreteFilter",
                    "DiscreteTransferFcn", "BiquadFilter", "MATLABFunction", "Sqrt", "Trigonometry", "Math")}
        if bare:   # the figures leave these out; a 0 is not an estimate
            out["cost"]["not_estimated"] = bare
    if early:
        made = _apart(out)
        _events(req, d, made, early[1][0])
        made["metrics"]["engine"] = early[2]
        MADE.append((_asked(req), made))
    if diag is not None:
        _events(req, d, out, diag)
    return out


def _counted(req, d, ints, nsteps, rec):
    """(logs, (events,), engine) of the run that say.beside asks for, made in the place of the plain one; None where it does not end as the plain one would"""
    from say import WORK
    if nsteps * len((req.get("design") or {}).get("blocks") or ()) > WORK:
        return ()
    use_c = d.vm_ok and os.path.exists(G.CORE)
    if use_c and _SHORT and MAX_WORK >= 300_000_000 and _short_run(d, nsteps):
        use_c = False
    if use_c:
        added = G.diagnostic_slots(d)
        if added and nsteps * (len(d.slots) + added) > MAX_WORK:
            return ()
    try:
        logs, diag = d.run_diagnostics_c(ints, nsteps, rec, TIMEOUT_S) if use_c else d.run_diagnostics(ints, nsteps, rec)
    except _Timeout:
        raise
    except Exception:   # (whatever it is, the plain run says it, or does not have it)
        return None
    if getattr(d, "c_fallback", False):
        return None
    return logs, (_fold_internal_blocks(d, diag, (req.get("design") or {}).get("blocks") or {}),), "c" if use_c else "python"


def _events(req, d, out, diag):
    """the overflow events of a run, written into its reply"""
    if diag is not None:
        # events at the same step are ordered as the blocks execute (Simulink names the first
        # block to overflow in its execution order), not by name
        rank = d.tie_rank() if hasattr(d, "tie_rank") else {x: i for i, x in enumerate(getattr(d, "order", None) or ())}

        def rk(x):
            return rank.get(x, rank.get(str(x).split("[")[0], len(rank)))
        wr = sorted((x for x in diag if diag[x]["wraps"]), key=lambda x: (diag[x]["first_wrap_step"], rk(x), x))
        sa = sorted((x for x in diag if diag[x]["saturations"]), key=lambda x: (diag[x]["first_saturation_step"], rk(x),
                                                                                 x))
        out["diagnostics"] = {
            "summary": {"blocks_wrapped": wr, "blocks_saturated": sa,
                        "total_wraps": sum(diag[x]["wraps"] for x in diag),
                        "total_saturations": sum(diag[x]["saturations"] for x in diag),
                        "blocks_divided_by_zero": sorted(x for x in diag if diag[x]["divisions_by_zero"]),
                        "first_event": min(([diag[x]["first_wrap_step"], x, "wrap"] for x in wr) if not sa else
                                           [[diag[x]["first_wrap_step"], x, "wrap"] for x in wr] +
                                           [[diag[x]["first_saturation_step"], x, "saturation"] for x in sa],
                                           key=lambda e: (e[0], rk(e[1]), e[1]), default=None)},
            "definition": "an event = a value leaving the type of one of the block's quantisation points (its output, "
                          "accumulator, product or cast) at that step, then wrapped or saturated as the block "
                          "specifies (a Discrete-Time Integrator's state update at the step it was made); a block can count "
                          "several per step; a counter's designed wrap-around is not an event; "
                          "a division by zero (saturated by the dividend's sign) is counted apart; min / max = the block's output "
                          "over the run",
            "blocks": diag}
        left = not_counted(d, (req.get("design") or {}).get("blocks") or {})
        if left:
            out["diagnostics"]["not_counted"] = left
            out["diagnostics"]["summary"].update(total_wraps=None, total_saturations=None)


def _mr_c(spec, hw, types, ints, st, rec, per, d):
    """Multirate on the C core: the design lowered to the
    base step (engine/fxlower.py -- checked against the multirate recordings by the regression check), its inputs held between their
    hits, run by the C interpreter; each recorded block's carrier read at that block's own hit times. Returns
    {block: (times, values)} as fxmultirate.run, or None when the lowering or the C core does not take the design
    (the Python path then answers)."""
    import fxlower as LW
    from fractions import Fraction
    if spec is None or types is None or not os.path.exists(G.CORE) or os.environ.get("FXGRAPH_MR_PYTHON"):
        return None
    import fxmultirate as MR
    MR.precheck(d, ints, st)   # (the Python path's refusals first -- they raise, they are not fallen back from)
    try:
        low, info = LW.lower(spec, hw, types)
        dl = G.Design(low, hw)
        dl.compile({k: types[k] for k in dl.inports if k in types})
    except Exception:  # noqa: BLE001 -- a design the lowering does not take (recorded lowered blocks, refusals):
        return None    # the Python path answers it, as before
    if not dl.vm_ok or any(k not in ints for k in dl.inports):
        return None
    base, car = info["base"], info["carrier"]
    if any(x not in car or per.get(x) is None or car[x] not in dl.names for x in rec):
        return None   # (a block the lowering renamed or a constant: the Python path)
    st = MR.grid_stop(st, base)
    nsteps = int(st / base) + 1
    if nsteps * max(1, len(dl.slots)) > MAX_WORK:
        return None
    ins = LW.expand_inputs(info, {k: ints[k] for k in dl.inports}, nsteps)
    try:
        logs_c, _ns = G.run_fast(dl, ins, nsteps, sorted({car[x] for x in rec}))
    except G.GraphError:
        return None
    out = {}
    offs = getattr(d, "mr_offsets", {}) or {}
    for x in rec:
        P, o = Fraction(per[x]), Fraction(offs.get(x, 0) or 0)
        ts, t = [], o
        while t <= st:
            ts.append(t)
            t += P
        seq = logs_c.get(car[x])
        if seq is None or any(int(t_ / base) >= len(seq) or (t_ / base).denominator != 1 for t_ in ts):
            return None   # (a hit off the base grid or past the run: the Python path)
        out[x] = (ts, [seq[int(t_ / base)] for t_ in ts])
    return out


def _native_stamps(ts, period, offset, start=None):
    """The time stamps native logs for a port's hits: the k-th hit at fl(fl(o) + fl(k * fl(h))), h and o of the
    port's own sample time (LAB2-188, bit-exact on every logging path). Where the exact schedule already rounds to
    that double its exact value is kept; elsewhere (an offset grid, a slow port whose period is not an exact multiple
    of the base step) the stamp is the native double, written exactly. An irregular hit list is reported as it runs."""
    exact = [Fraction(t) for t in ts]
    if period is None or not exact:
        return [str(t) for t in ts]
    h, o = float(Fraction(period)), float(Fraction(offset or 0))
    if (float(exact[0]) != o if start is None else exact[0] != start) or any(exact[i] != exact[0] + i * (exact[1] - exact[0]) for i in range(2, len(exact))):
        return [str(t) for t in ts]
    out = []
    for k, t in enumerate(exact):
        native = o + k * h
        out.append(str(t) if float(t) == native else str(Fraction(native)))
    return out


def _handle_multirate(req, d, ints, n, rec, t0, vinfo=None, spec=None, types=None):
    """multirate designs run on the C core through the single-rate lowering when it takes them (_mr_c), else on
    the Python reference path (engine/fxmultirate.py). Inputs are samples at each Inport's own period; outputs carry
    their sample times (exact rationals as strings)."""
    import fxmultirate as MR
    from fractions import Fraction
    eng = req.get("engine", "auto")
    if eng not in ("auto", "c", "python"):
        raise G.GraphError("BAD_PARAM", "engine", "auto, c or python")
    if "nsteps" in req:
        raise G.GraphError("BAD_PARAM", "nsteps", "multirate designs take stop_time (seconds), not nsteps")
    per = MR.rates(d)
    G.fixed_step_check(req.get("hw"), (req.get("design") or {}).get("blocks"), periods=per)
    import fxhdl
    import fxdelayrate
    fxhdl.check_control_rates(fxdelayrate.rewrite(req.get("design") or {}, req.get("hw")), per, d.mr_offsets)
    if not parameter_door.trusted():
        import rate_shapes   # (several rates: the recorded shapes only)
        rate_shapes.check(req.get("design"), d, per)
    for n_, a_, b_ in (getattr(d, "hdl_info", None) or {}).get("equal_types") or []:
        # a Manual Switch runs at the fastest rate of BOTH inputs; its lowering keeps the selected signal at its own rate
        if n_ in ((req.get("design") or {}).get("blocks") or {}):
            pa_, pb_ = per.get(a_[0], "unknown"), per.get(b_[0], "unknown")
            oa_, ob_ = (d.mr_offsets.get(x_[0]) or 0 for x_ in (a_, b_))
            if None not in (pa_, pb_) and (pa_ != pb_ or oa_ != ob_ or "unknown" in (pa_, pb_)):
                raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n_, "a Manual Switch whose two inputs run at "
                                   "different sample times: not supported (Simulink runs it at the faster one); bring "
                                   "both inputs to one rate first with a Rate Transition block")
    for blocks_, where_ in getattr(d, "same_types", []):
        # recordings (the reviewer's Rate Transition variant on main): a Mux of signals at different rates is one
        # vector at the fastest rate in Simulink (the slow element held); a scalar lowering would keep each element
        # at its own rate -- silently wrong, refused
        ts_ = sorted({d.type_str(x) for x in blocks_ if x in getattr(d, "otype", {})})
        if len(ts_) > 1:
            # the mixed-type Mux check also applies to multirate designs (Simulink: InputPortDataTypeMismatch)
            raise G.GraphError("UNSUPPORTED", where_, "a Mux of signals with different data types (%s): Simulink "
                               "rejected every recorded case (InputPortDataTypeMismatch); convert the "
                               "inputs to one type first" % ", ".join(ts_))
        rs_ = {per.get(x) for x in blocks_ if per.get(x) is not None}   # constants join any rate
        if len(rs_) > 1:
            raise G.GraphError("UNSUPPORTED", where_, "Mux of signals at different sample times (%s) is not supported "
                               "(Simulink runs the vector at the fastest rate); bring the inputs to one rate first "
                               "with Rate Transition blocks" % ", ".join(sorted(str(r) for r in rs_)))
    st = req.get("stop_time")
    if st is None:
        if not d.inports:
            raise G.GraphError("MISSING_FIELD", "stop_time", "stop_time is required")
        st = min((len(ints[x]) - 1) * per[x] for x in d.inports)
    else:
        st = MR.stop_value(st)
    if getattr(d, "rt_base_step", None) is not None:
        MR.check_base_step_form(d, req.get("hw"), st, types)
    t1 = time.monotonic()
    diag = None
    engine_used = "python-multirate"
    if req.get("diagnostics") and not (req.get("diagnostics") == "optional" and eng == "c"):
        # (lab1 T401-MAC-345: "optional" on the C multirate path, which has no diagnostics, answers without them)
        # the error reporting contract for multirate designs: the same per-block events and ranges, first times in seconds
        # (counted at each block's own hits: the Python path; the lowered C run repeats held values)
        if eng == "c":
            raise G.GraphError("UNSUPPORTED", "engine", "multirate diagnostics are computed on the Python path only; "
                               "use engine auto or python")
        logs, diag = MR.run_diagnostics(d, ints, st, rec)
        diag = _fold_internal_blocks(d, diag, (req.get("design") or {}).get("blocks") or {})
    else:
        # SolverMode Auto (a previous version: an Upsample delays by one slow sample): recorded C lowering is the
        # SingleTasking timing, so an Auto design stays on the Python multirate path, which implements Auto
        auto_ = MR._sim_mode(d) == "Auto"   # MultiTasking simulates as Auto (it fell to the C core: wrong timing)
        # and where the lowering's timing differs: a rate block fed only by constants, or a block on its own slower clock
        # with a faster reader or a rate-changing block behind it (fxmultirate.lowering_differs, which fxopt asks too)
        auto_ = auto_ or MR.lowering_differs(d, per) is not None
        for n_ in d.names:
            # (lab1 WIN-577, MULTIRATE_BLIND_1 e00, e01) a faster reader sees such an output before its own first hit; the
            # initial value it gets there is not Simulink's
            in_ = [per[s_] for s_ in d.src[n_] if s_ is not None and per.get(s_) is not None]
            if d.btype.get(n_) == "RateTransition" and d.mr_offsets.get(n_, 0) and in_ and per[n_] > in_[0]:
                try:
                    zero_ = all(float(v_) == 0 for v_ in G.fc._vec(d.params[n_].get("InitialCondition", "0")))
                except (ValueError, TypeError):
                    zero_ = False
                if not zero_:
                    raise G.GraphError("UNSUPPORTED_RATE", "design.blocks." + n_, "a fast-to-slow Rate Transition with an "
                                       "offset of its own output and an initial condition other than 0 is not supported")
        logs = _mr_c(spec, req.get("hw"), types, ints, st, rec, per, d) if eng != "python" and not auto_ else None
        if logs is not None:
            engine_used = "c-lowered"
        elif eng == "c":
            raise G.GraphError("UNSUPPORTED", "engine", "this multirate design is not lowered to the C core (its "
                               "lowering or the core does not take it); it runs on the Python path: use engine auto")
        else:
            logs = MR.run(d, ints, st, rec)
    t2 = time.monotonic()
    outs = {}
    for x in rec:
        ts, vs = logs[x]
        o = _value(d, x, vs)
        # (G2, fxmultirate._decimal_offset_clocks: a clock scheduled on the decimal step is stamped and reported as
        # its own binary64 period and native offset)
        nat_ = (getattr(d, "mr_native_clock", None) or {}).get(per[x], per[x])
        off_ = (getattr(d, "mr_offsets", {}) or {}).get(x)
        o["t"] = _native_stamps(ts, nat_, (getattr(d, "mr_native_offset", None) or {}).get(off_, off_),
                                off_ if getattr(d, "mr_native_offset", None) else None)
        o["period"] = str(nat_) if per[x] is not None else "constant"
        if per[x] is not None and (nat_ != per[x] or off_ and
                                   (getattr(d, "mr_native_offset", None) or {}).get(off_, off_) != off_):
            # (also a clock whose period is its own double but whose offset is not: [0.4 0.25] on the step
            # fl(0.05) schedules 0.25 as 5 fl(0.05) and stamps fl(0.25) + k fl(0.4), V013_CLK1 b018)
            o["clock"] = "decimal"
        if getattr(d, "mr_offsets", {}).get(x):
            # an Inport [period offset] runs on the offset grid; the offset was dropped from the report
            o["offset"] = str((getattr(d, "mr_native_offset", None) or {}).get(d.mr_offsets[x], d.mr_offsets[x]))
        outs[x] = o
    left_ = not_counted(d, (req.get("design") or {}).get("blocks") or {}) if diag is not None else {}
    # recordings (recorded): the vector blocks the vector pass removed (a Tapped Delay in a slow domain) keep their
    # elements' type here too, as on the single-rate path (the export's check was left INCOMPLETE without it)
    return {"status": "ok", "compiled_types": _compiled_types(d, vinfo),
            "compiled_port_types": _compiled_port_types(d, req.get("design"), _compiled_types(d, vinfo)),
            "ignored_parameters": {x: v for x, v in sorted(d.ignored_params.items()) if v},
           # the parameters each block left out and the values assumed (Simulink library defaults for JSON designs)
           "assumed_defaults": _assumed(d, req),   # the model's own blocks only
            "parameter_quantization": _pq(d, req),
            "simulink_warnings": _user_warnings(_sim_warnings(d), req),
            "sample_times": {x: _ts_text(d, x, v) for x, v in sorted(per.items())},
            "schedule": _user_schedule(d, req), "outputs": outs,
            "metrics": {"stop_time": str(st), "nblocks": _nblocks(d, req), "engine": engine_used,
                        **({"rt_base_step": str(d.rt_base_step)} if getattr(d, "rt_base_step", None) is not None
                           else {}),
                        # (G2) decimal clocks without a common binary64 step: native's fundamental step
                        **({"decimal_clock_base": str(d.mr_decimal_base), "decimal_offset_clock": True}
                           if getattr(d, "mr_decimal_base", None) is not None else {})},
            # the target the inheritance rules used, as on the single-rate path
            "hw": dict(req.get("hw") or {}) or {"ProdHWDeviceType": "Intel->x86-64 (Windows64)"},
            "hw_default": not req.get("hw"),
            "timing_ms": {"compile": round((t1 - t0) * 1e3, 3), "run": round((t2 - t1) * 1e3, 3)},
            **({"diagnostics": _totals_unknown(left_, _mr_diag(diag, sorted(d.tie_rank(), key=d.tie_rank().get) if hasattr(d, "tie_rank")
                                       else getattr(d, "order", None)),
                                )} if diag is not None else {})}


def _totals_unknown(left, dg):
    """dg with the blocks whose events are not counted named, and no totals beside them"""
    return dict(dg, not_counted=left, summary=dict(dg["summary"], total_wraps=None, total_saturations=None)) if left else dg


def not_counted(d, user_blocks):
    """{block: why} of the blocks whose overflow events are not counted: a MATLAB Function (its branches are all worked out,
    taken or not) and, with several rates, the blocks of a conditional subsystem."""
    def kept(n):   # one that runs as a whole in the interpreter: nothing in it is counted
        return any(d.btype.get(x) == "MLFn" and str(d.params[x].get("Owner")) == n for x in d.names)
    out = {n: "a MATLAB Function: overflow events inside its code are not counted; its output words are not affected"
           for n, b in user_blocks.items() if isinstance(b, dict) and b.get("type") == "MATLABFunction" and
           (kept(n) or re.search(r"\b(if|elseif|switch|while|for)\b|&&|[|][|]", str(b.get("Script", ""))))}
    if getattr(d, "multirate", False) and hasattr(d, "es_gated"):
        gated = d.es_gated()
        out.update({n: "inside a conditional subsystem in a design with several sample times: its overflow events are not "
                       "counted" for n in user_blocks if n in gated})
    return out


def _fold_internal_blocks(d, diag, user_blocks):
    """Diagnostics speak of the user's blocks only. A block the engine added while lowering a user block (an HDL
    Counter, RAM, FIFO, FIR or NCO, a MATLAB Function, a Bias, a reset Delay, a vector element copy -- its name
    starts with a reserved character) is folded into the user block it belongs to (the longest user block name it
    starts with): its wraps / saturations / divisions by zero are added there, the first steps are the earliest.
    The internal blocks of an HDL Counter or an HDL NCO are dropped instead: their counter / phase-accumulator wraps
    are the block's design, as a Counter Free-Running's wrap is not an event (
    the NCO mixer example reported 288 wraps in '\\x1dN/l/sum', an HDL Counter in its 'C/up' and 'C/down').
    So are the helpers of a counter another lowering made for itself -- a FIR Decimator's phase counter wrapping
    back to 0 once per decimation period is its design, not an overflow of the block. A Bit Reduce's internal blocks
    are dropped too: its output is one bit computed from the input's bit pattern (read as an unsigned integer of the
    same word, a reinterpretation of a negative input, not a value leaving a type), so it has no overflow."""
    from fractions import Fraction
    designed = ("HDLCounter", "HDLNCO", "BitReduce")
    users = sorted((u for u in user_blocks if u[:1] not in G.RESERVED_CHARS), key=len, reverse=True)

    subsystems = sorted({u.rsplit("/", 1)[0] for u in users if "/" in u}, key=len, reverse=True)

    def internal(x):
        return any(c in x for c in G.RESERVED_CHARS)

    btype = getattr(d, "btype", None) or {}

    def counter_helper(x):
        # an HDL Counter lowering: its register <c> (a Unit Delay) and its helpers '\x1d<c>/<part>', fed back through
        # '\x1d<c>/next'
        if not x.startswith("\x1d") or "/" not in x[1:]:
            return False
        c = x[1:].rsplit("/", 1)[0]
        return btype.get(c) == "UnitDelay" and ("\x1d" + c + "/next") in btype

    def owner(x):
        bare = x.lstrip("".join(G.RESERVED_CHARS))
        cut = min([bare.index(c) for c in G.RESERVED_CHARS if c in bare] + [len(bare)])
        for u in users:      # a Tapped Delay's element copies are named <block><reserved>d1/...
            if bare == u or bare.startswith(u + "/") or bare.startswith(u + "[") or bare[:cut] == u:
                return u
        for p_ in subsystems:   # an enabled subsystem's enable / reset helpers (<S>/es/...): the subsystem
            if bare.startswith(p_ + "/"):
                return p_
        return None
    left = not_counted(d, user_blocks)
    diag = {x: v for x, v in diag.items() if x not in left}   # no record at all, rather than a count of 0
    out = {x: dict(v) for x, v in diag.items() if not internal(x)}
    for x, v in diag.items():
        if not internal(x):
            continue
        u = owner(x)
        if u is None:
            if v.get("wraps") or v.get("saturations") or v.get("divisions_by_zero"):
                out[x.replace("\x1d", "/").replace("\x1e", "/").replace("\x1f", "/").lstrip("/")] = dict(v)
            continue
        if u in left or (user_blocks.get(u) or {}).get("type") in designed or counter_helper(x):
            continue
        e = out.setdefault(u, {"wraps": 0, "saturations": 0, "divisions_by_zero": 0})
        for k in ("wraps", "saturations", "divisions_by_zero") + tuple(k for k in ("fraction_limited",
                                                                                 "falling_term_wrapped") if k in v):
            e[k] = e.get(k, 0) + v.get(k, 0)
        for k in [k for k in v if k.startswith("first_")]:
            if v[k] is not None and (e.get(k) is None or Fraction(str(v[k])) < Fraction(str(e[k]))):
                e[k] = v[k]
            e.setdefault(k, v[k])
    return out


def _mr_diag(diag, order=None):
    """Multirate diagnostics in the single-rate layout, event times in seconds (exact rationals as strings)."""
    from fractions import Fraction

    def tk(x, kind):
        return Fraction(diag[x]["first_%s_time" % kind])
    rank = {x: i for i, x in enumerate(order or ())}   # ties in execution order

    def rk(x):
        return rank.get(x, rank.get(str(x).split("[")[0], len(rank)))
    wr = sorted((x for x in diag if diag[x]["wraps"]), key=lambda x: (tk(x, "wrap"), rk(x), x))
    sa = sorted((x for x in diag if diag[x]["saturations"]), key=lambda x: (tk(x, "saturation"), rk(x), x))
    ev = [[diag[x]["first_wrap_time"], x, "wrap"] for x in wr] + \
        [[diag[x]["first_saturation_time"], x, "saturation"] for x in sa]
    return {"summary": {"blocks_wrapped": wr, "blocks_saturated": sa,
                        "total_wraps": sum(diag[x]["wraps"] for x in diag),
                        "total_saturations": sum(diag[x]["saturations"] for x in diag),
                        "blocks_divided_by_zero": sorted(x for x in diag if diag[x]["divisions_by_zero"]),
                        "first_event": min(ev, key=lambda e: (Fraction(e[0]), rk(e[1]), e[1])) if ev else None},
            "definition": "as for single-rate designs (an event = a value leaving the type of one of the block's "
                          "quantisation points, then wrapped or saturated as the block specifies), with first times in "
                          "seconds; a CIC filter's integrator and section wraps are its design, not events; min / max = "
                          "the block's output over the run",
            "blocks": {x: v for x, v in sorted(diag.items()) if not any(ch in x for ch in G.RESERVED_CHARS)}}


def _float_options(req, fr):
    """A review: the floating-point path records its Outports only and computes no overflow diagnostics and no
    cost; a request asking for them is refused with that reason instead of answered without them."""
    if not isinstance(fr, dict) or fr.get("status") != "ok":
        return fr
    for k in ("diagnostics", "cost"):
        if k == "diagnostics" and "diagnostics" in fr:
            continue   # computed for this design (fxfloatsim.dcsum_report)
        if k == "diagnostics" and req.get(k) == "optional":
            # lab1 T401-MAC-345 (isolated candidate): "optional" asks for diagnostics only where the path computes
            # them; this path does not, so the design is answered once without them (overflow_evaluated stays false)
            continue
        if not isinstance(req.get(k, False), bool):
            raise G.GraphError("BAD_PARAM", k, "true or false")
        if req.get(k, False) is True:
            raise G.GraphError("UNSUPPORTED", k, "this design runs on the floating-point path, which does not compute "
                               "%s; send it without \"%s\"" % ("overflow diagnostics" if k == "diagnostics" else
                                                                "the cost report", k))
    want = req.get("outputs", "outports")
    outs = fr.get("outputs") or {}
    if want == "outports":
        return fr
    if isinstance(want, list) and want and all(isinstance(x, str) for x in want):
        miss = [x for x in want if x not in outs]
        if not miss:
            fr["outputs"] = {x: outs[x] for x in outs if x in want}
            return fr
        raise G.GraphError("UNSUPPORTED", "outputs", "%r is unavailable as an output key on this floating-point path. "
                           "Select from %s, or use outputs 'outports'." % (miss[0], ", ".join(sorted(outs))))
    if want == "all":
        raise G.GraphError("UNSUPPORTED", "outputs", "this design runs on the floating-point path, which records its "
                           "Outports only; use outputs \"outports\"")
    raise G.GraphError("BAD_PARAM", "outputs", "outports, all, or a list of block names")


def _pq(d, req=None):
    """The model's own blocks' parameter notes (fxgraph_lib._param_note), keyed by the parameter's location. A Tapped
    Delay's stages (vector pass: Unit Delays <name>\x1dd<k>) report on its vinit, element j of a
    vector vinit as vinit[j]."""
    import re
    ub = ((req or {}).get("design") or {}).get("blocks") if isinstance(req, dict) else None
    ub = ub if isinstance(ub, dict) else {}
    out = {}
    for k, v in sorted((getattr(d, "param_notes", None) or {}).items()):
        m_ = re.match(r"design\.blocks\.(.+)\.(\w+)$", k)
        if m_ and m_.group(1) not in ub and _owner(m_.group(1)) in ub and \
                (any(ch in m_.group(1) for ch in G.RESERVED_CHARS) or re.match(r"[^\x1d\x1e\x1f]+\[\d+\]$",
                                                                               m_.group(1))) and \
                not re.match(r"[^\x1d\x1e\x1f]+\x1dd\d+$", m_.group(1)):
            # a note of a lowered
            # copy -- element k of a vector / matrix block (B[k]: Gain, Constant, Unit Delay ...), a Gain Matrix
            # product (\x1dB/gI_J), a complex Gain's real / imaginary part (\x1dB/re) -- was dropped or reported
            # under the internal name; it belongs to the user block's own parameter, element by element
            for loc in _user_locs(ub, _owner(m_.group(1)), m_.group(2), v):
                out.setdefault(loc, dict(v))
            continue
        m2_ = re.match(r"design\.blocks\.([^\x1d\x1e\x1f.\[]+)\[\d+\]\.(\w+)(\[[\d,]+\])$", k)
        if m2_ and m2_.group(1) in ub and "%s[" % m2_.group(1) not in "".join(ub):
            # an element copy of a vector block (vector pass: B[k]) noting element j of its own list parameter: the
            # note belongs to the user block's parameter, element j (Discrete FIR)
            out.setdefault("design.blocks.%s.%s%s" % m2_.groups(), dict(v))
            continue
        if m_ and m_.group(1) in ub and isinstance(ub.get(m_.group(1)), dict) and \
                str(ub[m_.group(1)].get(m_.group(2), "")).strip().startswith("[") and \
                not any(ch in k for ch in G.RESERVED_CHARS):
            # the user block itself is one stage of a lowered list parameter (a Delay's last stage holds an element of
            # InitialCondition): the note is located on the element(s) it was written as, with a subscript even
            # for element 1
            locs = _user_locs(ub, m_.group(1), m_.group(2), v)
            if locs and locs != [k]:
                for loc in locs:
                    out.setdefault(loc, dict(v))
                continue
        if not any(ch in k for ch in G.RESERVED_CHARS):
            out[k] = v
            continue
        m = re.match(r"design\.blocks\.([^\x1d\x1e\x1f]+)\x1dd\d+\.InitialCondition$", k)
        b = ub.get(m.group(1)) if m else None
        if not isinstance(b, dict) or b.get("type") not in ("TappedDelay", "TappedDelayEnabledSynchronous"):
            continue
        vv = str(b.get("vinit", "0.0")).strip()
        if not vv.startswith("["):
            out.setdefault("design.blocks.%s.vinit" % m.group(1), dict(v, written=vv))
            continue
        try:
            import fxvector
            vals = fxvector._ints_or_vals(vv, "design.blocks.%s.vinit" % m.group(1))
        except Exception:  # noqa: BLE001 -- the design compiled with this vinit; an unreadable note is left out
            continue
        for j, x in enumerate(vals, start=1):
            if repr(float(x)) == v.get("written") or G._fmt_num(x) == v.get("written"):
                out.setdefault("design.blocks.%s.vinit[%d]" % (m.group(1), j), dict(v, written=G._fmt_num(x)))
    return dict(sorted(_pq_param_names(ub, out).items()))


def _pq_param_names(ub, out):
    """A review: an initial value lowered onto a delay's InitialCondition is reported under the parameter the
    user wrote -- an HDL RAM's RAMInitialValue; a Data Store Read's note (its lowering holds the store) under the
    Data Store Memory of that store, InitialValue."""
    import re
    res = {}
    for k, v in out.items():
        m = re.match(r"design\.blocks\.(.+)\.InitialCondition$", k)
        b = ub.get(m.group(1)) if m else None
        if isinstance(b, dict) and b.get("type") == "HDLRAM" and "InitialCondition" not in b:
            k = "design.blocks.%s.RAMInitialValue" % m.group(1)
        elif isinstance(b, dict) and b.get("type") in ("DataStoreRead", "DataStoreWrite"):
            mem = [n for n, x in sorted(ub.items()) if isinstance(x, dict) and x.get("type") == "DataStoreMemory" and
                   str(x.get("DataStoreName", "A")).strip() == str(b.get("DataStoreName", "A")).strip()]
            if len(mem) == 1:
                k = "design.blocks.%s.InitialValue" % mem[0]
        res.setdefault(k, v)
    return res


def _user_locs(ub, owner, key, note):
    """The user's locations of a lowered copy's parameter note: design.blocks.<owner>.<key> for a scalar parameter,
    else every element whose value is the note's written value -- <key>[j] in a row or column (1-based, as written),
    <key>[r,c] in a matrix. Nothing when the owner is not a user block or does not write this parameter."""
    import re
    b = ub.get(owner)
    if isinstance(b, dict) and key == "InitialCondition" and b.get("type") in ("DiscreteFilter", "DiscreteTransferFcn"):
        # the lowered filter's state delays start at the user's InitialStates (engine/fxiir.py; its denominator
        # history, InitialDenominatorStates, is 0 in every answered design)
        key = "InitialStates"
    if not isinstance(b, dict) or key not in b:
        return []
    where = "design.blocks.%s.%s" % (owner, key)
    text = str(b[key]).strip()
    if not text.startswith("["):
        return [where]
    try:
        import fxvector
        rows = fxvector._expand(fxvector._checked(text, where), where)
        vals = [[float(e) for e in r] for r in rows]
        w = float(note.get("written"))
    except Exception:  # noqa: BLE001 -- the design compiled with this value; an unreadable note is left out
        return []
    n = sum(len(r) for r in vals)
    if n == 1:
        return [where]
    mat = len(vals) > 1 and len(vals[0]) > 1
    out, j = [], 0
    for i, r in enumerate(vals):
        for c, x in enumerate(r):
            j += 1
            if x == w:
                out.append("%s[%d,%d]" % (where, i + 1, c + 1) if mat else "%s[%d]" % (where, j))
    return out


def _owner(x):
    """The model's own block an internal name belongs to ("W\x1d2" -> "W", "S[1]" -> "S")."""
    return x.split("\x1d")[0].split("\x1e")[0].split("\x1f")[0].split("[")[0] or \
        x.lstrip("".join(G.RESERVED_CHARS)).split("/")[0].split("\x1d")[0].split("[")[0]


def _mps_ctrl_watch(d):
    """Multiport Switches whose out-of-range control Simulink warns about at run time (DiagnosticForDefault Warning):
    {block: control signal}; the run records these signals too."""
    w = {n: d.src[n][0] for n in d.names if d.btype[n] == "MultiportSwitch" and d.src[n] and
         d.src[n][0] is not None and (d.params.get(n) or {}).get("DiagnosticForDefault", "None") == "Warning"}
    for n in d.names:   # Shift Arithmetic with the shift from a port and the out-of-range check warning: the shift
        p = d.params.get(n) or {}
        if d.btype[n] == "ShiftArithmetic" and str(p.get("BitShiftNumberSource", "Dialog")) == "Input port" and \
                str(p.get("CheckOORBitShift", "off")) == "on" and \
                str(p.get("DiagnosticForOORShift", "Warning")) == "Warning" and len(d.src[n]) > 1 and \
                d.src[n][1] is not None:
            w[n] = d.src[n][1]
        if d.btype[n] == "DelayPort" and p.get("_DlyWarn") == "clamp" and len(d.src[n]) > 1 and \
                d.src[n][1] is not None:
            w[n] = d.src[n][1]   # the port-length Delay's length (DiagnosticForDelayLength 'Warning')
    return w


def _mps_ports(p):
    """The control values that select a data port of a Multiport Switch."""
    if p.get("DataPortOrder") == "Specify indices":
        return set(G.fc.mps_indices(p)) if hasattr(G, "fc") else set()
    base = 0 if str(p.get("DataPortOrder", "")).startswith("Zero") else 1
    return set(range(base, base + int(p.get("Inputs", "2"))))


# a recorded rule answers only the shapes its recordings cover; anything else is listed as
# unchecked with the design to record. Coverage:
SW_THRESHOLDS = (-1.0, -0.5, 0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0)   # boolean-control Switch thresholds recorded
MPS_CTRLS = {(0, 1, 0): 6, (0, 2, 0): 6, (0, 4, 0): 4, (0, 8, 0): 4, (1, 8, 0): 4, (1, 16, 0): 4}   # control -> max ports
MPS_BOOL_PORTS = 4


def _user_warnings(w, req):
    """The Multiport Switch notes and warnings of a switch the engine made itself (the lowering of a Direct Lookup
    Table or an HDL RAM onto the user's block name) are not the user block's: Simulink's own block has no such switch.
    They are left out; everything else is kept as it is."""
    ub = ((req or {}).get("design") or {}).get("blocks") if isinstance(req, dict) else None
    ub = ub if isinstance(ub, dict) else {}

    def own_switch(b):
        t = (ub.get(b) or {}).get("type") if b in ub else "MultiportSwitch"
        return t == "MultiportSwitch"
    unchecked = [u for u in w.get("unchecked", []) if own_switch(u.get("block")) or
                 not str(u.get("why", "")).startswith(("Multiport Switch", "DiagnosticForDefault"))]
    for b, blk in sorted(ub.items()):
        # the user's Direct Lookup Table warns on an out-of-range index with its own diagnostic (the library default
        # Warning); whether and when it does is not evaluated here
        if isinstance(blk, dict) and blk.get("type") == "DirectLookupND" and \
                str(blk.get("DiagnosticForOutOfRangeInput", "Warning")) == "Warning" and \
                not any(u.get("block") == b for u in unchecked):
            unchecked.append({"block": b, "why": "Direct Lookup Table with DiagnosticForOutOfRangeInput Warning: "
                                                 "whether Simulink warns for an out-of-range index is not evaluated"})
    return {"expected": [e for e in w.get("expected", []) if own_switch(e.get("block")) or
                         not str(e.get("id", "")).startswith("Simulink:blocks:MPSwitch")],
            "unchecked": sorted(unchecked, key=lambda u: str(u.get("block")))}


def _sim_warnings(d, ctrl_logs=None):
    """recordings (the error reporting contract): the warnings Simulink gives on this accepted design -- "expected": a recorded
    rule says Simulink warns; "unchecked": a shape it may warn on that the recordings do not cover (with the design to
    record). The values are not affected; an export check that fails on any warning reads this."""
    from fractions import Fraction
    exp, unch = [], {}
    seen = set()

    def add(block, wid, when, **kw):
        if (block, wid) not in seen:
            seen.add((block, wid))
            exp.append(dict(block=block, id=wid, when=when, **kw))

    def note(block, why):
        unch.setdefault(block, []).append(why)
    for n in d.names:
        bt, p = d.btype[n], d.params.get(n) or {}
        src = d.src.get(n) or []
        if n in getattr(d, "dti_wide", ()):
            import fxdtiwide
            note(_owner(n), fxdtiwide.MARK + "whether Simulink warns is not evaluated")
        if n in getattr(d, "minmax_new", ()):
            note(_owner(n), "a MinMax opened by its type rule: whether Simulink warns is not evaluated")
        if n in getattr(d, "lagrange_asic", ()):
            note(_owner(n), "a Linear Lagrange table on ASIC / FPGA hardware: whether Simulink warns is not evaluated")
        if n in getattr(d, "lagrange_wide", ()):
            note(_owner(n), "a Linear Lagrange table with an input outside 8 .. 16 bits: whether Simulink warns is not evaluated")
        if n in getattr(d, "irule", ()):
            import fxirule
            note(_owner(n), fxirule.MARK + "whether Simulink warns is not evaluated")
        elif n in getattr(d, "narrow", ()):
            import fxnarrow
            note(_owner(n), (fxnarrow.MARK_WIDER if n in getattr(d, "narrow_wider", ()) else fxnarrow.MARK) +
                 "whether Simulink warns is not evaluated")
        if bt == "ShiftArithmetic" and str(p.get("BitShiftNumberSource", "Dialog")) == "Input port" and \
                str(p.get("CheckOORBitShift", "off")) == "on" and \
                str(p.get("DiagnosticForOORShift", "Warning")) == "Warning":
            # recordings (16 Warning designs): once per block, at the
            # first step whose net shift is outside 0 .. 31 (Left / Right) or -31 .. 31 (Bidirectional); the values
            # are those of the check off
            own = _owner(n)
            if ctrl_logs is None or len(src) < 2 or src[1] not in ctrl_logs:
                note(own, "DiagnosticForOORShift Warning: Simulink warns once at run time (ShiftOutOfRange) if the "
                          "shift leaves the range; not evaluated on this path (multirate)")
                continue
            lo_ = -31 if str(p.get("BitShiftDirection", "Bidirectional")) == "Bidirectional" else 0
            for step, v in enumerate(ctrl_logs[src[1]]):
                if not lo_ <= int(v) <= 31:
                    add(own, "Simulink:blocks:ShiftOutOfRange", "run", first_step=step, shift_value=str(int(v)))
                    break
            continue
        if bt == "DelayPort" and p.get("_DlyWarn") == "clamp":
            # recordings (10 'Warning' designs): Simulink warns at every step whose length from the port is outside
            # 0 .. DelayLengthUpperLimit (twice per such step in its log; its message names the value); the values
            # are those of 'None' (clamped). One entry: the first such step, its value and the number of such steps
            own = _owner(n)
            if ctrl_logs is None or len(src) < 2 or src[1] not in ctrl_logs:
                note(own, "DiagnosticForDelayLength Warning: Simulink warns at run time "
                          "(ParameterDelayLengthIsLessThanLowerLimitOrLargerThanUpperLimit) at every step whose length "
                          "leaves 0 .. DelayLengthUpperLimit; not evaluated on this path (multirate)")
                continue
            lim_ = int(str(p.get("DelayLengthUpperLimit", "100")).strip())
            bad_ = [(step, int(v)) for step, v in enumerate(ctrl_logs[src[1]]) if not 0 <= int(v) <= lim_]
            if bad_:
                add(own, "SimulinkBlocks:Delay:ParameterDelayLengthIsLessThanLowerLimitOrLargerThanUpperLimit", "run",
                    first_step=bad_[0][0], length_value=str(bad_[0][1]), steps=len(bad_))
            continue
        if bt == "LookupND" and p.get("_NDRule") == "same_output_host" and any(
                k.startswith(("design.blocks.%s.Table" % n, "design.blocks.%s.BreakpointsForDimension" % n))
                for k in (getattr(d, "param_notes", None) or {})):
            # (lab1 WIN-267) the Same-as-output host rule: a table value or breakpoint its type cannot hold exactly
            note(_owner(n), "a table value or breakpoint is rounded into its type; whether Simulink warns of that parameter "
                            "precision loss is not evaluated")
            continue
        if bt not in ("Switch", "MultiportSwitch"):
            continue
        own, vec = _owner(n), any(ch in n for ch in G.RESERVED_CHARS) or "[" in n
        if bt == "Switch" and len(src) > 1 and src[1] is not None and d.otype.get(src[1]) == G.BOOL:
            crit = p.get("Criteria", "u2 >= Threshold")
            if crit == "u2 ~= 0":
                continue
            try:
                th = float(str(p.get("Threshold", "0")).strip())
            except ValueError:
                th = None
            if vec or th not in SW_THRESHOLDS:
                note(own, "Switch with a boolean control, %s and threshold %s%s: Simulink ignores the threshold and "
                          "may warn SwitchIgnoringThreshold; recorded for scalar Switches with thresholds %s only -- "
                          "record this Switch to cover it" % (crit, p.get("Threshold"), " on a vector" if vec else "",
                                                               ", ".join("%g" % x for x in SW_THRESHOLDS)))
                continue
            # a boolean control ignores the threshold
            # (the block acts as u2 ~= 0); Simulink warns, once at compile and once as the simulation starts, unless
            # the criterion already means u2 ~= 0 on {0, 1}
            if (not 0 <= th < 1) if crit == "u2 > Threshold" else (not 0 < th <= 1):
                add(own, "Simulink:blocks:SwitchIgnoringThreshold", "compile")
        elif bt == "MultiportSwitch" and src and src[0] is not None:
            ct = d.otype.get(src[0])
            k = int(p.get("Inputs", "2")) if str(p.get("Inputs", "2")).strip().isdigit() else None
            contiguous = p.get("DataPortOrder") in ("Zero-based contiguous", "One-based contiguous")
            maxk = MPS_BOOL_PORTS if ct == G.BOOL else MPS_CTRLS.get(tuple(ct) if ct else None)
            if p.get("DataPortOrder") == "Specify indices" and not vec and ct in ((0, 8, 0), (0, 16, 0), (1, 8, 0)):
                # recordings (18): with DiagnosticForDefault Warning a control matching no index
                # warns MPSwitchInvalidControlPortValue once at run time (9 / 9); None gives nothing (9 / 9); every
                # recorded index was representable by its control type
                ix = G.fc.mps_indices(p)
                lo, hi = (0, (1 << ct[1]) - 1) if not ct[0] else (-(1 << (ct[1] - 1)), (1 << (ct[1] - 1)) - 1)
                if not all(lo <= x <= hi for x in ix):
                    note(own, "Multiport Switch 'Specify indices' with an index its control %s cannot represent: "
                              "not recorded -- record this switch to cover it" % d.type_str(src[0]))
                    continue
                if p.get("DiagnosticForDefault", "None") == "Warning":
                    if ctrl_logs is None or src[0] not in ctrl_logs:
                        note(own, "DiagnosticForDefault Warning: Simulink warns once at run time "
                                  "(MPSwitchInvalidControlPortValue) if the control matches no index; not evaluated "
                                  "on this path (multirate)")
                        continue
                    for step, v in enumerate(ctrl_logs[src[0]]):
                        if int(v) not in ix:
                            add(own, "Simulink:blocks:MPSwitchInvalidControlPortValue", "run", first_step=step,
                                control_value=str(int(v)))
                            break
                continue
            if vec or not contiguous or k is None or maxk is None or not 2 <= k <= maxk:
                note(own, "Multiport Switch with control %s, %s, %s data ports%s: whether Simulink warns (dead ports, "
                          "or an out-of-range control with DiagnosticForDefault Warning) is recorded for scalar "
                          "zero- / one-based switches with boolean, ufix1 / ufix2 (up to 6 ports), uint8 / int8 / "
                          "ufix4 / int16 (up to 4 ports) controls only -- record this switch to cover it"
                     % (d.type_str(src[0]) if ct else "?", p.get("DataPortOrder"), p.get("Inputs"),
                        " on a vector" if vec else ""))
                continue
            ports = _mps_ports(p)
            # a control type that cannot represent some data port's index warns
            # MPSwitchDeadPorts (compile, and once as the simulation starts), whatever DiagnosticForDefault says
            lo, hi = (0, 1) if ct == G.BOOL else \
                ((-(1 << (ct[1] - 1)), (1 << (ct[1] - 1)) - 1) if ct[0] else (0, (1 << ct[1]) - 1))
            dead = sorted(x for x in ports if not lo <= x <= hi)
            if dead:
                add(own, "Simulink:blocks:MPSwitchDeadPorts", "compile", dead_indices=dead)
            if p.get("DiagnosticForDefault", "None") == "Warning":
                # once per block, at run time, when the control first leaves the range
                # (Simulink's message names the value, not the step; the step here is the engine's)
                if ctrl_logs is None or src[0] not in ctrl_logs:
                    note(own, "DiagnosticForDefault Warning: Simulink warns once at run time "
                              "(MPSwitchControlInputOORIndexValue) if the control leaves the range; not evaluated on "
                              "this path (multirate)")
                    continue
                for step, v in enumerate(ctrl_logs[src[0]]):
                    if int(v) not in ports:
                        add(own, "Simulink:blocks:MPSwitchControlInputOORIndexValue", "run", first_step=step,
                            control_value=str(int(v)))
                        break
    return {"expected": sorted(exp, key=lambda e: (e["block"], e["id"])),
            "unchecked": [{"block": b, "why": "; ".join(v)} for b, v in sorted(unch.items())]}




def _with_period(outs, req):
    """a single-rate design without Inports whose written sample times all name one period P other than 1: its
    outputs are logged at 0, P, 2P ... (native hunt receipts: a Unit Delay with SampleTime 2 after a Constant logs
    at 0 2 4 6); the answer says so ("period"), as a multirate answer does, instead of leaving readers to assume 1"""
    blocks = (req.get("design") or {}).get("blocks") or {}
    if not isinstance(blocks, dict) or any(isinstance(b, dict) and b.get("type") == "Inport" for b in blocks.values()):
        return outs
    if any(isinstance(b, dict) and "tsamp" in b for b in blocks.values()):
        return outs
    pers = set()
    for b in blocks.values():
        st = str(b.get("SampleTime", "-1")).strip() if isinstance(b, dict) else "-1"
        if st in ("-1", "inf", "Inf"):
            continue
        try:
            pers.add(Fraction(st))
        except (ValueError, ZeroDivisionError):
            return outs
    if len(pers) != 1 or next(iter(pers)) in (0, 1) or next(iter(pers)) < 0:
        return outs
    p_ = str(next(iter(pers)))
    for o in outs.values():
        if isinstance(o, dict):
            o.setdefault("period", p_)
    return outs

def _user_blocks(req):
    b = (req.get("design") or {}).get("blocks") if isinstance(req, dict) else None
    return set(b) if isinstance(b, dict) else set()


def _user_schedule(d, req):
    """The execution order by the user's own blocks (a lowering's internal blocks under the block they belong to)."""
    ub = _user_blocks(req)
    if not ub:
        return list(d.order)
    carrier_of = {v: k for k, v in ((getattr(d, "mr_info", None) or {}).get("carrier") or {}).items()}
    return G.user_schedule(d.order, ub, d.names, carrier_of)


def _nblocks(d, req):
    """The number of blocks in the user's design (not the compiled design's lowering helpers)."""
    ub = _user_blocks(req)
    return len(ub) if ub else len(d.names)


def _err(code, where, message, sha):
    e = {"status": "error", "code": code, "where": where, "message": message, "input_sha256": sha}
    G.with_next_step(e)
    line = json.dumps(e) + "\n"
    if G.lookup_hits_fd() is not None:   # the facade operation that started this run writes it
        e["_facade_log"] = (ERRLOG, line)
    else:   # the command line: one line per error
        try:
            os.makedirs(os.path.dirname(ERRLOG), exist_ok=True)
            with open(ERRLOG, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass
    return e


class _Timeout(Exception):
    pass


def _mem_limit():
    """Per-run memory limit (without one a large request was killed by the kernel with no
    structured answer). FX_MEM_BYTES, default 4 GiB; exceeding it is reported as OOM."""
    try:
        import resource
        lim = int(os.environ.get("FX_MEM_BYTES", str(4 << 30)))
        resource.setrlimit(resource.RLIMIT_DATA, (lim, lim))
    except Exception:  # noqa: BLE001 -- a platform without the limit still answers
        pass


def _real(n, f):
    """n * 2^-f"""
    from fractions import Fraction
    return _exact(Fraction(n) * Fraction(2) ** -f)


_exact = G.exact_value


def _summary(res, req):
    """The first layer of an ok result: per output its type, length and real-value range; the diagnostics / cost /
    assumed-defaults / ignored-parameters headlines (details in the full result)."""
    outs = {}
    for name, v in (res.get("outputs") or {}).items():
        if "bool" in v:
            xs = v["bool"]
            outs[name] = {"type": "boolean", "steps": len(xs), "ones": sum(xs)}
        elif "hex" in v:
            # a floating-point output (the float path): vals hold null for NaN / Inf -- the range over the finite ones
            xs = [x for x in (v.get("vals") or []) if x is not None]
            outs[name] = {"type": v.get("type"), "steps": len(v["hex"])}
            if xs:
                outs[name].update(min=min(xs), max=max(xs))
            if v.get("vals") and v["vals"][-1] is not None:
                outs[name]["last"] = v["vals"][-1]
        else:
            xs, f = v.get("ints") or [], v.get("fl", 0)
            outs[name] = {"type": v.get("type"), "steps": len(xs)}
            if xs and v.get("slope"):   # a slope type: stored integer * slope
                from fractions import Fraction
                sl = Fraction(v["slope"])
                outs[name].update(min=_exact(min(xs) * sl), max=_exact(max(xs) * sl), last=_exact(xs[-1] * sl))
            elif xs:
                outs[name].update(min=_real(min(xs), f), max=_real(max(xs), f), last=_real(xs[-1], f))
        # Preserve the clock of each multirate output in its summary.
        for k_ in ("period", "offset"):
            if k_ in v:
                outs[name][k_] = v[k_]
    sm = {"outputs": outs, "blocks": (res.get("metrics") or {}).get("nblocks"),
          "engine": (res.get("metrics") or {}).get("engine"),
          "blocks_with_assumed_defaults": sorted(res.get("assumed_defaults") or {}),
          "blocks_with_ignored_parameters": sorted(res.get("ignored_parameters") or {}),
          "parameters_quantized": len(res.get("parameter_quantization") or {}),
          "simulink_warnings": len((res.get("simulink_warnings") or {}).get("expected") or []),
          "simulink_warnings_unchecked": len((res.get("simulink_warnings") or {}).get("unchecked") or [])}
    # An engine result can establish specific exclusions without attempting an export.
    # Lookup packages can carry double outputs; only the exporter can establish
    # the round-trip and the native checker verdict for a particular package.
    blocks = (req.get("design") or {}).get("blocks", {}).values() if isinstance(req.get("design"), dict) else ()
    lookup = any(isinstance(b, dict) and b.get("type") in
                 ("Lookup1D", "Lookup2D", "InterpolationUsingPrelookup") for b in blocks)
    if not lookup and (any(row.get("type") in ("double", "single") for row in res.get("outputs", {}).values()) or
                       (res.get("metrics") or {}).get("engine") == "python-float" or
                       any(t in ("double", "single") for t in (res.get("compiled_types") or {}).values())):
        # a floating-point answer: the export's own domain test (the natively checked package axes) decides
        why = None
        try:
            if os.path.join(ROOT, "ref") not in sys.path:
                sys.path.insert(0, os.path.join(ROOT, "ref"))
            import fxexport_lib
            why = fxexport_lib._float_export_shape(req["design"], req, res, bool(req.get("observe")))
        except Exception:   # any failure of the test: no exportability claim either way
            why = "lookup"
        if why not in (None, "lookup"):
            sm["exportable"] = False
            sm["export_reason"] = {"code": "UNSUPPORTED_EXPORT", "where": "design",
                                   "message": "no verified export for this floating-point design: " + why}
    if "diagnostics" in res:
        sm["diagnostics"] = res["diagnostics"]["summary"]
    if "cost" in res:
        sm["hwbits"] = res["cost"]["hwbits"]
    return sm


PRECISION_NOTE = "a parameter value is not exact in its type"


# block types whose rounded parameters are not all in parameter_quantization (lab1 WIN-390): named by type, always. The
# Biquad Filter and the HDL FIR Decimator are not here: their recordings show no such warning (fxiir, fxhdlfir)
PRECISION_NOT_LISTED = ("RateLimiter", "HDLNCO", "CICDecimation", "CICInterpolation", "FIRInterpolation", "MATLABFunction")


def _boolean_rounded(blocks, types):
    """The constants and initial values a boolean type cannot hold: any value but 0 and 1 (Simulink warns of them, seven
    recordings); a text that is not read here as a number is named too, unless it is written as a logical."""
    import fxnum
    for b, blk in sorted(blocks.items()):
        # (a vector block is listed element by element, B[1], B[2] ...)
        if not isinstance(blk, dict) or types.get(b, types.get(b + "[1]")) != "boolean":
            continue
        for k in ("Value", "InitialCondition", "InitialOutput", "vinit"):
            text = str(blk.get(k, "0")).strip()
            if k == "Value" and blk.get("type") != "Constant" or text.strip("() ").lower() in ("true", "false", "0", "1") or                     text.startswith(("logical(", "true(", "false(")):
                continue
            v = fxnum.canonical(text, "scalar")
            if isinstance(v, fxnum.NumError) or str(v) in ("true", "false"):
                if isinstance(v, fxnum.NumError) and set(text) - set("[] ,;01"):
                    yield b, k
            elif float(str(v)) not in (0.0, 1.0):
                yield b, k


def _inexact(text, types):
    """whether a parameter text may hold a number that one of these signal types cannot hold exactly; a text or type not read here: yes"""
    from fractions import Fraction
    import fxnum
    values = []
    for x in [x for x in re.split(r"[\s,;]+", str(text).strip().strip("[]")) if x]:
        try:
            values.append(Fraction(x))
        except (ValueError, ZeroDivisionError):
            return True
    for t in types:
        if t in ("double", "single", None):
            continue
        m = re.fullmatch(r"fixdt\([01],\s*\d+,\s*(-?\d+)\)", str(t))
        fl = int(m[1]) if m else 0 if re.fullmatch(r"u?int\d+", str(t)) else None
        if fl is None or any((v * Fraction(2) ** fl).denominator != 1 for v in values):
            return True
    return False


def _rounded_unlisted(design, types):
    """Parameters of blocks that round them and do not list them (a sweep over every block type, WIN-1846). Simulink warns of any
    difference, however small (native, SCRIPT_1B_1: 26 parameters of 17 block types; not of a Rate Transition's initial value)."""
    blocks, lines = design["blocks"], design.get("lines") or []
    kind = lambda b: types.get(b, types.get("%s[1]" % b))
    fed = lambda b, port: [kind(l["src"]) for l in lines if l.get("dst") == b and int(l.get("dport", 1)) == port]
    for b, blk in sorted(blocks.items()):
        if not isinstance(blk, dict):
            continue
        t = blk.get("type")
        if t == "Switch" and str(blk.get("Criteria", "u2 >= Threshold")).strip() != "u2 ~= 0":
            check = [("Threshold", "0", fed(b, 2))]
        elif t == "Saturation":
            check = [(k, d, fed(b, 1) + [kind(b)]) for k, d in (("UpperLimit", "0.5"), ("LowerLimit", "-0.5"))]
        elif t == "Prelookup":
            check = [("BreakpointsData", "[]", fed(b, 1))]
        elif t == "Downsample":
            check = [("InitialConditions", "0", [kind(b)])]
        elif t == "DiscreteIntegrator" and "_S" in str(kind(b)):
            check = [("gainval", "1", ["?"])]
        else:
            continue
        for k, default, held in check:
            if "boolean" not in held and _inexact(blk.get(k, default), held):
                yield b, k


def _boolean_used(blocks, name, key):
    """parameter_quantization of one such parameter: every written number but 0 and 1 is used as 1 (native, BOOL_PARAM_1: any value but 0 is
    true); nothing for a text that is not a list of plain numbers"""
    text = str(blocks[name].get(key)).strip()
    parts = [x for x in re.split(r"[\s,;]+", text.strip("[] ")) if x]
    out = {}
    for j, x in enumerate(parts, 1):
        try:
            value = float(x)
        except ValueError:
            return {}
        if value not in (0.0, 1.0):
            out["design.blocks.%s.%s%s" % (name, key, "[%d]" % j if len(parts) > 1 else "")] = {
                "written": x, "type": "boolean", "used": "1", "why": "any value but 0 is taken as true"}
    return out


def _precision_notes(req, res):
    """(lab1 WIN-363 / WIN-373) Simulink warns of a parameter precision loss where a block's own parameter -- a table
    value, breakpoint, gain, constant, start value, limit, threshold, coefficient -- is rounded into its type. The answer
    lists each of them (parameter_quantization); one common condition names their blocks as not evaluated, unless a
    note on the block says so already. Only the command line's answer: no value, gate, export or other note moves."""
    notes = res.get("parameter_quantization") if isinstance(res, dict) else None
    sw = res.get("simulink_warnings") if isinstance(res, dict) else None
    if res.get("status") != "ok" if isinstance(res, dict) else True:
        return res
    notes = notes if isinstance(notes, dict) else {}
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    blocks = blocks if isinstance(blocks, dict) else {}
    sw = dict(sw) if isinstance(sw, dict) else {"expected": []}
    unch = [dict(u) for u in sw.get("unchecked") or []]
    by = {}
    for key, how in notes.items():
        if isinstance(how, dict) and "gives no precision-loss warning" in str(how.get("why")):
            continue   # (recorded: this block rounds without that warning, fxiir.WHY_BIQUAD)
        rest = str(key)[len("design.blocks."):] if str(key).startswith("design.blocks.") else None
        if rest is None:
            continue
        own = [b for b in blocks if rest.startswith(b + ".")]
        b = max(own, key=len) if own else _owner(rest.rsplit(".", 1)[0])
        name = rest[len(b) + 1:].split("[")[0].split(".")[-1] if own else rest.rsplit(".", 1)[-1].split("[")[0]
        by.setdefault(b, set()).add(name)
    booleans = {}
    for b, name in _boolean_rounded(blocks, res.get("compiled_types") or {}):
        by.setdefault(b, set()).add(name)
        booleans.update(_boolean_used(blocks, b, name))
    listed = set(by)
    for b, name in _rounded_unlisted({"blocks": blocks, "lines": design.get("lines")} if blocks else {"blocks": {}}, res.get("compiled_types") or {}):
        if b not in listed:
            by.setdefault(b, set()).add(name)
    for b, blk in blocks.items():
        if isinstance(blk, dict) and blk.get("type") in PRECISION_NOT_LISTED:
            by.setdefault(b, set()).add("or it is not known here: a %s does not list them" % blk["type"])
    if res.get("outputs") == {}:
        # (recorded: Constant, Gain, Abs, Saturation warn NoNonVirtualBlocksInModel; Unit Delay, Delay, an integrator do not)
        unch.append({"block": "(the whole model)", "why": "the design has no output; whether Simulink warns that nothing is left to "
                     "simulate (Simulink:Engine:NoNonVirtualBlocksInModel) is not evaluated"})
        sw["unchecked"] = sorted(unch, key=lambda u: str(u.get("block")))
        res = dict(res, simulink_warnings=sw)
    if not by:
        return res
    for b, names in sorted(by.items()):
        mine = [u for u in unch if u.get("block") == b]
        if any("precision loss is not evaluated" in str(u.get("why")) for u in mine):
            continue
        why = "%s (%s); whether Simulink warns of that parameter precision loss is not evaluated" % (
            PRECISION_NOTE, ", ".join(sorted(names)))
        if mine:
            mine[0]["why"] = "; ".join([str(mine[0].get("why")), why])
        else:
            unch.append({"block": b, "why": why})
    sw["unchecked"] = sorted(unch, key=lambda u: str(u.get("block")))
    res = dict(res, simulink_warnings=sw)
    if booleans:
        res["parameter_quantization"] = dict(sorted({**booleans, **notes}.items()))
    return res


def _told(res, req):
    """the reply as it goes out (engine/reply_keeps.py); the engine's own callers read it whole"""
    import reply_keeps
    return res if parameter_door.trusted() else reply_keeps.kept(res, req)


def _layered(req, res, sha, refusal=None):
    """Build the response and publish answered summaries using the normal writer."""
    res = _precision_notes(req, res)
    res = dict({"status": "ok", "summary": _summary(res, req)}, **{k: v for k, v in res.items() if k != "status"})
    if req.get("detail", "full") == "summary":
        path = os.path.join(RESULTS, sha + ".json")
        tmp = "%s.%d.tmp" % (path, os.getpid())
        G.output_paths.mkdirs(RESULTS)
        G.output_paths.write_slot(tmp)
        G.output_paths.replace_file(tmp, path)
        if refusal is not None:
            raise refusal
        os.makedirs(RESULTS, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_told(res, req), f)
        os.replace(tmp, path)
        logs_once = {"simulink_logs_once": res["simulink_logs_once"]} if res.get("simulink_logs_once") else {}
        res = {"status": "ok", "summary": res["summary"], **logs_once, "hw": res.get("hw"), "hw_default": res.get("hw_default"),
               "full_result": os.path.relpath(path, ROOT) if path.startswith(ROOT) else path,
               "detail": "summary: outputs, compiled types, schedule, diagnostics and cost per block are in "
                         "full_result (or ask again without detail)", "input_sha256": sha}
    if refusal is not None:
        raise refusal
    import reply_keeps
    line = json.dumps({"status": "ok", "input_sha256": sha, "time": round(time.time(), 3),
                       "summary": res["summary"] if parameter_door.trusted() else reply_keeps.summary(res["summary"], req)}) + "\n"
    if G.lookup_hits_fd() is not None:
        res["_facade_log"] = (RUNLOG, line)
    else:
        try:
            os.makedirs(os.path.dirname(RUNLOG), exist_ok=True)
            with open(RUNLOG, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass
    return res


LONG = 300000   # table entries and blocks, times steps: from here on a run takes about a second and more


def _first_two(req):
    """A long run is asked for its first two samples before all of them are computed: a design that the table of recorded settings does not hold is
    refused by the same words at once. Whatever else happens in these two steps says nothing; an answer always comes from the whole run"""
    try:
        inputs, blocks = req["inputs"], req["design"]["blocks"]
        lists = [v for x in inputs.values() for v in x.values() if isinstance(v, list)]
        steps = min(map(len, lists)) if lists else 0
        size = len(blocks) + sum(len(re.split(r"[\s,;]+", v)) for b in blocks.values() for v in b.values() if isinstance(v, str) and "[" in v)
        if "stop_time" in req or steps < 256 or steps * size < LONG or not isinstance(req.get("nsteps", 2), int):
            return
        two = dict(req, inputs={n: {k: v[:2] if isinstance(v, list) else v for k, v in x.items()} for n, x in inputs.items()})
        two.pop("detail", None)
        if "nsteps" in two:
            two["nsteps"] = 2
        import fxrequest
        import fxsources
        res = fxrequest.answer(two, lambda q_: fxsources.answer(handle, q_), G.GraphError, True)
    except _Timeout:
        raise
    except Exception:
        return
    import meeting
    meeting.check(two, res)


def _aside(req):
    """the engine's full answer to a request it asks itself, on the road of every answer"""
    import fxrequest
    import fxsources
    import parameter_door
    global _SHORT
    with parameter_door.own_design():
        # say.beside asks for a fresh diagnostic run. Apply the same short-run
        # guards as the CLI, leaving alternate designs and exports alone.
        previous = _SHORT
        try:
            if req.get("diagnostics") == "optional":
                _SHORT = SHORT
            return fxrequest.answer(req, lambda q_: fxsources.answer(handle, q_), G.GraphError, True)
        finally:
            _SHORT = previous


def _without_diagnostics(line):
    """the request without "diagnostics", or None where it did not ask for them in one of the two ways there are"""
    if '"diagnostics"' not in line and '\\' not in line:
        return None
    try:
        req = json.loads(line)
        if isinstance(req, dict) and (req.get("diagnostics") is True or req.get("diagnostics") == "optional"):
            return json.dumps({k: v for k, v in req.items() if k != "diagnostics"})
    except ValueError:
        pass
    return None


def _no_diagnostics(message):
    m = re.search(r"beside the matrix Gain (\S+)", message)
    if m:
        return "overflow counts are not worked out beside the matrix Gain %s; the answer is the one without them" % m[1]
    if re.search(r"floating-point|double|single", message):
        return "overflow counts are not worked out for a design with floating-point signals; the answer is the one without them"
    return "overflow counts are not worked out for this design; the answer is the one without them (%s)" % message[:160]


def _blockers(line):
    """{"blockers": ...}: beside the refusal of a single request, everything that stands in its way, each with what to write instead (engine/fxblockers,
    a program of its own that asks this one). Its limit is a number of questions, so one request has one list on every machine; 30 seconds are an outer safety stop
    only, and the reply says so when it is hit.
    Whatever goes wrong there, the refusal goes out as it is, without the list"""
    tool = os.path.join(HERE, "fxblockers")
    if not os.path.isfile(tool):
        return {}
    import subprocess
    if hasattr(signal, "SIGALRM"):
        signal.setitimer(signal.ITIMER_REAL, 0)
    try:
        p = subprocess.Popen([sys.executable, "-I", tool], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                             encoding="utf-8", env=dict(os.environ, FXSIM_BLOCKERS="off"), start_new_session=True)
        try:
            text = p.communicate(line, timeout=30)[0]
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)   # (with what it was asking just then)
            p.communicate()
            return {"blockers": {"complete": False, "list": [], "say": "not complete, stopped by time (30 s)"}}
        got = json.loads(text)
        if p.returncode or got.get("status") != "blocked":
            return {}
        return {"blockers": {("list" if k == "blockers" else k): got[k] for k in ("complete", "blockers", "say", "repaired_request") if k in got}}
    except Exception:
        return {}


def established(req, hits_fd):
    """S16 simulation and admission, including deferred lookup refusals."""
    import fxrequest
    try:
        req, left_ = fxrequest.model_settings(req)   # (settings of the saved model that nothing reads)
    except G.GraphError as e_:
        raise fxrequest.loop_type(req, e_, handle) from None
    hits_ = []   # this request's own record
    token_ = G.fc.LUT1D_UNSUPPORTED_HITS.set(hits_)
    wide_ = G.ASIC_SAME_WIDE.set(G.asic_same_wide_admission(req, os.environ))   # this request's simulation only
    try:
        if not parameter_door.trusted():
            _first_two(req)
        import fxrequest   # Terminators, stop_time on one rate, outputs of Constants only
        import fxsources   # Step, Sine Wave, Pulse Generator, Ramp stand in the design as inputs
        res = fxrequest.answer(req, lambda q_: fxsources.answer(handle, q_), G.GraphError, hits_fd is None)
        import told_values   # (the width that an Outport states, as behind every later road: fxroutes)
        told_values.widths(req, res)
        if not parameter_door.trusted():
            import meeting   # (the last step before an answer goes out, whatever road made it)
            meeting.check(req, res)
    finally:
        G.ASIC_SAME_WIDE.reset(wide_)
        G.fc.LUT1D_UNSUPPORTED_HITS.reset(token_)
    hit_ = refusal_ = None
    if hits_:   # the answer is ready: a not-yet-supported 1-D Lookup Table refuses it at the answer
        import error_locations
        hit_ = error_locations.user_loc(req, *G.lookup_unsupported(hits_))
        if hits_fd is None:
            refusal_ = G.GraphError("UNSUPPORTED", *hit_)
    return req, left_, res, hit_, refusal_


def main():
    rc_args = fxcli.reject_arguments("fxgraph")   # stdin only
    if rc_args is not None:
        return rc_args
    fxcli.say_not_installed()
    _mem_limit()
    data = sys.stdin.buffer.read().decode("utf-8", "replace")
    lines = [l for l in data.split("\n") if l.strip()]
    if len(lines) > 1:
        # one pretty-printed request (several lines, as docs/en/GRAPH.md shows it) is one request;
        # otherwise every line is a request of a JSONL batch
        try:
            if isinstance(json.loads(data), dict):
                lines = [data.strip()]
        except ValueError:
            pass
    if len(lines) > 1:   # one broken document over many lines is one error, not one for each line
        try:
            json.loads(lines[0])
        except ValueError:
            try:
                json.loads(data)
            except ValueError as e:
                if not all(l.lstrip().startswith("{") and l.rstrip().endswith("}") for l in lines):
                    sys.stdout.write(json.dumps(_err("BAD_JSON", "line %d column %d" % (e.lineno, e.colno), "invalid JSON: %s; the line reads: %s" % (
                        e.msg, data.split("\n")[e.lineno - 1].strip()[:120]), hashlib.sha256(data.encode("utf-8", "replace")).hexdigest())) + "\n")
                    return 1
    if not lines:
        sys.stdout.write(json.dumps(_err("BAD_JSON", "stdin", "empty input", hashlib.sha256(b"").hexdigest())) + "\n")
        return 1   # a request error like any other (2 is the code of argument errors)

    def on_alarm(*_):
        raise _Timeout()
    if hasattr(signal, "SIGALRM"):
        signal.signal(signal.SIGALRM, on_alarm)
    rc = 0
    hits_fd = G.lookup_hits_fd()
    global _SHORT
    short_limit = SHORT if hits_fd is None and not parameter_door.trusted() else 0
    listing = False
    from collections import deque
    todo = deque((line, None, None) for line in lines)
    while todo:
        line, held, shut = todo.popleft()   # (held: this request was refused with "diagnostics" and is asked once more without; shut: its refusal, and it is asked once more with
        import fxrequest                    # the door of fxrequest.let_in open)
        fxrequest.OPEN[0] = shut is not None
        not_used = []   # (fields of the request that only fxexport uses)
        sha = held[0] if held else hashlib.sha256(line.encode("utf-8", "replace")).hexdigest()
        try:
            if hasattr(signal, "SIGALRM"):
                signal.setitimer(signal.ITIMER_REAL, TIMEOUT_S)
            try:
                req = json.loads(line, object_pairs_hook=G.no_duplicate_keys, parse_constant=G.no_constant)
            except ValueError as e:
                raise G.GraphError("BAD_JSON", "stdin", "invalid JSON: %s" % e)
            if isinstance(req, dict) and req.get("detail", "full") not in ("full", "summary"):
                raise G.GraphError("BAD_PARAM", "detail", "full or summary")
            import fxrequest
            listing = len(lines) == 1 and hits_fd is None and os.environ.get("FXSIM_BLOCKERS") != "off" and not parameter_door.trusted()
            if isinstance(req, dict) and "blockers" in req:   # (false: the refusal without the list of the others)
                listing = listing and req["blockers"] is not False
                req = {k: v for k, v in req.items() if k != "blockers"}
            import reply_keeps
            reply_keeps.EXACT_TIMES[0] = hits_fd is not None   # (the library lays its own time axis on the exact ones)
            if isinstance(req, dict) and "times" in req and hits_fd is None and not parameter_door.trusted():
                if req["times"] not in ("decimal", "exact"):
                    raise G.GraphError("BAD_PARAM", "times", "decimal (each time reads back to its double), or exact (a fraction)")
                reply_keeps.EXACT_TIMES[0] = req["times"] == "exact"
                req = {k: v for k, v in req.items() if k != "times"}
            req = fxrequest.forms(req, "fxgraph", not_used)
            if isinstance(req, dict) and "design" in req and hits_fd is None and not parameter_door.trusted():
                G.check_request_fields(req, G.REQUEST_FIELDS + ("catalogue",))   # (a slip in the request is told before anything about the design)
            region = False
            try:
                # A fallback or export can call the same globals through fxregion_api.
                try:
                    _SHORT = short_limit
                    MADE.clear()
                    AHEAD[0] = hits_fd is None and not parameter_door.trusted() and isinstance(req, dict) and not set(req) - set(_ASKED) - {"detail"}
                    req, left_, res, hit_, refusal_ = established(req, hits_fd)
                finally:
                    _SHORT = 0
                    AHEAD[0] = False
            except G.GraphError as original:
                if not isinstance(req, dict) or parameter_door.trusted():
                    raise
                if hits_fd is not None and original.where == "stop_time":   # (the library counts the steps itself and asks again with nsteps)
                    raise
                # Lowerings may have normalised fields in place. Re-read the
                # submitted graph before checking a different grammar.
                import fxroutes
                submitted = json.loads(line)
                submitted.pop("blockers", None)
                submitted.pop("times", None)
                req = fxrequest.forms(submitted, "fxgraph", [])
                res = fxroutes.resolve(req, original, _inputs, MAX_WORK, _float_options)
                region, left_, hit_, refusal_, asked_ = True, {}, None, None, original
                try:
                    once_ = fxrequest.logged_once((res.get("_form") or req)["design"], res.get("compiled_types"))   # (_form: a type under another name written as its own)
                except (G.GraphError, TypeError):   # (not decided there, a bus in a bus say: nothing is said)
                    once_ = {}
                if once_:
                    res["simulink_logs_once"] = once_
                if hits_fd is not None:   # (these answers were compared with Simulink at this entrance only)
                    raise G.GraphError("UNSUPPORTED", "sim", "this door (the Python library, fxsim-matlab) does not simulate this design. "
                                       "engine/fxgraph does: write the design as its request, %s" % (
                                           "with the same nsteps" if "nsteps" in req else "with stop_time" if "stop_time" in req else "with nsteps or stop_time"))
            if refusal_ is not None and not region and hits_fd is None and isinstance(req, dict) and not parameter_door.trusted():
                import fxroutes   # (answered, and held back for the table it stands in: does the table read a setting that only says what the library says?)
                again_ = json.loads(line)
                for k_ in ("blockers", "times"):
                    again_.pop(k_, None)
                other_ = fxroutes.without_library_values(fxrequest.forms(again_, "fxgraph", []))
                if other_ is not None:
                    req, left_, res, hit_, refusal_ = other_
            if refusal_ is None and ("port_types" in str(line) or "\\u" in str(line)) and isinstance(res, dict) and res.get("status") == "ok":
                import told_values   # (every path: the ones that rewrite a design leave its port_types behind)
                told_values.stated(json.loads(line), res)
            res["input_sha256"] = sha
            full_ = res
            res = fxrequest.tell(_layered(req, res, sha, refusal_), left_)
            if hit_ is not None:   # the facade that started this run refuses at its own answer
                G.report_lookup_hits(hits_fd, [hit_])
            whole_ = res
            res = _told(res, req)   # (the last step: what is not on the list of the reply stays inside)
            if hits_fd is not None and not parameter_door.trusted():
                import reply_keeps
                res["_door"] = reply_keeps.for_the_door(whole_)   # (fxsim takes it off again)
            if region:
                import fxregion_export
                res["export"] = fxregion_export.verdict(full_.get("_form") or req, dict(full_, _asked=req), asked_)
                if full_.get("_region") == "hf3" and full_.get("overflow"):
                    res["overflow"] = full_["overflow"]
            if hits_fd is None and not parameter_door.trusted():
                import export_words
                no_ = None if region else export_words.refused(req, whole_)
                if no_:
                    res["export"] = no_   # (only where it is certain that engine/fxexport refuses this design)
                import say   # (what happened on these inputs; the answer stands and is not touched)
                more_ = say.beside(req, full_, None if region else _aside)
                if full_.get("_region") == "hf3":
                    import fxhf3
                    more_ = fxhf3.once(res, more_)
                if req.get("detail", "full") == "summary":   # (short: the samples stay in the file, what happened does not)
                    if full_.get("parameter_quantization"):
                        res["parameter_quantization"] = full_["parameter_quantization"]
                    if req.get("diagnostics") and isinstance(full_.get("diagnostics"), dict) and "summary" in full_["diagnostics"]:
                        res["diagnostics"] = full_["diagnostics"]["summary"]
                res.update({k_: (res.get(k_) or []) + v_ if k_ == "warnings" else v_ for k_, v_ in more_.items() if k_ != "overflow" or not req.get("diagnostics")})
            if held:
                res["diagnostics"] = {"available": False, "why": held[1]}
        except G.GraphError as e:
            if shut is not None:
                e, fxrequest.OPEN[0] = shut, False   # (not let in: the first refusal stands)
            elif fxrequest.opens(locals().get("req")):
                todo.appendleft((line, held, e))
                continue
            asked = _without_diagnostics(line) if hits_fd is None and not held and not parameter_door.trusted() else None
            if asked and not getattr(e, "required_diagnostics_held", False):   # the answer has no need of them: the design is asked once more without, and what is missing is said beside the answer
                todo.appendleft((asked, (sha, _no_diagnostics(e.message)), None))
                continue
            try:
                import error_locations   # located on the request's own block
                import float_words
                e = float_words.reworded(locals().get("req"), e)
                res, rc = _err(e.code, *error_locations.user_loc(locals().get("req"), e.where, e.message), sha=sha), 1
                res.update(getattr(e, "more", {}))
                if listing:
                    res.update(_blockers(json.dumps({k: v for k, v in json.loads(line).items() if k not in not_used}) if not_used else line))
            except (Exception, _Timeout):   # (the refusal stands as it was raised, and the next request is read)
                res, rc = _err(e.code, e.where, e.message, sha), 1
        except _Timeout:
            res, rc = _err("TIMEOUT", "run", "request exceeded %gs (FXGRAPH_TIMEOUT_S)" % TIMEOUT_S, sha), 1
        except MemoryError:
            res, rc = _err("OOM", "run", "out of memory", sha), 1
        except (OverflowError, ValueError) as e:
            if isinstance(e, OverflowError) and re.search(r"float|math range|out of range", str(e)):   # (a Numerator of 1.79e308: exact fractions on the way back to a double)
                res, rc = _err("UNSUPPORTED", "design", "a number of this design, or one that is reckoned from its settings, is beyond the range of a double, 1.797e308: not computed here", sha), 1
            elif "cannot convert Infinity" in str(e) or "cannot convert NaN" in str(e):
                # a parameter that evaluates to Inf / -Inf / NaN / beyond the double range (1e400): native Simulink
                # rejects such parameter settings; not modelled, so refused (not an engine defect)
                res, rc = _err("UNSUPPORTED", "design", "a block parameter evaluates to a non-finite value (Inf, NaN "
                               "or beyond the double range); such parameter settings are not supported", sha), 1
            else:
                res, rc = _err("INTERNAL", type(e).__name__, str(e)[:500], sha), 1
        except Exception as e:  # noqa: BLE001 -- always answer with a structured record
            res, rc = _err("INTERNAL", type(e).__name__, str(e)[:500], sha), 1
        finally:
            if hasattr(signal, "SIGALRM"):
                signal.setitimer(signal.ITIMER_REAL, 0)
        if not_used:
            res["not_used"] = not_used
        try:
            text = json.dumps(res)
        except Exception as e:  # noqa: BLE001 -- a reply that cannot be written: this request fails, the rest of the batch goes on
            res, rc = _err("INTERNAL", type(e).__name__, str(e)[:500], sha), 1
            text = json.dumps(res)
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
    return rc
