# Embosser cartridge calibration

A label embosser switches cartridges as stack mass increases. Use the measured mass to supply a pulse duration and a cartridge number. The calibration is intentionally nonmonotone. A row takes effect at its lower limit, inclusive, and continues up to the next limit, exclusive. The last row extends through the maximum input.

| Lower limit in g | Pulse in ms | Cartridge |
|---|---|---|
| 0 | 0 | 0 |
| 2 | 1.25 | 1 |
| 4.75 | 2.75 | 1 |
| 7.75 | 2.4375 | 2 |
| 11.75 | 3.9375 | 2 |
| 17.5 | 4.4375 | 3 |
| 24.5 | 3.25 | 4 |

Return pulse and cartridge from the same applicable row without interpolation or memory. For example, 9.25 g gives 2.4375 ms and cartridge 2.

Use MATLAB, Simulink and Fixed-Point Designer only. Start with an empty directory on R2026b and use ordinary real, discrete-time Simulink functionality. No other products, external data, network, hardware, GUI actions or code generation are available. Choose your own block graph and construction method. The model must work on arbitrary legal streams from a fresh start.

All ports use the same period T with zero offset. Tick k is at kT for k = 0, 1, ... . Read the current inputs at that tick and produce the specified outputs at that same tick, including k = 0. No extra latency is allowed. Samples are held between ticks. Each run starts independently. The checker uses fixed-step discrete simulation at T, starting at time zero, with one sample per tick.

In `fixdt(s,w,f)`, s = 1 means signed two's complement and s = 0 means unsigned. The stored integer W represents W / 2^f. Unless narrowed below, every representable input is legal, independently on every lane and tick. All ranges include their endpoints unless stated otherwise. Vectors are one-dimensional in lane order. Port order, names, real types, dimensions, periods and sample times must match exactly. Use fixed-point signal semantics. Evaluate the requirements exactly, without intermediate overflow or rounding except where specified. Internal precision, state representation and arithmetic are free if they preserve the stated results. No wraparound is intended except where explicitly required. The checker compares all required stored integers at every tick exactly except for explicitly stated quality bounds.

## Root ports

| Direction | Order | Name | Type | Dimension | T in seconds | Unit |
|---|---|---|---|---|---|---|
| Inport | 1 | `loadCell` | `fixdt(0,7,2)` | scalar | 0.25 | g |
| Outport | 1 | `pulse` | `fixdt(0,8,4)` | scalar | 0.25 | ms |
| Outport | 2 | `cartridge` | `fixdt(0,5,1)` | scalar | 0.25 | index |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
