"""Write a flat SLX and a checker for the exported model."""
import base64
import copy
import hashlib
import json
import os
import shutil
import tempfile
import zipfile
from io import BytesIO
from dataclasses import replace
from pathlib import Path
from xml.dom import minidom
from xml.etree import ElementTree as ET

from . import _model as api, _output_paths as paths
from ._delivery import memory_package, preview_directory
from ._backend import FxError, gate, operation, pending, root
from ._marray import need
from ._mbuild import ADD, DEFAULT, FROM, IN, OUT, SUM, output_times


# A plain SLX Block starts with the built-in block's dialog values. These
# library values differ from them. Reference blocks have a SourceBlock
# link and obtain their omitted dialog values from that library directly.
_LIBRARY_OVERRIDES = {
    "ArithShift": {"BitShiftNumber": "8"},
    "DataTypeConversion": {"RndMeth": "Floor", "SaturateOnIntegerOverflow": "off"},
    "DownSample": {"AllowArbitraryFixedInput": "on"},
    "Mux": {"Inputs": "2", "DisplayOption": "bar"},
    "Selector": {"InputPortWidth": "3", "Indices": "[1 3]"},
    "Switch": {"Criteria": "u2 > Threshold", "InputSameDT": "off", "SaturateOnIntegerOverflow": "off"},
    "UnitDelay": {"SampleTime": "-1"},
}
_STRUCTURAL = {"Position", "ZOrder", "SourceBlock", "SourceType", "LibraryVersion",
               "LibrarySourceBlock", "InputPortMap", "OutputPortMap"}
_LOOKUP_KEYS = ("NumberOfTableDimensions", "BreakpointsForDimension1", "BreakpointsForDimension2",
                "Table", "InternalRulePriority", "RndMeth")
_RECORDED_KEYS = {
    "Abs": ("SaturateOnIntegerOverflow",),
    "Bias": ("Bias", "SaturateOnIntegerOverflow"),
    "Demux": ("Outputs",),
    "DiscreteIntegrator": ("InitialConditionSetting", "SampleTime"),
    "LogicalOperator": ("AllPortsSameDT", "OutDataTypeStr"),
    "Lookup1D": _LOOKUP_KEYS,
    "Lookup2D": _LOOKUP_KEYS,
    "MultiportSwitch": ("InputSameDT", "SaturateOnIntegerOverflow"),
    "RateLimiter": ("SampleTimeMode",),
    "RelationalOperator": ("InputSameDT", "Operator", "OutDataTypeStr", "RndMeth"),
}


def restore_block(block, spec, model_block):
    source = spec["source"]
    if source == api.NCO_SOURCE:
        prop(block, "SourceBlock", source)
    if source == FROM:
        block.set("BlockType", "FromWorkspace")
    params = dict(_LIBRARY_OVERRIDES.get(block.get("BlockType"), {}))
    entry = api.CATALOG.get(source)
    if entry:
        params.update({key: entry["defaults"][key] for key in entry.get("slx_defaults", ())})
        params.update({key: entry["defaults"][key] for key in _RECORDED_KEYS.get(entry["kind"], ())})
    if source == ADD:
        params.update(IconShape="rectangular", Inputs="++")
    elif source == SUM:
        params["Inputs"] = "|++"
    if source in (IN, OUT) and model_block["Port"] != "1":
        params["Port"] = model_block["Port"]
    params.update(spec["params"])

    instance = block.find("InstanceData")
    holders = [block] if instance is None else [block, instance]
    for holder in holders:
        for prop_node in holder.findall("P"):
            if prop_node.get("Name") not in _STRUCTURAL:
                holder.remove(prop_node)
    if "Position" in params:
        prop(block, "Position", "[" + ", ".join(map(str, params.pop("Position"))) + "]")
    for key, value in params.items():
        prop(holders[-1], key, value)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prop(el,k,v):
    a=el.find(f"./P[@Name='{k}']")
    if a is None:
        a=ET.SubElement(el,"P",Name=k)
    a.text=str(v)


def flat_content_types(data, removed_part):
    # Simulink expects the exporter's default namespace on the OPC type table.
    namespace = "http://schemas.openxmlformats.org/package/2006/content-types"
    with minidom.parseString(data) as document:
        overrides = document.getElementsByTagNameNS(namespace, "Override")
        matches = [node for node in overrides if node.getAttribute("PartName") == "/" + removed_part]
        need(len(matches) == 1, "export subsystem content type")
        document.documentElement.removeChild(matches[0])
        declaration = b'<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>\n'
        return declaration + document.documentElement.toxml(encoding="utf-8") + b"\n"


