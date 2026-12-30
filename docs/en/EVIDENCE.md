# What was counted, set by set

Counted by an examiner: a session that wrote none of fxsim's engine, on its own copy. The tables below were counted on an earlier tree (N3A, 634f6bfaf939); the cut adds later mends and refusals; those that concern answers v0.2.0-preview gave are listed in [CORRECTIONS](CORRECTIONS.md). On the text this package was made from (digest of its MANIFEST.sha256: 618c90f61a49; afterwards only pages, comments and three notes in data or messages were changed, no calculation, so the digest of this package is another) the examiner asked again every design it holds with a Simulink recording on Windows - 5,143 designs in 46 sets - and none was answered with other words or another type than Windows gave (3,545 equal, 1,398 refused, 195 stopped in Simulink and are refused here; of 5 more the recording itself broke off, so there is nothing to compare); beside them it ran its own hunts on the cut - vectors against their own single elements, feedback loops, and its probes of earlier faults - with no difference it could not explain. Simulink R2026b on Windows x86-64 is the reference, but for this: 1,507 designs with a number at the edge of what a dialog field and its type hold were compared with Simulink on a Mac: 1,408 answered with the same words (3 of them but for the sign of a NaN), 99 refused, none answered with other words. Of designs with an output driven by constants alone, the period written or not, 378 answers were compared with Simulink on a Mac: all the same in words; where Simulink gives such a port the sample time Inf and logs one sample, fxsim repeats it at every step and says so in `simulink_logs_once`. The floating-point designs for which that note is wrong or missing are not among them: see [known limits](../../KNOWN_LIMITS.md#checks-and-port-numbers). 6,777 designs written without a look at fxsim's answers, recorded with Simulink on a Mac: 1,176 answered, all with the same words, 5,601 refused.

In a separate set of 2,475 requests this cut answers 2,055 and refuses 420. That counts coverage only, not right answers. What Simulink says to them, block by block: [COVERAGE.md](COVERAGE.md).

**One row a set.** The sets were made for different ends, some of them at places where a fault was known, so they are never added up to one percentage. The names are labels only. "Refused" is no wrong answer: fxsim said that it does not answer. "Newly answered" is not "right": such designs were compared with an earlier state of fxsim, not with Simulink.

**These rows are partial, the footnotes say how:** FLD60 leaves out one answer that is not proven; 26 of the 41 integrators were compared on all samples but the last of the recording; IN1 and 102 of PI2_RUN3 were scored by the sets' own programs; in MUST_FAIL_8 one check, a loop in `double` with written port numbers, has Simulink's word for its clean run only.

## Against Simulink's own words, recorded on Windows

| Set | Asked | Right | Refused | Wrong |
|---|---|---|---|---|
| A fixed sample of the NEW_* sets (seed named in advance) | 321 | 291 | 30 | 0 |
| Lookup tables | 900 | 754 | 146 | 0 |
| LATE_KNOTS | 400 | 400 | 0 | 0 |
| LATE_GATE (12 more stopped in Simulink and refused) | 388 | 296 | 92 | 0 [1] |
| LATE_49 | 52 | 52 | 0 | 0 |
| LATE43 | 43 | 43 | 0 | 0 |
| FLD60 (12 more stopped in Simulink and refused; 1 answered unproven [2]) | 47 | 45 | 2 | 0 |
| The 41 integrators with a step constant | 41 | 41 | 0 | 0 [3] |
| RING23 | 26 | 21 | 5 | 0 |
| RL28 | 28 | 28 | 0 | 0 |
| PO100 | 100 | 96 | 4 | 0 |
| LONG64 (64-bit words into single) | 70 | 19 | 51 | 0 |
| HOSTFIR (sealed before recording) | 24 | 24 | 0 | 0 |
| HOSTV (sealed before recording) | 98 | 81 | 17 | 0 |
| HOSTV2 (sealed before recording) | 90 | 90 | 0 | 0 |
| The Mac's IN1, by its own scorer | 150 | 150 | 0 | 0 |
| The Mac's PI2_RUN3 (102 by its own scorer, 48 by the examiner with its digests) | 150 | 150 | 0 | 0 |
| Mac-origin set of 55 scored designs (5 more stopped in Simulink at set-up and refused) | 55 | 40 | 15 | 0 |

## Check scripts and packages, run in Simulink on Windows

| Set | Runs | As they ought | Wrong PASS | Not as they ought |
|---|---|---|---|---|
| ANY4: the general, loop and plain-double check programs (170 must PASS, 125 must FAIL) | 295 | 295 | 0 | 0 |
| OPEN5: a user's open, changed model must stay open and changed | 12 | 12 | 0 | 0 |
| PACK6: exported packages | 8 | 8 | 0 | 0 |
| MUST_FAIL_8: 37 checks; clean runs, and hurt runs that must not PASS | 515 | 513 | 0 | 2 [4] |

## Comparison of two earlier builds

| Set | Asked | Newly refused | Answered by both, words changed | Newly answered |
|---|---|---|---|---|
| Designs written by others, second set | 40 | 0 | 0 | 0 |
| Random designs from a program | 2,000 | 0 | 0 | 39 [5] |
| A larger set of the examiner's | 7,768 | 0 | 0 | 17 [5] |

## Probes of the examiner's own (no recording: an answer here is a finding)

| Probe | Asked | Answered (finding) | Refused |
|---|---|---|---|
| A period written two ways with unlike lengths, and one port driven twice, at every block that takes several inputs (12 controls answered as they must) | 110 | 0 | 110 |
| Ports numbered against the order they stand in, blocks written in reverse order: the same reply by name | 400 | 0 words differ | 32 refused only so [6] |


[1] "Right" is every word to the bit and the type; a design that Simulink itself stops, and fxsim refuses, is counted apart.

[2] One more design is answered where Simulink stopped; by the examiner's reading the stop comes from the recording, which fed the inputs in another order than their ports: that answer is **unproven**, not counted right.

[3] 26 of them by the length rule: with no stop time or step count the run is the inputs' span; the recording is one sample longer and every shared sample agrees.

[4] As they ought: 82 clean runs (77 PASS; 5 with a set-up made to fail, which fail as they must) and 431 hurt runs that FAIL. Not as they ought, neither a fault of a check: one hurt run printed PASS because its hurt cannot act on that design (it swaps words that are all the same), and one run of the ports check printed no verdict. Every hurt run of one check (a loop in double with stated ports) stopped in the test's own probe before the check judged, so that check **has Simulink's word only for its clean run**, not for catching a hurt.

[5] Newly answered designs were compared here with the state before, not with Simulink; they are not counted right on this page.

[6] Answered as written and refused when written the other way (Increment / Decrement, Math square and magnitude^2: the input type is not known before their rewrite): an order-dependent refusal, no word differs; see [known limits](../../KNOWN_LIMITS.md).
