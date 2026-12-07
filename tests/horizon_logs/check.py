"""The automatic StopTime probe must leave the same error journal as an nsteps call."""
import json
import os
from pathlib import Path
import sys
import tempfile

tree = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(tree))
from fxsim import _backend, _model

def model():
    return {
        "design": {"blocks": {"x": {"type": "Inport", "SampleTime": "1"},
                              "delay": {"type": "UnitDelay", "InitialCondition": "-2"},
                              "y": {"type": "Outport"}},
                   "lines": [{"src": "x", "dst": "delay"}, {"src": "delay", "dst": "y"}]},
        "inputs": {"x": {"s": 1, "wl": 16, "fl": 0, "ints": [5, 8, 12]}},
        "stop_time": "2",
    }

with tempfile.TemporaryDirectory(dir=tree) as tmp:
    work = Path(tmp)
    os.environ["FXGRAPH_ERRLOG"] = str(work / "graph_errors.jsonl")
    os.environ["FXGRAPH_RUNLOG"] = os.devnull
    os.environ["FXSIM_ROOT"] = str(tree)
    # Use the public operation's actual buffering path, while isolating the exporter log.
    log = work / "journal.jsonl"
    original_append = _backend._append_log
    def append(entry):
        original_append((str(log), entry[1]))
    _backend._append_log = append

    @_backend.operation
    def simulate_and_export():
        q = model()
        r = _model.run_model("fxgraph", q)
        assert r["outputs"]["y"]["ints"] == [-2, 5, 8]
        return _model.run_model("fxexport", dict(q, name="horizonLog", out=str(work / "package")))
    assert simulate_and_export()["status"] == "ok"
    entries = [json.loads(line) for line in log.read_text().splitlines()]
    assert [r["status"] for r in entries] == ["ok"], entries
    # The same predicate in a direct, non-retrying low-level call is still journalled.
    try:
        _backend.run("fxgraph", model())
    except _backend.FxError as err:
        assert (err.code, err.where) == ("BAD_PARAM", "stop_time")
    else:
        raise AssertionError("direct stop_time succeeded")
    lines = [json.loads(line) for line in log.read_text().splitlines()]
    assert [(r["code"], r["where"]) for r in lines if r["status"] == "error"] == [("BAD_PARAM", "stop_time")]
    # A terminal error raised after the fallback retains its own code and location.
    q = model()
    q["stop_time"] = "1/2"
    try:
        _model.run_model("fxgraph", q)
    except _backend.FxError as err:
        assert (err.code, err.where) == ("UNSUPPORTED", "StopTime")
    else:
        raise AssertionError("off-grid horizon succeeded")
print("PASS successful graph/export journals, direct refusal and off-grid diagnostic")
