# Award two radio slots

Each radio slot can carry two of three antenna reports. Lane j of bids belongs to antenna j. Selection starts anew each tick, even if all bids are zero.

Report the antenna numbers of the two largest bids in descending bid order, resolving every tie in favor of the lower antenna number. Route their original bids to scores in the same order. A given antenna can occupy at most one slot per tick.

## Interface and timing

Use exactly these real root ports in the listed order, with the indicated names, compiled types and dimensions. Every port has one sample at zero and one at every stated period thereafter, with no extra samples. Each run starts fresh at tick 0. Apply the requirements at every tick, including the first, using that tick's inputs with zero additional latency.

| Direction | Number | Name | Data type | Dimensions | Period (s) | Unit | Range or meaning |
|---|---:|---|---|---|---:|---|---|
| Inport | 1 | `bids` | `fixdt(0,9,3)` | 1-D vector (3) | 0.015625 | points | 0 to 63.875 per lane |
| Outport | 1 | `winners` | `fixdt(0,3,0)` | 1-D vector (2) | 0.015625 | antenna number | 1 to 3 each |
| Outport | 2 | `scores` | `fixdt(0,9,3)` | 1-D vector (2) | 0.015625 | points | 0 to 63.875 each |

In `fixdt(s,w,f)`, the w-bit stored integer is unsigned for s=0 and two's complement for s=1. Multiply it by 2 to the power −f for the signal value. Ranges include both ends and cover every representable input in between. Input sequences may change arbitrarily each tick. Vector positions, where present, are numbered from 1.

Both output vectors must match exactly, without scaling, rounding or overflow.

## Example from a fresh start

Bids [7, 4, 2] yield winners [1, 2] and scores [7, 4]. On the next tick [3, 5, 1] yields [2, 1] and [5, 3].

## Delivery

Start from an empty directory. Use MATLAB, Simulink and Fixed-Point Designer R2026b only, with ordinary discrete-time operation. The checker runs a fixed-step discrete solver at 0.015625 s. Choose your internal architecture, numeric formats, rounding and overflow behavior freely wherever they preserve the required external behavior. The model must run unattended and accept new legal input sequences.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
