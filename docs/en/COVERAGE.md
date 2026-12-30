# Block by block against Simulink

We wrote 2,475 small designs around 96 blocks in everyday use, each for one block, in the forms and settings a design would ordinarily have, and asked v0.3.0-preview all of them; v0.3.1-preview gives the same answers and refusals. Simulink R2026b on a Mac was then given the same designs, but for 59 of them (55 refused ones and 4 that could not be brought there). Where both gave an answer, every value at every step and the type of every output were compared, bit by bit.

- **1,953 answered with the same words and types as Simulink; none with others.**
- **98 more** that our recorder could not build (most of them counters and sources without an input): exported by fxsim, and the exported check passed in Simulink.
- 4 answered, but not compared, because this version exports no model of them.
- 390 refused: 261 that Simulink runs, 74 where our recording stopped with an error in Simulink too (mostly because Simulink does not take the design, some perhaps by a fault of our recorder; all count as refused), and 55 where Simulink was not asked.
- 30 that Simulink itself does not run, as their writer had noted beforehand. They are left out of the table, and with them the block Assertion.

**How to read it.** The requests were written by us, for blocks in everyday use, and were known while fxsim was mended: they show how far it reaches in what we worked on, not what yours will do. A design stands in the row of the block it was written for; it can hold other blocks, and a refusal may come from one of those. A row counts designs written for the block; it does not prove the block. `*` marks a row of fewer than ten designs. All four `Sine` designs were written with `Frequency` 2: 2, 4, 8 and further whole powers of two are refused; the other frequencies we tried are answered. Lookup tables are not among the 2,475. Simulink ran on a Mac; the larger count against Simulink on Windows is in [What was counted](EVIDENCE.md). Refusals setting by setting, for the blocks listed there: [REFUSED.md](REFUSED.md). The raw recordings are not published; the designs are, with a script that lets your own MATLAB make the values and compares: [blocks_2475](../../benchmark/blocks_2475/README.md).

