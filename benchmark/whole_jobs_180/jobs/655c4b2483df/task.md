# Correct a scanning platen for surface bow

A translating optical head needs the vertical shim correction at its present position. The calibration crew measured two edges at three stations with unequal spacing.

Use a self-contained discrete-time design with only MATLAB, Simulink and Fixed-Point Designer (R2026b). It must run headlessly with a fixed step equal to the port period, without files, additional products, code generation, external services, hardware or user interaction.

## Interface

Use exactly the real, fixed-size root ports listed below in the given order. In fixdt(s,w,f), s is 1 for signed two’s complement and 0 for unsigned. A stored integer q represents q × 2^(-f) in the stated units.

| Direction | Port | Name | Simulink type | Dimensions | Period (s) | Units |
|---|---|---|---|---|---|---|
| In | 1 | `Across` | `fixdt(1,7,3)` | scalar (1) | 0.015625 | cm |
| In | 2 | `Along` | `fixdt(0,6,3)` | scalar (1) | 0.015625 | cm |
| Out | 1 | `Shim` | `fixdt(1,11,5)` | scalar (1) | 0.015625 | mm |

Across covers every grid value from −8 to 7.875 cm and Along every grid value from 0 to 7.875 cm, all bounds inclusive. Coordinates can jump independently between ticks.

Start a fresh run at time zero and produce one sample at every listed period, including tick 0, with zero offset and no extra pipeline delay.

## Required behavior

At each tick, including the first, pin Across to [0, 6] cm and Along to [0, 4] cm independently. Use the following surface. The six entries are signed numerators in units of 1/16 mm.

| Along in cm | Across 0 cm | Across 2 cm | Across 6 cm |
|---|---|---|---|
| 0 | −17 | 23 | 11 |
| 4 | 35 | 4 | −29 |

The target is bilinear on each rectangle in physical coordinates and passes through all six values. On an edge interpolate linearly between the adjacent measured stations. Adjacent rectangles agree on their common edge. There is no history. For Shim round only the final target to the nearest 1/32 mm, with exact ties going to an even stored word. The bounded surface fits without output overflow.

Exact real arithmetic defines the target up to each specified quantization. Avoid unintended overflow or rounding. Internal signal formats, state representation, graph and construction method are free.

The checker compares every output stored word exactly at every tick, including initialization, on the example and on separate routine, boundary and changed input histories.

## Example

The rows are consecutive ticks from a fresh start. Entries are stored integers in port order.

| Across | Along | Shim |
|---|---|---|
| 0 | 0 | -34 |
| 16 | 0 | 46 |
| 48 | 0 | 22 |
| 0 | 32 | 70 |
| 16 | 32 | 8 |
| 48 | 32 | -58 |
| 16 | 16 | 27 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
