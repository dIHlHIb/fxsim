# Bridge strain cleanup

Three bridge gauges occasionally pick up single-sample cable spikes. Supply a stable strain estimate for each gauge and preserve the rejected excursions for inspection.

### Root Inports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `probe` | `fixdt(1,13,5)` | 1-D vector of length 3 | 0.0078125 | microstrain | −120 to 120 |

### Root Outports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `smooth` | `fixdt(1,13,5)` | 1-D vector of length 3 | 0.0078125 | microstrain | −120 to 120 |
| 2 | `spike` | `fixdt(1,15,5)` | 1-D vector of length 3 | 0.0078125 | microstrain | −240 to 240 |

## Signal contract

Use exactly the listed real, fixed-size root ports with the specified names, order, compiled types, dimensions, periods and zero offsets.

Each independent run starts at t = 0 and emits one result per port on every tick k at t = k times the listed period, including tick zero, with no extra latency.

The two raw readings preceding tick zero and the previous smooth estimate are all zero on each lane. Lanes are entry, centre and exit, in that order.

In `fixdt(s,w,f)`, s is 1 for signed two’s complement and 0 for unsigned, w counts all bits and each stored integer is worth 2^(-f) in the listed units. All ranges include their endpoints. Every representable input in the stated domain is legal on every tick. Use exact arithmetic for the specification. No rounding, wrap or clipping is intended except where stated. Internal structure and arithmetic are free provided the required behavior is met.

For each lane separately define the robust reading as the middle value after sorting this tick’s probe and the previous two raw probes, including duplicates. The new estimate is one quarter of this robust reading plus three quarters of the previous reported estimate. Round the combined result once to the nearest output step with halfway cases going to the even stored integer. Keep that rounded value for feedback. Emit the new estimate on `smooth`. On `spike` emit the current raw probe minus the robust reading, before smoothing. Match all stored words exactly at every tick.

## Check by hand

This fresh run shows stored integers in port order.

| Tick | probe | smooth | spike |
|---|---|---|---|
| 0 | [8, 24, 32] | [0, 0, 0] | [8, 24, 32] |
| 1 | [16, 48, 32] | [2, 6, 8] | [8, 24, 0] |
| 2 | [110, 8, 40] | [6, 10, 14] | [94, -16, 8] |
| 3 | [10, 56, 0] | [8, 20, 18] | [-6, 8, -32] |

## Execution

The self-contained model must build or load and simulate from a clean directory using only MATLAB, Simulink and Fixed-Point Designer (R2026b), with standard discrete-time blocks and no GUI, external files, hardware, code generation or network.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
