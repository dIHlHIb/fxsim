# Scale bridge measurements for a heater monitor

A bridge monitor must send both a calibrated voltage and a power reading in one short frame. Each leg drives a separate 8 ohm load. On each tick let a and b be that tick's leg voltages. The balance target in volts is 3(a − b)/4 + 1/16. The heat target in watts is (a² + b²)/8. Both positive and negative voltages contribute to power. Apply the link quantization to these exact physical targets independently. The monitor has no memory.

For example, leg pairs [[0,0], [1,1], [−2,−2], [4,4]] V have balance target 1/16 V throughout and heat targets [0, 0.25, 1, 4] W.

## Payload budget

Choose one integer width per field within its listed bounds and report it unchanged on every tick, including across separate runs. The combined payload must be at most 18 bits per tick, counting each chosen width once per transmitted word including repeated values and every lane. The width outputs describe a static link configuration and cost zero. Only the transmitted fields are charged. The fixed root containers carry sign-extended or zero-extended integers, with no charge for padding. Inputs, internal signals, state, constants, coefficients, arithmetic, explicit and implicit casts are all excluded. Sharing and multiplexing earn no discount. The checker uses the compiled ports, width samples and raw codes as evidence. Any feasible allocation passes, with no ranking or cost tie-break.

- **balance** uses balanceBits = w from 6 through 12 bits, signed, with 1 transmitted word per tick. Decode each as raw / 2^(w − 4). Absolute error after decoding must be at most 1/64 V per word.
- **heat** uses heatBits = w from 5 through 11 bits, unsigned, with 1 transmitted word per tick. Decode each as raw / 2^(w − 3). Absolute error after decoding must be at most 1/64 W per word.

Every raw code must fit its chosen width, unsigned from 0 through 2^w − 1 or signed from −2^(w−1) through 2^(w−1) − 1. For every word multiply the exact target by 2^(w − the listed subtraction constant), round to the nearest integer with exact halves toward positive infinity, then saturate to that width and output this exact integer. Each decoded word must also meet its absolute error bound on every tick.

## Interface and timing

The checker verifies the exact real binary-point fixed-point types, dimensions, names, port numbers and sample periods below at compile time and checks logged samples.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Domain or meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | legA | `fixdt(1,11,6)` | scalar | 0.015625 | V | −4 to 4 |
| In | 2 | legB | `fixdt(1,11,6)` | scalar | 0.015625 | V | −4 to 4 |
| Out | 1 | balance | `fixdt(1,15,0)` | scalar | 0.015625 | raw code | calibrated differential |
| Out | 2 | heat | `fixdt(0,15,0)` | scalar | 0.015625 | raw code | combined power |
| Out | 3 | balanceBits | `fixdt(0,5,0)` | scalar | 0.015625 | bits | constant allocation |
| Out | 4 | heatBits | `fixdt(0,5,0)` | scalar | 0.015625 | bits | constant allocation |

For `fixdt(s,W,F)`, s = 1 means signed two’s complement and s = 0 means unsigned. The physical value is the stored integer times 2^(−F). All stated ranges include both ends. Inputs can vary independently on any tick within their domains. Vector order follows the listed lane order. Each simulation starts afresh at time zero. Return one sample per output at each tick including tick 0, at the listed period with zero offset and no extra latency. All calculations in the requirement are exact until the specified quantization. Internal representation, rounding and overflow handling are free provided the required external behavior holds.

The model must load, compile and run from a fresh directory on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer, using only standard discrete-time functionality in those products. The checker sets a fixed-step discrete solver at the listed period, supplies external samples and logs the outputs as a Dataset. It checks the example, ordinary signals, domain boundaries and changed sequences from fresh initial conditions. The design must work for any legal sequence. Choose the internal graph and construction method freely. No other dependencies, external data, callbacks requiring extra files, interactive setup, network, hardware or code generation are available.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
