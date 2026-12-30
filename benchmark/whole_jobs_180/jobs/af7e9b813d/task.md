# Focus carriage tracking

A focus carriage follows a signed offset request. Treat the previous commanded position as the measured position. Start at 0 mm before the first tick.

Move one quarter of the remaining gap (aim minus previous command), rounding this signed movement down toward minus infinity to a multiple of 1/16 mm. Limit upward movement to 0.75 mm per tick. Downward movement has no slew limit. Add the resulting movement to the previous command and clamp to [−9, 9] mm. Report this new command on position and use it for the next tick. Report aim minus the new position on residual, even when a limit was active. From rest, aim 3 mm gives position 0.75 mm and residual 2.25 mm.

Use MATLAB, Simulink and Fixed-Point Designer only. Start with an empty directory on R2026b and use ordinary real, discrete-time Simulink functionality. No other products, external data, network, hardware, GUI actions or code generation are available. Choose your own block graph and construction method. The model must work on arbitrary legal streams from a fresh start.

All ports use the same period T with zero offset. Tick k is at kT for k = 0, 1, ... . Read the current inputs at that tick and produce the specified outputs at that same tick, including k = 0. No extra latency is allowed. Samples are held between ticks. Each run starts independently. The checker uses fixed-step discrete simulation at T, starting at time zero, with one sample per tick.

In `fixdt(s,w,f)`, s = 1 means signed two's complement and s = 0 means unsigned. The stored integer W represents W / 2^f. Unless narrowed below, every representable input is legal, independently on every lane and tick. All ranges include their endpoints unless stated otherwise. Vectors are one-dimensional in lane order. Port order, names, real types, dimensions, periods and sample times must match exactly. Use fixed-point signal semantics. Evaluate the requirements exactly, without intermediate overflow or rounding except where specified. Internal precision, state representation and arithmetic are free if they preserve the stated results. No wraparound is intended except where explicitly required. The checker compares all required stored integers at every tick exactly except for explicitly stated quality bounds.

## Root ports

| Direction | Order | Name | Type | Dimension | T in seconds | Unit |
|---|---|---|---|---|---|---|
| Inport | 1 | `aim` | `fixdt(1,10,4)` | scalar | 0.125 | mm |
| Outport | 1 | `position` | `fixdt(1,10,4)` | scalar | 0.125 | mm |
| Outport | 2 | `residual` | `fixdt(1,12,4)` | scalar | 0.125 | mm |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
