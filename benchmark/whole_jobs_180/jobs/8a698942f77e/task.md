# Trim rack dispatch

A framing shop can draw one strip from either of two racks per order. Pick the tightest usable fit without leaving a scrap too short for the return clamp. The requested length already includes the saw allowance.

### Root Inports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `west` | `fixdt(1,13,3)` | scalar (width 1) | 0.25 | cm | 0 to 400 |
| 2 | `east` | `fixdt(1,13,3)` | scalar (width 1) | 0.25 | cm | 0 to 400 |
| 3 | `order` | `fixdt(1,13,3)` | scalar (width 1) | 0.25 | cm | 0.125 to 400 |

### Root Outports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `rack` | `fixdt(0,5,1)` | scalar (width 1) | 0.25 | rack number | 0, 1 or 2 |
| 2 | `spare` | `fixdt(1,13,3)` | scalar (width 1) | 0.25 | cm | 0 to 400 |

## Signal contract

Use exactly the listed real, fixed-size root ports with the specified names, order, compiled types, dimensions, periods and zero offsets.

Each independent run starts at t = 0 and emits one result per port on every tick k at t = k times the listed period, including tick zero, with no extra latency.

Each tick presents fresh inventory. There is no state or start-up exception.

In `fixdt(s,w,f)`, s is 1 for signed two’s complement and 0 for unsigned, w counts all bits and each stored integer is worth 2^(-f) in the listed units. All ranges include their endpoints. Every representable input in the stated domain is legal on every tick. Use exact arithmetic for the specification. No rounding, wrap or clipping is intended except where stated. Internal structure and arithmetic are free provided the required behavior is met.

A strip qualifies only if its length minus the order is exactly zero or at least 1.5 cm. Among qualifying strips take the one leaving the least material. If both qualify with equal remainders take east. If neither qualifies make no cut. Emit the chosen rack number on `rack`, using 1 for west, 2 for east and 0 for no cut. Emit its remaining length on `spare`, or zero if no cut is made. Both stored words must be exact on every tick.

## Check by hand

This fresh run shows stored integers in port order.

| Tick | west | east | order | rack | spare |
|---|---|---|---|---|---|
| 0 | 124 | 160 | 90 | 2 | 34 |
| 1 | 70 | 65 | 64 | 0 | 0 |
| 2 | 50 | 70 | 52 | 4 | 18 |
| 3 | 232 | 232 | 48 | 4 | 184 |

## Execution

The self-contained model must build or load and simulate from a clean directory using only MATLAB, Simulink and Fixed-Point Designer (R2026b), with standard discrete-time blocks and no GUI, external files, hardware, code generation or network.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
