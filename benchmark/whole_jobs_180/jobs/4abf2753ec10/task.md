# Interpolate the kiln exhaust correction map

For each flow and backpressure pair, return the exhaust vane correction in degrees. The calibrated surface is continuous and planar within each triangle. Columns are flow x and rows are backpressure y, both increasing from 0 to 2.

| y versus x | 0 | 1 | 2 |
|---|---|---|---|
| 0 | −1.5 | 0.25 | 2.75 |
| 1 | −0.75 | 1.5 | 2 |
| 2 | 0.5 | 0.75 | 3.75 |

Within **each** unit square split along the diagonal from its corner with both coordinates smallest to its corner with both largest. Interpolate linearly on the triangle containing the input, using its three corner corrections. Either adjacent triangle gives the same value on a shared edge. Include the top and right borders. Round the interpolated result once toward negative infinity to a multiple of 1/16 degree. All results fit.

For example, [flow, backpressure] pairs [[0,0], [0.5,0.5], [1,1], [2,2]] give [−1.5, 0, 1.5, 3.75] degrees. No history is used.

All output stored integers must match the specified response exactly at every tick and in every lane.

## Interface and timing

The checker verifies the exact real binary-point fixed-point types, dimensions, names, port numbers and sample periods below at compile time and checks logged samples.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Domain or meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | flow | `fixdt(0,7,4)` | scalar | 1 | L/s | 0 to 2 |
| In | 2 | backpressure | `fixdt(0,7,4)` | scalar | 1 | kPa | 0 to 2 |
| Out | 1 | correction | `fixdt(1,10,4)` | scalar | 1 | degrees | vane angle adjustment |

For `fixdt(s,W,F)`, s = 1 means signed two’s complement and s = 0 means unsigned. The physical value is the stored integer times 2^(−F). All stated ranges include both ends. Inputs can vary independently on any tick within their domains. Vector order follows the listed lane order. Each simulation starts afresh at time zero. Return one sample per output at each tick including tick 0, at the listed period with zero offset and no extra latency. All calculations in the requirement are exact until the specified quantization. Internal representation, rounding and overflow handling are free provided the required external behavior holds.

The model must load, compile and run from a fresh directory on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer, using only standard discrete-time functionality in those products. The checker sets a fixed-step discrete solver at the listed period, supplies external samples and logs the outputs as a Dataset. It checks the example, ordinary signals, domain boundaries and changed sequences from fresh initial conditions. The design must work for any legal sequence. Choose the internal graph and construction method freely. No other dependencies, external data, callbacks requiring extra files, interactive setup, network, hardware or code generation are available.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
