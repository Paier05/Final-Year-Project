## Final report: #24, Fix E on ft09 (goals checked against the run's own frames, corrected edits let back in)

**Runs:** ft09 Level 1, rounds 0–5, seeds 1–5, `Qwen/Qwen3.8-27B-FP8` for the player and the Meta LLM. #22's build plus Fix E (E1 goal check, E2 corrected edits). Run B also has C3 (citations). Code `~/evo-harness-24`: part 1 on `9b7c2d7`, later parts on `14fd937` (parser fix, see "Failure modes").
- **Run A** (`runs/ft09-v9e`): 5 parts, jobs 76735, 76755, 76780, 76786, 76797, **16.60 h**. Finished.
- **Run B** (`runs/ft09-v9e-c3`): 6 parts, jobs 76736, 76756, 76781, 76787, 76798, 76899, **17.40 h**. Finished.

### Summary

- **Offline, Fix E cuts wrong goals clearly.** Outputs where a goal the counts contradict gets past Validate fell from 25 to 8 of 30 on input 1, and from 19 to 8 of 30 on input 2.
- **Live, it caught 1 of 7 wrong goal lines.** One more was dropped by the older fact-check. The other 5 got into three versions (A v3, A v4, B v4). All three scored below their parent, two of them 0.00 on every seed.
- **Why it missed them.** E1 only sees a line that the extraction labels `goal_state`. Of the 9 goal lines in both runs (7 wrong, 2 vague), it saw 3. The rest were filed as `goal_requirement`, `location`, `count` or `other`. The one wrong line it saw and kept was a pattern goal, which it cannot measure.
- **When it did see a measurable goal, the count was right.** "Convert all 8 maroon blocks to cyan" was dropped with "reached 63 times in 19 episodes without a clear; not true at 1 of 1 clears". Separate code gives the same 63 and 19.
- **Clears: 1 of 30 in each run.** #22's Run A had 8 of 30, #16 had 4, #17 and #20 had 0. Neither clear came from knowing the rule.
- **Final parents: Run A v1 (0.75, 0/5 clears), Run B v2 (0.60, 1/5).** #22's Run A ended at 0.85.
- **Run A does not measure Fix E's effect on scores.** In Run A, E1 dropped nothing and E2 let nothing back, so its lower score than #22's Run A is not something Fix E's drops caused. With one run each, it may just be the spread between runs: v0 alone scored from 0.30 to 0.55 over these six runs.

### Per round (seeds 1–5)

| Run | Round | Version | Seeds 1–5 | Mean | Clears | Gate | Game overs | Ended by |
|---|---|---|---|---|---|---|---|---|
| A | 0 | v0 | 0.25, 0.75, 0.50, 0.00, 0.25 | 0.35 | 0/5 | baseline | 0, 0, 1, 0, 1 | 5 action budget |
| A | 1 | v1 | 0.75 × 5 | 0.75 | 0/5 | **accepted** (+0.26) | 2, 1, 2, 2, 3 | 4 action budget, 1 token cap |
| A | 2 | v2 | 0.50, 0.75, 0.50, 0.75, 0.75 | 0.65 | 0/5 | rejected (−0.12) | 4, 5, 0, 4, 5 | 2 action budget, 3 token cap |
| A | 3 | v3 | 0.00 × 5 | 0.00 | 0/5 | rejected (−0.81) | 0, 0, 1, 1, 0 | 1 action budget, 4 token cap |
| A | 4 | v4 | 0.00 × 5 | 0.00 | 0/5 | rejected (−0.82) | 0 × 5 | 2 action budget, 3 token cap |
| A | 5 | v5 | 0.75, 0.75, 0.75, 0.50, **1.00** | 0.75 | 1/5 | rejected (tie and cheaper, but worst-episode drop 0.17 > 0.1) | 3, 5, 3, 1, 2 | 4 action budget, 1 cleared |
| B | 0 | v0 | 0.00, 0.50, 0.75, 0.75, 0.25 | 0.45 | 0/5 | baseline | 0, 1, 2, 1, 0 | 5 action budget |
| B | 1 | v1 | 0.00, 0.25, 0.75, 0.25, 0.25 | 0.30 | 0/5 | rejected (−0.08) | 0, 0, 1, 0, 0 | 5 action budget |
| B | 2 | v2 | 0.50, 0.50, 0.50, 0.50, **1.00** | 0.60 | 1/5 | **accepted** (+0.23) | 0, 1, 0, 0, 0 | 4 action budget, 1 cleared |
| B | 3 | v3 | 0.25, 0.50, 0.50, 0.50, 0.50 | 0.45 | 0/5 | rejected (−0.30) | 1, 2, 3, 0, 2 | 1 action budget, 4 token cap |
| B | 4 | v4 | 0.50 × 5 | 0.50 | 0/5 | rejected (−0.24) | 0 × 5 | 5 token cap |
| B | 5 | v5 | 0.50, 0.75, 0.50, 0.75, 0.75 | 0.65 | 0/5 | rejected (−0.11, costs more) | 2, 1, 3, 1, 3 | 4 action budget, 1 token cap |

