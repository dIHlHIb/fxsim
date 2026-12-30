# Transient recorder lane priority

A three-probe vibration recorder has space for two samples per frame. Forward the two strongest excursions and preserve polarity and physical probe identity for the analyst.

## Interface and clock

Use MATLAB R2026b Update 1, Simulink and Fixed-Point Designer only. Work from scratch with an ordinary discrete model. No auxiliary files, specialist libraries, GUI interaction, hardware, network access or code generation. The model must build or load, compile and simulate for any finite legal input sequence on the stated installation.

Use the exact real root ports below in each direction, with zero time offset and the same format at every tick and on every run. A dimension of 1 means a scalar. Larger dimensions denote a one-dimensional vector in the listed component order. T = 0.0078125 s. At tick k starting at zero, emit one sample on every output at time kT, including all effects specified for that tick. The checker runs from zero through the last input time with a fixed discrete step T, saving every step in Dataset format. Each run starts from the initial conditions below. There is no additional latency.

In `fixdt(S,W,F)`, S = 1 means signed two’s complement and S = 0 means unsigned. W includes any sign bit. A stored word q has value q / 2^F with zero bias. Input limits in the table are inclusive stored words for each component. Inputs can vary independently on each tick within those limits.

| Direction | Port | Exact name | Type | Dimension | Period (s) | Units | Legal input words or absolute tolerance |
|---|---:|---|---|---:|---:|---|---|
| Inport | 1 | `Probes` | `fixdt(1,10,6)` | 3 | 0.0078125 | g | [-512, 511] |
| Outport | 1 | `Peaks` | `fixdt(1,10,6)` | 2 | 0.0078125 | g | exact |
| Outport | 2 | `Origin` | `fixdt(0,4,1)` | 2 | 0.0078125 | probe number | exact |

## Required behavior

Each frame is independent from startup. Probes are numbered 1, 2 and 3 in input order. Rank the three current decoded readings by decreasing absolute value. Resolve all ties in favor of the smaller probe number, including ties of opposite polarity and ties at zero. Treat −8 g as magnitude 8 g exactly.

Output the original signed readings of ranks one and two, in that order, in Peaks. Origin contains the corresponding two distinct probe numbers as decoded values in the same order. No scaling or rounding is permitted on the selected readings.

Every output without a tolerance must match the specified stored word exactly at each tick. Use exact arithmetic for the specification wherever no rounding is given. No wraparound is implied. Internal precision, block layout, state representation and construction method are your choice subject to the interface and behavior above.

## Example from startup

Inputs are stored words in port order. Outputs in port order are stored words.

| k | Inputs | Outputs |
|---:|---|---|
| 0 | [50, -202, 40] | [-202, 50] / [4, 2] |
| 1 | [103, 15, -415] | [-415, 103] / [6, 2] |
| 2 | [-70, 70, 37] | [-70, 70] / [2, 4] |
| 3 | [0, -114, 77] | [-114, 77] / [4, 6] |

The checker exercises this example, normal operation, limits and other input histories, with a fresh start for each sequence.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
