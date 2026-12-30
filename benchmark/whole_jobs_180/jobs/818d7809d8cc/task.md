# Dust plume tally

An optical dust sensor reports particle hits during a slow sampling sweep. Keep the size of the most recent sustained plume available to a sampler. Pauses in the sweep must not split a plume.

### Root Inports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `hit` | `fixdt(0,3,1)` | scalar (width 1) | 0.03125 | flag | 0 or 1 |
| 2 | `capture` | `fixdt(0,3,1)` | scalar (width 1) | 0.03125 | flag | 0 or 1 |
| 3 | `clearNow` | `fixdt(0,3,1)` | scalar (width 1) | 0.03125 | flag | 0 or 1 |

### Root Outports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `sizeHeld` | `fixdt(0,7,1)` | scalar (width 1) | 0.03125 | hits | integer from 0 to 15 |
| 2 | `commit` | `fixdt(0,3,1)` | scalar (width 1) | 0.03125 | pulse | 0 or 1 |

## Signal contract

Use exactly the listed real, fixed-size root ports with the specified names, order, compiled types, dimensions, periods and zero offsets.

Each independent run starts at t = 0 and emits one result per port on every tick k at t = k times the listed period, including tick zero, with no extra latency.

Start with no current plume, no pending blank and a retained size of zero. A clearNow value of 1 takes priority over everything, restores this initial state on that tick, discards the input and suppresses the pulse.

In `fixdt(s,w,f)`, s is 1 for signed two’s complement and 0 for unsigned, w counts all bits and each stored integer is worth 2^(-f) in the listed units. All ranges include their endpoints. Every representable input in the stated domain is legal on every tick. Use exact arithmetic for the specification. No rounding, wrap or clipping is intended except where stated. Internal structure and arithmetic are free provided the required behavior is met.

When capture is zero ignore hit and freeze the state, with no pulse. On the remaining ticks a hit of 1 starts or extends the current plume, counts one hit up to a maximum of 15 and cancels any pending blank. A hit of 0 is a blank. A single blank inside a plume is bridged without counting it. The second consecutive captured blank ends the plume immediately and clears the running count. Ignore blanks outside a plume. A finished plume qualifies if it contains at least three hits. Short plumes leave the retained value unchanged. On `sizeHeld` report the retained count, updated on the same tick that a qualifying plume ends. Set `commit` to 1 each time a qualifying plume ends, even for a repeated size, and to 0 on all other ticks. Match all stored words exactly at every tick.

## Check by hand

This fresh run shows stored integers in port order.

| Tick | hit | capture | clearNow | sizeHeld | commit |
|---|---|---|---|---|---|
| 0 | 2 | 2 | 0 | 0 | 0 |
| 1 | 2 | 2 | 0 | 0 | 0 |
| 2 | 0 | 2 | 0 | 0 | 0 |
| 3 | 2 | 2 | 0 | 0 | 0 |
| 4 | 2 | 2 | 0 | 0 | 0 |
| 5 | 0 | 2 | 0 | 0 | 0 |
| 6 | 0 | 2 | 0 | 8 | 2 |
| 7 | 2 | 2 | 0 | 8 | 0 |

## Execution

The self-contained model must build or load and simulate from a clean directory using only MATLAB, Simulink and Fixed-Point Designer (R2026b), with standard discrete-time blocks and no GUI, external files, hardware, code generation or network.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
