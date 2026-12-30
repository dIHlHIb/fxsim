# Spindle impact envelopes

Produce three stable impact indicators from a three-axis velocity pickup. Ignore the vibration floor on new impacts but retain a fading indication of earlier ones.

Start in an empty directory. Use only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1), with ordinary discrete-time Simulink functionality. The model must run unattended, with no other dependencies.

| Direction and number | Name | Type | Dimensions | Period (s) | Unit | Legal input range |
|---|---|---|---|---|---|---|
| In 1 | `vibration` | `fixdt(1,16,5)` | 1-D vector of length 3 | 0.015625 | mm/s | -8 to 8 |
| Out 1 | `impact` | `fixdt(1,16,5)` | 1-D vector of length 3 | 0.015625 | mm/s | — |

All ports are real, binary-point fixed point. In `fixdt(S,W,F)`, S is 1 for two’s complement and 0 for unsigned, W counts all bits including any sign and each stored integer represents that integer times 2^(-F). Input intervals include both ends and all representable values between them, independently on every lane and tick.

Use zero offset and a sample at every tick n = 0, 1, … at time n × 0.015625 seconds. Run from the stated initial conditions on each fresh simulation and report each result at its specified tick with no extra delay. The checker sets the fixed discrete step to 0.015625 seconds and supplies a complete input sample at each tick.

Process each axis in its original lane independently. Before tick zero both velocity and indication are zero on each lane. At tick n the new impact magnitude is the absolute difference between current and preceding velocity, reduced by 0.375 mm/s with a lower limit of zero. The retained indication is 75% of the preceding reported impact rounded down to a multiple of 1/32 mm/s. Report the larger of the new and retained values now. Require exact stored words, with no other limiting or rounding.

Meet these rules for any legal sequence, including the first tick, endpoints and changes of history. Use exact real arithmetic for the specification and apply only the stated rounding and limiting there. There is no wraparound in the specification. Choose your internal graph, internal representations, rounding and overflow behavior freely subject to the external requirements.

For successive vibration vectors [0, 0, 0], [1.375, 0, −0.875], [1.375, 0, −0.875], [1.375, 0, −0.875], impact gives [0, 0, 0], [1, 0, 0.5], [0.75, 0, 0.375], [0.5625, 0, 0.28125] in mm/s.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
