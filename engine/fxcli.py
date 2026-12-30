"""Shared command-line guard for the tools that read their request from standard input only (fxgraph, fxslx,
fxcert, fxcodegen, fxchain). recordings: given a request path as an argument they used to wait on
stdin forever without a word; now any argument is a structured BAD_PARAM error (exit 2), like every other error.
fxopt is different: it takes the request path as its one optional argument."""
import hashlib
import json
import os
import sys


def say_not_installed():
    """one line on standard error where install.sh was not run: every call then compiles the program anew, which takes four times as long. The reply is
    the same with and without"""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        ready = os.path.exists(os.path.join(here, "__pycache__", "fxgraph_lib.%s.pyc" % sys.implementation.cache_tag)) and os.path.exists(os.path.join(here, "fxgraph_core"))
        root = os.path.dirname(here)
        if not ready and os.path.isfile(os.path.join(root, "install.sh")) and os.access(here, os.W_OK):
            sys.stderr.write("fxsim is not installed yet, so every call is slow: run  sh install.sh  once in %s\n" % root)
    except Exception:
        pass


def reject_arguments(tool, errlog=None):
    """Return an exit code (and print the error record) when the tool got command-line arguments, else None."""
    if len(sys.argv) <= 1:
        return None
    if sys.argv[1:] in (["--help"], ["-h"]):
        sys.stdout.write("""%s reads one JSON request from standard input and writes one JSON reply:  engine/%s < request.json
request: {"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.001"}, "g": {"type": "Gain", "Gain": "0.5", "OutDataTypeStr": "fixdt(1,16,8)"}, "y": {"type": "Outport"}},
  "lines": [{"src": "x", "dst": "g"}, {"src": "g", "dst": "y"}]}, "inputs": {"x": {"type": "fixdt(1,16,8)", "ints": [256, -128]}}%s}
reply: "status" is "ok" or "error"; an error says "where", what is wrong and what to do. %s
pages: docs/en/README.md, docs/en/BLOCKS.md (blocks and parameters), docs/en/GRAPH.md (every field)
""" % (tool, tool, ', "name": "m1", "out": "runs/m1"' if tool == "fxexport" else "",
               "One request in one call." if tool == "fxexport" else "Several requests: one on each line."))
        return 0
    rec = {"status": "error", "code": "BAD_PARAM", "where": "argv",
           "message": "%s reads its request from standard input only and takes no arguments; use: engine/%s < request.json"
                      % (tool, tool),
           "input_sha256": hashlib.sha256(b"").hexdigest(),
           # same fields as every other error
           "refusal_kind": "request", "next_step": "give the request on standard input, no command-line arguments"}
    if errlog:
        try:
            os.makedirs(os.path.dirname(errlog), exist_ok=True)
            with open(errlog, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
        except OSError:
            pass
    sys.stdout.write(json.dumps(rec) + "\n")
    sys.stdout.flush()
    return 2
