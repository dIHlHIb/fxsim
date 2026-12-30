# fxsim: Simulink designs as data

中文：[docs/zh/README.md](docs/zh/README.md)

**Everyday fixed-point Simulink designs without MATLAB: a tenth of the tool time, 4 % of the memory, and 157 of 180 whole design jobs right, where the same AI agent had 171 right with MATLAB.** Give fxsim a design as JSON and it returns the values of every output, step by step, meant to equal those of Simulink R2026b bit for bit. If you ask, it also writes the Simulink model of the design, with a script that checks it there; some designs cannot be exported yet. Made for AI agents, and mainly by them.

## Results

**Far less tool time, processor time and memory than MATLAB, in all 24 pairs measured;** the whole session was shorter in 22 of them. The same AI agent did the same whole design jobs with each, on one Mac ([how it was measured](docs/en/WHOLE_JOBS.md#time-memory-and-price)):

| Middle value of 24 jobs | with fxsim | with MATLAB R2026b | fxsim needs |
|---|---:|---:|---:|
| time the tools ran, start of MATLAB included | **5.7 s** | 58 s | **10 %** |
| processor time | **4.5 s** | 74 s | **6 %** |
| most memory held | **111 MB** | 2,688 MB | **4 %** |
| whole session, with the waiting for the model | **120 s** | 212 s | **56 %** |

Time and memory are those of the tools; fxsim ran in a Linux container, whose own share is not in them.

**180 whole design jobs: 157 right with fxsim, 171 with MATLAB.** Counters, controllers, filters, logic, conversions, tables. One small AI model did each with fxsim and with MATLAB, at about the same price for the model. 19 of the 23 misses with fxsim were ports whose period, name or order was not what the job asked. **By an agent's reading of the sessions, in none had fxsim computed a number wrongly.** [The whole account, and what it does not show](docs/en/WHOLE_JOBS.md).

**1,953 small designs compared with Simulink on a Mac bit by bit: no difference found.** They are part of 2,475 designs around 96 blocks in everyday use, of which fxsim answered 2,055. 98 more passed the check of their exported model in Simulink. [Block by block](docs/en/COVERAGE.md).

**It rather says no than guesses.** Most of what was never compared with Simulink is refused, with the place, the reason and often a way round.

**An ordinary job (thresholds, timers, counters, filters, ramps, one sample rate)? Read [the first page](docs/en/FIRST.md) and start:** a whole worked job, the blocks it takes and what to do when a design is refused. The other pages give every block, setting and limit.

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

If a design is refused, look at three things first: give every Constant a written `OutDataTypeStr`; in a feedback loop write the output type of the block the message names; read the place and the reason it names. What a refusal tells you to write instead can make another design, and six messages should not be followed ([known limits](KNOWN_LIMITS.md)): replay the design you hand in.

## Limits, and how far to trust it

**This is a preview, and no human has reviewed the code. Replay your design in Simulink before you rely on it**, and read the [known limits](KNOWN_LIMITS.md).

- **An answer can still differ from Simulink's.** Its rules also admit combinations that nobody compared.
- **It does not reach everything yet.** Of the 2,475 small designs 390 were refused, 4 were answered but not compared, and 30 Simulink itself does not run. Of the 95 blocks left, 36 were answered in every design, 59 in at least four of five (the 36 among them), 9 in none. We wrote these designs and knew them while we mended fxsim: they show how far it reaches in what we worked on, not what yours will do.
- **The 180 jobs were done with a candidate of the day before,** withdrawn before release for faults we found ourselves; we found none of them in the designs handed in. We had written down beforehand the claim that fxsim is not worse by more than 10 points; the gap was 7.8 points against fxsim, and the cautious bound we had laid down reached 15.7, beyond the 10: the claim was not shown.
- **The clock was read on 24 of the 180 jobs,** done again with the programs of v0.3.0-preview; right and wrong were not judged there.

**On Windows,** an examiner that wrote none of the engine asked v0.3.0-preview again 5,143 designs recorded in Simulink R2026b: 3,545 the same, 1,398 refused, in 195 Simulink itself stops, 5 have no recording; **none different.** An earlier state was held against 18 sets of designs, with no answer found that differs, one without proof, some sets in part only. Sets, numbers and footnotes: [EVIDENCE.md](docs/en/EVIDENCE.md).

Such draws show what is common, not every corner.

What this does not show: a design whose inputs never reach an option or an overflow proves little about it; few of these designs are long runs.

## News and corrections

- **What is new:** [docs/en/NEW.md](docs/en/NEW.md).
- **What is refused, block by block:** [docs/en/REFUSED.md](docs/en/REFUSED.md), made by asking v0.3.0-preview.
- **What earlier versions got wrong, by name:** [docs/en/CORRECTIONS.md](docs/en/CORRECTIONS.md). v0.3.0-preview: answers where Simulink refuses to run the design, and other values or types than Simulink's in four places: a zero's sign, an Inport named inside a subsystem, a Sum with an input left open, and a Constant's value in two forms, `uint8(3)+(1.4-0.9)` (3; fxsim gave 4) and `int8(1/(-0)^1)` (-128; fxsim gave 127). v0.2.0-preview: fifteen faults. Fourteen gave wrong numbers, a wrong type or an answer in place of a refusal, without a warning. Look there if you used it.
- v0.1.0 must not be used: it computes 0^0.5 as 1 without a warning.

## What it is not

It runs no MATLAB scripts and no MATLAB Function blocks. No continuous blocks, no variable step, no graphical editor. It is not affiliated with The MathWorks, Inc.

## Pages

For an ordinary job: [the first page](docs/en/FIRST.md). For an AI agent: the skill [skills/fxsim/SKILL.md](skills/fxsim/SKILL.md).

[Rules of both tools](docs/en/README.md) · [Designs and simulation](docs/en/GRAPH.md) · [Blocks, parameters, defaults](docs/en/BLOCKS.md) · [What is new](docs/en/NEW.md) · [What is refused](docs/en/REFUSED.md) · [What was counted](docs/en/EVIDENCE.md) · [Block by block](docs/en/COVERAGE.md) · [180 whole jobs](docs/en/WHOLE_JOBS.md) · [what the results were counted on](https://github.com/dIHlHIb/fxsim/tree/main/benchmark) · [PID, cell by cell](docs/en/PID.md) · [Rebuilds of refused blocks](docs/en/RECIPES.md) · [HDL blocks](docs/en/HDL_BLOCKS.md) · [The Simulink model and its check](docs/en/EXPORT.md) · [Worked examples](docs/en/WORKED_EXAMPLES.md) · [Execution and limits](docs/en/ENGINE.md) · [Known limits](KNOWN_LIMITS.md)

fxgraph keeps a record of its runs in `runs/` (`graph_runs.jsonl`, `graph_errors.jsonl`, `graph_results/`); it stays on your computer, and you can delete it.

## Licence

MIT, see [LICENSE](LICENSE). The code and these pages were written and reviewed by AI agents: Claude (Anthropic) wrote the implementation and coordinated the work; Codex (OpenAI) did a separate review, the evaluation tools and the packaging. **No human has reviewed the code.** The sine and cosine of the source blocks are renderings of Sun's fdlibm: [NOTICE](NOTICE); the `Sin` block uses them. This package contains no file of The MathWorks, Inc.; MATLAB and Simulink are registered trademarks of The MathWorks, Inc.
