# Choose a correction for a registration stage

A camera reports the lateral registration error `offset` of a sheet. Two actuators propose signed displacements `coarse` and `fine`. The interlock permits at most one move per frame. Return the signed displacement to authorize as `move`.

A displacement adds to the current error. Grant a proposal only if it would strictly reduce the absolute error compared with staying still. Among improving proposals choose the one with the smaller absolute residual, giving `coarse` priority on an exact tie. Return zero if neither improves the error. Evaluate hypothetical residuals exactly even outside the input range. No clipping, rounding or modular arithmetic applies to the ranking. The selected displacement already lies on the output grid. Each camera frame is independent with no prior command at startup.

## Interface and operating conditions

Build a discrete-time design from scratch using only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1). The design must build and simulate in a clean batch session on all legal sequences, with no other dependencies, interactive steps, generated code, network access or external data.

Match the real, zero-offset root ports below in the indicated order, including compiled types and dimensions. Use the listed period of 0.125 s on every port, with one output frame at every input tick n starting at time 0 and no extra latency. Runs start independently. Each input lane may take any stored integer in its listed inclusive interval on any tick. A type `fixdt(S,W,F)` carries the stored integer times 2^(-F), with W bits and S equal to 1 for signed two's complement or 0 for unsigned. Vector order is the port element order. Bounds are inclusive unless stated otherwise.

| Port | Name | Type | Dimensions | Period (s) | Unit | Legal words |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | `offset` | `fixdt(1,12,5)` | scalar (1) | 0.125 | mm | -2048 to 2047 |
| In 2 | `coarse` | `fixdt(1,12,5)` | scalar (1) | 0.125 | mm | -2048 to 2047 |
| In 3 | `fine` | `fixdt(1,12,5)` | scalar (1) | 0.125 | mm | -2048 to 2047 |
| Out 1 | `move` | `fixdt(1,12,5)` | scalar (1) | 0.125 | mm | type range |

## Acceptance

For `move` every stored word must match exactly from tick zero onward. Use any internal architecture and precision. Internal rounding and overflow handling are free wherever they preserve the required behavior. The checker applies the same rules to this example and to other legal inputs, including boundary values and changed histories.

### Example from startup

Both sides are stored words.

| n | offset | coarse | fine | move |
| --- | --- | --- | --- | --- |
| 0 | 32 | -24 | -3 | -24 |
| 1 | -16 | 12 | 15 | 15 |
| 2 | 7 | 4 | 18 | 0 |
| 3 | 0 | 30 | -5 | 0 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
