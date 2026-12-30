# Reject platform motion on a vibration array

Three pickups share a moving support. Suppress the common velocity and smooth the remaining local motion for each channel without losing their alignment.

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. The design must run unattended in normal simulation from a clean session with no external files, other add-ons, hardware, code generation, network or GUI.

## Interface

Match every port below, including its root name, direction, number, real fixed-point type, dimensions and period. There are no other root ports.

| Port | Name | Type | Dimensions | Period (s) | Unit | Word bounds |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | pickup | fixdt(1,11,5) | 1-D vector (3) | 0.015625 | mm/s | [-1024, 1023] |
| Out 1 | local | fixdt(1,10,5) | 1-D vector (3) | 0.015625 | mm/s | [-512, 511] |

In fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned and a stored word w denotes w times 2^(-F) in the indicated unit. The last column gives inclusive stored-word bounds per component. All combinations of legal inputs and arbitrary sequence lengths are admissible.

The checker sets a discrete fixed step of 0.015625 s, starts at zero and ends on the last input tick. All ports have zero offset. Supply one result at every tick, including tick zero, with no extra latency. Each run starts afresh.

## Required behavior

For simultaneous readings (a,b,c) in mm/s the support velocity is (a + 2b + c)/4. Define each local residual as its reading minus that support velocity. All residuals before tick zero are zero. For each lane independently take the weighted mean of its current, one-tick-old and two-tick-old residuals with weights 1/4, 1/2 and 1/4. Round only this final mean to the nearest 1/32 mm/s with exact halves toward positive infinity and saturate to the port range. Return all three in pickup order.

Choose the internal graph, numeric formats and construction method freely. Evaluate the requirements as exact arithmetic. No wraparound, clipping or rounding changes the required results except where specified.

Use the specified results for every legal stream. The checker exercises the example and undisclosed ordinary, boundary and changed sequences. It checks every stored output word exactly from the first tick through the last, including component order.

## Example from startup

Stored words in port order, with brackets for vector components.

| Tick | Inputs | Outputs |
| --- | --- | --- |
| 0 | [64 -16 0] | [14 -6 -2] |
| 1 | [0 0 0] | [28 -12 -4] |
| 2 | [48 96 -32] | [13 5 -23] |
| 3 | [0 0 0] | [-2 22 -42] |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
