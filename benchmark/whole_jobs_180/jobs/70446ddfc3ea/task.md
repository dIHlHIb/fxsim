# Separate machine vibration from floor motion

Two vibration probes share a mounting plate. The remote logger needs a smoothed estimate of common motion and both local departures. Allocate precision between the common and local signals.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Start from an empty directory. Use real discrete-time signals, with no external files, GUI steps, hardware, network or code generation.

Each direction starts at port 1. Dimensions are scalar or one-dimensional as marked. In `fixdt(s,W,F)`, s is 1 for signed two’s complement or 0 for unsigned, W is the total bit count and F is the number of fractional bits. A stored integer word w represents w × 2^(−F) in the stated units. All input intervals below are inclusive stored words, independently legal per tick and per lane.

| Direction | Port | Name | Type | Dimensions | Period (s) | Units | Legal input words |
|---|---|---|---|---|---|---|---|
| In | 1 | `probe` | `fixdt(1,11,6)` | vector (2) | 0.015625 | mm/s | -1024 to 1023 |
| Out | 1 | `floorCode` | `fixdt(1,15,0)` | scalar (1) | 0.015625 | signed code | — |
| Out | 2 | `localCode` | `fixdt(1,15,0)` | vector (2) | 0.015625 | signed code | — |
| Out | 3 | `layout` | `fixdt(0,5,0)` | vector (2) | 0.015625 | bits | — |

## Required behavior

Match every root name, order, fixed-point type, dimension and sample period in the table, with zero offset. At tick n starting at zero, read the current inputs at time n × 0.015625 seconds and emit one sample per output at that same time, with no additional latency. Return every lane in the listed order at every tick, including tick zero and the last tick. The design must run from a fresh start under fixed-step discrete simulation at the stated period and work on new legal sequences.

Each run starts independently. Use the initialization below for any history. No other prior inputs are available. The internal graph, construction method and internal arithmetic are open. Unless a tolerance is stated, every output must match its specified stored integer exactly. Treat the defining arithmetic as exact until the stated rounding or limiting step. No wraparound or other overflow error is allowed.

At every tick form the arithmetic mean of the two probe velocities in mm/s. The ideal floor velocity is the weighted mean of the current, previous and second previous means with weights 1/4, 1/2 and 1/4 respectively. Before tick zero both probes read zero. The estimate belongs to the current tick.

For each lane the ideal local velocity is that lane’s current velocity minus the ideal floor velocity. Use the unrounded estimate here. Preserve lane order on localCode.

All fields are signed. Use I = 6 for floorCode with width L in [8, 14]. Use I = 7 and one shared width D in [9, 15] for both localCode lanes. Report [L, D] on layout in that order. Choose each transmitted word length W as a fixed integer for the design and report it on every tick, identically across all runs. For a field with I integer bits (including any sign bit), F = W − I is the number of fractional bits. The root code ports are wider integer containers. Their values must be in the chosen W-bit range, using sign extension for signed fields and zero extension for unsigned fields.

Cost L + 2D + 10 must be at most 47 bits per frame, counting the common field, two local fields and two declarations. Each width declaration occupies five bits per frame. Count payload bits including signs once per stated physical copy and per lane, even for zeros or shared calculations. There is no further sharing discount. This is a wire budget only. Input signals, extra container bits, internal signals, coefficients, states, implicit or explicit casts and all other implementation resources have zero charge. The width and code outputs are the evidence. Equality with the budget is allowed.

For each target in physical units, multiply by 2^F, round to the nearest integer with exact ties toward positive infinity, then saturate to the chosen word range. Report this integer exactly on the corresponding code port. A signed field spans −2^(W−1) through 2^(W−1)−1 and an unsigned field spans 0 through 2^W−1. Decode a code by dividing it by 2^F. There is no other rounding.

Measure absolute errors of decoded values against their ideal velocities in units of 1/512 mm/s. The floor error plus the larger of the two local errors must be at most 12. Meet this limit at every tick for all legal inputs, including startup. Any allocation satisfying all requirements is acceptable. There is no ranking among feasible choices.

## Example

The inputs are stored words from one fresh run. The last column shows exact targets in units of 1/512 mm/s before encoding. The transmitted codes depend on your allocation. Brackets group vector lanes.

| Tick | Inputs | Ideal targets (floorCode, localCode) |
|---|---|---|
| 0 | [0, 0] | 0, [0, 0] |
| 1 | [0, 0] | 0, [0, 0] |
| 2 | [64, -64] | 0, [512, -512] |
| 3 | [96, 32] | 128, [640, 128] |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
