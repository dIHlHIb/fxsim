# Rules of both tools

**This version answers designs whose signals are real scalars or plain vectors, with integer, binary-point, Boolean, `double` or `single` types; with one sample rate, or several in the shapes that were compared; and enabled, triggered or resettable parts in a few shapes.** No matrices, no complex signals, no MATLAB Function block, no scripts. See [what is new](NEW.md) and [what is refused](REFUSED.md); the reply to your own request is what holds.

**Ask instead of guessing.** A form described on these pages can still be refused where that combination was never compared with Simulink. As a rule the reply then names the block and says what to change.

fxsim simulates discrete, fixed-step, fixed-point block diagrams. `fxgraph` runs a design, `fxexport` writes it as a Simulink model with a check script. Each reads one JSON request and writes one JSON result.

Pages: [FIRST.md](FIRST.md) the first page, enough for an ordinary job; [GRAPH.md](GRAPH.md) designs and simulation; [BLOCKS.md](BLOCKS.md) the blocks, their parameters and defaults; [EVIDENCE.md](EVIDENCE.md) what was counted against Simulink; [RECIPES.md](RECIPES.md) ready designs for blocks that are refused; [HDL_BLOCKS.md](HDL_BLOCKS.md) the settings of the HDL blocks; [EXPORT.md](EXPORT.md) the Simulink model and its check; [ENGINE.md](ENGINE.md) execution and limits; [WORKED_EXAMPLES.md](WORKED_EXAMPLES.md) requests to start from.

## Ground rules

- **The tree** is the directory holding `engine/fxgraph`. From that directory use `python3 -I engine/<tool> < request.json`. Elsewhere use the absolute tool path. Only the Python standard library and a C core are used; if a result says `CORE_UNAVAILABLE`,
  run `sh engine/build.sh` once (system C compiler).
- **Requests come on standard input.** fxgraph takes no command-line argument but `--help` (any other is
  a `BAD_PARAM` error at `where: "argv"`, exit code 2). A request may be pretty-printed over several lines; fxgraph also takes a JSONL batch (several
  requests, one JSON object per line) and answer one line each.
- **Exit code** 0 with `"status": "ok"`, otherwise 1 (2 for argument errors) with `"status": "error"`.
- **Relative paths** in a request (fxexport `out`) are taken from the tree directory,
  whatever the current directory. Paths in results (`full_result`, `run.run_dir`, `out`) are relative to the tree
  directory too. Absolute paths are accepted subject to each tool’s output-directory restrictions.
- **Output locations.** Use `runs/` for JSON tool outputs. fxexport writes only inside fxsim's own folder, which must be writable.
- **Deterministic runs** reproduce the design results on the same build; timing and run metadata can change. Each export needs a fresh destination, or `"replace": true`, which replaces a whole, unchanged package of fxsim's own and nothing else.
- **Strict requests**: an unknown request field, an unknown field of the design, of a line or of `error`, an unknown
  block parameter or a malformed value is an error, not silently ignored. So are `Infinity` as a sample in `vals`, a field that does not belong beside `ints`, `vals` or `hex`, and `null` for a number: leave the field out. Parameters that Simulink accepts but that do not change the result are taken and not used.
- **Omitted parameters** take the default of a block freshly placed from the Simulink library. Write the ones that matter to you: library defaults may differ from what you expect
  (Relational Operator `<=`, Lookup Table extrapolation `Linear`).
- **Target hardware** (`hw`, the same field in every tool): omitted means the host, `Intel->x86-64 (Windows64)`;
  `{"ProdHWDeviceType": "ASIC/FPGA"}` for FPGA / ASIC targets. Inherited types differ between the two, so give the
  same `hw` to every call that takes it.
