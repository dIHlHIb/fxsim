"""2-D Lookup Table on x86-64 with InternalRulePriority Speed and an inherited fraction type: answered only on
the verified span, refused elsewhere.
  - 'Inherit: Same as output' with a table type other than the output type is refused (1-LSB differences against Simulink:
    table fixdt(1,13,7) into fixdt(1,24,19); fixdt(1,8,4) into fixdt(1,8,2) with UseLastTableValue off and on;
    fixdt(1,15,13) into fixdt(1,11,9) with UseLastTableValue on and a clipped input).
  - uint8 x uint8 inputs are refused except the verified uint8 table = output tuples.
  - type combinations not verified together are refused, even where each type is verified;
  - designs inside the span are answered, with the same output on the python, auto and c engines."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "ref"))
sys.path.insert(0, HERE)
import blockspec  # noqa: E402
import fxcore as fc  # noqa: E402

ENV = dict(os.environ, FXGRAPH_ERRLOG=os.devnull, FXGRAPH_RUNLOG=os.devnull)
fails = 0


def run(q, engine):
    p = subprocess.run([os.path.join(HERE, "fxgraph")], input=json.dumps(dict(q, engine=engine)).encode(),
                       capture_output=True, env=ENV)
    return json.loads(p.stdout.decode().strip().splitlines()[-1])


def expect(name, ok, o):
    global fails
    print(("ok  " if ok else "FAIL"), name, o.get("status"), str(o.get("message", ""))[:120])
    fails += not ok


def lut2d(bp1, bp2, table, tt, out, rnd, sat, ult, t1, t2, x1, x2, itxt="Inherit: Same as output"):
    b = {"type": "Lookup2D", "BreakpointsForDimension1": bp1, "BreakpointsForDimension2": bp2, "Table": table,
         "TableDataTypeStr": "fixdt(%d,%d,%d)" % tt, "OutDataTypeStr": "fixdt(%d,%d,%d)" % out,
         "IntermediateResultsDataTypeStr": itxt, "InterpMethod": "Linear point-slope",
         "ExtrapMethod": "Clip", "RndMeth": rnd, "SaturateOnIntegerOverflow": sat, "UseLastTableValue": ult,
         "InputSameDT": "off"}
    return {"design": {"blocks": {"x1": {"type": "Inport"}, "x2": {"type": "Inport"}, "L": b, "y": {"type": "Outport"}},
                       "lines": [{"src": "x1", "dst": "L", "dport": 1}, {"src": "x2", "dst": "L", "dport": 2},
                                 {"src": "L", "dst": "y"}]},
            "inputs": {"x1": {"s": t1[0], "wl": t1[1], "fl": t1[2], "ints": x1},
                       "x2": {"s": t2[0], "wl": t2[1], "fl": t2[2], "ints": x2}}, "nsteps": len(x1)}


REFUSED = [
    ("Same as output, table fixdt(1,13,7) into fixdt(1,24,19)", lut2d("[-598.5625 -418.5]", "[-471.0 -167.0625]", "[3.671875 -7.296875; -6.9921875 4.6328125]",
                 (1, 13, 7), (1, 24, 19), "Zero", "off", "off", (1, 15, 4), (1, 15, 4), [-6980], [-4803])),
    ("Same as output, table fixdt(1,8,4) into fixdt(1,8,2)", lut2d("[16.5771484375 19.12939453125]", "[23.38427734375 26.34130859375]",
                   "[-7.6875 -1.9375; 7.625 -4.0625]", (1, 8, 4), (1, 8, 2), "Zero", "off", "off",
                   (0, 16, 11), (0, 16, 11), [35069], [47892])),
    ("Same as output, table fixdt(1,8,4) into fixdt(1,8,2), UseLastTableValue on", lut2d("[16.5771484375 19.12939453125]", "[23.38427734375 26.34130859375]",
                                         "[-7.6875 -1.9375; 7.625 -4.0625]", (1, 8, 4), (1, 8, 2), "Zero", "off",
                                         "on", (0, 16, 11), (0, 16, 11), [35069], [47892])),
    ("Same as output, table fixdt(1,15,13) into fixdt(1,11,9), clipped input", lut2d("[213.986328125 237.712890625]", "[0.01416015625 0.017578125]",
                   "[0.3116455078125 -0.6990966796875; 0.702392578125 0.737060546875]", (1, 15, 13), (1, 11, 9),
                   "Ceiling", "on", "on", (1, 19, 9), (1, 8, 12), [121708], [127])),
]
for name, q in REFUSED:
    for eng in ("python", "auto", "c"):
        o = run(q, eng)
        expect("%s refused on %s" % (name, eng), o.get("status") == "error" and "Same as output" in json.dumps(o), o)

# uint8 x uint8 inputs with an sfix8_En4 table and output: the fraction type is not verified -- refused
q = lut2d("[0 100 255]", "[0 50 255]", "[1 -2 3; -4 5 -6; 7 -7 0.5]", (1, 8, 4), (1, 8, 4), "Simplest", "off", "off",
          (0, 8, 0), (0, 8, 0), [0, 77, 200, 255], [3, 99, 128, 254], itxt=fc._INHERIT_RULE)
for eng in ("python", "auto", "c"):
    o = run(q, eng)
    expect("uint8 x uint8, sfix8_En4 table refused on %s" % eng, o.get("status") == "error", o)

# each type of these is recorded, but not the combination (sfix16_En8 inputs, table, intermediate / output): refused
# since the rule checks the joint type tuple (fxcore._L2H_JOINT)
JOINT_UNRECORDED = [
    ("internal rule, table = output sfix16_En8",
     lut2d("[-10 0 12.5]", "[-4 3 9]", "[1.5 -2.25 3; -4 5.75 -6; 7.125 -7 0.5]", (1, 16, 8), (1, 16, 8), "Floor",
           "off", "off", (1, 16, 8), (1, 16, 8), [-3000, -2560, 0, 777, 3200], [-1024, 0, 513, 1999, 2304],
           itxt=fc._INHERIT_RULE)),
    ("explicit intermediate sfix16_En8, UseLastTableValue on",
     lut2d("[-10 0 12.5]", "[-4 3 9]", "[1.5 -2.25 3; -4 5.75 -6; 7.125 -7 0.5]", (1, 16, 8), (1, 16, 8), "Nearest",
           "off", "on", (1, 16, 8), (1, 16, 8), [-3000, -2560, 0, 777, 3200], [-1024, 0, 513, 1999, 2304],
           itxt="fixdt(1,16,8)")),
]
for name, q in JOINT_UNRECORDED:
    for eng in ("python", "auto", "c"):
        o = run(q, eng)
        expect("%s refused on %s" % (name, eng), o.get("status") == "error" and
               "not supported together" in o.get("message", ""), o)

ANSWERED = [
    # the recorded uint8 x uint8 tuple (uint8 table and output, internal rule, Simplest)
    ("uint8 x uint8, uint8 table = output", "fixdt(0,17,16)",
     lut2d("[0 100 255]", "[0 50 255]", "[0 20 255; 40 7 100; 255 0 33]", (0, 8, 0), (0, 8, 0), "Simplest", "off",
           "off", (0, 8, 0), (0, 8, 0), [0, 77, 200, 255], [3, 99, 128, 254], itxt=fc._INHERIT_RULE)),
]
for name, ft, q in ANSWERED:
    p = dict(blockspec.DEFAULTS["Lookup2D"], **q["design"]["blocks"]["L"])
    ins = [(q["inputs"][k]["s"], q["inputs"][k]["wl"], q["inputs"][k]["fl"]) for k in ("x1", "x2")]
    _bqs, tq, out_t = fc._lut2d_setup(p, ins)
    try:
        got = fc.lut2d_inherited_fraction(p, tq, fc._lut2d_itype(p, out_t, False), False, out_t, ins)
    except ValueError as e:
        got = "refused: %s" % e
    print(("ok  " if got == ft else "FAIL"), name, "fraction type", got)
    fails += got != ft
    outs = {}
    for eng in ("python", "auto", "c"):
        o = run(q, eng)
        expect("%s answered on %s" % (name, eng), o.get("status") == "ok", o)
        outs[eng] = json.dumps(o.get("outputs", o.get("result")), sort_keys=True)
    same = len(set(outs.values())) == 1
    print(("ok  " if same else "FAIL"), name, "python = auto = c")
    fails += not same
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)
