# Stage-light bank rotation

Route three simultaneous levels to a rotating stage-light bank. The lane order of levels is [a, b, c]. The turn request is numeric 0, 1 or 2. The take and blackout controls are numeric 0 or 1.

Before startup the active turn and the previous take are zero. Capture turn only when take changes from 0 to 1, including at the first tick. Apply it immediately and retain it until the next such transition, even through blackout. Report the active turn on active.

Use [a, b, c] for active 0, [b, c, a] for 1 or [c, a, b] for 2. Report that permutation of the current levels on lamps unless blackout is 1, in which case output three zeros. For instance [1, 2, 3] with a first take of 1, turn 1 and blackout 0 gives [2, 3, 1] and active 1.

Use MATLAB, Simulink and Fixed-Point Designer only. Start with an empty directory on R2026b and use ordinary real, discrete-time Simulink functionality. No other products, external data, network, hardware, GUI actions or code generation are available. Choose your own block graph and construction method. The model must work on arbitrary legal streams from a fresh start.

All ports use the same period T with zero offset. Tick k is at kT for k = 0, 1, ... . Read the current inputs at that tick and produce the specified outputs at that same tick, including k = 0. No extra latency is allowed. Samples are held between ticks. Each run starts independently. The checker uses fixed-step discrete simulation at T, starting at time zero, with one sample per tick.

In `fixdt(s,w,f)`, s = 1 means signed two's complement and s = 0 means unsigned. The stored integer W represents W / 2^f. Unless narrowed below, every representable input is legal, independently on every lane and tick. All ranges include their endpoints unless stated otherwise. Vectors are one-dimensional in lane order. Port order, names, real types, dimensions, periods and sample times must match exactly. Use fixed-point signal semantics. Evaluate the requirements exactly, without intermediate overflow or rounding except where specified. Internal precision, state representation and arithmetic are free if they preserve the stated results. No wraparound is intended except where explicitly required. The checker compares all required stored integers at every tick exactly except for explicitly stated quality bounds.

## Root ports

| Direction | Order | Name | Type | Dimension | T in seconds | Unit |
|---|---|---|---|---|---|---|
| Inport | 1 | `levels` | `fixdt(0,9,5)` | vector length 3 | 0.0625 | level units |
| Inport | 2 | `turn` | `fixdt(0,4,1)` | scalar | 0.0625 | positions |
| Inport | 3 | `take` | `fixdt(0,2,1)` | scalar | 0.0625 | flag |
| Inport | 4 | `blackout` | `fixdt(0,2,1)` | scalar | 0.0625 | flag |
| Outport | 1 | `lamps` | `fixdt(0,9,5)` | vector length 3 | 0.0625 | level units |
| Outport | 2 | `active` | `fixdt(0,4,1)` | scalar | 0.0625 | positions |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
