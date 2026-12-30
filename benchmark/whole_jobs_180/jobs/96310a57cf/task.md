# Pack the discharge queue for a tea sorter

Three cups are sampled together on a reversible shuttle. The bagger needs a gap-free list of usable portions in the order they will reach it. It also needs the original cup numbers for cleaning records.

## Interface

Match the compiled port table exactly, including names, order, real fixed-point types, dimensions and periods.

| Direction | Port | Name | Type | Dimension | Period (s) | Units | Word bounds |
|---|---|---|---|---|---|---|---|
| In | 1 | Weigh | fixdt(1,11,4) | 1-D vector of 3 | 0.03125 | g | -1024 to 1023 |
| In | 2 | ReturnTrip | fixdt(0,3,0) | scalar (1) | 0.03125 | travel flag | 0 to 1 |
| Out | 1 | Portions | fixdt(1,11,4) | 1-D vector of 3 | 0.03125 | g | 0 to 384 |
| Out | 2 | Cup | fixdt(0,3,0) | 1-D vector of 3 | 0.03125 | cup number | 0 to 3 |

For fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned, W counts all bits and each stored integer word represents that integer times 2^−F in the indicated units. Bounds in the table are inclusive stored words per element. Any sequence of legal inputs is possible.

The checker runs fixed-step discrete simulation at 0.03125 s with zero offset. Tick k occurs at k × 0.03125 s starting with k = 0. Each run starts fresh. Return one result per output per tick including the first and last. No extra latency is permitted.

There is no prior history. Each answer depends only on the current inputs.

## Required behavior

A portion qualifies from 0.25 g through 24 g inclusive. Visit the elements of Weigh in order 1, 2, 3 if ReturnTrip is 0 and 3, 2, 1 if it is 1. Portions contains all qualifying portions unchanged in visit order starting in lane 1. Fill remaining lanes with zero. Equal weights keep their visit order.

In each lane of Cup return the original one-based element number of the corresponding portion, or zero for padding.

All specified output words must match exactly on every legal history. Use exact arithmetic for the requirements, with rounding and clipping only where stated. No wraparound or other visible overflow is allowed. The internal graph, arithmetic formats and construction method are yours to choose.

## Example

The following short run gives inputs and required outputs in stored words in port order.

| tick | Weigh | ReturnTrip | Portions | Cup |
| --- | --- | --- | --- | --- |
| 0 | [80, 1, 13] | 0 | [80, 13, 0] | [1, 3, 0] |
| 1 | [32, 0, 32] | 0 | [32, 32, 0] | [1, 3, 0] |
| 2 | [0, -1, 0] | 0 | [0, 0, 0] | [0, 0, 0] |

## Environment and delivery

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. Start from an empty project. The design must run unattended without external data, hardware, code generation or other dependencies.

The model must load or build, compile and simulate successfully on every run with those settings.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
