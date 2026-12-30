# Index a seven-pocket sample wheel

A beam illuminates a sensor as each new vial enters a sampler. Report the wheel pocket assigned after processing the current sample. Pockets are numbered 0 through 6.

A reading of at least 36 lux is bright. Count one arrival only on a change from dark to bright. The sample before tick zero is dark and the wheel initially points at pocket 0. Advance by one pocket on each arrival, wrapping immediately from 6 to 0. Holding the beam bright must leave the pocket unchanged. Output the exact integer pocket number as a physical value. All comparisons and counts are exact, with only the specified cyclic wrap.

## Interface and operating conditions

Build a discrete-time design from scratch using only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1). The design must build and simulate in a clean batch session on all legal sequences, with no other dependencies, interactive steps, generated code, network access or external data.

Match the real, zero-offset root ports below in the indicated order, including compiled types and dimensions. Use the listed period of 0.03125 s on every port, with one output frame at every input tick n starting at time 0 and no extra latency. Runs start independently. Each input lane may take any stored integer in its listed inclusive interval on any tick. A type `fixdt(S,W,F)` carries the stored integer times 2^(-F), with W bits and S equal to 1 for signed two's complement or 0 for unsigned. Vector order is the port element order. Bounds are inclusive unless stated otherwise.

| Port | Name | Type | Dimensions | Period (s) | Unit | Legal words |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | `light` | `fixdt(0,10,3)` | scalar (1) | 0.03125 | lux | 0 to 1023 |
| Out 1 | `pocket` | `fixdt(0,5,1)` | scalar (1) | 0.03125 | pocket number | type range |

## Acceptance

For `pocket` every stored word must match exactly from tick zero onward. Use any internal architecture and precision. Internal rounding and overflow handling are free wherever they preserve the required behavior. The checker applies the same rules to this example and to other legal inputs, including boundary values and changed histories.

### Example from startup

Both sides are stored words.

| n | light | pocket |
| --- | --- | --- |
| 0 | 41 | 0 |
| 1 | 310 | 2 |
| 2 | 40 | 2 |
| 3 | 600 | 4 |
| 4 | 90 | 4 |
| 5 | 15 | 4 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
