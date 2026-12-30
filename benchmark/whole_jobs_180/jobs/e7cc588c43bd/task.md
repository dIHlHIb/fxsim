# Open-mic interlock

Keep the studio microphone muted after an overload until the operator asks to reopen it at a safe background level. Preserve permission through moderate noise.

Start in an empty directory. Use only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1), with ordinary discrete-time Simulink functionality. The model must run unattended, with no other dependencies.

| Direction and number | Name | Type | Dimensions | Period (s) | Unit | Legal input range |
|---|---|---|---|---|---|---|
| In 1 | `noise` | `fixdt(0,12,5)` | scalar (1) | 0.03125 | mV | 0 to 10 |
| In 2 | `arm` | `fixdt(0,8,1)` | scalar (1) | 0.03125 | request | 0 to 1 |
| Out 1 | `permit` | `fixdt(0,8,2)` | scalar (1) | 0.03125 | permission | — |

All ports are real, binary-point fixed point. In `fixdt(S,W,F)`, S is 1 for two’s complement and 0 for unsigned, W counts all bits including any sign and each stored integer represents that integer times 2^(-F). Input intervals include both ends and all representable values between them, independently on every lane and tick.

Use zero offset and a sample at every tick n = 0, 1, … at time n × 0.03125 seconds. Run from the stated initial conditions on each fresh simulation and report each result at its specified tick with no extra delay. The checker sets the fixed discrete step to 0.03125 seconds and supplies a complete input sample at each tick.

Permission starts at 0 (muted) just before tick zero. On the current tick, noise of 7 mV or more always forces permission to 0. At noise of 3 mV or less, a strictly positive arm sets permission to 1 (open). In all other situations keep the preceding permission. Arm is a level and may remain asserted. Report the updated permit immediately, including on tick zero. The exact stored word for physical 0 or 1 is required, with no rounding.

Meet these rules for any legal sequence, including the first tick, endpoints and changes of history. Use exact real arithmetic for the specification and apply only the stated rounding and limiting there. There is no wraparound in the specification. Choose your internal graph, internal representations, rounding and overflow behavior freely subject to the external requirements.

For (noise, arm) of (5, 0), (2, 1), (4, 0), (8, 0), (2, 0), (2.5, 0.5), permit is 0, 1, 1, 0, 0, 1.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
