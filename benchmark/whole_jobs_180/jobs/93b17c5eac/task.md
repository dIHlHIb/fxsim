# Drum displacement chart selector

A drum test rig has two signed displacement pickups. Feed its strip chart from one credible pickup and identify the source. The front pickup is preferred to reduce handovers, but there is no remembered selection.

A reading is credible if its absolute value is at most 46.5 mm. If neither reading is credible, output zero on both ports. If just one is credible, select it. If both are credible, select the rear exactly when its absolute value is at least 0.375 mm larger than the front's absolute value. Otherwise use the front.

Report the selected signed reading on trace without delay or change of magnitude. Report source as 1 for front, 2 for rear or 0 for neither. These are numeric values before encoding. For example, a fresh pair of 2 and −3 mm gives −3 mm and source 2.

Use MATLAB, Simulink and Fixed-Point Designer only. Start with an empty directory on R2026b and use ordinary real, discrete-time Simulink functionality. No other products, external data, network, hardware, GUI actions or code generation are available. Choose your own block graph and construction method. The model must work on arbitrary legal streams from a fresh start.

All ports use the same period T with zero offset. Tick k is at kT for k = 0, 1, ... . Read the current inputs at that tick and produce the specified outputs at that same tick, including k = 0. No extra latency is allowed. Samples are held between ticks. Each run starts independently. The checker uses fixed-step discrete simulation at T, starting at time zero, with one sample per tick.

In `fixdt(s,w,f)`, s = 1 means signed two's complement and s = 0 means unsigned. The stored integer W represents W / 2^f. Unless narrowed below, every representable input is legal, independently on every lane and tick. All ranges include their endpoints unless stated otherwise. Vectors are one-dimensional in lane order. Port order, names, real types, dimensions, periods and sample times must match exactly. Use fixed-point signal semantics. Evaluate the requirements exactly, without intermediate overflow or rounding except where specified. Internal precision, state representation and arithmetic are free if they preserve the stated results. No wraparound is intended except where explicitly required. The checker compares all required stored integers at every tick exactly except for explicitly stated quality bounds.

## Root ports

| Direction | Order | Name | Type | Dimension | T in seconds | Unit |
|---|---|---|---|---|---|---|
| Inport | 1 | `front` | `fixdt(1,13,6)` | scalar | 0.125 | mm |
| Inport | 2 | `rear` | `fixdt(1,13,6)` | scalar | 0.125 | mm |
| Outport | 1 | `trace` | `fixdt(1,13,6)` | scalar | 0.125 | mm |
| Outport | 2 | `source` | `fixdt(0,3,1)` | scalar | 0.125 | source number |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
