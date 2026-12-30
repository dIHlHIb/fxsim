# Ribbon drying calibration

Set the nozzle angle correction and conveyor speed for a ribbon dryer from two measured conditions. The actuator link has a fixed payload. Retain calibration accuracy within each cell of the operating map and when the sensors run beyond that map.

## Interface and clock

Use MATLAB R2026b Update 1, Simulink and Fixed-Point Designer only. Work from scratch with an ordinary discrete model. No auxiliary files, specialist libraries, GUI interaction, hardware, network access or code generation. The model must build or load, compile and simulate for any finite legal input sequence on the stated installation.

Use the exact real root ports below in each direction, with zero time offset and the same format at every tick and on every run. A dimension of 1 means a scalar. Larger dimensions denote a one-dimensional vector in the listed component order. T = 0.5 s. At tick k starting at zero, emit one sample on every output at time kT, including all effects specified for that tick. The checker runs from zero through the last input time with a fixed discrete step T, saving every step in Dataset format. Each run starts from the initial conditions below. There is no additional latency.

In `fixdt(S,W,F)`, S = 1 means signed two’s complement and S = 0 means unsigned. W includes any sign bit. A stored word q has value q / 2^F with zero bias. Input limits in the table are inclusive stored words for each component. Inputs can vary independently on each tick within those limits.

| Direction | Port | Exact name | Type | Dimension | Period (s) | Units | Legal input words or absolute tolerance |
|---|---:|---|---|---:|---:|---|---|
| Inport | 1 | `Film` | `fixdt(1,11,5)` | 1 | 0.5 | µm | [-64, 448] |
| Inport | 2 | `Draft` | `fixdt(1,10,6)` | 1 | 0.5 | m/s | [-128, 128] |
| Outport | 1 | `Angle` | `fixdt(1,7,4)` or `fixdt(1,8,5)` or `fixdt(1,9,6)` | 1 | 0.5 | degrees | 1/64 |
| Outport | 2 | `Speed` | `fixdt(0,6,3)` or `fixdt(0,7,4)` or `fixdt(0,8,5)` | 1 | 0.5 | m/min | 1/32 |

## Required behavior

Use the current decoded inputs only. No state is carried between ticks. Film is a signed thickness reading after zero correction. Independently clamp Film to [0, 12] µm and Draft to [−1, 1] m/s before using the map. Each entry is an ordered pair (Angle in degrees, Speed in m/min).

| Draft versus Film | 0 µm | 4 µm | 12 µm |
|---|---|---|---|
| −1 m/s | (−2, 0.5) | (1, 3) | (2.5, 5) |
| +1 m/s | (1.5, 2) | (−1, 5.75) | (0.5, 0.25) |

The ideal pair is the bilinear interpolant of the enclosing rectangle using the physical distances between its knots. Each component is linear along either axis with the other held fixed. The middle column belongs to both adjacent rectangles and must give the same ideal from either side. Use exact knot values at corners. Apply the stated absolute tolerances to these ideals, including on the edges.

Choose one listed format per output independently, subject to the link budget. The sum of output word lengths times their respective component counts must be at most 16 bits per tick. All formats meeting the limit are equally acceptable. Count every root output component once per tick even when values or upstream signals are shared. Count only its compiled width after all explicit or implicit conversions. The checker reads compiled types and logged words. Inputs, internal signals, casts, coefficient storage, states, constants, padding and all other computation or storage are free. For every output with a tolerance, the absolute error in decoded units against its ideal must be at most that tolerance for every component at every tick. Any rounding or overflow policy is allowed within those bounds.

Use exact arithmetic for the specification wherever no rounding is given. No wraparound is implied. Internal precision, block layout, state representation and construction method are your choice subject to the interface and behavior above.

## Example from startup

Inputs are stored words in port order. Outputs in port order are ideal decoded values for tolerance columns and stored words for exact columns.

| k | Inputs | Outputs |
|---:|---|---|
| 0 | 0 / -64 | -2 / 1/2 |
| 1 | 64 / 0 | -1/8 / 45/16 |
| 2 | 128 / 32 | -1/2 / 81/16 |
| 3 | 384 / 64 | 1/2 / 1/4 |
| 4 | 448 / 0 | 3/2 / 21/8 |

The checker exercises this example, normal operation, limits and other input histories, with a fresh start for each sequence.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
