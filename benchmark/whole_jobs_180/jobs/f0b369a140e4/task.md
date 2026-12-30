# Manage a greenhouse mist valve

Close the humidity loop while allowing the operator to take the valve and a lockout to suppress spray. Keep a bounded correction through changes of mode.

## Signals and timing

The table gives the complete root interface in numbered order within each direction.

| Direction and order | Name | Type | Dimensions | Period (s) | Unit | Input words, inclusive |
|---|---|---|---|---|---|---|
| In 1 | `setRh` | `fixdt(1,13,4)` | scalar (1) | 0.5 | % RH | 0 to 1600 |
| In 2 | `rh` | `fixdt(1,13,4)` | scalar (1) | 0.5 | % RH | 0 to 1600 |
| In 3 | `mode` | `fixdt(1,7,1)` | scalar (1) | 0.5 | mode code | 0 to 2 |
| In 4 | `hand` | `fixdt(1,13,4)` | scalar (1) | 0.5 | % travel | 0 to 1280 |
| Out 1 | `valve` | `fixdt(1,13,4)` | scalar (1) | 0.5 | % travel | — |
| Out 2 | `correction` | `fixdt(1,13,4)` | scalar (1) | 0.5 | % travel | — |

All ports are real signed binary fixed point. In `fixdt(1,W,F)` a W-bit two’s-complement stored word w represents w divided by 2^F. Dimensions are fixed. A vector, where present, is one-dimensional in the listed lane order. All input word combinations in the table are legal independently at every tick and in every lane.

Every port samples at the listed period with zero offset. Tick n starts at time n times the period for n = 0, 1, …, with one output sample per port on that same tick and no additional latency. Each run starts fresh at time zero in fixed-step discrete simulation with one step per tick. Before the first tick the correction I is zero.

## Required behavior

All quantities below are stored words. On each tick use e = setRh − rh, P = floor(3e/4), and R = 320 + P + I, where I is the correction entering the tick. Floor always means toward negative infinity. Select behavior by the mode word.

* At 0, command R clipped to [0, 1280]. Let d = floor(e/8). Propose I + d except that I is held when R > 1280 and d > 0, or when R < 0 and d < 0. Equality at either rail permits the update.
* At 1, command hand and propose hand − 320 − P so the loop tracks the manual command.
* At 2, command zero and propose floor(3I/4). Ignore hand except in mode 1.

Report the command on valve. In every mode clip the proposal to [−1024, 1024] and report that updated value on correction. Use it as I next tick. All clips include their endpoints.

Every output stored word must agree exactly on every tick, including startup and endpoints. Use exact integer arithmetic in the specification, with no wrap or implicit rounding.

## Example

This short run starts fresh. All entries except the tick are stored words.

| Tick | setRh | rh | mode | hand | valve | correction |
|---|---|---|---|---|---|---|
| 0 | 900 | 700 | 0 | 0 | 470 | 25 |
| 1 | 800 | 790 | 0 | 200 | 352 | 26 |
| 2 | 610 | 680 | 0 | 70 | 293 | 17 |
| 3 | 900 | 700 | 2 | 0 | 0 | 12 |

## Delivery

The design must run for arbitrary legal histories using only MATLAB, Simulink and Fixed-Point Designer, with no other dependencies, external files, code generation or user interaction. Choose the internal representation, graph and construction method freely. Internal rounding and overflow handling are free provided all specified results hold.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
