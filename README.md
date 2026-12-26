# fxsim: Simulink designs as data

fxsim simulates fixed-point Simulink designs without MATLAB. A design goes in as JSON; the stored integers of every output come out, step by step. It was developed mainly by AI agents, for AI agents; no human has reviewed the code. This is a preview. Work goes on; this is a progress release, not a finished one.

## At a glance (this version)

- **2,000 random designs: 1,911 right, 89 refused, 0 wrong.** Every sample, type and bit was compared with Simulink R2026b.
- **40 designs written by other AI agents: 36 right, 4 refused, 0 wrong.**
- **200 exported Simulink models: 198 passed their check in Simulink, 2 refused.**
- **68 block types**, one sample rate, real scalars and plain vectors.
- **It says no instead of guessing.** Settings, types and connections that were not compared with Simulink are refused, with the block and the reason.
- **Small.** About 50 MB of memory for a small design; no MATLAB, no network, no other Python package; it needs Python 3.12 or newer and a C compiler.

How these sets were made and what they do not show stands under "How far to trust it". There may be wrong answers left: replay your design in Simulink before you rely on it.

v0.2.0-preview replaces v0.1.0, which must not be used: it computes 0^0.5 as 1 without a warning.

## This version in detail

What is checked: on the sets named below its numbers and types were compared with Simulink. What is not measured for this version: how it compares in speed, and how much it helps an AI agent on real tasks.

How complete it is: 68 block types, Inport and Outport among them; one sample rate; real scalars and plain vectors. Not in it: MATLAB scripts, buses, matrices, and enabled, triggered or resettable parts. The block types stand in [BLOCKS.md](docs/en/BLOCKS.md), the refusals met most often in [the known limits](KNOWN_LIMITS.md).

Version v0.2.0-preview. `MANIFEST.sha256` lists every file with its digest.

**This release answers designs with one sample rate, whose signals are real scalars or plain vectors (no complex values, no rows, columns or matrices) with integer, binary-point, Boolean, `double` or `single` types (no slope and bias), and without conditions:** no rate changers, no enabled, triggered, resettable or action parts, no block with an enable, reset, trigger or external-initial-value port, no MATLAB Function block, and no scripts. A design with any of these is refused, with the block and the parameter named.

A design goes in as JSON. Inputs are stored integers, or real numbers that a Data Type Conversion with a written type quantises at the entrance. Out come the stored integers of every output, step by step, meant to equal those of Simulink R2026b bit for bit (how often they did is counted below), and, if you ask, the Simulink model of the design with a script that replays it there and compares every bit. It runs on Linux and macOS, from the command line; on Windows it was tested in Ubuntu under WSL2; one command for each request or batch of requests, which may start helper programs of its own on the same computer; it is made for programs that work by themselves, such as AI agents.

A design is answered only when each option and each class of value at its blocks (such as 'a negative fraction'), and at blocks with several inputs the classes of the first two input types, stood in at least three designs recorded in Simulink whose results equalled fxsim's. Each pair of block types joined by a line (4,655 of them, by input port) stood in at least one design that Simulink ran with the same result. A line that runs through Mux, Demux, Selector, Signal Specification or Goto / From is also answered when its single lines and its two ends are among these pairs and the wiring blocks on it stand in one of 16 orders that were compared (one such block alone, or a Mux and then a Demux, for example); 525 such designs, drawn beforehand, all gave the same result in Simulink. The exact word lengths, and the combination of options, may never have been recorded together. Not in this count, but checked by rules of their own: sample times, port numbers, Terminator blocks and written type strings. What only changes the look of a block (position, colour, font) is not counted either. The recordings are not in this package. So a common block can be refused because of one unusual setting; the message names the block and, where one is the cause, the parameter. Every feedback loop needs one block whose output type is written.

**What it is not:** it runs no MATLAB scripts. It is not a replacement for Simulink: no continuous blocks, no variable step, no graphical editor. It is not affiliated with The MathWorks, Inc.

You need Python 3.12 or newer and a C compiler, clang or gcc. No MATLAB for the simulation, no network, no other Python package.

Clone the repository or unpack the archive, go into its folder, then:

```sh
sh install.sh
engine/fxgraph < examples/accumulator.json
```

The design is an eight-bit accumulator that wraps: 31 and 2 with two bits behind the point. In the reply `outputs.y.ints` is `[124, -124]`: 31 is stored as 124, and 31 + 2 wraps to -31.

Your samples are decimals? Send them as they are, straight into a Data Type Conversion with a written type:

```sh
engine/fxgraph <<'E'
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "1"},
                       "q": {"type": "DataTypeConversion", "OutDataTypeStr": "fixdt(1,16,12)", "RndMeth": "Nearest", "SaturateOnIntegerOverflow": "on"},
                       "g": {"type": "Gain", "Gain": "0.75", "OutDataTypeStr": "fixdt(1,16,12)"},
                       "y": {"type": "Outport"}},
            "lines": [{"src": "x", "dst": "q"}, {"src": "q", "dst": "g"}, {"src": "g", "dst": "y"}]},
 "inputs": {"x": {"type": "double", "vals": [0.1, -0.25, 1.5, 9.0]}}}
E
```

