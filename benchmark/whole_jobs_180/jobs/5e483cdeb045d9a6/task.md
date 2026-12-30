# Hydrophone range normalization

Normalize simultaneous samples from three hydrophones into a common signed pressure format. The front end can change range on any tick but the downstream packet layout must remain fixed.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. The model must run headlessly in discrete time without external data, extra products, hardware or code generation.

Match the following real, fixed-size root ports exactly, including direction, number, name, binary-point type, shape and period. A scalar has width one. Vectors are one-dimensional in the listed lane order. In `fixdt(s,w,f)`, s is the signed flag, w includes any sign bit and stored integer n represents n times 2^(-f) in the given unit. Signed words use two’s complement.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Allowed input words |
|---|---:|---|---|---|---:|---|---|
| In | 1 | `samples` | `fixdt(1,10,0)` | vector [3] | 0.00390625 | counts | -200 to 200 |
| In | 2 | `span` | `fixdt(0,3,0)` | scalar | 0.00390625 | range code | 0 to 1 |
| Out | 1 | `pressure` | `fixdt(1,15,8)` | vector [3] | 0.00390625 | Pa | — |
| Out | 2 | `laneBits` | `fixdt(0,6,0)` | scalar | 0.00390625 | bits | — |

All intervals include both endpoints unless an inequality says otherwise. Any finite sequence of legal input words is valid, independently per tick and lane. Produce one sample at every tick k starting at time zero, with zero offset and no extra latency. Tick k is at k times the listed period. Each run starts fresh. Only the history explicitly specified below affects the first sample.

## Required behavior

The input and output lane order is bow, port, starboard. The range code applies to all three samples on its own tick. For `span` = 0 the ideal pressure in each lane is the signed count times 3/50 Pa. For `span` = 1 it is the signed count times 13/100 Pa. These rational calibration constants are exact for judging error. There is no history and no clipping, rounding or wrapping in the target. Preserve each lane’s sign and position subject to the error bound.

## Precision and frame budget

Choose the field widths for a fixed frame format. The table lists legal pairs (total bits, fractional bits). Each choice applies to all lanes of that field. Report total bits on the corresponding width output. Each width output must be a legal integer selection that stays constant across all ticks and runs of this design.

| Payload | Width output | Encoding | Choices | Copies per lane |
|---|---|---|---|---:|
| `pressure` | `laneBits` | two’s complement | (7, 1), (8, 2), (9, 3), (10, 4), (11, 5) | 1 |

Every payload sample must fit its selected field exactly, including range and grid, without a second rounding. A field with w total and f fractional bits uses an integer of w bits in the stated encoding times 2^(-f) in the payload unit. The wider root port carries that decoded value. The checker uses only these values and the reported widths as format evidence.

Frame cost is the sum over payloads of total bits times lane count times copies per lane. The total must be at most 30 bits per frame, with equality allowed. Count every copy even when values coincide or computation is shared. No padding or compression credit applies. The width indicators are configuration metadata outside the frame. The root containers, internal signals, coefficients, constants, state and explicit or implicit casts cost zero. Internal precision, overflow handling and rounding, including exact ties, are free subject to the stated output limits. All feasible choices are equally acceptable.

At each tick and in each lane, the absolute error of `pressure` relative to its ideal must be at most 17 root output LSBs.

Choose the internal graph and construction method freely. Use exact mathematical values in the specification until a stated rounding or limit. Internal representation and arithmetic may vary if all observable requirements hold. The checker tests initial samples, normal operation, boundaries and new input sequences.

## Example

Starting from initialization, use these stored words in tick order. `samples` = [[1, 3, 5], [3, 7, 9], [0, 5, 1], [9, 0, 3]], `span` = [0, 0, 0, 0]. The ideal targets in root output LSBs before field quantization are `pressure` = [[384/25, 1152/25, 384/5], [1152/25, 2688/25, 3456/25], [0, 384/5, 384/25], [3456/25, 0, 1152/25]].

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
