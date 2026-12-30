# Bridge deck flex recorder

Condition three vertical displacement lanes on a deck and separate common motion from bending before radio transmission. The center gauge represents twice the area of either edge gauge. The common reading is duplicated in the radio frame.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. The model must run headlessly in discrete time without external data, extra products, hardware or code generation.

Match the following real, fixed-size root ports exactly, including direction, number, name, binary-point type, shape and period. A scalar has width one. Vectors are one-dimensional in the listed lane order. In `fixdt(s,w,f)`, s is the signed flag, w includes any sign bit and stored integer n represents n times 2^(-f) in the given unit. Signed words use two’s complement.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Allowed input words |
|---|---:|---|---|---|---:|---|---|
| In | 1 | `height` | `fixdt(1,12,5)` | vector [3] | 0.0625 | mm | -384 to 384 |
| Out | 1 | `flex` | `fixdt(1,16,9)` | vector [3] | 0.0625 | mm | — |
| Out | 2 | `heave` | `fixdt(1,15,9)` | scalar | 0.0625 | mm | — |
| Out | 3 | `flexBits` | `fixdt(0,6,0)` | scalar | 0.0625 | bits | — |
| Out | 4 | `heaveBits` | `fixdt(0,6,0)` | scalar | 0.0625 | bits | — |

All intervals include both endpoints unless an inequality says otherwise. Any finite sequence of legal input words is valid, independently per tick and lane. Produce one sample at every tick k starting at time zero, with zero offset and no extra latency. Tick k is at k times the listed period. Each run starts fresh. Only the history explicitly specified below affects the first sample.

## Required behavior

The lane order is left, center, right. For each lane define H at tick k as one quarter of the sum of the present height, twice the preceding height and the height two ticks ago. Every height before tick zero is zero.

The ideal `heave` is (H_left + 2 H_center + H_right) / 4. The three ideal `flex` values are the respective H values minus that same ideal heave. Compute the targets without intermediate rounding, clipping or wrapping. The frame carries one copy of each flex lane and two copies of the same heave value.

## Precision and frame budget

Choose the field widths for a fixed frame format. The table lists legal pairs (total bits, fractional bits). Each choice applies to all lanes of that field. Report total bits on the corresponding width output. Each width output must be a legal integer selection that stays constant across all ticks and runs of this design.

| Payload | Width output | Encoding | Choices | Copies per lane |
|---|---|---|---|---:|
| `flex` | `flexBits` | two’s complement | (7, 1), (8, 2), (9, 3), (10, 4) | 1 |
| `heave` | `heaveBits` | two’s complement | (6, 1), (7, 2), (8, 3), (9, 4) | 2 |

Every payload sample must fit its selected field exactly, including range and grid, without a second rounding. A field with w total and f fractional bits uses an integer of w bits in the stated encoding times 2^(-f) in the payload unit. The wider root port carries that decoded value. The checker uses only these values and the reported widths as format evidence.

Frame cost is the sum over payloads of total bits times lane count times copies per lane. The total must be at most 44 bits per frame, with equality allowed. Count every copy even when values coincide or computation is shared. No padding or compression credit applies. The width indicators are configuration metadata outside the frame. The root containers, internal signals, coefficients, constants, state and explicit or implicit casts cost zero. Internal precision, overflow handling and rounding, including exact ties, are free subject to the stated output limits. All feasible choices are equally acceptable.

At each tick and in each lane, the absolute error of `flex` relative to its ideal must be at most 32 root output LSBs.

At each tick and in each lane, the absolute error of `heave` relative to its ideal must be at most 64 root output LSBs.

Choose the internal graph and construction method freely. Use exact mathematical values in the specification until a stated rounding or limit. Internal representation and arithmetic may vary if all observable requirements hold. The checker tests initial samples, normal operation, boundaries and new input sequences.

## Example

Starting from initialization, use these stored words in tick order. `height` = [[0, 0, 0], [16, 16, 16], [32, 32, -32], [0, 0, 0]]. The ideal targets in root output LSBs before field quantization are `flex` = [[0, 0, 0], [0, 0, 0], [64, 64, -192], [128, 128, -384]], `heave` = [0, 64, 192, 192].

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
