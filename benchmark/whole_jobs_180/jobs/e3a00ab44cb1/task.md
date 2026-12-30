# Calibrate a three-axis load platform

Three coupled strain bridges must drive a compact force record. The transverse axis is especially sensitive to quantization. Allocate the available wire bits across axes while preserving compensated loads.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Start from an empty directory. Use real discrete-time signals, with no external files, GUI steps, hardware, network or code generation.

Each direction starts at port 1. Dimensions are scalar or one-dimensional as marked. In `fixdt(s,W,F)`, s is 1 for signed two’s complement or 0 for unsigned, W is the total bit count and F is the number of fractional bits. A stored integer word w represents w × 2^(−F) in the stated units. All input intervals below are inclusive stored words, independently legal per tick and per lane.

| Direction | Port | Name | Type | Dimensions | Period (s) | Units | Legal input words |
|---|---|---|---|---|---|---|---|
| In | 1 | `bridge` | `fixdt(1,11,0)` | vector (3) | 0.0078125 | sensor counts | -1024 to 1023 |
| In | 2 | `thermal` | `fixdt(1,7,0)` | scalar (1) | 0.0078125 | compensation counts | -32 to 31 |
| Out | 1 | `forceCode` | `fixdt(1,15,0)` | vector (3) | 0.0078125 | signed code | — |
| Out | 2 | `wordBits` | `fixdt(0,5,0)` | vector (3) | 0.0078125 | bits | — |

## Required behavior

Match every root name, order, fixed-point type, dimension and sample period in the table, with zero offset. At tick n starting at zero, read the current inputs at time n × 0.0078125 seconds and emit one sample per output at that same time, with no additional latency. Return every lane in the listed order at every tick, including tick zero and the last tick. The design must run from a fresh start under fixed-step discrete simulation at the stated period and work on new legal sequences.

Each run starts independently. Use the initialization below for any history. No other prior inputs are available. The internal graph, construction method and internal arithmetic are open. Unless a tolerance is stated, every output must match its specified stored integer exactly. Treat the defining arithmetic as exact until the stated rounding or limiting step. No wraparound or other overflow error is allowed.

Call the three current bridge counts a, b, c in order and the thermal count h. The ideal force vector in newtons before limiting is [3a − b + 2h, 2b + c − h, a − b + 5c + h] divided by 256. Clip the three components independently to closed ranges [−14, 14], [−11, 11] and [−26, 26] N respectively. Use these clipped values as the targets in the same lane order, with no state.

Use three signed forceCode fields with I = [5, 5, 6] respectively. Report the corresponding widths [X, Y, Z] on wordBits. Both X and Y are in [7, 12] and Z is in [8, 13]. Choose each transmitted word length W as a fixed integer for the design and report it on every tick, identically across all runs. For a field with I integer bits (including any sign bit), F = W − I is the number of fractional bits. The root code ports are wider integer containers. Their values must be in the chosen W-bit range, using sign extension for signed fields and zero extension for unsigned fields.

Cost X + Y + Z + 15 must be at most 48 bits per frame, counting the three force fields and three declarations. Each width declaration occupies five bits per frame. Count payload bits including signs once per stated physical copy and per lane, even for zeros or shared calculations. There is no further sharing discount. This is a wire budget only. Input signals, extra container bits, internal signals, coefficients, states, implicit or explicit casts and all other implementation resources have zero charge. The width and code outputs are the evidence. Equality with the budget is allowed.

For each target in physical units, multiply by 2^F, round to the nearest integer with exact ties to the even integer, then saturate to the chosen word range. Report this integer exactly on the corresponding code port. A signed field spans −2^(W−1) through 2^(W−1)−1 and an unsigned field spans 0 through 2^W−1. Decode a code by dividing it by 2^F. There is no other rounding.

Let x, y and z be the three decoded errors relative to the clipped targets, expressed in units of 1/256 N. The weighted squared error x² + 4y² + z² must be at most 36. Meet this limit at every tick for all legal inputs, including startup. Any allocation satisfying all requirements is acceptable. There is no ranking among feasible choices.

## Example

The inputs are stored words from one fresh run. The last column shows exact targets in units of 1/256 N before encoding. The transmitted codes depend on your allocation. Brackets group vector lanes.

| Tick | Inputs | Ideal targets (forceCode) |
|---|---|---|
| 0 | [0, 0, 0], 0 | [0, 0, 0] |
| 1 | [64, -16, 32], 0 | [208, 0, 240] |
| 2 | [-14, 7, 16], 0 | [-49, 30, 59] |
| 3 | [17, 26, -4], 0 | [25, 48, -29] |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
