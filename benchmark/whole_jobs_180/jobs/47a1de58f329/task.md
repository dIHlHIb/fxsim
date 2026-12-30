# Allocate a three-channel crop scanner record

A crop scanner converts simultaneous red, green and blue powers to a brightness channel and two signed spectral differences. Input lanes are R, G, B in that order. For each pixel independently the linear targets in mW are

* Y = (R + 2G + B) / 4
* U = (R − B) / 2
* V = (R + B − 2G) / 4

Keep the three output positions in Y, U, V order. The brightness field is recorded twice for redundancy.

## Interface and timing

Use exactly these real root ports in the listed order, with the indicated names, compiled types and dimensions. Every port has one sample at zero and one at every stated period thereafter, with no extra samples. Each run starts fresh at tick 0. Apply the requirements at every tick, including the first, using that tick's inputs with zero additional latency.

| Direction | Number | Name | Data type | Dimensions | Period (s) | Unit | Range or meaning |
|---|---:|---|---|---|---:|---|---|
| Inport | 1 | `light` | `fixdt(0,9,5)` | 1-D vector (3) | 0.00390625 | mW | 0 to 15.96875 per lane |
| Outport | 1 | `channels` | `fixdt(1,14,7)` | 1-D vector (3) | 0.00390625 | mW | decoded values in Y, U, V order |
| Outport | 2 | `bits` | `fixdt(0,5,0)` | 1-D vector (3) | 0.00390625 | bits | 6 to 12 per lane in Y, U, V order |

In `fixdt(s,w,f)`, the w-bit stored integer is unsigned for s=0 and two's complement for s=1. Multiply it by 2 to the power −f for the signal value. Ranges include both ends and cover every representable input in between. Input sequences may change arbitrarily each tick. Vector positions, where present, are numbered from 1.

Choose three word lengths A, Bc and C from 6 to 12 bits for Y, U and V respectively. Each has 5 integer bits, including the sign for signed channels, and the remaining bits are fractional. Y is unsigned, U and V are signed two’s complement. Report [A, Bc, C] in bits. Hold each chosen width fixed across all ticks and runs and return it on every tick.

The record contains two copies of Y and one each of U and V. The cost 2A + Bc + C must be at most 36 bits per pixel. Count every payload occurrence in that formula, including sign bits where present, even for identical data or shared computations.

Quantize each target to its own grid by rounding to nearest with exact halves toward positive infinity, including negative ties. Return the three grid values exactly in the wider channels port. No wrapping, saturation or offset is permitted. Per pixel the absolute errors against the linear targets must be at most 1/32 mW for Y, 1/16 mW for U and 1/16 mW for V.

The budget covers payload bits only. Exclude the width indicators, test port padding, inputs, framing and all internal signals, coefficients, state, operations and explicit or implicit casts. Use only the declared fields as evidence. The checker verifies the widths and every resulting stored word. Any feasible allocation is accepted, with no preference among ties.

## Example from a fresh start

Input [2, 2, 2] mW gives [2, 0, 0] mW. The next input [4, 2, 4] mW gives [3, 0, 1] mW.

## Delivery

Start from an empty directory. Use MATLAB, Simulink and Fixed-Point Designer R2026b only, with ordinary discrete-time operation. The checker runs a fixed-step discrete solver at 0.00390625 s. Choose your internal architecture, numeric formats, rounding and overflow behavior freely wherever they preserve the required external behavior. The model must run unattended and accept new legal input sequences.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
