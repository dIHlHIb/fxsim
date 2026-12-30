# Track turns from a four-sector dial

A focus knob reports only its sector within a turn. Recover signed net rotation on a display with mechanical end stops.

## Signals and timing

The table gives the complete root interface in numbered order within each direction.

| Direction and order | Name | Type | Dimensions | Period (s) | Unit | Input words, inclusive |
|---|---|---|---|---|---|---|
| In 1 | `sector` | `fixdt(1,7,2)` | scalar (1) | 0.03125 | turn within cycle | 0 to 3 |
| Out 1 | `turns` | `fixdt(1,10,2)` | scalar (1) | 0.03125 | turn | — |

All ports are real signed binary fixed point. In `fixdt(1,W,F)` a W-bit two’s-complement stored word w represents w divided by 2^F. Dimensions are fixed. A vector, where present, is one-dimensional in the listed lane order. All input word combinations in the table are legal independently at every tick and in every lane.

Every port samples at the listed period with zero offset. Tick n starts at time n times the period for n = 0, 1, …, with one output sample per port on that same tick and no additional latency. Each run starts fresh at time zero in fixed-step discrete simulation with one step per tick. Just before tick zero the prior sector and displayed rotation are both zero.

## Required behavior

The four sector words occur in forward order 0, 1, 2, 3, then 0 again. Count one quarter turn forward for a move to the next sector and one quarter backward for a move to the preceding sector. Repetition or a jump across two sectors contributes zero.

Every observation becomes the prior sector for the next tick, even after a jump or a blocked movement. Report the updated total, saturating to the closed interval from −3 to +3 turns on each tick. Excess movement is lost. The first reverse movement at a stop must take effect immediately.

Every output stored word must agree exactly on every tick, including startup and endpoints. Use exact integer arithmetic in the specification, with no wrap or implicit rounding.

## Example

This short run starts fresh. All entries except the tick are stored words.

| Tick | sector | turns |
|---|---|---|
| 0 | 1 | 1 |
| 1 | 2 | 2 |
| 2 | 2 | 2 |
| 3 | 1 | 1 |
| 4 | 3 | 1 |
| 5 | 2 | 0 |

## Delivery

The design must run for arbitrary legal histories using only MATLAB, Simulink and Fixed-Point Designer, with no other dependencies, external files, code generation or user interaction. Choose the internal representation, graph and construction method freely. Internal rounding and overflow handling are free provided all specified results hold.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