def flatten(src,dest,state,solver):
    with zipfile.ZipFile(src) as z:
        parts={n:z.read(n) for n in z.namelist()}
    base="simulink/systems/"
    rootkey=base+"system_root.xml"
    outer=ET.fromstring(parts[rootkey])
    dut=outer.find("Block[@BlockType='SubSystem']")
    need(dut is not None,"export DUT")
    child=base+dut.find("System").get("Ref")+".xml"
    flat=ET.fromstring(parts.pop(child))
    need(set(b.get("Name") for b in flat.findall("Block"))==set(state.blocks) and not flat.findall("Block/System"),"flat export topology")
    for p in reversed(outer.findall("P")):
        if p.get("Name") in ("ReportName","SIDHighWatermark"):
            flat.insert(0,copy.deepcopy(p))
    model_blocks = api.model(state.name).blocks
    for block in flat.findall("Block"):
        name = block.get("Name")
        restore_block(block, state.blocks[name], model_blocks[name])
        if state.blocks[name]["source"] == IN:
            period, offset = state.root_clock(name)
            if not offset and state.blocks[name]["params"].get("SampleTime", "-1") == "-1":
                prop(block, "SampleTime", str(period))
    parts[rootkey]=ET.tostring(flat,encoding="utf-8",xml_declaration=True)
    parts.pop(base+"_rels/system_root.xml.rels")
    parts["[Content_Types].xml"]=flat_content_types(parts["[Content_Types].xml"], child)
    gi_key="simulink/graphicalInterface.json"
    gi=json.loads(parts[gi_key])
    gi["RootOutports"]=[{"Name":n} for n in api.model(state.name).ports("Outport")]
    gi.pop("RootInports",None)
    if any(b["source"]==IN for b in state.blocks.values()):
        gi["RootInports"]=[{"Name":n} for n in api.model(state.name).ports("Inport")]
    for lib in gi.get("ExternalFileReferences",[]):
        lib["Path"]=lib["Path"].replace("$bdroot/"+dut.get("Name")+"/","$bdroot/",1)
        local = lib["Path"].removeprefix("$bdroot/")
        if local in state.blocks and state.blocks[local]["source"] == api.NCO_SOURCE:
            lib["Reference"] = api.NCO_SOURCE
    parts[gi_key]=json.dumps(gi).encode()
    cfgkey="simulink/configSet0.json"
    cfg=json.loads(parts[cfgkey])
    comps={c["_object_class"].split(".")[-1]:c["_properties"] for c in cfg["_properties"]["Components"]["_elements"]}
    for params in comps.values():
        for k in list(params):
            if k!="Version":
                del params[k]
    comps["SolverCC"]["SolverName"]="FixedStepDiscrete"
    comps["SolverCC"]["SolverMode"]=state.settings.get("SolverMode","SingleTasking")
    for k,v in state.settings.items():
        if k in ("SolverMode","FixedStep","StartTime","StopTime"):
            comps["SolverCC"][k]=v
        elif k not in ("Solver","SolverType","DataTypeOverride","MinMaxOverflowLogging"):
            comps["DataIOCC"][k]=v
        # UseLocalSettings is the MATLAB omitted/default value for both options.
    if comps["SolverCC"].get("FixedStep","auto") == "auto":
        comps["SolverCC"]["FixedStep"] = str(solver)
    parts[cfgkey]=json.dumps(cfg).encode()
    with zipfile.ZipFile(dest,"w",zipfile.ZIP_DEFLATED) as z:
        for n,data in parts.items():
            info=zipfile.ZipInfo(n,date_time=(2026,1,1,0,0,0))
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED)


