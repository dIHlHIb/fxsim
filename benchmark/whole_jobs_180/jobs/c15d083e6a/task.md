# Regulate the head of a wash manifold

A pump with a 9 V bias must compensate for both sudden demand and persistent pressure loss. The installation supplies the measured head on every tick. Implement only the regulator. Its trim telemetry is used to diagnose fouling.

## Interface

Match the compiled port table exactly, including names, order, real fixed-point types, dimensions and periods.

| Direction | Port | Name | Type | Dimension | Period (s) | Units | Word bounds |
|---|---|---|---|---|---|---|---|
| In | 1 | Demand | fixdt(0,11,6) | scalar (1) | 0.0625 | kPa | 0 to 2047 |
| In | 2 | Sense | fixdt(0,11,6) | scalar (1) | 0.0625 | kPa | 0 to 2047 |
| Out | 1 | Drive | fixdt(0,10,5) | scalar (1) | 0.0625 | V | 0 to 1023 |
| Out | 2 | Trim | fixdt(1,11,6) | scalar (1) | 0.0625 | V | -1024 to 1023 |

For fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned, W counts all bits and each stored integer word represents that integer times 2^−F in the indicated units. Bounds in the table are inclusive stored words per element. Any sequence of legal inputs is possible.

The checker runs fixed-step discrete simulation at 0.0625 s with zero offset. Tick k occurs at k × 0.0625 s starting with k = 0. Each run starts fresh. Return one result per output per tick including the first and last. No extra latency is permitted.

Trim memory starts at 0 V before tick zero. Use exactly the reported Trim word as the memory on the following tick.

## Required behavior

Use signed pressure error equal to Demand minus Sense. Drive is 9 V plus 0.75 V/kPa times current error plus the trim in memory at the start of this tick. Round down toward negative infinity to a Drive word and saturate to the listed Drive range.

On that same tick report the updated Trim. It retains seven eighths of the previous trim and adds 0.25 V/kPa times current error. Sum before rounding down toward negative infinity to the Trim grid, then saturate to the listed Trim range.

All specified output words must match exactly on every legal history. Use exact arithmetic for the requirements, with rounding and clipping only where stated. No wraparound or other visible overflow is allowed. The internal graph, arithmetic formats and construction method are yours to choose.

## Example

The following short run gives inputs and required outputs in stored words in port order.

| tick | Demand | Sense | Drive | Trim |
| --- | --- | --- | --- | --- |
| 0 | 640 | 384 | 384 | 64 |
| 1 | 384 | 384 | 320 | 56 |
| 2 | 512 | 640 | 268 | 17 |
| 3 | 641 | 640 | 296 | 15 |

## Environment and delivery

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. Start from an empty project. The design must run unattended without external data, hardware, code generation or other dependencies.

The model must load or build, compile and simulate successfully on every run with those settings.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
