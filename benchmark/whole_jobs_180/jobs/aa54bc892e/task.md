# Turntable trim regulator

A slow turntable accepts a signed trim voltage at every tachometer tick. Use speed error feedback to restore tracking, respecting different upward and downward limits on voltage changes.

## Interface and clock

Use MATLAB R2026b Update 1, Simulink and Fixed-Point Designer only. Work from scratch with an ordinary discrete model. No auxiliary files, specialist libraries, GUI interaction, hardware, network access or code generation. The model must build or load, compile and simulate for any finite legal input sequence on the stated installation.

Use the exact real root ports below in each direction, with zero time offset and the same format at every tick and on every run. A dimension of 1 means a scalar. Larger dimensions denote a one-dimensional vector in the listed component order. T = 0.03125 s. At tick k starting at zero, emit one sample on every output at time kT, including all effects specified for that tick. The checker runs from zero through the last input time with a fixed discrete step T, saving every step in Dataset format. Each run starts from the initial conditions below. There is no additional latency.

In `fixdt(S,W,F)`, S = 1 means signed two’s complement and S = 0 means unsigned. W includes any sign bit. A stored word q has value q / 2^F with zero bias. Input limits in the table are inclusive stored words for each component. Inputs can vary independently on each tick within those limits.

| Direction | Port | Exact name | Type | Dimension | Period (s) | Units | Legal input words or absolute tolerance |
|---|---:|---|---|---:|---:|---|---|
| Inport | 1 | `Demand` | `fixdt(0,10,5)` | 1 | 0.03125 | rev/s | [0, 640] |
| Inport | 2 | `Tacho` | `fixdt(0,10,5)` | 1 | 0.03125 | rev/s | [0, 640] |
| Outport | 1 | `Drive` | `fixdt(1,10,5)` | 1 | 0.03125 | V | exact |

## Required behavior

Use decoded values. Start with previous speed error and previous applied voltage both zero. On each tick take speed error e = Demand − Tacho. The unconstrained voltage increment in volts is 3/8 times e minus 1/4 times the previous speed error, using errors in rev/s. Keep the full error for the next tick even at a limit.

Limit this increment to [−1, 0.625] V. Add it to the previous applied voltage. Clamp the result to [−4, 4] V and round that total to the nearest 1/32 V, choosing the even stored word at exact midpoints. Drive is this new applied voltage. Use this rounded and limited voltage as the previous applied voltage on the next tick.

Every output without a tolerance must match the specified stored word exactly at each tick. Use exact arithmetic for the specification wherever no rounding is given. No wraparound is implied. Internal precision, block layout, state representation and construction method are your choice subject to the interface and behavior above.

## Example from startup

Inputs are stored words in port order. Outputs in port order are stored words.

| k | Inputs | Outputs |
|---:|---|---|
| 0 | 160 / 32 | 20 |
| 1 | 160 / 97 | 12 |
| 2 | 160 / 121 | 11 |
| 3 | 160 / 164 | 0 |
| 4 | 160 / 190 | -10 |
| 5 | 160 / 151 | 1 |

The checker exercises this example, normal operation, limits and other input histories, with a fresh start for each sequence.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
