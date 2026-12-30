# Coating bath valve regulator

The inlet of a coating bath alternates between hand adjustment, automatic level control and a locked valve. Transfer the operator setting into the feedback state and suppress further windup when automatic action would drive the valve past a stop.

## Interface and clock

Use MATLAB R2026b Update 1, Simulink and Fixed-Point Designer only. Work from scratch with an ordinary discrete model. No auxiliary files, specialist libraries, GUI interaction, hardware, network access or code generation. The model must build or load, compile and simulate for any finite legal input sequence on the stated installation.

Use the exact real root ports below in each direction, with zero time offset and the same format at every tick and on every run. A dimension of 1 means a scalar. Larger dimensions denote a one-dimensional vector in the listed component order. T = 0.25 s. At tick k starting at zero, emit one sample on every output at time kT, including all effects specified for that tick. The checker runs from zero through the last input time with a fixed discrete step T, saving every step in Dataset format. Each run starts from the initial conditions below. There is no additional latency.

In `fixdt(S,W,F)`, S = 1 means signed two’s complement and S = 0 means unsigned. W includes any sign bit. A stored word q has value q / 2^F with zero bias. Input limits in the table are inclusive stored words for each component. Inputs can vary independently on each tick within those limits.

| Direction | Port | Exact name | Type | Dimension | Period (s) | Units | Legal input words or absolute tolerance |
|---|---:|---|---|---:|---:|---|---|
| Inport | 1 | `SetLevel` | `fixdt(0,9,4)` | 1 | 0.25 | cm | [0, 192] |
| Inport | 2 | `Level` | `fixdt(0,9,4)` | 1 | 0.25 | cm | [0, 192] |
| Inport | 3 | `Mode` | `fixdt(0,4,1)` | 1 | 0.25 | code | {0, 2, 4} |
| Inport | 4 | `Hand` | `fixdt(0,9,7)` | 1 | 0.25 | fraction | [0, 128] |
| Outport | 1 | `Opening` | `fixdt(0,9,7)` | 1 | 0.25 | fraction | exact |
| Outport | 2 | `Bias` | `fixdt(1,10,7)` | 1 | 0.25 | fraction | exact |

## Required behavior

All following values are decoded. Before tick zero Opening is 3/8 and Bias is −1/8. At each tick let e be SetLevel minus Level in cm and p = e/8. Clip means clamp to the closed interval specified. The mode selects one of the following actions.

* Mode 0 locks the valve. Keep both previous outputs exactly, regardless of other inputs.
* Mode 1 uses hand control. Apply Hand as Opening and replace Bias by Hand − p clipped to [−1, 1].
* Mode 2 uses feedback. Form a candidate by adding e/32 to the previous Bias, rounding the sum to the nearest 1/128 with even stored word at a tie, then clipping it to [−1, 1]. Reject the candidate if e is positive and p plus the candidate is strictly above 1, or if e is negative and that sum is strictly below 0. Equality with either stop does not cause rejection. On rejection keep the previous Bias. Otherwise take the candidate as Bias. Opening is p plus the resulting Bias, clipped to [0, 1].

Report the new Opening and Bias on the current tick. The reported pair is the entire required history. All operations outside the stated rounding and clipping are exact.

Every output without a tolerance must match the specified stored word exactly at each tick. Use exact arithmetic for the specification wherever no rounding is given. No wraparound is implied. Internal precision, block layout, state representation and construction method are your choice subject to the interface and behavior above.

## Example from startup

Inputs are stored words in port order. Outputs in port order are stored words.

| k | Inputs | Outputs |
|---:|---|---|
| 0 | 96 / 32 / 4 / 10 | 64 / 0 |
| 1 | 96 / 61 / 4 / 17 | 44 / 9 |
| 2 | 96 / 23 / 0 / 15 | 44 / 9 |
| 3 | 96 / 99 / 4 / 0 | 5 / 8 |
| 4 | 96 / 106 / 4 / 55 | 0 / 8 |

The checker exercises this example, normal operation, limits and other input histories, with a fresh start for each sequence.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
