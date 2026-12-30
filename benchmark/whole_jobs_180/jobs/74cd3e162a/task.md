# Concentration controller with integral hold

Regulate a dye bath by commanding a signed pump correction from target and measured concentration. Both concentrations are in g/L. Use their numerical values in the formulas below. The gains include the conversion to drive units per sample. Mode is numeric 0 for automatic control, 1 for integral hold or 2 for reset. The integral starts at zero.

Use error e = target − reading and proportional contribution P = e/2. Round P and the integral increment e/8 separately down toward minus infinity to multiples of 1/32 drive unit.

* In automatic mode form a trial integral by adding the rounded increment to the previously retained integral and clipping to [−6, 6]. Reject the trial if e is positive and P plus the trial exceeds 8, or e is negative and P plus the trial is below −8. Exact rail equality is allowed. On rejection retain the previous integral, otherwise adopt the trial.
* In hold mode retain the integral and recompute the proportional response normally.
* Reset makes the retained integral and all outputs zero on that tick.

Except on reset, output P plus the newly retained integral clipped to [−8, 8] on drive. Report the newly retained integral on trim. Report 1 on veto only for a rejected automatic trial and 0 otherwise. A fresh automatic tick with target 10 and reading 6 gives drive 2.5, trim 0.5 and veto 0.

Use MATLAB, Simulink and Fixed-Point Designer only. Start with an empty directory on R2026b and use ordinary real, discrete-time Simulink functionality. No other products, external data, network, hardware, GUI actions or code generation are available. Choose your own block graph and construction method. The model must work on arbitrary legal streams from a fresh start.

All ports use the same period T with zero offset. Tick k is at kT for k = 0, 1, ... . Read the current inputs at that tick and produce the specified outputs at that same tick, including k = 0. No extra latency is allowed. Samples are held between ticks. Each run starts independently. The checker uses fixed-step discrete simulation at T, starting at time zero, with one sample per tick.

In `fixdt(s,w,f)`, s = 1 means signed two's complement and s = 0 means unsigned. The stored integer W represents W / 2^f. Unless narrowed below, every representable input is legal, independently on every lane and tick. All ranges include their endpoints unless stated otherwise. Vectors are one-dimensional in lane order. Port order, names, real types, dimensions, periods and sample times must match exactly. Use fixed-point signal semantics. Evaluate the requirements exactly, without intermediate overflow or rounding except where specified. Internal precision, state representation and arithmetic are free if they preserve the stated results. No wraparound is intended except where explicitly required. The checker compares all required stored integers at every tick exactly except for explicitly stated quality bounds.

## Root ports

| Direction | Order | Name | Type | Dimension | T in seconds | Unit |
|---|---|---|---|---|---|---|
| Inport | 1 | `target` | `fixdt(0,11,5)` | scalar | 0.5 | g/L |
| Inport | 2 | `reading` | `fixdt(0,11,5)` | scalar | 0.5 | g/L |
| Inport | 3 | `mode` | `fixdt(0,4,1)` | scalar | 0.5 | control index |
| Outport | 1 | `drive` | `fixdt(1,11,5)` | scalar | 0.5 | drive units |
| Outport | 2 | `trim` | `fixdt(1,11,5)` | scalar | 0.5 | drive units |
| Outport | 3 | `veto` | `fixdt(0,2,1)` | scalar | 0.5 | flag |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
