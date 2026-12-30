# Register a moving foil strip

A foil cutter serves a continuous strip. Each blank is 37 perforations long. Keep registration when a feed pulse carries the foil past the cut line. The cutter accepts one request per tick.

Use a self-contained discrete-time design with only MATLAB, Simulink and Fixed-Point Designer (R2026b). It must run headlessly with a fixed step equal to the port period, without files, additional products, code generation, external services, hardware or user interaction.

## Interface

Use exactly the real, fixed-size root ports listed below in the given order. In fixdt(s,w,f), s is 1 for signed two’s complement and 0 for unsigned. A stored integer q represents q × 2^(-f) in the stated units.

| Direction | Port | Name | Simulink type | Dimensions | Period (s) | Units |
|---|---|---|---|---|---|---|
| In | 1 | `Feed` | `fixdt(0,5,0)` | scalar (1) | 0.125 | perforations per tick |
| Out | 1 | `Offset` | `fixdt(0,6,0)` | scalar (1) | 0.125 | perforations |
| Out | 2 | `Cut` | `fixdt(0,2,0)` | scalar (1) | 0.125 | cut requests |

Feed may take any integer from 0 through 31 inclusive at each tick. Travel is forward only.

Start a fresh run at time zero and produce one sample at every listed period, including tick 0, with zero offset and no extra pipeline delay.

## Required behavior

Before tick 0, nine perforations of the next blank are already past the sensor. At each tick count the entire current feed. Issue Cut = 1 if a blank finishes during this tick, including an exact landing on its last perforation. Otherwise issue Cut = 0. An idle tick never repeats a request.

Report Offset after the feed and any cut. It counts perforations already credited to the next unfinished blank and ranges from 0 through 36. Preserve every perforation beyond the cut line, including on successive ticks with cuts. The blank boundary is the only wrap. There is no fractional rounding.

Exact real arithmetic defines the target up to each specified quantization. Avoid unintended overflow or rounding. Internal signal formats, state representation, graph and construction method are free.

The checker compares every output stored word exactly at every tick, including initialization, on the example and on separate routine, boundary and changed input histories.

## Example

The rows are consecutive ticks from a fresh start. Entries are stored integers in port order.

| Feed | Offset | Cut |
|---|---|---|
| 12 | 21 | 0 |
| 14 | 35 | 0 |
| 5 | 3 | 1 |
| 0 | 3 | 0 |
| 12 | 15 | 0 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
