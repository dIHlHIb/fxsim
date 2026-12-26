# fxexport: build a Simulink model and a one-command check

**This release answers designs with one sample rate, whose signals are real scalars or plain vectors (no complex values, no rows, columns or matrices) with integer, binary-point, Boolean, `double` or `single` types (no slope and bias), and without conditions:** no rate changers, no enabled, triggered, resettable or action parts, no block with an enable, reset, trigger or external-initial-value port, no MATLAB Function block, and no scripts. A design with any of these is refused, with the block and the parameter named.

A form described on this page can still be refused: a design is answered only when each option and each class of value at its blocks, and at a block with several inputs the classes of the first two input types, stand in at least three recordings. The exact word lengths, and the combination of options, may never have been recorded together. Not in this count, but checked by rules of their own: sample times, port numbers, Terminator blocks and written type strings. What only changes the look of a block (position, colour, font) is not counted either. The message names the block and, where one is the cause, the parameter.

`python3 -I engine/fxexport < request.json` turns an fxsim design into a new Simulink model (`.slx`) together with
the inputs, the outputs fxsim computed, and a self-contained MATLAB script that replays the inputs in Simulink and
compares every output sample and every compiled data type bit for bit. Ground rules and errors: [README.md](README.md).

Use it as the last step of the workflow: design and simulate in fxsim, export, run the check script in MATLAB.

**In short, for whoever hands the package over:** the check script simulates the exported model in Simulink on the
packaged inputs and compares, bit for bit, every output sample and the compiled data type of every design block with
what fxsim computed. `PASS` means all of them are equal, so Simulink R2026b computes exactly what fxsim computed
for these inputs (for other inputs, re-export). You need no MATLAB to export; the person or job running the script
needs MATLAB, Simulink, Fixed-Point Designer and the toolboxes used by the model.

## Request

```json
{"name": "iir1", "out": "runs/export/iir1",
 "design": {"blocks": {...}, "lines": [...]},
 "inputs": {"x": {"s": 1, "wl": 16, "fl": 14, "ints": [100, -2000, 16383]},
            "en": {"type": "boolean", "ints": [1, 0, 1]}},
 "nsteps": 3, "hw": {}}
```

| Field | Meaning |
|---|---|
| `name` | model name: 1 to 50 ASCII letters, digits or underscores, starting with a letter; choose a name that is no MATLAB function or keyword: a keyword (`end`) is refused; with the name of a function the model is written, but it does not run (`simulink`, `fixdt`, `timeseries`, `get_param`) or its check fails (`sum`, `sin`, `true`, `eps`, `jsondecode`) |
| `out` | a **new** directory for the package, inside the tree. Relative paths resolve against the tree directory; an existing directory is refused (`OUT_EXISTS`) |
| `design`, `inputs`, `hw` | exactly as for fxgraph ([GRAPH.md](GRAPH.md)); a boolean design input is `{"type": "boolean", "ints": [0, 1, ...]}` |
| `nsteps` / `stop_time` | as for fxgraph ([GRAPH.md](GRAPH.md)) |

Terminator blocks of the request are not written into the model; the signals that ended in them are left unconnected there,
and the manifest and the reply name them under `terminators_left_out`.

- **Vector inputs** are given element by element: `"x[1]": {...}, "x[2]": {...}`, all of one type. The Inport may
  declare `PortDimensions`; if it does not, the width is taken from the elements given and written on the Inport.
- **`hw.ParameterOverflowMsg`**: leave it out (Simulink's default, `error`: a parameter that does not fit its type
  stops the run, in fxsim and in Simulink). `warning` / `none` are refused at export (`UNSUPPORTED_EXPORT`).
- **`hw.SolverMode`**: leave it out. The model is saved with `SingleTasking`; with one sample rate every mode gives the same.
- **`hw.ProdEqTarget`**, `ProdIntDivRoundTo`, `ProdWordSize`, `ProdShiftRightIntArith`, `ProdBitPerChar`, `ProdBitPerShort`, `ProdBitPerInt`, `ProdBitPerLong`, `ProdBitPerLongLong`, `ProdLongLongMode`: refused, leave them out; in Simulink the device fixes them.

