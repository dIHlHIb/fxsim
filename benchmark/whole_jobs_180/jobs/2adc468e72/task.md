# Correct the focal plane of a slide scanner

A slide scanner needs a focus correction between measured settings. The stage spends much of its time near a change in lens spacing. Follow the calibrated surface without losing resolution near the middle depth.

## Interface

Match the compiled port table exactly, including names, order, real fixed-point types, dimensions and periods.

| Direction | Port | Name | Type | Dimension | Period (s) | Units | Word bounds |
|---|---|---|---|---|---|---|---|
| In | 1 | Depth | fixdt(1,11,3) | scalar (1) | 0.125 | mm | -1024 to 1023 |
| In | 2 | Heat | fixdt(1,11,3) | scalar (1) | 0.125 | °C above baseline | -1024 to 1023 |
| Out | 1 | Shift | fixdt(1,13,5) | scalar (1) | 0.125 | µm | -192 to 381 |

For fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned, W counts all bits and each stored integer word represents that integer times 2^−F in the indicated units. Bounds in the table are inclusive stored words per element. Any sequence of legal inputs is possible.

The checker runs fixed-step discrete simulation at 0.125 s with zero offset. Tick k occurs at k × 0.125 s starting with k = 0. Each run starts fresh. Return one result per output per tick including the first and last. No extra latency is permitted.

There is no prior history. Each answer depends only on the current inputs.

## Required behavior

Clip Depth to [0, 12] mm and Heat to [0, 8] °C first. The entries below are Shift stored words at the marked coordinates. Use bilinear interpolation on the rectangle containing the clipped point with fractions proportional to physical distance on each axis. Shared edges must agree. Keep full precision through interpolation, then round once to the nearest integer word with an exact half going toward positive infinity, including for negative values.

| Heat (°C) | 0 mm | 4 mm | 12 mm |
|---|---|---|---|
| 0 | −192 | 147 | 381 |
| 8 | 119 | −41 | 210 |

All specified output words must match exactly on every legal history. Use exact arithmetic for the requirements, with rounding and clipping only where stated. No wraparound or other visible overflow is allowed. The internal graph, arithmetic formats and construction method are yours to choose.

## Example

The following short run gives inputs and required outputs in stored words in port order.

| tick | Depth | Heat | Shift |
| --- | --- | --- | --- |
| 0 | 0 | 0 | -192 |
| 1 | 12 | 16 | -34 |
| 2 | 31 | 53 | -6 |
| 3 | 32 | 64 | -41 |

## Environment and delivery

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. Start from an empty project. The design must run unattended without external data, hardware, code generation or other dependencies.

The model must load or build, compile and simulate successfully on every run with those settings.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
