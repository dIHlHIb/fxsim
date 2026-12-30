# The first page: from a job to a checked design

中文：[docs/zh/FIRST.md](../zh/FIRST.md)

Read this page and nothing else for an ordinary job: thresholds, latches, timers, counters, filters, ramps, simple loops, one sample rate. Open another page only when a reply sends you there, or when you need a block that is not in the table below.

fxsim calculates a design of fixed-point blocks as Simulink does and writes it as a Simulink model with a check. There is no MATLAB here: your user runs that check. `sh install.sh` once; run everything from the package's folder.

## Before you hand in a design

- **Ports:** the number of an Inport or Outport is the order in which you write it in `blocks`, unless you write `Port`; its name is the block's name. Write both as the job asks before the first run.
- **Before you hand in, hold `ports` in the reply of `fxexport` against the job, line by line:** number, name, type, width, sample time. A port's number is the order in which the Outports are declared in `blocks`, unless you write `Port`; the same holds for the Inports. `not told` stands where fxsim is not sure. In an export that is a script (`main.m` only) the model's own blocks are called `b1`, `b2` and so on; there `ports` gives both names.
- **An output driven by constants alone** has the sample time Inf in Simulink and is logged once, at t = 0; the replies of `fxgraph` and `fxexport` say so in `port_warning`, but not behind every block ([known limits](../../KNOWN_LIMITS.md#checks-and-port-numbers)). If it has to run at the period, write `SampleTime` = the period at every Inport and at every Constant that leads to it ([example](EXPORT.md#an-output-driven-by-constants)). On fixed-point signals that is answered where only Gain, Sum, Data Type Conversion, Mux, Demux, Selector or Unit Delay stand between; behind the other blocks we tried, such as Bias, Product, Saturation, Abs or a comparison, it was refused.

## A whole job

*A tank: smooth the level, pump on below 2 m, off above 5 m, alarm once the pump has run for 5 s without a break.* Save this as `job.py`, run `python3 job.py`, then change it into your own.

```python
import json, subprocess

T = "0.1"                                          # sample time in seconds, the same at every Inport
LEVEL, FINE, COUNT = "fixdt(1,16,8)", "fixdt(1,32,16)", "uint8"
blocks, lines = {}, []

def add(name, type, *sources, **parameters):       # sources in the order of the block's inputs
    blocks[name] = dict(parameters, type=type)
    lines.extend({"src": s, "dst": name, "dport": i} for i, s in enumerate(sources, 1))

def ask(tool, request):                            # "fxgraph" calculates, "fxexport" writes the Simulink model
    p = subprocess.run(["python3", "-I", "engine/" + tool], input=json.dumps(request), capture_output=True, text=True)
    r = json.loads(p.stdout)
    if r["status"] != "ok": raise SystemExit("%s at %s: %s" % (r["code"], r["where"], r["message"]))
    return r

add("level", "Inport", SampleTime=T)
# smoothing: y = y + (level - y) / 8
add("diff", "Sum", "level", "y_was", Inputs="+-", AccumDataTypeStr=FINE, OutDataTypeStr=FINE)
add("part", "Gain", "diff", Gain="1/8", ParamDataTypeStr="fixdt(1,16,15)", OutDataTypeStr=FINE, RndMeth="Nearest")
add("y", "Sum", "y_was", "part", Inputs="++", AccumDataTypeStr=FINE, OutDataTypeStr=FINE)
add("y_was", "UnitDelay", "y", InitialCondition="3")
# latch: on when low, stays on until high
add("low", "CompareToConstant", "y", relop="<", const="2")
add("not_high", "CompareToConstant", "y", relop="<=", const="5")
add("stay", "LogicalOperator", "pump_was", "not_high", Operator="AND", Inputs="2")
add("pump", "LogicalOperator", "low", "stay", Operator="OR", Inputs="2")
add("pump_was", "UnitDelay", "pump", InitialCondition="0")
# timer: counts samples while the pump runs, stops at 51 (5 s after the first one), back to 0 when it stops
add("one", "Constant", Value="1", OutDataTypeStr=COUNT)
add("zero", "Constant", Value="0", OutDataTypeStr=COUNT)
add("plus", "Sum", "n_was", "one", Inputs="++", AccumDataTypeStr=COUNT, OutDataTypeStr=COUNT)
add("most", "Saturation", "plus", LowerLimit="0", UpperLimit="51", OutDataTypeStr=COUNT)
add("n", "Switch", "most", "pump", "zero", Criteria="u2 ~= 0", OutDataTypeStr=COUNT)
add("n_was", "UnitDelay", "n", InitialCondition="0")
add("long", "CompareToConstant", "n", relop=">=", const="51")
add("pump_on", "Outport", "pump")
add("alarm", "Outport", "long")
add("smooth", "Outport", "y")

metres = [3.0] * 5 + [1.0] * 80 + [6.0] * 40       # your own test: reach every threshold, timer and reset
request = {"design": {"blocks": blocks, "lines": lines},
           "inputs": {"level": {"s": 1, "wl": 16, "fl": 8, "ints": [round(v * 256) for v in metres]}}}

out = ask("fxgraph", dict(request, diagnostics=True))
print("warnings:", out.get("warnings", []))
print("overflows:", out["diagnostics"]["summary"])
pump, alarm = out["outputs"]["pump_on"]["bool"], out["outputs"]["alarm"]["bool"]
y = [v / 2 ** out["outputs"]["smooth"]["fl"] for v in out["outputs"]["smooth"]["ints"]]

# the same rules once more in plain Python: does the design do what the user asked?
state, was, run = 3.0, False, 0
for k, v in enumerate(metres):
    state += (v - state) / 8
    was = state < 2 or (was and state <= 5)
    run = run + 1 if was else 0
    assert (bool(pump[k]), bool(alarm[k])) == (was, run >= 51) and abs(y[k] - state) < 0.001, k
print("as asked at all", len(metres), "samples; pump on at", pump.index(1), "alarm at", alarm.index(1))

e = ask("fxexport", dict(request, name="tank", out="runs/tank"))     # a new `out` each time, or "replace": True
print("in", e["out"], "run", e.get("check_batch_command_here", "main.m"))
```

It ends with `as asked at all 125 samples; pump on at 10 alarm at 60` and `in runs/tank run matlab -batch ...`.

## The six steps

1. **Write down what the user left open** (at the threshold itself, at the first sample, both buttons at once) and what you chose. Say it with the result.
2. **Choose the types** (below), draw the blocks, give the Inports the sample time.
3. **Calculate** with inputs that reach every threshold, limit and reset. Read `warnings` and the overflow counts.
4. **Hold the answer against a second reckoning of your own**, as above. fxsim shows what the blocks do, not that they are the right blocks.
5. **Export early**, before you polish: some designs are calculated and cannot be exported yet.
6. **Hand over the folder and the command.** `PASS`: Simulink gave the same values, types and times on these samples. Until somebody has run it, say that Simulink has not checked the design. If only `main.m` is written, run that: it prints `PASS` or `FAIL`.

## Samples in, samples out

| The user's signal | `inputs` |
|---|---|
| already integers, 8 bits behind the point | `{"s": 1, "wl": 16, "fl": 8, "ints": [768, -256]}` |
| true / false | `{"type": "boolean", "ints": [0, 1]}` |
| decimals | `{"type": "double", "vals": [0.1, 2.5]}`, and the one line of that Inport goes into a `DataTypeConversion` with a written type, `RndMeth` `Nearest`, `SaturateOnIntegerOverflow` `on` |

All inputs have the same number of samples. In the reply an integer or fixed-point output is under `ints` (value = integer / 2^`fl`), a true/false one under `bool`. With a decimal input overflows are not counted: check the ranges yourself, or test once more with integers.

## Types

- `fixdt(1,16,8)`: signed, 16 bits, 8 of them behind the point: -128 to 127.996 in steps of 1/256. `fixdt(0,16,8)`: unsigned. Also `int8` to `uint32`, `boolean`.
- **Write `OutDataTypeStr` at every Sum, Gain, Product, Constant, Switch, Saturation, MinMax, Sqrt and conversion; `AccumDataTypeStr` at every Sum; `ParamDataTypeStr` at every Gain.** An untyped numeric Constant can change the calculation to `double` or cause a refusal.
- Whole bits: enough for the largest value, one more for each doubling in a sum. Bits behind the point: in a slow filter or a ramp 8 to 14 more than the signal has, or small steps round to nothing.
- **Sum, Gain, Product and Data Type Conversion round fixed-point results down and wrap around by default.** To change that write `"RndMeth": "Nearest"`, `"SaturateOnIntegerOverflow": "on"`. Parameters can round differently: look at `parameter_quantization` in the reply. Saturation always limits and takes no `SaturateOnIntegerOverflow`.

## The blocks of ordinary jobs

| `type` | inputs, in order | parameters |
|---|---|---|
| `Inport`, `Outport` | | `SampleTime` at each Inport, all the same |
| `Constant` | none | `Value`, `OutDataTypeStr` |
| `Sum` | one for each sign | `Inputs` `"+-"`, `AccumDataTypeStr`, `OutDataTypeStr` |
| `Gain` | 1 | `Gain`, `ParamDataTypeStr`, `OutDataTypeStr` |
| `Product` | 2 | `Inputs` `"2"`, or `"*/"` to divide the first by the second; `OutDataTypeStr` |
| `UnitDelay` | 1 | `InitialCondition` |
| `Delay` | 1 | `DelayLength` (left out it is 2), `InitialCondition` |
| `Switch` | taken when true, control, taken when false | `Criteria` `"u2 ~= 0"`, `OutDataTypeStr` |
| `CompareToConstant` | 1 | `relop` (`<` `<=` `==` `~=` `>=` `>`), `const` |
| `RelationalOperator` | 2 | `Operator`, the same six |
| `LogicalOperator` | `Inputs` many | `Operator` `AND` `OR` `XOR` `NAND` `NOR` `NOT`, `Inputs` `"2"` |
| `Saturation` | 1 | `LowerLimit`, `UpperLimit`, `OutDataTypeStr` |
| `MinMax` | `Inputs` many, up to 8, from three on all of one type; for more put several behind one another | `Function` `min` or `max`, `Inputs` `"2"`, `OutDataTypeStr` |
| `Sqrt` | 1 | `OutDataTypeStr` |
| `DataTypeConversion` | 1 | `OutDataTypeStr`, `RndMeth`, `SaturateOnIntegerOverflow` |

Parameter values are text. Every loop needs a `UnitDelay`, a `Delay` or a `DiscreteIntegrator` with the method Forward Euler in it.

## Pieces to put together

| Wanted | Draw |
|---|---|
| on at one threshold, off at another | `pump` above: `on = low OR (was AND NOT high)` |
| a button's moment, not its length | `x AND NOT x_was`, `x_was` a UnitDelay of x |
| stays on until reset | `on = set OR (was AND NOT reset)`: set wins. `(set OR was) AND NOT reset`: reset wins |
| for so long without a break; still so long afterwards | `n` above. Afterwards: a Switch that loads the number while true, else counts down to 0 |
| keep the last value while `en` is false | Switch: the signal, `en`, its own UnitDelay |
| every N-th sample | count 0 to N-1: compare the UnitDelay with N-1, a Switch puts 0 instead of the sum |
| ramp of at most d a sample | `Saturation` of (wanted - was) to -d..d, added to `was`; d = rate times sample time, with 22 bits or so behind the point |
| smoothing | `y` above: 1/8 a sample is a time constant of about 8 samples |
| mean of the last N samples | sum = was + x - x delayed by N, all with the signal's own bits behind the point, so nothing drifts; then a Gain of 1/N (exact when N is a power of two) |

Ready PI, PID, modulo and more: [RECIPES.md](RECIPES.md).

## When it says no

A refusal names `code`, `where` and what to change. Do what `message` says; do not reckon the values yourself instead. What it tells you to write makes another design: types, rounding or timing can differ. Say what you changed; six pieces of advice are [not to be followed](../../KNOWN_LIMITS.md#do-not-follow-this-advice). This stopped agents who used fxsim for the first time:

- **a `double` beside fixed point**: a decimal input that does not go straight into a conversion. A Constant without a type is one too.
- **several sample rates**: do it at one rate, with "every N-th sample" and Switches in front of the UnitDelays.
- **tables**: write numbers, not a formula, and `TableDataTypeStr`; for a 1-D table `ExtrapMethod` `Clip`.

`ALGEBRAIC_LOOP` means a loop without any of these three: a UnitDelay, a Delay, a Forward Euler DiscreteIntegrator.

More: [what is refused](REFUSED.md), [blocks](BLOCKS.md), [known limits](../../KNOWN_LIMITS.md).
