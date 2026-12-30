# Deflection driver telemetry

Convert the output of a current sensor into two fields of a deflection driver report. Retain the current direction while estimating heating on both sides of the sensor null.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. The model must run headlessly in discrete time without external data, extra products, hardware or code generation.

Match the following real, fixed-size root ports exactly, including direction, number, name, binary-point type, shape and period. A scalar has width one. Vectors are one-dimensional in the listed lane order. In `fixdt(s,w,f)`, s is the signed flag, w includes any sign bit and stored integer n represents n times 2^(-f) in the given unit. Signed words use two’s complement.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Allowed input words |
|---|---:|---|---|---|---:|---|---|
| In | 1 | `code` | `fixdt(0,10,0)` | scalar | 0.015625 | ADC counts | 0 to 511 |
| Out | 1 | `current` | `fixdt(1,15,8)` | scalar | 0.015625 | A | — |
| Out | 2 | `loss` | `fixdt(0,15,8)` | scalar | 0.015625 | W | — |
| Out | 3 | `ampBits` | `fixdt(0,6,0)` | scalar | 0.015625 | bits | — |
| Out | 4 | `wattBits` | `fixdt(0,6,0)` | scalar | 0.015625 | bits | — |

All intervals include both endpoints unless an inequality says otherwise. Any finite sequence of legal input words is valid, independently per tick and lane. Produce one sample at every tick k starting at time zero, with zero offset and no extra latency. Tick k is at k times the listed period. Each run starts fresh. Only the history explicitly specified below affects the first sample.

## Required behavior

At each tick let D be the integer ADC code minus 197. Ideal `current` is 5 D / 64 amperes. Ideal `loss` is D² / 2048 watts, including for negative D. Both targets use the same original code. There is no memory, rounding, clipping or wrapping in the ideals.

## Precision and frame budget

Choose the field widths for a fixed frame format. The table lists legal pairs (total bits, fractional bits). Each choice applies to all lanes of that field. Report total bits on the corresponding width output. Each width output must be a legal integer selection that stays constant across all ticks and runs of this design.

| Payload | Width output | Encoding | Choices | Copies per lane |
|---|---|---|---|---:|
| `current` | `ampBits` | two’s complement | (7, 1), (8, 2), (9, 3), (10, 4), (11, 5) | 1 |
| `loss` | `wattBits` | unsigned | (7, 1), (8, 2), (9, 3), (10, 4) | 1 |

Every payload sample must fit its selected field exactly, including range and grid, without a second rounding. A field with w total and f fractional bits uses an integer of w bits in the stated encoding times 2^(-f) in the payload unit. The wider root port carries that decoded value. The checker uses only these values and the reported widths as format evidence.

Frame cost is the sum over payloads of total bits times lane count times copies per lane. The total must be at most 18 bits per frame, with equality allowed. Count every copy even when values coincide or computation is shared. No padding or compression credit applies. The width indicators are configuration metadata outside the frame. The root containers, internal signals, coefficients, constants, state and explicit or implicit casts cost zero. Internal precision, overflow handling and rounding, including exact ties, are free subject to the stated output limits. All feasible choices are equally acceptable.

At each tick and in each lane, the absolute error of `current` relative to its ideal must be at most 19 root output LSBs.

At each tick and in each lane, the absolute error of `loss` relative to its ideal must be at most 32 root output LSBs.

Choose the internal graph and construction method freely. Use exact mathematical values in the specification until a stated rounding or limit. Internal representation and arithmetic may vary if all observable requirements hold. The checker tests initial samples, normal operation, boundaries and new input sequences.

## Example

Starting from initialization, use these stored words in tick order. `code` = [197, 205, 221, 261]. The ideal targets in root output LSBs before field quantization are `current` = [0, 160, 480, 1280], `loss` = [0, 8, 72, 512].

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
