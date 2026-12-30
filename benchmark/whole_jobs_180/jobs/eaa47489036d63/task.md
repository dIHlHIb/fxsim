# Separate bridge heave and twist transients

Two displacement pickups share a telemetry link. Smooth their common motion and isolate rapid changes in the twist. Allocate the two filter words in a single sample record.

## Interface

Each port must match its row in name, order within its direction, real fixed-point type, dimensions and sample period with zero offset. Keep scalars scalar and any vector one-dimensional in the listed lane order throughout the interface.

| Direction | No. | Name | Type | Dimensions | Period (s) | Unit | Legal inputs or output meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | Left | `fixdt(1,13,8)` | scalar | 0.03125 | mm | [−6, 6] |
| In | 2 | Right | `fixdt(1,13,8)` | scalar | 0.03125 | mm | [−6, 6] |
| Out | 1 | Level | `fixdt(1,16,10)` | scalar | 0.03125 | mm | encoded heave |
| Out | 2 | Kick | `fixdt(1,16,10)` | scalar | 0.03125 | mm | encoded differential motion |
| Out | 3 | LevelBits | `fixdt(0,6,1)` | scalar | 0.03125 | bits | constant chosen word length |
| Out | 4 | KickBits | `fixdt(0,6,1)` | scalar | 0.03125 | bits | constant chosen word length |

In fixdt(S,W,F), S is 1 for signed two’s complement and 0 for unsigned, W is the total number of bits and one stored count means 2^(-F) in the stated units. Use any representable input in the given domain at each tick. Bracketed intervals include both endpoints unless a parenthesis excludes one.

Return exactly one sample on each output at every input tick, beginning at time zero with no extra latency.

## Required behavior

Take both readings immediately before tick zero as zero. At each tick the exact Level target is the mean of the current and previous Left and Right readings, all four weighted equally. The exact Kick target is the change since the preceding tick in half the difference (Left minus Right). Use the raw readings for both histories.

Each sample record contains one signed Level field with four integer bits and one signed Kick field with five integer bits, using LevelBits and KickBits respectively. Use binary fixed point. The integer bit count includes the sign bit for signed fields. Fraction bits equal chosen width minus integer bits. Round each field to nearest with ties toward positive infinity, then saturate at its own limits and widen exactly to the named output in physical units.

Choose one integer width per field from 7 through 12 inclusive and report it unchanged on the corresponding width output at every tick, for the entire design.

The cost in bits is 1 × LevelBits + 1 × KickBits, with a hard maximum of 20 inclusive.

Count only those logical fixed-point fields, including sign bits, once per occurrence in the stated record. No sharing or compression discount applies. The checker uses the constant bit counts and verifies every widened value against its prescribed encoding. Exact widening to the root containers is free. The width indicators, I/O wiring, internal signals, coefficients, state, arithmetic, explicit and implicit casts and all other implementation details have zero cost. Every feasible choice is accepted equally.

At every tick the sum of absolute errors in Level and Kick relative to their exact targets must be at most 3/128 mm. This bounds either sum or difference formed by the receiver.

Compute the specified real quantities exactly before any stated rounding, clipping or wrap. No other overflow or rounding may change a required result. All output stored integers must match these rules exactly, including tick zero, endpoints and subsequent history.

## Example from a fresh start

These readings are exact for every feasible allocation. The table omits the width outputs, which must still report your chosen widths.

| Tick | Left | Right | Level | Kick |
|---|---|---|---|---|
| 0 | 1 | 1 | 0.5 | 0 |
| 1 | 3 | -1 | 1 | 2 |
| 2 | -2 | 0 | 0 | -3 |
| 3 | 0 | 0 | -0.5 | 1 |

## Implementation

The design must build or load and simulate on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer alone, in normal mode with a fixed-step discrete solver at the port period. Use any internal architecture, design API and intermediate precision that meet the contract. The checker runs the example and additional legal histories including boundaries and changed excitation. The model must respond to arbitrary legal inputs.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