def load_export_package(path, manifest):
    data = json.loads(manifest.read_text())
    name = path.stem
    files = data.get("files", {})
    members = (path.name, name+"_io.json", "check_"+name+".m")
    need(data.get("format") == "fxexport-manifest/1" and data.get("model") == name
         and isinstance(files, dict) and all((path.parent/f).is_file() and
             files.get(f) == digest(path.parent/f) for f in members), "load_system package integrity")
    io = json.loads((path.parent / (name+"_io.json")).read_text())
    need(io.get("format") == "fxexport-io/1" and io.get("model") == name and
         io.get("model_sha256") == files[path.name], "load_system package integrity")
    # The SLX defines the graph and interface. A packaged witness is never the simulation input.
    saved = api.run_model("fxslx", {"op":"read", "path":str(path)})
    need(saved["file_sha256"] == files[path.name], "load_system package integrity")
    with zipfile.ZipFile(path) as z:
        system = ET.fromstring(z.read("simulink/systems/system_root.xml"))
    blocks = {}
    for block in system.findall("Block"):
        kind, local = block.get("BlockType"), block.get("Name")
        if kind == "SubSystem":
            continue
        need(kind in ("Inport", "Outport"), "load_system package",
             "Package replay requires root Inport and Outport blocks.")
        params = {p.get("Name"): p.text for p in block.findall("P")
                  if p.get("Name") in ("Port", "SampleTime", "OutDataTypeStr", "PortDimensions", "Interpolate")}
        params.setdefault("Port", "1")
        if kind == "Inport":
            need(params.get("Interpolate") == "off" and params.get("PortDimensions") == "1"
                 and "OutDataTypeStr" in params, local, "Package replay requires typed scalar inputs with Interpolate off.")
        blocks[local] = {"source": IN if kind == "Inport" else OUT, "params":params}
    design, info = saved["design"], saved["info"]
    need({n for n,b in design["blocks"].items() if b["type"] in ("Inport","Outport")} == set(blocks),
         "load_system package interface")
    # These two fields are written by the package generator. The input interpolation
    # rule is handled by State.inputs. Downsample uses sample-based scalar signals.
    for local, ignored in info["ignored_parameters"].items():
        kind = design["blocks"].get(local, {}).get("type")
        understood = {"Inport": {"Interpolate"}, "Downsample": {"AllowArbitraryFixedInput"}}
        need(set(ignored) <= understood.get(kind, set()), local, "Cannot replay ignored block parameters: " +
             ", ".join(sorted(set(ignored) - understood.get(kind, set()))))
    solver = info["solver"]
    settings = dict(SolverType="Fixed-step", Solver=solver["name"], FixedStep=solver["fixed_step"],
                    StopTime=solver["stop_time"], SolverMode="SingleTasking")
    need(data.get("solver") == {k:settings[k] for k in ("FixedStep","StopTime","SolverMode")},
         "load_system package solver")
    return dict(settings=settings, blocks=blocks, lines=[], logs={}, package_graph=dict(design=design, hw=info["hw"]))


def load(path):
    manifest=path.with_name(path.stem+"_manifest.json")
    package = path.with_name("manifest.json")
    if not manifest.is_file() and package.is_file():
        return load_export_package(path, package)
    need(manifest.is_file(),"load_system","Arbitrary SLX import not supported by fxsim; missing flat-model manifest")
    data=json.loads(manifest.read_text())
    need(data.get("format")=="fxsim-flat/1" and data.get("model")==path.stem and path.is_file()
         and data["files"].get(path.name)==digest(path),"load_system integrity")
    need("simulation_status" not in data, "load_system",
         "Legacy structure-only SLX wiring was not verified. Re-export the source model with typed stimulus.")
    # The blueprint is bound into the SLX via a digest, so changed settings or
    # rewiring in a sidecar cannot silently replace what the SLX contains.
    with zipfile.ZipFile(path) as z:
        expected=z.comment.decode()
        system = ET.fromstring(z.read("simulink/systems/system_root.xml"))
    blueprint = data["blueprint"]
    need(expected==blueprint_hash(blueprint),"load_system blueprint digest")
    # A JSON object can be reserialized in any order. Recover implicit port
    # numbers from the model itself before replaying its add_block calls.
    for source, kind in ((IN, "Inport"), (OUT, "Outport")):
        names = [n for n, b in blueprint["blocks"].items() if b["source"] == source]
        numbers = {b.get("Name"): b.findtext("P[@Name='Port']", "1")
                   for b in system.findall("Block") if b.get("BlockType") == kind}
        need(set(names) == set(numbers), "saved root " + kind)
        # Keep the original blueprint for the usual case (also on resave).
        if any(str(i) != numbers[n] for i, n in enumerate(names, 1)):
            for n in names:
                blueprint["blocks"][n]["params"]["Port"] = numbers[n]
    return blueprint


