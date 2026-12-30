# Pack three optical pulse energies

A light meter sends energy estimates in three color bands. The receiver also needs a common dark-channel bias for diagnostics. Choose the two transmission widths within a shared frame.

Use a self-contained discrete-time design with only MATLAB, Simulink and Fixed-Point Designer (R2026b). It must run headlessly with a fixed step equal to the port period, without files, additional products, code generation, external services, hardware or user interaction.

## Interface

Use exactly the real, fixed-size root ports listed below in the given order. In fixdt(s,w,f), s is 1 for signed two’s complement and 0 for unsigned. A stored integer q represents q × 2^(-f) in the stated units.

| Direction | Port | Name | Simulink type | Dimensions | Period (s) | Units |
|---|---|---|---|---|---|---|
| In | 1 | `Light` | `fixdt(0,10,7)` | 1-D vector of 3 | 0.0078125 | mV |
| In | 2 | `Dark` | `fixdt(0,10,7)` | scalar (1) | 0.0078125 | mV |
| In | 3 | `Range` | `fixdt(0,2,0)` | scalar (1) | 0.0078125 | gain code |
| Out | 1 | `Energy` | `fixdt(0,13,0)` | 1-D vector of 3 | 0.0078125 | payload code |
| Out | 2 | `Bias` | `fixdt(1,13,0)` | scalar (1) | 0.0078125 | payload code |
| Out | 3 | `EnergyBits` | `fixdt(0,4,0)` | scalar (1) | 0.0078125 | bits |
| Out | 4 | `BiasBits` | `fixdt(0,4,0)` | scalar (1) | 0.0078125 | bits |

Light lanes and Dark can independently use their whole grid from 0 to 7.9921875 mV inclusive. Range may be 0 or 1 at each tick. Lane order is red, green, blue at both interfaces.

Start a fresh run at time zero and produce one sample at every listed period, including tick 0, with zero offset and no extra pipeline delay.

## Required behavior

Use only simultaneous readings, including on the first tick and immediately after a change of range. In each lane subtract Dark from Light in mV and count negative differences as zero. Range 1 uses the full corrected amplitude. Range 0 uses half of it. The ideal Energy in nJ is the square of that amplitude divided by 8. The ideal scalar Bias in mV is 3/4 times (Dark − 4), independent of Range. Keep all three estimates in their original order.

## Link format and budget

Choose the integer widths (EnergyBits, BiasBits) once for the whole design and report each choice unchanged on its named output at every tick of every run. All lanes of an output use the same width. The root types are exact test containers. For a payload stored integer q and its selected width k, the receiver reads q × 2^(I−k) in the units below. I counts all bits to the left of the binary point, including any sign bit.

| Payload | Width output | Allowed k inclusive | Format | I | Absolute limit |
|---|---|---|---|---|---|
| Energy | EnergyBits | 5 to 12 | unsigned | 3 | 1/128 nJ |
| Bias | BiasBits | 5 to 12 | signed | 3 | 1/128 mV |

The stored integer on each payload output must fit its declared width in every lane, with ordinary unsigned binary or signed two’s complement as listed. The containers carry q directly, with sign or zero extension. No wrapping is allowed. For every sample and lane the absolute difference between the decoded value and its ideal target must be no greater than the tabulated limit, including equality. Rounding direction, handling of midpoints and saturation within these limits are free.

The packet cost in bits per tick is 3 × EnergyBits + 1 × BiasBits + 5 and must be at most 42, including equality. Each of the three Energy lanes has its own payload slot and Bias occupies one slot. The fixed overhead is 5 bits. The width reports are configuration readback and do not travel in the packet. Only the listed fields and overhead count. There is no discount for shared or equal values. Input and container widths, internal signals, coefficients, state, shared logic, and all casts including implicit ones are uncharged. The checker uses only the reported widths and observed words. All feasible allocations are equal in merit.

Exact real arithmetic defines the target up to each specified quantization. Avoid unintended overflow or rounding. Internal signal formats, state representation, graph and construction method are free.

The checker applies the specified representation, cost and error limits at every tick, including initialization, on the example and on separate routine, boundary and changed input histories.

## Example

The rows are consecutive ticks from a fresh start. Entries are stored integers in port order. Only inputs are shown because the choice of widths is yours.

| Light | Dark | Range |
|---|---|---|
| [512 256 0] | 256 | 1 |
| [720 800 910] | 400 | 1 |
| [51 500 655] | 32 | 1 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
