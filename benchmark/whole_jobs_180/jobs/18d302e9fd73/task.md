# Wind tunnel mast correction

Select the calibrated pressure offset associated with the current wind direction around an asymmetric support mast. The rear sector spans the angular seam.

Start in an empty directory. Use only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1), with ordinary discrete-time Simulink functionality. The model must run unattended, with no other dependencies.

| Direction and number | Name | Type | Dimensions | Period (s) | Unit | Legal input range |
|---|---|---|---|---|---|---|
| In 1 | `bearing` | `fixdt(1,16,4)` | scalar (1) | 0.5 | degrees | -180 to 180 |
| Out 1 | `offset` | `fixdt(1,12,3)` | scalar (1) | 0.5 | Pa | — |

All ports are real, binary-point fixed point. In `fixdt(S,W,F)`, S is 1 for two’s complement and 0 for unsigned, W counts all bits including any sign and each stored integer represents that integer times 2^(-F). Input intervals include both ends and all representable values between them, independently on every lane and tick.

Use zero offset and a sample at every tick n = 0, 1, … at time n × 0.5 seconds. Run from the stated initial conditions on each fresh simulation and report each result at its specified tick with no extra delay. The checker sets the fixed discrete step to 0.5 seconds and supplies a complete input sample at each tick.

Use the following calibration in degrees and Pa. Read every pair as (inclusive lower bearing, offset) and keep that offset up to but excluding the next lower bearing. The last sector includes +180°. The pairs in ascending order are (−180, −1), (−135, 2.25), (−50, 1.25), (−15, −2.5), (22.5, 0), (82.5, 3.625), (152.5, −1). Return the offset itself for the current bearing with no history, interpolation or rounding. Its stored word must be exact at every tick.

Meet these rules for any legal sequence, including the first tick, endpoints and changes of history. Use exact real arithmetic for the specification and apply only the stated rounding and limiting there. There is no wraparound in the specification. Choose your internal graph, internal representations, rounding and overflow behavior freely subject to the external requirements.

Bearings −160, −100, 0, 100, 170 degrees give offsets −1, 2.25, −2.5, 3.625, −1 Pa respectively.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