Export validates its own request and stimulus. A simulation refusal propagated from fxgraph retains its code and an `engine:` message prefix.

## The package

| File | Contents |
|---|---|
| `<name>.slx` | the model: your design inside a subsystem `DUT`, fed by named root Inports in declaration or explicit Port order |
| `<name>_io.json` | the inputs (bit patterns, exact decimal integers), every expected output sample with its type, the compiled type of every design block, every block parameter written, the model settings to verify, the model's sha256 |
| `check_<name>.m` | the self-contained check script (requires the native products used by the model) |
| `manifest.json` | the file digests and the export's own information (below) |

The exported SLX carries no ReleaseInfo record. Simulink R2026b opens, compiles and runs it without one, with the saved solver, step and stop time and without a warning: designs were run with and without the record and gave the same settings, types, words and times. The creator field identifies fxsim.

## Running the check

The result gives two commands:

- `check_command`, for an interactive MATLAB session (the script does not run while a model of the package's name is open: it ends with `INCOMPLETE`, reason `MODEL_ALREADY_OPEN`, and closes nothing of yours; save and close that model, then run it again): `cd('<package path>'); r = check_<name>; fprintf(...)`.
  The path is absolute, so MATLAB's own current directory does not matter.
- `check_batch_command_here`, for a terminal or a script: `matlab -batch "..."`, to run from inside the package directory. It holds no path,
  so it also works after copying or moving the package (`check_command` keeps the original location).

Every command prints, after the script's JSON line, one fixed line: `FXSIM_VERDICT PASS`, `FXSIM_VERDICT FAIL` or
`FXSIM_VERDICT INCOMPLETE`. **Read the verdict line.** On macOS, MATLAB R2026b can return process status 0 after a failed model check.

The script prints one JSON line and returns the same record as `r`; the commands add the `FXSIM_VERDICT` line from
`r.verdict`. Use the packaged `docs/en/read_verdict.py` with the model name and --package pointing to the checked directory. A successful result binds the native receipt to the manifest, its three files and the exact coverage counts.

| `verdict` | Meaning |
|---|---|
| `PASS` | every output sample and every compiled type equal fxsim's, and any compile or simulation warnings passed the package’s warning checks |
| `FAIL` | the check failed. Read `reason` and `first_diff`. A sample mismatch includes the output, step, expected and actual values. A package or MATLAB error can occur before the first sample |
| `INCOMPLETE` | no difference was found, but something, or everything, could not be compared (`reason` says what) |

Only `PASS` verifies the package. Before it opens the model the script checks that the model file and the io file hash to
the sha256 in `manifest.json` (`PACKAGE_DIGEST_MISMATCH` otherwise: an io file from another package, or an edited
one), then that every sample's decimal integer in the io file is the value of its bit pattern in the declared type
(`IO_INCONSISTENT` otherwise, even when the digest was recomputed after the edit). It also checks its own inputs
(rebuilt from the bit patterns and compared bit for bit) and that the model file is the one exported (sha256).

- **Further output ports.** A block with more than one output port has each further port's compiled type checked
  on its own. A port without an expected type leaves the verdict at `INCOMPLETE`. An expected port the block does not have, or one
  listed twice, is a `FAIL` (`PORT_SET_MISMATCH`): every expected type must be one Simulink showed.
- **Warnings.** Warnings are switched on for the check and restored afterwards. An unlisted warning while compiling
  (`COMPILE_WARNING`) or simulating (`SIM_WARNING`, for example a failing Assertion) is a `FAIL`. One such case leaves the model right: a Multiport Switch with ports that its control type can never choose is a `FAIL` because Simulink warns of them (`MPSwitchDeadPorts`). If MATLAB does not let the script read its list of warnings, the verdict is `INCOMPLETE` (`WARNINGS_UNREADABLE`).
- **Fresh build every run.** A cached build hides compile-time warnings. So the script builds into a new temporary cache and code generation folder
  (deleted at the end, MATLAB's own settings restored) and runs `clear mex` before compiling. Two side effects:
  every run regenerates the model's code (a few seconds more), and `clear mex` unloads every MEX file loaded in the
  MATLAB session the script runs in (they load again when next used). Run the check in its own session
  (`check_batch_command_here`) if that matters.
- **Defaults compared with the library.** A `PASS` also needs the defaults that the export filled in and lists for this comparison to equal a freshly placed library block in your
  Simulink (`io.json` `library_defaults`: block, library path, parameter, value). A difference is a `FAIL`
  (`ASSUMED_DEFAULT_NOT_LIBRARY`, `first_diff` names the block, the parameter, the package value and the library
  value). Defaults that are not compared stand in the manifest under `library_defaults_unchecked` and `library_deviations`; those of a Discrete Filter and a Discrete Transfer Fcn are written but not listed. Without this step a drifted fxsim default would pass, because the expected outputs were computed with the
  same drifted value. A library block that cannot be placed, or that lacks the parameter, leaves the verdict at
  `INCOMPLETE` (`LIBRARY_DEFAULT_UNCHECKED`). The verdict counts the comparisons in `library_defaults_checked`; the manifest's `library_defaults_checked_in_simulink` is only the number still to be made.
- **What `PASS` does not say.** `PASS` means the model equals the package's own expectation, and (with the step
  above) that the defaults it compared are Simulink's. It does not compare the model with your request: keep
  `manifest.request_sha256` (below) to tie a package to the request it came from.
  The generated checker verifies the request and exported design hashes against the two values recorded
  when it was generated. Defaults and observations can change the exported design hash.
- **observe.** Observing internal blocks adds outputs and changes nothing else in the design: a design the engine
  refuses is refused with or without `observe`.

## Floating-point designs that can be exported

A fixed-point design whose `double` or `single` Inports go straight into a Data Type Conversion with a written type is exported like any other.

Verified export supports the recorded single-rate, fixed-input 1-D lookup configurations with an inherited double result. It also supports single-rate floating-point designs of Constant, Data Type Conversion, Gain, Sum, Product, Abs, Unary Minus, MinMax, Switch, Unit Delay and Discrete-Time Integrator blocks, and 1-D / 2-D Lookup Tables outside those lookup programs, within a domain built from natively checked packages (`engine/float_export_domain.json`). The domain is checked axis by axis, not design by design. Each of these must occur in some checked package: every block's input and output type classes (double, single, fixed point, boolean) per host / ASIC target, every parameter name per block type, every block's enumerated settings (operator string, function, criteria, method, lookup interpolation / extrapolation / last-table-value / rule priority, rounding, saturation), every data type parameter's kind, the hardware settings, and the IEEE word classes at the root ports (zero, -zero, subnormal, normal, infinite). Every numeric value must lie in an interval spanned by at least two checked packages: parameters per block type, every element of a lookup table or breakpoint list and its size, fixed-point word and fraction lengths, binary exponents of root words, and sample, block and port counts. An axis on which the checked packages show a single value is refused. No signal may hold a NaN sample anywhere in the run, because NaN bits depend on the host CPU. Root double / single inputs are carried as IEEE words (`type` and `hex` in the I/O file) and fed bit for bit. Anything outside the domain is refused with `UNSUPPORTED_EXPORT` ("no verified export for this floating-point design" and the axis or value), with one exception: a single-rate design of the blocks above, Relational Operator and Saturation among
them, that the C core computes is exported when its hardware setting, its root words' classes and exponents and its sample, block and port counts lie in the domain and no signal holds a NaN, no value of 2^60 or more goes into a fixed-point type, no division by zero occurs and no MinMax meets +0 and -0 at one step. Integrators and lookups on floating-point inputs stay inside the domain. Lookup Tables with fixed-point inputs straight into untyped Outports are exported too, except method Above. A double output carries one 16-digit IEEE binary64 word per sample in `hex`, a single output one 8-digit binary32 word. The checker compares every word, including the sign of zero. Fixed-point outputs carry stored integers and bit patterns.

## Result

`{"status": "ok", ...}` with:

| Key | Contents |
|---|---|
| `out`, `out_abs` | the package directory, relative to the tree and absolute |
| `files` | every package file with its sha256, `manifest.json` included |
| `check_command`, `check_batch_command_here`, `verdicts` | see "Running the check" |
| `assumed_defaults` | per block, the parameters your design left out and the value used for each: the export writes exactly these values into the model, so Simulink computes with what fxsim computed. Exception: what is left out of a Discrete Filter or a Discrete Transfer Fcn is written too, but not listed here |
| `dropped_parameters` | layout / presentation parameters of your design that are not written |
| `request_sha256` (manifest) | sha256 of your request's `design`, without its Terminators and their lines, in fxexport's canonical JSON (keys sorted, no spaces). `design_sha256` is the design after the export wrote library defaults out and added observation blocks. The two can be equal although defaults were filled in: read `assumed_defaults` for that. Neither covers the order in which the blocks are written (the order of the outputs without a `Port` follows it), nor `hw`, nor the inputs: two different packages can carry the same value. To name a package, take the digest of its `manifest.json` |
| `library_deviations` (manifest) | parameters written on purpose with a value other than the library block's, each with the reason (today: a Lookup's `InputSameDT` 'off') |
| `library_defaults_unchecked` (manifest) | defaults written for block types without a recorded library path: the check cannot compare them |
| `roundtrip` | the export's self-check (below) |
| `outputs`, `blocks`, `multirate`, `hw_profile` | a summary of what was exported |
| `outputs` (result and manifest) | one row per root output port, the same in the result and in `manifest.json`: `port`, `root_block`, `width` (signal elements, with each complex element counted once), `samples` (per element), and each output's compiled `type` (`s,wl,fl`, `boolean` or the supported `double` result) and clock: `period` and `offset` in model-time units, the values `<model>_io.json` gives for that port and the compiled sample time `[period offset]` the check expects of its root Outport. It gives the base step and offset 0 |

