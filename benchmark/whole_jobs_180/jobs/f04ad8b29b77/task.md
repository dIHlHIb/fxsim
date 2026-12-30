# Rail deflection logger

A test track logger retains a smooth rail deflection record and a separate measure of rapid motion. Fit both into the record space while retaining small transients.

Start in an empty directory. Use only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1), with ordinary discrete-time Simulink functionality. The model must run unattended, with no other dependencies.

| Direction and number | Name | Type | Dimensions | Period (s) | Unit | Legal input range |
|---|---|---|---|---|---|---|
| In 1 | `bend` | `fixdt(1,16,9)` | scalar (1) | 0.125 | mm | -6 to 6 |
| Out 1 | `trend` | `fixdt(1,9,5)` or `fixdt(1,10,6)` or `fixdt(1,11,7)` | scalar (1) | 0.125 | mm | — |
| Out 2 | `swing` | `fixdt(1,8,3)` or `fixdt(1,9,4)` or `fixdt(1,10,5)` | scalar (1) | 0.125 | mm | — |

All ports are real, binary-point fixed point. In `fixdt(S,W,F)`, S is 1 for two’s complement and 0 for unsigned, W counts all bits including any sign and each stored integer represents that integer times 2^(-F). Input intervals include both ends and all representable values between them, independently on every lane and tick.

Use zero offset and a sample at every tick n = 0, 1, … at time n × 0.125 seconds. Run from the stated initial conditions on each fresh simulation and report each result at its specified tick with no extra delay. The checker sets the fixed discrete step to 0.125 seconds and supplies a complete input sample at each tick.

Treat all bend samples before tick zero as zero mm. At tick n, trend should represent the mean of the two most recent adjacent-pair means, one ending now and one ending at n−1. Swing (port swing) should represent the signed change from n−2 to now. Use the original samples for both ideals. At every tick absolute error must be at most 1/128 mm on trend and 1/32 mm on swing.

Choose exactly one listed type per output for the whole design, common to every lane of that port. W denotes the compiled output word length in bits. There are two copies of trend and one copy of swing per tick. Require 2 W(trend) + W(swing) ≤ 30 bits per tick. This is a packed external storage budget. Each retained scalar costs W bits including the sign if present. Each copy and each lane counts separately even if values or computations are shared. Count the final port format after any implicit casts. Inputs, internal signals, coefficients, casts themselves, state, arithmetic, padding and metadata cost zero. Only the compiled root formats and recorded words are used as evidence. Any implementation and any rounding, including either tie direction, is acceptable if all error and cost bounds hold. Equality passes and there is no ranking among passing choices.

Meet these rules for any legal sequence, including the first tick, endpoints and changes of history. Use exact real arithmetic for the specification and apply only the stated rounding and limiting there. There is no wraparound in the specification. Choose your internal graph, internal representations, rounding and overflow behavior freely subject to the external requirements.

For bends 0, 0, 1 mm, the ideal trends are 0, 0, 0.25 mm and the ideal swings are 0, 0, 1 mm.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
