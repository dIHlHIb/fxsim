# Seal a packet of washers

An indexing feeder weighs one candidate washer every tick. Group the accepted washers in packets of five and command the sealer on the arrival that completes a packet.

Start in an empty directory. Use only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1), with ordinary discrete-time Simulink functionality. The model must run unattended, with no other dependencies.

| Direction and number | Name | Type | Dimensions | Period (s) | Unit | Legal input range |
|---|---|---|---|---|---|---|
| In 1 | `mass` | `fixdt(0,12,4)` | scalar (1) | 0.0625 | g | 0 to 8 |
| Out 1 | `seal` | `fixdt(0,8,1)` | scalar (1) | 0.0625 | request | — |
| Out 2 | `loose` | `fixdt(0,8,1)` | scalar (1) | 0.0625 | washers | — |

All ports are real, binary-point fixed point. In `fixdt(S,W,F)`, S is 1 for two’s complement and 0 for unsigned, W counts all bits including any sign and each stored integer represents that integer times 2^(-F). Input intervals include both ends and all representable values between them, independently on every lane and tick.

Use zero offset and a sample at every tick n = 0, 1, … at time n × 0.0625 seconds. Run from the stated initial conditions on each fresh simulation and report each result at its specified tick with no extra delay. The checker sets the fixed discrete step to 0.0625 seconds and supplies a complete input sample at each tick.

There are already two loose accepted washers before tick zero. Accept a washer exactly when its mass is at least 3.5 g. Repeated equal readings represent distinct candidates. A rejected candidate leaves the count unchanged. On each tick that reaches five accepted washers in the open packet, output seal = 1 and begin the next packet with no loose washers. Otherwise output seal = 0. Output loose after processing the candidate and any sealing at that same tick. Values are exact physical integers, with no rounding. Require exact stored words for both outputs.

Meet these rules for any legal sequence, including the first tick, endpoints and changes of history. Use exact real arithmetic for the specification and apply only the stated rounding and limiting there. There is no wraparound in the specification. Choose your internal graph, internal representations, rounding and overflow behavior freely subject to the external requirements.

For masses 0, 5, 5, 0, 5, 2 g the seal values are 0, 0, 0, 0, 1, 0 and the loose counts are 2, 3, 4, 4, 0, 0.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
