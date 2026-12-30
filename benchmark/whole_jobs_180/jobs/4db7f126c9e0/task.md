# Fit the wind speed report into a radio frame

A rooftop anemometer sends one wind-speed field each report. Calibrate the current pulse rate to speed in m/s by multiplying by 13/8 and subtracting 1.5. Clip that result to [0, 30] m/s before encoding. Each report is independent.

## Interface and timing

Use exactly these real root ports in the listed order, with the indicated names, compiled types and dimensions. Every port has one sample at zero and one at every stated period thereafter, with no extra samples. Each run starts fresh at tick 0. Apply the requirements at every tick, including the first, using that tick's inputs with zero additional latency.

| Direction | Number | Name | Data type | Dimensions | Period (s) | Unit | Range or meaning |
|---|---:|---|---|---|---:|---|---|
| Inport | 1 | `pulseRate` | `fixdt(0,10,5)` | scalar (1) | 0.5 | Hz | 0 to 31.96875 |
| Outport | 1 | `speedCode` | `fixdt(0,13,0)` | scalar (1) | 0.5 | integer | zero-extended payload |
| Outport | 2 | `speedBits` | `fixdt(0,5,0)` | scalar (1) | 0.5 | bits | 6 to 11 |

In `fixdt(s,w,f)`, the w-bit stored integer is unsigned for s=0 and two's complement for s=1. Multiply it by 2 to the power −f for the signal value. Ranges include both ends and cover every representable input in between. Input sequences may change arbitrarily each tick. Vector positions, where present, are numbered from 1.

Choose one unsigned fixed-point word length W from 6 through 11 bits, with 5 integer bits and W − 5 fractional bits. Expose W as speedBits. Hold each chosen width fixed across all ticks and runs and return it on every tick.

A report costs W bits and must cost at most 10 bits. Count every payload occurrence in that formula, including sign bits where present, even for identical data or shared computations.

Multiply the clipped speed by 2 to the power (W − 5) and round to the nearest integer, breaking halves toward positive infinity. Return that exact integer in speedCode with zero extension. Decode by dividing the code by the same power of two. No wrap or further clipping is allowed. Require absolute decoded speed error at most 1/32 m/s relative to the clipped calibration at every sample.

The budget covers payload bits only. Exclude the width indicators, test port padding, inputs, framing and all internal signals, coefficients, state, operations and explicit or implicit casts. Use only the declared fields as evidence. The checker verifies the widths and every resulting stored word. Any feasible allocation is accepted, with no preference among ties.

## Example from a fresh start

Pulse rates 0, 4 and 8 Hz must decode to 0, 5 and 11.5 m/s respectively for any feasible format.

## Delivery

Start from an empty directory. Use MATLAB, Simulink and Fixed-Point Designer R2026b only, with ordinary discrete-time operation. The checker runs a fixed-step discrete solver at 0.5 s. Choose your internal architecture, numeric formats, rounding and overflow behavior freely wherever they preserve the required external behavior. The model must run unattended and accept new legal input sequences.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
