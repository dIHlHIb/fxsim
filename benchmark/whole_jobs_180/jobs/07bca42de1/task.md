# Roller vibration monitor

A web line sends a smooth displacement and a fast residual to two gauges over a narrow link. Separate slow runout from sudden motion while keeping the transmitted pair within the gauge error limits.

## Interface and clock

Use MATLAB R2026b Update 1, Simulink and Fixed-Point Designer only. Work from scratch with an ordinary discrete model. No auxiliary files, specialist libraries, GUI interaction, hardware, network access or code generation. The model must build or load, compile and simulate for any finite legal input sequence on the stated installation.

Use the exact real root ports below in each direction, with zero time offset and the same format at every tick and on every run. A dimension of 1 means a scalar. Larger dimensions denote a one-dimensional vector in the listed component order. T = 0.015625 s. At tick k starting at zero, emit one sample on every output at time kT, including all effects specified for that tick. The checker runs from zero through the last input time with a fixed discrete step T, saving every step in Dataset format. Each run starts from the initial conditions below. There is no additional latency.

In `fixdt(S,W,F)`, S = 1 means signed two’s complement and S = 0 means unsigned. W includes any sign bit. A stored word q has value q / 2^F with zero bias. Input limits in the table are inclusive stored words for each component. Inputs can vary independently on each tick within those limits.

| Direction | Port | Exact name | Type | Dimension | Period (s) | Units | Legal input words or absolute tolerance |
|---|---:|---|---|---:|---:|---|---|
| Inport | 1 | `Travel` | `fixdt(1,11,7)` | 1 | 0.015625 | mm | [-512, 512] |
| Outport | 1 | `Slow` | `fixdt(1,7,3)` or `fixdt(1,8,4)` or `fixdt(1,9,5)` | 1 | 0.015625 | mm | 1/32 |
| Outport | 2 | `Fast` | `fixdt(1,6,2)` or `fixdt(1,7,3)` or `fixdt(1,8,4)` | 1 | 0.015625 | mm | 1/16 |

## Required behavior

Let x be the decoded Travel sequence, with zero displacement at every negative index. The ideal Slow value at k is the average of the two most recent adjacent-pair means, one for ticks k and k−1 and one for ticks k−1 and k−2. The ideal Fast value is current displacement minus that exact Slow value. The residual is measured against the ideal split even if the transmitted Slow has rounding error.

Choose one listed format per output independently, subject to the link budget. The sum of output word lengths times their respective component counts must be at most 16 bits per tick. All formats meeting the limit are equally acceptable. Count every root output component once per tick even when values or upstream signals are shared. Count only its compiled width after all explicit or implicit conversions. The checker reads compiled types and logged words. Inputs, internal signals, casts, coefficient storage, states, constants, padding and all other computation or storage are free. For every output with a tolerance, the absolute error in decoded units against its ideal must be at most that tolerance for every component at every tick. Any rounding or overflow policy is allowed within those bounds.

Use exact arithmetic for the specification wherever no rounding is given. No wraparound is implied. Internal precision, block layout, state representation and construction method are your choice subject to the interface and behavior above.

## Example from startup

Inputs are stored words in port order. Outputs in port order are ideal decoded values for tolerance columns and stored words for exact columns.

| k | Inputs | Outputs |
|---:|---|---|
| 0 | 128 | 1/4 / 3/4 |
| 1 | 256 | 1 / 1 |
| 2 | -128 | 1 / -2 |
| 3 | 0 | 0 / 0 |
| 4 | 64 | -1/8 / 5/8 |
| 5 | 64 | 3/8 / 1/8 |
| 6 | 32 | 7/16 / -3/16 |

The checker exercises this example, normal operation, limits and other input histories, with a fresh start for each sequence.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
