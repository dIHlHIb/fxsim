# Fill carousel balance packet

The weigh station on a carousel has three cups with different empty masses. Convert simultaneous gross and tare readings into one total and three signed deviations from equal fill. Fit both fields into the telemetry budget without losing small imbalances.

## Interface and clock

Use MATLAB R2026b Update 1, Simulink and Fixed-Point Designer only. Work from scratch with an ordinary discrete model. No auxiliary files, specialist libraries, GUI interaction, hardware, network access or code generation. The model must build or load, compile and simulate for any finite legal input sequence on the stated installation.

Use the exact real root ports below in each direction, with zero time offset and the same format at every tick and on every run. A dimension of 1 means a scalar. Larger dimensions denote a one-dimensional vector in the listed component order. T = 0.0625 s. At tick k starting at zero, emit one sample on every output at time kT, including all effects specified for that tick. The checker runs from zero through the last input time with a fixed discrete step T, saving every step in Dataset format. Each run starts from the initial conditions below. There is no additional latency.

In `fixdt(S,W,F)`, S = 1 means signed two’s complement and S = 0 means unsigned. W includes any sign bit. A stored word q has value q / 2^F with zero bias. Input limits in the table are inclusive stored words for each component. Inputs can vary independently on each tick within those limits.

| Direction | Port | Exact name | Type | Dimension | Period (s) | Units | Legal input words or absolute tolerance |
|---|---:|---|---|---:|---:|---|---|
| Inport | 1 | `Gross` | `fixdt(0,11,6)` | 3 | 0.0625 | g | [0, 960] |
| Inport | 2 | `Tare` | `fixdt(0,9,6)` | 3 | 0.0625 | g | [0, 384] |
| Outport | 1 | `Total` | `fixdt(0,8,2)` or `fixdt(0,9,3)` or `fixdt(0,10,4)` or `fixdt(0,11,5)` | 1 | 0.0625 | g | 1/16 |
| Outport | 2 | `Deviation` | `fixdt(1,9,4)` or `fixdt(1,10,5)` or `fixdt(1,11,6)` | 3 | 0.0625 | g | 1/64 |

## Required behavior

Use decoded values. Gross, Tare and Deviation are in cup order A, B, C. There is no history. For each cup subtract its own tare from its gross reading and replace a negative difference by zero. This is the cup’s net mass. The ideal Total is the sum of all three net masses, with no rounding or clipping of the sum. For each cup the ideal Deviation equals that cup’s net mass minus exactly one third of the ideal Total. Empty cups participate in the mean.

Measure errors from the exact ideals, including for fractions of a gram with no finite binary representation. All three Deviation components share one format. No additional constraint is imposed on the sum of the three transmitted deviations.

Choose one listed format per output independently, subject to the link budget. The sum of output word lengths times their respective component counts must be at most 42 bits per tick. All formats meeting the limit are equally acceptable. Count every root output component once per tick even when values or upstream signals are shared. Count only its compiled width after all explicit or implicit conversions. The checker reads compiled types and logged words. Inputs, internal signals, casts, coefficient storage, states, constants, padding and all other computation or storage are free. For every output with a tolerance, the absolute error in decoded units against its ideal must be at most that tolerance for every component at every tick. Any rounding or overflow policy is allowed within those bounds.

Use exact arithmetic for the specification wherever no rounding is given. No wraparound is implied. Internal precision, block layout, state representation and construction method are your choice subject to the interface and behavior above.

## Example from startup

Inputs are stored words in port order. Outputs in port order are ideal decoded values for tolerance columns and stored words for exact columns.

| k | Inputs | Outputs |
|---:|---|---|
| 0 | [128, 256, 384] / [64, 64, 64] | 9 / [-2, 0, 2] |
| 1 | [180, 222, 333] / [20, 62, 173] | 15/2 / [0, 0, 0] |
| 2 | [444, 280, 99] / [30, 181, 4] | 19/2 / [317/96, -311/192, -323/192] |
| 3 | [96, 160, 202] / [96, 160, 202] | 0 / [0, 0, 0] |

The checker exercises this example, normal operation, limits and other input histories, with a fresh start for each sequence.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