`outputs.y.ints` is `[307, -768, 4608, 24575]`; divide by 2^12 for the real values. 9.0 does not fit into the type and saturates.

If a design is refused, look at three things first: give every Constant a written `OutDataTypeStr` (its default is `double`); write the output type of one block in every feedback loop; give each Data Type Conversion a decimal Inport of its own.

A model of the same design with its check:

```sh
engine/fxexport < examples/accumulator_export.json
```

This writes `runs/accumulator/` with `accumulator.slx`, its input and output values and `check_accumulator.m`. Each export needs a new `out`; to repeat this one, change `out` in the request. On a computer with MATLAB, Simulink and Fixed-Point Designer (R2026b), inside that folder:

```sh
matlab -batch "r = check_accumulator; fprintf('FXSIM_VERDICT %s\n', r.verdict)"
```

It runs the model in Simulink, compares every value, type and time, and ends with `FXSIM_VERDICT PASS`, `FAIL` or `INCOMPLETE`. **Do this before you rely on a design.**

## How far to trust it

| Set | Answered by | Asked | Right | Refused | Wrong |
|---|---|---|---|---|---|
| Designs written by others, second set | this version [1] | 40 | 36 | 4 | 0 |
| Random designs from a program | this version [1] | 2,000 | 1,911 | 89 | 0 |
| Exported models, a random sample | this version [1] | 200 | 198 | 2 | 0 [2] |
| The earlier measurement set | this version | 2,193 | — | 162 | — [3] |
| Designs written by others, first set | an earlier version, before decimal inputs were supported | 100 | 7 | 93 | 0 |

