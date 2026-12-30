---
name: fxsim
description: Simulate a discrete fixed-point Simulink design given as JSON and get the stored integers of every output, step by step; export it as a Simulink model with a check. Use it for discrete designs whose signals are real scalars or plain vectors. Not for MATLAB scripts, MATLAB Function blocks, matrix signals or complex values - these are refused.
---

# fxsim

**An ordinary job (thresholds, latches, timers, counters, filters, ramps, simple loops, one sample rate)? Read [the first page](../../docs/en/FIRST.md) now, and nothing else, not even the rest of this one:** it holds a whole worked job to change into yours. What follows is for the rest.

Version v0.3.1-preview: how an agent with it compares with one using MATLAB on whole jobs, in time and in right answers: [180 whole jobs](../../docs/en/WHOLE_JOBS.md).

All paths are from the package's own folder. Once, before the first request: `sh install.sh`. No MATLAB is needed for the simulation.

## One request

- Samples that are already stored integers: `"inputs": {"x": {"s": 1, "wl": 12, "fl": 11, "ints": [1024, -2048, 2047]}}` (signed, word length, fraction length); no conversion is needed behind such an Inport.
- To see overflows, add `"diagnostics": true` to the request: `diagnostics.summary` counts wraps and saturations (with `"detail": "summary"` the counts stand in `diagnostics` itself: `total_wraps`, `first_event`). Without it the reply still names the first overflow of a block, under `overflow`. Read `warnings` too. If `overflow` begins with "not counted" or "not checked", or `diagnostics` says `"available": false`, nobody has counted: treat overflow as unknown. The same where a request with `diagnostics` is refused.

A design goes in as JSON. Decimal samples go straight into a Data Type Conversion with a written type:

```sh
engine/fxgraph <<'E'
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "1"},
                       "q": {"type": "DataTypeConversion", "OutDataTypeStr": "fixdt(1,16,12)", "RndMeth": "Nearest", "SaturateOnIntegerOverflow": "on"},
                       "g": {"type": "Gain", "Gain": "0.75", "OutDataTypeStr": "fixdt(1,16,12)"},
                       "y": {"type": "Outport"}},
            "lines": [{"src": "x", "dst": "q"}, {"src": "q", "dst": "g"}, {"src": "g", "dst": "y"}]},
 "inputs": {"x": {"type": "double", "vals": [0.1, -0.25, 1.5, 9.0]}}}
E
```

- A boolean output stands under `bool`, a floating one under `vals` and `hex`.
- `"status": "ok"`: `outputs.y.ints` holds the stored integers, here `[307, -768, 4608, 24575]`; divide by 2^12 for the real values.
- An answer holds for the hardware it names (`hw`; x86-64 when you write none). If your model's hardware is refused, one for x86-64 is no substitute: say that it was not answered.
- **What a page or a refusal tells you to write instead makes another design,** unless it says that the values are the same: types, rounding or timing can differ from the one that was refused. Say what you changed, and replay the design that you hand in.
- `"status": "error"`: `code` and `where` name the place, `message` the reason. Do not work around a refusal by computing values yourself. Read the place and the reason it names (five messages should not be followed: [known limits](../../KNOWN_LIMITS.md)); then look in [what is new](../../docs/en/NEW.md), [what is refused](../../docs/en/REFUSED.md) and the ready [rebuilds](../../docs/en/RECIPES.md).

Taking a design from a model file? A parameter that is left out there can have another value than one left out here: read it in Simulink and write it. `LEFT_OUT` in `warnings` names those that may change this answer; read each message, some say that the effect was not checked.

If a design is refused, look at three things first: give every Constant a written `OutDataTypeStr` (its default is `double`); write the output type of one block in every feedback loop; where one decimal Inport feeds several Data Type Conversions, give each an Inport of its own with the same samples.

## From Python

