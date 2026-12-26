"""What a reply holds. An answer is cut down to this list just before it is written, on the way out and into the full_result file alike: every field here was
compared with Simulink, or repeats the request. The list says what stays; whatever else the engine works out for its own use is left out, by any name.
A refusal or an error is not touched."""
SUMMARY = frozenset(("type", "steps", "min", "max", "last", "ones"))                                 # of each output, in summary.outputs
SAMPLES = frozenset(("type", "s", "wl", "fl", "ints", "bool", "vals", "hex", "t"))                   # of each output, in outputs
WHOLE = frozenset(("status", "compiled_types", "compiled_port_types", "parameter_quantization", "hw", "hw_default", "input_sha256", "full_result", "warnings"))


def _rows(x, keys):
    return {n: {k: v for k, v in row.items() if k in keys} if isinstance(row, dict) else row for n, row in x.items()} if isinstance(x, dict) else x


def kept(res, req):
    """the answer res of the request req with the fields of the list only, in the order they had"""
    if not isinstance(res, dict) or res.get("status") != "ok":
        return res
    out = {}
    for k, v in res.items():
        if k in WHOLE or k == "diagnostics" and isinstance(req, dict) and req.get("diagnostics"):
            out[k] = v
        elif k == "summary" and isinstance(v, dict):
            out[k] = {"outputs": _rows(v["outputs"], SUMMARY)} if "outputs" in v else {}
        elif k == "outputs":
            out[k] = _rows(v, SAMPLES)
    return out
