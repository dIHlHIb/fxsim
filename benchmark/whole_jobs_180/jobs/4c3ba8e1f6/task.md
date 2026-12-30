# Dual wavelength envelope monitor

A sorter looks through a falling powder stream with two optical channels. Correct optical leakage before filtering. Fast brightening should appear promptly while short shadows should have less effect. Send both envelopes and their signed contrast to the sorter.

## Interface and clock

Use MATLAB R2026b Update 1, Simulink and Fixed-Point Designer only. Work from scratch with an ordinary discrete model. No auxiliary files, specialist libraries, GUI interaction, hardware, network access or code generation. The model must build or load, compile and simulate for any finite legal input sequence on the stated installation.

Use the exact real root ports below in each direction, with zero time offset and the same format at every tick and on every run. A dimension of 1 means a scalar. Larger dimensions denote a one-dimensional vector in the listed component order. T = 0.00390625 s. At tick k starting at zero, emit one sample on every output at time kT, including all effects specified for that tick. The checker runs from zero through the last input time with a fixed discrete step T, saving every step in Dataset format. Each run starts from the initial conditions below. There is no additional latency.

In `fixdt(S,W,F)`, S = 1 means signed two’s complement and S = 0 means unsigned. W includes any sign bit. A stored word q has value q / 2^F with zero bias. Input limits in the table are inclusive stored words for each component. Inputs can vary independently on each tick within those limits.

| Direction | Port | Exact name | Type | Dimension | Period (s) | Units | Legal input words or absolute tolerance |
|---|---:|---|---|---:|---:|---|---|
| Inport | 1 | `Photo` | `fixdt(1,12,7)` | 2 | 0.00390625 | V | [-256, 1792] |
| Outport | 1 | `Envelope` | `fixdt(0,10,6)` | 2 | 0.00390625 | V | exact |
| Outport | 2 | `Contrast` | `fixdt(1,11,6)` | 1 | 0.00390625 | V | exact |

## Required behavior

Photo and Envelope use the order amber, blue. Let a and b be the current decoded Photo readings. The leakage-corrected readings are (9a − b)/8 for amber and (5b − a)/4 for blue. Independently clamp these corrected values to [0, 12] V. Do not clamp the original readings first.

Both previous envelopes are zero before tick zero. In each lane, compare the clamped reading with that lane’s previous reported envelope. Move halfway from the previous envelope to the reading on a rise or equality. Move one eighth of that distance toward the reading on a fall. Quantize the resulting envelope to the nearest 1/64 V, choosing the even stored word on a tie. Keep this quantized value for the next tick. Update both lanes on every tick.

Contrast equals the new quantized amber envelope minus the new quantized blue envelope. Preserve its sign and all six fraction bits.

Every output without a tolerance must match the specified stored word exactly at each tick. Use exact arithmetic for the specification wherever no rounding is given. No wraparound is implied. Internal precision, block layout, state representation and construction method are your choice subject to the interface and behavior above.

## Example from startup

Inputs are stored words in port order. Outputs in port order are stored words.

| k | Inputs | Outputs |
|---:|---|---|
| 0 | [256, 256] | [64, 64] / 0 |
| 1 | [512, 512] | [160, 160] / 0 |
| 2 | [128, 128] | [148, 148] / 0 |
| 3 | [0, 0] | [130, 130] / 0 |
| 4 | [640, 640] | [225, 225] / 0 |

The checker exercises this example, normal operation, limits and other input histories, with a fresh start for each sequence.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
