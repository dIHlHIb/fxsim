# Select a clean impact pickup

Two contact microphones on a drop tester sense the same strike. Route the stronger trustworthy voltage to the impact recorder and identify the pickup used. Preserve polarity.

## Signals and timing

The table gives the complete root interface in numbered order within each direction.

| Direction and order | Name | Type | Dimensions | Period (s) | Unit | Input words, inclusive |
|---|---|---|---|---|---|---|
| In 1 | `nearMic` | `fixdt(1,13,4)` | scalar (1) | 0.0625 | mV | -4096 to 4095 |
| In 2 | `farMic` | `fixdt(1,13,4)` | scalar (1) | 0.0625 | mV | -4096 to 4095 |
| Out 1 | `signalMv` | `fixdt(1,13,4)` | scalar (1) | 0.0625 | mV | — |
| Out 2 | `pickup` | `fixdt(1,9,2)` | scalar (1) | 0.0625 | source code | — |

All ports are real signed binary fixed point. In `fixdt(1,W,F)` a W-bit two’s-complement stored word w represents w divided by 2^F. Dimensions are fixed. A vector, where present, is one-dimensional in the listed lane order. All input word combinations in the table are legal independently at every tick and in every lane.

Every port samples at the listed period with zero offset. Tick n starts at time n times the period for n = 0, 1, …, with one output sample per port on that same tick and no additional latency. Each run starts fresh at time zero in fixed-step discrete simulation with one step per tick. There is no state or startup blanking.

## Required behavior

A pickup is trustworthy exactly when the magnitude of its current voltage is at most 96.5 mV. Among trustworthy pickups choose the larger magnitude. On equal magnitudes prefer nearMic, even at zero or with opposite signs.

Return the chosen voltage on signalMv and the **represented value** 1 for nearMic or 2 for farMic on pickup. When neither is trustworthy return zero on both ports. The magnitude of the most negative input is its ordinary mathematical absolute value.

Every output stored word must agree exactly on every tick, including startup and endpoints. Use exact integer arithmetic in the specification, with no wrap or implicit rounding.

## Example

This short run starts fresh. All entries except the tick are stored words.

| Tick | nearMic | farMic | signalMv | pickup |
|---|---|---|---|---|
| 0 | 52 | -310 | -310 | 8 |
| 1 | 1650 | 201 | 201 | 8 |
| 2 | -41 | 15 | -41 | 4 |
| 3 | 2988 | -2048 | 0 | 0 |

## Delivery

The design must run for arbitrary legal histories using only MATLAB, Simulink and Fixed-Point Designer, with no other dependencies, external files, code generation or user interaction. Choose the internal representation, graph and construction method freely. Internal rounding and overflow handling are free provided all specified results hold.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
