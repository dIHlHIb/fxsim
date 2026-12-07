"""Check the two public flat save fixtures locally (the default; --local-only says the same).
Optional, with a MATLAB installation: build the fixtures with --write-models <folder>, add engine to the MATLAB path
and call record_flat_timing (engine/record_flat_timing.m) with the absolute fixture directory, then pass the resulting timing JSON via
--native-timing to compare MATLAB's solver and port timing with a fresh build.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
STRUCTURE = {"Position", "ZOrder", "SourceBlock", "SourceType", "LibraryVersion",
             "LibrarySourceBlock", "InputPortMap", "OutputPortMap"}


def check_blocks(path, expected):
    with ZipFile(path) as archive:
        system = ET.fromstring(archive.read("simulink/systems/system_root.xml"))
    blocks = system.findall("Block")
    assert len(blocks) == len(expected) and {b.get("Name") for b in blocks} == set(expected)
    for block in blocks:
        name = block.get("Name")
        kind, params = expected[name]
        assert block.get("BlockType") == kind, name
        written = {}
        for node in block.findall("P") + block.findall("InstanceData/P"):
            key = node.get("Name")
            if key not in STRUCTURE:
                assert key not in written, (name, key)
                written[key] = node.text or ""
        assert written == params, (name, written, params)
    return system


def run(directory, program, expected_error=None):
    env = dict(os.environ, FXSIM_ROOT=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run([str(ROOT / "engine/fxsim-matlab"), "-batch", program],
                            cwd=directory, env=env, text=True, capture_output=True)
    if expected_error is None:
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)
    else:
        errors = [json.loads(line) for line in result.stderr.splitlines() if line.startswith("{")]
        assert result.returncode and any(e.get("code") == expected_error for e in errors), result.stderr


def verify(directory):
    readme = (ROOT / "README.md").read_text()
    demo, = [s for s in re.findall(r"```matlab\n(.*?)\n```", readme, re.S)
             if "m='delay_demo';" in s]
    (directory / "delay_demo.m").write_text(demo + "\n")
    run(directory, "run('delay_demo.m');")
    dtype = "fixdt(1,8,2)"
    expected = {"x": ("Inport", {"OutDataTypeStr": dtype, "SampleTime": "0.5"}),
                "d": ("UnitDelay", {"InitialCondition": "0", "SampleTime": "-1"}),
                "y": ("Outport", {})}
    check_blocks(directory / "delay_demo.slx", expected)

    # Reopen and edit the model in a fresh process.
    run(directory, """
        load_system('delay_demo.slx');
        ds=Simulink.SimulationData.Dataset;
        ds=ds.addElement(timeseries(fi([1;-2;3],1,8,2),(0:0.5:1)'), 'x');
        set_param('delay_demo/d','InitialCondition','2','Position',[15 30 45 60]);
        save_system('delay_demo'); close_system('delay_demo',0);
    """)
    expected["d"][1]["InitialCondition"] = "2"
    tree = check_blocks(directory / "delay_demo.slx", expected)
    position = tree.find("Block[@Name='d']/P[@Name='Position']")
    assert position is not None and position.text == "[15, 30, 45, 60]"

    # Retain the native type failure as a control, then declare the replay type.
    program = """
        m='params'; new_system(m);
        set_param(m,'SolverType','Fixed-step','Solver','FixedStepDiscrete','FixedStep','1','StopTime','2');
        add_block('simulink/Sources/In1',[m '/x']);
        add_block('simulink/Discrete/Unit Delay',[m '/d'],'SampleTime','1');
        add_block('simulink/Signal Attributes/Data Type Conversion',[m '/c'],'OutDataTypeStr','fixdt(1,8,2)');
        add_block('simulink/Math Operations/Gain',[m '/g'],'Gain','1','OutDataTypeStr','fixdt(1,8,2)');
        add_block('simulink/Sinks/Out1',[m '/out']);
        add_block('simulink/Sinks/Out1',[m '/tap']);
        set_param([m '/c'],'RndMeth','Zero');
        add_line(m,'x/1','d/1'); add_line(m,'d/1','c/1');
        add_line(m,'c/1','g/1'); add_line(m,'g/1','out/1'); add_line(m,'x/1','tap/1');
        ds=Simulink.SimulationData.Dataset;
        ds=ds.addElement(timeseries(fi([1;2;3],1,8,2),(0:2)'), 'x');
        set_param(m,'LoadExternalInput','on','ExternalInput','ds');
        save_system(m);
    """
    run(directory, program, expected_error="UNSUPPORTED_STRUCTURE_EXPORT")
    assert not (directory / "params.slx").exists()
    typed = "set_param([m '/x'],'OutDataTypeStr','fixdt(1,8,2)');"
    run(directory, program.replace("save_system(m);", typed + " save_system(m);"))
    check_blocks(directory / "params.slx", {
        "x": ("Inport", {"SampleTime": "1", "OutDataTypeStr": dtype}), "d": ("UnitDelay", {"SampleTime": "1"}),
        "c": ("DataTypeConversion", {"OutDataTypeStr": dtype, "RndMeth": "Zero",
                                     "SaturateOnIntegerOverflow": "off"}),
        "g": ("Gain", {"Gain": "1", "OutDataTypeStr": dtype}),
        "out": ("Outport", {}), "tap": ("Outport", {"Port": "2"}),
    })


def check_native_timing(directory, timing):
    for model in ("delay_demo", "params"):
        io = json.loads((directory / (model + "_io.json")).read_text())
        actual = timing[model]
        manifest_path = directory / (model + "_manifest.json")
        manifest = json.loads(manifest_path.read_bytes())
        assert actual.get("manifest_sha256") == hashlib.sha256(manifest_path.read_bytes()).hexdigest(), model
        members = {model + ".slx", model + "_io.json", "check_" + model + ".m"}
        assert manifest["model"] == model and set(manifest["files"]) == members
        for member in members:
            assert hashlib.sha256((directory / member).read_bytes()).hexdigest() == manifest["files"][member], member
        assert actual["slx_sha256"] == hashlib.sha256((directory / (model + ".slx")).read_bytes()).hexdigest()
        assert actual["tout"] == io["tout"], model
        assert actual["ports"] == [{"name": row["port"], "time": row["t"]} for row in io["outputs"]], model


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--native-timing", type=Path)
    parser.add_argument("--write-models", type=Path)
    parser.add_argument("--local-only", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        directory = args.write_models or Path(tmp)
        directory.mkdir(exist_ok=True)
        verify(directory)
        if args.native_timing:
            check_native_timing(directory, json.loads(args.native_timing.read_text()))
    print("PASS native solver and port timing" if args.native_timing else
          "PASS local flat save checks (MATLAB timing not checked)")