## The self-check

Before writing anything, the export reads the model it built back with fxsim's own `.slx` reader, compares every
block and line and the parameters it reads back with your design (a few, such as those of an Outport, are left out or checked on their own), re-simulates it and compares every compiled type and every output sample
with the original run. Any difference is `EXPORT_ROUNDTRIP_MISMATCH` and no package is written: that is a defect of
the export, not of your design; report it with `input_sha256`.

## What the model looks like

- Each design block is written as the Simulink library block it stands for, with the dialog parameters fxsim used,
  including library defaults for the parameters your design omitted.
- The checker binds fixed-point or logical Dataset signals to the named root Inports. Each Inport has an explicit sample time.
- In a scalar, single-rate design, an Outport inside `DUT` whose driver lies on a feedback loop is written with its
  compiled type. Simulink otherwise types a loop whose types are all inherited differently once its output leaves a
  subsystem through an `Inherit: auto` port. Every other DUT Outport keeps `Inherit: auto`, as the design has it: a
  typed one would be a constraint Simulink checks against the driver's own rule. An Outport driven by a block with
  several outputs keeps `Inherit: auto` too.
- An Extract Bits that takes one bit of a signed input makes Simulink warn while compiling
  (`SimulinkFixedPoint:util:sfix_dtpropBitLess`: the field is widened to two bits inside the block). The package
  lists that warning under `warnings_allowed` (id and blocks), and the check passes over a warning with that id whose
  message names one of those blocks; values and types are compared as usual. An unlisted warning still fails the check.
