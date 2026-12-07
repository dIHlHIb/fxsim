"""Write a flat catalog diagram without requiring a behavioral prediction."""
import hashlib
import json
import re
import sys
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree as ET

import fxexport_lib as E
import fxgraph_lib as G

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fxsim import _model
from fxsim._model import cannot_simulate
from fxsim._mbuild import ADD, FROM, IN, SUM, State
from fxsim._backend import FxError
from fxsim._msave import restore_block


def masked_ram(source, params, name):
    """Translate graph parameters for structural delivery while retaining native mask values."""
    memory = params.pop("RAMType", None)
    if memory is not None:
        if not isinstance(memory, str) or memory not in E._RAM_LIB:
            raise G.GraphError("UNSUPPORTED_EXPORT", name + ".RAMType", "Unknown masked RAM architecture.")
        expected = E._RAM_LIB[memory][0]
        if source and source != expected:
            raise G.GraphError("BAD_PARAM", name + ".RAMType", "RAMType conflicts with the library path.")
        source = expected
    source = source or E._RAM_LIB["Simple dual port"][0]
    if str(params.pop("RAMInitialValue", "0")).strip() != "0":
        raise G.GraphError("UNSUPPORTED_EXPORT", name + ".RAMInitialValue", "The masked RAM initializes to zero.")
    if "WriteOutputValue" in params and source != E._RAM_LIB["Single port"][0]:
        if params.pop("WriteOutputValue") != "New data":
            raise G.GraphError("UNSUPPORTED_EXPORT", name + ".WriteOutputValue", "Unsupported masked RAM write mode.")
    for key, mask in (("AddressBits", "ram_size"), ("WriteOutputValue", "dout_type")):
        if key in params:
            value = params.pop(key)
            if key == "AddressBits" and str(value).strip() == "Inherit: from address":
                raise G.GraphError("UNSUPPORTED_EXPORT", name + ".AddressBits", "This structural writer requires a masked RAM.")
            if mask in params and str(params[mask]) != str(value):
                raise G.GraphError("BAD_PARAM", name + "." + mask, "Conflicting RAM mask and graph parameter values.")
            params[mask] = value
    return source


