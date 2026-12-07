"""Read one fxexport-check verdict from MATLAB standard output."""

import argparse
import hashlib
from pathlib import Path
import json
import sys


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field")
    return fields


def invalid_constant(token):
    raise ValueError(f"invalid JSON constant {token}")


def check_pass(record, model, package):
    if not model.isascii() or not model.isidentifier():
        raise ValueError("invalid model identifier")
    def load(path):
        return json.loads(path.read_bytes(), object_pairs_hook=unique_fields, parse_constant=invalid_constant)
    manifest_path = package / "manifest.json"
    manifest_bytes = manifest_path.read_bytes()
    if record.get("manifest_sha256") != hashlib.sha256(manifest_bytes).hexdigest():
        raise ValueError("verdict does not identify this manifest")
    manifest = json.loads(manifest_bytes, object_pairs_hook=unique_fields, parse_constant=invalid_constant)
    if manifest["model"] != model or manifest["format"] != "fxexport-manifest/1":
        raise ValueError("unexpected manifest")
    files = manifest["files"]
    names = {model + ".slx", model + "_io.json", "check_" + model + ".m"}
    if names != set(files):
        raise ValueError("unexpected replay package members")
    for name in names:
        if hashlib.sha256((package / name).read_bytes()).hexdigest() != files[name]:
            raise ValueError("changed replay package member " + name)
    io = load(package / (model + "_io.json"))
    if io["model"] != model or io["format"] != "fxexport-io/1" or io["model_sha256"] != files[model + ".slx"]:
        raise ValueError("unexpected I/O file")
    counts = {"outputs_checked": len(io["outputs"]), "samples_checked": sum(len(o["t"]) for o in io["outputs"]),
              "types_checked": len(io["compiled_types"]) + len(io["port_types"]), "params_checked": len(io["block_params"]),
              "library_defaults_checked": len(io["library_defaults"])}
    if min(counts[k] for k in ("outputs_checked","samples_checked","types_checked")) < 1:
        raise ValueError("empty replay")
    if any(type(record.get(k)) is not int or record[k] != n for k,n in counts.items()):
        raise ValueError("incomplete replay counts")
    if (record.get("reason") != "" or record.get("first_diff") != [] or record.get("types_unchecked") != []
            or record.get("model_sha256_checked") is not True or record.get("package_digest_checked") is not True):
        raise ValueError("PASS conflicts with the check details")


def read_verdict(lines, model, package=Path(".")):
    record = None
    for line in lines:
        if not line.lstrip().startswith("{"):
            sys.stderr.write(line)
            continue
        obj = json.loads(line, object_pairs_hook=unique_fields, parse_constant=invalid_constant)
        if obj.get("tool") != "fxexport-check":
            continue
        if record is not None:
            raise ValueError("multiple fxexport-check records")
        record = obj
    if record is None:
        raise ValueError("missing fxexport-check record")
    if record.get("model") != model or record.get("format") != "fxexport-io/1":
        raise ValueError("unexpected model or checker format")
    if record.get("verdict") not in ("PASS", "FAIL", "INCOMPLETE"):
        raise ValueError("missing or unknown verdict")
    if record["verdict"] == "PASS":
        check_pass(record, model, package)
    print(json.dumps(record, ensure_ascii=True))
    return 0 if record["verdict"] == "PASS" else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", help="model name returned by fxexport")
    parser.add_argument("--package", type=Path, default=Path("."), help="folder containing the checked package")
    args = parser.parse_args()
    try:
        sys.exit(read_verdict(sys.stdin, args.model, args.package))
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as error:
        sys.exit(f"Unverified replay: {error}")
