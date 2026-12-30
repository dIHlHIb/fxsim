# fxsim: Simulink designs as data

中文：[docs/zh/README.md](docs/zh/README.md)

fxsim simulates discrete fixed-point and many floating-point Simulink designs without MATLAB. A design goes in as JSON; the values of every output come out, step by step, meant to equal those of Simulink R2026b bit for bit; and, if you ask, the Simulink model of the design with a script that checks it there. It was developed mainly by AI agents, for AI agents; **no human has reviewed the code.** This is a preview: **replay your design in Simulink before you rely on it.**

## Results

**Whole design jobs, the same AI agent with fxsim and with MATLAB** (24 of the 180 jobs below, run again for the clock only, right and wrong not judged there; one computer, middle values; [how it was measured](docs/en/WHOLE_JOBS.md)):

| | with fxsim | with MATLAB R2026b |
|---|---:|---:|
| time the tools ran (the agent's calls of fxsim, or of MATLAB with its start) | **5.7 s** | 58 s |
| processor time | **4.5 s** | 74 s |
| most memory held | **111 MB** | 2,688 MB |
| whole session, with the waiting for the model | **120 s** | 212 s |

The model cost about the same on both sides.

**Block by block against Simulink:** 2,475 small designs around 96 blocks in everyday use. fxsim answered 2,055. **1,953 of them were compared with Simulink on a Mac bit by bit: all the same, none different;** 98 more passed the check of their exported model in Simulink, 4 were not compared. 390 were refused, and 30 Simulink itself does not run. Of the 95 blocks left, 36 were answered in every design, 59 in at least four of five (the 36 among them), 9 in none: [the table](docs/en/COVERAGE.md). The requests were written by us, for blocks in everyday use, and were known while fxsim was mended: they show how far it reaches in what we worked on, not what yours will do.

**What it does not reach yet:** in 180 whole jobs the agent had 157 right with fxsim and 171 with MATLAB; [where it lost them](docs/en/WHOLE_JOBS.md#where-fxsim-lost). The claim we wrote down beforehand, not worse by more than 10 points, was not shown. Mostly the ports of the design were not what the job asked; by our reading of the sessions, in none had fxsim computed a number wrongly.

**An ordinary job (thresholds, timers, counters, filters, ramps, one sample rate)? Read [the first page](docs/en/FIRST.md) and start:** a whole worked job, the blocks it takes and what to do when a design is refused. The other pages are for what it does not cover.

**It rather says no than guesses.** Most of what was never compared with Simulink is refused, with the place and the reason. But its rules also admit combinations that nobody compared, so an answer can differ from Simulink's. **Replay your design in Simulink before you rely on it**, and read the [known limits](KNOWN_LIMITS.md) first.

- **What is new:** [docs/en/NEW.md](docs/en/NEW.md).
- **What is refused, block by block:** [docs/en/REFUSED.md](docs/en/REFUSED.md), made by asking this very version.
- **Fifteen faults of v0.2.0-preview, by name:** [docs/en/CORRECTIONS.md](docs/en/CORRECTIONS.md). Fourteen gave wrong numbers, a wrong type or an answer in place of a refusal, without a warning. Look there if you used it.
- v0.1.0 must not be used: it computes 0^0.5 as 1 without a warning.

## Start

You need Python 3.12 or newer, as the first `python3` on your `PATH`, and a C compiler, clang or gcc, on Linux, macOS or WSL2. No MATLAB for the simulation, no network, no other Python package. Unpack the archive, go into its folder, then:

```sh
sh install.sh
engine/fxgraph < examples/accumulator.json
```

The design is an eight-bit accumulator that wraps: 31 and 2 with two bits behind the point. In the reply `outputs.y.ints` is `[124, -124]`: 31 is stored as 124, and 31 + 2 wraps to -31. An integer or fixed-point output stands under `ints`, a boolean one under `bool`, a floating one under `vals` and `hex`.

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

The same helps before a comparison. A `double` straight into Compare To Constant is answered in small designs; beside fixed-point blocks, counters or stored states it may be refused, and the reply then says to put such a conversion behind the Inport.

A Simulink model with its check, here of the accumulator above:

```sh
engine/fxexport < examples/accumulator_export.json
```

This writes `runs/accumulator/` with `accumulator.slx`, its input and output values and `check_accumulator.m`. Each export needs a new `out`. On a computer with MATLAB, Simulink and Fixed-Point Designer (R2026b), inside that folder:

```sh
matlab -batch "r = check_accumulator; fprintf('FXSIM_VERDICT %s\n', r.verdict)"
```

It runs the model in Simulink, compares every value, type and time, and ends with `FXSIM_VERDICT PASS`, `FAIL` or `INCOMPLETE`. **Before you hand in, hold `ports` in the reply of `fxexport` against the job, line by line:** number, name, type, width, sample time. A port's number is the order in which the Outports are declared in `blocks`, unless you write `Port`; the same holds for the Inports. **Ask for the export early:** some designs are simulated and cannot be exported yet.

## A refusal

```sh
engine/fxgraph < examples/20_err_typo_param.json
```

ends with status 1 and names the place: `"code": "BAD_PARAM"`, `"where": "design.blocks.A.RndMet"`.

If a design is refused, look at three things first: give every Constant a written `OutDataTypeStr`; in a feedback loop write the output type of the block the message names; do what the message says before you try another design.

## How far to trust it

On an earlier state of this version, an examiner that wrote none of the engine held its answers against Simulink R2026b on Windows in 18 sets of designs, value by value and type by type. In none of them was an answer found that differs; one answer has no proof, some sets were compared in part only, and many designs were refused. Sets, numbers and footnotes: [EVIDENCE.md](docs/en/EVIDENCE.md). They are not added up to one percentage.

A draw shows what is common, not every corner: a design that no draw met can still be wrong.

What this does not show: a design whose inputs never reach an option or an overflow proves little about it; few of these designs are long runs. Against v0.2.0-preview, measured by the builder of the engine on one computer: a single answer took 0.54 of the time, a refusal 0.93, four calls at once 0.60, a call with 100 requests 0.81 and one with 1,000 requests 0.85 (time on the clock, on a quiet machine, the middle of the ratios design by design). Against MATLAB, on whole tasks: [180 whole jobs](docs/en/WHOLE_JOBS.md).

## What it is not

It runs no MATLAB scripts and no MATLAB Function blocks. No continuous blocks, no variable step, no graphical editor. It is not affiliated with The MathWorks, Inc.

## Pages

For an ordinary job: [the first page](docs/en/FIRST.md). For an AI agent: the skill [skills/fxsim/SKILL.md](skills/fxsim/SKILL.md).

[Rules of both tools](docs/en/README.md) · [Designs and simulation](docs/en/GRAPH.md) · [Blocks, parameters, defaults](docs/en/BLOCKS.md) · [What is new](docs/en/NEW.md) · [What is refused](docs/en/REFUSED.md) · [What was counted](docs/en/EVIDENCE.md) · [Block by block](docs/en/COVERAGE.md) · [180 whole jobs](docs/en/WHOLE_JOBS.md) · [PID, cell by cell](docs/en/PID.md) · [Rebuilds of refused blocks](docs/en/RECIPES.md) · [HDL blocks](docs/en/HDL_BLOCKS.md) · [The Simulink model and its check](docs/en/EXPORT.md) · [Worked examples](docs/en/WORKED_EXAMPLES.md) · [Execution and limits](docs/en/ENGINE.md) · [Known limits](KNOWN_LIMITS.md)

fxgraph keeps a record of its runs in `runs/` (`graph_runs.jsonl`, `graph_errors.jsonl`, `graph_results/`); it stays on your computer, and you can delete it.

## Licence

MIT, see [LICENSE](LICENSE). The code and these pages were written and reviewed by AI agents: Claude (Anthropic) wrote the implementation and coordinated the work; Codex (OpenAI) did a separate review, the evaluation tools and the packaging. **No human has reviewed the code.** The sine and cosine of the source blocks are renderings of Sun's fdlibm: [NOTICE](NOTICE); the `Sin` block uses them. This package contains no file of The MathWorks, Inc.; MATLAB and Simulink are registered trademarks of The MathWorks, Inc.
