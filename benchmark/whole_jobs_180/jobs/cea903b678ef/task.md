# Encode a print head recipe by stock

Each arriving sheet identifies its coating. Send both the ink volume and a signed timing correction to the print head over a limited packet link.

Use a self-contained discrete-time design with only MATLAB, Simulink and Fixed-Point Designer (R2026b). It must run headlessly with a fixed step equal to the port period, without files, additional products, code generation, external services, hardware or user interaction.

## Interface

Use exactly the real, fixed-size root ports listed below in the given order. In fixdt(s,w,f), s is 1 for signed two’s complement and 0 for unsigned. A stored integer q represents q × 2^(-f) in the stated units.

| Direction | Port | Name | Simulink type | Dimensions | Period (s) | Units |
|---|---|---|---|---|---|---|
| In | 1 | `Stock` | `fixdt(0,3,0)` | scalar (1) | 0.015625 | material code |
| Out | 1 | `Dose` | `fixdt(0,13,0)` | scalar (1) | 0.015625 | payload code |
| Out | 2 | `Skew` | `fixdt(1,13,0)` | scalar (1) | 0.015625 | payload code |
| Out | 3 | `DoseBits` | `fixdt(0,4,0)` | scalar (1) | 0.015625 | bits |
| Out | 4 | `SkewBits` | `fixdt(0,4,0)` | scalar (1) | 0.015625 | bits |

Stock is any integer from 0 through 7 inclusive, independently on each tick.

Start a fresh run at time zero and produce one sample at every listed period, including tick 0, with zero offset and no extra pipeline delay.

## Required behavior

Use the current Stock to select the row below starting at tick 0. There is no past dependence. The numbers in the two target columns are exact numerators with a shared denominator of 256. A negative time correction advances the drop.

| Stock | Dose target × 256 (µL) | Skew target × 256 (ms) |
|---|---|---|
| 0 | 0 | 0 |
| 1 | 71 | -118 |
| 2 | 162 | 35 |
| 3 | 225 | 261 |
| 4 | 319 | 7 |
| 5 | 501 | -333 |
| 6 | 655 | 444 |
| 7 | 903 | -223 |

## Link format and budget

Choose the integer widths (DoseBits, SkewBits) once for the whole design and report each choice unchanged on its named output at every tick of every run. All lanes of an output use the same width. The root types are exact test containers. For a payload stored integer q and its selected width k, the receiver reads q × 2^(I−k) in the units below. I counts all bits to the left of the binary point, including any sign bit.

| Payload | Width output | Allowed k inclusive | Format | I | Absolute limit |
|---|---|---|---|---|---|
| Dose | DoseBits | 5 to 12 | unsigned | 2 | 1/128 µL |
| Skew | SkewBits | 5 to 12 | signed | 2 | 1/64 ms |

The stored integer on each payload output must fit its declared width in every lane, with ordinary unsigned binary or signed two’s complement as listed. The containers carry q directly, with sign or zero extension. No wrapping is allowed. For every sample and lane the absolute difference between the decoded value and its ideal target must be no greater than the tabulated limit, including equality. Rounding direction, handling of midpoints and saturation within these limits are free.

The packet cost in bits per tick is 1 × DoseBits + 1 × SkewBits + 3 and must be at most 19, including equality. Transmit one dose and one skew per sheet. The fixed overhead is 3 bits. The width reports are configuration readback and do not travel in the packet. Only the listed fields and overhead count. There is no discount for shared or equal values. Input and container widths, internal signals, coefficients, state, shared logic, and all casts including implicit ones are uncharged. The checker uses only the reported widths and observed words. All feasible allocations are equal in merit.

Exact real arithmetic defines the target up to each specified quantization. Avoid unintended overflow or rounding. Internal signal formats, state representation, graph and construction method are free.

The checker applies the specified representation, cost and error limits at every tick, including initialization, on the example and on separate routine, boundary and changed input histories.

## Example

The rows are consecutive ticks from a fresh start. Entries are stored integers in port order. Only inputs are shown because the choice of widths is yours.

| Stock |
|---|
| 0 |
| 1 |
| 3 |
| 7 |
| 4 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
