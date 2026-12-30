"""A checked script for a new answer. The preview calls the same writers."""
import os
import re
from fxcopy import request as deepcopy

import fxgraph_lib as G
import fxrequest


def no_script(q, route, original=None):
    """the refusal of a design that fxgraph answers and no writer of scripts holds: which block, and what to do instead"""
    blocks = q["design"]["blocks"]
    at = str(getattr(original, "where", "")).split(".")
    n = at[2] if at[:2] == ["design", "blocks"] and len(at) > 2 and at[2] in blocks and blocks[at[2]].get("type") != "Outport" else next(
        (m for m, b in blocks.items() if b.get("type") not in ("Inport", "Outport", "Constant")), None)
    where = "design.blocks." + n if n else "design"
    of = "%s (%s)" % (n, blocks[n].get("type")) if n else "this design"
    if route == "library":
        import library_defaults
        plain = library_defaults.candidate(q)
        out = sorted("%s.%s" % (m, k) for m, b in blocks.items() for k in b if plain is not None and k not in plain["design"]["blocks"][m])
        if out:
            return G.GraphError("UNSUPPORTED", "design.blocks." + out[0], "fxgraph answers this design, fxexport does not write it with settings spelled out that stand at "
                                "the library's value: leave out %s, which changes nothing, and ask again" % ", ".join(out[:8]))
    if route == "sources":
        import fxsource_front
        n = fxsource_front.candidate(q)
        return G.GraphError("UNSUPPORTED", "design.blocks." + n, "fxgraph answers the %s %s straight into a filter, fxexport cannot write it yet: put an Inport of type double "
                            "in its place and give it the source's samples as inputs (fxgraph gives them, with an Outport at the source)" % (blocks[n]["type"], n))
    return G.GraphError("UNSUPPORTED", where, "fxgraph answers this design, fxexport cannot write it yet: %s stands in a composition that has no check script. The answer of fxgraph "
                        "stands: build the model in Simulink from the same blocks and hold its outputs against `outputs`; or export the part of the design without it" % of)


def words(result):
    """what an answer says of its outputs, without the notes that one rule writes there and another does not"""
    return {n: {k: v[k] for k in ("type", "ints", "hex") if k in v} for n, v in result["outputs"].items()}


def own_text(q, result, name):
    """The check script of a design whose formulas fxsim has reckoned: the model holds the text of the request, not the numbers, so that Simulink's word does not
    hang on ours. Only the general script writes a setting as it stands."""
    import fxany_script
    form = deepcopy(in_port_order(result.get("_form") or q))
    n, k, _, _ = result["_texts"][0]
    built = None
    if all(str(form["design"]["blocks"].get(m, {}).get(s)) == numbers for m, s, numbers, _ in result["_texts"]):
        for m, s, _, text in result["_texts"]:
            form["design"]["blocks"][m][s] = text
        built = fxany_script.package(dict({f: v for f, v in form.items() if f in ("design", "inputs", "hw", "nsteps", "stop_time")}, name=name), result)
    if built is None:
        raise G.GraphError("UNSUPPORTED", "design.blocks.%s.%s" % (n, k), "fxgraph answers this design, fxexport cannot write it with this formula: only the general check script holds its "
                           "text, and this design does not go into it: write the numbers")
    return built


def in_port_order(q):
    """the design with its Inports, and its Outports, standing in the order of their port numbers: a writer that takes them as they stand takes them right (FX116 F11)"""
    blocks = q["design"]["blocks"]
    turn = {k: iter(G.ordered_ports(blocks, k)) for k in ("Inport", "Outport")}
    names = [next(turn[b["type"]]) if b.get("type") in turn else n for n, b in blocks.items()]
    return q if names == list(blocks) else dict(q, design=dict(q["design"], blocks={n: blocks[n] for n in names}))


def turned(q):
    """whether the request numbers its ports in another order than they stand in"""
    blocks = q["design"]["blocks"]
    return any(G.ordered_ports(blocks, k) != [n for n, b in blocks.items() if b.get("type") == k] for k in ("Inport", "Outport"))


def numbered(q):
    """whether the request writes the number of a port of which there are two or more: then the preview asks the writer itself"""
    kinds = [(b["type"], "Port" in b) for b in q["design"]["blocks"].values() if b.get("type") in ("Inport", "Outport")]
    return any((k, True) in kinds and sum(x[0] == k for x in kinds) > 1 for k in ("Inport", "Outport"))


