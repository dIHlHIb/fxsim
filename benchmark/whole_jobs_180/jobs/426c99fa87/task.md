# Encode four flotation gauges for a platform survey

A floating work platform transmits four motion components instead of raw gauge heights. Its draft display is particularly sensitive to errors in common height. Select the field sizes for a single fixed-format radio frame and reproduce what the display will see.

## Interface

Match the compiled port table exactly, including names, order, real fixed-point types, dimensions and periods.

| Direction | Port | Name | Type | Dimension | Period (s) | Units | Word bounds |
|---|---|---|---|---|---|---|---|
| In | 1 | Heights | fixdt(1,11,6) | 1-D vector of 4 | 0.5 | cm | -1024 to 1023 |
| Out | 1 | Modes | fixdt(1,13,8) | 1-D vector of 4 | 0.5 | cm | -4096 to 4095 |
| Out | 2 | Playback | fixdt(1,15,8) | 1-D vector of 4 | 0.5 | cm | -16384 to 16383 |
| Out | 3 | Widths | fixdt(0,5,0) | 1-D vector of 4 | 0.5 | bits | 8 to 13 |

For fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned, W counts all bits and each stored integer word represents that integer times 2^−F in the indicated units. Bounds in the table are inclusive stored words per element. Any sequence of legal inputs is possible.

The checker runs fixed-step discrete simulation at 0.5 s with zero offset. Tick k occurs at k × 0.5 s starting with k = 0. Each run starts fresh. Return one result per output per tick including the first and last. No extra latency is permitted.

There is no prior history. Each answer depends only on the current inputs.

## Required behavior

Choose four constant integer widths in the range 8 through 13 inclusive. Widths lists them in component order every tick, unchanged across runs. Each field uses signed two’s complement with five integer bits including sign. Round each ideal component down toward negative infinity to its selected grid, a multiple of 2^(13−w) Modes words at width w. Return the results exactly on Modes.

Heights are ordered front left, front right, rear right, rear left. Call these physical values A, B, C, D in cm. The four ideal components in order are common (A+B+C+D)/4, pitch (A+B−C−D)/4, roll (A−B−C+D)/4 and twist (A−B+C−D)/4. Apply the grid rule once per component after the complete transform.

Let h, p, r, t be the four transmitted Modes values in cm. Playback must be [h+p+r+t, h+p−r−t, h−p−r+t, h−p+r−t] in cm in that order, exactly. No rounding except the component grid rule is allowed. No clipping or wrapping is allowed.

On every tick the absolute error of the common component from ideal must be at most 3 Modes words. Every Playback element must differ from its original height by at most 32 Playback words in physical units (32/256 cm). Both limits are inclusive.

The frame costs the sum of the four selected field widths. The limit is 40 bits inclusive. All four fields count independently even for zeros, shared values or implicit computation. Widths and Modes provide the evidence, with Playback verifying the decode. Exclude port containers, width metadata, other signals, coefficients, state, arithmetic and all casts including implicit ones. All feasible choices tie. The implementation and internal graph are unrestricted.

## Example

Heights and the uncompressed modal values are shown in their respective word units. Supply all actual outputs for your chosen field widths.

| tick | Heights | Ideal Modes |
| --- | --- | --- |
| 0 | [0, 0, 0, 0] | [0, 0, 0, 0] |
| 1 | [16, 8, 0, 8] | [32, 16, 16, 0] |
| 2 | [80, 72, 64, 72] | [288, 16, 16, 0] |
| 3 | [-40, -8, 0, -32] | [-80, -16, -64, 0] |

## Environment and delivery

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. Start from an empty project. The design must run unattended without external data, hardware, code generation or other dependencies.

The model must load or build, compile and simulate successfully on every run with those settings.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
