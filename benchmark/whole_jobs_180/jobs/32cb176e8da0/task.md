# Record joint steps on a rail inspection trolley

A rail inspection trolley suppresses wheel chatter but must also flag a developing joint step. For every tick form two targets from the most recent four raw displacement readings including the current reading. The level target is their arithmetic mean. The swing target is the current reading minus the oldest of the four. Fill all history before tick 0 with zeros. Transmit both targets in a single fixed-size record.

## Interface and timing

Use exactly these real root ports in the listed order, with the indicated names, compiled types and dimensions. Every port has one sample at zero and one at every stated period thereafter, with no extra samples. Each run starts fresh at tick 0. Apply the requirements at every tick, including the first, using that tick's inputs with zero additional latency.

| Direction | Number | Name | Data type | Dimensions | Period (s) | Unit | Range or meaning |
|---|---:|---|---|---|---:|---|---|
| Inport | 1 | `motion` | `fixdt(1,8,5)` | scalar (1) | 0.015625 | mm | −4 to 3.96875 |
| Outport | 1 | `level` | `fixdt(1,13,7)` | scalar (1) | 0.015625 | mm | decoded mean |
| Outport | 2 | `swing` | `fixdt(1,13,7)` | scalar (1) | 0.015625 | mm | decoded net change |
| Outport | 3 | `levelBits` | `fixdt(0,5,0)` | scalar (1) | 0.015625 | bits | 6 to 11 |
| Outport | 4 | `swingBits` | `fixdt(0,5,0)` | scalar (1) | 0.015625 | bits | 6 to 11 |

In `fixdt(s,w,f)`, the w-bit stored integer is unsigned for s=0 and two's complement for s=1. Multiply it by 2 to the power −f for the signal value. Ranges include both ends and cover every representable input in between. Input sequences may change arbitrarily each tick. Vector positions, where present, are numbered from 1.

Choose separate signed word lengths L and S, each from 6 through 11 bits. Use 4 integer bits for level and 5 for swing, counting the sign in each, with all remaining bits fractional. Report L in levelBits and S in swingBits. Hold each chosen width fixed across all ticks and runs and return it on every tick.

The record costs L + S bits per tick and the limit is 15 bits per tick. Count every payload occurrence in that formula, including sign bits where present, even for identical data or shared computations.

Round each target to its chosen grid, nearest with halves toward positive infinity, then return that grid value exactly in the wider corresponding output. Use two’s complement. No clipping or wrapping is allowed. At every tick require absolute errors at most 1/16 mm for level and 1/8 mm for swing, measured against the respective unrounded targets.

The budget covers payload bits only. Exclude the width indicators, test port padding, inputs, framing and all internal signals, coefficients, state, operations and explicit or implicit casts. Use only the declared fields as evidence. The checker verifies the widths and every resulting stored word. Any feasible allocation is accepted, with no preference among ties.

## Example from a fresh start

For motion readings 1 and 0 mm, (level, swing) must be (0.25, 1) and (0.25, 0) mm.

## Delivery

Start from an empty directory. Use MATLAB, Simulink and Fixed-Point Designer R2026b only, with ordinary discrete-time operation. The checker runs a fixed-step discrete solver at 0.015625 s. Choose your internal architecture, numeric formats, rounding and overflow behavior freely wherever they preserve the required external behavior. The model must run unattended and accept new legal input sequences.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
