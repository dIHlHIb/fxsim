# Shuttle correction with compact calibration memory

A loom uses a speed table to correct shuttle offset in mm. Speed is in [0, 4] m/s and cloth is the numeric selector 0 or 1. The calibration below lists signed ordinate integers in units of 1/256 mm. They are measured values before storage. There is no state.

| Cloth | 0 m/s | 1 m/s | 2 m/s | 3 m/s | 4 m/s |
|---|---|---|---|---|---|
| 0 | 587 | −324 | 179 | 1079 | 66 |
| 1 | 73 | 1457 | 490 | −627 | −1405 |

Choose widths A for cloth 0 and B for cloth 1, each from 6 through 12. Each profile stores signed binary point ordinates with four integer bits including sign and W − 4 fractional bits for width W. Quantize each measured ordinate independently to the nearest representable value, breaking ties toward positive infinity. No overflow or clipping is allowed. Store five ordinates for each profile, so 5A + 5B must be at most 90 bits. Output A on plainBits and B on twillBits. Declare the chosen integer widths in bits as ordinary numeric values, unchanged across all ticks and runs.

Report offset as the exact linear interpolation of the two neighboring stored ordinates at the given speed for the selected cloth, reproducing stored knots exactly including the endpoints. Do not interpolate between cloth types. The absolute difference from the same interpolation on the unquantized data must be at most 4/256 mm for cloth 0 and 8/256 mm for cloth 1. At speed zero with cloth 0 the ideal before quantization is 587/256 mm.

Only the specified payload or memory slots are charged, once per indicated copy even when equal or computed by shared logic. Count the sign bit within each signed width. The fixed root transports, width declarations, padding, intermediate signals, coefficients outside those slots, state, arithmetic, explicit and implicit casts and implementation sharing have zero additional cost. There is no credit for compression or reuse. All feasible assignments are equally acceptable. The checker uses the width outputs and the numerical outputs as evidence. No separate report is required.

Use MATLAB, Simulink and Fixed-Point Designer only. Start with an empty directory on R2026b and use ordinary real, discrete-time Simulink functionality. No other products, external data, network, hardware, GUI actions or code generation are available. Choose your own block graph and construction method. The model must work on arbitrary legal streams from a fresh start.

All ports use the same period T with zero offset. Tick k is at kT for k = 0, 1, ... . Read the current inputs at that tick and produce the specified outputs at that same tick, including k = 0. No extra latency is allowed. Samples are held between ticks. Each run starts independently. The checker uses fixed-step discrete simulation at T, starting at time zero, with one sample per tick.

In `fixdt(s,w,f)`, s = 1 means signed two's complement and s = 0 means unsigned. The stored integer W represents W / 2^f. Unless narrowed below, every representable input is legal, independently on every lane and tick. All ranges include their endpoints unless stated otherwise. Vectors are one-dimensional in lane order. Port order, names, real types, dimensions, periods and sample times must match exactly. Use fixed-point signal semantics. Evaluate the requirements exactly, without intermediate overflow or rounding except where specified. Internal precision, state representation and arithmetic are free if they preserve the stated results. No wraparound is intended except where explicitly required. The checker compares all required stored integers at every tick exactly except for explicitly stated quality bounds.

## Root ports

| Direction | Order | Name | Type | Dimension | T in seconds | Unit |
|---|---|---|---|---|---|---|
| Inport | 1 | `speed` | `fixdt(0,9,6)` | scalar | 0.03125 | m/s |
| Inport | 2 | `cloth` | `fixdt(0,2,1)` | scalar | 0.03125 | profile index |
| Outport | 1 | `offset` | `fixdt(1,20,14)` | scalar | 0.03125 | mm |
| Outport | 2 | `plainBits` | `fixdt(0,6,1)` | scalar | 0.03125 | bits |
| Outport | 3 | `twillBits` | `fixdt(0,6,1)` | scalar | 0.03125 | bits |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
