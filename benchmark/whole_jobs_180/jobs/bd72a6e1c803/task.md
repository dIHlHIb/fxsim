# Encode detents for a slide scanner

A slide scanner has twelve calibrated detents and four service positions. Select the calibration for the current detent independently at each tick. The two rows below are integers in different units. The shift target in millimetres is the first data row divided by 128. The dwell target in milliseconds is the second data row divided by 64.

| detent | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| focus | 0 | −128 | 64 | 219 | −301 | 12 | 404 | −475 | 190 | −57 | 346 | 86 |
| exposure | 64 | 128 | 96 | 73 | 245 | 182 | 53 | 388 | 214 | 159 | 477 | 117 |

Every service position (12 through 15) requests zero shift and zero dwell. For example, detents [0,1,2,0] have shift targets [0,−1,0.5,0] mm and dwell targets [1,2,1.5,1] ms. Allocate the two fields on the scanner cable.

## Payload budget

Choose one integer width per field within its listed bounds and report it unchanged on every tick, including across separate runs. The combined payload must be at most 16 bits per tick, counting each chosen width once per transmitted word including repeated values and every lane. The width outputs describe a static link configuration and cost zero. Only the transmitted fields are charged. The fixed root containers carry sign-extended or zero-extended integers, with no charge for padding. Inputs, internal signals, state, constants, coefficients, arithmetic, explicit and implicit casts are all excluded. Sharing and multiplexing earn no discount. The checker uses the compiled ports, width samples and raw codes as evidence. Any feasible allocation passes, with no ranking or cost tie-break.

- **shift** uses shiftBits = w from 5 through 12 bits, signed, with 1 transmitted word per tick. Decode each as raw / 2^(w − 3). Absolute error after decoding must be at most 1/64 mm per word.
- **dwell** uses dwellBits = w from 5 through 12 bits, unsigned, with 1 transmitted word per tick. Decode each as raw / 2^(w − 3). Absolute error after decoding must be at most 1/32 ms per word.

Every raw code must fit its chosen width, unsigned from 0 through 2^w − 1 or signed from −2^(w−1) through 2^(w−1) − 1. For every word multiply the exact target by 2^(w − the listed subtraction constant), round to the nearest integer with exact halves toward positive infinity, then saturate to that width and output this exact integer. Each decoded word must also meet its absolute error bound on every tick.

## Interface and timing

The checker verifies the exact real binary-point fixed-point types, dimensions, names, port numbers and sample periods below at compile time and checks logged samples.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Domain or meaning |
|---|---|---|---|---|---|---|---|
| In | 1 | detent | `fixdt(0,4,0)` | scalar | 0.25 | index | 0 to 15 |
| Out | 1 | shift | `fixdt(1,15,0)` | scalar | 0.25 | raw code | focus offset |
| Out | 2 | dwell | `fixdt(0,15,0)` | scalar | 0.25 | raw code | exposure |
| Out | 3 | shiftBits | `fixdt(0,5,0)` | scalar | 0.25 | bits | constant allocation |
| Out | 4 | dwellBits | `fixdt(0,5,0)` | scalar | 0.25 | bits | constant allocation |

For `fixdt(s,W,F)`, s = 1 means signed two’s complement and s = 0 means unsigned. The physical value is the stored integer times 2^(−F). All stated ranges include both ends. Inputs can vary independently on any tick within their domains. Vector order follows the listed lane order. Each simulation starts afresh at time zero. Return one sample per output at each tick including tick 0, at the listed period with zero offset and no extra latency. All calculations in the requirement are exact until the specified quantization. Internal representation, rounding and overflow handling are free provided the required external behavior holds.

The model must load, compile and run from a fresh directory on MATLAB R2026b Update 1 with Simulink and Fixed-Point Designer, using only standard discrete-time functionality in those products. The checker sets a fixed-step discrete solver at the listed period, supplies external samples and logs the outputs as a Dataset. It checks the example, ordinary signals, domain boundaries and changed sequences from fresh initial conditions. The design must work for any legal sequence. Choose the internal graph and construction method freely. No other dependencies, external data, callbacks requiring extra files, interactive setup, network, hardware or code generation are available.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
