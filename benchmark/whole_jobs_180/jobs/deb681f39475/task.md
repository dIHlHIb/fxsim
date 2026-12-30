# Interpolate the resin dose across a mould seam

A gantry meters resin onto a two-panel mould. Each coordinate pair is a fresh request. The volume targets in mL are measured at six nodes.

| depth (m) / span (m) | 0 | 1 | 2 |
|---|---|---|---|
| 0 | 1 | 3.25 | 5 |
| 1 | 2.5 | 2.75 | 6.5 |

Each 1 m by 1 m panel is split on the diagonal from its corner with both coordinates smallest to its corner with both largest. Within each triangle use the unique plane through the three corner measurements. The planes agree along a shared edge. For encoding, use the left panel for span strictly less than 1 m and the right panel otherwise.

## Interface and timing

Use exactly these real root ports in the listed order, with the indicated names, compiled types and dimensions. Every port has one sample at zero and one at every stated period thereafter, with no extra samples. Each run starts fresh at tick 0. Apply the requirements at every tick, including the first, using that tick's inputs with zero additional latency.

| Direction | Number | Name | Data type | Dimensions | Period (s) | Unit | Range or meaning |
|---|---:|---|---|---|---:|---|---|
| Inport | 1 | `span` | `fixdt(0,7,5)` | scalar (1) | 0.0625 | m | 0 to 2 |
| Inport | 2 | `depth` | `fixdt(0,6,5)` | scalar (1) | 0.0625 | m | 0 to 1 |
| Outport | 1 | `dose` | `fixdt(0,11,7)` | scalar (1) | 0.0625 | mL | decoded volume |
| Outport | 2 | `leftBits` | `fixdt(0,5,0)` | scalar (1) | 0.0625 | bits | 5 to 10 |
| Outport | 3 | `rightBits` | `fixdt(0,5,0)` | scalar (1) | 0.0625 | bits | 5 to 10 |

In `fixdt(s,w,f)`, the w-bit stored integer is unsigned for s=0 and two's complement for s=1. Multiply it by 2 to the power −f for the signal value. Ranges include both ends and cover every representable input in between. Input sequences may change arbitrarily each tick. Vector positions, where present, are numbered from 1.

Choose unsigned payload widths L for left and R for right, each from 5 through 10 bits with 3 integer bits and the remaining bits fractional. Return L and R in leftBits and rightBits even when only one panel is active. Hold each chosen width fixed across all ticks and runs and return it on every tick.

The buffer reserves one left entry and two right entries. The cost L + 2R must be at most 23 bits. Count every payload occurrence in that formula, including sign bits where present, even for identical data or shared computations.

Round the interpolated volume once to the active panel’s grid, nearest with halves toward positive infinity. Return that value exactly as dose in its wider port. No wrap or saturation is allowed. The absolute error against the exact plane must never exceed 1/32 mL, including nodes, diagonals and seams.

The budget covers payload bits only. Exclude the width indicators, test port padding, inputs, framing and all internal signals, coefficients, state, operations and explicit or implicit casts. Use only the declared fields as evidence. The checker verifies the widths and every resulting stored word. Any feasible allocation is accepted, with no preference among ties.

## Example from a fresh start

The requests (span, depth) = (0, 0), (0.5, 0.25) and (1, 1) m give doses of 1, 2 and 2.75 mL.

## Delivery

Start from an empty directory. Use MATLAB, Simulink and Fixed-Point Designer R2026b only, with ordinary discrete-time operation. The checker runs a fixed-step discrete solver at 0.0625 s. Choose your internal architecture, numeric formats, rounding and overflow behavior freely wherever they preserve the required external behavior. The model must run unattended and accept new legal input sequences.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
