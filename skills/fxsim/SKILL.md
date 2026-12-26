---
name: fxsim
description: Simulate a discrete fixed-point Simulink design given as JSON and get the stored integers of every output, step by step; export it as a Simulink model with a check. Use it for designs with one sample rate, whose signals are real scalars or plain vectors. Not for MATLAB scripts, MATLAB Function blocks, several sample rates, matrices, complex values, or enabled, triggered or resettable parts - these are refused.
---

# fxsim

Version v0.2.0-preview, a preview: how it compares in speed, and how much it helps on real tasks, is not measured.

All paths are from the package's own folder. Once, before the first request: `sh install.sh`. No MATLAB is needed for the simulation.

## One request

- Samples that are already stored integers: `"inputs": {"x": {"s": 1, "wl": 12, "fl": 11, "ints": [1024, -2048, 2047]}}` (signed, word length, fraction length); no conversion is needed behind such an Inport.
- To see overflows, add `"diagnostics": true` to the request: `diagnostics.summary` counts wraps and saturations. Beside a decimal input it is refused.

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

- `"status": "ok"`: `outputs.y.ints` holds the stored integers, here `[307, -768, 4608, 24575]`; divide by 2^12 for the real values.
- `"status": "error"`: `code` and `where` name the place, `message` the reason. Do not work around a refusal by computing values yourself.

If a design is refused, look at three things first: give every Constant a written `OutDataTypeStr` (its default is `double`); write the output type of one block in every feedback loop; give each Data Type Conversion a decimal Inport of its own.

## The check in Simulink

```sh
engine/fxexport < examples/accumulator_export.json
```

This writes `runs/accumulator/` with the model and `check_accumulator.m`. Each export needs a new `out`. On a computer with MATLAB, Simulink and Fixed-Point Designer (R2026b), inside that folder, run the `check_batch_command_here` of the reply. It ends with `FXSIM_VERDICT PASS`, `FAIL` or `INCOMPLETE`. **Do this before you rely on a design.**

## Pages

[Designs and simulation](../../docs/en/GRAPH.md) · [Blocks](../../docs/en/BLOCKS.md) · [HDL blocks](../../docs/en/HDL_BLOCKS.md) · [The Simulink model and its check](../../docs/en/EXPORT.md) · [Errors](../../docs/en/README.md) · [Known limits](../../KNOWN_LIMITS.md)
