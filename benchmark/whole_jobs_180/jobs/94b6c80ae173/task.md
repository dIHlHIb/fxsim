# Separate bending and flutter on a moving web

Two displacement probes watch the edges of a moving sheet. Produce a quiet centre trace and a fast measure of changing skew for a bandwidth-limited radio. In millimetres let C be the mean of the two simultaneous samples and D be left minus right. Before tick 0 both probes read zero.

The bow target is a weighted mean of C on the current, previous and second previous ticks, with respective weights 1/4, 1/2, 1/4. The flutter target is one quarter of the current D minus one quarter of D two ticks ago. Neither calculation uses previously transmitted or quantized results.

For example, edge pairs [[2,2], [2,2], [2,2], [0,0]] mm give bow targets [0.5, 1.5, 2, 1.5] mm and zero flutter. Transmit the two targets under the following limits.

## Payload budget

Choose one integer width per field within its listed bounds and report it unchanged on every tick, including across separate runs. The combined payload must be at most 18 bits per tick, counting each chosen width once per transmitted word including repeated values and every lane. The width outputs describe a static link configuration and cost zero. Only the transmitted fields are charged. The fixed root containers carry sign-extended or zero-extended integers, with no charge for padding. Inputs, internal signals, state, constants, coefficients, arithmetic, explicit and implicit casts are all excluded. Sharing and multiplexing earn no discount. The checker uses the compiled ports, width samples and raw codes as evidence. Any feasible allocation passes, with no ranking or cost tie-break.

- **bow** uses bowBits = w from 6 through 12 bits, signed, with 1 transmitted word per tick. Decode each as raw / 2^(w − 4). Absolute error after decoding must be at most 1/64 mm per word.
- **flutter** uses flutterBits = w from 6 through 12 bits, signed, with 1 transmitted word per tick. Decode each as raw / 2^(w − 4). Absolute error after decoding must be at most 1/32 mm per word.

Every raw code must fit its chosen width, unsigned from 0 through 2^w − 1 or signed from −2^(w−1) through 2^(w−1) − 1. For every word multiply the exact target by 2^(w − the listed subtraction constant), round to the nearest integer with exact halves toward positive infinity, then saturate to that width and output this exact integer. Each decoded word must also meet its absolute error bound on every tick.

## Interface and timing

The checker verifies the exact real binary-point fixed-point types, dimensions, names, port numbers and sample periods below at compile time and checks logged samples.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Domain or meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | edges | `fixdt(1,13,7)` | 1-D length 2 | 0.03125 | mm | [left, right], each −6 to 6 |
| Out | 1 | bow | `fixdt(1,15,0)` | scalar | 0.03125 | raw code | filtered centre |
| Out | 2 | flutter | `fixdt(1,15,0)` | scalar | 0.03125 | raw code | change in skew |
| Out | 3 | bowBits | `fixdt(0,5,0)` | scalar | 0.03125 | bits | constant allocation |
| Out | 4 | flutterBits | `fixdt(0,5,0)` | scalar | 0.03125 | bits | constant allocation |

For `fixdt(s,W,F)`, s = 1 means signed two’s complement and s = 0 means unsigned. The physical value is the stored integer times 2^(−F). All stated ranges include both ends. Inputs can vary independently on any tick within their domains. Vector order follows the listed lane order. Each simulation starts afresh at time zero. Return one sample per output at each tick including tick 0, at the listed period with zero offset and no extra latency. All calculations in the requirement are exact until the specified quantization. Internal representation, rounding and overflow handling are free provided the required external behavior holds.

The model must load, compile and run from a fresh directory on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer, using only standard discrete-time functionality in those products. The checker sets a fixed-step discrete solver at the listed period, supplies external samples and logs the outputs as a Dataset. It checks the example, ordinary signals, domain boundaries and changed sequences from fresh initial conditions. The design must work for any legal sequence. Choose the internal graph and construction method freely. No other dependencies, external data, callbacks requiring extra files, interactive setup, network, hardware or code generation are available.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
