# fxexport: build a Simulink model and a one-command check

**This version answers designs whose signals are real scalars or plain vectors, with integer, binary-point, Boolean, `double` or `single` types; with one sample rate, or several in the shapes that were compared; and enabled, triggered or resettable parts in a few shapes.** No matrices, no complex signals, no MATLAB Function block, no scripts. See [what is new](NEW.md) and [what is refused](REFUSED.md); the reply to your own request is what holds.

`python3 -I engine/fxexport < request.json` turns an fxsim design into a new Simulink model (`.slx`) together with
the inputs, the outputs fxsim computed, and a self-contained MATLAB script that replays the inputs in Simulink and
compares the outputs, the types and the times. Ground rules and errors: [README.md](README.md).

**An export has one of three forms. Look at the reply first:**

| Reply | Files | Run it | What `PASS` compares |
|---|---|---|---|
| no `format`: **a package** | `NAME.slx`, `NAME_io.json`, `check_NAME.m`, `manifest.json` | `check_batch_command_here`, inside `out` | values, types and times of every output, the compiled types, settings and parameters; a warning of Simulink that the package does not list is no `PASS`; exactness: see below |
| `"format": "script"`: **a script** | `main.m` only; it builds the model itself | `matlab -batch "run('main.m')"`, inside `out` | values, types and times of the outputs, in some scripts of signals inside too; not warnings; which settings it looks at differs. It prints `NAME PASS` or `NAME FAIL` with the reason |
| `"format": "script"`, `"draft": true`: **a script for a Discrete PID Controller** on fixed-point signals, only with `"mode": "script"` in the request | `main.m` only | `check_command` | values, type and times of the one output |

This page speaks of packages where it says nothing else.

**What a package's check compares exactly, and what within a margin.** Exactly: every output value by its bit pattern, the number of samples, and of an output's type the sign, the word length, the fraction length and the bias. Within a margin: the slope of an output type that is no power of two, to 4 units in the last place of a `double`; and the sample times, to 8 such units, which must also be finite and rising.

Use it as the last step of the workflow: design and simulate in fxsim, export, run the check script in MATLAB.

**In short, for whoever hands a package over** (a script checks less, see above): the check script simulates the exported model in Simulink on the
packaged inputs and compares them with what fxsim computed. `PASS` covers these samples only (for other inputs,
re-export): the output words are equal, and the listed types, the exemptions and the warnings are as the package says. You need no MATLAB to export; the person or job running the script
needs MATLAB, Simulink, Fixed-Point Designer and the toolboxes used by the model.

## Request

```json
{"name": "delay_demo", "out": "runs/export/delay_demo",
 "design": {"blocks": {"x": {"type": "Inport", "SampleTime": "1"}, "b": {"type": "UnitDelay"}, "y": {"type": "Outport"}},
            "lines": [{"src": "x", "dst": "b", "dport": 1}, {"src": "b", "dst": "y", "dport": 1}]},
 "inputs": {"x": {"type": "fixdt(1,16,14)", "ints": [100, -2000, 16383]}}}
```

| Field | Meaning |
|---|---|
| `name` | model name: 1 to 50 ASCII letters, digits or underscores, starting with a letter (for a PID draft at most 48, and so for the names of its blocks); choose a name that is no MATLAB function or keyword: a keyword (`end`) is refused; with the name of a function the model is written, but it does not run (`simulink`, `fixdt`, `timeseries`, `get_param`) or its check fails (`sum`, `sin`, `true`, `eps`, `jsondecode`) |
| `out` | a **new** directory for the package, inside the tree. Relative paths resolve against the tree directory; an existing directory is refused (`OUT_EXISTS`), unless you write `"replace": true` and it holds a whole, unchanged package of fxsim's own |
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

Export validates its own request and stimulus. A refusal of the simulation keeps its `code`, `where` and `message`.

## An output driven by constants

Simulink gives an output that only Constants drive the sample time Inf and logs it once, at t = 0; the reply warns in `port_warning`. A job that asks for a sample at every period is not met by it. With `SampleTime` = the period at every Inport and at every Constant that leads to it the output runs at the period; on fixed-point signals fxsim answers this where only Gain, Sum, Data Type Conversion, Mux, Demux, Selector or Unit Delay stand between:

```json
{"name": "limit_demo", "out": "runs/export/limit_demo",
 "design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.1"}, "g": {"type": "Gain", "Gain": "2", "ParamDataTypeStr": "fixdt(1,16,8)", "OutDataTypeStr": "int16"}, "y": {"type": "Outport"},
                       "c": {"type": "Constant", "Value": "3", "OutDataTypeStr": "int16", "SampleTime": "0.1"}, "limit": {"type": "Outport"}},
            "lines": [{"src": "x", "dst": "g"}, {"src": "g", "dst": "y"}, {"src": "c", "dst": "limit"}]},
 "inputs": {"x": {"type": "int16", "ints": [1, 2, 3]}}}
```