def right_ports(asked, form, built):
    """The way out of every writer: the root ports that the script makes, name and number, against the numbers of the request. Another one is refused, never written: the
    script feeds and reads its ports by name, so its own PASS would not show it (V03 of 28 December 2026)."""
    blocks = asked["design"]["blocks"]
    if not any("Port" in b for b in blocks.values() if b.get("type") in ("Inport", "Outport")):
        return built
    text = built[0]["main.m"].decode("ascii", "replace")
    call = text[:text.find("\nfunction ")] if "\nfunction " in text else text
    # a block: its name, its library or kind (one of the writers gives two), then its settings in braces; a wire has no braces there
    rows, standing = list(re.finditer(r"\{'([^'/]+)','([^']*)'(?=,(?:'[^']*',)?\{)", call)), list(form["design"]["blocks"])
    counted = re.match(r"fx(any|loop|84mix)\(", call) is not None   # (these name the blocks b1, b2 as they stand, whatever the request calls its own)
    for kind, library in (("Inport", ("Inport", "In1")), ("Outport", ("Outport", "Out1"))):
        want, made = G.ordered_ports(blocks, kind), []
        for i, m in enumerate(rows):
            if m[2].split("/")[-1] not in library:
                continue
            number = re.search(r"'Port','([0-9]+)'", call[m.end():rows[i + 1].start() if i + 1 < len(rows) else len(call)])
            place = re.fullmatch(r"b([0-9]+)", m[1]) if counted else None
            name = standing[int(place[1]) - 1] if place and int(place[1]) <= len(standing) else m[1]
            made.append((int(number[1]) if number else len(made) + 1, name))
        made = [n for _, n in sorted(made)]
        # (no root port of this kind is made: the samples come from the workspace of the model, or go there, by name)
        if made and made != want or not made and len(want) > 1 and turned(asked) and "Workspace" not in text:
            raise G.GraphError("UNSUPPORTED", "design.blocks.%s.Port" % want[0], "this script cannot write these port numbers yet: leave Port out%s" % (
                ", or number " + " and ".join("%s %d" % (n, i) for i, n in enumerate(made, 1)) if sorted(made) == sorted(want) else ""))
    return built


def checked(q, result, name, original, script, *, preview=False):
    asked = result.get("_asked") or q
    built = _checked(q, result, name, original, script, preview=preview)
    right_ports(asked, in_port_order(result.get("_form") or q), built)
    return built


def _checked(q, result, name, original, script, *, preview=False):
    """(files, summary, whether only the script mode gives them): the one way to a check script, for the preview and for the export. `preview` is handed to
    the writer: no package leaves the engine then"""
    if result.get("_texts"):
        return own_text(q, result, name) + (False,)
    q = in_port_order(result.get("_form") or q)
    try:
        return package(q, result["_region"], name, result, original, preview=preview) + (False,)
    except G.GraphError as error:
        import fxroutes
        check = "step_control" if result["_region"] == "steps" else "table_check" if result["_region"] == "laboratory" and fxroutes.table_request(q) else None
        if error.code != "UNSUPPORTED" or check is None:
            raise
        try:
            files, summary = package(q, check, name, result, original)
        except (G.GraphError, ValueError, ArithmeticError, LookupError, TypeError):
            raise error from None
        if not script:
            raise G.GraphError("UNSUPPORTED", "mode", "the check script of this design is written in one mode only: ask again with \"mode\": \"script\"") from None
        return files, summary, True


