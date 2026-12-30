# Separate vibration trends across a press bed

A press monitor tracks three velocity probes. Separate the smoothed velocity at each probe from a signed change component and fit both streams in a common telemetry frame.

Use a self-contained discrete-time design with only MATLAB, Simulink and Fixed-Point Designer (R2026b). It must run headlessly with a fixed step equal to the port period, without files, additional products, code generation, external services, hardware or user interaction.

## Interface

Use exactly the real, fixed-size root ports listed below in the given order. In fixdt(s,w,f), s is 1 for signed two’s complement and 0 for unsigned. A stored integer q represents q × 2^(-f) in the stated units.

| Direction | Port | Name | Simulink type | Dimensions | Period (s) | Units |
|---|---|---|---|---|---|---|
| In | 1 | `Motion` | `fixdt(1,10,7)` | 1-D vector of 3 | 0.00390625 | mm/s |
| Out | 1 | `Bed` | `fixdt(1,13,0)` | 1-D vector of 3 | 0.00390625 | payload code |
| Out | 2 | `Lift` | `fixdt(1,13,0)` | 1-D vector of 3 | 0.00390625 | payload code |
| Out | 3 | `BedBits` | `fixdt(0,4,0)` | scalar (1) | 0.00390625 | bits |
| Out | 4 | `LiftBits` | `fixdt(0,4,0)` | scalar (1) | 0.00390625 | bits |

Motion is ordered front, center, rear. Every lane independently admits any value from −4 through 3.9921875 mm/s inclusive on its grid at every tick.

Start a fresh run at time zero and produce one sample at every listed period, including tick 0, with zero offset and no extra pipeline delay.

## Required behavior

Apply the same response independently at each probe, preserving order. For the most recent three raw readings in chronological order a, b, c with c current, the ideal Bed value is (3a + 2b + 3c)/8 and the ideal Lift value is (c − a)/2, both in mm/s. Use zeros for all readings before tick 0. Deliver both results with the current tick even though the window is centered one sample earlier. The target always uses raw history.

## Link format and budget

Choose the integer widths (BedBits, LiftBits) once for the whole design and report each choice unchanged on its named output at every tick of every run. All lanes of an output use the same width. The root types are exact test containers. For a payload stored integer q and its selected width k, the receiver reads q × 2^(I−k) in the units below. I counts all bits to the left of the binary point, including any sign bit.

| Payload | Width output | Allowed k inclusive | Format | I | Absolute limit |
|---|---|---|---|---|---|
| Bed | BedBits | 5 to 12 | signed | 4 | 1/64 mm/s |
| Lift | LiftBits | 5 to 12 | signed | 4 | 1/32 mm/s |

The stored integer on each payload output must fit its declared width in every lane, with ordinary unsigned binary or signed two’s complement as listed. The containers carry q directly, with sign or zero extension. No wrapping is allowed. For every sample and lane the absolute difference between the decoded value and its ideal target must be no greater than the tabulated limit, including equality. Rounding direction, handling of midpoints and saturation within these limits are free.

The packet cost in bits per tick is 3 × BedBits + 3 × LiftBits + 2 and must be at most 56, including equality. Charge three lanes each for Bed and Lift. The fixed overhead is 2 bits. The width reports are configuration readback and do not travel in the packet. Only the listed fields and overhead count. There is no discount for shared or equal values. Input and container widths, internal signals, coefficients, state, shared logic, and all casts including implicit ones are uncharged. The checker uses only the reported widths and observed words. All feasible allocations are equal in merit.

Exact real arithmetic defines the target up to each specified quantization. Avoid unintended overflow or rounding. Internal signal formats, state representation, graph and construction method are free.

The checker applies the specified representation, cost and error limits at every tick, including initialization, on the example and on separate routine, boundary and changed input histories.

## Example

The rows are consecutive ticks from a fresh start. Entries are stored integers in port order. Only inputs are shown because the choice of widths is yours.

| Motion |
|---|
| [64 0 12] |
| [33 -21 51] |
| [14 61 -8] |
| [60 11 -17] |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