**Before you hand in, hold `ports` in the reply of `fxexport` against the job, line by line:** number, name, type, width, sample time. A port's number is the order in which the Outports are declared in `blocks`, unless you write `Port`; the same holds for the Inports. `ports` has two lists, `inputs` and `outputs` (for a PID script it is a text that begins with `not told`: compare the ports by hand); the fields of a line: `number`, `name`, `type`, `width`, `sample_time`. `sample_time` is text; in a script 0.1 stands as `0.10000000000000001`, the same number. The list is read from the file just written. A script numbers all its blocks `b1`, `b2` and so on, the ports among them: there each line of `ports` has a field `block` too, such as `b2`, and `ports_note` says why. The script closes the model it built without saving it, so there is nothing to rename or to hand in as a model afterwards. If your job asks for a model file with your names, you need the `.slx`: it is written where the reply has no `format`, and it has the names of your design. A design without an Inport whose period is not 1 gets no `.slx`, but the check script at the written period; for a time-based Pulse Generator that script runs at step 1 and fails its check ([known limits](../../KNOWN_LIMITS.md#checks-and-port-numbers)).

## The package

| File | Contents |
|---|---|
| `<name>.slx` | the model: your design inside a subsystem `DUT`, fed by named root Inports in declaration or explicit Port order |
| `<name>_io.json` | the inputs (bit patterns, exact decimal integers), every expected output sample with its type, the compiled types and the blocks exempt from that check, every block parameter written, the model settings to verify, the model's sha256 |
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
| `PASS` | on these samples every output word equals fxsim's, the listed types and the times agree within the margins above, and any compile or simulation warnings passed the package’s warning checks |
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
| `request_sha256` (manifest) | sha256 of your request's `design` as you sent it, Terminators and their lines included, in fxexport's canonical JSON (keys sorted, no spaces). `design_sha256` is the design after the export wrote library defaults out and added observation blocks. The two can be equal although defaults were filled in: read `assumed_defaults` for that. Neither covers the order in which the blocks are written (the order of the outputs without a `Port` follows it), nor `hw`, nor the inputs: two different packages can carry the same value. To name a package, take the digest of its `manifest.json` |
| `library_deviations` (manifest) | parameters written on purpose with a value other than the library block's, each with the reason (today: a Lookup's `InputSameDT` 'off') |
| `library_defaults_unchecked` (manifest) | defaults written for block types without a recorded library path: the check cannot compare them |
| `ports`, `ports_note`, `port_warning` | the root ports as written, and a line for each output driven by constants alone: see [above](#an-output-driven-by-constants) |
| `roundtrip` | the export's self-check (below) |
| `outputs`, `blocks`, `multirate`, `hw_profile` | a summary of what was exported |
| `outputs` (result and manifest) | one row per root output port, the same in the result and in `manifest.json`: `port`, `root_block`, `width` (signal elements, with each complex element counted once), `samples` (per element), and each output's compiled `type` (`s,wl,fl`; for a type with a slope `s,wl,fl slope S`, for example `1,16,15 slope 5.859375e-05`: real value = stored integer times S, cut the text at the first space before you split it at the commas; `boolean` or the supported `double` result) and clock: `period` and `offset` in model-time units, the values `<model>_io.json` gives for that port and the compiled sample time `[period offset]` the check expects of its root Outport. It gives the base step and offset 0 |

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

- a block or parameter value without an export template (the message names it). RateLimiterDynamic is no
  block type of this version at all (`UNKNOWN_BLOCK_TYPE`): build it from a delay, a MinMax and sums;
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

The engine refuses most of what Simulink was not recorded doing. The refusals an agent meets most
often, with the change that is accepted (read `code`, `where` and `message`):

| Refusal (message excerpt) | Rewrite |
|---|---|
| `hw.ParameterOverflowMsg 'none' ...` (`UNSUPPORTED_EXPORT`) | leave `ParameterOverflowMsg` out; give parameters that fit their types |
| `... does not fit ...` / `PORT_TYPE_INVALID` on a parameter | the parameter overflows its type (Simulink stops too): widen the type or change the value |
| `a line enters input 3 of a Mux with 2 inputs` | write the Mux's `Inputs` (a count, or a list of widths such as `[2 1 1]`) |
| `Demux: width 5 not divisible by 2` | give `Outputs` as a list of widths (`[3 2]`, or `[-1 2]`: -1 takes the rest) |
| `Multiport Switch with a vector control` | use a scalar control (one port picked for every element) |
| `Selector: one dimension only` | split the selection into one-dimensional Selectors |
| `a counter type without integer bits ... CountInit ...` | start the HDL Counter at 0, or give the count type an integer bit |

Successful exports include a replay checker. An export without input samples (`model_only`, or `auto` with no `inputs`) is driven by a generated typed stimulus when every root Inport has an explicit fixed-point, integer or boolean `OutDataTypeStr` and the step count or stop time is known; the reply says `"stimulus": "synthetic"` and the package carries the usual checker. That takes types of at most 64 bits and 1 to 4,096 samples for each Inport; beyond that supply your own samples. Otherwise, or when that verified export is refused, the request returns `UNSUPPORTED_STRUCTURE_EXPORT` (with the refusal it met) before writing files; supply typed input samples.

