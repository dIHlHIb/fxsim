"""Recover the typed replay from a flat save_system model and its bound sidecars."""
import hashlib
import json
import re
from fractions import Fraction
from pathlib import Path

import fxgraph_lib as G
import fxslx_lib as S


def require(condition, detail):
    if not condition:
        raise G.GraphError("BAD_INPUT", "saved_model", detail)


def _bytes(path):
    if path.stat().st_size > 512 << 20:
        raise G.GraphError("LIMIT_EXCEEDED", "saved_model", "Saved member exceeds 512 MiB.")
    return path.read_bytes()


def _workspace_words(row, params, dtype, period, count, words):
    # A saved flat witness uses the exporter's documented transition knots for a scalar workspace source.
    from fxexport_lib import _input_stamps

    variable = params.get("VariableName", "")
    require(isinstance(variable, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,62}", variable)
            and row.get("variable") == variable, "Saved workspace variable differs from the SLX.")
    policy = params.get("OutputAfterFinalValue")
    require(params.get("Interpolate") == "off" and params.get("ZeroCross", "on") == "on"
            and policy in ("Holding final value", "Setting to zero"),
            "Workspace replay requires a recorded zero-order-hold source and an explicit final-value policy.")
    declared_type = G.fc._parse_fixdt(params.get("OutDataTypeStr", ""))
    require(dtype == {"s": 1, "wl": 16, "fl": 15} and declared_type == (1, 16, 15),
            "Workspace replay requires the recorded signed 16-bit, 15-fractional-bit source type.")
    times = row["t"]
    require(count <= len(times) <= count + 1 and times[:count] == _input_stamps(period, Fraction(0), count),
            "Saved workspace stimulus knots differ from the source clock.")
    if len(times) > count:
        require(times[-1] == float((count - Fraction(1, 2)) * period) and words[-1] == words[-2],
                "Saved workspace terminal guard differs from the final input sample.")
    for i in range(count):
        hit = i * float(period)
        require(times[i] <= hit and (i + 1 == len(times) or hit < times[i + 1]),
                "Workspace input cannot be bound unambiguously at a native sample hit.")
    samples = words[:count]
    if policy == "Setting to zero" and times[-1] < (count - 1) * float(period):
        samples[-1] = 0
    return samples


def recover(request, root):
    G.check_request_fields(request, ("saved_model", "out"))
    value = request["saved_model"]
    require(isinstance(value, str) and value.endswith(".slx"), "Supply a save_system .slx path.")
    path = Path(root) / value
    name = path.stem
    try:
        manifest = json.loads(_bytes(path.with_name(name + "_manifest.json")))
        require(manifest["format"] == "fxsim-flat/1" and manifest["model"] == name
                and "simulation_status" not in manifest, "A completed flat replay is required.")
        require(manifest["check_only_zero_sources"] == [], "Bind the actual external stimulus before saving.")
        image = _bytes(path)
        io_path = path.with_name(name + "_io.json")
        io_bytes = _bytes(io_path)
        digest = hashlib.sha256(image).hexdigest()
        require(manifest["files"][path.name] == digest and
                manifest["files"][io_path.name] == hashlib.sha256(io_bytes).hexdigest(),
                "Saved SLX or I/O digest mismatch.")
        io = json.loads(io_bytes)
        require(io["model"] == name and io["model_sha256"] == digest and io["blueprint"] == manifest["blueprint"],
                "I/O does not describe the saved model.")
        model = S.Model(image)
        design, info, _ = S._read_model(model, None)
        workspace = {b.get("Name"): {**model.defaults.get("FromWorkspace", {}), **S._params(b)}
                     for b in model.root[1].findall("Block[@BlockType='FromWorkspace']")}
        require(not workspace or len(workspace) == len(io["inputs"]) == 1,
                "Workspace replay requires one flat scalar source.")
        solver = info["solver"]
        stop = Fraction(solver["stop_time"])
        step = Fraction(solver["fixed_step"])
        require(solver["name"] == "FixedStepDiscrete" and step > 0 and stop >= 0,
                "A discrete fixed-step replay is required.")
        inputs = {}
        periods = set()
        for row in io["inputs"]:
            port = row["port"]
            require(port not in inputs and row["width"] == 1, "Expected a unique scalar saved input.")
            source = "simulink/Sources/From Workspace" if port in workspace else "simulink/Sources/In1"
            require(row["source"] == source and ((port in workspace) == (port in info["workspace_sources"])),
                    "Saved source class differs from the SLX at " + port)
            period = Fraction(row["sample_time"])
            times = row["t"]
            require(period > 0 and len(times) == len(row["bins"]), "Invalid input grid at " + port)
            count = int(stop // period) + 1
            if port not in workspace:
                require(len(times) == count and all(t in (float(i * period), i * float(period))
                                                    for i, t in enumerate(times)), "Saved input grid differs at " + port)
            block = design["blocks"][port]
            require(block["type"] == "Inport" and Fraction(block.get("SampleTime", str(step))) == period,
                    "Saved input clock differs at " + port)
            block["SampleTime"] = row["sample_time"]
            periods.add(period)
            dtype = ({"type": "boolean"} if row.get("type") == "boolean" else
                     {key: row[key] for key in ("s", "wl", "fl")})
            words = list(map(int, row["ints"]))
            width = dtype.get("wl", 1)
            require(isinstance(width,int) and 1 <= width <= 128 and len(words) == len(times)
                    and all(bits == format(word % (1 << width), "0%db" % width)
                            for bits,word in zip(row["bins"],words)), "Saved input words disagree at " + port)
            if port in workspace:
                words = _workspace_words(row, workspace[port], dtype, period, count, words)
            inputs[port] = dict(dtype, ints=words)
        require(set(inputs) == {n for n,b in design["blocks"].items() if b["type"] == "Inport"} and inputs,
                "I/O does not cover the root Inports.")
        req = dict(name=name, design=design, inputs=inputs, hw=info["hw"], fixed_step=solver["fixed_step"],
                   stop_time=solver["stop_time"], out=request["out"])
        return req, io["outputs"], periods
    except (OSError, KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError) as err:
        raise G.GraphError("BAD_INPUT", "saved_model", "Invalid saved replay: " + str(err)) from err


def export(request, root, exporter):
    req, expected, periods = recover(request, root)
    try:
        files, summary = exporter(req)
    except G.GraphError as err:
        if (err.code, err.where) != ("BAD_PARAM", "stop_time") or "only for multirate" not in err.message:
            raise
        stop = Fraction(req.pop("stop_time"))
        require(len(periods) == 1 and stop % next(iter(periods)) == 0, "Unsupported single-rate horizon.")
        req["nsteps"] = int(stop / next(iter(periods))) + 1
        files, summary = exporter(req)
    actual = json.loads(files[req["name"] + "_io.json"])["outputs"]
    fields = ("port", "index", "element", "part", "width", "type", "period", "offset", "t", "bins", "ints")
    require(isinstance(expected,list) and len(actual) == len(expected) and
            all(isinstance(old,dict) and all(k in old and old[k] == new.get(k) for k in fields)
                for old,new in zip(expected,actual)), "Exported output words, types, or time grids differ from the saved replay.")
    return files, summary
