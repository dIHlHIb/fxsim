# Focus slide encoder

Three lens stations need the same compact position command from a unipolar dial. Choose the signed field width while preserving focus accuracy over the full stroke.

### Root Inports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `dial` | `fixdt(1,13,6)` | scalar (width 1) | 0.125 | V | 0 to 24 |

### Root Outports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `travel` | `fixdt(1,18,10)` | scalar (width 1) | 0.125 | mm | decoded field on the specified grid |
| 2 | `travelBits` | `fixdt(0,7,1)` | scalar (width 1) | 0.125 | bits | integer 6 to 10 |

## Signal contract

Use exactly the listed real, fixed-size root ports with the specified names, order, compiled types, dimensions, periods and zero offsets.

Each independent run starts at t = 0 and emits one result per port on every tick k at t = k times the listed period, including tick zero, with no extra latency.

There is no state. Each tick converts only the current dial value.

In `fixdt(s,w,f)`, s is 1 for signed two’s complement and 0 for unsigned, w counts all bits and each stored integer is worth 2^(-f) in the listed units. All ranges include their endpoints. Every representable input in the stated domain is legal on every tick. Use exact arithmetic for the specification. No rounding, wrap or clipping is intended except where stated. Internal structure and arithmetic are free provided the required behavior is met.

The ideal travel in millimetres is 0.375 times the dial reading in volts minus 4.5, clipped to the mechanical stroke [−4, 4] mm before field encoding.

## Payload allocation

Choose one integer word length per row within its range and report it as the numerical value of the corresponding Bits port, constant over every tick, lane and run of this design. The data ports carry the signed field values expanded exactly into their fixed transport types. A field of W bits has I bits to the left of the binary point including the sign, and W − I fractional bits. Its two’s complement integer code ranges from −2^(W−1) through 2^(W−1) − 1 and has scale 2^(I−W). Saturate at these endpoints for values outside the range. For each target, the data port must give exactly the decoded value of the nearest representable field code, with ties toward positive infinity.

| Data | W from port | Allowed W | I | Lanes | Copies per lane | Error limit in data units |
|---|---|---|---|---|---|---|
| travel | travelBits | 6 to 10 | 4 | 1 | 3 | 32/1024 |

Each absolute error relative to the unrounded target must be at most the listed limit on every tick and lane, including after saturation.

The total payload 3 × travelBits must be at most 27 bits per tick. Count W for every transmitted lane and every receiver copy in the table, including sign and fractional bits, even when values or computations are shared. Only this payload is charged. Transport padding, configuration widths reported on the Bits ports, all input signals, internal signals, coefficients, states, explicit and implicit casts and all arithmetic have zero cost. The reported widths and exact decoded samples provide all evidence. Any allocation meeting every bound is acceptable. Lower costs and equal costs earn no preference.

## Check by hand

Here are input stored integers and the corresponding ideal targets expressed in units of 1/1024 of the listed output unit, before encoding. Start at tick zero and apply the same allocation as for all other runs.

| Tick | dial | travel target |
|---|---|---|
| 0 | 448 | -1920 |
| 1 | 768 | 0 |
| 2 | 1024 | 1536 |

## Execution

The self-contained model must build or load and simulate from a clean directory using only MATLAB, Simulink and Fixed-Point Designer (R2026b), with standard discrete-time blocks and no GUI, external files, hardware, code generation or network.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
