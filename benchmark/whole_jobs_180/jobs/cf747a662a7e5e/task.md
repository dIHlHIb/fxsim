# Track a reversible inspection drum

A print inspection drum has a mark every quarter turn. Report its running position on an eight-turn circular dial even when a marker stays under the sensor for several ticks.

## Interface

Each port must match its row in name, order within its direction, real fixed-point type, dimensions and sample period with zero offset. Keep scalars scalar and any vector one-dimensional in the listed lane order throughout the interface.

| Direction | No. | Name | Type | Dimensions | Period (s) | Unit | Legal inputs or output meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | Mark | `fixdt(0,3,1)` | scalar | 0.25 | logic | 0 or 1 only |
| In | 2 | Back | `fixdt(0,3,1)` | scalar | 0.25 | logic | 0 or 1 only |
| Out | 1 | Dial | `fixdt(1,5,2)` | scalar | 0.25 | turn | signed wrapped reading |
| Out | 2 | Move | `fixdt(1,5,2)` | scalar | 0.25 | turn | accepted movement this tick |

In fixdt(S,W,F), S is 1 for signed two’s complement and 0 for unsigned, W is the total number of bits and one stored count means 2^(-F) in the stated units. Use any representable input in the given domain at each tick. Bracketed intervals include both endpoints unless a parenthesis excludes one.

Return exactly one sample on each output at every input tick, beginning at time zero with no extra latency.

## Required behavior

Count a mark only on a 0 to 1 transition of Mark, taking its previous level before tick zero as 0. Move is +0.25 turn on a counted mark with current Back equal to 0, −0.25 with current Back equal to 1, and zero otherwise. Changes in direction while high cannot create a movement.

The pre-run dial reads zero. Dial includes this tick’s Move. Add exactly, wrapping by multiples of eight turns to the interval [−4, 4) on every tick, including the transition from 3.75 to −4.

Compute the specified real quantities exactly before any stated rounding, clipping or wrap. No other overflow or rounding may change a required result. All output stored integers must match these rules exactly, including tick zero, endpoints and subsequent history.

## Example from a fresh start

| Tick | Mark | Back | Dial | Move |
|---|---|---|---|---|
| 0 | 1 | 0 | 0.25 | 0.25 |
| 1 | 0 | 1 | 0.25 | 0 |
| 2 | 1 | 1 | 0 | -0.25 |
| 3 | 0 | 0 | 0 | 0 |
| 4 | 1 | 0 | 0.25 | 0.25 |

## Implementation

The design must build or load and simulate on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer alone, in normal mode with a fixed-step discrete solver at the port period. Use any internal architecture, design API and intermediate precision that meet the contract. The checker runs the example and additional legal histories including boundaries and changed excitation. The model must respond to arbitrary legal inputs.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
