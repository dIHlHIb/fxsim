"""The settings a request left out, with the library's values the run took for them: only those that can change a value, a type or a time of that
design. What is not said: names and looks, diagnostics, an option that is off and adds nothing, and a setting that another choice makes idle
(rounding of a floating-point output, the first point of breakpoints that are written out, a limit that is not switched on)."""

NEVER = frozenset("""LockScale OutMin OutMax VectorParams1D ZeroCross TimeSource DiagnosticForDefault DiagnosticForOutOfRangeInput SampleTimeMode
    RemoveProtectionInput RemoveProtectionIndex BreakpointMin BreakpointMax IndexSearchMethod BreakpointsSpecification BreakpointsDataSource TableSource
    TableSpecification CountHitOutputPort DisplayTime Decimation AssertionFailFcn Script LookupTableObject BitMaskRealWorld""".split())
NOTHING = frozenset(("", "[]", "off", "none", "None", "Dialog", "internal", "inherited", "-1", "Inherit: auto", "Inherit: Inherit via back propagation"))
OF_FIXED_POINT = ("RndMeth", "SaturateOnIntegerOverflow", "InternalRulePriority")   # and every type below the output's
FLOAT = ("double", "single", "boolean", "half")


def _library(kind):
    import blockspec
    import fxsources
    kind = fxsources.TYPE_ALIASES.get(kind, kind)
    if kind in fxsources.DEFAULTS:
        return dict(fxsources.DEFAULTS[kind])
    out = dict(blockspec.DEFAULTS.get(kind, {}))
    out.update(blockspec.JSON_LIBRARY_DEFAULTS.get(kind, {}))
    import library_defaults
    out.update(library_defaults.put_in(kind))
    return out


def _idle(kind, k, at):
    """whether the setting k does nothing beside the other settings at(...) of its block"""
    if k.endswith(("FirstPoint", "Spacing")):
        return at("BreakpointsSpecification") != "Even spacing"
    if k in ("UpperSaturationLimit", "LowerSaturationLimit"):
        return at("LimitOutput") != "on"
    if k in ("Samples", "Offset", "Frequency", "Phase") and at("SineType"):
        return (at("SineType") == "Sample based") != (k in ("Samples", "Offset"))
    if k == "InitialCondition":
        return at("InitialConditionSource") not in ("", "Dialog", "internal")
    if k == "DelayLength":
        return at("DelayLengthSource") not in ("", "Dialog")
    if k == "DelayLengthUpperLimit":
        return at("DelayLengthSource") in ("", "Dialog")
    if k in ("CountFrom", "CountFromType"):
        return at("CountLoadPort") != "on" and at("CountFromType") in ("", "Initial value")
    if k == "OutputDimensions":
        return at("OutputDimensionality") != "Customize"
    if k == "OutputSizes":
        return "Starting index" not in at("IndexOptions")
    if k == "BitMask":
        return at("UseBitMask") == "off"
    if k in ("numBits", "bitIdxRange") and kind == "ExtractBits":
        return ("Range" in at("bitsToExtract")) != (k == "bitIdxRange") or "half" in at("bitsToExtract")
    return False


def used(req, res):
    """{block: {setting: library value}}"""
    import fxsources
    design = req.get("design") if isinstance(req, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict):
        return {}
    told, types, out = res.get("assumed_defaults") or {}, res.get("compiled_types") or {}, {}
    for n, b in blocks.items():
        kind = b.get("type") if isinstance(b, dict) else None
        if not isinstance(kind, str) or kind in ("Inport", "Outport"):
            continue
        library = _library(kind)
        library.update(told.get(n) or {})   # (what the engine says it took goes before the table)
        other = fxsources.PARAM_ALIASES.get(fxsources.TYPE_ALIASES.get(kind, kind), {})
        written = {other.get(k, k) for k in b}
        own = [str(t) for x, t in types.items() if x == n or x.startswith(n + "[")]
        floating = bool(own) and all(t.startswith(FLOAT) for t in own)

        def at(k):
            return str(b.get(k, library.get(k, ""))).strip()
        row = {}
        for k, v in library.items():
            v = str(v)
            if k in written or k in NEVER or k.startswith("_") or _idle(kind, k, at) or v.strip() in NOTHING and k != "SaturateOnIntegerOverflow":
                continue
            if floating and (k in OF_FIXED_POINT or k.endswith("DataTypeStr")) or k == "OutDataTypeStr" and v in FLOAT:
                continue
            row[k] = v
        if row:
            out[n] = {k: row[k] for k in sorted(row)}
    return out