| Block | Designs | Same words as Simulink | Export passed its check in Simulink | Refused | Refused, Simulink not asked | Wrong | Answered, not compared |
|---|---:|---:|---:|---:|---:|---:|---:|
| `Bias` | 16 | 16 | 0 | 0 | 0 | 0 | 0 |
| `BitClear` | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| `BitReduce` | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| `BitRotate` | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| `BitSet` | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| `BitShift` | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| `BitSlice` | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| `BitwiseOperator` | 18 | 18 | 0 | 0 | 0 | 0 | 0 |
| `BusAssignment` * | 8 | 8 | 0 | 0 | 0 | 0 | 0 |
| `BusCreator` * | 8 | 8 | 0 | 0 | 0 | 0 | 0 |
| `CompareToZero` | 28 | 28 | 0 | 0 | 0 | 0 | 0 |
| `Constant` | 28 | 28 | 0 | 0 | 0 | 0 | 0 |
| `CounterFreeRunning` | 15 | 0 | 15 | 0 | 0 | 0 | 0 |
| `CounterLimited` | 15 | 0 | 15 | 0 | 0 | 0 | 0 |
| `DeadZone` | 24 | 24 | 0 | 0 | 0 | 0 | 0 |
| `Delay` | 80 | 80 | 0 | 0 | 0 | 0 | 0 |
| `Demux` * | 8 | 8 | 0 | 0 | 0 | 0 | 0 |
| `Downsample` | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| `ExtractBits` | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| `Goto` * | 8 | 8 | 0 | 0 | 0 | 0 | 0 |
| `HDLCounter` | 25 | 5 | 20 | 0 | 0 | 0 | 0 |
| `Inport` | 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| `LogicalOperator` | 41 | 38 | 3 | 0 | 0 | 0 | 0 |
| `Memory` | 24 | 24 | 0 | 0 | 0 | 0 | 0 |
| `MinMax` | 20 | 20 | 0 | 0 | 0 | 0 | 0 |
| `Mux` * | 8 | 8 | 0 | 0 | 0 | 0 | 0 |
| `Outport` * | 8 | 8 | 0 | 0 | 0 | 0 | 0 |
| `RateTransition` | 22 | 22 | 0 | 0 | 0 | 0 | 0 |
| `Selector` | 13 | 13 | 0 | 0 | 0 | 0 | 0 |
| `ShiftArithmetic` | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| `Step` * | 9 | 0 | 9 | 0 | 0 | 0 | 0 |
| `Terminator` * | 8 | 8 | 0 | 0 | 0 | 0 | 0 |
| `UnaryMinus` | 15 | 15 | 0 | 0 | 0 | 0 | 0 |
| `Upsample` | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| `ZeroOrderHold` | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| `DataTypeConversion` | 223 | 211 | 4 | 8 | 0 | 0 | 0 |
| `Switch` | 45 | 42 | 0 | 3 | 0 | 0 | 0 |
| `Product` | 72 | 64 | 3 | 5 | 0 | 0 | 0 |
| `CompareToConstant` | 28 | 26 | 0 | 2 | 0 | 0 | 0 |
| `Saturation` | 63 | 55 | 3 | 5 | 0 | 0 | 0 |
| `Gain` | 94 | 85 | 0 | 9 | 0 | 0 | 0 |
| `DiscreteFir` | 113 | 95 | 6 | 12 | 0 | 0 | 0 |
| `Abs` | 16 | 14 | 0 | 2 | 0 | 0 | 0 |
| `Signum` * | 8 | 7 | 0 | 1 | 0 | 0 | 0 |
| `TriggerPort` * | 7 | 6 | 0 | 1 | 0 | 0 | 0 |
| `RateLimiter` | 40 | 34 | 0 | 6 | 0 | 0 | 0 |
| `Sum` | 99 | 78 | 6 | 15 | 0 | 0 | 0 |
| `UnitDelay` | 66 | 53 | 3 | 10 | 0 | 0 | 0 |
| `BitConcat` | 12 | 10 | 0 | 2 | 0 | 0 | 0 |
| `DetectChange` | 11 | 9 | 0 | 2 | 0 | 0 | 0 |
| `DetectDecrease` | 11 | 9 | 0 | 2 | 0 | 0 | 0 |
| `DetectFallNegative` | 11 | 9 | 0 | 2 | 0 | 0 | 0 |
| `DetectFallNonpositive` | 11 | 9 | 0 | 2 | 0 | 0 | 0 |
| `DetectIncrease` | 11 | 9 | 0 | 2 | 0 | 0 | 0 |
| `DetectRiseNonnegative` | 11 | 9 | 0 | 2 | 0 | 0 | 0 |
| `DetectRisePositive` | 11 | 9 | 0 | 2 | 0 | 0 | 0 |
| `DiscreteFilter` | 102 | 83 | 0 | 19 | 0 | 0 | 0 |
| `SaturationDynamic` | 16 | 13 | 0 | 3 | 0 | 0 | 0 |
| `BiquadFilter` | 54 | 43 | 0 | 11 | 0 | 0 | 0 |
| `TappedDelay` | 24 | 19 | 0 | 5 | 0 | 0 | 0 |
| `DecrementRealWorld` * | 9 | 7 | 0 | 2 | 0 | 0 | 0 |
| `DecrementStoredInteger` * | 9 | 7 | 0 | 2 | 0 | 0 | 0 |
| `Ground` * | 9 | 0 | 7 | 0 | 0 | 0 | 2 |
| `IncrementRealWorld` * | 9 | 7 | 0 | 2 | 0 | 0 | 0 |
| `IncrementStoredInteger` * | 9 | 7 | 0 | 2 | 0 | 0 | 0 |
| `ManualSwitch` * | 9 | 7 | 0 | 2 | 0 | 0 | 0 |
| `MultiportSwitch` | 18 | 14 | 0 | 4 | 0 | 0 | 0 |
| `DiscreteTransferFcn` | 102 | 79 | 0 | 23 | 0 | 0 | 0 |
| `RelationalOperator` | 30 | 21 | 2 | 7 | 0 | 0 | 0 |
| `Concatenate` * | 8 | 6 | 0 | 2 | 0 | 0 | 0 |
| `DataTypeDuplicate` * | 8 | 6 | 0 | 2 | 0 | 0 | 0 |
| `Math` | 32 | 24 | 0 | 8 | 0 | 0 | 0 |
| `Reshape` * | 8 | 6 | 0 | 2 | 0 | 0 | 0 |
| `SignalSpecification` * | 8 | 6 | 0 | 2 | 0 | 0 | 0 |
| `DiscreteIntegrator` | 197 | 145 | 0 | 52 | 0 | 0 | 0 |
| `WrapToZero` | 15 | 11 | 0 | 4 | 0 | 0 | 0 |
| `DiscretePIDController` | 16 | 11 | 0 | 5 | 0 | 0 | 0 |
| `ResetPort` | 22 | 15 | 0 | 7 | 0 | 0 | 0 |
| `EnablePort` | 22 | 12 | 0 | 10 | 0 | 0 | 0 |
| `SRFlipFlop` * | 8 | 4 | 0 | 4 | 0 | 0 | 0 |
| `Relay` | 40 | 18 | 0 | 22 | 0 | 0 | 0 |
| `Sqrt` | 18 | 7 | 0 | 11 | 0 | 0 | 0 |
| `Ramp` * | 9 | 0 | 2 | 0 | 7 | 0 | 0 |
| `Backlash` * | 5 | 1 | 0 | 4 | 0 | 0 | 0 |
| `Trigonometry` | 10 | 2 | 0 | 8 | 0 | 0 | 0 |
| `CICDecimation` * | 7 | 0 | 0 | 0 | 7 | 0 | 0 |
| `CICInterpolation` * | 7 | 0 | 0 | 0 | 7 | 0 | 0 |
| `FIRDecimation` * | 7 | 0 | 0 | 0 | 7 | 0 | 0 |
| `FIRInterpolation` * | 7 | 0 | 0 | 0 | 7 | 0 | 0 |
| `HDLNCO` * | 4 | 0 | 0 | 0 | 4 | 0 | 0 |
| `MATLABFunction` * | 5 | 0 | 0 | 0 | 5 | 0 | 0 |
| `RateLimiterDynamic` * | 8 | 0 | 0 | 8 | 0 | 0 | 0 |
| `Repeat` * | 7 | 0 | 0 | 7 | 0 | 0 | 0 |
| `RoundingFunction` * | 9 | 0 | 0 | 0 | 7 | 0 | 2 |
| `Sine` * | 4 | 0 | 0 | 0 | 4 | 0 | 0 |
