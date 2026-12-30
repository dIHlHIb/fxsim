# Regulate a screw feeder under changing load

Build the closed loop for a reversible feeder, including the simulated shaft. The target is a damped speed response with a hard drive limit. At time zero the shaft and its previous speed are both zero. At tick k report the current speed v and the new drive u. Express all quantities numerically in the port units.

The drive requested by the regulator is twice (demand − v) minus half the increase in speed since the preceding tick. Limit this request to [−2, 2] to obtain u. It is exactly representable. The shaft's next speed is v + (u − drag)/4, limited to [−7, 7], then rounded **down** to the grid of 1/32 rev/s. Feed this quantized speed back. Each update consumes the current tick's drag, including when the drive is limited.

For example, at constant demand 2 and zero drag for four ticks, speed is [0, 0.5, 1, 1.4375] rev/s and drive is [2, 2, 1.75, 0.90625].

All output stored integers must match the specified response exactly at every tick and in every lane.

## Interface and timing

The checker verifies the exact real binary-point fixed-point types, dimensions, names, port numbers and sample periods below at compile time and checks logged samples.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Domain or meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | demand | `fixdt(1,11,5)` | scalar | 0.0625 | rev/s | −6 to 6 |
| In | 2 | drag | `fixdt(1,10,5)` | scalar | 0.0625 | drive units | −1 to 1 |
| Out | 1 | speed | `fixdt(1,12,5)` | scalar | 0.0625 | rev/s | shaft speed at tick start |
| Out | 2 | drive | `fixdt(1,13,6)` | scalar | 0.0625 | drive units | −2 to 2 |

For `fixdt(s,W,F)`, s = 1 means signed two’s complement and s = 0 means unsigned. The physical value is the stored integer times 2^(−F). All stated ranges include both ends. Inputs can vary independently on any tick within their domains. Vector order follows the listed lane order. Each simulation starts afresh at time zero. Return one sample per output at each tick including tick 0, at the listed period with zero offset and no extra latency. All calculations in the requirement are exact until the specified quantization. Internal representation, rounding and overflow handling are free provided the required external behavior holds.

The model must load, compile and run from a fresh directory on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer, using only standard discrete-time functionality in those products. The checker sets a fixed-step discrete solver at the listed period, supplies external samples and logs the outputs as a Dataset. It checks the example, ordinary signals, domain boundaries and changed sequences from fresh initial conditions. The design must work for any legal sequence. Choose the internal graph and construction method freely. No other dependencies, external data, callbacks requiring extra files, interactive setup, network, hardware or code generation are available.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
