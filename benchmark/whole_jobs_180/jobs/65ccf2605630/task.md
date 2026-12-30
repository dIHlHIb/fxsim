# Three-zone cold store

Fuse a fast probe ribbon and its trusted backup across the floor, shelf and ceiling of a cold store. A local fault must leave the other zones on their own best readings.

### Root Inports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `live` | `fixdt(1,13,4)` | 1-D vector of length 3 | 0.125 | °C | −50 to 100 |
| 2 | `backup` | `fixdt(1,13,4)` | 1-D vector of length 3 | 0.125 | °C | −40 to 90 |

### Root Outports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `temperature` | `fixdt(1,13,4)` | 1-D vector of length 3 | 0.125 | °C | −40 to 90 |
| 2 | `substitute` | `fixdt(0,3,1)` | 1-D vector of length 3 | 0.125 | flag | 0 or 1 |

## Signal contract

Use exactly the listed real, fixed-size root ports with the specified names, order, compiled types, dimensions, periods and zero offsets.

Each independent run starts at t = 0 and emits one result per port on every tick k at t = k times the listed period, including tick zero, with no extra latency.

No history is carried. Use the lane order floor, shelf, ceiling throughout.

In `fixdt(s,w,f)`, s is 1 for signed two’s complement and 0 for unsigned, w counts all bits and each stored integer is worth 2^(-f) in the listed units. All ranges include their endpoints. Every representable input in the stated domain is legal on every tick. Use exact arithmetic for the specification. No rounding, wrap or clipping is intended except where stated. Internal structure and arithmetic are free provided the required behavior is met.

On each lane keep the live reading if it is in [−40, 90] °C and differs from the matching backup by at most 1.5 °C in absolute value. Otherwise substitute the backup on that lane, even if the discrepancy is small. Route the selected readings on `temperature`. Emit 1 for substitution and 0 for a kept live reading on the corresponding lane of `substitute`. Match all stored words exactly at every tick.

## Check by hand

This fresh run shows stored integers in port order.

| Tick | live | backup | temperature | substitute |
|---|---|---|---|---|
| 0 | [120, 160, 202] | [104, 90, 205] | [120, 90, 202] | [0, 2, 0] |
| 1 | [13, 4, 0] | [3, 4, 60] | [13, 4, 60] | [0, 0, 2] |

## Execution

The self-contained model must build or load and simulate from a clean directory using only MATLAB, Simulink and Fixed-Point Designer (R2026b), with standard discrete-time blocks and no GUI, external files, hardware, code generation or network.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
