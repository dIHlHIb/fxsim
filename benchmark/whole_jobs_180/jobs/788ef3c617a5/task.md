# Tile inspection transport

Align a tile surface inspection with the downstream sorting gate on an intermittently moving conveyor. Also show the grade currently in the middle pocket for the operator.

Start in an empty directory. Use only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1), with ordinary discrete-time Simulink functionality. The model must run unattended, with no other dependencies.

| Direction and number | Name | Type | Dimensions | Period (s) | Unit | Legal input range |
|---|---|---|---|---|---|---|
| In 1 | `pit` | `fixdt(0,16,5)` | scalar (1) | 0.125 | mm | 0 to 8 |
| In 2 | `indexer` | `fixdt(1,8,1)` | scalar (1) | 0.125 | motion | -1 to 1 |
| Out 1 | `discharge` | `fixdt(0,8,1)` | scalar (1) | 0.125 | grade | — |
| Out 2 | `preview` | `fixdt(0,8,1)` | scalar (1) | 0.125 | grade | — |

All ports are real, binary-point fixed point. In `fixdt(S,W,F)`, S is 1 for two’s complement and 0 for unsigned, W counts all bits including any sign and each stored integer represents that integer times 2^(-F). Input intervals include both ends and all representable values between them, independently on every lane and tick.

Use zero offset and a sample at every tick n = 0, 1, … at time n × 0.125 seconds. Run from the stated initial conditions on each fresh simulation and report each result at its specified tick with no extra delay. The checker sets the fixed discrete step to 0.125 seconds and supplies a complete input sample at each tick.

There are three ordered pockets, entrance, middle and exit. All start with grade 0. On every positive indexer tick, discharge the old exit grade, transfer old middle to exit, move old entrance to middle and insert the new grade at entrance, all on this tick. A new tile has grade 2 for pit ≥ 4.5 mm, grade 1 for 2 ≤ pit < 4.5 mm, otherwise 0. With zero indexer, hold all pockets and discharge 0. With negative indexer, empty all three pockets to grade 0 immediately and discharge 0. Ignore pit on nonmoving and clearing ticks. Report discharge as just defined and preview as the middle grade after this tick’s operation, even when stationary. Grades are exact integers, with no rounding. Both stored words must match exactly.

Meet these rules for any legal sequence, including the first tick, endpoints and changes of history. Use exact real arithmetic for the specification and apply only the stated rounding and limiting there. There is no wraparound in the specification. Choose your internal graph, internal representations, rounding and overflow behavior freely subject to the external requirements.

For (pit, indexer) of (2.5, 1), (0, 0.5), (5.5, 0.5), (0, 1), (0, 0), (0, 1), (0, 0.5), discharge is 0, 0, 0, 1, 0, 0, 2 and preview is 0, 1, 0, 2, 2, 0, 0.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
