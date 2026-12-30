# Regulate web tension in whole ampere steps

A brake trim actuator has discrete current levels and a change limit. Use the latest tension feedback to choose the best available current on each clock.

## Signals and timing

The table gives the complete root interface in numbered order within each direction.

| Direction and order | Name | Type | Dimensions | Period (s) | Unit | Input words, inclusive |
|---|---|---|---|---|---|---|
| In 1 | `aim` | `fixdt(1,12,4)` | scalar (1) | 0.125 | N | 0 to 2047 |
| In 2 | `readback` | `fixdt(1,12,4)` | scalar (1) | 0.125 | N | 0 to 2047 |
| Out 1 | `amps` | `fixdt(1,9,2)` | scalar (1) | 0.125 | A | — |

All ports are real signed binary fixed point. In `fixdt(1,W,F)` a W-bit two’s-complement stored word w represents w divided by 2^F. Dimensions are fixed. A vector, where present, is one-dimensional in the listed lane order. All input word combinations in the table are legal independently at every tick and in every lane.

Every port samples at the listed period with zero offset. Tick n starts at time n times the period for n = 0, 1, …, with one output sample per port on that same tick and no additional latency. Each run starts fresh at time zero in fixed-step discrete simulation with one step per tick. The current before the first command is 0 A.

## Required behavior

A current q in amperes predicts next tension equal to the current readback plus 0.5 q newtons. The permitted q are all integers from −6 through +6 whose distance from the last issued current is at most 2 A.

Issue the permitted q minimizing the absolute difference between predicted tension and current aim. Break ties by choosing the smaller absolute current, then the numerically smaller current. Return q in amperes immediately. The next tick supplies a new measured tension regardless of the prediction.

Every output stored word must agree exactly on every tick, including startup and endpoints. Use exact integer arithmetic in the specification, with no wrap or implicit rounding.

## Example

This short run starts fresh. All entries except the tick are stored words.

| Tick | aim | readback | amps |
|---|---|---|---|
| 0 | 280 | 240 | 8 |
| 1 | 284 | 240 | 16 |
| 2 | 286 | 238 | 24 |
| 3 | 290 | 250 | 20 |

## Delivery

The design must run for arbitrary legal histories using only MATLAB, Simulink and Fixed-Point Designer, with no other dependencies, external files, code generation or user interaction. Choose the internal representation, graph and construction method freely. Internal rounding and overflow handling are free provided all specified results hold.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