def package(q, route, name, result, original=None, *, preview=False):
    """Only the compiler that supplied the new answer may issue a checker."""
    req = {k: v for k, v in q.items() if k not in ("engine", "outputs", "diagnostics", "detail")}
    req["name"] = name
    if route == "control_cells":
        import fxcontrol_cells
        built = fxcontrol_cells.route(req, None, lambda emit: emit(req))
        if built is not None:
            return built
    if route in ("tables", "table_check"):
        import fxtable_export
        plan = fxtable_export.prepare(req, result if route == "table_check" else None)
        if plan is not None:
            return fxtable_export.package(req, plan)
    if route == "step_control":
        # A script for an earlier simulation needs the same grid, words and clock.
        import fxcontrol_cells
        import fxregion_api
        other = fxcontrol_cells.route(q, fxregion_api.MAX_WORK, None)
        if other is not None and other["outputs"] == result["outputs"]:
            return package(q, "control_cells", name, other)
    if route == "steps" and result.get("_step_export"):
        import fxloop_export
        return fxloop_export.package(req, result["_step_export"])
    if route == "biquad":
        import fxsos
        return fxsos.route(req, None, None, lambda emit: emit(req))
    if route == "explicit":
        import fxexplicit_graph
        built = fxexplicit_graph.route(req, None, None, lambda emit: emit(req))
        if built is not None:
            return built
    if route == "elements":
        # (a vector taken apart: the writer for vectors, where it comes to the same words by its own way)
        import fxexplicit_graph
        import fxregion_api
        plain = {k: v for k, v in q.items() if k != "outputs"}
        other = fxexplicit_graph.route(plain, fxregion_api._inputs, fxregion_api.MAX_WORK, None)
        if other is not None and words(other) == words(result):
            return package(plain, "explicit", name, other, original)
    if route == "loop" and not fxrequest.constant_outputs(req["design"], result.get("compiled_types")):   # (its check asks for every sample of every output)
        import fxloop_script
        return fxloop_script.package(req, result)
    if route in ("ideal", "laboratory"):
        import fxideal
        import fxideal_script
        from fxregion_api import MAX_WORK
        plan = fxideal.scripted(q, MAX_WORK, result) if route == "laboratory" else None
        if route == "ideal":
            found = fxideal.solve(q, MAX_WORK)
            if found:
                plan = found[0]
        if plan:
            return fxideal_script.package(req, plan)
    # Keep the N1 verdict on existing laboratory answers. The explicit
    # writer can also check a timed plan against the original words.
    if route == "laboratory":   # (asked for the verdict too: export.possible must say what fxexport does)
        import fxstate
        if fxstate.candidate(req, timed=True):
            import fxstate_script
            try:
                return fxstate_script.package(req, timed=True, expected=result["outputs"])
            except G.GraphError:
                pass
    if route == "time_products":
        import fxstate_script
        return fxstate_script.package(req, timed=True)
    if route == "floating":
        import fxstate_script
        return fxstate_script.package(req)
    if route == "composed":
        import fxmixed_script
        return fxmixed_script.package(req)
    if route == "rates":
        import fxrate_script
        return fxrate_script.package(req)
    if route == "dialog":
        import fxdialog_script
        return fxdialog_script.package(req)
    if route in ("controlled", "scalar"):
        import fxscript
        import fxcontrolled
        blocks = req["design"]["blocks"]
        control = fxcontrolled.candidate(blocks) if route == "controlled" else None
        return fxscript.package(req, control, fxrequest.scalar_block(req["design"]))
    if route == "channels":
        import fxchannel_export
        plan = fxchannel_export.prepare(req)
        if plan is not None:
            return fxchannel_export.package(req, plan)
    if route == "periods":
        import fxperiod_export
        plan = fxperiod_export.prepare(req)
        if plan is not None:
            return fxperiod_export.package(req, plan)
    import fxany_script
    built = fxany_script.package(req, result)
    if built is not None:
        return built
    if route == "any":   # (the first reading answered it and only its writer refused: that refusal stands)
        if getattr(original, "where", None) == "engine" and q.get("engine") in ("auto", "python", "c"):
            if not any(b.get("type") == "Outport" for b in q["design"]["blocks"].values()):
                raise G.GraphError("UNSUPPORTED", "design", "A check script needs an Outport. Connect an Outport to the signal to check and export again.")
            raise no_script(q, route, original)
        raise original
    raise no_script(q, route, original)


def verdict(q, result, original=None):
    route = result["_region"]
    if result.get("_texts"):
        try:
            checked(q, result, "fxpreview", original, True, preview=True)
        except G.GraphError as error:
            return dict(possible=False, code=error.code, where=error.where, message=error.message)
        return dict(possible=True, format="script", next_step="Run fxexport with a valid model name and a new output directory")
    if result["_region"] == "pid":
        import pid_dialog
        import pid_script
        no = dict(possible=False, code="UNSUPPORTED", where="design.blocks." + pid_dialog.controller(q), message=pid_dialog.EXPORT)
        try:
            G.check_request_fields(dict(q, mode="script"), ("design", "inputs", "hw", "nsteps", "mode", "engine", "outputs", "detail", "diagnostics"))
            pid_script.program("fxpreview", q, result)
        except G.GraphError as error:
            return dict(no, message="%s Here not even that: %s" % (pid_dialog.EXPORT, error.message))
        except (ValueError, LookupError, TypeError, StopIteration, ArithmeticError):
            return no
        # (a draft is no check that the export vouches for: possible stays false, and the call that writes it is named)
        return dict(no, draft=True, next_step="Run fxexport with \"mode\": \"script\", a valid model name and a new output directory: it writes a draft")
    if result["_region"] == "pid_loop":
        return result["export"]
    # (asked first: the general script stands on the reply that is there; the other writers work the design out a second time. fxexport asks them first)
    import fxany_script
    if not numbered(result.get("_asked") or q) and fxany_script.package(dict({k: v for k, v in fxrequest.one_name(q).items() if k in ("design", "inputs", "hw", "nsteps", "stop_time")}, name="fxpreview"), result) is not None:
        return dict(possible=True, format="script", next_step="Run fxexport with a valid model name and a new output directory")
    try:
        only_script = checked(deepcopy(q), result, "fxpreview", original, True, preview=True)[2]
    except G.GraphError as error:
        return dict(possible=False, code=error.code, where=error.where, message=error.message)
    except (ValueError, ArithmeticError, LookupError, TypeError):
        return dict(possible=False, code="UNSUPPORTED", where="design",
                    message=no_script(q, route, original).message)
    return dict(possible=True, format="script",
                next_step="Run fxexport with \"mode\": \"script\", a valid model name and a new output directory" if only_script else
                "Run fxexport with a valid model name and a new output directory")


