# Regulate a microscope lift

Regulate a microscope lift from its encoder feedback. The command before tick 0 is −0.5 V. Each tick, error is setpoint minus position. Within ±0.125 mm inclusive the desired voltage increment is zero. Outside this band it is one quarter of the **full** error in V per mm. The lift is slower on descent. Limit the increment to [−0.375, 0.625] V, add it to the previous command and limit the result to [−5.5, 7.25] V.

Round that result to the nearest sixteenth of a volt, breaking exact halves toward positive infinity. Return the updated drive at each tick and use that same quantized value as the starting voltage on the next tick.

## Interface and timing

Use exactly these real root ports in the listed order, with the indicated names, compiled types and dimensions. Every port has one sample at zero and one at every stated period thereafter, with no extra samples. Each run starts fresh at tick 0. Apply the requirements at every tick, including the first, using that tick's inputs with zero additional latency.

| Direction | Number | Name | Data type | Dimensions | Period (s) | Unit | Range or meaning |
|---|---:|---|---|---|---:|---|---|
| Inport | 1 | `setpoint` | `fixdt(1,10,4)` | scalar (1) | 0.03125 | mm | −32 to 31.9375 |
| Inport | 2 | `position` | `fixdt(1,10,4)` | scalar (1) | 0.03125 | mm | −32 to 31.9375 |
| Outport | 1 | `drive` | `fixdt(1,9,4)` | scalar (1) | 0.03125 | V | −5.5 to 7.25 |

In `fixdt(s,w,f)`, the w-bit stored integer is unsigned for s=0 and two's complement for s=1. Multiply it by 2 to the power −f for the signal value. Ranges include both ends and cover every representable input in between. Input sequences may change arbitrarily each tick. Vector positions, where present, are numbered from 1.

Require exact drive words. Use the stated limits and rounding as the only changes to the mathematical command. Never wrap.

## Example from a fresh start

With position held at 0 mm and setpoint of 0, 4, −4 and 1 mm, drive is −0.5, 0.125, −0.25 and 0 V.

## Delivery

Start from an empty directory. Use MATLAB, Simulink and Fixed-Point Designer R2026b only, with ordinary discrete-time operation. The checker runs a fixed-step discrete solver at 0.03125 s. Choose your internal architecture, numeric formats, rounding and overflow behavior freely wherever they preserve the required external behavior. The model must run unattended and accept new legal input sequences.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
