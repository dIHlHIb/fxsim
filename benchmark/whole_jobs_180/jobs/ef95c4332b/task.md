# Transfer control of a rolling-mill gap actuator

A rolling mill switches between automatic gap correction, manual jog and a maintenance hold. The valve must transfer cleanly back from jog and avoid winding the bias farther into either stop.

## Interface

Match the compiled port table exactly, including names, order, real fixed-point types, dimensions and periods.

| Direction | Port | Name | Type | Dimension | Period (s) | Units | Word bounds |
|---|---|---|---|---|---|---|---|
| In | 1 | Target | fixdt(1,11,3) | scalar (1) | 0.015625 | mm | 0 to 240 |
| In | 2 | Gap | fixdt(1,11,3) | scalar (1) | 0.015625 | mm | 0 to 240 |
| In | 3 | Jog | fixdt(1,11,4) | scalar (1) | 0.015625 | V | -1024 to 1023 |
| In | 4 | Mode | fixdt(0,3,0) | scalar (1) | 0.015625 | selector | 0 to 2 |
| Out | 1 | Valve | fixdt(1,11,4) | scalar (1) | 0.015625 | V | -144 to 192 |
| Out | 2 | Bias | fixdt(1,11,4) | scalar (1) | 0.015625 | V | -432 to 432 |

For fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned, W counts all bits and each stored integer word represents that integer times 2^−F in the indicated units. Bounds in the table are inclusive stored words per element. Any sequence of legal inputs is possible.

The checker runs fixed-step discrete simulation at 0.015625 s with zero offset. Tick k occurs at k × 0.015625 s starting with k = 0. Each run starts fresh. Return one result per output per tick including the first and last. No extra latency is permitted.

Before tick zero the stored valve command and bias are both 0 V. Each tick stores both reported outputs for the next tick.

## Required behavior

The proportional term P is 0.5 V/mm times Target minus 0.5 V/mm times Gap. The valve limits are −9 V and +12 V inclusive. Mode 0 selects automatic control. In automatic control Valve is P plus the updated Bias, clipped to those limits. In mode 1 Valve is Jog clipped to the same limits. In mode 2 keep both previous values unchanged, ignoring all current measurements and requests.

For mode 1 report Bias equal to the clipped Valve minus P. For mode 0 form an increment of 0.125 V/mm times (Target minus Gap), rounded down toward negative infinity to a Bias word. Add it to the previous bias to get a trial bias. Reject that increment exactly when the trial bias plus P exceeds +12 V with a positive increment or falls below −9 V with a negative increment. Equality is allowed. On rejection report the previous bias. Otherwise report the trial bias. No other rounding is needed.

All specified output words must match exactly on every legal history. Use exact arithmetic for the requirements, with rounding and clipping only where stated. No wraparound or other visible overflow is allowed. The internal graph, arithmetic formats and construction method are yours to choose.

## Example

The following short run gives inputs and required outputs in stored words in port order.

| tick | Target | Gap | Jog | Mode | Valve | Bias |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 80 | 64 | 0 | 0 | 20 | 4 |
| 1 | 80 | 64 | 15 | 0 | 24 | 8 |
| 2 | 80 | 85 | -21 | 0 | 1 | 6 |
| 3 | 80 | 80 | 0 | 0 | 6 | 6 |

## Environment and delivery

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. Start from an empty project. The design must run unattended without external data, hardware, code generation or other dependencies.

The model must load or build, compile and simulate successfully on every run with those settings.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
