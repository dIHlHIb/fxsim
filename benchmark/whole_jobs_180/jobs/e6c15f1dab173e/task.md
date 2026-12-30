# Fit eight stitching recipes in a binder memory

A bookbinder reads one of eight stored recipe pairs each cycle. Cancel needle drift and use the time left in a 12.5 ms stitch window. One bit of a 160-bit store is reserved for the machine.

## Interface

Each port must match its row in name, order within its direction, real fixed-point type, dimensions and sample period with zero offset. Keep scalars scalar and any vector one-dimensional in the listed lane order throughout the interface.

| Direction | No. | Name | Type | Dimensions | Period (s) | Unit | Legal inputs or output meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | Recipe | `fixdt(0,5,1)` | scalar | 0.5 | index | integers 0 through 7 only |
| Out | 1 | Shift | `fixdt(1,14,10)` | scalar | 0.5 | mm | encoded needle correction |
| Out | 2 | Dwell | `fixdt(0,15,10)` | scalar | 0.5 | ms | encoded dwell time |
| Out | 3 | ShiftBits | `fixdt(0,6,1)` | scalar | 0.5 | bits | constant chosen word length |
| Out | 4 | TimeBits | `fixdt(0,6,1)` | scalar | 0.5 | bits | constant chosen word length |

In fixdt(S,W,F), S is 1 for signed two’s complement and 0 for unsigned, W is the total number of bits and one stored count means 2^(-F) in the stated units. Use any representable input in the given domain at each tick. Bracketed intervals include both endpoints unless a parenthesis excludes one.

Return exactly one sample on each output at every input tick, beginning at time zero with no extra latency.

## Required behavior

Read the current Recipe directly with no history or interpolation. In index order 0 through 7 the measured drift counts are [0, −256, 128, 4, −98, 66, −767, 513] at 1/256 mm per count. The overhead counts are [384, 768, 256, 8, 260, 1573, 223, 899] at 1/256 ms per count. Ideal Shift is the negative of the drift. Ideal Dwell is 12.5 ms minus the overhead.

All eight entries use the same format. Each contains a signed Shift of ShiftBits bits with three integer bits and an unsigned Dwell of TimeBits bits with four integer bits. Use binary fixed point. The integer bit count includes the sign bit for signed fields. Fraction bits equal chosen width minus integer bits. Round each field to nearest with ties toward positive infinity, then saturate at its own limits and widen exactly to the named output in physical units.

Choose one integer width per field from 7 through 12 inclusive and report it unchanged on the corresponding width output at every tick, for the entire design.

The cost in bits is 8 × ShiftBits + 8 × TimeBits, with a hard maximum of 159 inclusive.

Count only those logical fixed-point fields, including sign bits, once per occurrence in the stated record. No sharing or compression discount applies. The checker uses the constant bit counts and verifies every widened value against its prescribed encoding. Exact widening to the root containers is free. The width indicators, I/O wiring, internal signals, coefficients, state, arithmetic, explicit and implicit casts and all other implementation details have zero cost. Every feasible choice is accepted equally.

For every recipe, absolute error relative to the ideal Shift must be at most 1/128 mm and absolute error relative to the ideal Dwell at most 1/64 ms.

Compute the specified real quantities exactly before any stated rounding, clipping or wrap. No other overflow or rounding may change a required result. All output stored integers must match these rules exactly, including tick zero, endpoints and subsequent history.

## Example from a fresh start

These readings are exact for every feasible allocation. The table omits the width outputs, which must still report your chosen widths.

| Tick | Recipe | Shift | Dwell |
|---|---|---|---|
| 0 | 0 | 0 | 11 |
| 1 | 2 | -0.5 | 11.5 |
| 2 | 1 | 1 | 9.5 |

## Implementation

The design must build or load and simulate on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer alone, in normal mode with a fixed-step discrete solver at the port period. Use any internal architecture, design API and intermediate precision that meet the contract. The checker runs the example and additional legal histories including boundaries and changed excitation. The model must respond to arbitrary legal inputs.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
