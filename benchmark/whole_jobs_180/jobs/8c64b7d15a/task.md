# Arbitrate two carton pickers

Two robot heads share a short reach into a carton. Each supplies its predicted arrival time minus the target time. Authorize at most one reach on every tick. Early arrivals have negative slack. West has the shorter return stroke and gets a small preference.

## Interface

Match the compiled port table exactly, including names, order, real fixed-point types, dimensions and periods.

| Direction | Port | Name | Type | Dimension | Period (s) | Units | Word bounds |
|---|---|---|---|---|---|---|---|
| In | 1 | West | fixdt(1,13,4) | scalar (1) | 0.03125 | ms | -4096 to 4095 |
| In | 2 | East | fixdt(1,13,4) | scalar (1) | 0.03125 | ms | -4096 to 4095 |
| Out | 1 | Grant | fixdt(0,3,0) | scalar (1) | 0.03125 | picker code | 0 to 2 |
| Out | 2 | Slack | fixdt(1,13,4) | scalar (1) | 0.03125 | ms | -12 to 56 |

For fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned, W counts all bits and each stored integer word represents that integer times 2^−F in the indicated units. Bounds in the table are inclusive stored words per element. Any sequence of legal inputs is possible.

The checker runs fixed-step discrete simulation at 0.03125 s with zero offset. Tick k occurs at k × 0.03125 s starting with k = 0. Each run starts fresh. Return one result per output per tick including the first and last. No extra latency is permitted.

There is no prior history. Each answer depends only on the current inputs.

## Required behavior

A head qualifies from −0.75 through +3.5 ms inclusive. Grant the only qualifying head, or neither if both miss the window. With two qualifying heads, East wins exactly when its slack is at least 0.375 ms smaller than West’s. Encode neither as 0, West as 1 and East as 2 on Grant.

Slack must carry the winning input unchanged on the same tick, or zero when neither qualifies.

All specified output words must match exactly on every legal history. Use exact arithmetic for the requirements, with rounding and clipping only where stated. No wraparound or other visible overflow is allowed. The internal graph, arithmetic formats and construction method are yours to choose.

## Example

The following short run gives inputs and required outputs in stored words in port order.

| tick | West | East | Grant | Slack |
| --- | --- | --- | --- | --- |
| 0 | 0 | 2 | 1 | 0 |
| 1 | 10 | -2 | 2 | -2 |
| 2 | 60 | 24 | 2 | 24 |
| 3 | -16 | 70 | 0 | 0 |

## Environment and delivery

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. Start from an empty project. The design must run unattended without external data, hardware, code generation or other dependencies.

The model must load or build, compile and simulate successfully on every run with those settings.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
