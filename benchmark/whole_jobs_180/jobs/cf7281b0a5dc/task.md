# Select a downlink for the next frame

A receiving station selects a downlink for each frame. East is the preferred feed because it avoids a leased relay. A reading qualifies at −6 dB or above. No choice persists between frames.

Issue site 0 if both readings are below −6 dB, site 2 if west qualifies and either east fails to qualify or west leads east by at least 2.25 dB, and site 1 otherwise. Return the selected reading as margin, or exactly −64 dB when site is 0. A lead is the signed difference west minus east in dB.

## Interface and timing

Use exactly these real root ports in the listed order, with the indicated names, compiled types and dimensions. Every port has one sample at zero and one at every stated period thereafter, with no extra samples. Each run starts fresh at tick 0. Apply the requirements at every tick, including the first, using that tick's inputs with zero additional latency.

| Direction | Number | Name | Data type | Dimensions | Period (s) | Unit | Range or meaning |
|---|---:|---|---|---|---:|---|---|
| Inport | 1 | `east` | `fixdt(1,9,2)` | scalar (1) | 0.0625 | dB | −64 to 63.75 |
| Inport | 2 | `west` | `fixdt(1,9,2)` | scalar (1) | 0.0625 | dB | −64 to 63.75 |
| Outport | 1 | `site` | `fixdt(0,3,0)` | scalar (1) | 0.0625 | code | 0, 1 or 2 |
| Outport | 2 | `margin` | `fixdt(1,9,2)` | scalar (1) | 0.0625 | dB | −64 to 63.75 |

In `fixdt(s,w,f)`, the w-bit stored integer is unsigned for s=0 and two's complement for s=1. Multiply it by 2 to the power −f for the signal value. Ranges include both ends and cover every representable input in between. Input sequences may change arbitrarily each tick. Vector positions, where present, are numbered from 1.

Both output words must match exactly. Evaluate differences over their full mathematical range without wraparound or clipping.

## Example from a fresh start

The pairs (east, west) of (2, 3), (0, 4) and (−8, −7) dB give (site, margin) of (1, 2), (2, 4) and (0, −64), respectively.

## Delivery

Start from an empty directory. Use MATLAB, Simulink and Fixed-Point Designer R2026b only, with ordinary discrete-time operation. The checker runs a fixed-step discrete solver at 0.0625 s. Choose your internal architecture, numeric formats, rounding and overflow behavior freely wherever they preserve the required external behavior. The model must run unattended and accept new legal input sequences.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
