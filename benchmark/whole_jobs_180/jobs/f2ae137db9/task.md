# Spool brake trim

A payout brake has five measured trim levels. Map signed line skew to an opposing trim. At high skew the mechanical stop takes up load and the trim decreases.

## Interface and clock

Use MATLAB R2026b Update 1, Simulink and Fixed-Point Designer only. Work from scratch with an ordinary discrete model. No auxiliary files, specialist libraries, GUI interaction, hardware, network access or code generation. The model must build or load, compile and simulate for any finite legal input sequence on the stated installation.

Use the exact real root ports below in each direction, with zero time offset and the same format at every tick and on every run. A dimension of 1 means a scalar. Larger dimensions denote a one-dimensional vector in the listed component order. T = 0.125 s. At tick k starting at zero, emit one sample on every output at time kT, including all effects specified for that tick. The checker runs from zero through the last input time with a fixed discrete step T, saving every step in Dataset format. Each run starts from the initial conditions below. There is no additional latency.

In `fixdt(S,W,F)`, S = 1 means signed two’s complement and S = 0 means unsigned. W includes any sign bit. A stored word q has value q / 2^F with zero bias. Input limits in the table are inclusive stored words for each component. Inputs can vary independently on each tick within those limits.

| Direction | Port | Exact name | Type | Dimension | Period (s) | Units | Legal input words or absolute tolerance |
|---|---:|---|---|---:|---:|---|---|
| Inport | 1 | `Skew` | `fixdt(1,10,5)` | 1 | 0.125 | degrees | [-512, 511] |
| Outport | 1 | `Trim` | `fixdt(1,9,5)` | 1 | 0.125 | N m | exact |

## Required behavior

Use the current decoded Skew only. There is no history. Find its absolute magnitude, including the most negative representable input without overflow. Use the last row whose lower bound is met, with no interpolation.

| Minimum magnitude (degrees, inclusive) | Trim magnitude (N m) |
|---:|---:|
| 0 | 0 |
| 0.375 | 0.28125 |
| 1.75 | 0.875 |
| 4.5 | 1.21875 |
| 10.25 | 0.625 |

For positive Skew issue negative Trim. For negative Skew issue positive Trim. At zero issue zero. All trim values are exactly representable.

Every output without a tolerance must match the specified stored word exactly at each tick. Use exact arithmetic for the specification wherever no rounding is given. No wraparound is implied. Internal precision, block layout, state representation and construction method are your choice subject to the interface and behavior above.

## Example from startup

Inputs are stored words in port order. Outputs in port order are stored words.

| k | Inputs | Outputs |
|---:|---|---|
| 0 | 0 | 0 |
| 1 | 21 | -9 |
| 2 | -78 | 28 |
| 3 | 160 | -39 |
| 4 | -200 | 39 |
| 5 | 10 | 0 |

The checker exercises this example, normal operation, limits and other input histories, with a fresh start for each sequence.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
