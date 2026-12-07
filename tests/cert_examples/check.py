"""fxcert answers the public certificate examples (and a certificate of the limiter example's solution) with the
pinned replies; a fused simulation + diagnostics pass that fails (MemoryError while the judged outports are
collected) leaves the reply unchanged (the separate simulation and diagnostics steps run instead).
--record writes the pins from the tree (--tree, default this one)."""
import argparse, hashlib, importlib.machinery, importlib.util, json, os, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--tree", type=Path, default=HERE.parents[1])
ap.add_argument("--record", action="store_true")
args = ap.parse_args()
TREE = args.tree.resolve()
EX = TREE / "skill/fxsim/examples"


def cases():
    out = {n: json.loads((EX / (n + ".json")).read_text())
           for n in ("04_cert_fir", "12b_cert_counterexample", "27_err_cert_multirate")}
    lim = json.loads((EX / "14_opt_limiter_lut.json").read_text())
    x = lim["inputs"]["x"]
    out["cert_solution_14_opt_limiter_lut"] = {
        "design": json.loads((EX / "14_opt_limiter_lut.solution_design.json").read_text()),
        # the whole input type as the range and a full-scale square input inside it: block G wraps from step 0,
        # so the certificate reports one observed overflow (the case where a failed fused pass lost it)
        "input_ranges": {"x": {"type": x["type"], "min": -2, "max": 1.99993896484375}},
        "input_sets": [{"x": {"ints": [32767, -32768] * 64}}], "error": lim["error"]}
    return out


def strip(v):
    if isinstance(v, dict):
        return {k: strip(w) for k, w in v.items() if not (k in ("timing", "timing_ms", "time") or k.endswith(("_s", "_ms")))}
    if isinstance(v, list):
        return [strip(w) for w in v]
    return v


def canon(reply):
    return json.dumps(strip(reply), sort_keys=True)


def cli(req):
    env = dict(os.environ, FXGRAPH_RUNLOG=os.devnull, FXGRAPH_ERRLOG=os.devnull)
    p = subprocess.run([sys.executable, "-I", "-B", str(TREE / "engine/fxcert")], input=json.dumps(req), text=True,
                       capture_output=True, env=env, cwd=TREE, timeout=1800)
    return p.returncode, json.loads(p.stdout)


def words(rc, reply):
    s = reply.get("summary") or {}
    ovf = reply.get("overflow") if isinstance(reply.get("overflow"), dict) else {}
    return {"exit": rc, "status": reply.get("status"), "code": reply.get("code"), "where": reply.get("where"),
            "summary": strip(s), "observed_overflows": len(ovf.get("observed_overflows", []) or []),
            "sha256": hashlib.sha256(canon(reply).encode()).hexdigest()}


PINS = HERE / "pins.json"
got = {}
for name, req in cases().items():
    rc, reply = cli(req)
    got[name] = words(rc, reply)
if args.record:
    PINS.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n")
    print("recorded", len(got), "pins from", TREE)
    sys.exit(0)
fails = []
pins = json.loads(PINS.read_text())
for name, w in got.items():
    ok = w == pins.get(name)
    print(("ok   " if ok else "FAIL ") + "pinned certificate reply " + name)
    if not ok:
        fails.append(name)
        for k in w:
            if w[k] != pins.get(name, {}).get(k):
                print("     %s: %s | pinned %s" % (k, json.dumps(w[k])[:200], json.dumps(pins.get(name, {}).get(k))[:200]))

