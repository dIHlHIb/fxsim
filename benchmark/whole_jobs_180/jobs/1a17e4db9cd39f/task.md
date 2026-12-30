# Encode a three-probe pressure frame

A pneumatic test head sends three calibrated pressure readings using one shared base and three unsigned differences. Choose the field widths so every pressure can be recovered from its own frame.

## Interface

Each port must match its row in name, order within its direction, real fixed-point type, dimensions and sample period with zero offset. Keep scalars scalar and any vector one-dimensional in the listed lane order throughout the interface.

| Direction | No. | Name | Type | Dimensions | Period (s) | Unit | Legal inputs or output meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | Probe | `fixdt(1,13,8)` | 1-D vector of 3 | 0.015625 | V | each lane in [−4, 4] |
| Out | 1 | Base | `fixdt(1,15,10)` | scalar | 0.015625 | kPa | encoded minimum |
| Out | 2 | Span | `fixdt(0,15,10)` | 1-D vector of 3 | 0.015625 | kPa | encoded rise above minimum in probe order |
| Out | 3 | BaseBits | `fixdt(0,6,1)` | scalar | 0.015625 | bits | constant chosen word length |
| Out | 4 | SpanBits | `fixdt(0,6,1)` | scalar | 0.015625 | bits | constant chosen word length |

In fixdt(S,W,F), S is 1 for signed two’s complement and 0 for unsigned, W is the total number of bits and one stored count means 2^(-F) in the stated units. Use any representable input in the given domain at each tick. Bracketed intervals include both endpoints unless a parenthesis excludes one.

Return exactly one sample on each output at every input tick, beginning at time zero with no extra latency.

## Required behavior

There is no frame history. Multiply Probe lanes 1, 2 and 3 respectively by 1.25, 0.75 and −0.5 kPa/V. The exact Base target is the smallest calibrated pressure. Each exact Span target is that lane’s calibrated pressure minus the unrounded minimum. Do not reorder the lanes, including in the event of a tie.

Each frame contains one signed Base of BaseBits bits and three unsigned Span fields each of SpanBits bits. Each field has four integer bits. Use binary fixed point. The integer bit count includes the sign bit for signed fields. Fraction bits equal chosen width minus integer bits. Round each field to nearest with ties toward positive infinity, then saturate at its own limits and widen exactly to the named output in physical units.

Choose one integer width per field from 7 through 12 inclusive and report it unchanged on the corresponding width output at every tick, for the entire design.

The cost in bits is 1 × BaseBits + 3 × SpanBits, with a hard maximum of 39 inclusive.

Count only those logical fixed-point fields, including sign bits, once per occurrence in the stated record. No sharing or compression discount applies. The checker uses the constant bit counts and verifies every widened value against its prescribed encoding. Exact widening to the root containers is free. The width indicators, I/O wiring, internal signals, coefficients, state, arithmetic, explicit and implicit casts and all other implementation details have zero cost. Every feasible choice is accepted equally.

Absolute Base error must be at most 1/64 kPa. In each lane the absolute difference between Base plus the encoded Span and that lane’s calibrated pressure must be at most 3/128 kPa, on every frame.

Compute the specified real quantities exactly before any stated rounding, clipping or wrap. No other overflow or rounding may change a required result. All output stored integers must match these rules exactly, including tick zero, endpoints and subsequent history.

## Example from a fresh start

These readings are exact for every feasible allocation. The table omits the width outputs, which must still report your chosen widths.

| Tick | Probe | Base | Span |
|---|---|---|---|
| 0 | [0, 0, 0] | 0 | [0, 0, 0] |
| 1 | [2, -2, 1] | -1.5 | [4, 0, 1] |
| 2 | [-1, 2, 2] | -1.25 | [0, 2.75, 0.25] |

## Implementation

The design must build or load and simulate on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer alone, in normal mode with a fixed-step discrete solver at the port period. Use any internal architecture, design API and intermediate precision that meet the contract. The checker runs the example and additional legal histories including boundaries and changed excitation. The model must respond to arbitrary legal inputs.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
