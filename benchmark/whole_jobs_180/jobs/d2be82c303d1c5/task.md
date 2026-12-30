# Count rejects over completed seal inspections

A packaging line must divert batches when at least three of the last five inspected seals failed. Conveyor gaps can last any number of ticks.

## Interface

Each port must match its row in name, order within its direction, real fixed-point type, dimensions and sample period with zero offset. Keep scalars scalar and any vector one-dimensional in the listed lane order throughout the interface.

| Direction | No. | Name | Type | Dimensions | Period (s) | Unit | Legal inputs or output meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | Inspect | `fixdt(0,3,1)` | scalar | 0.125 | logic | 0 or 1 only |
| In | 2 | Reject | `fixdt(0,3,1)` | scalar | 0.125 | logic | 0 or 1 only |
| In | 3 | Purge | `fixdt(0,3,1)` | scalar | 0.125 | logic | 0 or 1 only |
| Out | 1 | Fails | `fixdt(0,5,1)` | scalar | 0.125 | seals | count from 0 through 5 |
| Out | 2 | Divert | `fixdt(0,3,1)` | scalar | 0.125 | logic | diversion command |

In fixdt(S,W,F), S is 1 for signed two’s complement and 0 for unsigned, W is the total number of bits and one stored count means 2^(-F) in the stated units. Use any representable input in the given domain at each tick. Bracketed intervals include both endpoints unless a parenthesis excludes one.

Return exactly one sample on each output at every input tick, beginning at time zero with no extra latency.

## Required behavior

Begin with an empty history. Purge equal to 1 clears all earlier results before any inspection on this tick. Every tick with Inspect equal to 1 contributes one new result, even during Purge or on consecutive high ticks. Reject equal to 1 denotes failure. Ignore Reject on a gap.

After these actions Fails counts failures among the most recent five results, or among all retained results if fewer than five exist. Set Divert to 1 when Fails is at least three and to 0 otherwise. Gaps do not age the results. All counts and flags are exact.

Compute the specified real quantities exactly before any stated rounding, clipping or wrap. No other overflow or rounding may change a required result. All output stored integers must match these rules exactly, including tick zero, endpoints and subsequent history.

## Example from a fresh start

| Tick | Inspect | Reject | Purge | Fails | Divert |
|---|---|---|---|---|---|
| 0 | 1 | 1 | 0 | 1 | 0 |
| 1 | 0 | 1 | 0 | 1 | 0 |
| 2 | 1 | 0 | 0 | 1 | 0 |
| 3 | 1 | 1 | 0 | 2 | 0 |

## Implementation

The design must build or load and simulate on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer alone, in normal mode with a fixed-step discrete solver at the port period. Use any internal architecture, design API and intermediate precision that meet the contract. The checker runs the example and additional legal histories including boundaries and changed excitation. The model must respond to arbitrary legal inputs.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
