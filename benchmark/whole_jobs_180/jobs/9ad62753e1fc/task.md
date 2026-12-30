# Send wind tunnel pressure readings

A pressure bridge has two pickups. The data link sends the differential pressure twice for redundancy and the common line pressure once. Allocate the payload so both measurements remain usable.

Use a self-contained discrete-time design with only MATLAB, Simulink and Fixed-Point Designer (R2026b). It must run headlessly with a fixed step equal to the port period, without files, additional products, code generation, external services, hardware or user interaction.

## Interface

Use exactly the real, fixed-size root ports listed below in the given order. In fixdt(s,w,f), s is 1 for signed two’s complement and 0 for unsigned. A stored integer q represents q × 2^(-f) in the stated units.

| Direction | Port | Name | Simulink type | Dimensions | Period (s) | Units |
|---|---|---|---|---|---|---|
| In | 1 | `Left` | `fixdt(1,11,6)` | scalar (1) | 0.0625 | mV |
| In | 2 | `Right` | `fixdt(1,11,6)` | scalar (1) | 0.0625 | mV |
| Out | 1 | `Balance` | `fixdt(1,13,0)` | scalar (1) | 0.0625 | payload code |
| Out | 2 | `Line` | `fixdt(0,13,0)` | scalar (1) | 0.0625 | payload code |
| Out | 3 | `BalBits` | `fixdt(0,4,0)` | scalar (1) | 0.0625 | bits |
| Out | 4 | `LineBits` | `fixdt(0,4,0)` | scalar (1) | 0.0625 | bits |

Left and Right independently take any grid values from −12 through +12 mV inclusive at each tick.

Start a fresh run at time zero and produce one sample at every listed period, including tick 0, with zero offset and no extra pipeline delay.

## Required behavior

For the current voltages in millivolts, the ideal Balance is 3/8 times (Left − Right) kPa and the ideal Line is 4 + (Left + Right)/8 kPa. Use the same calibration from tick 0 onward. There is no stored history.

## Link format and budget

Choose the integer widths (BalBits, LineBits) once for the whole design and report each choice unchanged on its named output at every tick of every run. All lanes of an output use the same width. The root types are exact test containers. For a payload stored integer q and its selected width k, the receiver reads q × 2^(I−k) in the units below. I counts all bits to the left of the binary point, including any sign bit.

| Payload | Width output | Allowed k inclusive | Format | I | Absolute limit |
|---|---|---|---|---|---|
| Balance | BalBits | 6 to 12 | signed | 5 | 1/32 kPa |
| Line | LineBits | 5 to 12 | unsigned | 3 | 1/64 kPa |

The stored integer on each payload output must fit its declared width in every lane, with ordinary unsigned binary or signed two’s complement as listed. The containers carry q directly, with sign or zero extension. No wrapping is allowed. For every sample and lane the absolute difference between the decoded value and its ideal target must be no greater than the tabulated limit, including equality. Rounding direction, handling of midpoints and saturation within these limits are free.

The packet cost in bits per tick is 2 × BalBits + 1 × LineBits + 4 and must be at most 31, including equality. The link duplicates the one Balance code automatically and carries Line once. The fixed overhead is 4 bits. The width reports are configuration readback and do not travel in the packet. Only the listed fields and overhead count. There is no discount for shared or equal values. Input and container widths, internal signals, coefficients, state, shared logic, and all casts including implicit ones are uncharged. The checker uses only the reported widths and observed words. All feasible allocations are equal in merit.

Exact real arithmetic defines the target up to each specified quantization. Avoid unintended overflow or rounding. Internal signal formats, state representation, graph and construction method are free.

The checker applies the specified representation, cost and error limits at every tick, including initialization, on the example and on separate routine, boundary and changed input histories.

## Example

The rows are consecutive ticks from a fresh start. Entries are stored integers in port order. Only inputs are shown because the choice of widths is yours.

| Left | Right |
|---|---|
| 0 | 0 |
| 64 | -64 |
| -32 | 32 |
| 256 | -256 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