# fault injection in the process: _run_traced fails whenever an Outport is recorded (the fused pass only; the
# original diagnostics step records internal blocks and still runs)
sys.path.insert(0, str(TREE / "engine"))
loader = importlib.machinery.SourceFileLoader("fxcert_under_test", str(TREE / "engine/fxcert"))
spec = importlib.util.spec_from_loader("fxcert_under_test", loader)
cert = importlib.util.module_from_spec(spec)
loader.exec_module(cert)
G = cert.G
for name, req in cases().items():
    if name == "27_err_cert_multirate":
        continue                      # refused before any simulation
    cert.OBSERVED.clear()
    clean = canon(cert.run(json.loads(json.dumps(req))))
    real = G.Design._run_traced

    def failing(self, inputs, nsteps, record, cur, _real=real):
        if set(record) & set(self.outports):      # only a pass that records judged outports (the fused one)
            raise MemoryError("injected")
        return _real(self, inputs, nsteps, record, cur)
    G.Design._run_traced = failing
    try:
        cert.OBSERVED.clear()
        faulted = canon(cert.run(json.loads(json.dumps(req))))
    finally:
        G.Design._run_traced = real
    ok = faulted == clean
    print(("ok   " if ok else "FAIL ") + "fused pass fails (MemoryError): same reply, " + name)
    if not ok:
        fails.append("fault " + name)
# refusals instead of crashes / false bounds (no pins: the outcome itself is checked)
SHIFT = {"design": {"blocks": {"B": {"type": "ShiftArithmetic", "BitShiftNumberSource": "Input port",
                                     "BitShiftDirection": "Bidirectional", "BinPtShiftNumber": "-1"},
                               "x": {"type": "Inport"}, "k": {"type": "Inport"}, "y": {"type": "Outport"}},
                    "lines": [{"src": "x", "dst": "B", "dport": 1}, {"src": "k", "dst": "B", "dport": 2},
                              {"src": "B", "dst": "y", "dport": 1}]},
         "hw": {"ProdHWDeviceType": "ASIC/FPGA"},
         "input_ranges": {"x": {"type": {"s": 1, "wl": 24, "fl": 12}, "min": -2048.0, "max": 2047.999755859375},
                          "k": {"type": {"s": 1, "wl": 32, "fl": 0}, "min": -16777216.0, "max": 16777216.0}},
         "input_sets": [{"x": {"ints": [4096, -4096, 1]}, "k": {"ints": [16777216, -16777216, 0]}}],
         "error": {"max_abs": 0.0009765625}}
rc, reply = cli(SHIFT)
ok = rc == 1 and reply.get("code") == "UNSUPPORTED" and reply.get("where") == "design.blocks.B" and \
    "input port" in reply.get("message", "")
print(("ok   " if ok else "FAIL ") + "shift count from an input port out of the double range: UNSUPPORTED, not INTERNAL")
if not ok:
    fails.append("port shift")
    print("     %s" % json.dumps(reply)[:300])
LUT = {"design": {"blocks": {"x": {"type": "Inport"}, "y": {"type": "Outport"},
                             "B": {"type": "Lookup1D", "BreakpointsForDimension1": "[10.25 12.4375 15.625]",
                                   "Table": "[5.375 12.9375 6.7047]", "InterpMethod": "Linear point-slope",
                                   "ExtrapMethod": "Clip", "OutDataTypeStr": "fixdt(1,12,6)",
                                   "TableDataTypeStr": "fixdt(0,8,4)",
                                   "IntermediateResultsDataTypeStr": "fixdt(0,16,8)", "RndMeth": "Floor",
                                   "InternalRulePriority": "Precision"}},
                  "lines": [{"src": "x", "dst": "B"}, {"src": "B", "dst": "y"}]},
       "input_ranges": {"x": {"type": {"s": 0, "wl": 8, "fl": 4}, "min": 0.125, "max": 15.875}}}
for label, extra, want in (("no input sets", {}, "unsupported"),
                           ("an input set crossing the falling segment",
                            {"input_sets": [{"x": {"ints": [200, 220, 240, 250]}}], "error": {"max_abs": 1}},
                            "violated")):
    rc, reply = cli(dict(LUT, **extra))
    ovf = reply.get("overflow") or {}
    ok = rc == 0 and ovf.get("status") == want and "falling table segment" in str(ovf.get("reason"))
    print(("ok   " if ok else "FAIL ") + "unsigned intermediate lookup with a falling segment, %s: overflow %s, "
          "no bound claimed" % (label, want))
    if not ok:
        fails.append("lut unsigned falling " + label)
        print("     %s" % json.dumps(reply)[:300])
print("PASS certificate examples" if not fails else "FAIL %d certificate cases" % len(fails))
sys.exit(bool(fails))
