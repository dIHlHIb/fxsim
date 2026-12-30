# Scale a bidirectional load pin

Configure the gain and result registers of a force display. Split a limited number of bits between calibration and readout without exceeding the permitted force error.

## Signals and timing

The table gives the complete root interface in numbered order within each direction.

| Direction and order | Name | Type | Dimensions | Period (s) | Unit | Input words, inclusive |
|---|---|---|---|---|---|---|
| In 1 | `bridge` | `fixdt(1,12,5)` | scalar (1) | 0.25 | mV | -1000 to 1000 |
| Out 1 | `force` | `fixdt(1,15,8)` | scalar (1) | 0.25 | N | — |
| Out 2 | `gainUsed` | `fixdt(1,13,11)` | scalar (1) | 0.25 | N/mV | — |
| Out 3 | `firstBits` | `fixdt(1,8,2)` | scalar (1) | 0.25 | bits | — |
| Out 4 | `secondBits` | `fixdt(1,8,2)` | scalar (1) | 0.25 | bits | — |

All ports are real signed binary fixed point. In `fixdt(1,W,F)` a W-bit two’s-complement stored word w represents w divided by 2^F. Dimensions are fixed. A vector, where present, is one-dimensional in the listed lane order. All input word combinations in the table are legal independently at every tick and in every lane.

Every port samples at the listed period with zero offset. Tick n starts at time n times the period for n = 0, 1, …, with one output sample per port on that same tick and no additional latency. Each run starts fresh at time zero in fixed-step discrete simulation with one step per tick. No history is used. Both selected formats apply from tick zero.

## Required behavior

The nominal gain is exactly 2819/2048 N/mV. Report it rounded to the selected gain format on gainUsed. Report the current bridge voltage multiplied by that reported gain and rounded to the result format on force. Both results must follow the specified rounding exactly.

The absolute difference between reported force and bridge voltage times the **nominal** gain must never exceed 8/256 N. Equality is allowed.

## Transmission budget

Select one integer width per field. The allowed ranges in field order are g from 8 through 13, y from 9 through 14, inclusive. Report those widths in order as the **represented values** of firstBits and secondBits respectively at every tick. They must be constant across ticks and runs of the same design.

Charge one gain register of width g, exposed on gainUsed, and one result register of width y, exposed on force. The gain register is charged once even though its readback is continuous.

For a charged field with carrier type fixdt(1,W,F) and chosen width w, use a signed w-bit code with F − (W − w) fractional bits. The reported carrier word is the code times 2^(W−w). The code range is −2^(w−1) through 2^(w−1)−1 inclusive. This is the required evidence of the chosen precision along with widths.

Count g + y bits, at most 24 inclusive. Each listed copy costs its full width even for equal values or shared calculations. Only these logical fields are charged. Exclude carrier padding, width reports, framing, all other ports, internal signals, other constants and coefficients, internal state, operators and explicit or implicit casts. All choices meeting every limit are equally acceptable.

Round a target to the nearest permitted code value, breaking exact ties toward the greater number even for negatives. Saturate at the code limits and never wrap. Apply every rule at every sample, including startup. Use exact arithmetic until a stated rounding.

## Example

For bridge words 0, 128, 256 and 384, the nominal forces in force carrier words are 0, 1409.5, 2819 and 4228.5. The required register words depend on both selected formats.

## Delivery

The design must run for arbitrary legal histories using only MATLAB, Simulink and Fixed-Point Designer, with no other dependencies, external files, code generation or user interaction. Choose the internal representation, graph and construction method freely. Internal rounding and overflow handling are free provided all specified results hold.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
