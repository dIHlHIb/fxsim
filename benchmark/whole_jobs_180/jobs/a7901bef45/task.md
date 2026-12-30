# Clean up a veneer thickness trace

The optical gauge on a veneer line sometimes reports one isolated bright or dark speck. Suppress those excursions while keeping steps and sloped regions intact. The downstream cutter can accept exactly one tick of lookahead.

## Interface

Match the compiled port table exactly, including names, order, real fixed-point types, dimensions and periods.

| Direction | Port | Name | Type | Dimension | Period (s) | Units | Word bounds |
|---|---|---|---|---|---|---|---|
| In | 1 | Probe | fixdt(1,11,5) | scalar (1) | 0.0078125 | mm relative to nominal | -1024 to 1023 |
| Out | 1 | Profile | fixdt(1,11,5) | scalar (1) | 0.0078125 | mm relative to nominal | -1024 to 1023 |

For fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned, W counts all bits and each stored integer word represents that integer times 2^−F in the indicated units. Bounds in the table are inclusive stored words per element. Any sequence of legal inputs is possible.

The checker runs fixed-step discrete simulation at 0.0078125 s with zero offset. Tick k occurs at k × 0.0078125 s starting with k = 0. Each run starts fresh. Return one result per output per tick including the first and last. No extra latency is permitted.

Use raw readings of zero at ticks −2 and −1. Never feed repairs back into the input history.

## Required behavior

At tick k deliver the reading from k−1. Replace it only if it is at least 1.25 mm above both neighbors, or at least 1.25 mm below both. The neighbors are the raw readings at k−2 and k. A replacement is the arithmetic mean of those two neighbors, rounded down toward negative infinity to a Profile word. This applies even at startup. Stop with the last delivered tick without flushing.

All specified output words must match exactly on every legal history. Use exact arithmetic for the requirements, with rounding and clipping only where stated. No wraparound or other visible overflow is allowed. The internal graph, arithmetic formats and construction method are yours to choose.

## Example

The following short run gives inputs and required outputs in stored words in port order.

| tick | Probe | Profile |
| --- | --- | --- |
| 0 | 4 | 0 |
| 1 | 90 | 4 |
| 2 | 7 | 5 |
| 3 | 8 | 7 |

## Environment and delivery

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. Start from an empty project. The design must run unattended without external data, hardware, code generation or other dependencies.

The model must load or build, compile and simulate successfully on every run with those settings.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
