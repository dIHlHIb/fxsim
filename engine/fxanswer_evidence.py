"""FB3 native evidence holds on the final public answer only."""


def check(q, route):
    if route not in ("pid", "indexed"):
        return
    blocks = q["design"]["blocks"]
    if route == "pid":
        if q.get("diagnostics"):
            from fxgraph_lib import GraphError
            feedback = any(b["type"] == "UnitDelay" for b in blocks.values())
            what = "feedback" if feedback else "standalone"
            error = GraphError("UNSUPPORTED", "diagnostics", "PID diagnostics on " + what
                               + ". The recordings verify signal words but omit the diagnostic counters.")
            error.required_diagnostics_held = q["diagnostics"] is True
            raise error
        return

    # FB3/03, B13-01..06. The native compiler rejected all 18 fractional
    # fixed-point reset controls. A Boolean or integer control is unaffected.
    for wire in q["design"]["lines"]:
        if wire.get("dport", 1) != 2:
            continue
        b = blocks[wire["dst"]]
        mode = b.get("ExternalReset")
        if b["type"] not in ("DiscreteFilter", "DiscreteTransferFcn") or mode not in ("Either", "Falling", "Rising"):
            continue
        ctl = q.get("inputs", {}).get(wire["src"], {})
        if ctl.get("fl") and not ctl.get("type"):
            from fxgraph_lib import GraphError
            raise GraphError("UNSUPPORTED", "inputs." + wire["src"], b["type"] + " " + mode
                             + " reset by fixed. The native compiler rejected fractional fixed-point"
                             " reset inputs in the recorded cases (InvalidResetInputDataType).")
