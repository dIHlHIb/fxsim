import fxgraph_lib as G

INTERNAL = "\x1d"
TYPES = ("TriggerPort", "ResetPort")
PARAMS = {"TriggerPort": {"TriggerType": "rising", "StatesWhenEnabling": "held"}, "ResetPort": {"ResetTriggerType": "rising"}}
EDGES = {"rising": "Rising", "falling": "Falling", "either": "Either"}
INNER = {"TriggerPort": ("Sum", "Gain", "UnitDelay", "EnabledOutport"), "ResetPort": ("Sum", "Gain", "UnitDelay")}
REC = "MATLAB results"


def has(spec):
    return isinstance(spec, dict) and isinstance(spec.get("blocks"), dict) and any(
        isinstance(b, dict) and b.get("type") in TYPES for b in spec["blocks"].values())


def _refuse(where, msg, code="UNSUPPORTED"):
    raise G.GraphError(code, where, msg)


def rewrite(spec, info):
    blocks = dict(spec["blocks"])
    lines = [dict(ln) for ln in spec.get("lines", [])]
    ports = [(n, b) for n, b in blocks.items() if isinstance(b, dict) and b.get("type") in TYPES]
    seen = {}
    for n, b in ports:
        t = b["type"]
        where = "design.blocks." + n
        if "/" not in n:
            _refuse(where, "a %s must sit inside a subsystem level (S/Trigger, S/Reset)" % t, "BAD_PARAM")
        extra = sorted(set(b) - {"type"} - set(PARAMS[t]))
        if extra:
            _refuse(where + "." + extra[0], "unknown parameter %s for %s (accepted: %s)"
                    % (extra[0], t, ", ".join(PARAMS[t])), "BAD_PARAM")
        if t == "TriggerPort" and str(b.get("StatesWhenEnabling", "held")).strip() != "held":
            _refuse(where + ".StatesWhenEnabling", "TriggerPort StatesWhenEnabling %r: 'held' is supported (%s)"
                    % (b.get("StatesWhenEnabling"), REC))
        key = next(iter(PARAMS[t]))
        kind = str(b.get(key, PARAMS[t][key])).strip()
        if kind not in EDGES:
            _refuse(where + "." + key, "%s %s %r: rising, falling and either are supported (%s); %s"
                    % (t, key, kind, REC, "function-call triggers are not supported" if kind == "function-call"
                       else "this configuration is not supported yet (not verified against MATLAB)"))
        S = n.rsplit("/", 1)[0]
        if S in seen:
            _refuse(where, "two trigger / reset ports in %s: one per subsystem is supported" % S, "BAD_PARAM")
        seen[S] = (n, t, kind)
        inner = [x for x in blocks if x.startswith(S + "/") and x != n]
        for x in inner:
            bt = blocks[x].get("type") if isinstance(blocks[x], dict) else None
            if "/" in x[len(S) + 1:]:
                _refuse("design.blocks." + x, "a subsystem nested in the %s subsystem %s: not supported yet"
                        % ("triggered" if t == "TriggerPort" else "resettable", S))
            if bt not in INNER[t]:
                _refuse("design.blocks." + x, "%s inside the %s subsystem %s: supported with %s only (%s); this "
                        "configuration is not supported yet" % (bt, "triggered" if t == "TriggerPort" else "resettable", S,
                                                          ", ".join(INNER[t]), REC))
            if str(blocks[x].get("SampleTime", "-1")).strip() not in ("-1", ""):
                _refuse("design.blocks.%s.SampleTime" % x, "a block with its own SampleTime inside the subsystem %s: "
                        "not supported yet (blocks there inherit)" % S)
            if bt == "UnitDelay" and len(str(blocks[x].get("InitialCondition", "0")).strip().strip("[]").replace(
                    ",", " ").replace(";", " ").split()) > 1:

                _refuse("design.blocks.%s.InitialCondition" % x, "a Unit Delay with the initial condition %s in the "
                        "subsystem %s: one scalar value is supported (%s); this configuration is not supported yet (not verified against MATLAB)"
                        % (blocks[x].get("InitialCondition"), S, REC))
            if bt == "EnabledOutport":
                if str(blocks[x].get("OutputWhenDisabled", "held")).strip() != "held":

                    _refuse("design.blocks.%s.OutputWhenDisabled" % x, "a triggered subsystem's output with "
                            "OutputWhenDisabled %r: 'held' is supported (%s); this configuration is not supported yet (not verified against MATLAB)"
                            % (blocks[x].get("OutputWhenDisabled"), REC))
                if str(blocks[x].get("InitialOutput", "[]")).strip() not in ("[]", "0", ""):
                    _refuse("design.blocks.%s.InitialOutput" % x, "InitialOutput %s: only the default (0) was "
                            "supported (%s)" % (blocks[x].get("InitialOutput"), REC))
        if any(isinstance(blocks.get(x), dict) and blocks[x].get("type") in ("EnablePort", "ActionPort")
               for x in inner):
            _refuse(where, "a trigger / reset port together with an enable or action port: not supported yet")
        src = [ln for ln in lines if ln.get("dst") == n]
        if len(src) != 1:
            _refuse(where, "the %s takes exactly one control line" % t, "BAD_CONNECTION")
        info.setdefault("trigger_ctrl", []).append((n, (src[0]["src"], int(src[0].get("sport", 1)))))

        pre = INTERNAL + "trg_" + n.replace("/", "_") + "_"
        if t == "TriggerPort":

            blocks[pre + "z0"] = {"type": "Constant", "Value": "0", "OutDataTypeStr": "uint8"}
            blocks[pre + "one"] = {"type": "Constant", "Value": "1", "OutDataTypeStr": "uint8"}
            blocks[pre + "first"] = {"type": "UnitDelay", "InitialCondition": "0"}
            blocks[pre + "edge"] = {"type": "Delay", "DelayLength": "1", "InitialCondition": "1",
                                    "ExternalReset": EDGES[kind]}
            info.setdefault("trig_delays", set()).add(pre + "edge")
            blocks[pre + "e"] = {"type": "LogicalOperator", "Operator": "AND", "Inputs": "2"}
            lines = [ln for ln in lines if ln.get("dst") != n]
            lines += [{"src": pre + "z0", "dst": pre + "edge"},
                      dict({"src": src[0]["src"], "dst": pre + "edge", "dport": 2},
                           **({"sport": src[0]["sport"]} if "sport" in src[0] else {})),
                      {"src": pre + "one", "dst": pre + "first"},
                      {"src": pre + "edge", "dst": pre + "e"}, {"src": pre + "first", "dst": pre + "e", "dport": 2},
                      {"src": pre + "e", "dst": n}]
            blocks[n] = {"type": "EnablePort", "StatesWhenEnabling": "held"}
        else:
            lines = [ln for ln in lines if ln.get("dst") != n]
            blocks.pop(n)
            for x in inner:
                if blocks[x].get("type") == "UnitDelay":
                    ic = blocks[x].get("InitialCondition", "0")
                    nb = {"type": "Delay", "DelayLength": "1", "InitialCondition": ic, "ExternalReset": EDGES[kind]}
                    blocks[x] = nb
                    info.setdefault("trig_delays", set()).add(x)
                    lines.append(dict({"src": src[0]["src"], "dst": x, "dport": 2},
                                      **({"sport": src[0]["sport"]} if "sport" in src[0] else {})))
    return dict(spec, blocks=blocks, lines=lines)


def post_compile(d, info, port_block):
    for n, (s, sp) in info.get("trigger_ctrl", []):
        t = d.otype.get(port_block(info, s, sp, "design.blocks." + n))
        if tuple(t or ()) != (1, 8, 0):
            _refuse("design.blocks." + n, "a trigger / reset control of type %s: an int8 control is supported (%s); "
                    "convert it to int8 (Data Type Conversion) or this configuration is not supported yet (not verified against MATLAB)"
                    % (d.type_str(port_block(info, s, sp, "design.blocks." + n)) if t else t, REC))
        if getattr(d, "multirate", False):
            _refuse("design.blocks." + n, "a triggered / resettable subsystem in a multirate design: not supported yet")
