# Control chamber pressure across operating modes

Maintain a chamber at 8 kPa with a valve whose voltage increases the pressure. Preserve the operator's trim when transferring to automatic regulation. Start with the command and integral correction both zero. Compute error E = 8 − pressure in kPa. Let P be 0.5 E volts and D be 0.125 E volts, each separately rounded toward minus infinity to a multiple of 1/16 V.

Apply exactly one action per tick.

* Mode 0, automatic. Tentatively add D to the old correction. Reject this addition if D is positive and P plus the tentative correction exceeds 7.9375 V, or if D is negative and that sum is below 0 V. On rejection retain the old correction. Command P plus the resulting correction, clipped to [0, 7.9375] V.
* Mode 1, hold. Keep both old values, regardless of the sensor.
* Mode 2, local control. Command manual and set the correction to manual minus P.
* Mode 3, vent. Clear the command and correction to zero immediately.

Return valve as the command after the selected action. Return integral as the updated correction and retain both reported values for the next tick.

## Interface and timing

Use exactly these real root ports in the listed order, with the indicated names, compiled types and dimensions. Every port has one sample at zero and one at every stated period thereafter, with no extra samples. Each run starts fresh at tick 0. Apply the requirements at every tick, including the first, using that tick's inputs with zero additional latency.

| Direction | Number | Name | Data type | Dimensions | Period (s) | Unit | Range or meaning |
|---|---:|---|---|---|---:|---|---|
| Inport | 1 | `pressure` | `fixdt(0,9,4)` | scalar (1) | 0.125 | kPa | 0 to 31.9375 |
| Inport | 2 | `mode` | `fixdt(0,2,0)` | scalar (1) | 0.125 | code | 0 to 3 |
| Inport | 3 | `manual` | `fixdt(0,7,4)` | scalar (1) | 0.125 | V | 0 to 7.9375 |
| Outport | 1 | `valve` | `fixdt(0,7,4)` | scalar (1) | 0.125 | V | 0 to 7.9375 |
| Outport | 2 | `integral` | `fixdt(1,12,4)` | scalar (1) | 0.125 | V | signed correction |

In `fixdt(s,w,f)`, the w-bit stored integer is unsigned for s=0 and two's complement for s=1. Multiply it by 2 to the power −f for the signal value. Ranges include both ends and cover every representable input in between. Input sequences may change arbitrarily each tick. Vector positions, where present, are numbered from 1.

Both stored words must be exact. Preserve the full correction without wrapping or clipping. Only the stated voltage rounding and limits apply.

## Example from a fresh start

For (pressure, mode, manual) of (7, 0, 0), (7, 0, 0) and (15, 1, 3), the (valve, integral) pairs in volts are (0.625, 0.125), (0.75, 0.25) and (0.75, 0.25).

## Delivery

Start from an empty directory. Use MATLAB, Simulink and Fixed-Point Designer R2026b only, with ordinary discrete-time operation. The checker runs a fixed-step discrete solver at 0.125 s. Choose your internal architecture, numeric formats, rounding and overflow behavior freely wherever they preserve the required external behavior. The model must run unattended and accept new legal input sequences.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
