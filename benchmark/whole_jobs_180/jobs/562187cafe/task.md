# Intermittent rack mass accounting

Track a four-pocket drying rack. At startup all pockets are empty. Each advance shifts the loads by one pocket, admits the current charge into the first pocket and releases the old fourth pocket. Empty pockets weigh zero. Both controls take only the numeric values 0 and 1.

If flush is 1, empty all pockets immediately, discard the incoming charge and release nothing, even if advance is also 1. Otherwise shift only when advance is 1. On a pause keep every pocket and ignore the incoming charge.

Return the total mass remaining on the rack after this tick's action on held. Return the mass released by an advance on dropped and zero on every other tick. For a first charge of 1 g with advance 1 and flush 0 the outputs are 1 g and 0 g.

Use MATLAB, Simulink and Fixed-Point Designer only. Start with an empty directory on R2026b and use ordinary real, discrete-time Simulink functionality. No other products, external data, network, hardware, GUI actions or code generation are available. Choose your own block graph and construction method. The model must work on arbitrary legal streams from a fresh start.

All ports use the same period T with zero offset. Tick k is at kT for k = 0, 1, ... . Read the current inputs at that tick and produce the specified outputs at that same tick, including k = 0. No extra latency is allowed. Samples are held between ticks. Each run starts independently. The checker uses fixed-step discrete simulation at T, starting at time zero, with one sample per tick.

In `fixdt(s,w,f)`, s = 1 means signed two's complement and s = 0 means unsigned. The stored integer W represents W / 2^f. Unless narrowed below, every representable input is legal, independently on every lane and tick. All ranges include their endpoints unless stated otherwise. Vectors are one-dimensional in lane order. Port order, names, real types, dimensions, periods and sample times must match exactly. Use fixed-point signal semantics. Evaluate the requirements exactly, without intermediate overflow or rounding except where specified. Internal precision, state representation and arithmetic are free if they preserve the stated results. No wraparound is intended except where explicitly required. The checker compares all required stored integers at every tick exactly except for explicitly stated quality bounds.

## Root ports

| Direction | Order | Name | Type | Dimension | T in seconds | Unit |
|---|---|---|---|---|---|---|
| Inport | 1 | `charge` | `fixdt(0,10,4)` | scalar | 0.5 | g |
| Inport | 2 | `advance` | `fixdt(0,2,1)` | scalar | 0.5 | flag |
| Inport | 3 | `flush` | `fixdt(0,2,1)` | scalar | 0.5 | flag |
| Outport | 1 | `held` | `fixdt(0,13,4)` | scalar | 0.5 | g |
| Outport | 2 | `dropped` | `fixdt(0,10,4)` | scalar | 0.5 | g |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
