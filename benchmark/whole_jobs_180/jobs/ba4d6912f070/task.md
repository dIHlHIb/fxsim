# Regulate a web tension trim motor

The drive accepts coarse force commands while its trim register resolves fine changes. Account for the command that was actually applied when updating the register, including any drive limiting.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Start from an empty directory. Use real discrete-time signals, with no external files, GUI steps, hardware, network or code generation.

Each direction starts at port 1. Dimensions are scalar or one-dimensional as marked. In `fixdt(s,W,F)`, s is 1 for signed two’s complement or 0 for unsigned, W is the total bit count and F is the number of fractional bits. A stored integer word w represents w × 2^(−F) in the stated units. All input intervals below are inclusive stored words, independently legal per tick and per lane.

| Direction | Port | Name | Type | Dimensions | Period (s) | Units | Legal input words |
|---|---|---|---|---|---|---|---|
| In | 1 | `reference` | `fixdt(1,12,6)` | scalar (1) | 0.25 | N | -2048 to 2047 |
| In | 2 | `reading` | `fixdt(1,12,6)` | scalar (1) | 0.25 | N | -2048 to 2047 |
| Out | 1 | `trim` | `fixdt(1,11,6)` | scalar (1) | 0.25 | N | — |
| Out | 2 | `drive` | `fixdt(1,7,2)` | scalar (1) | 0.25 | N | — |

## Required behavior

Match every root name, order, fixed-point type, dimension and sample period in the table, with zero offset. At tick n starting at zero, read the current inputs at time n × 0.25 seconds and emit one sample per output at that same time, with no additional latency. Return every lane in the listed order at every tick, including tick zero and the last tick. The design must run from a fresh start under fixed-step discrete simulation at the stated period and work on new legal sequences.

Each run starts independently. Use the initialization below for any history. No other prior inputs are available. The internal graph, construction method and internal arithmetic are open. Unless a tolerance is stated, every output must match its specified stored integer exactly. Treat the defining arithmetic as exact until the stated rounding or limiting step. No wraparound or other overflow error is allowed.

Initialize the trim and the applied drive to zero before tick zero. At each tick subtract both the current reading and the previous applied drive from the current reference. Add half this residual to the previous trim. Round down toward negative infinity to a multiple of 1/64 N, then limit to the closed range [−319/64, 319/64] N. Report and retain that result as trim.

Convert the new trim to the nearest multiple of 1/4 N, resolving exact ties toward positive infinity. Limit this to [−3, 3] N inclusive. Apply and report that value on drive during this same tick.

## Example

One fresh run in stored words, with each row shown in port order. Brackets group vector lanes.

| Tick | Inputs | Outputs |
|---|---|---|
| 0 | 32, 0 | 16, 1 |
| 1 | 64, 0 | 40, 3 |
| 2 | 80, 32 | 40, 3 |
| 3 | 0, 0 | 16, 1 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
