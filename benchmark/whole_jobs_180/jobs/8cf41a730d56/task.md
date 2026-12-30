# Track weighed vials through an indexing carousel

An intermittent carousel holds five positions from loading through discharge. All are empty initially. Empty positions contribute zero grams. A zero-mass load also behaves like an empty position. Handle commands as follows, in priority order.

1. A purge of 1 empties every position immediately, ignores step and mass and gives zero on every output. Purged material is scrapped.
2. Otherwise, when step is 1, discharge the old contents of position 5, advance positions 1 through 4 by one position each, and load mass into position 1, all on this tick.
3. Otherwise leave the carousel stationary and ignore mass.

Report the mass in position 3 **after** the operation, the mass discharged by stepping (zero when stationary), and the sum in all five positions after the operation. Preserve the exact mass grid throughout. For example, with steps on every tick and no purge, loads [1,2,3,4,5,6] g give inspect [0,0,1,2,3,4], release [0,0,0,0,0,1] and retained [1,3,6,10,15,20] g.

All output stored integers must match the specified response exactly at every tick and in every lane.

## Interface and timing

The checker verifies the exact real binary-point fixed-point types, dimensions, names, port numbers and sample periods below at compile time and checks logged samples.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Domain or meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | mass | `fixdt(0,12,5)` | scalar | 0.125 | g | 0 to 40 |
| In | 2 | step | `fixdt(0,2,0)` | scalar | 0.125 | flag | 0 or 1 |
| In | 3 | purge | `fixdt(0,2,0)` | scalar | 0.125 | flag | 0 or 1 |
| Out | 1 | inspect | `fixdt(0,12,5)` | scalar | 0.125 | g | reading at inspection |
| Out | 2 | release | `fixdt(0,12,5)` | scalar | 0.125 | g | mass discharged on this tick |
| Out | 3 | retained | `fixdt(0,14,5)` | scalar | 0.125 | g | total remaining after the tick |

For `fixdt(s,W,F)`, s = 1 means signed two’s complement and s = 0 means unsigned. The physical value is the stored integer times 2^(−F). All stated ranges include both ends. Inputs can vary independently on any tick within their domains. Vector order follows the listed lane order. Each simulation starts afresh at time zero. Return one sample per output at each tick including tick 0, at the listed period with zero offset and no extra latency. All calculations in the requirement are exact until the specified quantization. Internal representation, rounding and overflow handling are free provided the required external behavior holds.

The model must load, compile and run from a fresh directory on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer, using only standard discrete-time functionality in those products. The checker sets a fixed-step discrete solver at the listed period, supplies external samples and logs the outputs as a Dataset. It checks the example, ordinary signals, domain boundaries and changed sequences from fresh initial conditions. The design must work for any legal sequence. Choose the internal graph and construction method freely. No other dependencies, external data, callbacks requiring extra files, interactive setup, network, hardware or code generation are available.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
