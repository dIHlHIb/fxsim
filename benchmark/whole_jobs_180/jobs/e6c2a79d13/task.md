# Dock inspection tally

A platform scale lingers above its trip level while a pallet is being checked. Keep a shift tally of arrivals that had a valid inspection stamp on entry. The display has fifteen slots.

## Interface and clock

Use MATLAB R2026b Update 1, Simulink and Fixed-Point Designer only. Work from scratch with an ordinary discrete model. No auxiliary files, specialist libraries, GUI interaction, hardware, network access or code generation. The model must build or load, compile and simulate for any finite legal input sequence on the stated installation.

Use the exact real root ports below in each direction, with zero time offset and the same format at every tick and on every run. A dimension of 1 means a scalar. Larger dimensions denote a one-dimensional vector in the listed component order. T = 0.25 s. At tick k starting at zero, emit one sample on every output at time kT, including all effects specified for that tick. The checker runs from zero through the last input time with a fixed discrete step T, saving every step in Dataset format. Each run starts from the initial conditions below. There is no additional latency.

In `fixdt(S,W,F)`, S = 1 means signed two’s complement and S = 0 means unsigned. W includes any sign bit. A stored word q has value q / 2^F with zero bias. Input limits in the table are inclusive stored words for each component. Inputs can vary independently on each tick within those limits.

| Direction | Port | Exact name | Type | Dimension | Period (s) | Units | Legal input words or absolute tolerance |
|---|---:|---|---|---:|---:|---|---|
| Inport | 1 | `Mass` | `fixdt(1,11,4)` | 1 | 0.25 | kg | [-128, 512] |
| Inport | 2 | `Stamp` | `fixdt(0,3,1)` | 1 | 0.25 | flag | {0, 2} |
| Outport | 1 | `Tally` | `fixdt(0,5,1)` | 1 | 0.25 | pallets | exact |

## Required behavior

Before tick zero the platform is below the trip level and the tally is zero. An arrival occurs on the first tick with Mass at least 6 kg after being below 6 kg. Count a qualifying first sample as an arrival. A single tick below 6 kg re-arms detection.

Credit exactly one pallet if Stamp has decoded value 1 on the arrival tick. Changes of Stamp alone cannot earn credit. Report the updated integer tally on the same tick, holding between credits. Clamp it to 15 pallets for the remainder of the run. There is no fractional credit.

Every output without a tolerance must match the specified stored word exactly at each tick. Use exact arithmetic for the specification wherever no rounding is given. No wraparound is implied. Internal precision, block layout, state representation and construction method are your choice subject to the interface and behavior above.

## Example from startup

Inputs are stored words in port order. Outputs in port order are stored words.

| k | Inputs | Outputs |
|---:|---|---|
| 0 | 127 / 2 | 2 |
| 1 | 100 / 2 | 2 |
| 2 | 0 / 2 | 2 |
| 3 | 150 / 0 | 2 |
| 4 | 24 / 0 | 2 |
| 5 | 97 / 2 | 4 |

The checker exercises this example, normal operation, limits and other input histories, with a fresh start for each sequence.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
