# Keep a live thermocouple on the console

A kiln test console can display only one of three thermocouple amplifiers. Stay on a working channel until it becomes unusable or the operator requests the next one.

## Signals and timing

The table gives the complete root interface in numbered order within each direction.

| Direction and order | Name | Type | Dimensions | Period (s) | Unit | Input words, inclusive |
|---|---|---|---|---|---|---|
| In 1 | `feeds` | `fixdt(1,13,4)` | 1-D vector (3) | 0.03125 | mV | 0 to 4095 |
| In 2 | `online` | `fixdt(1,7,1)` | 1-D vector (3) | 0.03125 | ready flag | 0 to 1 |
| In 3 | `advance` | `fixdt(1,7,1)` | scalar (1) | 0.03125 | button code | 0 to 1 |
| Out 1 | `display` | `fixdt(1,13,4)` | scalar (1) | 0.03125 | mV | — |
| Out 2 | `channel` | `fixdt(1,9,2)` | scalar (1) | 0.03125 | channel number | — |

All ports are real signed binary fixed point. In `fixdt(1,W,F)` a W-bit two’s-complement stored word w represents w divided by 2^F. Dimensions are fixed. A vector, where present, is one-dimensional in the listed lane order. All input word combinations in the table are legal independently at every tick and in every lane.

Every port samples at the listed period with zero offset. Tick n starts at time n times the period for n = 0, 1, …, with one output sample per port on that same tick and no additional latency. Each run starts fresh at time zero in fixed-step discrete simulation with one step per tick. Before tick zero remember channel 1 and an advance word of zero.

## Required behavior

Channel numbers 1, 2 and 3 correspond to the vector lanes in order. A channel is usable exactly when its online stored word is 1 and its current voltage is at most 75 mV. The cyclic order after 3 returns to 1.

A request occurs only on a transition of the advance stored word from 0 to 1. On a request start the search one position after the remembered channel. Otherwise start on the remembered channel. Search forward including the start, examining at most one full cycle.

For the first usable channel, output its current voltage on display and its channel number as a **represented value** on channel. Remember that channel. If none is usable, output two zeros and retain the remembered channel without rotation. Always update the previous button word, including during outages.

Every output stored word must agree exactly on every tick, including startup and endpoints. Use exact integer arithmetic in the specification, with no wrap or implicit rounding.

## Example

This short run starts fresh. All entries except the tick are stored words.

| Tick | feeds | online | advance | display | channel |
|---|---|---|---|---|---|
| 0 | (80, 160, 240) | (1, 1, 1) | 0 | 80 | 4 |
| 1 | (84, 150, 243) | (1, 1, 1) | 1 | 150 | 8 |
| 2 | (81, 141, 202) | (1, 0, 1) | 0 | 202 | 12 |
| 3 | (104, 104, 104) | (0, 0, 0) | 1 | 0 | 0 |

## Delivery

The design must run for arbitrary legal histories using only MATLAB, Simulink and Fixed-Point Designer, with no other dependencies, external files, code generation or user interaction. Choose the internal representation, graph and construction method freely. Internal rounding and overflow handling are free provided all specified results hold.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
