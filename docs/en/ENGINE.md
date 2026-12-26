# The engine: semantics, execution paths, limits

**This release answers designs with one sample rate, whose signals are real scalars or plain vectors (no complex values, no rows, columns or matrices) with integer, binary-point, Boolean, `double` or `single` types (no slope and bias), and without conditions:** no rate changers, no enabled, triggered, resettable or action parts, no block with an enable, reset, trigger or external-initial-value port, no MATLAB Function block, and no scripts. A design with any of these is refused, with the block and the parameter named.

A form described on this page can still be refused: a design is answered only when each option and each class of value at its blocks, and at a block with several inputs the classes of the first two input types, stand in at least three recordings. The exact word lengths, and the combination of options, may never have been recorded together. Not in this count, but checked by rules of their own: sample times, port numbers, Terminator blocks and written type strings. What only changes the look of a block (position, colour, font) is not counted either. The message names the block and, where one is the cause, the parameter.

What happens inside `engine/fxgraph`, and the settings that
control it. Ground rules: [README.md](README.md); the request: [GRAPH.md](GRAPH.md).

## Semantics

A design is a discrete, fixed-step, single-tasking block diagram, simulated as Simulink does with the
`FixedStepDiscrete` solver; the step is the one sample time of the design.

1. **Compile** (once per request). Inport types come from the input records. Explicit types are taken as written;
   inherited types follow Simulink's rules for each block (internal rule, same as input, same as first input, ...)
   on the chosen hardware (`hw`: the host's long word is 32 bits wide for the internal rule, ASIC/FPGA has no native
   word). A cycle of inherited types is resolved as Simulink does, starting from a block of the loop with a known
   input; when Simulink would report a data type mismatch, the engine reports `TYPE_MISMATCH`, and when the result
   would depend on where the resolution starts, `UNSUPPORTED`. Parameters (gains, limits, initial conditions,
   coefficients, tables) are then quantised into their types.
2. **Schedule**. Blocks are ordered by data dependence; a Unit Delay / Delay outputs its state, so it breaks a
   loop. Ties are ordered by name, so the order is deterministic. A loop of direct-feedthrough blocks
   is `ALGEBRAIC_LOOP`. A Discrete-Time Integrator (Forward Euler) has no direct feedthrough
   either: a loop closed through it runs, the integrator being updated after its input and read as its state.
3. **Run**. At each step every block computes its output in that order with exact integer arithmetic on stored
   integers: products and sums in their accumulator types, rounding (`Floor`, `Ceiling`, `Zero`, `Nearest`, `Round`,
   `Convergent`, `Simplest`) and overflow handling (wrap, or saturate with `SaturateOnIntegerOverflow: "on"`) exactly
   where the block applies them. A Product of three or more inputs multiplies in pairs from the left; each partial product is
   cast to the output type. State blocks update at the end of the step.

Admission follows recorded R2026b configurations and parameter ranges. Ranges can include untested combinations. A refusal gives its code and reason. The refusals are part of the contract, not missing features to work around.

## Execution paths

| Path | Used when | Notes |
|---|---|---|
| C core (`engine/fxgraph_core`) | Supported shapes the engine can lower to C | Supports diagnostics. Forced C can refuse a shape even when its arithmetic fits. |
| Python path | Explicit Python, wide fixed-point intermediates, unsupported C shapes in auto mode and supported floating-point signals | Fixed-point word lengths up to 4096 bits, subject to block-specific limits. |

For some designs that were recorded earlier, listed in `engine/recorded_restore.json`, the present engine is not used: an earlier one, kept whole in `engine/frozen_*`, computes the answer from your samples. No outputs are stored there, and the reply does not say that this path was taken.

To be sure of the path, ask for it (`"engine": "c"` or `"python"`). See [execution shapes](GRAPH.md#python-path-only) for forced-C exceptions. A `CORE_FAILED` result reports a C-core defect.

The C core is built by `sh engine/build.sh` (the system C compiler, C99, no other dependencies). Without it, `auto`
falls back to the Python path; `CORE_UNAVAILABLE` means the core is needed and missing.

## Limits

| Limit | Value | When exceeded |
|---|---|---|
| word length of a written type; of an input or an inherited type | 1..128 bits; 1..4096 bits (signed types at least 2) | `BAD_TYPE` / `UNSUPPORTED_WIDTH` |
| blocks per design | 100,000 | `LIMIT_EXCEEDED` |
| steps per run | 10,000,000 | `LIMIT_EXCEEDED` |
| steps times expanded blocks per request | `FXGRAPH_MAX_WORK`, default 300,000,000 | `LIMIT_EXCEEDED` |
| time per request | `FXGRAPH_TIMEOUT_S`, default 600 s | `TIMEOUT` |
| process data-segment limit, where the host supports it | `FX_MEM_BYTES`, default 4 GiB for fxgraph | `OOM` on a handled allocation failure |

Individual blocks have narrower limits. For example, MinMax supports input, output and ideal common types up to 128 bits. A refusal identifies the type or width that exceeded the supported range.

## Environment variables

| Variable | Effect |
|---|---|
| `FXGRAPH_TIMEOUT_S` | per-request time limit of fxgraph |
| `FX_MEM_BYTES` | requested data-segment limit for fxgraph and fxexport |
| `FXGRAPH_ERRLOG`, `FXGRAPH_RUNLOG`, `FXGRAPH_RESULTS` | paths of fxgraph's error log, run log and the directory of `detail: "summary"` result files (defaults under `runs/`; `/dev/null` turns a log off) |

## Determinism and logs

- Compare deterministic outputs on the same build and supported platform. [The known limits](../../KNOWN_LIMITS.md) list platform-sensitive floating-point cases.
- Requests are independent: no state is shared between processes, so any number may run at once.
- fxgraph appends one line per run to `runs/graph_runs.jsonl` (status, request hash, time, the summary) and one per error to
  `runs/graph_errors.jsonl`; fxexport keeps no log. The logs hold names of blocks and outputs, ranges of values and error messages,
  and with `"detail": "summary"` the whole reply is saved. They stay on your computer until you delete them; no tool reads them back.
