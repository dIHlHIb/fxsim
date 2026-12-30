# Seven-pocket feeder

A seed feeder advances one pocket when a pellet interrupts the light curtain. Track its position and announce completed revolutions without double-counting a long interruption.

### Root Inports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `light` | `fixdt(1,11,4)` | scalar (width 1) | 0.015625 | V | 0 to 5 |

### Root Outports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `pocket` | `fixdt(0,6,1)` | scalar (width 1) | 0.015625 | pocket number | integers 0 to 6 |
| 2 | `turn` | `fixdt(0,3,1)` | scalar (width 1) | 0.015625 | pulse | 0 or 1 |

## Signal contract

Use exactly the listed real, fixed-size root ports with the specified names, order, compiled types, dimensions, periods and zero offsets.

Each independent run starts at t = 0 and emits one result per port on every tick k at t = k times the listed period, including tick zero, with no extra latency.

Before tick zero the light path is clear and the pocket is 0.

In `fixdt(s,w,f)`, s is 1 for signed two’s complement and 0 for unsigned, w counts all bits and each stored integer is worth 2^(-f) in the listed units. All ranges include their endpoints. Every representable input in the stated domain is legal on every tick. Use exact arithmetic for the specification. No rounding, wrap or clipping is intended except where stated. Internal structure and arithmetic are free provided the required behavior is met.

A sample of at least 2.25 V means interrupted. Advance by one only on a clear-to-interrupted transition. A single clear sample is sufficient to rearm. Pocket 6 advances to 0. Report the position after this tick’s advance on `pocket`. Set `turn` to 1 only on the tick of an advance from 6 to 0 and to 0 otherwise. Match both stored words exactly at every tick.

## Check by hand

This fresh run shows stored integers in port order.

| Tick | light | pocket | turn |
|---|---|---|---|
| 0 | 11 | 0 | 0 |
| 1 | 40 | 2 | 0 |
| 2 | 41 | 2 | 0 |
| 3 | 21 | 2 | 0 |
| 4 | 37 | 4 | 0 |
| 5 | 22 | 4 | 0 |

## Execution

The self-contained model must build or load and simulate from a clean directory using only MATLAB, Simulink and Fixed-Point Designer (R2026b), with standard discrete-time blocks and no GUI, external files, hardware, code generation or network.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
