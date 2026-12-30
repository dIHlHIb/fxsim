# Assign a refrigerated load to a feeder

Route one indivisible cold-store load per tick. A zero request means idle. For a positive request, the east feeder must have at least 1.5 kW left after taking the load. The west feeder needs at least 2.25 kW left. Do not pool capacity. If neither qualifies, stay idle. If both qualify, use the one with less capacity **above its own reserve** after taking the load. On equality prefer east. If only one qualifies, use that one.

Report the route and the selected feeder's full remaining capacity (including its reserve). Report zero spare when idle. All arithmetic on these values is exact. There is no persistence across ticks.

For example, [east, west, request] in kW of [[10,20,5], [4,10,6], [1,1,2], [8,8,0]] gives routes [1,2,0,0] and spare [5,4,0,0] kW.

All output stored integers must match the specified response exactly at every tick and in every lane.

## Interface and timing

The checker verifies the exact real binary-point fixed-point types, dimensions, names, port numbers and sample periods below at compile time and checks logged samples.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Domain or meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | east | `fixdt(0,12,5)` | scalar | 1 | kW | 0 to 80 available |
| In | 2 | west | `fixdt(0,12,5)` | scalar | 1 | kW | 0 to 80 available |
| In | 3 | request | `fixdt(0,12,5)` | scalar | 1 | kW | 0 to 80 |
| Out | 1 | route | `fixdt(0,3,0)` | scalar | 1 | code | 0 idle, 1 east, 2 west |
| Out | 2 | spare | `fixdt(0,12,5)` | scalar | 1 | kW | headroom after allocation |

For `fixdt(s,W,F)`, s = 1 means signed two’s complement and s = 0 means unsigned. The physical value is the stored integer times 2^(−F). All stated ranges include both ends. Inputs can vary independently on any tick within their domains. Vector order follows the listed lane order. Each simulation starts afresh at time zero. Return one sample per output at each tick including tick 0, at the listed period with zero offset and no extra latency. All calculations in the requirement are exact until the specified quantization. Internal representation, rounding and overflow handling are free provided the required external behavior holds.

The model must load, compile and run from a fresh directory on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer, using only standard discrete-time functionality in those products. The checker sets a fixed-step discrete solver at the listed period, supplies external samples and logs the outputs as a Dataset. It checks the example, ordinary signals, domain boundaries and changed sequences from fresh initial conditions. The design must work for any legal sequence. Choose the internal graph and construction method freely. No other dependencies, external data, callbacks requiring extra files, interactive setup, network, hardware or code generation are available.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
