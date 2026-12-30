# Tally stripe signatures on a scanning carriage

Find a distinctive five-stripe registration pattern even when the carriage stops between stripes. The panel shows a capped count while a separate event line must continue to trigger the camera.

## Interface

Match the compiled port table exactly, including names, order, real fixed-point types, dimensions and periods.

| Direction | Port | Name | Type | Dimension | Period (s) | Units | Word bounds |
|---|---|---|---|---|---|---|---|
| In | 1 | Echo | fixdt(0,9,4) | scalar (1) | 0.00390625 | intensity | 0 to 511 |
| In | 2 | Step | fixdt(0,3,0) | scalar (1) | 0.00390625 | scan command | 0 to 2 |
| Out | 1 | Match | fixdt(0,3,0) | scalar (1) | 0.00390625 | event | 0 to 1 |
| Out | 2 | Total | fixdt(0,5,0) | scalar (1) | 0.00390625 | signatures | 0 to 19 |

For fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned, W counts all bits and each stored integer word represents that integer times 2^−F in the indicated units. Bounds in the table are inclusive stored words per element. Any sequence of legal inputs is possible.

The checker runs fixed-step discrete simulation at 0.00390625 s with zero offset. Tick k occurs at k × 0.00390625 s starting with k = 0. Each run starts fresh. Return one result per output per tick including the first and last. No extra latency is permitted.

Start with an empty accepted history and Total equal to zero. Missing past classifications behave as dark.

## Required behavior

Step 1 accepts the current Echo. Classify it as bright at or above 6.25 intensity units and dark below. Match is 1 if this acceptance ends a sequence bright, dark, bright, dark, bright in order among the accepted readings, and 0 otherwise. Count overlapping sequences. Step 0 pauses both history and count. Step 2 discards history and resets the count immediately. Neither 0 nor 2 accepts a reading, and Match is 0 on those ticks.

Total includes this tick’s match, up to a maximum of 19 inclusive. Even at the maximum, keep reporting Match for every occurrence until a reset.

All specified output words must match exactly on every legal history. Use exact arithmetic for the requirements, with rounding and clipping only where stated. No wraparound or other visible overflow is allowed. The internal graph, arithmetic formats and construction method are yours to choose.

## Example

The following short run gives inputs and required outputs in stored words in port order.

| tick | Echo | Step | Match | Total |
| --- | --- | --- | --- | --- |
| 0 | 152 | 1 | 0 | 0 |
| 1 | 12 | 1 | 0 | 0 |
| 2 | 180 | 1 | 0 | 0 |
| 3 | 20 | 1 | 0 | 0 |
| 4 | 151 | 1 | 1 | 1 |
| 5 | 0 | 1 | 0 | 1 |
| 6 | 190 | 1 | 1 | 2 |

## Environment and delivery

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. Start from an empty project. The design must run unattended without external data, hardware, code generation or other dependencies.

The model must load or build, compile and simulate successfully on every run with those settings.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
