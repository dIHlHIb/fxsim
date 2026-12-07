import base64
import json
import shutil
import tempfile
from fractions import Fraction
from pathlib import Path

from . import _output_paths as paths
from ._backend import FxError, gate, operation, require, root
from ._model import request, run_model


def preview_directory(prefix):
    runs = root() / "runs"
    paths.mkdirs(runs)
    scratch = paths.unused_child(runs, prefix)
    paths.new_entry(scratch)
    return scratch


def memory_package(req, destination):
    """Use the actual exporter and its replay checks without staging any file."""
    reply = run_model("fxexport", dict(req, out=str(destination)), memory=True)
    return {name: base64.b64decode(data, validate=True) for name, data in reply["members"].items()}


def _check_step(manifest, fixed_step):
    actual = manifest["solver"]["FixedStep"]
    require(actual != "auto" and Fraction(str(actual)) == Fraction(fixed_step),
            "FixedStep", "The workspace export uses a different solver step. Save a named flat SLX.")


def _export(folder, name, req, fixed_step, reason):
    work = root() / "runs"
    work.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fxexport-", dir=work) as scratch:
        dest = Path(scratch) / "package"
        result = run_model("fxexport", dict(req, name=name, out=str(dest)))
        if reason is not None:
            manifest_path = dest / "manifest.json"
            manifest = json.loads(manifest_path.read_text())
            require(manifest["format"] == "fxexport-structure/1", "save_system", "Expected a model-only package.")
            manifest["reason"] = reason
            manifest_path.write_text(json.dumps(manifest, indent=2)+"\n")
        if fixed_step != "auto":
            manifest = json.loads((dest / "manifest.json").read_text())
            _check_step(manifest, fixed_step)
        shutil.copytree(dest, folder)
    return result.get("check_batch_command_here")


@operation
def save_system(name, directory=None, *, inputs=None, nsteps=None, stop_time=None, _prepare=None):
    """Export the model, stimulus, manifest and native replay checker to a new directory."""
    inputs = {} if inputs is None else inputs
    dest = Path(directory if directory is not None else name).absolute()
    require(not dest.exists(), str(dest), "Use a new package directory.", "OUT_EXISTS")
    paths.mkdirs(dest.parent)
    scratch = paths.unused_child(dest.parent, ".fxsim-")
    paths.new_entry(scratch)
    staging = preview_directory("fxexport-")
    req, fixed_step, reason = (
        _prepare(name, inputs, nsteps, stop_time) if _prepare is not None
        else (request(name, inputs, nsteps, stop_time), "auto", None))
    if fixed_step != "auto":
        req = dict(req, fixed_step=fixed_step)
    files = memory_package(dict(req, name=name), staging / "package")
    if reason is not None:
        require(json.loads(files["manifest.json"])["format"] == "fxexport-structure/1",
                "save_system", "Expected a model-only package.")
    if fixed_step != "auto":
        _check_step(json.loads(files["manifest.json"]), fixed_step)
    paths.rename_directory(scratch / "package", dest)
    gate()
    del files
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".fxsim-", dir=dest.parent) as scratch:
        stage = Path(scratch) / "package"
        check = _export(stage, name, req, fixed_step, reason)
        gate()
        try:
            stage.rename(dest)
        except OSError:
            if dest.exists():
                raise FxError("OUT_EXISTS", str(dest), "Use a new package directory.") from None
            raise
    if check is None:
        return dict(package=dest, manifest=dest / "manifest.json", entry=dest / (name+".slx"),
                    simulation_status=json.loads((dest/"manifest.json").read_text())["simulation_status"])
    return dict(package=dest, manifest=dest / "manifest.json", entry=dest / (name + ".slx"),
                check_batch_command_here=check)
