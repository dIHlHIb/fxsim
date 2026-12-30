# Remove isolated gauge spikes

A sheet gauge sometimes jumps for one reading. Keep the middle displacement of its latest three readings and measure how much of the current reading was removed.

## Interface

Each port must match its row in name, order within its direction, real fixed-point type, dimensions and sample period with zero offset. Keep scalars scalar and any vector one-dimensional in the listed lane order throughout the interface.

| Direction | No. | Name | Type | Dimensions | Period (s) | Unit | Legal inputs or output meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | Gap | `fixdt(1,10,4)` | scalar | 0.125 | mm | [−32, 31.9375] |
| Out | 1 | Center | `fixdt(1,10,4)` | scalar | 0.125 | mm | conditioned displacement |
| Out | 2 | Discard | `fixdt(1,11,4)` | scalar | 0.125 | mm | signed correction |

In fixdt(S,W,F), S is 1 for signed two’s complement and 0 for unsigned, W is the total number of bits and one stored count means 2^(-F) in the stated units. Use any representable input in the given domain at each tick. Bracketed intervals include both endpoints unless a parenthesis excludes one.

Return exactly one sample on each output at every input tick, beginning at time zero with no extra latency.

## Required behavior

Center is the median of the current Gap and the two previous raw Gap samples, counting duplicates. Supply zero for both missing samples before startup. Discard is current Gap minus Center, including its sign. Both values must be exact, even across a full-scale reversal.

Compute the specified real quantities exactly before any stated rounding, clipping or wrap. No other overflow or rounding may change a required result. All output stored integers must match these rules exactly, including tick zero, endpoints and subsequent history.

## Example from a fresh start

| Tick | Gap | Center | Discard |
|---|---|---|---|
| 0 | -2 | 0 | -2 |
| 1 | -3 | -2 | -1 |
| 2 | -2 | -2 | 0 |
| 3 | -4 | -3 | -1 |

## Implementation

The design must build or load and simulate on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer alone, in normal mode with a fixed-step discrete solver at the port period. Use any internal architecture, design API and intermediate precision that meet the contract. The checker runs the example and additional legal histories including boundaries and changed excitation. The model must respond to arbitrary legal inputs.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
