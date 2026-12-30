# Apply a spool brake calibration

A winding head needs a braking current that opposes the measured shaft speed. Its winding changes range in the middle of the calibration. Preserve the measured dip in current.

Use the magnitude of the signed speed **word** as the table coordinate. Choose the row with the greatest lower bound no greater than that magnitude, including the full negative input rail. Apply the listed current magnitude with sign opposite to the speed. At zero speed return zero. There is no interpolation, history, rounding or wrapping. The table covers the entire input range and all results fit.

| Minimum speed magnitude (word) | Current magnitude (word) |
| --- | --- |
| 0 | 0 |
| 6 | 11 |
| 21 | 29 |
| 40 | 48 |
| 75 | 44 |
| 110 | 69 |
| 176 | 74 |

## Interface and operating conditions

Build a discrete-time design from scratch using only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1). The design must build and simulate in a clean batch session on all legal sequences, with no other dependencies, interactive steps, generated code, network access or external data.

Match the real, zero-offset root ports below in the indicated order, including compiled types and dimensions. Use the listed period of 0.0625 s on every port, with one output frame at every input tick n starting at time 0 and no extra latency. Runs start independently. Each input lane may take any stored integer in its listed inclusive interval on any tick. A type `fixdt(S,W,F)` carries the stored integer times 2^(-F), with W bits and S equal to 1 for signed two's complement or 0 for unsigned. Vector order is the port element order. Bounds are inclusive unless stated otherwise.

| Port | Name | Type | Dimensions | Period (s) | Unit | Legal words |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | `speed` | `fixdt(1,11,4)` | scalar (1) | 0.0625 | turn/s | -1024 to 1023 |
| Out 1 | `brake` | `fixdt(1,9,6)` | scalar (1) | 0.0625 | A | type range |

## Acceptance

For `brake` every stored word must match exactly from tick zero onward. Use any internal architecture and precision. Internal rounding and overflow handling are free wherever they preserve the required behavior. The checker applies the same rules to this example and to other legal inputs, including boundary values and changed histories.

### Example from startup

Both sides are stored words.

| n | speed | brake |
| --- | --- | --- |
| 0 | 0 | 0 |
| 1 | 12 | -11 |
| 2 | 30 | -29 |
| 3 | 48 | -48 |
| 4 | 100 | -44 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
