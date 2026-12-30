# Regulate a film scanner lamp

Model the current regulator and optical response of a scanner lamp as its efficiency changes. The regulator has access to a quantized light meter.

## Interface

Each port must match its row in name, order within its direction, real fixed-point type, dimensions and sample period with zero offset. Keep scalars scalar and any vector one-dimensional in the listed lane order throughout the interface.

| Direction | No. | Name | Type | Dimensions | Period (s) | Unit | Legal inputs or output meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | Efficacy | `fixdt(0,11,7)` | scalar | 0.5 | lx/mA | [0, 4] |
| In | 2 | Goal | `fixdt(0,11,7)` | scalar | 0.5 | lx | [0, 8] |
| Out | 1 | Drive | `fixdt(0,7,5)` | scalar | 0.5 | mA | applied current |
| Out | 2 | Light | `fixdt(0,11,6)` | scalar | 0.5 | lx | meter reading |

In fixdt(S,W,F), S is 1 for signed two’s complement and 0 for unsigned, W is the total number of bits and one stored count means 2^(-F) in the stated units. Use any representable input in the given domain at each tick. Bracketed intervals include both endpoints unless a parenthesis excludes one.

Return exactly one sample on each output at every input tick, beginning at time zero with no extra latency.

## Required behavior

Drive starts at 1 mA. At each tick the meter reports Light equal to current Efficacy times current Drive, rounded to the nearest 1/64 lx.

Increase the next tick’s Drive by 1/8 mA per lux of current Goal minus reported Light. Round the resulting current to the nearest 1/32 mA and clamp it to [0, 3.96875] mA. Use this applied value as the entire stored current. Both roundings send halfway cases toward positive infinity.

Compute the specified real quantities exactly before any stated rounding, clipping or wrap. No other overflow or rounding may change a required result. All output stored integers must match these rules exactly, including tick zero, endpoints and subsequent history.

## Example from a fresh start

| Tick | Efficacy | Goal | Drive | Light |
|---|---|---|---|---|
| 0 | 2 | 4 | 1 | 2 |
| 1 | 2 | 2 | 1.25 | 2.5 |
| 2 | 0 | 1 | 1.1875 | 0 |

## Implementation

The design must build or load and simulate on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer alone, in normal mode with a fixed-step discrete solver at the port period. Use any internal architecture, design API and intermediate precision that meet the contract. The checker runs the example and additional legal histories including boundaries and changed excitation. The model must respond to arbitrary legal inputs.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