- Other allowed warnings include a Switch whose control is boolean
  (`Simulink:blocks:SwitchIgnoringThreshold`: Simulink ignores the criterion and threshold) and a Demux of 4 elements
  into 3 outputs (`Simulink:blocks:MuxNonuniformDistribution`), and a Multiport Switch with `DiagnosticForDefault`
  `Warning` whose control selects no data port (Simulink takes the default port and warns: a contiguous switch
  `Simulink:blocks:MPSwitchControlInputOORIndexValue`, 'Specify indices' `Simulink:blocks:MPSwitchInvalidControlPortValue`). A fixed-point Direct Lookup Table whose recorded indices clamp under `Warning` can list both DirectLookup index-out-of-range warning IDs. The check's `warnings_allowed` reports the allowed ids it met, at compile or run
  time.
- Overflow warnings: the exported model is saved with `IntegerOverflowMsg` and `IntegerSaturationMsg` `none`, so
  Simulink gives no run-time overflow warning on it (native package checks of wrapping and saturating designs show
  none). Under Simulink's default diagnostics (`warning`) a block that wraps warns
  `SimulinkFixedPoint:util:Overflowoccurred` (a Sum of builtin integers of one type:
  `Simulink:DataType:WarningOverFlowDetected`), one that saturates `SimulinkFixedPoint:util:Saturationoccurred`. The
  export runs the engine's overflow diagnostics once more and lists each warning it predicts
  under `warnings_allowed` for its block, so a check that runs
  the model with the default diagnostics passes over them; any other warning is not allowed.
