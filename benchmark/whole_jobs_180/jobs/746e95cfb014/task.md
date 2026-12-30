# Foil gauge spike removal

A moving foil can have genuine slopes as well as isolated optical spikes. Preserve every center reading that fits the local slope envelope and report the signed material removed from the trace.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Start from an empty directory. Use real discrete-time signals, with no external files, GUI steps, hardware, network or code generation.

Each direction starts at port 1. Dimensions are scalar or one-dimensional as marked. In `fixdt(s,W,F)`, s is 1 for signed two’s complement or 0 for unsigned, W is the total bit count and F is the number of fractional bits. A stored integer word w represents w × 2^(−F) in the stated units. All input intervals below are inclusive stored words, independently legal per tick and per lane.

| Direction | Port | Name | Type | Dimensions | Period (s) | Units | Legal input words |
|---|---|---|---|---|---|---|---|
| In | 1 | `height` | `fixdt(1,11,4)` | scalar (1) | 1 | µm | -1024 to 1023 |
| Out | 1 | `profile` | `fixdt(1,11,4)` | scalar (1) | 1 | µm | — |
| Out | 2 | `removed` | `fixdt(1,12,4)` | scalar (1) | 1 | µm | — |

## Required behavior

Match every root name, order, fixed-point type, dimension and sample period in the table, with zero offset. At tick n starting at zero, read the current inputs at time n × 1 seconds and emit one sample per output at that same time, with no additional latency. Return every lane in the listed order at every tick, including tick zero and the last tick. The design must run from a fresh start under fixed-step discrete simulation at the stated period and work on new legal sequences.

Each run starts independently. Use the initialization below for any history. No other prior inputs are available. The internal graph, construction method and internal arithmetic are open. Unless a tolerance is stated, every output must match its specified stored integer exactly. Treat the defining arithmetic as exact until the stated rounding or limiting step. No wraparound or other overflow error is allowed.

At tick n report the corrected reading for tick n−1 on profile. All height readings before tick zero are zero. Form a closed interval between height at n−2 and height at n and extend both ends outward by 3/16 µm. Return the point in this extended interval closest to the reading at n−1. This one-tick look-ahead is the entire delay. Do not flush an extra sample.

On removed report the original reading at n−1 minus the corrected reading for that same center. Both outputs are exactly representable and require no rounding.

## Example

One fresh run in stored words, with each row shown in port order. Brackets group vector lanes.

| Tick | Inputs | Outputs |
|---|---|---|
| 0 | 0 | 0, 0 |
| 1 | 12 | 0, 0 |
| 2 | 0 | 3, 9 |
| 3 | -2 | 0, 0 |
| 4 | 0 | -2, 0 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
