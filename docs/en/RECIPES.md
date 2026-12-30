# Rebuilds for blocks, for when the block itself is refused

**Try the block itself first.** Relay, Rate Limiter, the Discrete PID Controller, Rate Transition, Downsample, enabled and resettable parts are answered now in many forms: [NEW.md](NEW.md), [PID.md](PID.md).

Take one of these when a block or a port is refused. **Each is a rebuild, not the block.** Simulink computes these designs as fxsim does. Where it is said below, block and rebuild were run side by side in Simulink on the same input, each design for x86-64 and for ASIC / FPGA; what is said holds for the designs tried, no more. Tell your user which rebuild you took, and its limits.

Run one with `engine/fxgraph < examples/recipes/NAME.json`. All run at a step of 1 ms and can be exported (add `name` and `out`). Sums, gains and conversions wrap unless `SaturateOnIntegerOverflow` is `on`: add `"diagnostics": true` after you change a type or a range. In your own design leave out the Inports and Outports and rename the blocks. In each Switch, port 1 is taken while the control is true.

| when this is refused | NAME |
|---|---|
| Relay, thermostat, comparator with two thresholds | [hysteresis](#hysteresis) |
| HDL Counter with an enable | [counter_enable](#counter_enable) |
| accumulator or integrator with a reset port | [accumulator_reset](#accumulator_reset) |
| Rate Transition, Downsample, a part that runs slower | [every_4th_sample](#every_4th_sample) |
| PI controller with a limited integrator in a loop | [pi_limited](#pi_limited) |
| Rate Limiter, at any step time | [slew_limit](#slew_limit) |
| Discrete PID Controller | [pid](#pid) |
| sample and hold, enabled part, register with an enable | [register_enable](#register_enable) |
| Saturation Dynamic | [limits_from_signals](#limits_from_signals) |
| `mod`, `rem` | [modulo](#modulo) |

## hysteresis

This is a rebuild, not the block. **The same as the Relay in 11 of 11 designs**, samples exactly at the thresholds and on the first step among them.

- On from 22 up, off from 18 down, as before in between: `const` of `up` and `stay`. Values: `Value` of `hi` and `lo`.
- Starts off; the first sample already counts. A threshold is rounded to nearest into the type of x.

## counter_enable

This is a rebuild, not the block. **`count` is the same as an HDL Counter with `CountEnbPort` in 3 of 3 designs**, if `zero` holds the start value too: the block goes back to its start, not to 0.

- **Try the block first:** an HDL Counter with `CountEnbPort` or `CountResetPort` `on` is answered at the sample times 1, 2 and 4.
- Counts 0 to 9 while `en` is true: `const` of `last` is the end. The start stands in two places: `InitialCondition` of `D` and `Value` of `zero`. `count` is the value before this step's enable acts.
- `tc` is true at 9 and only with `en`; the HDL Counter's hit output is the condition alone: for that take `last`.
- A start above the end runs on to 255 and wraps: `"relop": ">="` at `last` prevents it. Beyond 255 write `uint16` for every `uint8`.

## accumulator_reset

This is a rebuild, not the block. **`before` is the same as a Discrete-Time Integrator (Forward Euler, `gainval` 1, step 1) with `ExternalReset` `sampled level` in 3 of 3 designs**, with overflow; with the edge below as `rising` in 3 of 3.

- **Try the block first:** a Discrete-Time Integrator with `ExternalReset` is answered outside most feedback loops, on up to 32 bits.
- The reset acts first, in the same step, and holds while `rst` is true; then the sample is added. `before` is the total without this step's sample, `y` with it.
- `ExternalReset` `level` is another thing: it resets once more at the step after the signal is released. For that feed `base` with `rst` OR its Unit Delay.
- `rising`: feed `base` with `rst` AND NOT its Unit Delay (start 0); true at the first step counts as an edge.
- It adds x, not x times the step time: for an integrator put a Gain with the step time in front.
- The total wraps in `fixdt(1,24,8)`: `"SaturateOnIntegerOverflow": "on"` at `S` holds it at the end.

## every_4th_sample

This is a rebuild, not the block. Not compared with the block.

- Everything keeps the fast rate; `valid` is true at every 4th sample, the first one included (`const` of `last` is N - 1). A Switch with `valid` stands in front of every Unit Delay of the slow part: `hold`/`H` and `keep`/`D` show it. A state without one runs fast.
- The outputs have the fast rate: read them where `v` is true.
- Not known: whether the block gives the same sample in this step or one slow step later.

## pi_limited

This is a rebuild, not the block. In 3 loops the command was the same as with the integrator block in all three. The integrator itself, alone: the same in 9 of 12 designs, if `ParamDataTypeStr` of `KiT` has 32 bits for a state of 24 or 32 bits and 16 bits for one of 16; the others differ by at most 3 steps of the state.

- Kp 1.5, Ki 20 per second, limits -2 and 2, step 1 ms, with a stand-in motor (`md`, `ma`, `ms`, `mz`, `speed`).
- `Gain` of `KiT` is Ki times the step time: change both together.
- Leave saturation on at `add` and `u`: without it the sum wraps, and the integrator jumps to the other limit.

## slew_limit

This is a rebuild, not the block. **The same as the Rate Limiter in 10 of 10 designs**, nine of them at 1 ms.

- 50 up and -20 down per second at 1 ms. **Work out both limits yourself:** limit times step time, rounded to nearest into the type of x: 0.05 becomes 13/256, -0.02 becomes -5/256. They stand in `lim`.
- A limit below half a step of x becomes 0, and the output never moves that way; the block does the same.
- `diff` and `s` have two bits more than x: narrower, a large jump wraps and the output runs the wrong way.

## pid

This is a rebuild, not the block. **The same as the Discrete PID Controller in 4 of 4 designs with exact gains**: with `AntiWindupMode` clamping as printed, with none without the integrator's stop. At 1 ms, with the block's types written like the ones here, at most one step of the output, at 2 to 5 of 90 samples (3 designs).

- Kp 2, Ki 10 per second, Kd 0.05 s, filter N 100 per second, output -10 to 10, step 1 ms, both parts Forward Euler.
- `KiT` is Ki times the step time, `NT` is N times the step time: change `NT` with `N`. The output limits stand in three places: `u`, `high`, `low`.
- Without the integrator's stop: leave out `high`, `low`, `epos`, `eneg`, `sh`, `sl`, `stop`, `step` and `zero`, and draw `KiT` to `In`.

## register_enable

This is a rebuild, not the block. It is **not** the same as a Delay with an enable port: see the last line.

- **Try the block first:** a Delay with `DelayLength` 1 and `ShowEnablePort` `on` is answered outside most feedback loops, on up to 32 bits.
- Takes x while `en` is true, in the same step; otherwise holds. Starts at 0 (`InitialCondition` of `D`).
- For a whole enabled part: one such Switch in front of every Unit Delay in it and one behind each output. It holds when it is switched on again; an enabled part can be set to reset instead.
- A Delay with `ShowEnablePort` holds its output as well as its state while it is off. For that, inside a loop, take `D` through a second Switch and Unit Delay of the same form (the new delay starts at 0): the same as the block in 3 of 3 designs.

## limits_from_signals

This is a rebuild, not the block. **The same as Saturation Dynamic in 8 of 8 designs**, limits that cross among them.

- Above `up` it gives `up`; otherwise below `lo` it gives `lo`; otherwise x. So when the limits cross, `up` is asked first.

## modulo

This is a rebuild, not the block. **The same as `mod` in 4 of 4 designs with integers**, a negative modulus among them; with `"RndMeth": "Zero"` at `q` the same as `rem` in 4 of 4. With fraction bits Simulink refuses the block, so there is nothing to compare.

- x - 360 floor(x / 360), from 0 to just below 360, also for negative x.
- The modulus is taken as its type holds it, and the error grows with the turns: 6.2832 in `fixdt(1,16,6)` is 6.28125. x divided by the modulus must fit `q` (int16).
