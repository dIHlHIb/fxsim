# Suppress common vibration in a contact array

Three pickups on a web inspection bar see a common vibration plus local texture. Deliver a signed local contrast for every pickup, smoothed over time. Treat all frames before tick zero as three zero readings.

Use stored words throughout this definition. For lane j at tick n, its local contrast d[j,n] is twice its reading minus the sum of the other two readings at that tick. The required `texture` word is (d[j,n] + 2d[j,n−1] + d[j,n−2])/8 rounded once to the nearest integer, breaking exact halves toward positive infinity, then saturated to [−1024, 1023]. Compute the ideal numerator exactly with no earlier clipping. Lane order must be preserved.

## Interface and operating conditions

Build a discrete-time design from scratch using only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1). The design must build and simulate in a clean batch session on all legal sequences, with no other dependencies, interactive steps, generated code, network access or external data.

Match the real, zero-offset root ports below in the indicated order, including compiled types and dimensions. Use the listed period of 0.00390625 s on every port, with one output frame at every input tick n starting at time 0 and no extra latency. Runs start independently. Each input lane may take any stored integer in its listed inclusive interval on any tick. A type `fixdt(S,W,F)` carries the stored integer times 2^(-F), with W bits and S equal to 1 for signed two's complement or 0 for unsigned. Vector order is the port element order. Bounds are inclusive unless stated otherwise.

| Port | Name | Type | Dimensions | Period (s) | Unit | Legal words |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | `pickup` | `fixdt(1,12,5)` | 1-D vector (3) | 0.00390625 | mV | -2048 to 2047 |
| Out 1 | `texture` | `fixdt(1,11,5)` | 1-D vector (3) | 0.00390625 | mV | type range |

## Acceptance

For `texture` every stored word must match exactly from tick zero onward. Use any internal architecture and precision. Internal rounding and overflow handling are free wherever they preserve the required behavior. The checker applies the same rules to this example and to other legal inputs, including boundary values and changed histories.

### Example from startup

Both sides are stored words.

| n | pickup | texture |
| --- | --- | --- |
| 0 | [0, 0, 0] | [0, 0, 0] |
| 1 | [32, 16, -8] | [7, 1, -8] |
| 2 | [64, 0, -64] | [38, 2, -40] |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
