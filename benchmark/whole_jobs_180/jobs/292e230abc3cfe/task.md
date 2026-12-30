# Gate a field microphone after signal recovery

Keep an outdoor monitor muted through short bursts of good reception, and tolerate moderate fading once the microphone is live.

## Interface

Each port must match its row in name, order within its direction, real fixed-point type, dimensions and sample period with zero offset. Keep scalars scalar and any vector one-dimensional in the listed lane order throughout the interface.

| Direction | No. | Name | Type | Dimensions | Period (s) | Unit | Legal inputs or output meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | Audio | `fixdt(1,13,6)` | scalar | 0.03125 | mV | [−64, 63.984375] |
| In | 2 | Quality | `fixdt(0,10,6)` | scalar | 0.03125 | points | [0, 10] |
| In | 3 | Blank | `fixdt(0,3,1)` | scalar | 0.03125 | logic | 0 or 1 only |
| Out | 1 | Monitor | `fixdt(1,13,6)` | scalar | 0.03125 | mV | gated sample |
| Out | 2 | OpenGate | `fixdt(0,3,1)` | scalar | 0.03125 | logic | current enable flag |

In fixdt(S,W,F), S is 1 for signed two’s complement and 0 for unsigned, W is the total number of bits and one stored count means 2^(-F) in the stated units. Use any representable input in the given domain at each tick. Bracketed intervals include both endpoints unless a parenthesis excludes one.

Return exactly one sample on each output at every input tick, beginning at time zero with no extra latency.

## Required behavior

Initially the gate is closed with no good samples credited. A Blank of 1 closes the gate immediately and cancels all credit, regardless of Quality.

On unblanked ticks a closed gate opens on the third consecutive unblanked Quality of at least 5 points. A lower reading breaks the streak. An open gate stays open while unblanked Quality is at least 3.5 points and closes below 3.5. A closure requires a fresh three-sample streak to reopen.

OpenGate is 1 exactly when open after this decision. Monitor then equals this tick’s Audio, otherwise it is zero. All outputs are exact.

Compute the specified real quantities exactly before any stated rounding, clipping or wrap. No other overflow or rounding may change a required result. All output stored integers must match these rules exactly, including tick zero, endpoints and subsequent history.

## Example from a fresh start

| Tick | Audio | Quality | Blank | Monitor | OpenGate |
|---|---|---|---|---|---|
| 0 | 1 | 5 | 0 | 0 | 0 |
| 1 | -1 | 6 | 0 | 0 | 0 |
| 2 | 2 | 5 | 0 | 2 | 1 |
| 3 | 3 | 4 | 0 | 3 | 1 |

## Implementation

The design must build or load and simulate on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer alone, in normal mode with a fixed-step discrete solver at the port period. Use any internal architecture, design API and intermediate precision that meet the contract. The checker runs the example and additional legal histories including boundaries and changed excitation. The model must respond to arbitrary legal inputs.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
