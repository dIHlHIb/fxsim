# Sleeve dispatch from a beam sensor

An optical gate groups stamped washers into sleeves of five. Count a washer only on entry into light levels of 1.5 V or higher from below 1.5 V. Before tick zero the beam reading is zero and the sleeve is empty. A high plateau counts only once. There is no debounce time.

Report the number in the partial sleeve after each entry, returning to zero on every fifth entry and holding between entries. Raise dispatch to numeric 1 exactly on a sleeve completion tick and use 0 otherwise. A first reading of 1.5 V therefore gives fill 1 and dispatch 0.

Use MATLAB, Simulink and Fixed-Point Designer only. Start with an empty directory on R2026b and use ordinary real, discrete-time Simulink functionality. No other products, external data, network, hardware, GUI actions or code generation are available. Choose your own block graph and construction method. The model must work on arbitrary legal streams from a fresh start.

All ports use the same period T with zero offset. Tick k is at kT for k = 0, 1, ... . Read the current inputs at that tick and produce the specified outputs at that same tick, including k = 0. No extra latency is allowed. Samples are held between ticks. Each run starts independently. The checker uses fixed-step discrete simulation at T, starting at time zero, with one sample per tick.

In `fixdt(s,w,f)`, s = 1 means signed two's complement and s = 0 means unsigned. The stored integer W represents W / 2^f. Unless narrowed below, every representable input is legal, independently on every lane and tick. All ranges include their endpoints unless stated otherwise. Vectors are one-dimensional in lane order. Port order, names, real types, dimensions, periods and sample times must match exactly. Use fixed-point signal semantics. Evaluate the requirements exactly, without intermediate overflow or rounding except where specified. Internal precision, state representation and arithmetic are free if they preserve the stated results. No wraparound is intended except where explicitly required. The checker compares all required stored integers at every tick exactly except for explicitly stated quality bounds.

## Root ports

| Direction | Order | Name | Type | Dimension | T in seconds | Unit |
|---|---|---|---|---|---|---|
| Inport | 1 | `light` | `fixdt(0,4,2)` | scalar | 0.0625 | V |
| Outport | 1 | `fill` | `fixdt(0,5,1)` | scalar | 0.0625 | washers |
| Outport | 2 | `dispatch` | `fixdt(0,2,1)` | scalar | 0.0625 | flag |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
