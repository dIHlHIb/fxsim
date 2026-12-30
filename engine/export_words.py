"""What is certain about the export of an answered design before anybody asks for it: the answer then says that engine/fxexport will refuse the design, and
why. It speaks only where the refusal is sure; a design without this field may be exported, and nearly always is."""


from operator import ne


def _nan(y, kind):
    n = 16 if kind == "double" else 8
    top, low = (0x7FF, 52) if kind == "double" else (0xFF, 23)
    words = y.get("hex") or ()
    # the first three digits hold the whole exponent of a double, and of a single all of it but one bit: most signals have few different ones, and only the
    # words that begin like a NaN are read in full
    first = {h[:3] for h in words if len(h) == n}
    risky = {p for p in first if int(p, 16) & 0x7F8 == 0x7F8}
    for h in words if risky or any(len(h) != n for h in words) else ():
        v = int(h, 16) & ((1 << (4 * n - 1)) - 1)
        if v >> low == top and v & ((1 << low) - 1):
            return True
    vals = y.get("vals") or ()
    return any(map(ne, vals, vals))


def _table_of_doubles(blocks, res):
    """a Direct Lookup Table whose table has the type of its numbers, double"""
    for n, b in sorted(blocks.items()):
        if b.get("type") == "DirectLookupND" and str(b.get("TableDataTypeStr", "Inherit: Inherit from 'Table data'")).startswith("Inherit") and \
                (res.get("compiled_types") or {}).get(n) == "double":
            return n
    return None


def refused(req, res):
    """{"possible": False, "why": ..., "write": [ways]}, or what the general check script can do instead of a package, or None"""
    no = _refused(req, res)
    if no:
        try:
            import fxany_script
            q = {k: v for k, v in req.items() if k in ("design", "inputs", "hw", "nsteps", "stop_time")}
            if fxany_script.package(dict(q, name="fxpreview"), res) is not None:
                return {"possible": True, "format": "script", "next_step": "Run fxexport with a valid model name and a new output directory: it writes main.m, "
                        "which builds the model and compares every word"}
        except Exception:   # (nothing certain)
            pass
    return no


def _refused(req, res):
    try:
        import parameter_door
        design = req["design"]
        blocks = {n: b for n, b in design["blocks"].items() if isinstance(b, dict)}
        tags = sorted(n for n, b in blocks.items() if b.get("type") in ("Goto", "From"))
        if tags:
            return {"possible": False, "why": "fxexport writes no Goto and From blocks (%s): draw the lines" % ", ".join(tags[:6])}
        import fxsources
        for n, b in sorted(blocks.items()):   # (the same list as in engine/fxexport, _no_export_yet)
            t = b.get("type")
            source = isinstance(t, str) and fxsources.TYPE_ALIASES.get(t, t) in fxsources.OPEN
            if source or t in ("Relay", "SaturationDynamic", "DeadZoneDynamic"):
                return {"possible": False, "why": "not yet: fxexport cannot write a %s (%s): %s" % (
                    t, n, "feed its samples through an Inport" if source else "build it from blocks for the export")}
        wide = _table_of_doubles(blocks, res)
        if wide:
            return {"possible": False, "why": "not yet: the table of the Direct Lookup %s has type double: write TableDataTypeStr" % wide}
        odd = sorted(n for n, b in blocks.items() if b.get("type") == "Math" and str(b.get("Operator", "")).strip() in ("square", "magnitude^2") and
                     str(b.get("RndMeth", "Floor")).strip() != "Floor")
        if odd:
            return {"possible": False, "why": "fxexport writes a Math Function square or magnitude^2 with RndMeth Floor only (%s); another rounding gives other values" % ", ".join(odd[:6])}
        for group, what in ((req.get("inputs") or {}, "input"), (res.get("outputs") or {}, "output")):
            for n, y in sorted(group.items()):
                if isinstance(y, dict) and y.get("type") in ("double", "single") and _nan(y, y["type"]):
                    return {"possible": False, "why": "the %s %s holds a NaN, and fxexport writes no such design" % (what, n)}
    except Exception:   # (nothing certain)
        pass
    return None
