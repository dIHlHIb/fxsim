# Thickness trend and local spread

A paper mill logs thickness departures in [−14, 14] mm. Each tick, consider the current departure and the two immediately preceding raw departures. Missing pre-start readings are zero.

Suppress isolated defects by targeting the median of the three readings on level. On spread target the largest minus the smallest in the same window. Compute both targets from the original readings. For a first reading of 1 mm the two targets are 0 and 1 mm.

For each selected field width W with I integer bits including any sign, use W − I fractional bits. Report the decoded value in the exact root type, with the same signedness as the field. It must fit the announced field and lie on its binary grid. Round to the nearest grid value, allowing either neighbor at an exact midpoint. No clipping or wrapping is allowed. The absolute errors against the exact targets must respect the limits below on every tick.

Choose M in [8, 13] for the signed level and S in [7, 13] for the unsigned spread. Each uses five integer bits. The maximum errors are 1/64 mm for level and 1/16 mm for spread. Output M on levelBits and S on spreadBits. Declare the chosen integer widths in bits as ordinary numeric values, unchanged across all ticks and runs. Two independent data loggers store the center and one stores the span, so 2M + S must be at most 30 bits per tick.

Only the specified payload or memory slots are charged, once per indicated copy even when equal or computed by shared logic. Count the sign bit within each signed width. The fixed root transports, width declarations, padding, intermediate signals, coefficients outside those slots, state, arithmetic, explicit and implicit casts and implementation sharing have zero additional cost. There is no credit for compression or reuse. All feasible assignments are equally acceptable. The checker uses the width outputs and the numerical outputs as evidence. No separate report is required.

Use MATLAB, Simulink and Fixed-Point Designer only. Start with an empty directory on R2026b and use ordinary real, discrete-time Simulink functionality. No other products, external data, network, hardware, GUI actions or code generation are available. Choose your own block graph and construction method. The model must work on arbitrary legal streams from a fresh start.

All ports use the same period T with zero offset. Tick k is at kT for k = 0, 1, ... . Read the current inputs at that tick and produce the specified outputs at that same tick, including k = 0. No extra latency is allowed. Samples are held between ticks. Each run starts independently. The checker uses fixed-step discrete simulation at T, starting at time zero, with one sample per tick.

In `fixdt(s,w,f)`, s = 1 means signed two's complement and s = 0 means unsigned. The stored integer W represents W / 2^f. Unless narrowed below, every representable input is legal, independently on every lane and tick. All ranges include their endpoints unless stated otherwise. Vectors are one-dimensional in lane order. Port order, names, real types, dimensions, periods and sample times must match exactly. Use fixed-point signal semantics. Evaluate the requirements exactly, without intermediate overflow or rounding except where specified. Internal precision, state representation and arithmetic are free if they preserve the stated results. No wraparound is intended except where explicitly required. The checker compares all required stored integers at every tick exactly except for explicitly stated quality bounds.

## Root ports

| Direction | Order | Name | Type | Dimension | T in seconds | Unit |
|---|---|---|---|---|---|---|
| Inport | 1 | `errorMm` | `fixdt(1,13,8)` | scalar | 0.25 | mm |
| Outport | 1 | `level` | `fixdt(1,13,8)` | scalar | 0.25 | mm |
| Outport | 2 | `spread` | `fixdt(0,13,8)` | scalar | 0.25 | mm |
| Outport | 3 | `levelBits` | `fixdt(0,6,1)` | scalar | 0.25 | bits |
| Outport | 4 | `spreadBits` | `fixdt(0,6,1)` | scalar | 0.25 | bits |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
