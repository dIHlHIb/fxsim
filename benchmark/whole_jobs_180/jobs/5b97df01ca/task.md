# Proofing conveyor audit

A bakery indexes trays through four stations. Track how many trays in the line entered late and report the original delay of a tray leaving the last station, even across long stops.

## Interface and clock

Use MATLAB R2026b Update 1, Simulink and Fixed-Point Designer only. Work from scratch with an ordinary discrete model. No auxiliary files, specialist libraries, GUI interaction, hardware, network access or code generation. The model must build or load, compile and simulate for any finite legal input sequence on the stated installation.

Use the exact real root ports below in each direction, with zero time offset and the same format at every tick and on every run. A dimension of 1 means a scalar. Larger dimensions denote a one-dimensional vector in the listed component order. T = 0.5 s. At tick k starting at zero, emit one sample on every output at time kT, including all effects specified for that tick. The checker runs from zero through the last input time with a fixed discrete step T, saving every step in Dataset format. Each run starts from the initial conditions below. There is no additional latency.

In `fixdt(S,W,F)`, S = 1 means signed two’s complement and S = 0 means unsigned. W includes any sign bit. A stored word q has value q / 2^F with zero bias. Input limits in the table are inclusive stored words for each component. Inputs can vary independently on each tick within those limits.

| Direction | Port | Exact name | Type | Dimension | Period (s) | Units | Legal input words or absolute tolerance |
|---|---:|---|---|---:|---:|---|---|
| Inport | 1 | `Lag` | `fixdt(0,8,3)` | 1 | 0.5 | s | [0, 191] |
| Inport | 2 | `Move` | `fixdt(0,3,1)` | 1 | 0.5 | flag | {0, 2} |
| Inport | 3 | `Purge` | `fixdt(0,3,1)` | 1 | 0.5 | flag | {0, 2} |
| Outport | 1 | `Late` | `fixdt(0,5,2)` | 1 | 0.5 | trays | exact |
| Outport | 2 | `Depart` | `fixdt(0,8,3)` | 1 | 0.5 | s | exact |

## Required behavior

Use decoded inputs and outputs. All four stations start empty. A Purge value of 1 clears the entire line immediately, ignores Move and Lag and produces zero on both outputs. With no purge, Move = 1 advances all trays exactly one station, inserting a new tray with the current Lag at station one. Report the Lag of the tray that was in station four before this advance on Depart, using zero if it was empty. With Move = 0 leave every station unchanged and report zero on Depart.

A late tray has entry Lag at least 2.25 s. Late is the number of late trays present after the tick, including a new arrival and excluding any departure. There is no wrapping or rounding of counts.

Every output without a tolerance must match the specified stored word exactly at each tick. Use exact arithmetic for the specification wherever no rounding is given. No wraparound is implied. Internal precision, block layout, state representation and construction method are your choice subject to the interface and behavior above.

## Example from startup

Inputs are stored words in port order. Outputs in port order are stored words.

| k | Inputs | Outputs |
|---:|---|---|
| 0 | 19 / 2 / 0 | 4 / 0 |
| 1 | 5 / 2 / 0 | 4 / 0 |
| 2 | 42 / 0 / 0 | 4 / 0 |
| 3 | 60 / 2 / 0 | 8 / 0 |
| 4 | 14 / 2 / 0 | 8 / 0 |
| 5 | 22 / 2 / 0 | 8 / 19 |
| 6 | 0 / 0 / 2 | 0 / 0 |

The checker exercises this example, normal operation, limits and other input histories, with a fresh start for each sequence.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
