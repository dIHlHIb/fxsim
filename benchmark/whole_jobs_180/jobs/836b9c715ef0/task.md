# Dispatch the smallest certified pump stage

A pump bank publishes only eight certified steady flow settings. The dispatcher makes an independent choice each tick. Interpolation and temporary boosts are unavailable.

| Stage | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| Rated L/min | 0 | 3.75 | 11 | 18.5 | 33.25 | 54 | 77.75 | 115.5 |

Select the lowest numbered stage whose rated capacity is at least demand, or stage 7 when no stage suffices. Return spare as the selected capacity minus demand, retaining negative values during overload.

## Interface and timing

Use exactly these real root ports in the listed order, with the indicated names, compiled types and dimensions. Every port has one sample at zero and one at every stated period thereafter, with no extra samples. Each run starts fresh at tick 0. Apply the requirements at every tick, including the first, using that tick's inputs with zero additional latency.

| Direction | Number | Name | Data type | Dimensions | Period (s) | Unit | Range or meaning |
|---|---:|---|---|---|---:|---|---|
| Inport | 1 | `demand` | `fixdt(0,9,2)` | scalar (1) | 1 | L/min | 0 to 127.75 |
| Outport | 1 | `stage` | `fixdt(0,4,0)` | scalar (1) | 1 | setting | 0 to 7 |
| Outport | 2 | `spare` | `fixdt(1,11,2)` | scalar (1) | 1 | L/min | capacity less demand |

In `fixdt(s,w,f)`, the w-bit stored integer is unsigned for s=0 and two's complement for s=1. Multiply it by 2 to the power −f for the signal value. Ranges include both ends and cover every representable input in between. Input sequences may change arbitrarily each tick. Vector positions, where present, are numbered from 1.

Both stored words must match exactly. No other rounding, saturation or wrap is permitted.

## Example from a fresh start

Demands 1, 12 and 70 L/min give (stage, spare) of (1, 2.75), (3, 6.5) and (6, 7.75).

## Delivery

Start from an empty directory. Use MATLAB, Simulink and Fixed-Point Designer R2026b only, with ordinary discrete-time operation. The checker runs a fixed-step discrete solver at 1 s. Choose your internal architecture, numeric formats, rounding and overflow behavior freely wherever they preserve the required external behavior. The model must run unattended and accept new legal input sequences.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
