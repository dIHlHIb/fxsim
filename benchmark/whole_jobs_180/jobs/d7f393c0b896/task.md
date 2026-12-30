# Set the foil steering trim

A laminator uses a measured lateral displacement to select one of six actuator trims. Preserve a commissioning chart with nonmonotone magnitudes and suppress trim outside the calibrated range.

## Signals and timing

The table gives the complete root interface in numbered order within each direction.

| Direction and order | Name | Type | Dimensions | Period (s) | Unit | Input words, inclusive |
|---|---|---|---|---|---|---|
| In 1 | `shift` | `fixdt(1,11,5)` | scalar (1) | 0.125 | mm | -1024 to 1023 |
| Out 1 | `trim` | `fixdt(1,12,3)` | scalar (1) | 0.125 | mA | — |

All ports are real signed binary fixed point. In `fixdt(1,W,F)` a W-bit two’s-complement stored word w represents w divided by 2^F. Dimensions are fixed. A vector, where present, is one-dimensional in the listed lane order. All input word combinations in the table are legal independently at every tick and in every lane.

Every port samples at the listed period with zero offset. Tick n starts at time n times the period for n = 0, 1, …, with one output sample per port on that same tick and no additional latency. Each run starts fresh at time zero in fixed-step discrete simulation with one step per tick. Use the current measurement only.

## Required behavior

Use the absolute value of the shift stored word, including for the most negative code. Read the trim magnitude in stored words from this chart. Both ends of every interval are included.

| Magnitude of shift word | Trim magnitude |
|---|---|
| 0–5 | 92 |
| 6–21 | 67 |
| 22–37 | 103 |
| 38–68 | 49 |
| 69–104 | 73 |
| 105–191 | 33 |
| 192 and above | 0 |

The trim has the sign of shift. Zero shift selects positive trim.

Every output stored word must agree exactly on every tick, including startup and endpoints. Use exact integer arithmetic in the specification, with no wrap or implicit rounding.

## Example

This short run starts fresh. All entries except the tick are stored words.

| Tick | shift | trim |
|---|---|---|
| 0 | 3 | 92 |
| 1 | 25 | 103 |
| 2 | -69 | -73 |
| 3 | 160 | 33 |
| 4 | 210 | 0 |

## Delivery

The design must run for arbitrary legal histories using only MATLAB, Simulink and Fixed-Point Designer, with no other dependencies, external files, code generation or user interaction. Choose the internal representation, graph and construction method freely. Internal rounding and overflow handling are free provided all specified results hold.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
