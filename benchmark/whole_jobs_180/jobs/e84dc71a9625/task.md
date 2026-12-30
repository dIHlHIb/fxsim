# Count spacers at a foil winder

A foil winder seals a sleeve every seven spacers. Vibration can split one optical shadow into two. Qualify a new spacer only on a sample at or above 2.5 V immediately preceded by **two** samples both strictly below 2.5 V. Treat both samples before startup as 0 V. The optical history advances on every tick, even on rejected shadows.

Start with an empty sleeve. Report the number in the open sleeve **after** this tick's decision. On the seventh qualified spacer report zero and assert seal = 1 on that tick alone. Otherwise seal = 0. A partial sleeve never times out.

For example, beam in volts [0, 3, 4, 0, 0, 5] gives pocket [0, 1, 1, 1, 1, 2] and seal all zero.

All output stored integers must match the specified response exactly at every tick and in every lane.

## Interface and timing

The checker verifies the exact real binary-point fixed-point types, dimensions, names, port numbers and sample periods below at compile time and checks logged samples.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Domain or meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | beam | `fixdt(1,11,4)` | scalar | 0.125 | V | −8 to 8 |
| Out | 1 | pocket | `fixdt(0,3,0)` | scalar | 0.125 | spacers | 0 to 6 |
| Out | 2 | seal | `fixdt(0,2,0)` | scalar | 0.125 | flag | 0 or 1 |

For `fixdt(s,W,F)`, s = 1 means signed two’s complement and s = 0 means unsigned. The physical value is the stored integer times 2^(−F). All stated ranges include both ends. Inputs can vary independently on any tick within their domains. Vector order follows the listed lane order. Each simulation starts afresh at time zero. Return one sample per output at each tick including tick 0, at the listed period with zero offset and no extra latency. All calculations in the requirement are exact until the specified quantization. Internal representation, rounding and overflow handling are free provided the required external behavior holds.

The model must load, compile and run from a fresh directory on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer, using only standard discrete-time functionality in those products. The checker sets a fixed-step discrete solver at the listed period, supplies external samples and logs the outputs as a Dataset. It checks the example, ordinary signals, domain boundaries and changed sequences from fresh initial conditions. The design must work for any legal sequence. Choose the internal graph and construction method freely. No other dependencies, external data, callbacks requiring extra files, interactive setup, network, hardware or code generation are available.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
