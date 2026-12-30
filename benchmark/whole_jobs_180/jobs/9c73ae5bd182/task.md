# Keep the foil stamps on pitch

A foil stamper must issue one strike for every 37.25 mm of web travel. The encoder reports the distance advanced during the current tick. At start, 1.25 mm has already accrued toward the next mark. No tick can advance a full pitch.

Set strike to 1 exactly when the accumulated distance including this tick reaches or exceeds the pitch, and to 0 otherwise. Report residue as the distance already accrued toward the next mark after this tick's strike decision. Preserve all excess distance across ticks.

## Interface and timing

Use exactly these real root ports in the listed order, with the indicated names, compiled types and dimensions. Every port has one sample at zero and one at every stated period thereafter, with no extra samples. Each run starts fresh at tick 0. Apply the requirements at every tick, including the first, using that tick's inputs with zero additional latency.

| Direction | Number | Name | Data type | Dimensions | Period (s) | Unit | Range or meaning |
|---|---:|---|---|---|---:|---|---|
| Inport | 1 | `travel` | `fixdt(0,7,2)` | scalar (1) | 0.125 | mm | 0 to 31.75 |
| Outport | 1 | `strike` | `fixdt(0,2,0)` | scalar (1) | 0.125 | pulse | 0 or 1 |
| Outport | 2 | `residue` | `fixdt(0,9,2)` | scalar (1) | 0.125 | mm | 0 to 37 |

In `fixdt(s,w,f)`, the w-bit stored integer is unsigned for s=0 and two's complement for s=1. Multiply it by 2 to the power −f for the signal value. Ranges include both ends and cover every representable input in between. Input sequences may change arbitrarily each tick. Vector positions, where present, are numbered from 1.

Both stored words must be exact at every tick. Use exact quarter-millimetre accounting with no loss, overflow or extra pulses.

## Example from a fresh start

For travel of 4, 18, 20 and 0 mm, strike is 0, 0, 1, 0 and residue is 5.25, 23.25, 6 and 6 mm.

## Delivery

Start from an empty directory. Use MATLAB, Simulink and Fixed-Point Designer R2026b only, with ordinary discrete-time operation. The checker runs a fixed-step discrete solver at 0.125 s. Choose your internal architecture, numeric formats, rounding and overflow behavior freely wherever they preserve the required external behavior. The model must run unattended and accept new legal input sequences.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
