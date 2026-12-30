# Spectrometer frame encoding

Fit three simultaneous optical powers into a frame that a receiver can read at two resolutions. A monitor uses just the weighted common level. The full receiver recovers each band using its own detail field.

Start in an empty directory. Use only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1), with ordinary discrete-time Simulink functionality. The model must run unattended, with no other dependencies.

| Direction and number | Name | Type | Dimensions | Period (s) | Unit | Legal input range |
|---|---|---|---|---|---|---|
| In 1 | `bands` | `fixdt(0,16,8)` | 1-D vector of length 3 | 0.0625 | mW | 0 to 3.5 |
| Out 1 | `level` | `fixdt(0,6,3)` or `fixdt(0,7,4)` or `fixdt(0,8,5)` or `fixdt(0,9,6)` | scalar (1) | 0.0625 | mW | — |
| Out 2 | `detail` | `fixdt(1,8,4)` or `fixdt(1,9,5)` or `fixdt(1,10,6)` | 1-D vector of length 3 | 0.0625 | mW | — |

All ports are real, binary-point fixed point. In `fixdt(S,W,F)`, S is 1 for two’s complement and 0 for unsigned, W counts all bits including any sign and each stored integer represents that integer times 2^(-F). Input intervals include both ends and all representable values between them, independently on every lane and tick.

Use zero offset and a sample at every tick n = 0, 1, … at time n × 0.0625 seconds. Run from the stated initial conditions on each fresh simulation and report each result at its specified tick with no extra delay. The checker sets the fixed discrete step to 0.0625 seconds and supplies a complete input sample at each tick.

For current bands [a, b, c] the ideal common level is (a + 2b + c)/4 in mW. At each tick, level must have absolute error at most 1/32 mW relative to that ideal. The receiver reconstructs lane j by adding the actual transmitted level to the actual transmitted detail in lane j, exactly in physical units. Each reconstruction must differ from the corresponding original band by at most 1/64 mW on that tick. There is no separate target for detail. Preserve lane order and use no previous samples or startup transient.

Choose exactly one listed type per output for the whole design, common to every lane of that port. W denotes the compiled output word length in bits. The frame contains level once and all three detail lanes once. Require W(level) + 3 W(detail) ≤ 37 bits per frame. This is a packed external storage budget. Each retained scalar costs W bits including the sign if present. Each copy and each lane counts separately even if values or computations are shared. Count the final port format after any implicit casts. Inputs, internal signals, coefficients, casts themselves, state, arithmetic, padding and metadata cost zero. Only the compiled root formats and recorded words are used as evidence. Any implementation and any rounding, including either tie direction, is acceptable if all error and cost bounds hold. Equality passes and there is no ranking among passing choices.

Meet these rules for any legal sequence, including the first tick, endpoints and changes of history. Use exact real arithmetic for the specification and apply only the stated rounding and limiting there. There is no wraparound in the specification. Choose your internal graph, internal representations, rounding and overflow behavior freely subject to the external requirements.

For input vectors [0, 0, 0], [1, 2, 3], [3, 1, 0], [0.5, 0.5, 0.5] mW the ideal levels in mW are 0, 2, 1.25, 0.5. The reconstruction targets are the input vectors themselves.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