def blueprint_hash(spec):
    return hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def saved_dialog(state):
    for name, spec in state.blocks.items():
        for key, value in spec["params"].items():
            if key == "Position":
                continue
            if spec["source"] == IN and key == "SampleTime" and str(value).strip() == "-1":
                period, offset = state.root_clock(name)
                if not offset:
                    value = str(period)
            yield dict(block=name, param=key, value=str(value))


def verify_saved_clock(path, state, inputs, expected, dt, solver, stop, image=None):
    req = {"op": "read", "path": str(path)}
    if image is not None:
        req["_image"] = base64.b64encode(image.getvalue()).decode("ascii")
    saved = api.run_model("fxslx", req, memory=image is not None)
    with zipfile.ZipFile(path if image is None else image) as archive:
        system = ET.fromstring(archive.read("simulink/systems/system_root.xml"))
    blocks = {block.get("Name"): block for block in system.findall("Block")}
    need(set(blocks) == set(state.blocks), "saved blocks")
    for name, block in blocks.items():
        if block.get("BlockType") in ("Inport", "Outport"):
            need(block.findtext("P[@Name='Port']", "1") == api.model(state.name).blocks[name]["Port"],
                 "saved root port number", name)
    for row in saved_dialog(state):
        block = blocks[row["block"]]
        nodes = block.findall("P") + block.findall("InstanceData/P")
        values = [(node.text or "").strip() for node in nodes if node.get("Name") == row["param"]]
        need(values == [row["value"].strip()], "saved block parameter", row["block"] + "/" + row["param"])
    settings = saved["info"]["solver"]
    file_step = api.rational(settings["fixed_step"], "saved FixedStep")
    file_stop = api.rational(settings["stop_time"] or DEFAULT["StopTime"], "saved StopTime")
    need(settings["name"] == "FixedStepDiscrete" and file_step == solver and file_stop == stop,
         "saved solver grid")
    req = dict(design=saved["design"], inputs=inputs, stop_time=str(file_stop))
    file_dt = api.input_clock(req)
    need(file_dt == dt, "saved Inport SampleTime")
    replay = api.run_model("fxgraph", req, memory=image is not None)
    on_disk = replace(state, settings={"FixedStep": str(file_step)})
    need(on_disk.grid_step(req, replay, file_dt, file_stop) == solver, "saved solver step")
    for field in ("compiled_types", "compiled_port_types"):
        need(replay.get(field, {}) == expected.get(field, {}), "saved compiled output types")
    need(replay["outputs"] == expected["outputs"], "saved output replay",
         "Saved values, types or output clocks differ from simulation.")


def publish(stage, path, manifest, *, validate_only=False):
    import fcntl
    from contextlib import ExitStack
    name = path.stem
    filenames = [path.name, name+"_io.json", "check_"+name+".m", manifest.name]
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        prior = path.parent / manifest.name
        existing = [path.parent/f for f in filenames if os.path.lexists(path.parent/f)]
        if existing:
            need(all(f.is_file() and not f.is_symlink() for f in existing) and prior in existing,
                 "save_system existing files")
            old = json.loads(prior.read_text())
            need(old.get("format") == "fxsim-flat/1" and old.get("model") == name and
                 old.get("files") == {f.name:digest(f) for f in existing if f != prior},
                 "save_system existing package",
                 "The files at the destination do not match a flat-package manifest for this model. "
                 "Choose an empty destination directory to save a new package.")
        if validate_only or pending():
            # The save step registers its backup rename before replacing each existing
            # file. A locked target fails that rollback rename as well.
            for target in existing:
                paths.replace_file(stage / "backup" / target.name, target)
            gate()
            return
        backup = stage / "backup"
        backup.mkdir()
        with ExitStack() as rollback:
            for file in filenames:
                target, staged = path.parent/file, stage/file
                if target in existing:
                    shutil.copy2(target, backup/file)
                    rollback.callback(os.replace, backup/file, target)
                else:
                    rollback.callback(target.unlink, missing_ok=True)
                if staged.is_file():
                    os.replace(staged,target)
                elif target in existing:
                    target.unlink()
            rollback.pop_all()
    finally:
        os.close(fd)


def structural_design(state):
    model = api.model(state.name)
    native = {n:dict(model.blocks[n], **spec["params"]) for n,spec in state.blocks.items()}
    for n, spec in state.blocks.items():
        if spec["source"] == FROM:
            native[n] = dict(type="FromWorkspace", **spec["params"])
    return dict(blocks=native, lines=model.lines)


