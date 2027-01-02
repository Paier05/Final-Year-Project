# Final report: Fix G on ls20, ft09 and vc33, 5 rounds from the best versions so far

All planned play is finished: round 0 and 5 rounds per game, then the final check on new seeds. The settings are #25's, plus Fix G: protected text (G1), the KEY CHANGES block (G2) and general skills (G3). Fix F stayed on, as the owner decided. The player and the Meta LLM were Qwen3.8-27B-FP8 throughout.

- **Starting points:** ls20 from v0, ft09 from #18's v8, vc33 from #25's v5. The ft09 and vc33 prompts were therefore written by **earlier evolution runs**, not by a person and not by this run.
- **Played:** 75 episodes in the rounds (seeds 1–5) and 30 in the final check (seeds 6–10).
- **Cost:** 20.5 h for the run, 8 h for the final check, 20 min for the smoke job; 117 M player tokens and 0.5 M Meta LLM tokens.
- **Where the numbers come from:** `analysis/issue27_report.py` builds every table and figure from the run files. All tables are in `results/issue27/tables.md`.

"Progress" is the Level 1 score (0 to 1) plus 1 for each level cleared after Level 1.

## Short answers

1. **G1: do later versions keep vc33's Level 1 clears, and does Level 2 improve?** Level 1 is kept: **19 of 20** episodes of the later versions cleared it, against 20 of 35 in #25 (p = 0.002). Level 2 did not improve: **0 clears in 35 episodes**.
2. **G2: does the player use the block, and does ls20 clear Level 1 more often?** The player writes about it in every turn that lists something, but ls20 did **not** clear more often: **0 of 10**, where 6 were needed. The block may even have **hurt**: the player reached the switch in 3 of 10 episodes, against 18 of 20 with the same version before (p = 0.002).
   **Follow-up (2027-01-02):** with G2 off, vc33's start version cleared Level 2 in **3 of 10** episodes again, as in #25; with G2 on it was 0 of 10. Too few episodes to prove that G2 is the cause (see the follow-up below).
3. **G3: does the Meta LLM make ft09's skills general, and does Level 2 move forward?** **No.** It tried 17 times. Two edits were played, in a version that was rejected, and neither was general. Level 2 was never cleared.

**No evolved version beat its starting version on new seeds, and no episode of this run cleared Level 2 in any game.**

## Final check: new seeds 6–10

![final check](figures/final_check.png)

| game | version | progress | Level 1 cleared (at move) | Level 2 cleared |
|---|---|---|---|---|
| ls20 | v0, the start | 0.54 | 0/5 | 0/5 |
| ls20 | v5, best at round 5 | 0.59 | 0/5 | 0/5 |
| ft09 | v0, the start | 0.95 | 4/5 (8, 18, 21, 280) | 0/5 |
| ft09 | v2, best at round 5 | 0.90 | 3/5 (59, 71, 73) | 0/5 |
| vc33 | v0, the start | 1.00 | 5/5 (7, 7, 18, 24, 29) | 0/5 |
| vc33 | v3, best at round 5 | 1.00 | 5/5 (7, 11, 11, 12, 15) | 0/5 |

ft09's rise in the rounds (1 of 5 clears for v0, 4 of 5 for v2) did not hold. v2 is v0 without one skill (`obstacle_map`), and over both sets of seeds they cleared 5 and 7 of 10.

## The rounds

![progress per round](figures/progress_per_round.png)

## G1: protected text works, for what it was meant to do

- **No line was lost.** Every later vc33 version kept all 5 lines of the winning text, and every ft09 version all 8. In #25, all seven later vc33 versions had replaced that text.
- **The rule never had to drop an edit** (0 `protected_text` drops). The Meta LLM saw the protected lines and added to them: 10 `append` edits were proposed on the three games and 6 passed. The one full rewrite it sent for vc33 also kept all 5 lines; it was dropped for naming a skill that did not exist.
- **Keeping Level 1 did not bring Level 2.** vc33's v3 added six "On Level 2" lines about the four buttons and the goal. It cleared Level 2 in none of its 10 episodes.

## G2: the block showed the wrong thing on ls20

![ls20 and the switch](figures/ls20_switch.png)

- **It often lists the lives counter.** In v0's 10 episodes, 618 of the 1,062 turns with a listed change showed only the lives counter at the bottom of the screen. It changes rarely, which is exactly what the block looks for.
- **The player takes it for the goal.** In 608 of those 618 turns its KEY CHANGES line calls the counter a goal, a target, an exit or something to collect.
- **It reaches the switch less often.** v0 touched the switch in 9 of 10 episodes in #23, 9 of 10 in #25, and 3 of 10 here. The harness files are identical. I first noticed this in round 0 (1 of 5); the final check, played later, shows the same (2 of 5; p = 0.04 on its own).
- **When the switch was found, the block could help.** In the only ls20 clear (v2, seed 3) the player noted that the pattern "changed when the block entered (30,19)" and then went to the goal. That is one episode.
- **On ft09 the block never listed anything**, in any version. ft09's results say nothing about G2.
- **On vc33 it listed correct and relevant facts** about Level 2's buttons, and the player answered every time. Level 2 was still cleared in 0 of 10 episodes, against 3 of 10 for the same version in #25. That difference may be chance (p = 0.11). The follow-up below tests it.

**Why the offline tests missed it:** they only looked at the turn right after the player touched the switch. They could not show what the block lists in all the other turns.