def write(req, root, original):
    """Rerun simulation on the original design before creating any path."""
    import fxregion_api as api
    import fxroutes
    import pid_dialog
    pid = pid_dialog.controller(req)
    if pid is not None:
        if req.get("mode") != "script":
            raise G.GraphError("UNSUPPORTED", "design.blocks."+pid, pid_dialog.EXPORT)
        import fxpid
        import pid_script
        return pid_script.publish(req, root, lambda q: fxpid.answer(q, pid, api._inputs, api.MAX_WORK))
    if (not isinstance(req, dict) or req.get("mode", "auto") not in ("auto", "script")
            and req.get("mode") not in ("model_only", "verified")):
        raise original
    # (these designs are written as a script main.m; what only the export of a model takes is named, once it is known that the design itself goes)
    other = sorted(req.keys() - {"name", "out", "mode", "design", "inputs", "hw", "nsteps", "stop_time", "engine"}) + (
        ["mode"] if req.get("mode", "auto") not in ("auto", "script") else [])
    q = {k:v for k,v in req.items() if k not in ("name","out","mode") and k not in other}
    try:
        _, _, old, hit, refusal = api.established(deepcopy(q), None)
    except G.GraphError as prior:
        try:
            result = fxroutes.resolve(q, prior, api._inputs, api.MAX_WORK, api.float_options)
        except G.GraphError as refusal:
            # (the door of the packages does not know the script mode and says so before it reads the design: what is wrong with the design is the reason)
            if original.where == "engine" and req.get("engine") in ("auto", "python", "c"):
                raise refusal   # a valid script engine, so report the design or backend restriction
            raise original if refusal is prior and not (req.get("mode") == "script" and original.where == "mode") else refusal
    else:
        if refusal and req.get("mode") == "script" and original.where == "mode":
            raise refusal
        if hit or refusal:
            raise original
        result = dict(old, _region="table_check" if req.get("mode") == "script" and fxroutes.table_request(q) else "any")
    import told_values
    told_values.stated(q, result)
    unknown = [k for k in other if k not in ("mode", "replace", "settings", "library_paths", "fixed_step", "observe")]
    if unknown:
        raise G.GraphError("BAD_PARAM", unknown[0], "unknown request field %s" % unknown[0])
    if other:
        raise G.GraphError("UNSUPPORTED", other[0], "this design is exported as a script, main.m, which takes no %s: leave it out" % other[0])
    out = req.get("out")
    if not isinstance(out, str) or not out:
        raise G.GraphError("MISSING_FIELD", "out", "Choose a fresh output directory")
    target = os.path.realpath(os.path.join(root, out))
    if os.path.commonpath([target, root]) != root or target == root:
        raise G.GraphError("BAD_PARAM", "out", "Write inside the project directory")
    try:
        files, summary, _ = checked(q, result, req.get("name"), original, req.get("mode") == "script")
    except (ValueError, ArithmeticError, LookupError, TypeError):
        raise no_script(q, result["_region"], original) from None
    try:
        os.makedirs(target)
    except FileExistsError:
        raise G.GraphError("OUT_EXISTS", "out", "Choose a new output directory") from None
    try:
        with open(os.path.join(target, "main.m"), "xb") as stream:
            stream.write(files["main.m"])
    except OSError as error:
        raise G.GraphError("WRITE_FAILED", "out", str(error)) from None
    return dict(status="ok", out=os.path.relpath(target, root), out_abs=target, **summary)
