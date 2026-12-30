# Plating bath dosing control

Drive a reversible correction pump from the deviation in a plating bath. The operator can pause dosing without losing the integral correction or clear it for a fresh bath. Reject excessive integral steps as a whole.

Start in an empty directory. Use only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1), with ordinary discrete-time Simulink functionality. The model must run unattended, with no other dependencies.

| Direction and number | Name | Type | Dimensions | Period (s) | Unit | Legal input range |
|---|---|---|---|---|---|---|
| In 1 | `target` | `fixdt(1,16,4)` | scalar (1) | 1 | g/L | 0 to 8 |
| In 2 | `reading` | `fixdt(1,16,4)` | scalar (1) | 1 | g/L | 0 to 8 |
| In 3 | `selector` | `fixdt(1,8,1)` | scalar (1) | 1 | mode | -1 to 1 |
| Out 1 | `pump` | `fixdt(1,16,6)` | scalar (1) | 1 | mL/s | — |
| Out 2 | `bias` | `fixdt(1,16,6)` | scalar (1) | 1 | mL/s | — |

All ports are real, binary-point fixed point. In `fixdt(S,W,F)`, S is 1 for two’s complement and 0 for unsigned, W counts all bits including any sign and each stored integer represents that integer times 2^(-F). Input intervals include both ends and all representable values between them, independently on every lane and tick.

Use zero offset and a sample at every tick n = 0, 1, … at time n × 1 seconds. Run from the stated initial conditions on each fresh simulation and report each result at its specified tick with no extra delay. The checker sets the fixed discrete step to 1 seconds and supplies a complete input sample at each tick.

Begin with zero bias before tick zero. At each tick, a negative selector clears bias and commands zero pump rate. A zero selector preserves bias and commands zero pump rate. With any positive selector, use current error e = target − reading in g/L. Propose adding 0.25 e to the preceding bias, with the result in mL/s. Accept the entire proposal exactly when it lies in [−3, 3] mL/s, otherwise keep the old bias. While running, command the resulting bias plus 0.5 e in mL/s, limited to [−4, 4] mL/s. This pump limit never changes bias. Report pump and resulting bias immediately in all modes. All arithmetic here is exact and both stored words must agree on every tick.

Meet these rules for any legal sequence, including the first tick, endpoints and changes of history. Use exact real arithmetic for the specification and apply only the stated rounding and limiting there. There is no wraparound in the specification. Choose your internal graph, internal representations, rounding and overflow behavior freely subject to the external requirements.

For (target, reading, selector) of (1, 0, 0.5), (2, 1, 0.5), (2, 0, 0), (0, 1, 0.5), (2, 0, −0.5), the (pump, bias) pairs are (0.75, 0.25), (1, 0.5), (0, 0.5), (−0.25, 0.25), (0, 0) in mL/s.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
