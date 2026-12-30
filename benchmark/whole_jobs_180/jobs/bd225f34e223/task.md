# Separate pump ripple into background and bursts

A pressure monitor sends a smoothed trace and its complementary transient over a limited telemetry link. Preserve the short disturbances without letting quantization dominate either trace.

## Signals and timing

The table gives the complete root interface in numbered order within each direction.

| Direction and order | Name | Type | Dimensions | Period (s) | Unit | Input words, inclusive |
|---|---|---|---|---|---|---|
| In 1 | `ripple` | `fixdt(1,12,5)` | scalar (1) | 0.015625 | kPa | -1800 to 1800 |
| Out 1 | `background` | `fixdt(1,14,7)` | scalar (1) | 0.015625 | kPa | — |
| Out 2 | `burst` | `fixdt(1,15,7)` | scalar (1) | 0.015625 | kPa | — |
| Out 3 | `firstBits` | `fixdt(1,8,2)` | scalar (1) | 0.015625 | bits | — |
| Out 4 | `secondBits` | `fixdt(1,8,2)` | scalar (1) | 0.015625 | bits | — |

All ports are real signed binary fixed point. In `fixdt(1,W,F)` a W-bit two’s-complement stored word w represents w divided by 2^F. Dimensions are fixed. A vector, where present, is one-dimensional in the listed lane order. All input word combinations in the table are legal independently at every tick and in every lane.

Every port samples at the listed period with zero offset. Tick n starts at time n times the period for n = 0, 1, …, with one output sample per port on that same tick and no additional latency. Each run starts fresh at time zero in fixed-step discrete simulation with one step per tick. All prehistory ripple readings are zero. The format is fixed from tick zero.

## Required behavior

Use pressure values in kPa. If x[n] denotes ripple at tick n, the ideal background is (x[n] + 2 x[n−1] + x[n−2]) / 4. The ideal burst is current ripple minus the **ideal** background.

Each reported trace must equal its own ideal rounded independently to the chosen field format. At every tick the sum of the two absolute deviations from their respective ideals must be at most 8/128 kPa, inclusive.

## Transmission budget

Select one integer width per field. The allowed ranges in field order are b from 9 through 13, s from 10 through 14, inclusive. Report those widths in order as the **represented values** of firstBits and secondBits respectively at every tick. They must be constant across ticks and runs of the same design.

Each transmitted sample contains one background field of width b and one burst field of width s. Charge each once.

For a charged field with carrier type fixdt(1,W,F) and chosen width w, use a signed w-bit code with F − (W − w) fractional bits. The reported carrier word is the code times 2^(W−w). The code range is −2^(w−1) through 2^(w−1)−1 inclusive. This is the required evidence of the chosen precision along with widths.

Count b + s bits, at most 24 inclusive. Each listed copy costs its full width even for equal values or shared calculations. Only these logical fields are charged. Exclude carrier padding, width reports, framing, all other ports, internal signals, other constants and coefficients, internal state, operators and explicit or implicit casts. All choices meeting every limit are equally acceptable.

Round a target to the nearest permitted code value, breaking exact ties toward the greater number even for negatives. Saturate at the code limits and never wrap. Apply every rule at every sample, including startup. Use exact arithmetic until a stated rounding.

## Example

Starting fresh with ripple words 0, 32, 64, −32, the ideal (background, burst) pairs in carrier words are (0, 0), (32, 96), (128, 128), (128, −256). Apply your formats to these ideals.

## Delivery

The design must run for arbitrary legal histories using only MATLAB, Simulink and Fixed-Point Designer, with no other dependencies, external files, code generation or user interaction. Choose the internal representation, graph and construction method freely. Internal rounding and overflow handling are free provided all specified results hold.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
