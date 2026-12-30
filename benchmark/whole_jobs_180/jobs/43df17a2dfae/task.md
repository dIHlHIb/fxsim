# Coating dryer recipe

Generate an air speed and a signed heater correction from the coating mass and fractional humidity. The dryer accepts a single narrow recipe record at each update.

Start in an empty directory. Use only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1), with ordinary discrete-time Simulink functionality. The model must run unattended, with no other dependencies.

| Direction and number | Name | Type | Dimensions | Period (s) | Unit | Legal input range |
|---|---|---|---|---|---|---|
| In 1 | `coat` | `fixdt(0,12,6)` | scalar (1) | 2 | g/m² | 0 to 3 |
| In 2 | `humidity` | `fixdt(0,12,6)` | scalar (1) | 2 | fraction | 0 to 1 |
| Out 1 | `air` | `fixdt(0,7,4)` or `fixdt(0,8,5)` or `fixdt(0,9,6)` | scalar (1) | 2 | m/s | — |
| Out 2 | `heat` | `fixdt(1,8,5)` or `fixdt(1,9,6)` or `fixdt(1,10,7)` | scalar (1) | 2 | °C | — |

All ports are real, binary-point fixed point. In `fixdt(S,W,F)`, S is 1 for two’s complement and 0 for unsigned, W counts all bits including any sign and each stored integer represents that integer times 2^(-F). Input intervals include both ends and all representable values between them, independently on every lane and tick.

Use zero offset and a sample at every tick n = 0, 1, … at time n × 2 seconds. Run from the stated initial conditions on each fresh simulation and report each result at its specified tick with no extra delay. The checker sets the fixed discrete step to 2 seconds and supplies a complete input sample at each tick.

Use the current readings only, with no initial memory. Columns correspond to coat = 0, 1, 3 g/m² in that order. For air the row at humidity 0 is [1, 3, 4] m/s and the row at humidity 1 is [2, 2, 6] m/s. For heat the row at humidity 0 is [−3, 1, 0] °C and the row at humidity 1 is [1, −1, 2] °C. The ideals at this tick are the bilinear interpolants in the enclosing rectangle using physical distances along both axes. Use the listed values at knots and linear interpolation on an edge. At each sample absolute error must be at most 1/64 m/s for air and 1/128 °C for heat.

Choose exactly one listed type per output for the whole design, common to every lane of that port. W denotes the compiled output word length in bits. Require W(air) + W(heat) ≤ 18 bits per tick with one copy of each field. This is a packed external storage budget. Each retained scalar costs W bits including the sign if present. Each copy and each lane counts separately even if values or computations are shared. Count the final port format after any implicit casts. Inputs, internal signals, coefficients, casts themselves, state, arithmetic, padding and metadata cost zero. Only the compiled root formats and recorded words are used as evidence. Any implementation and any rounding, including either tie direction, is acceptable if all error and cost bounds hold. Equality passes and there is no ranking among passing choices.

Meet these rules for any legal sequence, including the first tick, endpoints and changes of history. Use exact real arithmetic for the specification and apply only the stated rounding and limiting there. There is no wraparound in the specification. Choose your internal graph, internal representations, rounding and overflow behavior freely subject to the external requirements.

For (coat, humidity) equal to (0, 0), (1, 0), (0, 1), (0.5, 0.5), the ideal (air, heat) pairs are (1, −3), (3, 1), (2, 1), (2, −0.5) in the port units.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
