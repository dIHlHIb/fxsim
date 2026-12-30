# Regulate a focus carriage with mechanical stops

A lens carriage uses position feedback and a feedforward displacement `assist`. Report both the requested motion and the updated position, including what happens against the stops.

Work in displacement words of 1/16 mm. Before tick zero the carriage position p is 32 words. With current input words a for `aim` and b for `assist`, form (3(a − p) + b)/8 exactly and round down toward negative infinity to a whole word. Limit this request to the interval [−13, 9] words per tick. Output the limited `request` even when the carriage will hit a stop. Add that request to p and clamp the sum to [−208, 208] words to obtain `position`. Use this clamped position as p on the next tick. There is no other rounding or overflow.

## Interface and operating conditions

Build a discrete-time design from scratch using only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1). The design must build and simulate in a clean batch session on all legal sequences, with no other dependencies, interactive steps, generated code, network access or external data.

Match the real, zero-offset root ports below in the indicated order, including compiled types and dimensions. Use the listed period of 0.015625 s on every port, with one output frame at every input tick n starting at time 0 and no extra latency. Runs start independently. Each input lane may take any stored integer in its listed inclusive interval on any tick. A type `fixdt(S,W,F)` carries the stored integer times 2^(-F), with W bits and S equal to 1 for signed two's complement or 0 for unsigned. Vector order is the port element order. Bounds are inclusive unless stated otherwise.

| Port | Name | Type | Dimensions | Period (s) | Unit | Legal words |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | `aim` | `fixdt(1,10,4)` | scalar (1) | 0.015625 | mm | -512 to 511 |
| In 2 | `assist` | `fixdt(1,9,4)` | scalar (1) | 0.015625 | mm | -256 to 255 |
| Out 1 | `position` | `fixdt(1,10,4)` | scalar (1) | 0.015625 | mm | type range |
| Out 2 | `request` | `fixdt(1,7,4)` | scalar (1) | 0.015625 | mm per tick | type range |

## Acceptance

For `position` every stored word must match exactly from tick zero onward. For `request` every stored word must match exactly from tick zero onward. Use any internal architecture and precision. Internal rounding and overflow handling are free wherever they preserve the required behavior. The checker applies the same rules to this example and to other legal inputs, including boundary values and changed histories.

### Example from startup

Both sides are stored words.

| n | aim | assist | position | request |
| --- | --- | --- | --- | --- |
| 0 | 16 | 0 | 26 | -6 |
| 1 | 53 | 0 | 35 | 9 |
| 2 | 50 | 0 | 40 | 5 |
| 3 | 41 | 0 | 40 | 0 |
| 4 | 31 | 0 | 36 | -4 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
