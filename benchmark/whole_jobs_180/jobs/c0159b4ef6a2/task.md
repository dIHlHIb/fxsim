# Index a specimen carousel

A 13-pocket specimen carousel can jog in either direction. A reader needs the pocket under the lens and a direction-sensitive mark each time the index seam passes.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Start from an empty directory. Use real discrete-time signals, with no external files, GUI steps, hardware, network or code generation.

Each direction starts at port 1. Dimensions are scalar or one-dimensional as marked. In `fixdt(s,W,F)`, s is 1 for signed two’s complement or 0 for unsigned, W is the total bit count and F is the number of fractional bits. A stored integer word w represents w × 2^(−F) in the stated units. All input intervals below are inclusive stored words, independently legal per tick and per lane.

| Direction | Port | Name | Type | Dimensions | Period (s) | Units | Legal input words |
|---|---|---|---|---|---|---|---|
| In | 1 | `travel` | `fixdt(1,5,0)` | scalar (1) | 0.125 | pockets | -12 to 12 |
| Out | 1 | `pocket` | `fixdt(0,5,0)` | scalar (1) | 0.125 | index | — |
| Out | 2 | `crossing` | `fixdt(1,3,0)` | scalar (1) | 0.125 | turns | — |

## Required behavior

Match every root name, order, fixed-point type, dimension and sample period in the table, with zero offset. At tick n starting at zero, read the current inputs at time n × 0.125 seconds and emit one sample per output at that same time, with no additional latency. Return every lane in the listed order at every tick, including tick zero and the last tick. The design must run from a fresh start under fixed-step discrete simulation at the stated period and work on new legal sequences.

Each run starts independently. Use the initialization below for any history. No other prior inputs are available. The internal graph, construction method and internal arithmetic are open. Unless a tolerance is stated, every output must match its specified stored integer exactly. Treat the defining arithmetic as exact until the stated rounding or limiting step. No wraparound or other overflow error is allowed.

Just before tick zero the lens is over pocket 4. Pockets are numbered 0 through 12 in the positive direction. Advance by the signed travel read on this tick, then report the new pocket on pocket, continuing cyclically through 12 to 0 or 0 to 12.

On crossing report +1 on a forward passage from 12 to 0 during this move, −1 on a reverse passage from 0 to 12, and 0 otherwise. Count a passage even when the move ends exactly on the first pocket after the seam. The mark is for this tick only, with no rounding.

## Example

One fresh run in stored words, with each row shown in port order. Brackets group vector lanes.

| Tick | Inputs | Outputs |
|---|---|---|
| 0 | 5 | 9, 0 |
| 1 | 4 | 0, 1 |
| 2 | 2 | 2, 0 |
| 3 | -1 | 1, 0 |
| 4 | 0 | 1, 0 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