- The model's diagnostics are Simulink's defaults where they change results: `ParameterOverflowMsg` and
  `ParameterDowncastMsg` are `error`, and the check script verifies both. `ParameterPrecisionLossMsg` is `none`
  (it only reports an inexact parameter such as a gain of 0.3; with the default `warning` such a precision-loss warning would fail the check).
- Vector designs, counters and the bit-operation blocks are exported as their recorded
  Simulink forms.

## Refusals

`UNSUPPORTED_EXPORT` (`refusal_kind: not_supported`) means that this part cannot yet be
written as a model whose check script verifies it. Change what `where` / `message` name, or keep that part verified
in fxsim only. Among them:

- a block or parameter value without an export template (the message names it). Memory, SRFlipFlop, SaturationDynamic, RateLimiterDynamic and
  DiscretePIDController are no block types of this version at all (`UNKNOWN_BLOCK_TYPE`): build them from a delay, a Switch, a MinMax and sums;
- hardware settings other than the device defaults of the supported devices;
- single-rate designs whose inputs have different periods or offsets;
- a design without an output to compare (a supported internal `observe` signal can supply an output), or whose simulation gives no samples to compare.

| Code | `refusal_kind` | Meaning |
|---|---|---|
| `UNSUPPORTED_EXPORT` | `not_supported` | see above |
| `EXPORT_ROUNDTRIP_MISMATCH` | `defect` | the self-check failed; no package was written; a defect, except for the cases in [the known limits](../../KNOWN_LIMITS.md) |
| `OUT_EXISTS` | `request` | `out` already exists; give a new directory |
| `BAD_INPUT` | `request` | an input record is in none of the accepted forms |
| any fxgraph code | as in [README.md](README.md) | the design itself was refused by the engine |

Every error result carries `refusal_kind` and `next_step`, like every other tool.

## Common refusals and how to rewrite the design

The engine refuses what Simulink was not recorded doing, rather than guessing. The refusals an agent meets most
often, with the change that is accepted (the message always names the block and parameter):

| Refusal (message excerpt) | Rewrite |
|---|---|
| `hw.ParameterOverflowMsg 'none' ...` (`UNSUPPORTED_EXPORT`) | leave `ParameterOverflowMsg` out; give parameters that fit their types |
| `... does not fit ...` / `PORT_TYPE_INVALID` on a parameter | the parameter overflows its type (Simulink stops too): widen the type or change the value |
| `a line enters input 3 of a Mux with 2 inputs` | write the Mux's `Inputs` (a count, or a list of widths such as `[2 1 1]`) |
| `Demux: width 5 not divisible by 2` | give `Outputs` as a list of widths (`[3 2]`, or `[-1 2]`: -1 takes the rest) |
| `Multiport Switch with a vector control` | use a scalar control (one port picked for every element) |
| `Selector: one dimension only` | split the selection into one-dimensional Selectors |
| `a counter type without integer bits ... CountInit ...` | start the HDL Counter at 0, or give the count type an integer bit |

Successful exports include a replay checker. An export without input samples (`model_only`, or `auto` with no `inputs`) is driven by a generated typed stimulus when every root Inport has an explicit fixed-point, integer or boolean `OutDataTypeStr` and the step count or stop time is known; the reply says `"stimulus": "synthetic"` and the package carries the usual checker. Otherwise, or when that verified export is refused, the request returns `UNSUPPORTED_STRUCTURE_EXPORT` (with the refusal it met) before writing files; supply typed input samples.

