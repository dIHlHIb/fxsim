# Printhead registration packet

A registration controller sends one datum and three residual corrections to the left, centre and right printheads. The receiver adds the common datum to each corresponding correction. Choose payload widths that control the resulting position error.

### Root Inports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `pilot` | `fixdt(1,13,6)` | scalar (width 1) | 0.015625 | V | −8 to 8 |
| 2 | `heads` | `fixdt(1,13,6)` | 1-D vector of length 3 | 0.015625 | V | −8 to 8 |

### Root Outports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `origin` | `fixdt(1,18,10)` | scalar (width 1) | 0.015625 | mm | decoded field on the specified grid |
| 2 | `offset` | `fixdt(1,18,10)` | 1-D vector of length 3 | 0.015625 | mm | decoded field on the specified grid |
| 3 | `originBits` | `fixdt(0,7,1)` | scalar (width 1) | 0.015625 | bits | integer 6 to 10 |
| 4 | `offsetBits` | `fixdt(0,7,1)` | scalar (width 1) | 0.015625 | bits | integer 6 to 10 |

## Signal contract

Use exactly the listed real, fixed-size root ports with the specified names, order, compiled types, dimensions, periods and zero offsets.

Each independent run starts at t = 0 and emits one result per port on every tick k at t = k times the listed period, including tick zero, with no extra latency.

This conversion has no state. Lane order is left, centre, right on every vector.

In `fixdt(s,w,f)`, s is 1 for signed two’s complement and 0 for unsigned, w counts all bits and each stored integer is worth 2^(-f) in the listed units. All ranges include their endpoints. Every representable input in the stated domain is legal on every tick. Use exact arithmetic for the specification. No rounding, wrap or clipping is intended except where stated. Internal structure and arithmetic are free provided the required behavior is met.

The ideal origin in mm equals 0.625 times pilot in volts plus 0.03125. For each head let d be its voltage minus pilot in volts. The ideal offset in mm is 0.75 times d for d at least zero, and 0.5 times d for negative d, clipped in both cases to [−7, 7] mm. Take all targets from the original inputs. The receiver adds without further rounding or saturation.

## Payload allocation

Choose one integer word length per row within its range and report it as the numerical value of the corresponding Bits port, constant over every tick, lane and run of this design. The data ports carry the signed field values expanded exactly into their fixed transport types. A field of W bits has I bits to the left of the binary point including the sign, and W − I fractional bits. Its two’s complement integer code ranges from −2^(W−1) through 2^(W−1) − 1 and has scale 2^(I−W). Saturate at these endpoints for values outside the range. For each target, the data port must give exactly the decoded value of the nearest representable field code, with ties toward positive infinity.

| Data | W from port | Allowed W | I | Lanes | Copies per lane | Error limit in data units |
|---|---|---|---|---|---|---|
| origin | originBits | 6 to 10 | 4 | 1 | 1 | 64/1024 |
| offset | offsetBits | 6 to 10 | 4 | 3 | 1 | 64/1024 |

Each absolute error relative to the unrounded target must be at most the listed limit on every tick and lane, including after saturation. For each lane, the absolute error of the sum of the two decoded fields against the sum of their two ideal targets must also be at most 96/1024 of the output unit, counting the scalar field once in each lane.

The total payload originBits + 3 × offsetBits must be at most 31 bits per tick. Count W for every transmitted lane and every receiver copy in the table, including sign and fractional bits, even when values or computations are shared. Only this payload is charged. Transport padding, configuration widths reported on the Bits ports, all input signals, internal signals, coefficients, states, explicit and implicit casts and all arithmetic have zero cost. The reported widths and exact decoded samples provide all evidence. Any allocation meeting every bound is acceptable. Lower costs and equal costs earn no preference.

## Check by hand

Here are input stored integers and the corresponding ideal targets expressed in units of 1/1024 of the listed output unit, before encoding. Start at tick zero and apply the same allocation as for all other runs.

| Tick | pilot | heads | origin target | offset target |
|---|---|---|---|---|
| 0 | 0 | [24, 32, 80] | 32 | [288, 384, 960] |
| 1 | 64 | [80, 160, 128] | 672 | [192, 1152, 768] |
| 2 | -128 | [0, 30, 384] | -1248 | [1536, 1896, 6144] |

## Execution

The self-contained model must build or load and simulate from a clean directory using only MATLAB, Simulink and Fixed-Point Designer (R2026b), with standard discrete-time blocks and no GUI, external files, hardware, code generation or network.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
