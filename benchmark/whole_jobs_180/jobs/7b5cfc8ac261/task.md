# Encode one complete dye batch

Convert two independent mix dials into fractions for three metering pumps. The pump link has a fixed payload budget and cannot tolerate missing or excess total volume.

## Signals and timing

The table gives the complete root interface in numbered order within each direction.

| Direction and order | Name | Type | Dimensions | Period (s) | Unit | Input words, inclusive |
|---|---|---|---|---|---|---|
| In 1 | `dials` | `fixdt(1,13,10)` | 1-D vector (2) | 0.0625 | fraction | 0 to 1024 |
| Out 1 | `shares` | `fixdt(1,15,12)` | 1-D vector (3) | 0.0625 | batch fraction | — |
| Out 2 | `widths` | `fixdt(1,8,2)` | 1-D vector (3) | 0.0625 | bits | — |

All ports are real signed binary fixed point. In `fixdt(1,W,F)` a W-bit two’s-complement stored word w represents w divided by 2^F. Dimensions are fixed. A vector, where present, is one-dimensional in the listed lane order. All input word combinations in the table are legal independently at every tick and in every lane.

Every port samples at the listed period with zero offset. Tick n starts at time n times the period for n = 0, 1, …, with one output sample per port on that same tick and no additional latency. Each run starts fresh at time zero in fixed-step discrete simulation with one step per tick. Each tick describes a new batch with no carry, diffusion or previous error. Widths apply from tick zero.

## Required behavior

Let A and B be the represented values in dials lanes 1 and 2. The ideal fractions in pump order are 5A/8, 5B/16, and the balance 1 − 5A/8 − 5B/16.

Return three fractions on shares in that order. Each must lie in [0, 1] and be within 8/4096 of its ideal, inclusive. They must sum to exactly 1 on every tick, equivalent to a sum of 4096 stored words. There is no preference among valid allocations.

## Transmission budget

Select one integer width per field. The allowed ranges in field order are u from 9 through 14, v from 9 through 14, r from 9 through 14, inclusive. Report those widths in order as the **represented values** of widths at every tick. They must be constant across ticks and runs of the same design.

Each dosing frame contains the three share fields in lane order. Charge one copy of each lane.

For a charged field with carrier type fixdt(1,W,F) and chosen width w, use a signed w-bit code with F − (W − w) fractional bits. The reported carrier word is the code times 2^(W−w). The code range is −2^(w−1) through 2^(w−1)−1 inclusive. This is the required evidence of the chosen precision along with widths.

Count u + v + r bits, at most 37 inclusive. Each listed copy costs its full width even for equal values or shared calculations. Only these logical fields are charged. Exclude carrier padding, width reports, framing, all other ports, internal signals, other constants and coefficients, internal state, operators and explicit or implicit casts. All choices meeting every limit are equally acceptable.

Any rounding or joint allocation is allowed, including either direction on a tie, provided every word is on its grid and all range, error and exact total constraints hold at every tick. Do not wrap. Use exact, unrounded ideals when calculating errors.

## Example

For dial word pairs (0, 0), (256, 256), (512, 0), (1024, 512), the ideal share triples in carrier words are (0, 0, 4096), (640, 320, 3136), (1280, 0, 2816), (2560, 640, 896).

## Delivery

The design must run for arbitrary legal histories using only MATLAB, Simulink and Fixed-Point Designer, with no other dependencies, external files, code generation or user interaction. Choose the internal representation, graph and construction method freely. Internal rounding and overflow handling are free provided all specified results hold.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