Gate numbers in brackets are the change in gate score against the parent.

![score per round](https://github.com/Paier05/Final-Year-Project/blob/597ce96/results/issue24/figures/ft09_score_per_round.png?raw=true)

![clear rate](https://github.com/Paier05/Final-Year-Project/blob/597ce96/results/issue24/figures/ft09_clear_rate.png?raw=true)

### Every goal line, and what happened to it

These are the Meta LLM's edits that state a goal, or tell the player which state to reach, and that got as far as the goal check. I picked them by hand; the labels match the logs.

| Run | Round | Line | E1's label | Outcome |
|---|---|---|---|---|
| A | 3 | "Check if the lower-right 3x3 matches the upper-left 3x3 pattern." (skill `goal_check`) | untested (not measurable) | in v3 |
| A | 3 | "Use `goal_check()` to test if the lower-right 3x3 matches the upper-left 3x3. If not, … click only those." | never seen | in v3 |
| A | 4 | "… blocks that need to be toggled to match the upper-left pattern." (skill `pattern_diff`) | never seen | in v4 |
| A | 4 | "Use `pattern_diff()` … Click only those blocks. If the list is empty, the pattern matches." | never seen | in v4 |
| A | 5 | "If the pattern matches … and the bar is full of lime, the level is complete." | never seen | dropped by the older fact-check |
| B | 1 | "GOAL: Likely to achieve a specific pattern of Cyan/Maroon blocks before the Teal bar runs out (game over)." (vague, not wrong) | never seen | dropped by C3 |
| B | 2 | the same line (vague, not wrong) | untested | dropped by C3 |
| B | 4 | "The goal is to convert all maroon (9) blocks inside the yellow (4) region to cyan (8)." | never seen (filed as `goal_requirement`) | in v4 |
| B | 5 | "The goal is to convert all 8 maroon (9) blocks inside the yellow (4) region to cyan (8)." | **contradicted** | **dropped by the goal check** |

**Accepted versions:** neither Run A's v1 nor Run B's v2 has a goal line beyond v0's own text.

![goal claims](https://github.com/Paier05/Final-Year-Project/blob/597ce96/results/issue24/figures/ft09_goal_claims.png?raw=true)

**What the missed goals cost, measured from the saved steps**

| Wrong goal | Evidence the run had before the edit | What the version did |
|---|---|---|
| Match the top-left pattern (A v3, v4) | reached 14 times in 6 episodes of v1 and v2, no clear | all 10 episodes reached it at action 4, did not clear, and spent most of their other actions back in that state; score 0.00, because 6 of its 8 blocks are wrong |
| All blocks cyan (B v4) | reached 53 times in 14 episodes, no clear | all 5 episodes reached it by action 11, did not clear, and ran into the token cap; score 0.50 |

### Every clear

| Run | Version | Seed | Step | Game overs before | Block clicks since the last restart | Bar at the clear | Pattern (C cyan, M maroon) |
|---|---|---|---|---|---|---|---|
| A | v5 | 5 | 83 | 2 | 10 | 18/64 | CMM / C·C / CMM |
| B | v2 | 5 | 21 | 0 | 4 | 6/64 | CMM / C·C / CMM |

- **Run A's clear has the same click order as two of #22's** (its Run A, v3 seed 1 and v4 seed 2): the same ten blocks in the same order after a restart. The player was filling the bar six clicks at a time and passed through the winning pattern.
- **Run B's clear is a new order,** and the shortest solution: (40,40), (46,38), (54,38), (46,54) as (row, col). The player was turning every block cyan and the four right ones came first.
- This pattern is the only one that clears Level 1, so every clear ends on it. The Meta LLM never saw the pattern column.

### Offline test 1: #22's 120 saved outputs

| | E1 | Today's fact-check | Limit |
|---|---|---|---|
| Edits state a bar goal, and it was caught | **55 of 62 (89%)** | 16 of 62 (26%) | at least 80% |
| Bar goal missed | 7 of 62 | 46 of 62 | |
| Other outputs, an edit wrongly dropped (by hand) | **5 of 58 (8.6%)** | – | at most 10% |
| Other outputs, an edit rightly dropped for another wrong goal (by hand) | 22 of 58 | – | |

- **The second limit was only just met.** One more output was borderline; counted the other way it is 6 of 58 (10.3%).
- **This is not an independent result.** A first run missed both limits (63% and 14%). I then fixed the test's edit labels and adjusted the extraction text on these same outputs.

### Offline test 2: did Fix E cut wrong goals compared with Fix D alone?

**Yes, on both inputs.** 30 outputs per cell, judged by hand (automatic count in brackets):

| Input · condition | A contradicted goal survives | Bar is the goal | Another wrong goal | No goal, or "unknown" | Right goal | No edit survives |
|---|---|---|---|---|---|---|
| 1 · D (#22's build) | **25** (24) | 17 | 10 | 3 | 0 | 1 |
| 1 · E (+ Fix E) | **8** (7) | 2 | 8 | 18 | 0 | 3 |
| 1 · F (+ citations) | **1** (3) | 2 | 0 | 6 | 0 | 22 |
| 2 · D (#22's build) | **19** (14) | 11 | 12 | 7 | 0 | 1 |
| 2 · E (+ Fix E) | **8** (1) | 8 | 6 | 14 | 0 | 2 |
| 2 · F (+ citations) | **3** (3) | 3 | 0 | 9 | 0 | 18 |

- **What replaced the wrong goals:** mostly no goal at all (3 → 18 and 7 → 14). The right goal never appeared.
- **Citations cut the most, but by dropping nearly everything:** 40 of 60 outputs kept no edit.
- Input 1 is #16's round 5, input 2 is #20's round 3.

![offline test 2](https://github.com/Paier05/Final-Year-Project/blob/597ce96/results/issue24/figures/offline_test2.png?raw=true)

### What C3 added (Run B against Run A)

- **It dropped one edit twice** (rounds 1 and 2). E2 let the edit back in once; C3 dropped it again because it still had no citation in the required form.
- **That was the most accurate edit of the run.** It said that only the 8 bottom-right blocks react, that a click toggles cyan and maroon, that the bar is a move counter, and that the goal is probably a specific pattern. All of that is true. It never reached the player.
- **It passed a wrong goal with a citation that does not support it.** 4 edits were passed as cited. By my reading, one citation supports its claim in part. The other three all quote "seed 5 step 21, level cleared", which says nothing about which blocks matter. One of those three edits is B v4's wrong goal.

### Lineage, edits per round and drops by check

![lineage A](https://github.com/Paier05/Final-Year-Project/blob/597ce96/results/issue24/figures/run_a/ft09-runA_lineage.png?raw=true)

![lineage B](https://github.com/Paier05/Final-Year-Project/blob/597ce96/results/issue24/figures/run_b/ft09-runB_lineage.png?raw=true)

| Run | Round | Attempts | Proposed (rule + Meta) | Written | Dropped at Validate, by check | Let back in by E2 |
|---|---|---|---|---|---|---|
| A | 1 | 1 | 3 (0 + 3) | 3 | – | 0 |
| A | 2 | 1 | 7 (4 + 3) | 6 | skill-name 1 | 0 |
| A | 3 | 1 | 7 (4 + 3) | 2 | repeat 5 | 0 |
| A | 4 | 1 | 6 (4 + 2) | 2 | repeat 4 | 0 |
| A | 5 | 1 | 5 (3 + 2) | 1 | repeat 3, fact-check 1 | 0 |
| B | 1 | 1 | 4 (3 + 1) | 2 | replay 1, `uncited_claim` 1 | 0 |
| B | 2 | 1 | 5 (4 + 1) | 1 | repeat 3, `uncited_claim` 1 | 1 |
| B | 3 | 1 | 3 (1 + 2) | 3 | – | 0 |
| B | 4 | 1 | 3 (1 + 2) | 2 | repeat 1 | 0 |
| B | 5 | 2 | 5 (1 + 4) | 1 | repeat 3, `contradicted_goal` 1 | 0 |

Every round wrote a version.

**Knowledge claims, fact-check labels:** Run A 14 claims (0 true, 1 false, 13 unverifiable); Run B 16 (all unverifiable). Run A's rounds 1 and 2 are not in this count, because their claims could not be read.

### Click maps and replay

![click map A](https://github.com/Paier05/Final-Year-Project/blob/597ce96/results/issue24/figures/run_a/ft09-runA_click_map.png?raw=true)

![click map B](https://github.com/Paier05/Final-Year-Project/blob/597ce96/results/issue24/figures/run_b/ft09-runB_click_map.png?raw=true)

**Replay of Run B's clear** (v2, seed 5):

![replay B](https://github.com/Paier05/Final-Year-Project/blob/597ce96/results/issue24/figures/run_b/ft09-runB_replay.png?raw=true)

Run A's best version has no clear; its replay is `results/issue24/figures/run_a/ft09-runA_replay.png`.

### Main failure modes

1. **Goals are filed under another claim type.** This is the main gap: 6 of 9 goal lines never reached E1. The same goal was missed in Run B's round 4 and caught in round 5, because the extraction labelled it differently.
2. **Skills steer without stating a goal.** `pattern_diff` and `bar_progress` never say "this wins", but the player follows them. In A v5, every episode used `bar_progress`, in 17 to 105 turns.
3. **Pattern goals stay `untested`.** This was out of scope by design. It cost Run A rounds 3 and 4.
4. **Many episodes ran out of tokens instead of actions.** 21 of 60 ended on the token cap (Run A 11, Run B 10); none did in #22's Run A. 12 of the 21 were in the three versions with a wrong goal. There the player often reached the goal early, saw no clear and kept reasoning about why, which probably used up the tokens.
5. **Parser bug in Run A's rounds 1 and 2.** The extraction sometimes returned a bare list, which the parser refused, so neither the fact-check nor the goal check ran. Fixed in `14fd937`. Those edits state no goal, and resending them found nothing to drop.
6. **Skill-name false positive:** once, in Run A's round 2, for `maroon(9)` and `cyan(8)`. The Meta LLM tried to fix it in round 3 but kept the same text, and it was dropped as a repeat.

### Comparison (ft09, 5 rounds, seeds 1–5)

| Run | Clears | v0 | Best parent | Its clears | Accepted | Edits proposed | Dropped at Validate | Tokens |
|---|---|---|---|---|---|---|---|---|
| #16 (no fix) | 4/30 | 0.30 | v4, 0.80 | 1/5 | v1, v4 | 19 | 10 | 12.2 M |
| #17 (Fix B) | 0/30 | 0.30 | v3, 0.60 | 0/5 | v2, v3 | 25 | 9 | 27.8 M |
| #20 (Fix B + C) | 0/30 | 0.55 | v3, 0.75 | 0/5 | v2, v3 | 20 | 9 | 15.4 M |
| #22 Run A (B + C + D) | **8/30** | 0.35 | v4, **0.85** | 2/5 | v1–v4 | 16 | 6 | 12.8 M |
| **#24 Run A** (+ Fix E) | 1/30 | 0.35 | v1, 0.75 | 0/5 | v1 | 28 | 14 | 27.0 M |
| **#24 Run B** (+ Fix E + citations) | 1/30 | 0.45 | v2, 0.60 | 1/5 | v2 | 20 | 11 | 24.1 M |

### Suggested next steps

1. **Check every goal line, whatever type it is filed under:** ask for a `goal_state` claim wherever the extraction finds a `goal_requirement`. This is the smallest change and targets the main gap.
2. **Measure "region X matches region Y".** The run already had 14 counts against the top-left goal before v3 was written.
3. **Leave citations (C3) off** as built. They dropped a true edit and passed a wrong one.
4. **Finding the right goal is still open.** Rejecting wrong goals mostly leaves no goal. The issue already lists this as separate work, for example testing several goal guesses.

### Checks and output paths

- All 622 checks pass at `597ce96`, including the leak test. The win rule's text appears in no harness, rejected-edit store, analysis or proposal of rounds 1–5.
- No file in the earlier run folders (#16, #17, #18, #20, #22) has changed since this issue's work began, on TC1 or on my copy. All #24 jobs ran in `~/evo-harness-24`, so #23's folder was not used either. No #24 job is running.
- Part 6 (Run B's last, 76899): COMPLETED, 3 h 04 min; CPU efficiency 0.09%, memory 123 MB; no errors.
- Data and tables: `results/issue24/report.json`; figures: `results/issue24/figures/`; offline tests: `results/issue24/replay/`; script: `analysis/issue24_report.py`.
- Runs: `runs/ft09-v9e/` and `runs/ft09-v9e-c3/` on TC1 and copied back (archive, reports, harnesses, trajectories, frames).
- Work log: `WORK_LOG-24.md`.
