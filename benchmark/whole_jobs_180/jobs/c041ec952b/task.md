# Heater test stand telemetry

A laboratory shunt monitor sends both current and the inferred dissipation in a separate 2 kΩ heater. Preserve small currents and power accuracy without exceeding one telemetry word.

## Interface and clock

Use MATLAB R2026b Update 1, Simulink and Fixed-Point Designer only. Work from scratch with an ordinary discrete model. No auxiliary files, specialist libraries, GUI interaction, hardware, network access or code generation. The model must build or load, compile and simulate for any finite legal input sequence on the stated installation.

Use the exact real root ports below in each direction, with zero time offset and the same format at every tick and on every run. A dimension of 1 means a scalar. Larger dimensions denote a one-dimensional vector in the listed component order. T = 0.125 s. At tick k starting at zero, emit one sample on every output at time kT, including all effects specified for that tick. The checker runs from zero through the last input time with a fixed discrete step T, saving every step in Dataset format. Each run starts from the initial conditions below. There is no additional latency.

In `fixdt(S,W,F)`, S = 1 means signed two’s complement and S = 0 means unsigned. W includes any sign bit. A stored word q has value q / 2^F with zero bias. Input limits in the table are inclusive stored words for each component. Inputs can vary independently on each tick within those limits.

| Direction | Port | Exact name | Type | Dimension | Period (s) | Units | Legal input words or absolute tolerance |
|---|---:|---|---|---:|---:|---|---|
| Inport | 1 | `Drop` | `fixdt(1,13,8)` | 1 | 0.125 | mV | [-1920, 1920] |
| Outport | 1 | `Current` | `fixdt(1,6,3)` or `fixdt(1,7,4)` or `fixdt(1,8,5)` | 1 | 0.125 | mA | 1/32 |
| Outport | 2 | `Heat` | `fixdt(0,7,2)` or `fixdt(0,8,3)` or `fixdt(0,9,4)` | 1 | 0.125 | mW | 1/16 |

## Required behavior

For each reading, subtract the 0.125 mV zero offset from decoded Drop. The ideal signed Current in mA is 3/8 of that corrected number in mV. The ideal Heat in mW is twice the square of the ideal current in mA. Both errors refer directly to these ideals, including for reverse current. There is no history, averaging or startup blanking.

Choose one listed format per output independently, subject to the link budget. The sum of output word lengths times their respective component counts must be at most 16 bits per tick. All formats meeting the limit are equally acceptable. Count every root output component once per tick even when values or upstream signals are shared. Count only its compiled width after all explicit or implicit conversions. The checker reads compiled types and logged words. Inputs, internal signals, casts, coefficient storage, states, constants, padding and all other computation or storage are free. For every output with a tolerance, the absolute error in decoded units against its ideal must be at most that tolerance for every component at every tick. Any rounding or overflow policy is allowed within those bounds.

Use exact arithmetic for the specification wherever no rounding is given. No wraparound is implied. Internal precision, block layout, state representation and construction method are your choice subject to the interface and behavior above.

## Example from startup

Inputs are stored words in port order. Outputs in port order are ideal decoded values for tolerance columns and stored words for exact columns.

| k | Inputs | Outputs |
|---:|---|---|
| 0 | 32 | 0 / 0 |
| 1 | 160 | 3/16 / 9/128 |
| 2 | -96 | -3/16 / 9/128 |
| 3 | 672 | 15/16 / 225/128 |
| 4 | -1248 | -15/8 / 225/32 |

The checker exercises this example, normal operation, limits and other input histories, with a fresh start for each sequence.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
