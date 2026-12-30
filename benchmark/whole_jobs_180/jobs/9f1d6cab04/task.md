# Repeater input selector

A mountain repeater normally forwards the ridge receiver. Move to the valley receiver only when the ridge signal is unusable or the improvement pays for changing paths. Publish the selected quality and the switch code together.

## Interface and clock

Use MATLAB R2026b Update 1, Simulink and Fixed-Point Designer only. Work from scratch with an ordinary discrete model. No auxiliary files, specialist libraries, GUI interaction, hardware, network access or code generation. The model must build or load, compile and simulate for any finite legal input sequence on the stated installation.

Use the exact real root ports below in each direction, with zero time offset and the same format at every tick and on every run. A dimension of 1 means a scalar. Larger dimensions denote a one-dimensional vector in the listed component order. T = 0.0625 s. At tick k starting at zero, emit one sample on every output at time kT, including all effects specified for that tick. The checker runs from zero through the last input time with a fixed discrete step T, saving every step in Dataset format. Each run starts from the initial conditions below. There is no additional latency.

In `fixdt(S,W,F)`, S = 1 means signed two’s complement and S = 0 means unsigned. W includes any sign bit. A stored word q has value q / 2^F with zero bias. Input limits in the table are inclusive stored words for each component. Inputs can vary independently on each tick within those limits.

| Direction | Port | Exact name | Type | Dimension | Period (s) | Units | Legal input words or absolute tolerance |
|---|---:|---|---|---:|---:|---|---|
| Inport | 1 | `Ridge` | `fixdt(1,9,4)` | 1 | 0.0625 | dB | [-256, 255] |
| Inport | 2 | `Valley` | `fixdt(1,9,4)` | 1 | 0.0625 | dB | [-256, 255] |
| Outport | 1 | `Route` | `fixdt(0,4,1)` | 1 | 0.0625 | code | exact |
| Outport | 2 | `Quality` | `fixdt(1,9,4)` | 1 | 0.0625 | dB | exact |

## Required behavior

Use current decoded inputs with no history or remembered preference. A receiver is usable at or above −12 dB. If neither is usable, report Route 0 and Quality −16 dB. If just one is usable, choose it. With both usable, choose Valley exactly when its reading exceeds Ridge by at least 1.25 dB. Otherwise choose Ridge. Report Route 1 for Ridge or 2 for Valley, along with that receiver’s unchanged reading. Route codes here are decoded values.

Every output without a tolerance must match the specified stored word exactly at each tick. Use exact arithmetic for the specification wherever no rounding is given. No wraparound is implied. Internal precision, block layout, state representation and construction method are your choice subject to the interface and behavior above.

## Example from startup

Inputs are stored words in port order. Outputs in port order are stored words.

| k | Inputs | Outputs |
|---:|---|---|
| 0 | 32 / 33 | 2 / 32 |
| 1 | -211 / 0 | 4 / 0 |
| 2 | 97 / 87 | 2 / 97 |
| 3 | 0 / 40 | 4 / 40 |
| 4 | 51 / -220 | 2 / 51 |

The checker exercises this example, normal operation, limits and other input histories, with a fresh start for each sequence.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