@operation
def structural_save(state, path, reason):
    name = state.name
    need(path.parent.is_dir() and path.stem == name and path.suffix == ".slx", "save_system destination")
    need(not any(opts.get("DataLogging")=="on" for opts in state.logs.values()), "saving logged internal ports")
    model = api.model(name)
    # Workspace sources are represented internally as external ports for simulation.
    if state.settings.get("FixedStep", "auto") == "auto" or not any(
            spec["source"] == FROM for spec in state.blocks.values()):
        state.require_model_clock(structural=True)
    settings = dict({"Solver":"FixedStepDiscrete", "StopTime":DEFAULT["StopTime"]}, **state.settings)
    work = preview_directory("tmp")
    scratch = paths.unused_child(path.parent, "tmp")
    paths.new_entry(scratch)
    preview = dict(mode="model_only", design=structural_design(state), name=name,
                   settings=settings, library_paths={n:b["source"] for n,b in state.blocks.items()})
    memory_package(preview, work / "package")
    gate()
    runs = root() / "runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runs) as work, tempfile.TemporaryDirectory(dir=path.parent) as stage:
        dest = Path(work)/"package"
        req = dict(mode="model_only", design=structural_design(state), name=name, out=str(dest),
                   settings=settings,library_paths={n:b["source"] for n,b in state.blocks.items()})
        api.run_model("fxexport",req)
        stage = Path(stage)
        entry=stage/path.name
        shutil.copyfile(dest/path.name,entry)
        blueprint=dict(settings=state.settings,blocks=state.blocks,lines=model.lines,logs=state.logs)
        with zipfile.ZipFile(entry,"a") as z:
            z.comment=blueprint_hash(blueprint).encode()
        manifest=stage/(name+"_manifest.json")
        status = "no verified replay" if reason.code == "UNSUPPORTED_EXPORT" else "not simulated by fxsim"
        manifest.write_text(json.dumps(dict(format="fxsim-flat/1",model=name,blueprint=blueprint,
            files={entry.name:digest(entry)},simulation_status=status,
            reason=dict(code=reason.code,where=reason.where,message=reason.message)),indent=2)+"\n")
        publish(stage,path,manifest)
    state.path=path
    state.dirty=False


