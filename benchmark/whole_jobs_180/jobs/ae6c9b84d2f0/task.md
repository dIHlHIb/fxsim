# Gangway twist annunciator

Two gauges report signed vertical bend on opposite edges of a boarding ramp. Drive one limited-travel pointer so the operator sees the direction of the more severe bend without nuisance motion near level.

Start in an empty directory. Use only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1), with ordinary discrete-time Simulink functionality. The model must run unattended, with no other dependencies.

| Direction and number | Name | Type | Dimensions | Period (s) | Unit | Legal input range |
|---|---|---|---|---|---|---|
| In 1 | `portBend` | `fixdt(1,16,6)` | scalar (1) | 0.25 | mm | -10 to 10 |
| In 2 | `starBend` | `fixdt(1,16,6)` | scalar (1) | 0.25 | mm | -10 to 10 |
| Out 1 | `pointer` | `fixdt(1,16,6)` | scalar (1) | 0.25 | mm | — |

All ports are real, binary-point fixed point. In `fixdt(S,W,F)`, S is 1 for two’s complement and 0 for unsigned, W counts all bits including any sign and each stored integer represents that integer times 2^(-F). Input intervals include both ends and all representable values between them, independently on every lane and tick.

Use zero offset and a sample at every tick n = 0, 1, … at time n × 0.25 seconds. Run from the stated initial conditions on each fresh simulation and report each result at its specified tick with no extra delay. The checker sets the fixed discrete step to 0.25 seconds and supplies a complete input sample at each tick.

At every tick use only the current pair. If both magnitudes are strictly below 1.25 mm, indicate zero. Otherwise indicate the signed reading of larger absolute magnitude, taking portBend whenever magnitudes tie. Limit the indication to the closed interval from −6.5 to +6.5 mm. There is no state or startup blanking. The pointer stored word must match exactly on every tick, with no rounding.

Meet these rules for any legal sequence, including the first tick, endpoints and changes of history. Use exact real arithmetic for the specification and apply only the stated rounding and limiting there. There is no wraparound in the specification. Choose your internal graph, internal representations, rounding and overflow behavior freely subject to the external requirements.

For example, for successive pairs in mm (0.5, −0.75), (−2.25, 1), (1.5, 7.75), (0, −9), the indications in mm are 0, −2.25, 6.5, −6.5.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