def native_model(req, reason):
    name = req.get("name")
    if not E.model_name_ok(name):
        raise G.GraphError("BAD_PARAM", "name", "Expected a Simulink model name.")
    design = req.get("design")
    if not isinstance(design,dict) or not isinstance(design.get("blocks"),dict):
        raise G.GraphError("MISSING_FIELD","design.blocks","A catalog diagram needs a block mapping.")
    if any(not isinstance(b,dict) or not isinstance(b.get("type"),str) for b in design["blocks"].values()):
        raise G.GraphError("BAD_PARAM","design.blocks","Every block needs a type.")
    if not isinstance(design.get("lines",[]),list) or any(not isinstance(line,dict) for line in design.get("lines",[])):
        raise G.GraphError("BAD_CONNECTION","design.lines","Expected a list of connections.")
    if not isinstance(req.get("settings",{}),dict) or not isinstance(req.get("library_paths",{}),dict):
        raise G.GraphError("BAD_PARAM","model","Expected a mapping of model settings and library paths.")
    try:
        State(name).configure(req.get("settings",{}))
    except FxError as exc:
        raise G.GraphError(exc.code,exc.where,exc.message) from None
    if set(design) - {"blocks", "lines"} or req.get("observe"):
        raise G.GraphError("UNSUPPORTED_EXPORT", "design", "A catalog-only package takes a flat diagram.")
    blocks = design["blocks"]
    paths = {v["kind"]: k for k, v in _model.CATALOG.items() if k not in (ADD, FROM, _model.NCO_SOURCE)}
    kinds = {n: b["type"] for n, b in blocks.items()}
    ports = {kind: G.ordered_ports(blocks, kind) for kind in ("Inport", "Outport")}
    settings = dict(req.get("settings", {}))
    sources = req.get("library_paths", {})
    if set(sources) - blocks.keys():
        raise G.GraphError("BAD_PARAM", "library_paths", "Unknown model block.")
    components = {}
    for key, val in settings.items():
        if key in ("FixedStep", "StopTime", "StartTime", "SolverMode"):
            components[key] = str(val)
    if "StopTime" not in components and "stop_time" in req:
        components["StopTime"] = str(req["stop_time"])
    step = str(components.get("FixedStep","auto"))
    if not settings:
        # JSON Inports have a declared unit period when their SampleTime is omitted.
        clocks = [str(blocks[n].get("SampleTime", "1")) for n in ports["Inport"]]
        if len(set(clocks)) == 1 and re.fullmatch(r"[0-9.eE+/-]+", clocks[0]):
            step = clocks[0]
    if "fixed_step" in req:
        step = str(req["fixed_step"])
        try:
            if Fraction(step) <= 0:
                raise ValueError
        except (ValueError,ZeroDivisionError):
            raise G.GraphError("BAD_PARAM","fixed_step","Expected a positive solver period.") from None
    if "nsteps" in req and "StopTime" not in components:
        if step == "auto" or type(req["nsteps"]) is not int or req["nsteps"] < 1:
            raise G.GraphError("BAD_PARAM", "nsteps", "A step-count horizon needs a positive model step.")
        components["StopTime"] = str((req["nsteps"]-1)*Fraction(step))
    solver = {"FixedStep":step, "StopTime":"10", "SolverMode":"SingleTasking", **components}
    seed = hashlib.sha256(E._canon(req["design"]).encode()).hexdigest()
    builder, system = E._Builder(seed), E._System(None)
    ids = {n: i for i,n in enumerate(blocks,1)}
    refs = []
    port_counts = {}
    for n, block in blocks.items():
        E._check_name(n, "design.blocks")
        source = sources.get(n, paths.get(kinds[n]))
        params = {k:v for k,v in block.items() if k != "type"}
        if kinds[n] == "HDLRAM":
            source = masked_ram(sources.get(n), params, n)
        # A workspace source uses an Inport in the simulation adapter only.
        adapted_source = source == FROM and kinds[n] == "Inport"
        lookup = IN if adapted_source else source
        entry = _model.CATALOG.get(lookup)
        if "/" in n or entry is None or entry["kind"] != kinds[n]:
            raise G.GraphError("UNSUPPORTED_EXPORT", n, "No flat catalog block for this library path and type.")
        extra = {"Position"}
        if adapted_source:
            extra.update(_model.CATALOG[FROM]["params"])
        unknown = params.keys() - set(entry["params"]) - extra
        if unknown:
            raise G.GraphError("UNSUPPORTED_EXPORT", n, "Unknown catalog parameter " + sorted(unknown)[0])
        if any(not isinstance(v,(str,int,float)) for k,v in params.items() if k!="Position"):
            raise G.GraphError("BAD_PARAM", n, "Expected a scalar dialog value.")
        if "Position" in params and not (isinstance(params["Position"],list) and len(params["Position"])==4
                                          and all(type(x) is int for x in params["Position"])):
            raise G.GraphError("BAD_PARAM", n+".Position","Expected four integer coordinates.")
        et = kinds[n]
        if et == "HDLRAM":
            bt, lib = "Reference", next(lib for lib in E._RAM_LIB.values() if lib[0] == source)
        elif et in ports or et in ("FromWorkspace", "Ground"):
            bt, lib = et, None
        else:
            bt, lib = E.TEMPLATES[et][:2]
        if et == "Inport" and not settings:
            params.setdefault("SampleTime","1")
            if "OutDataTypeStr" not in params and n in req.get("inputs",{}):
                rec=req["inputs"][n]
                dtype=_model._input_type(rec)
                if dtype:
                    params["OutDataTypeStr"]=dtype
        if et in ports:
            params["Port"] = str(ports[et].index(n)+1)
        sid = ids[n]
        try:
            counts = _model.structural_ports(entry, params, n)
        except FxError as exc:
            raise G.GraphError(exc.code, exc.where, exc.message) from None
        if counts is not None:
            port_counts[n] = counts
        if et == "HDLRAM":
            port_counts[n] = (entry["inputs"], entry["outputs"])
        nin, nout = counts or (None, None)
        xml = E._block_xml(bt,n,sid,[],sid,builder.pos(sid),nin=nin,nout=nout,lib=lib)
        block_xml = ET.fromstring(xml)
        restore_block(block_xml, {"source":source,"params":params}, params)
        system.blocks.append((sid,ET.tostring(block_xml,encoding="unicode")+"\n"))
        if lib:
            ref = source if source == _model.NCO_SOURCE else lib[0]
            refs.append(("$bdroot/"+n,ref,str(sid)))
    used = set()
    for line in design.get("lines", []):
        if set(line)-{"src","dst","sport","dport"} or any(line.get(k) not in ids for k in ("src","dst")):
            raise G.GraphError("BAD_CONNECTION","design.lines","Unknown endpoint or field.")
        src,dst = line["src"],line["dst"]
        sp,dp = line.get("sport",1),line.get("dport",1)
        if any(type(v) is not int or v<1 for v in (sp,dp)) or (dst,dp) in used:
            raise G.GraphError("BAD_CONNECTION","design.lines","Invalid or multiply driven port.")
        if (src in port_counts and sp > port_counts[src][1]) or (dst in port_counts and dp > port_counts[dst][0]):
            raise G.GraphError("BAD_CONNECTION","design.lines","Line refers to an absent port.")
        used.add((dst,dp))
        system.lines.setdefault((ids[src],sp),[]).append((ids[dst],dp))
    part="simulink/systems/system_root.xml"
    input_names=[n for n in ports["Inport"] if sources.get(n)!=FROM]
    parts=E._model_parts(seed,name,solver,E.hw_profile(req.get("hw",{}))[1],ports["Outport"],refs,[part],root_in=input_names)
    parts[part]=E._system_xml(system,E._p("SIDHighWatermark",len(blocks)))
    cfg="simulink/configSet0.json"
    config=json.loads(parts[cfg])
    for comp in config["_properties"]["Components"]["_elements"]:
        if comp["_object_class"].endswith(".DataIOCC"):
            for k,v in settings.items():
                if k not in components and k not in {"Solver","SolverType","DataTypeOverride","MinMaxOverflowLogging"}:
                    comp["_properties"][k]=v
    parts[cfg]=E._json(config)
    data=E._zip(parts)
    top=E.S.list_model(data)["top_level"]
    if {b["name"] for b in top}!=set(blocks):
        raise G.GraphError("EXPORT_ROUNDTRIP_MISMATCH","model.blocks","Written catalog blocks differ.")
    status = "no verified replay" if reason["code"] == "UNSUPPORTED_EXPORT" else "not simulated by fxsim"
    manifest=dict(format="fxexport-structure/1",model=name,simulation_status=status,
                  reason=reason,solver=solver,files={name+".slx":hashlib.sha256(data).hexdigest()})
    files={name+".slx":data,"manifest.json":(json.dumps(manifest,indent=2)+"\n").encode()}
    return files, manifest
