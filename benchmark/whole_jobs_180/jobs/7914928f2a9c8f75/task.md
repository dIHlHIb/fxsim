# Loom pattern card encoder

Translate the signed detent of a loom selector into a compact pattern card entry for the shuttle dwell and lateral offset. Both commands must fit in a single card row.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. The model must run headlessly in discrete time without external data, extra products, hardware or code generation.

Match the following real, fixed-size root ports exactly, including direction, number, name, binary-point type, shape and period. A scalar has width one. Vectors are one-dimensional in the listed lane order. In `fixdt(s,w,f)`, s is the signed flag, w includes any sign bit and stored integer n represents n times 2^(-f) in the given unit. Signed words use two’s complement.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Allowed input words |
|---|---:|---|---|---|---:|---|---|
| In | 1 | `notch` | `fixdt(1,5,0)` | scalar | 0.25 | detent number | -4 to 4 |
| Out | 1 | `dwell` | `fixdt(0,13,6)` | scalar | 0.25 | ms | — |
| Out | 2 | `offset` | `fixdt(1,12,6)` | scalar | 0.25 | mm | — |
| Out | 3 | `timeBits` | `fixdt(0,6,0)` | scalar | 0.25 | bits | — |
| Out | 4 | `shiftBits` | `fixdt(0,6,0)` | scalar | 0.25 | bits | — |

All intervals include both endpoints unless an inequality says otherwise. Any finite sequence of legal input words is valid, independently per tick and lane. Produce one sample at every tick k starting at time zero, with zero offset and no extra latency. Tick k is at k times the listed period. Each run starts fresh. Only the history explicitly specified below affects the first sample.

## Required behavior

At the current tick use the row for the exact detent on `notch`. The columns give ideal targets in **root output stored words**. One word step is 1/64 ms or 1/64 mm respectively. No interpolation, history, wrapping or clipping enters the targets.

| Detent | Ideal dwell | Ideal offset |
|---:|---:|---:|
| -4 | 1921 | -462 |
| -3 | 1420 | -285 |
| -2 | 959 | -130 |
| -1 | 788 | -64 |
| 0 | 699 | 0 |
| 1 | 745 | 88 |
| 2 | 810 | 163 |
| 3 | 1187 | 261 |
| 4 | 1505 | 456 |

## Precision and frame budget

Choose the field widths for a fixed frame format. The table lists legal pairs (total bits, fractional bits). Each choice applies to all lanes of that field. Report total bits on the corresponding width output. Each width output must be a legal integer selection that stays constant across all ticks and runs of this design.

| Payload | Width output | Encoding | Choices | Copies per lane |
|---|---|---|---|---:|
| `dwell` | `timeBits` | unsigned | (6, 1), (7, 2), (8, 3), (9, 4), (10, 5) | 1 |
| `offset` | `shiftBits` | two’s complement | (5, 1), (6, 2), (7, 3), (8, 4), (9, 5) | 1 |

Every payload sample must fit its selected field exactly, including range and grid, without a second rounding. A field with w total and f fractional bits uses an integer of w bits in the stated encoding times 2^(-f) in the payload unit. The wider root port carries that decoded value. The checker uses only these values and the reported widths as format evidence.

Frame cost is the sum over payloads of total bits times lane count times copies per lane. The total must be at most 16 bits per frame, with equality allowed. Count every copy even when values coincide or computation is shared. No padding or compression credit applies. The width indicators are configuration metadata outside the frame. The root containers, internal signals, coefficients, constants, state and explicit or implicit casts cost zero. Internal precision, overflow handling and rounding, including exact ties, are free subject to the stated output limits. All feasible choices are equally acceptable.

At each tick and in each lane, the absolute error of `dwell` relative to its ideal must be at most 4 root output LSBs.

At each tick and in each lane, the absolute error of `offset` relative to its ideal must be at most 4 root output LSBs.

Choose the internal graph and construction method freely. Use exact mathematical values in the specification until a stated rounding or limit. Internal representation and arithmetic may vary if all observable requirements hold. The checker tests initial samples, normal operation, boundaries and new input sequences.

## Example

Starting from initialization, use these stored words in tick order. `notch` = [0, 1, 2, 0]. The ideal targets in root output LSBs before field quantization are `dwell` = [699, 745, 810, 699], `offset` = [0, 88, 163, 0].

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
