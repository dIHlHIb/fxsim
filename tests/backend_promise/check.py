"""Verify the pre-run selector, exact C refusal, Python result and actual C-capable neighbours via public CLI."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
from unittest.mock import patch
import sys

from select_backend import classify, verify_pin

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
C_REASONS = {
    "floating": "this floating-point design has no C-core form; use engine auto or python",
    "diagnostics": "multirate diagnostics are computed on the Python path only; use engine auto or python",
    "width": "needs > 126-bit intermediates (or fraction lengths beyond the C core's range)",
    "no_form": "a block type without a C-core form (Python path only)",
    "extract_below0": "an Extract Bits field below bit 0, which the C core does not take",
    "lut_double_table": "a double table type (no integer steps for the C core)",
    "lut_unsigned_falling": "a falling lookup segment with this unsigned intermediate has no C-core form",
    "recorded": "this listed design is answered on its Python path only (no C-core form); use engine auto or python",
    "ports": "more inputs than the C core holds (a Multiport Switch: 1023 data ports, a Logical Operator: 1024 inputs)",
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def expected_message(row):
    msg = C_REASONS[row["cause"]]
    if row["where"] == "engine":
        return msg
    return "engine c: block %s: %s; use engine auto or python" % (row["where"].removeprefix("design.blocks."), msg)


def matches_refusal(selection, response):
    return (selection.get("backend") == "python" and response.get("status") == "error"
            and all(response.get(k) == selection[k] for k in ("code", "where", "message"))
            and not ({"outputs", "full_result", "summary", "metrics", "compiled_types"} & response.keys()))


def verify_trace(reply, expected):
    require(reply.get("status") == "ok", (reply.get("code"),reply.get("where"),reply.get("message")))
    require(set(reply["outputs"]) == set(expected), "output port set")
    for n, ref in expected.items():
        out = reply["outputs"][n]
        require(out.get("type") == ref["type"] == reply["compiled_types"].get(n), (n, "type", out["type"], ref["type"]))
        field = "hex" if ref["type"] in ("double","single") else "bool" if ref["type"] == "boolean" else "ints"
        words = out[field]
        if "words_sha256" in ref:
            digest = hashlib.sha256(json.dumps(words).encode()).hexdigest()
            require(digest == ref["words_sha256"], (n, "word digest", digest))
        else:
            require(words == ref["words"], (n, "words", str(words)[:160], str(ref["words"])[:160]))
        for key in ("t","period","offset"):
            require(out.get(key) == ref.get(key), (n, key, out.get(key), ref.get(key)))


def observations(reply):
    out = {}
    for n, record in reply.get("outputs", {}).items():
        words = next(record[k] for k in ("hex", "bool", "ints") if k in record)
        out[n] = dict(type=record["type"], samples=len(words),
                      words_sha256=hashlib.sha256(json.dumps(words).encode()).hexdigest())
        for k in ("t", "period", "offset"):
            if k in record:
                out[n][k] = record[k]
    return out


def batch(requests, engine):
    env = dict(os.environ, FXGRAPH_RUNLOG=os.devnull, FXGRAPH_ERRLOG=os.devnull, PYTHONDONTWRITEBYTECODE="1")
    for name in ("FXGRAPH_MR_PYTHON","FXSIM_TRUSTED_CALLER"):
        env.pop(name, None)
    wire = "".join(json.dumps(dict(q, engine=engine), allow_nan=False) + "\n" for q in requests)
    p = subprocess.run([sys.executable, "-I", "-B", str(ROOT/"engine/fxgraph")], input=wire, text=True,
                       capture_output=True, env=env, timeout=180, cwd=ROOT)
    replies = [json.loads(line) for line in p.stdout.splitlines()]
    require(len(replies) == len(requests) and p.returncode == int(any(r["status"] != "ok" for r in replies)),
            ("CLI batch", engine, p.returncode, len(replies), len(requests), p.stderr[-300:]))
    return replies


def verified(row, sel, py, c):
    if row["request"].get("diagnostics") is True and row["predicate"] == "multirate-diagnostics":
        diagnostic = py.get("diagnostics", {})
        require(diagnostic.get("summary") == dict(blocks_wrapped=[], blocks_saturated=[], total_wraps=0,
                total_saturations=0, blocks_divided_by_zero=[], first_event=None), "multirate diagnostic summary")
        block = dict(wraps=0,saturations=0,first_wrap_time=None,first_saturation_time=None,divisions_by_zero=0,
                     first_division_by_zero_time=None,type="fixdt(1,8,0)",min=0.0,max=2.0,stored_min=0,stored_max=2)
        require(diagnostic["blocks"] == {"B":block}, "multirate events/ranges")
    both = row["predicate"] == "both"
    require(sel.get("backend") == ("both" if both else "python"), ("selector", sel))
    if not both:
        require(sel.get("predicate") == row["predicate"], ("predicate", sel))
        require((sel["code"], sel["where"], sel["message"]) ==
                (row["code"], row["where"], expected_message(row)), ("registered reason", sel))
        require(matches_refusal(sel,c), ("actual C refusal",c.get("code"), c.get("where"),c.get("message")))
        for delta in ({"message":"other cause"},{"where":"wrong location"},{"code":"CORE_FAILED"},{"outputs":{}},
                      {"status":"ok","metrics":{"engine":"python"}}):
            require(not matches_refusal(sel,dict(c,**delta)), "unrelated refusal/fallback accepted")
    elif row.get("cerr"):
        require(c.get("status") == "error" and c["code"] == row["cerr"] and "outputs" not in c, ("C control", c))
    else:
        require(c.get("metrics",{}).get("engine") in ("c","c-lowered"), ("C fallback/refusal",c.get("message")))
        if row["expected"] is None:   # no pinned words: C must give Python's words
            require(py.get("status") == "ok" and observations(c) == observations(py), "C and Python words differ")
        else:
            verify_trace(c,row["expected"])
    if row.get("pyerr"):
        require(py.get("status") == "error" and py["code"] == row["pyerr"] and "outputs" not in py, ("Python control", py))
    else:
        require(py.get("metrics",{}).get("engine") in ("python","python-float","python-multirate"),
                ("Python path",py.get("code"),py.get("message")))
        if row["expected"] is not None:
            verify_trace(py,row["expected"])
    return "pass"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="emit one machine-readable result per control")
    args = parser.parse_args()
    if not (ROOT/"engine/fxgraph_core").is_file():
        subprocess.run(["sh","engine/build.sh"], cwd=ROOT, check=True, stdout=sys.stderr)
    rows = json.loads(gzip.decompress((HERE/"controls.json.gz").read_bytes()))
    require(set(verify_pin()["predicates"]) == {r["predicate"] for r in rows} - {"both"}, "missing predicate control")
    index = {r["name"]:r for r in rows}
    require(len(index) == len(rows), "duplicate control")
    requests = [r["request"] for r in rows]
    # Commit decisions before collecting any product response. The selector never receives an answer.
    import fxfloatsim as floats
    import fxgraph_lib as graph
    type_pass = floats.simulate

    def zeros_only(design, inputs, steps, *args, **kwargs):
        require(steps == 1 and kwargs.get("check_values") is False and
                all(v == [0] for _, v in inputs.values()), "selector tried to simulate a trace")
        return type_pass(design, inputs, steps, *args, **kwargs)

    forbidden = AssertionError("selector tried to run a backend")
    with patch("subprocess.Popen", side_effect=forbidden), patch.object(graph.Design, "run", side_effect=forbidden), \
            patch.object(graph, "run_fast", side_effect=forbidden), patch.object(floats,"simulate",side_effect=zeros_only):
        selections = [classify(q) for q in requests]
        for q, decision in zip(requests, selections, strict=True):
            for mode in ("c","python"):
                require(classify(dict(q,engine=mode)) == decision, "selector depends on requested engine")

    python = batch(requests,"python")
    forced_c = batch(requests,"c")
    failed = 0
    for row, sel, py, c in zip(rows,selections,python,forced_c,strict=True):
        try:
            if row["predicate"] != "both":
                peer = index[row["neighbor"]]
                require(peer["predicate"] == "both" and not peer.get("cerr"), "neighbour must answer on C")
            status = verified(row,sel,py,c)
        except (ValueError,KeyError,TypeError) as exc:
            failed += 1
            status = "FAIL " + str(exc)
        result = dict(name=row["name"],selection=sel,python=py.get("metrics",{}).get("engine") or py.get("code"),
                      c=c.get("metrics",{}).get("engine") or c.get("code"),where=c.get("where"),
                      message=c.get("message"),neighbor=row.get("neighbor"),verification=status,
                      python_outputs=observations(py), c_outputs=observations(c))
        print(json.dumps(result,sort_keys=True) if args.json else "%s  %s" % (row["name"],status))
    print("%d controls, %d verification failures" % (len(rows),failed),file=sys.stderr)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
