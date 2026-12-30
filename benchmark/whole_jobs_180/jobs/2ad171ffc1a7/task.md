# Interpolate a flume survey correction

Store a surveyed height correction for two adjacent spans. Fit the calibration ordinates into the available register space while keeping the interpolated correction within survey tolerance.

## Signals and timing

The table gives the complete root interface in numbered order within each direction.

| Direction and order | Name | Type | Dimensions | Period (s) | Unit | Input words, inclusive |
|---|---|---|---|---|---|---|
| In 1 | `station` | `fixdt(1,9,4)` | scalar (1) | 0.125 | m | 0 to 32 |
| Out 1 | `height` | `fixdt(1,18,12)` | scalar (1) | 0.125 | mm | — |
| Out 2 | `knots` | `fixdt(1,14,8)` | 1-D vector (3) | 0.125 | mm | — |
| Out 3 | `widths` | `fixdt(1,8,2)` | 1-D vector (3) | 0.125 | bits | — |

All ports are real signed binary fixed point. In `fixdt(1,W,F)` a W-bit two’s-complement stored word w represents w divided by 2^F. Dimensions are fixed. A vector, where present, is one-dimensional in the listed lane order. All input word combinations in the table are legal independently at every tick and in every lane.

Every port samples at the listed period with zero offset. Tick n starts at time n times the period for n = 0, 1, …, with one output sample per port on that same tick and no additional latency. Each run starts fresh at time zero in fixed-step discrete simulation with one step per tick. This calibration is memoryless. All table values and formats apply from the first tick.

## Required behavior

At stations 0, 1 and 2 m the surveyed heights in mm are respectively 805/256, 1482/256 and −501/256. Round each ordinate to its chosen format and report the three values on knots at every tick.

For the current station report the continuous piecewise linear interpolation of the **reported** ordinates on height. Include both endpoints and reproduce each reported knot exactly at its station. Use straight lines in physical units with no intermediate rounding. Every such result fits the height grid exactly.

At each legal station the absolute error against the same interpolation of the **surveyed** heights must be at most 4/256 mm inclusive. The error bound also applies at each of the three knots regardless of the current query.

## Transmission budget

Select one integer width per field. The allowed ranges in field order are a from 9 through 13, b from 9 through 13, c from 9 through 13, inclusive. Report those widths in order as the **represented values** of widths at every tick. They must be constant across ticks and runs of the same design.

The charged fields are the three stored calibration ordinates on knots in increasing station order. There is one copy of each endpoint and two copies of the middle value, one for each span. Both middle copies always have identical width and value. Charge both even if implemented with one signal.

For a charged field with carrier type fixdt(1,W,F) and chosen width w, use a signed w-bit code with F − (W − w) fractional bits. The reported carrier word is the code times 2^(W−w). The code range is −2^(w−1) through 2^(w−1)−1 inclusive. This is the required evidence of the chosen precision along with widths.

Count a + 2 × b + c bits, at most 45 inclusive. Each listed copy costs its full width even for equal values or shared calculations. Only these logical fields are charged. Exclude carrier padding, width reports, framing, all other ports, internal signals, other constants and coefficients, internal state, operators and explicit or implicit casts. All choices meeting every limit are equally acceptable.

Round a target to the nearest permitted code value, breaking exact ties toward the greater number even for negatives. Saturate at the code limits and never wrap. Apply every rule at every sample, including startup. Use exact arithmetic until a stated rounding.

## Example

For station words 0, 8, 16, 24, the surveyed curve has height words 12880, 18296, 23712, 7848. The reported curve uses the selected precision at each knot.

## Delivery

The design must run for arbitrary legal histories using only MATLAB, Simulink and Fixed-Point Designer, with no other dependencies, external files, code generation or user interaction. Choose the internal representation, graph and construction method freely. Internal rounding and overflow handling are free provided all specified results hold.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
