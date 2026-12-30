# Fit a differential pressure reading into a redundant frame

A pneumatic gauge retransmits its measurement twice on a narrow link. Select a fixed-point payload width that preserves pressure resolution after offset calibration.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Start from an empty directory. Use real discrete-time signals, with no external files, GUI steps, hardware, network or code generation.

Each direction starts at port 1. Dimensions are scalar or one-dimensional as marked. In `fixdt(s,W,F)`, s is 1 for signed two’s complement or 0 for unsigned, W is the total bit count and F is the number of fractional bits. A stored integer word w represents w × 2^(−F) in the stated units. All input intervals below are inclusive stored words, independently legal per tick and per lane.

| Direction | Port | Name | Type | Dimensions | Period (s) | Units | Legal input words |
|---|---|---|---|---|---|---|---|
| In | 1 | `raw` | `fixdt(0,12,0)` | scalar (1) | 0.125 | ADC counts | 0 to 4095 |
| Out | 1 | `payload` | `fixdt(1,15,0)` | scalar (1) | 0.125 | signed code | — |
| Out | 2 | `lengthBits` | `fixdt(0,5,0)` | scalar (1) | 0.125 | bits | — |

## Required behavior

Match every root name, order, fixed-point type, dimension and sample period in the table, with zero offset. At tick n starting at zero, read the current inputs at time n × 0.125 seconds and emit one sample per output at that same time, with no additional latency. Return every lane in the listed order at every tick, including tick zero and the last tick. The design must run from a fresh start under fixed-step discrete simulation at the stated period and work on new legal sequences.

Each run starts independently. Use the initialization below for any history. No other prior inputs are available. The internal graph, construction method and internal arithmetic are open. Unless a tolerance is stated, every output must match its specified stored integer exactly. Treat the defining arithmetic as exact until the stated rounding or limiting step. No wraparound or other overflow error is allowed.

The ideal pressure in kPa is (raw − 1952) × 5/512, clipped to [−15.5, 15.5] kPa inclusive. This calibration is memoryless.

The signed payload uses I = 5. Its width W on lengthBits must be in [7, 14]. Choose each transmitted word length W as a fixed integer for the design and report it on every tick, identically across all runs. For a field with I integer bits (including any sign bit), F = W − I is the number of fractional bits. The root code ports are wider integer containers. Their values must be in the chosen W-bit range, using sign extension for signed fields and zero extension for unsigned fields.

The frame contains two copies of payload and one declaration. Its cost 2W + 5 must be at most 25 bits. Each width declaration occupies five bits per frame. Count payload bits including signs once per stated physical copy and per lane, even for zeros or shared calculations. There is no further sharing discount. This is a wire budget only. Input signals, extra container bits, internal signals, coefficients, states, implicit or explicit casts and all other implementation resources have zero charge. The width and code outputs are the evidence. Equality with the budget is allowed.

For each target in physical units, multiply by 2^F, round to the nearest integer with exact ties toward positive infinity, then saturate to the chosen word range. Report this integer exactly on the corresponding code port. A signed field spans −2^(W−1) through 2^(W−1)−1 and an unsigned field spans 0 through 2^W−1. Decode a code by dividing it by 2^F. There is no other rounding.

The absolute difference between decoded pressure and ideal clipped pressure must be at most 16 units of 1/512 kPa. Meet this limit at every tick for all legal inputs, including startup. Any allocation satisfying all requirements is acceptable. There is no ranking among feasible choices.

## Example

The inputs are stored words from one fresh run. The last column shows exact targets in units of 1/512 kPa before encoding. The transmitted codes depend on your allocation. Brackets group vector lanes.

| Tick | Inputs | Ideal targets (payload) |
|---|---|---|
| 0 | 1952 | 0 |
| 1 | 2464 | 2560 |
| 2 | 1440 | -2560 |
| 3 | 2208 | 1280 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
