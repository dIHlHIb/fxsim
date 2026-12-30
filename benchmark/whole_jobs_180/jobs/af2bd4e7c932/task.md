# Detect a return to a cutting tool

A machining cell wants to detect immediate returns to a tool after one intervening tool. Start with empty history. Each nonzero label is one new tool acceptance, even on consecutive equal labels. Label 0 is idle and leaves history unchanged. Any nonzero purge clears all history and discards the simultaneous label.

Emit revisit = 1 only on acceptance of the last tool of an A, B, A sequence of consecutive accepted tools with A different from B. Emit 0 on every other tick. Report oldest as the third most recently accepted tool after processing the current tick, or 0 if fewer than three have been accepted since the last purge. Allow overlapping matches.

## Interface and timing

Use exactly these real root ports in the listed order, with the indicated names, compiled types and dimensions. Every port has one sample at zero and one at every stated period thereafter, with no extra samples. Each run starts fresh at tick 0. Apply the requirements at every tick, including the first, using that tick's inputs with zero additional latency.

| Direction | Number | Name | Data type | Dimensions | Period (s) | Unit | Range or meaning |
|---|---:|---|---|---|---:|---|---|
| Inport | 1 | `label` | `fixdt(0,5,0)` | scalar (1) | 0.25 | tool ID | 0 to 31 |
| Inport | 2 | `purge` | `fixdt(0,2,0)` | scalar (1) | 0.25 | control | 0 to 3 |
| Outport | 1 | `revisit` | `fixdt(0,2,0)` | scalar (1) | 0.25 | flag | 0 or 1 |
| Outport | 2 | `oldest` | `fixdt(0,5,0)` | scalar (1) | 0.25 | tool ID | 0 to 31 |

In `fixdt(s,w,f)`, the w-bit stored integer is unsigned for s=0 and two's complement for s=1. Multiply it by 2 to the power −f for the signal value. Ranges include both ends and cover every representable input in between. Input sequences may change arbitrarily each tick. Vector positions, where present, are numbered from 1.

Use exact codes throughout the interface. Neither output may wrap or be rounded.

## Example from a fresh start

With purge always 0, labels 4, 7, 0, 4, 7 give revisit 0, 0, 0, 1, 1 and oldest 0, 0, 0, 4, 7.

## Delivery

Start from an empty directory. Use MATLAB, Simulink and Fixed-Point Designer R2026b only, with ordinary discrete-time operation. The checker runs a fixed-step discrete solver at 0.25 s. Choose your internal architecture, numeric formats, rounding and overflow behavior freely wherever they preserve the required external behavior. The model must run unattended and accept new legal input sequences.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
