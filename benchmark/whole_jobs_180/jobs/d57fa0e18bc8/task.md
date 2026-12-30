# Suspension load transmitter

Encode a signed load reading in a triplicated telemetry record. The pickup and the live tare channel drift together. Respect the distinct compression and tension ratings.

Start in an empty directory. Use only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1), with ordinary discrete-time Simulink functionality. The model must run unattended, with no other dependencies.

| Direction and number | Name | Type | Dimensions | Period (s) | Unit | Legal input range |
|---|---|---|---|---|---|---|
| In 1 | `pickup` | `fixdt(1,16,8)` | scalar (1) | 0.25 | mV | -8 to 8 |
| In 2 | `tare` | `fixdt(1,16,8)` | scalar (1) | 0.25 | mV | -2 to 2 |
| Out 1 | `loadCell` | `fixdt(1,8,5)` or `fixdt(1,9,6)` or `fixdt(1,10,7)` or `fixdt(1,11,8)` | scalar (1) | 0.25 | kN | — |

All ports are real, binary-point fixed point. In `fixdt(S,W,F)`, S is 1 for two’s complement and 0 for unsigned, W counts all bits including any sign and each stored integer represents that integer times 2^(-F). Input intervals include both ends and all representable values between them, independently on every lane and tick.

Use zero offset and a sample at every tick n = 0, 1, … at time n × 0.25 seconds. Run from the stated initial conditions on each fresh simulation and report each result at its specified tick with no extra delay. The checker sets the fixed discrete step to 0.25 seconds and supplies a complete input sample at each tick.

For each simultaneous pair subtract tare from pickup in mV. The ideal is 0.25 kN plus 0.3125 kN per mV of that difference, limited after the conversion to [−2, 2.75] kN. Output the current load on that tick with no state or initialization transient. Require an absolute error of at most 1/128 kN relative to the limited ideal at every tick.

Choose exactly one listed type per output for the whole design, common to every lane of that port. W denotes the compiled output word length in bits. The transmitter keeps three copies of the load field. Require 3 W(loadCell) ≤ 30 bits per tick. This is a packed external storage budget. Each retained scalar costs W bits including the sign if present. Each copy and each lane counts separately even if values or computations are shared. Count the final port format after any implicit casts. Inputs, internal signals, coefficients, casts themselves, state, arithmetic, padding and metadata cost zero. Only the compiled root formats and recorded words are used as evidence. Any implementation and any rounding, including either tie direction, is acceptable if all error and cost bounds hold. Equality passes and there is no ranking among passing choices.

Meet these rules for any legal sequence, including the first tick, endpoints and changes of history. Use exact real arithmetic for the specification and apply only the stated rounding and limiting there. There is no wraparound in the specification. Choose your internal graph, internal representations, rounding and overflow behavior freely subject to the external requirements.

For successive (pickup, tare) pairs of (0, 0), (4, 0), (−4, 0), (2, 1) in mV, the ideal readings in kN are 0.25, 1.5, −1 and 0.5625.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
