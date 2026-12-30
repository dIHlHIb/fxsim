# Grout nozzle compensation

A grout dispenser needs a positive lead and a signed trim as supply head changes. One nozzle timer consumes the lead while two synchronised shutters each need a copy of the trim.

### Root Inports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `head` | `fixdt(1,13,6)` | scalar (width 1) | 0.25 | m | 0 to 12 |

### Root Outports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `lead` | `fixdt(1,18,10)` | scalar (width 1) | 0.25 | ms | decoded field on the specified grid |
| 2 | `trim` | `fixdt(1,18,10)` | scalar (width 1) | 0.25 | ms | decoded field on the specified grid |
| 3 | `leadBits` | `fixdt(0,7,1)` | scalar (width 1) | 0.25 | bits | integer 7 to 10 |
| 4 | `trimBits` | `fixdt(0,7,1)` | scalar (width 1) | 0.25 | bits | integer 6 to 9 |

## Signal contract

Use exactly the listed real, fixed-size root ports with the specified names, order, compiled types, dimensions, periods and zero offsets.

Each independent run starts at t = 0 and emits one result per port on every tick k at t = k times the listed period, including tick zero, with no extra latency.

There is no memory or startup exemption.

In `fixdt(s,w,f)`, s is 1 for signed two’s complement and 0 for unsigned, w counts all bits and each stored integer is worth 2^(-f) in the listed units. All ranges include their endpoints. Every representable input in the stated domain is legal on every tick. Use exact arithmetic for the specification. No rounding, wrap or clipping is intended except where stated. Internal structure and arithmetic are free provided the required behavior is met.

Use the following measured calibration. For each column take the straight line between its two surrounding knots in head, hitting every listed value exactly before encoding. Above the last knot hold the last row.

| Head (m) | Lead (ms) | Trim (ms) |
|---|---|---|
| 0 | 1 | −2 |
| 2 | 2.5 | −1.5 |
| 6 | 1.5 | 0 |
| 7 | 3 | −0.25 |
| 11 | 5 | −2.25 |

## Payload allocation

Choose one integer word length per row within its range and report it as the numerical value of the corresponding Bits port, constant over every tick, lane and run of this design. The data ports carry the signed field values expanded exactly into their fixed transport types. A field of W bits has I bits to the left of the binary point including the sign, and W − I fractional bits. Its two’s complement integer code ranges from −2^(W−1) through 2^(W−1) − 1 and has scale 2^(I−W). Saturate at these endpoints for values outside the range. For each target, the data port must give exactly the decoded value of the nearest representable field code, with ties toward positive infinity.

| Data | W from port | Allowed W | I | Lanes | Copies per lane | Error limit in data units |
|---|---|---|---|---|---|---|
| lead | leadBits | 7 to 10 | 4 | 1 | 1 | 32/1024 |
| trim | trimBits | 6 to 9 | 3 | 1 | 2 | 32/1024 |

Each absolute error relative to the unrounded target must be at most the listed limit on every tick and lane, including after saturation.

The total payload leadBits + 2 × trimBits must be at most 24 bits per tick. Count W for every transmitted lane and every receiver copy in the table, including sign and fractional bits, even when values or computations are shared. Only this payload is charged. Transport padding, configuration widths reported on the Bits ports, all input signals, internal signals, coefficients, states, explicit and implicit casts and all arithmetic have zero cost. The reported widths and exact decoded samples provide all evidence. Any allocation meeting every bound is acceptable. Lower costs and equal costs earn no preference.

## Check by hand

Here are input stored integers and the corresponding ideal targets expressed in units of 1/1024 of the listed output unit, before encoding. Start at tick zero and apply the same allocation as for all other runs.

| Tick | head | lead target | trim target |
|---|---|---|---|
| 0 | 0 | 1024 | -2048 |
| 1 | 192 | 2304 | -1152 |
| 2 | 400 | 1920 | -64 |
| 3 | 512 | 3584 | -768 |

## Execution

The self-contained model must build or load and simulate from a clean directory using only MATLAB, Simulink and Fixed-Point Designer (R2026b), with standard discrete-time blocks and no GUI, external files, hardware, code generation or network.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
