# Orient conveyor motion for an overhead reader

An overhead reader can be mounted in four orientations and can view the belt through a mirror. Route the current displacement into the reader's two axes. The input axes point right and up. First reflect the horizontal component (replace x by −x) if mirror = 1. Then rotate the resulting vector by mount quarter turns counterclockwise in the right/up plane. One counterclockwise turn takes a rightward unit vector to an upward unit vector.

Keep both operations exact including any double negation. Only at the output saturate each component separately to [−32, 31.96875] mm/tick. The 1/32 grid requires no rounding. Both controls apply immediately and independently, with no memory.

For example, with mirror zero and motion [3,−2] on four successive ticks, mounts [0,1,2,3] give [[3,−2], [2,3], [−3,2], [−2,−3]].

All output stored integers must match the specified response exactly at every tick and in every lane.

## Interface and timing

The checker verifies the exact real binary-point fixed-point types, dimensions, names, port numbers and sample periods below at compile time and checks logged samples.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Domain or meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | motion | `fixdt(1,11,5)` | 1-D length 2 | 0.0078125 | mm/tick | [x, y], each −32 to 31.96875 |
| In | 2 | mount | `fixdt(0,2,0)` | scalar | 0.0078125 | quarter turns | 0 to 3 |
| In | 3 | mirror | `fixdt(0,2,0)` | scalar | 0.0078125 | flag | 0 or 1 |
| Out | 1 | local | `fixdt(1,11,5)` | 1-D length 2 | 0.0078125 | mm/tick | [horizontal, vertical] |

For `fixdt(s,W,F)`, s = 1 means signed two’s complement and s = 0 means unsigned. The physical value is the stored integer times 2^(−F). All stated ranges include both ends. Inputs can vary independently on any tick within their domains. Vector order follows the listed lane order. Each simulation starts afresh at time zero. Return one sample per output at each tick including tick 0, at the listed period with zero offset and no extra latency. All calculations in the requirement are exact until the specified quantization. Internal representation, rounding and overflow handling are free provided the required external behavior holds.

The model must load, compile and run from a fresh directory on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer, using only standard discrete-time functionality in those products. The checker sets a fixed-step discrete solver at the listed period, supplies external samples and logs the outputs as a Dataset. It checks the example, ordinary signals, domain boundaries and changed sequences from fresh initial conditions. The design must work for any legal sequence. Choose the internal graph and construction method freely. No other dependencies, external data, callbacks requiring extra files, interactive setup, network, hardware or code generation are available.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