## Follow-up: vc33's start version again, with G2 off

The owner asked whether vc33's version clears Level 2 again without the KEY CHANGES block. Job 77633 played #25's v5 on seeds 1–10, 4 hours each, no evolution, with only G2 switched off (`config_control_27.yaml`).

| same vc33 files, 10 episodes each | Level 2 cleared | in turn | turns per episode (median) | moves on Level 2 (median) |
|---|---|---|---|---|
| #25, before G2 existed | 3 | 26, 64, 163 | 142–219 (185.5) | 82.5 |
| #27, G2 on | 0 | — | 138–176 (152) | 55 |
| **follow-up, G2 off** | **3** | 129, 180, 184 | 171–217 (205) | 100.5 |

- **By the rule set before the job, the cause stays open.** 3 of 10 falls in the "1 to 3" band; 4 were needed. Against 0 of 10 with G2, p = 0.11.
- **What is now clear:** #25's Level 2 clears were not a one-off. Without G2 the same version has cleared Level 2 in 3 of 10 episodes twice, 6 of 20 in total. Level 3 was reached and not cleared.
- **The test has a second difference, and it matters.** The follow-up's episodes had more turns in the same 4 hours (probably because 10 episodes shared the model, not 15). Two of the three clears came in turns 180 and 184, and no G2 episode of this version lasted beyond turn 176. Only one clear came within that length.
- **Other counts point at G2, but were not planned.** With #25's episodes added, 6 of 20 against 0 of 10 gives p = 0.065. All 35 vc33 episodes with G2, over all versions, had no Level 2 clear (p = 0.0013 against 6 of 20); 25 of those are evolved versions, so more than G2 differs.
- **It changes how G1's result reads.** All later vc33 versions played with G2 on, so their 0 Level 2 clears may be G2's doing and say little about G1.

## G3: the Meta LLM could not make the skills general

| what happened to the 17 edits of the three named skills | edits |
|---|---|
| dropped: no longer does the same on Level 1 (`level1_broken`) | 7 |
| dropped: fails its own test | 4 |
| dropped: repeats a rejected edit | 2 |
| dropped: crashes in the replay, or changes nothing | 2 |
| played (v1, rejected by the gate); neither is general | 2 |

- **The drops were right.** I ran the seven `level1_broken` skills next to the old ones on a saved Level 1 state. The new versions also pick up blocks from the other grids on the screen (16 to 36 values instead of 8 or 9) or click a wrong block. None of them worked on Level 2 either.
- **One side effect:** ft09's v4 tells the player that the skills "now auto-detect the grid positions". Those skill edits had been dropped, but the prompt line passed. No check compares a prompt line with the edits it depends on.

## What holds Level 2 back: the player stops moving

After clearing Level 1, the player mostly looks and thinks. Every ft09 and vc33 episode (70 of 70) ended on the 4-hour limit, not on the 400 moves:

| final check | median moves on Level 2 | median turns on Level 2 |
|---|---|---|
| ft09 v0 | 1.5 | 154 |
| ft09 v2 | 1 | 42 |
| vc33 v0 | 46 | 117 |
| vc33 v3 | 9 | 136 |

- **The gate rewards this.** vc33's v3 tied with v0 on progress and was accepted because it was cheaper by 0.018, and fewer moves were the largest part of that (0.013). In the final check it again cost less, only because it moved less: 62 moves on Level 2 in five episodes, against 356 for v0.
- This is not new: ft09's #18 v8 made 1 to 10 moves on Level 2 in #23's control as well.

## How far to trust this

- **The ls20 switch result is the strongest one**, but I chose that measure after seeing round 0. The final check repeats it on new episodes. #23's episodes had 20 minutes less each.
- **It does not separate the block from its request line.** Both were on in every episode, so I cannot say which of them distracts the player.
- **G1's comparison is with #25**, a separate run with 15 rounds. Most later vc33 versions here changed only skills, so only v3 tests added text.
- **Three fixes ran together.** Only round 0 and the final check's v0 show G2 alone.
- **Five seeds per version**, and the seed does not change the level. Differences of one or two clears mean nothing.
- **Who read the replies:** the offline replies were read by Claude, and the new first line showed which ones had the block. The counts in this report come from code.

## Recommendation

1. **Keep G1.** It cost nothing and the winning text survived.
2. **Turn G2 off, or repair it before using it again.** It was not shown to help in any game, and vc33 has cleared Level 2 only without it. A repair would leave out regions that change when a life is lost. Then count, on saved episodes, what the block lists over whole episodes before any cluster run.
3. **Stop asking for general skills the way G3 does.** Keep its Level 1 check: it stopped 7 broken skills.
4. **Next, make the player act on Level 2.** For example, require a move after a few turns without one, and do not count Level 2 moves as a cost in the gate. This affects both games that regularly reach Level 2, and can be tried from the same starting versions.
5. **Keep the starting versions as the best ones:** ls20 v0, ft09 #18's v8, vc33 #25's v5, all without G2. vc33's rate to beat on Level 2 is 6 of 20.
6. **Give compared versions the same number of turns.** A 4-hour limit gives more turns when fewer episodes share the model, and late clears depend on it.

## Differences from the issue

- Fix F was on (the issue recommended off; owner's decision).
- G2 got a stronger request line after its first offline test met the stop rule (owner's decision), and was tested again before the run.
- G3 has a fourth failure type: a skill that returns the same value everywhere.
