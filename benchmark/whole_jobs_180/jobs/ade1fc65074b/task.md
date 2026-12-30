# Gate a single force reading per cam stroke

A test rig has a noisy cam pickup and a shared data channel. Forward the force reading for a stroke only when channel access is granted at the trigger instant.

Use a self-contained discrete-time design with only MATLAB, Simulink and Fixed-Point Designer (R2026b). It must run headlessly with a fixed step equal to the port period, without files, additional products, code generation, external services, hardware or user interaction.

## Interface

Use exactly the real, fixed-size root ports listed below in the given order. In fixdt(s,w,f), s is 1 for signed two’s complement and 0 for unsigned. A stored integer q represents q × 2^(-f) in the stated units.

| Direction | Port | Name | Simulink type | Dimensions | Period (s) | Units |
|---|---|---|---|---|---|---|
| In | 1 | `Pickup` | `fixdt(1,7,3)` | scalar (1) | 0.0078125 | V |
| In | 2 | `Grant` | `fixdt(0,2,0)` | scalar (1) | 0.0078125 | permission bit |
| In | 3 | `Reading` | `fixdt(1,11,6)` | scalar (1) | 0.0078125 | N |
| Out | 1 | `Strobe` | `fixdt(0,2,0)` | scalar (1) | 0.0078125 | validity bit |
| Out | 2 | `Sample` | `fixdt(1,11,6)` | scalar (1) | 0.0078125 | N |

Pickup spans the full grid from −8 to 7.875 V inclusive and Reading spans −16 to 15.984375 N inclusive. Grant is either 0 or 1. Inputs can vary independently at every tick.

Start a fresh run at time zero and produce one sample at every listed period, including tick 0, with zero offset and no extra pipeline delay.

## Required behavior

Begin disarmed before tick 0. A pickup of −0.75 V or less arms the next stroke regardless of Grant. Between −0.75 and 1.25 V, excluding both endpoints, retain the arming state. A pickup at or above 1.25 V consumes any outstanding arming immediately, even when access is denied. Remaining high cannot produce another event without rearming.

Only a high tick that finds the rig armed and Grant = 1 produces Strobe = 1 and Sample equal to the current signed Reading. On every other tick output zero on both ports. Do not queue readings. These are exact values with no scaling change, rounding or wrap.

Exact real arithmetic defines the target up to each specified quantization. Avoid unintended overflow or rounding. Internal signal formats, state representation, graph and construction method are free.

The checker compares every output stored word exactly at every tick, including initialization, on the example and on separate routine, boundary and changed input histories.

## Example

The rows are consecutive ticks from a fresh start. Entries are stored integers in port order.

| Pickup | Grant | Reading | Strobe | Sample |
|---|---|---|---|---|
| 16 | 1 | 89 | 0 | 0 |
| -9 | 0 | 1 | 0 | 0 |
| 0 | 1 | -9 | 0 | 0 |
| 12 | 1 | 47 | 1 | 47 |
| 14 | 1 | 88 | 0 | 0 |
| -11 | 1 | -4 | 0 | 0 |
| 21 | 1 | -65 | 1 | -65 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