Copy this and change the design. For many variants send `fxgraph` many requests: one JSON object per line on standard input, one reply per line; read each reply line by itself. `fxexport` takes one request a call.

```python
import json, subprocess

def fx(tool, request):                      # tool: "fxgraph" or "fxexport"; run this from the fxsim folder
    p = subprocess.run(["python3", "-I", "engine/" + tool], input=json.dumps(request), capture_output=True, text=True)
    return json.loads(p.stdout)

design = {"blocks": {"x": {"type": "Inport"},
                     "g": {"type": "Gain", "Gain": "0.75", "OutDataTypeStr": "fixdt(1,16,8)"},
                     "y": {"type": "Outport"}},
          "lines": [{"src": "x", "dst": "g"}, {"src": "g", "dst": "y"}]}
request = {"design": design, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [256, -512, 100]}}}

r = fx("fxgraph", request)
if r["status"] != "ok":
    raise SystemExit("%s at %s: %s" % (r["code"], r["where"], r["message"]))
y = r["outputs"]["y"]
if "ints" in y:                                              # this example has one scalar Outport named y
    scale = y["slope"] if "slope" in y else 2 ** (-y["fl"])  # an integrator can give a slope that is no power of two
    print(y["ints"], [v * scale for v in y["ints"]])         # [192, -384, 75] [0.75, -1.5, 0.29296875]
else: print(y.get("bool", y.get("vals")))                    # boolean, or floating with its exact bits in y["hex"]

e = fx("fxexport", dict(request, name="my_gain", out="runs/my_gain"))
if e["status"] != "ok": print(e["message"])
elif e.get("format") == "script": print("in", e["out"], "run: matlab -batch \"run('main.m')\"")    # one file, main.m: it builds the model and prints PASS or FAIL
else: print("in", e["out"], "run:", e["check_batch_command_here"])                              # a package: model, inputs, check
```

## The check in Simulink

```sh
engine/fxexport < examples/accumulator_export.json
```

This writes `runs/accumulator/` with the model and `check_accumulator.m`. Each export needs a new `out`. **Before you hand in, hold `ports` in the reply of `fxexport` against the job, line by line:** number, name, type, width, sample time. A port's number is the order in which the Outports are declared in `blocks`, unless you write `Port`; the same holds for the Inports. On a computer with MATLAB, Simulink and Fixed-Point Designer (R2026b), inside that folder, run the `check_batch_command_here` of the reply. It ends with `FXSIM_VERDICT PASS`, `FAIL` or `INCOMPLETE`. **Do this before you rely on a design.** `PASS`: Simulink gave the same values, types and times on these samples (slopes and sample times within the few last places that [known limits](../../KNOWN_LIMITS.md#checks-and-port-numbers) names). `INCOMPLETE`: nothing is verified yet; mend what `reason` names and run it again. `FAIL`: do not use the numbers; read `reason` and `first_diff`. For a value that differs `first_diff` names the output, the sample and both words; other failures have other fields.

**Many designs come as one script instead** (`"format": "script"` in the reply, only `main.m`): run `main.m`, for a PID draft the `check_command` of the reply. It prints the model's name with `PASS`, or `FAIL` and the reason; a PID draft prints lines of its settings and samples before that, so read the last line. There is no `FXSIM_VERDICT` and no `first_diff`. It compares values, types and times; which settings it looks at differs from script to script.

## Pages

For a job that the first page does not cover: read Known limits before you draw the design, then in Blocks the section of each block you use; the others when you need them.

[Designs and simulation](../../docs/en/GRAPH.md) · [Blocks](../../docs/en/BLOCKS.md) · [HDL blocks](../../docs/en/HDL_BLOCKS.md) · [The Simulink model and its check](../../docs/en/EXPORT.md) · [Errors](../../docs/en/README.md) · [Known limits](../../KNOWN_LIMITS.md) · [Rebuilds of refused blocks](../../docs/en/RECIPES.md)
