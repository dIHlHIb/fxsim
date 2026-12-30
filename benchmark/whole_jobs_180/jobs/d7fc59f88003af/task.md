# Correct an inclined cargo platform

A loading platform needs a vertical correction read from a sparse two-axis calibration. Its operator must know when a measurement leaves the calibrated rectangle.

## Interface

Each port must match its row in name, order within its direction, real fixed-point type, dimensions and sample period with zero offset. Keep scalars scalar and any vector one-dimensional in the listed lane order throughout the interface.

| Direction | No. | Name | Type | Dimensions | Period (s) | Unit | Legal inputs or output meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | Cargo | `fixdt(1,11,6)` | scalar | 0.25 | t | [−1, 4] |
| In | 2 | Roll | `fixdt(1,11,6)` | scalar | 0.25 | degree | [−2, 2] |
| Out | 1 | Shim | `fixdt(1,10,5)` | scalar | 0.25 | mm | interpolated shim correction |
| Out | 2 | Outside | `fixdt(0,3,1)` | scalar | 0.25 | logic | axis extension indicator |

In fixdt(S,W,F), S is 1 for signed two’s complement and 0 for unsigned, W is the total number of bits and one stored count means 2^(-F) in the stated units. Use any representable input in the given domain at each tick. Bracketed intervals include both endpoints unless a parenthesis excludes one.

Return exactly one sample on each output at every input tick, beginning at time zero with no extra latency.

## Required behavior

Work independently on each tick. The calibration grid below gives corrections in mm.

| Roll (degrees) / Cargo (t) | 0 | 1 | 3 |
|---|---|---|---|
| −1 | −1.5 | 2 | −2 |
| +1 | 1 | 1.5 | 4 |

Clamp Cargo to [0, 3] and Roll to [−1, 1] separately. Outside must be 1 exactly when at least one coordinate changed and 0 otherwise. An exact grid edge is inside.

Shim is the bilinear interpolant in physical coordinates at the clamped point, continuous across the internal grid line and exact at all knots before rounding. Round only the final value to the nearest 1/32 mm, with an exact half step going toward positive infinity.

Compute the specified real quantities exactly before any stated rounding, clipping or wrap. No other overflow or rounding may change a required result. All output stored integers must match these rules exactly, including tick zero, endpoints and subsequent history.

## Example from a fresh start

| Tick | Cargo | Roll | Shim | Outside |
|---|---|---|---|---|
| 0 | 0 | -1 | -1.5 | 0 |
| 1 | 0.5 | 0 | 0.75 | 0 |
| 2 | 1 | 0.25 | 1.6875 | 0 |

## Implementation

The design must build or load and simulate on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer alone, in normal mode with a fixed-step discrete solver at the port period. Use any internal architecture, design API and intermediate precision that meet the contract. The checker runs the example and additional legal histories including boundaries and changed excitation. The model must respond to arbitrary legal inputs.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
