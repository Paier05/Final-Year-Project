# Final report: 15 rounds on ls20, ft09 and vc33, playing past Level 1

All planned play is finished. Each game ran **15 rounds** from v0 with **400 moves** per episode, and episodes went on past Level 1. The issue asked for 20 rounds and 500 moves; both were cut with the owner's agreement. The player and the Meta LLM were Qwen3.8-27B-FP8 throughout.

- **Played:** 175 evolution episodes (seeds 1–5), 40 final-check episodes and 15 control episodes (both seeds 6–10).
- **Cost:** 24 cluster jobs, 74 hours, 177.6 M player tokens and 1.8 M Meta LLM tokens in the evolution rounds.
- **Where the numbers come from:** `analysis/issue23_report.py` builds every figure and table from the run files. All tables are in [`tables.md`](tables.md).

"Progress" is the Level 1 score from 0 to 1, where 1 means Level 1 was cleared.

## Short answers

1. **Does the harness keep improving after round 10, and do tokens per cleared level keep falling?** Mostly no.
   - ls20 and ft09 kept their round 1 version to the end. Only vc33 improved after round 10 (v14, round 14).
   - Tokens per cleared level did not fall steadily. A round that cleared a level spent about 3 to 8 M tokens per clear.
2. **How far past Level 1 does the player get?** It reaches Level 2 but never clears it: 32 episodes got there and 0 cleared it. A harness evolved on Level 1 gave no visible help on Level 2.
3. **How many Level 1 clears need more than 200 moves?** 3 of the 18 clears by #23's harnesses, all on vc33. They cost 0.42, 0.62 and 1.14 M tokens up to the clear.
4. **With the harness fixed, what do more moves and continued play change?** Almost nothing. #18's harnesses cleared Level 1 about as often as before (10 of 15, the same as #18) and cleared nothing beyond it.

**The main result is negative:** on Level 1, #23 ended behind #18 on ft09 and vc33, although it ran longer and had twice the moves.

## Final check and control: new seeds 6–10

![final check](figures/final_check.png)

| game | harness | progress | Level 1 cleared | at move |
|---|---|---|---|---|
| ls20 | v0, the start | 0.73 | 0/5 | — |
| ls20 | v1, final best | 0.68 | 0/5 | — |
| ls20 | #18's final (v0) | 0.67 | 0/5 | — |
| ft09 | v0, the start | 0.40 | 0/5 | — |
| ft09 | **v1, final best** | **0.80** | **2/5** | 49, 59 |
| ft09 | #18's final (v8) | 1.00 | 5/5 | 40, 42, 65, 95, 108 |
| vc33 | v0, the start | 0.27 | 1/5 | 155 |
| vc33 | v5, best at round 5 | 0.07 | 0/5 | — |
| vc33 | v6, best at round 10 | 0.07 | 0/5 | — |
| vc33 | **v14, final best** | **0.60** | **2/5** | 247, 395 |
| vc33 | #18's final (v10) | 1.00 | 5/5 | 3 in every episode |

- **ft09 improved clearly:** v1 beat v0 by 0.35 on seeds 1–5 and by 0.40 on seeds 6–10.
- **vc33 probably improved:** v14 beat v0 by 0.13 and then by 0.33. That rests on one or two cleared episodes each time.
- **ls20 did not improve:** v1 is within the noise of v0 on both sets.

## Question 1: improvement after round 10, and tokens

![progress per round](figures/progress_per_round.png)

| game | best at round 5 | round 10 | round 15 | tokens per cleared level, rounds 1–5 / 6–10 / 11–15 |
|---|---|---|---|---|
| ls20 | v1 (0.82) | v1 | v1 | 8.4 M / 5.2 M / 15.7 M |
| ft09 | v1 (0.75) | v1 | v1 | no clear / 14.3 M / 8.6 M |
| vc33 | v5 (0.13) | v6 (0.20) | v14 (0.27) | no clear / 6.3 M / 9.0 M |

- **ft09's falling numbers come from rejected versions.** Its best round was the last: v15 cleared 2 of 5. It was still rejected, because its mean progress equalled v1's (0.75) and it cost more.
- **Most proposed edits never reached a game.** 143 of 186 were dropped by the checks, 107 of them as repeats of rejected edits. In 13 of the 45 rounds nothing was left to play.
- **The Meta LLM went in circles.** ft09's v10 to v15 all add a skill called `read_all_grids`. The repeat check misses it because the wording changes.

![tokens per cleared level](figures/tokens_per_level.png)

## Question 2: playing past Level 1

![levels reached](figures/levels_per_round.png)
![moves per level](figures/actions_per_level.png)

