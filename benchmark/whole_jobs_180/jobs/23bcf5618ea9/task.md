# Transfer a drying damper between hand and automatic control

The recirculation damper needs a proportional plus integral controller that tracks the operator's angle in hand mode and avoids accumulating error against a stop. Positive angle retains moisture. Use error e = setRH − measured in percentage points and proportional contribution P = 3e/4 in degrees. Start with trim I = 0.

* In hand mode (automatic = 0) deliver hand and set the new trim to hand − P limited to [−4, 4], even on consecutive hand ticks.
* In automatic mode propose J = I + e/4 limited to [−4, 4]. Reject the proposal only if P + J is strictly above 5 with positive error or strictly below −5 with negative error. If rejected, retain I, otherwise take J. Deliver P plus the resulting trim, limited to [−5, 5].

Output the delivered angle and resulting trim on this tick. Carry that trim into the next tick. No further rounding is needed. For example, with setRH 52, measured 50, hand 0 and automatic 1 for three ticks, angle is [2, 2.5, 3] and trim is [0.5, 1, 1.5] degrees.

All output stored integers must match the specified response exactly at every tick and in every lane.

## Interface and timing

The checker verifies the exact real binary-point fixed-point types, dimensions, names, port numbers and sample periods below at compile time and checks logged samples.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Domain or meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | setRH | `fixdt(0,11,4)` | scalar | 0.5 | % RH | 40 to 60 |
| In | 2 | measured | `fixdt(0,11,4)` | scalar | 0.5 | % RH | 40 to 60 |
| In | 3 | hand | `fixdt(1,10,4)` | scalar | 0.5 | degrees | −5 to 5 |
| In | 4 | automatic | `fixdt(0,2,0)` | scalar | 0.5 | flag | 0 or 1 |
| Out | 1 | angle | `fixdt(1,12,6)` | scalar | 0.5 | degrees | −5 to 5 |
| Out | 2 | trim | `fixdt(1,12,6)` | scalar | 0.5 | degrees | −4 to 4 after this decision |

For `fixdt(s,W,F)`, s = 1 means signed two’s complement and s = 0 means unsigned. The physical value is the stored integer times 2^(−F). All stated ranges include both ends. Inputs can vary independently on any tick within their domains. Vector order follows the listed lane order. Each simulation starts afresh at time zero. Return one sample per output at each tick including tick 0, at the listed period with zero offset and no extra latency. All calculations in the requirement are exact until the specified quantization. Internal representation, rounding and overflow handling are free provided the required external behavior holds.

The model must load, compile and run from a fresh directory on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer, using only standard discrete-time functionality in those products. The checker sets a fixed-step discrete solver at the listed period, supplies external samples and logs the outputs as a Dataset. It checks the example, ordinary signals, domain boundaries and changed sequences from fresh initial conditions. The design must work for any legal sequence. Choose the internal graph and construction method freely. No other dependencies, external data, callbacks requiring extra files, interactive setup, network, hardware or code generation are available.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
