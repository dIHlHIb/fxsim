# Kiln draft trim

Regulate signed kiln pressure with a trim actuator whose command decays as the pressure error disappears. Large transients must leave no hidden excess command.

Start in an empty directory. Use only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1), with ordinary discrete-time Simulink functionality. The model must run unattended, with no other dependencies.

| Direction and number | Name | Type | Dimensions | Period (s) | Unit | Legal input range |
|---|---|---|---|---|---|---|
| In 1 | `demand` | `fixdt(1,16,5)` | scalar (1) | 0.5 | Pa | -8 to 8 |
| In 2 | `draft` | `fixdt(1,16,5)` | scalar (1) | 0.5 | Pa | -8 to 8 |
| Out 1 | `trim` | `fixdt(1,16,5)` | scalar (1) | 0.5 | V | — |

All ports are real, binary-point fixed point. In `fixdt(S,W,F)`, S is 1 for two’s complement and 0 for unsigned, W counts all bits including any sign and each stored integer represents that integer times 2^(-F). Input intervals include both ends and all representable values between them, independently on every lane and tick.

Use zero offset and a sample at every tick n = 0, 1, … at time n × 0.5 seconds. Run from the stated initial conditions on each fresh simulation and report each result at its specified tick with no extra delay. The checker sets the fixed discrete step to 0.5 seconds and supplies a complete input sample at each tick.

Just before tick zero the applied trim was −0.5 V. On each tick retain three quarters of the previous applied trim and add 0.5 V per Pa of current error (demand minus draft). Round this total once to the nearest 1/32 V, taking the more positive value on an exact tie, then limit to [−2.5, 2.5] V. Output that applied trim on the same tick and use it for the next update. Each stored word must match exactly.

Meet these rules for any legal sequence, including the first tick, endpoints and changes of history. Use exact real arithmetic for the specification and apply only the stated rounding and limiting there. There is no wraparound in the specification. Choose your internal graph, internal representations, rounding and overflow behavior freely subject to the external requirements.

For consecutive (demand, draft) pairs in Pa of (0.75, 0), (2, 0), (2, 0.5), (1, 1), trim in V is 0, 1, 1.5, 1.125.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