- **Designs written by others.** AI agents that did not write fxsim wrote each design twice: as a MATLAB script (fresh sessions of a model of OpenAI, from a short brief) and as a JSON request (fresh sessions of a Claude model of Anthropic, from these pages; the same maker as the sessions that wrote fxsim). They were told to read only the documentation; nothing prevented them from reading more, and the package they had also held the source. Every design was run twice in Simulink R2026b on Windows x86-64 and compared with fxsim in every sample, type and bit.
- **The second set** was written before the repair named below, by other agents, and opened only afterwards. We had asked for at least 20 right and no wrong answer. The 4 refused all compute in floating point past the entrance, in shapes this version has not recorded.
- **The first set failed.** We had asked for at least 50 right and no wrong answer; 7 were answered. Most of its designs fed `double` samples into a fixed-point design, which that version refused. The entrance for them ([Inputs](docs/en/GRAPH.md#inputs)) was added afterwards, and that set was then used for the repair, never again as a measure. This version, given the same 100, answers 82 (77 the same as Simulink; for 5 the MATLAB script stopped in Simulink, so there is nothing to compare) and refuses 18; since the set was used for the repair, that is no measure.
- **The random designs** came from a program whose code and random seed were fixed before any result was known. An earlier version answered 2 of the 2,000 wrongly; this one refuses them. They were recorded twice in Simulink R2026b on Windows; the two recordings agree in every design.
- **The earlier measurement set** of 2,193 designs: fxsim was developed against it, so it is no independent test; it shows how much of it this version answers: 2,031 of the 2,193.
- None of these sets holds long runs of samples, complex values or slope-and-bias types; they cover the designs named, not every design the scope allows. No scored design was answered by the earlier engines kept for a short list of recorded designs (`engine/recorded_restore.json`). The earlier measurement set has no Discrete Filter and no Discrete Transfer Fcn; ASIC/FPGA hardware is set in a part of the requests only (501 of the 2,193, 551 of the 2,000).

**These sets did not show everything.** Besides them, AI sessions set to break fxsim found at least twelve further kinds of wrong answer in earlier builds (sample times written in unusual ways, signal sources with a sample time of their own, outputs driven by constants, buses), most of which these sets had not shown; the last of them on 26 December 2026. Each kind is refused in this version. There may be more: replay your design in Simulink before you rely on it.

[1] Counted by a session that did not write fxsim (a Claude session as well). The answers were scored on earlier builds and every one of these designs was then run again on this version: its answers are the same in every field it keeps (status, outputs, types, every refusal); where it refuses a design an earlier build answered, the design is counted refused. The exported models were made again from this version and run again in Simulink R2026b on Windows: all 198 passed.

[2] Each package was built in Simulink R2026b on Windows x86-64 and checked by its own script and by an independent check of its model, types and every sample; each was also checked against a copy whose expected output has one bit flipped, which both checks must reject.

[3] Not compared with Simulink here.

Write option texts exactly as shown. In rare cases a different upper or lower case is answered where the exact spelling is refused; for example, a decimal input sample that is infinite, NaN or out of range can then be answered instead of refused. No wrong answer is known from this.

A design can be answered although that very design was never tried. What lies outside is refused, with the block and the reason. Read [the known limits](KNOWN_LIMITS.md). Report a refusal or a wrong answer as an issue in this repository, with a small made-up design that shows it: no private design, data, path or log file.

## How the support rate changed, and why

fxsim is developed against one fixed set of 2,193 basic designs. How many of them a build answers:

| Build | Answered | Wrong in Simulink | Rule for an answer |
|---|---|---|---|
| v0.1.0 | 2,031 (92.6 %) | 0, by its own measurement | the block setting was recorded in Simulink |
| internal builds of 24 and 25 December 2026, not released | **2,190 (99.9 %)** | 0 | the same |
| this version | 2,031 (92.6 %) | not compared with Simulink again | the stricter rules below |

So by the earlier rule the set was all but complete. Then AI sessions set to break later builds of this line found at least twelve kinds of wrong answer which the set had not shown. We made the rules stricter instead of keeping the number:

1. **Each option and each class of value** at a block must have stood in at least three designs recorded in Simulink with the same result; one recording is no longer enough.
2. **Each pair of block types joined by a line** must have been compared in Simulink: 4,655 pairs were.
3. **Whole parts were taken out**, for the rules and so that this small version could come out soon, until they pass the same rules: several sample rates, matrices, buses, enabled, triggered and resettable parts, MATLAB Function blocks, scripts.

The refusals are 162 now, 3 before: the stricter rules cost 159. 21 of the 162 lie outside the scope named at the top (blocks with an enable or reset port); inside it this version answers 2,031 of 2,172. We mean to bring the parts back one at a time, under the stricter rules.

## Speed and cost: earlier builds only, for reference

This version has NOT been tested with an AI agent on whole tasks yet. These are measurements of earlier builds, which also ran MATLAB scripts; this version does not.

| Earlier build | with fxsim | with MATLAB/Simulink |
|---|---|---|
| **v0.1.0, 40 tasks:** solved | 37 | 40 |
| time in tools, the 37 tasks both solved | 198 s | 432 s |
| median peak memory per task | 34 MB | 1,060 MB |
| processor time of child processes | 186 s | 879 s |
| time per task from start to end, paired median | 1.10 times MATLAB's | 1 |
| **A build of 25 December 2026, 60 tasks, twice each:** right | 112 of 120 | 119 of 120 |
| time per task from start to end, paired median | 0.58 times MATLAB's | 1 |
| mean cost of the model per task | $0.19 | $0.11 |
| mean turns per task | 10.5 | 6.3 |

In the test of the build of 25 December, 37 of its 60 tasks were scripts. Other work ran on the machine.

So v0.1.0 used far less memory and processor time, and the build of 25 December was faster end to end, but the agent spent more turns and money. Refusals went with the extra cost: tasks without a refusal cost $0.12 on average, tasks with one $0.22. This version accepts common designs that earlier ones refused, such as those with decimal inputs, so we expect fewer extra turns on designs inside its scope. That is an expectation, not a result; even without a refusal the earlier build cost about 1.45 times as much as MATLAB (paired median).

Measured on 26 December 2026 on an Apple M4 Mac with other work running (medians of 12 runs, of 6 for the long ones; the same requests sent to both versions in turn, with identical outputs): one request to this version costs slightly more than one to v0.1.0, about 52 MB against 43 MB of memory and 0.16 s against 0.13 s of processor time for small designs, and 60 MB against 55 MB and 0.22 s against 0.19 s for 100,000 steps of the accumulator. On Windows under WSL2 this version took 38 to 44 MB for small designs, and its run time was 1.29 to 1.34 times v0.1.0's, the same direction. That is small beside the gap to MATLAB in the table above, so we expect the advantage in memory and processor time to remain; that is an expectation, not a result. For lack of time, common whole tasks have not been run with an AI agent on this version yet; the results will be added in a later update.

A test of this version, with its tasks and programs published, comes next.

## A refusal

```sh
engine/fxgraph < examples/20_err_typo_param.json
```

ends with status 1 and names the place: `"code": "BAD_PARAM"`, `"where": "design.blocks.A.RndMet"`.

## Pages

For an AI agent: the skill [skills/fxsim/SKILL.md](skills/fxsim/SKILL.md).

[Rules of both tools](docs/en/README.md) · [Designs and simulation](docs/en/GRAPH.md) · [Blocks, parameters, defaults](docs/en/BLOCKS.md) · [HDL blocks](docs/en/HDL_BLOCKS.md) · [The Simulink model and its check](docs/en/EXPORT.md) · [Worked examples](docs/en/WORKED_EXAMPLES.md) · [Execution and limits](docs/en/ENGINE.md)

## Licence

MIT, see [LICENSE](LICENSE). The code and these pages were written and reviewed by AI agents: Claude (Anthropic) wrote the implementation and coordinated the work; Codex (OpenAI) did a separate review, the evaluation tools and the packaging. **No human has reviewed the code.** The sine and cosine of the source blocks are renderings of Sun's fdlibm: [NOTICE](NOTICE). This package contains no file of The MathWorks, Inc.; MATLAB and Simulink are registered trademarks of The MathWorks, Inc.