- **Parameter overflow** (`hw.ParameterOverflowMsg`, Simulink's diagnostic of the same name): `"error"` (default,
  as in a new Simulink model) refuses a parameter that does not fit its type -- one LSB or more below the minimum,
  or more than one LSB above the maximum -- with `PORT_TYPE_INVALID`; `"warning"` / `"none"` saturate it to the
  type's bound instead. Either way, `parameter_quantization` in the result lists parameters not used as
  written (not all of them, see [Result](GRAPH.md#result)). On the floating-point path a table value or a breakpoint of a lookup table that does not fit its type is refused in both settings (`BAD_PARAM`; with `"warning"` / `"none"` `UNSUPPORTED`). Exported packages support the default only.
- **Fixed step** (`hw.FixedStep`): leave it out and the model steps at the design's one sample
  time, which is also what an exported model writes. If written, it must be that sample time; another is refused where the blocks write a sample time.
  With another step than 1 every Inport must write its `SampleTime`. With `stop_time` write `hw.FixedStep` or the Inports' `SampleTime`;
  with `nsteps` alone an Inport without one runs at 1.
- **Tasking mode** (`hw.SolverMode`): leave it out in a design with one sample rate: it is the same in every mode. With several rates `SingleTasking` is what was compared.
- **Coverage and refusals.** Some blocks accept exact recorded parameter tuples. Others accept combinations inside swept parameter ranges. A sweep checks selected points and may include combinations that have never been tested together. See [HDL coverage](HDL_BLOCKS.md) for examples. Do not work around a refusal by computing values yourself.

## Errors

```json
{"status": "error", "code": "UNSUPPORTED", "where": "design.blocks.L.ExtrapMethod",
 "message": "ExtrapMethod 'Linear' of Lookup1D is not answered by the path that this design takes (left out, it has this library value). That path answers only: Clip. Simulink itself runs a fixed-point table with Clip only: outside the breakpoints the end value is held",
 "input_sha256": "...", "refusal_kind": "not_supported", "next_step": "..."}
```

`where` is a path into the request. Where fxsim knows what to write instead, the refusal also carries `write`: a list of ways, each a list of changes that belong together. A change names a `block` and a `parameter`, or a `field` of the request, and has a `value` to write, `"leave_out": true`, or the right `name`. Another way can be another design, and something else may be refused behind it.

Every error of both tools carries `refusal_kind` and `next_step`:

| `refusal_kind` | Codes | Meaning |
|---|---|---|
| `request` | `BAD_JSON`, `MISSING_FIELD`, `BAD_PARAM`, `BAD_TYPE`, `BAD_INPUT`, `BAD_CONNECTION`, `UNKNOWN_BLOCK_TYPE`, `ALGEBRAIC_LOOP`, `LIMIT_EXCEEDED`, `TIMEOUT`, `OOM`, `FILE_NOT_FOUND`, `OUT_EXISTS` | The request is wrong (or asks for more than is possible) at `where`. Fix it and retry. |
| `simulink_rejects` | `TYPE_MISMATCH`, `PORT_TYPE_INVALID`, `SIM_DIAGNOSTIC` | Simulink rejects this too (or stops the run). Change the types / inputs named in the message. |
| `not_supported` | `UNSUPPORTED`, `UNSUPPORTED_BLOCK`, `UNSUPPORTED_PARAM`, `UNSUPPORTED_RATE`, `UNSUPPORTED_ROUNDING`, `UNSUPPORTED_WIDTH`, `TYPE_UNRESOLVED`, `UNSUPPORTED_EXPORT`, `UNSUPPORTED_STRUCTURE_EXPORT` | Not answered. Use a supported form (the message says which); otherwise report it with a small made-up design that is refused the same way. |
| `defect` | `INTERNAL`, `CORE_FAILED`, `CORE_UNAVAILABLE`, `VERIFY_FAILED`, `UNRELATED_FAILURE`, `EXPORT_ROUNDTRIP_MISMATCH` | A defect of fxsim, except for the cases in [the known limits](../../KNOWN_LIMITS.md). Do not use any number from that call; report it with a small made-up design that shows the fault, not with your own design, data, paths or logs. After `CORE_FAILED`, `"engine": "python"` usually works. |

In refusals of input types `s` / `u` stand for signed / unsigned, `i` for a binary point inside the word, `a` left of it, `n` right of it: `si`, `ua`.

Most errors of fxgraph are also appended to `runs/graph_errors.jsonl`, on your computer only. fxexport keeps no log.

Before you rely on a design, export it with fxexport and run its check script in MATLAB.