| Level 2 | reached | cleared |
|---|---|---|
| evolution rounds | 13 of 175 | 0 |
| final check | 5 of 40 | 0 |
| control (#18's harnesses) | 10 of 15 | 0 |
| first attempt at 500 moves (stopped early) | 4 of 15 | 0 |

- **More moves would not have fixed vc33.** #18's harness spent 397 moves on Level 2 in every control episode (a human needs 18), nearly all on the same four spots or fewer, and lost 7 times.
- **ft09's stored knowledge does not transfer.** #18's skill reads the Level 1 pattern at fixed places. On Level 2 the player made only 1 to 10 moves in 73 to 120 turns.
- **ls20 sometimes ran out of time.** Its Level 2 needs 123 moves from a human. Two of its six episodes there got 14 and 64 moves before the time limit; the other four made 121 to 166 and still failed.
- **Caveat:** #18's harnesses still say "complete Level 1", because the control keeps them unchanged. #23's own harnesses ask for as many levels as possible and did not clear Level 2 either.

## Question 3: Level 1 clears after move 200

| game | version | played in | move | tokens up to the clear |
|---|---|---|---|---|
| vc33 | v6 | round 6 | 237 | 416,682 |
| vc33 | v14 | final check | 247 | 616,129 |
| vc33 | v14 | final check | 395 | 1,142,141 |

The other 15 clears came at moves 9 to 155, so #18's limit of 200 hid few clears. Of the 53 evolution episodes that used all 400 moves, only 1 cleared Level 1.

## Question 4: the control

| game | harness | #18: 200 moves, stops at the clear | #23: 400 moves, plays on |
|---|---|---|---|
| ls20 | v0 | 0.79, 1/5 | 0.67, 0/5 |
| ft09 | v8 | 0.95, 4/5 | 1.00, 5/5 |
| vc33 | v10 | 1.00, 5/5 | 1.00, 5/5 |

- Every clear in the control came by move 108, so none needed the extra moves. The differences of one episode are within the noise.
- Playing on cost 1.14 M tokens per episode on ft09 and 0.63 M on vc33, and cleared no further level.

## Compared with #18

![#18 and #23](figures/vs_issue18.png)

| game | #18 at round 5 | #18 at round 10 | #23 at round 5 | #23 at round 10 |
|---|---|---|---|---|
| ls20 | 0.75, 1/5 | 0.75, 1/5 | 0.82, 2/5 | 0.82, 2/5 |
| ft09 | 0.80, 1/5 | 1.00, 5/5 | 0.75, 0/5 | 0.75, 0/5 |
| vc33 | 0.87, 4/5 | 1.00, 5/5 | 0.13, 0/5 | 0.20, 1/5 |

The two runs differ in move budget, cost scale and when an episode ends, so this is not a clean comparison. #18's jump came from finding one key fact about the level: which pattern to match on ft09, which button to click on vc33. #23 started again from v0, and its kept harnesses hold only a vague version: ft09's v1 says the goal is "likely to match a specific pattern" without saying which, and vc33's v14 only suggests trying the buttons. #18 already showed that when such a jump comes is largely luck, so I can't say how much of the gap is due to #23's settings.

## Why the player gets stuck

1. **It repeats moves that don't help.** Among episodes without a clear, the last 76 % of moves on ls20 and 83 % on ft09 brought no better position. On vc33 the median episode never got closer than the start.
2. **It chases the wrong goal.** On ft09 and vc33 a bar counts the moves, and a full bar means the game is lost. The player often treats filling it as the goal.

![wrong goal](figures/wrong_goal.png)

- On vc33 this grew from 35 % of turns in round 0 to 88 % in round 15. v5 and v6 added skills that count the bar's cells.
- v14's prompt still talks about converting those cells, but it also says to try the maroon buttons, which is how Level 1 is really cleared. v15 then told the player to ignore the buttons, based on a false claim the fact-check could not verify, and scored 0.
- These shares come from a text search with hand-read samples, so they are approximate.

## How far to trust this

**Five seeds are too few for small differences.** The same harness, played again, moved this much:

| harness | progress each time it was played |
|---|---|
| ft09 v1 | 0.65, 0.75, 0.80 |
| ls20 v0 | 0.81, 0.73 |
| vc33 v0 | 0.13, 0.27 |
| vc33 v14 | 0.27, 0.60 |

Only ft09's gain from v0 to v1 is clearly larger than that. The seed does not change the level either (found in #18), so seeds 6–10 test reliability on the same level, not generalisation.

**Conditions changed during the run:**

| what | affects |
|---|---|
| 122 of the 175 episodes ended on the time limit (3 h 40 min), because the model is slow | mostly ls20 and ft09 |
| Before streaming, long replies were cut off and lost | ls20 rounds 0–8, ft09 rounds 0–2, vc33 rounds 0–5 |
| A harness bug let the player overwrite `grid()`; fixed from part 10 | ft09's v4 and v5 are **not valid results** |
| ft09's v1 was replayed after round 10 and its new result used from round 11 | the new values would have rejected v6, v8, v9 and v10 too |
| 5 to 15 episodes shared the model, which changes how many turns fit | the cost part of the gate score |

## Recommendation

- **Don't add rounds to this setup.** Two of three games found nothing after round 1.
- **Check the goal before evolving further.** A wrong goal in the harness wastes whole rounds, and nothing in #23 catches it.
- **To study Level 2, start from #18's harnesses, not v0.** They clear Level 1 reliably on ft09 and vc33. Level 2 needs its own progress score; today a clear is all or nothing.
- **Make the gate less noisy:** more episodes per version, or count clears as well as mean progress.

## Per game: which versions were kept

![ls20](figures/ls20_lineage.png)
![ft09](figures/ft09_lineage.png)
![vc33](figures/vc33_lineage.png)

**Side result, the first attempt at 500 moves:** stopped after 2 h 47 min when the settings were changed. All 15 episodes used v0 and were unfinished. Four had cleared Level 1 (ls20 at moves 30 and 93, vc33 at 35 and 195) and none had cleared Level 2.
