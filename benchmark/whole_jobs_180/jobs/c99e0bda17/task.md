# Dual optical track echo rejection

Two optical tracks on a moving web leak into one another with a one-tick delay. Remove that echo, then reject a slowly varying baseline on each track. The lane order throughout is left, right. All raw and corrected readings at negative ticks are zero.

For each track, correct the current input by subtracting 3/8 of the other track's preceding raw input. Define the detail as that corrected value minus the mean of its four most recent corrected readings including itself. Keep the corrections and mean exact. The limits below do not affect subsequent history.

On each detail lane report the corresponding detail limited to [−18, 18] V and rounded to the nearest 1/32 V, with exact ties toward positive infinity. On each excess lane report numeric 1 if the corresponding unrounded detail is strictly outside [−18, 18] V and 0 otherwise. For a first input of [1, 1] V, return [0.75, 0.75] V and [0, 0].

Use MATLAB, Simulink and Fixed-Point Designer only. Start with an empty directory on R2026b and use ordinary real, discrete-time Simulink functionality. No other products, external data, network, hardware, GUI actions or code generation are available. Choose your own block graph and construction method. The model must work on arbitrary legal streams from a fresh start.

All ports use the same period T with zero offset. Tick k is at kT for k = 0, 1, ... . Read the current inputs at that tick and produce the specified outputs at that same tick, including k = 0. No extra latency is allowed. Samples are held between ticks. Each run starts independently. The checker uses fixed-step discrete simulation at T, starting at time zero, with one sample per tick.

In `fixdt(s,w,f)`, s = 1 means signed two's complement and s = 0 means unsigned. The stored integer W represents W / 2^f. Unless narrowed below, every representable input is legal, independently on every lane and tick. All ranges include their endpoints unless stated otherwise. Vectors are one-dimensional in lane order. Port order, names, real types, dimensions, periods and sample times must match exactly. Use fixed-point signal semantics. Evaluate the requirements exactly, without intermediate overflow or rounding except where specified. Internal precision, state representation and arithmetic are free if they preserve the stated results. No wraparound is intended except where explicitly required. The checker compares all required stored integers at every tick exactly except for explicitly stated quality bounds.

## Root ports

| Direction | Order | Name | Type | Dimension | T in seconds | Unit |
|---|---|---|---|---|---|---|
| Inport | 1 | `probes` | `fixdt(1,12,6)` | vector length 2 | 0.015625 | V |
| Outport | 1 | `detail` | `fixdt(1,12,5)` | vector length 2 | 0.015625 | V |
| Outport | 2 | `excess` | `fixdt(0,2,1)` | vector length 2 | 0.015625 | flag |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
