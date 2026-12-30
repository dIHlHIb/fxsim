# Split-range pressure station

A test manifold can vent or fill from a signed valve command. It needs an automatic pressure loop that can return from manual positioning with its bias already tracking the lever.

### Root Inports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `demand` | `fixdt(1,14,5)` | scalar (width 1) | 0.03125 | kPa | 0 to 20 |
| 2 | `sensor` | `fixdt(1,14,5)` | scalar (width 1) | 0.03125 | kPa | 0 to 20 |
| 3 | `hand` | `fixdt(0,3,1)` | scalar (width 1) | 0.03125 | flag | 0 or 1 |
| 4 | `lever` | `fixdt(1,14,5)` | scalar (width 1) | 0.03125 | V | −10 to 10 |

### Root Outports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `drive` | `fixdt(1,14,5)` | scalar (width 1) | 0.03125 | V | −10 to 10 |
| 2 | `bias` | `fixdt(1,14,5)` | scalar (width 1) | 0.03125 | V | −6 to 6 |

## Signal contract

Use exactly the listed real, fixed-size root ports with the specified names, order, compiled types, dimensions, periods and zero offsets.

Each independent run starts at t = 0 and emits one result per port on every tick k at t = k times the listed period, including tick zero, with no extra latency.

The bias just before tick zero is 0 V. Only bias carries over. Define error as demand minus sensor and P as 2 V per kPa times that error.

In `fixdt(s,w,f)`, s is 1 for signed two’s complement and 0 for unsigned, w counts all bits and each stored integer is worth 2^(-f) in the listed units. All ranges include their endpoints. Every representable input in the stated domain is legal on every tick. Use exact arithmetic for the specification. No rounding, wrap or clipping is intended except where stated. Internal structure and arithmetic are free provided the required behavior is met.

When hand is 1, send the lever voltage and set the new bias to lever minus P clipped to [−6, 6] V. In automatic mode (hand is 0), ignore lever. Compute an increment of 0.25 V per kPa times the error, truncating toward zero to the 1/32 V grid. Add it to the old bias and clip to [−6, 6] V to form a candidate. Reject the candidate and retain the old bias if P plus candidate exceeds 10 V with a positive increment or is below −10 V with a negative increment. Otherwise accept it, including equality at the rails. The automatic command is P plus the resulting bias, clipped to [−10, 10] V. Report the command for the current mode on `drive`. Report the new bias on `bias` on the same tick, in either mode. Match all stored words exactly at every tick.

## Check by hand

This fresh run shows stored integers in port order.

| Tick | demand | sensor | hand | lever | drive | bias |
|---|---|---|---|---|---|---|
| 0 | 48 | 16 | 0 | 0 | 72 | 8 |
| 1 | 70 | 13 | 0 | 25 | 136 | 22 |
| 2 | 56 | 70 | 0 | 5 | -9 | 19 |
| 3 | 64 | 58 | 0 | 0 | 32 | 20 |

## Execution

The self-contained model must build or load and simulate from a clean directory using only MATLAB, Simulink and Fixed-Point Designer (R2026b), with standard discrete-time blocks and no GUI, external files, hardware, code generation or network.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
