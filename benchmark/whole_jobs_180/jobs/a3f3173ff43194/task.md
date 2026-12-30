# Route the stronger radio link

Choose a downlink for a weather station, accounting for a lossy western feed and a remote permission signal.

## Interface

Each port must match its row in name, order within its direction, real fixed-point type, dimensions and sample period with zero offset. Keep scalars scalar and any vector one-dimensional in the listed lane order throughout the interface.

| Direction | No. | Name | Type | Dimensions | Period (s) | Unit | Legal inputs or output meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | East | `fixdt(1,11,4)` | scalar | 1 | dB | [−32, 32] |
| In | 2 | West | `fixdt(1,11,4)` | scalar | 1 | dB | [−32, 32] |
| In | 3 | Loss | `fixdt(0,8,4)` | scalar | 1 | dB | [0, 8] |
| In | 4 | Permit | `fixdt(0,3,1)` | scalar | 1 | logic | 0 or 1 only |
| Out | 1 | Margin | `fixdt(1,11,4)` | scalar | 1 | dB | selected net margin or zero |
| Out | 2 | PathId | `fixdt(0,5,1)` | scalar | 1 | code | 0 none, 1 east, 2 west |

In fixdt(S,W,F), S is 1 for signed two’s complement and 0 for unsigned, W is the total number of bits and one stored count means 2^(-F) in the stated units. Use any representable input in the given domain at each tick. Bracketed intervals include both endpoints unless a parenthesis excludes one.

Return exactly one sample on each output at every input tick, beginning at time zero with no extra latency.

## Required behavior

Make a fresh decision each tick without history. The east score is East. The west score is West minus Loss. Only scores at least −4.5 dB qualify and west also requires Permit equal to 1.

Select the highest qualifying score as Margin and return its PathId. East wins equal scores. If neither path qualifies, return zero on both ports. Scores and codes must be exact.

Compute the specified real quantities exactly before any stated rounding, clipping or wrap. No other overflow or rounding may change a required result. All output stored integers must match these rules exactly, including tick zero, endpoints and subsequent history.

## Example from a fresh start

| Tick | East | West | Loss | Permit | Margin | PathId |
|---|---|---|---|---|---|---|
| 0 | 1 | 5 | 1 | 1 | 4 | 2 |
| 1 | 0 | 7 | 2 | 0 | 0 | 1 |
| 2 | -6 | -7 | 0 | 1 | 0 | 0 |

## Implementation

The design must build or load and simulate on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer alone, in normal mode with a fixed-step discrete solver at the port period. Use any internal architecture, design API and intermediate precision that meet the contract. The checker runs the example and additional legal histories including boundaries and changed excitation. The model must respond to arbitrary legal inputs.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