@operation
def save(state,path,workspace,prepared=None):
    name=state.name
    need(path.suffix==".slx" and path.stem==name,"save_system name","Model renaming is outside this subset")
    need(path.parent.is_dir(),"save_system destination",
         f"save_system requires an existing destination directory. Check {str(path.parent)!r}.")
    need(not any(opts.get("DataLogging")=="on" for opts in state.logs.values()),"saving logged internal ports")
    if prepared is None and not api.model(name).lines and not api.model(name).ports("Outport"):
        return structural_save(state,path,FxError("MODEL_ONLY",name,"Diagram has no connected output to replay."))
    try:
        state.require_model_clock()
        req,dt,stop,synthetic=prepared if prepared is not None else state.request_data(workspace,saving=True)
    except FxError as exc:
        missing_type = exc.message == "Explicit root type required for zero input"
        missing_data = exc.where == "ExternalInput" and state.settings.get("ExternalInput") not in workspace
        empty_roots = not api.model(name).ports("Inport") and exc.where == "input clock"
        if not (missing_type or missing_data or empty_roots or state.can_save_clock(exc) or
                exc.code in ("UNSUPPORTED_INHERITED_ROOT_TYPE", "UNSUPPORTED_WORKSPACE_FINAL_VALUE")):
            raise
        return structural_save(state,path,exc)
    # A successful export of the witness alone cannot establish that the step
    # requested for the flat model is valid for all its compiled signals.
    try:
        raw=api.run_model("fxgraph",req)
    except FxError as exc:
        if not api.cannot_simulate(exc):
            raise
        return structural_save(state, path, exc)
    solver = state.grid_step(req,raw,dt,stop)
    m=api.model(name)
    blueprint=dict(settings=state.settings,blocks=state.blocks,lines=m.lines,logs=state.logs)
    # Validate the exact SLX image and the facade's own clock/port checks
    # before allocating any output staging directory. A successful publication
    # still goes through the original disk writer and on-disk readback below.
    try:
        files = memory_package(dict(req, name=name, mode="verified"), preview_directory("batch-export-") / "pkg")
    except FxError as err:
        if err.code != "UNSUPPORTED_EXPORT":
            raise
        return structural_save(state, path, err)
    def check_flat_output(io):
        if raw.get("metrics", {}).get("engine") == "python-float":
            raise FxError("UNSUPPORTED_EXPORT", "outputs", "Flat save has no replay for a floating-point design.")
        if any(o["width"] != 1 or o["part"] for o in io["outputs"]):
            raise FxError("UNSUPPORTED_EXPORT", "outputs", "The flat replay checker requires real scalar outputs.")
    io = json.loads(files[name+"_io.json"])
    try:
        check_flat_output(io)
    except FxError as err:
        return structural_save(state, path, err)
    stage = paths.unused_child(path.parent, ".fxsim-save-")
    paths.new_entry(stage)
    image = BytesIO()
    flatten(BytesIO(files[path.name]), image, state, solver)
    verify_saved_clock(stage/path.name, state, req["inputs"], raw, dt, solver, stop, image)
    publish(stage, path, stage/(name+"_manifest.json"), validate_only=True)
    del image, files
    runs=root()/"runs"
    runs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runs,prefix="batch-export-") as tmp:
        pkg=Path(tmp)/"pkg"
        try:
            api.run_model("fxexport",dict(req,name=name,out=str(pkg),mode="verified"))
        except FxError as err:
            if err.code != "UNSUPPORTED_EXPORT":
                raise
            return structural_save(state,path,err)
        witness=json.loads((pkg/"manifest.json").read_text())
        io=json.loads((pkg/(name+"_io.json")).read_text())
        check_flat_output(io)
        for row in io["outputs"]:
            row["t"] = output_times(raw["outputs"][row["port"]], len(row["bins"]), dt, solver)
        with tempfile.TemporaryDirectory(dir=path.parent,prefix=".fxsim-save-") as stage:
            stage=Path(stage)
            entry=stage/path.name
            flatten(pkg/path.name,entry,state,solver)
            verify_saved_clock(entry, state, req["inputs"], raw, dt, solver, stop)
            with zipfile.ZipFile(entry,"a") as z:
                z.comment=blueprint_hash(blueprint).encode()
            inputs=io["inputs"]
            ports = m.ports("Inport")
            dataset = workspace.get(state.settings.get("ExternalInput")) if state.settings.get("LoadExternalInput") == "on" else None
            for row in inputs:
                b=state.blocks[row["port"]]
                row["source"]=b["source"]
                if b["source"] == IN:
                    row["native_dtype"] = b["params"]["OutDataTypeStr"]
                    # Flat root inputs use the author's grid. Drop any guard knot
                    # added for the packaged model's half-period stimulus shift.
                    count = len(req["inputs"][row["port"]]["ints"])
                    for field in ("bins", "ints", "nums"):
                        row[field] = row[field][:count]
                    if dataset is not None:
                        series = dataset.elements[ports.index(row["port"])]["Values"]
                        row["t"] = series.Time.data[:count]
                    else:
                        period, offset = api.clock(row["sample_time"])
                        row["t"] = [float(offset) + i * float(period) for i in range(count)]
                if b["source"]==FROM:
                    row["variable"]=b["params"]["VariableName"]
            # Keep the exact source blueprint in the hashed I/O member. MATLAB can compare
            # its decoded fields without reproducing Python's JSON number and key formatting.
            flat_io=dict(model=name,model_sha256=digest(entry),blueprint=blueprint,block_params=list(saved_dialog(state)),
                         inputs=inputs,outputs=io["outputs"],
                         tout=[i * float(solver) for i in range(int(stop / solver) + 1)])
            iofile=stage/(name+"_io.json")
            iofile.write_text(json.dumps(flat_io)+"\n")
            check=stage/("check_"+name+".m")
            check.write_text(Path(__file__).with_name("flat_check.m.in").read_text().replace("__MODEL__",name))
            manifest=stage/(name+"_manifest.json")
            files={f.name:digest(f) for f in (entry,iofile,check)}
            manifest.write_text(json.dumps(dict(format="fxsim-flat/1",model=name,files=files,
                blueprint=blueprint,outputs=witness["outputs"],check_only_zero_sources=synthetic,
                native_check="pending"),indent=2)+"\n")
            publish(stage, path, manifest)
    state.path=path
    state.dirty=False
