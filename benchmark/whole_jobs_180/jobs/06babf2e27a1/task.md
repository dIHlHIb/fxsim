# Account for four accepted laser shots

A marking head needs a rolling energy meter and the energy leaving its four-shot window. Blank clocks and purge requests can interrupt the shot sequence.

## Signals and timing

The table gives the complete root interface in numbered order within each direction.

| Direction and order | Name | Type | Dimensions | Period (s) | Unit | Input words, inclusive |
|---|---|---|---|---|---|---|
| In 1 | `energy` | `fixdt(1,13,4)` | scalar (1) | 0.015625 | mJ | 0 to 4095 |
| In 2 | `event` | `fixdt(1,7,1)` | scalar (1) | 0.015625 | event code | 0 to 2 |
| Out 1 | `meter` | `fixdt(1,16,4)` | scalar (1) | 0.015625 | mJ | — |
| Out 2 | `retired` | `fixdt(1,13,4)` | scalar (1) | 0.015625 | mJ | — |

All ports are real signed binary fixed point. In `fixdt(1,W,F)` a W-bit two’s-complement stored word w represents w divided by 2^F. Dimensions are fixed. A vector, where present, is one-dimensional in the listed lane order. All input word combinations in the table are legal independently at every tick and in every lane.

Every port samples at the listed period with zero offset. Tick n starts at time n times the period for n = 0, 1, …, with one output sample per port on that same tick and no additional latency. Each run starts fresh at time zero in fixed-step discrete simulation with one step per tick. Initially the window contains four zero-energy placeholders.

## Required behavior

Use the event **stored word**. Code 0 leaves the window unchanged. Code 1 accepts the current energy, even if zero, removing the oldest entry and adding this shot as newest. Code 2 replaces the entire window by four zeros and accepts no shot. Ignore energy on codes 0 and 2.

At each tick report the sum after processing the event on meter, limited to 375 mJ inclusive. Limit only the reported sum and retain full shot energies. On acceptance report the removed entry on retired. On all other ticks report zero on retired.

Every output stored word must agree exactly on every tick, including startup and endpoints. Use exact integer arithmetic in the specification, with no wrap or implicit rounding.

## Example

This short run starts fresh. All entries except the tick are stored words.

| Tick | energy | event | meter | retired |
|---|---|---|---|---|
| 0 | 96 | 1 | 96 | 0 |
| 1 | 56 | 0 | 96 | 0 |
| 2 | 112 | 1 | 208 | 0 |
| 3 | 48 | 1 | 256 | 0 |
| 4 | 32 | 1 | 288 | 0 |
| 5 | 144 | 1 | 336 | 96 |

## Delivery

The design must run for arbitrary legal histories using only MATLAB, Simulink and Fixed-Point Designer, with no other dependencies, external files, code generation or user interaction. Choose the internal representation, graph and construction method freely. Internal rounding and overflow handling are free provided all specified results hold.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
