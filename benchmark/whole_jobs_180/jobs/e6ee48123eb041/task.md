# Transfer a winding reel between hand and tension control

The reel must respect a symmetric motor limit, avoid integrator windup and track a hand control for automatic takeover.

## Interface

Each port must match its row in name, order within its direction, real fixed-point type, dimensions and sample period with zero offset. Keep scalars scalar and any vector one-dimensional in the listed lane order throughout the interface.

| Direction | No. | Name | Type | Dimensions | Period (s) | Unit | Legal inputs or output meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | SetForce | `fixdt(1,12,5)` | scalar | 0.0625 | N | [0, 20] |
| In | 2 | Force | `fixdt(1,12,5)` | scalar | 0.0625 | N | [0, 20] |
| In | 3 | Jog | `fixdt(1,12,5)` | scalar | 0.0625 | V | [−8, 8] |
| In | 4 | Hand | `fixdt(0,3,1)` | scalar | 0.0625 | logic | 0 or 1 only |
| In | 5 | Halt | `fixdt(0,3,1)` | scalar | 0.0625 | logic | 0 or 1 only |
| Out | 1 | Motor | `fixdt(1,14,7)` | scalar | 0.0625 | V | command after limits |
| Out | 2 | Trim | `fixdt(1,14,7)` | scalar | 0.0625 | V | updated integral state |

In fixdt(S,W,F), S is 1 for signed two’s complement and 0 for unsigned, W is the total number of bits and one stored count means 2^(-F) in the stated units. Use any representable input in the given domain at each tick. Bracketed intervals include both endpoints unless a parenthesis excludes one.

Return exactly one sample on each output at every input tick, beginning at time zero with no extra latency.

## Required behavior

Start with stored trim 0 V. At each tick let e be SetForce minus Force in N and p be 0.75 times e in V. A clamp retains either endpoint and clips only values outside. Use exact arithmetic throughout.

Halt equal to 1 has first priority and sets both Motor and Trim to zero. Otherwise, with Hand equal to 1, Motor is Jog clamped to [−6, 6] V and Trim is Motor minus p clamped to [−4, 4] V.

Otherwise propose the previous trim plus 0.25 times e, clamped to [−4, 4] V. Reject the proposal only if p plus that proposal is strictly above 6 V with positive e or strictly below −6 V with negative e. On rejection Trim retains the previous trim, otherwise it takes the proposal. In this mode Motor is p plus this updated Trim, clamped to [−6, 6] V.

In every mode store this tick’s Trim for the next tick. Inputs can switch modes independently on consecutive ticks.

Compute the specified real quantities exactly before any stated rounding, clipping or wrap. No other overflow or rounding may change a required result. All output stored integers must match these rules exactly, including tick zero, endpoints and subsequent history.

## Example from a fresh start

| Tick | SetForce | Force | Jog | Hand | Halt | Motor | Trim |
|---|---|---|---|---|---|---|---|
| 0 | 3 | 1 | 0 | 0 | 0 | 2 | 0.5 |
| 1 | 4 | 3 | 0 | 0 | 0 | 1.5 | 0.75 |
| 2 | 20 | 0 | 0 | 0 | 0 | 6 | 0.75 |
| 3 | 0 | 0 | 0 | 0 | 1 | 0 | 0 |

## Implementation

The design must build or load and simulate on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer alone, in normal mode with a fixed-step discrete solver at the port period. Use any internal architecture, design API and intermediate precision that meet the contract. The checker runs the example and additional legal histories including boundaries and changed excitation. The model must respond to arbitrary legal inputs.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
