# Give an open microphone priority

A three-channel commentary mixer keeps quiet microphones out of its program bus. Use separate gate histories and attenuate competing live voices while retaining channel order.

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. The design must run unattended in normal simulation from a clean session with no external files, other add-ons, hardware, code generation, network or GUI.

## Interface

Match every port below, including its root name, direction, number, real fixed-point type, dimensions and period. There are no other root ports.

| Port | Name | Type | Dimensions | Period (s) | Unit | Word bounds |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | mic | fixdt(1,12,6) | 1-D vector (3) | 0.0078125 | Pa | [-2048, 2047] |
| Out 1 | program | fixdt(1,12,6) | 1-D vector (3) | 0.0078125 | Pa | [-2048, 2047] |
| Out 2 | lead | fixdt(0,3,0) | scalar (1) | 0.0078125 | channel number | [0, 3] |

In fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned and a stored word w denotes w times 2^(-F) in the indicated unit. The last column gives inclusive stored-word bounds per component. All combinations of legal inputs and arbitrary sequence lengths are admissible.

The checker sets a discrete fixed step of 0.0078125 s, starts at zero and ends on the last input tick. All ports have zero offset. Supply one result at every tick, including tick zero, with no extra latency. Each run starts afresh.

## Required behavior

Number the lanes 1 through 3 in port order. All three gates start closed. At each tick update all gates from their own current absolute mic pressure. At or above 3 Pa open the gate, below 1.5 Pa close it, and throughout [1.5, 3) Pa keep its prior state. A lower-priority lane updates even while another lane leads.

Report the smallest open lane number after this update on lead, or 0 when all are closed.

In program preserve lane order and polarity. Return zero for each closed gate, the unmodified current sample for the leader and one quarter of each other open sample rounded down toward negative infinity to a multiple of 1/64 Pa. No legal output overflows.

Choose the internal graph, numeric formats and construction method freely. Evaluate the requirements as exact arithmetic. No wraparound, clipping or rounding changes the required results except where specified.

Use the specified results for every legal stream. The checker exercises the example and undisclosed ordinary, boundary and changed sequences. It checks every stored output word exactly from the first tick through the last, including component order.

## Example from startup

Stored words in port order, with brackets for vector components.

| Tick | Inputs | Outputs |
| --- | --- | --- |
| 0 | [0 -300 170] | [0 -300 0], 2 |
| 1 | [250 150 -240] | [250 37 -60], 1 |
| 2 | [70 -110 100] | [0 -110 25], 2 |
| 3 | [0 0 0] | [0 0 0], 0 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.
