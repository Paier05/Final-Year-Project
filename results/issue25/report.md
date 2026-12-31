# Final report: Fix F on ls20, ft09 and vc33, 15 rounds, playing past Level 1

All planned play is finished: 15 rounds per game, then the final check on new seeds. The settings are #23's, plus Fix F and a 4-hour limit per episode (#23: 3 h 40 min). The player and the Meta LLM were Qwen3.8-27B-FP8 throughout.

- **Played:** 155 evolution episodes (seeds 1–5) and 30 final-check episodes (seeds 6–10).
- **Cost:** 61 hours of cluster jobs, 175 M player tokens and 2.1 M Meta LLM tokens in the evolution rounds.
- **Where the numbers come from:** `analysis/issue25_report.py` builds every figure and table from the run files. All tables are in [`tables.md`](tables.md).

"Progress" is the Level 1 score (0 to 1) plus 1 for each level cleared after Level 1. So 1 means Level 1 was cleared, and 2 means Level 2 was cleared too.

## Short answers

1. **Does the Meta LLM use the archive and the compose edit?** Hardly. It wrote **no compose edit** in 94 live edits, nor in the 60 test outputs before the run. It asked for two archived skills: one was dropped as a repeat, the other was played in a version that was then rejected. So no composed skill was ever checked or played, and the compose idea itself is **still untested**.
2. **Does showing skills in cleared vs failed levels change which skills are kept, deleted or combined?** I see no sign of it. The Meta LLM never deleted or merged a skill, the same as in #23. The numbers also had little to say: one skill, `grid_region`, is called in nearly every episode, whether it clears or not.
3. **How far does the player get against #23?**
   - **vc33: much further.** Its best version, v5, cleared Level 1 in all 10 of its episodes and **Level 2 in 3 of them**. In #23, 32 episodes reached Level 2 on any game and none cleared it.
   - **ls20 and ft09: no further.** The differences from #23 are within the noise.

**vc33's gain did not come from Fix F, as far as the run shows.** It came from one ordinary prompt edit in round 5. That edit uses no archived or composed skill, and its stated reason cites neither of the new sections.

## Final check: new seeds 6–10

![final check](figures/final_check.png)

| game | version | progress | Level 1 cleared (at move) | Level 2 cleared |
|---|---|---|---|---|
| ls20 | v0, start and final best | 0.71 | 0/5 | 0/5 |
| ft09 | v0, the start | 0.55 | 0/5 | 0/5 |
| ft09 | v4, best at round 5 | 0.55 | 0/5 | 0/5 |
| ft09 | v10, final best | 0.70 | 0/5 | 0/5 |
| vc33 | v0, the start | 0.13 | 0/5 | 0/5 |
| vc33 | **v5, final best** | **1.40** | **5/5** (5, 5, 7, 16, 48) | **2/5** (53, 99) |

- **vc33's gain holds on new seeds:** 1.20 on seeds 1–5 and 1.40 on seeds 6–10, against 0.33 and 0.13 for the start.
- **ft09 may have improved a little:** v10 beat v0 by 0.15 on both sets of seeds, but it never cleared a level.
- **ls20 did not improve:** no version beat the start.

## What happened in each game

![progress per round](figures/progress_per_round.png)
![levels per round](figures/levels_per_round.png)

### vc33: one good edit, then ten rounds that could not improve on it

- **What v5 says:** where the two maroon buttons are, that a click shifts the coloured regions sideways, and that the goal is probably to line those regions up with the yellow/lime blocks.
- **The goal carries over to Level 2.** In round 5, seed 4 clicked each of Level 2's four buttons once, worked out the shifts it needed, and cleared the level in 16 moves. A human needs 18.
- **After that, the Meta LLM threw away what worked.** It judged v5's text "Level-1-specific" and replaced it with general advice in all seven later versions that were played. They cleared Level 1 in 20 of 35 episodes (v5: 10 of 10), and Level 2 in none. The gate rejected all seven.

### ft09: stuck on a wrong goal

- v10 tells the player to make all eight outer blocks the same colour. It never got past 0.75 that way, and it cannot clear the level. The real goal is to match a reference pattern.
- From round 11 on, the Meta LLM dropped that goal, usually for the right one. Three of those five versions cleared Level 1 once each (v11, v13, v15), one of them in 4 moves. None beat v10 at the gate.
- v15 matched v10's mean progress and cost less. It was rejected because its worst episode was too far below v10's worst.

### ls20: the same idea, over and over

- Nearly every proposal was a skill or a prompt line to stop the player re-testing blocked moves. The skill `move_status` alone was proposed 7 times.
- In 9 of 15 rounds every edit was dropped, so nothing new was played.

## Question 1: the archive and the compose edit

| | outputs or edits | compose edits | archive imports | imports played |
|---|---|---|---|---|
| Test before the run (20 outputs per game) | 60 outputs | 0 | 3 | — (all dropped as repeats) |
| ls20, live | 32 Meta edits | 0 | 0 | 0 |
| ft09, live | 33 Meta edits | 0 | 1 | 1 (v13, rejected) |
| vc33, live | 29 Meta edits | 0 | 1 | 0 (dropped as a repeat) |

- **The one import that was played:** `read_3x3` in ft09's v13. The player called it 290 times in 5 episodes, but the one episode that cleared Level 1 had not used it by then. v13 cost more than v10 and scored 0.05 lower.
- **Imports are mostly blocked by the issue's own rule.** Archived skills usually come from rejected versions, so the repeat check drops them unless a compose edit uses them. `read_3x3` got through because the original was added by a rule and not by the Meta LLM, and the check only compares edits of the same type.
- **No skill calls another skill** in any of the 31 played versions, so the final versions' call graphs have no links.
- **Harness and input sizes:** the final versions hold 4 skills (ls20, vc33) and 7 (ft09). The archive section took up to 5,962 characters and the cleared/failed section up to 2,340, of a Meta input that grew from about 50,000 to 89,000.

## Question 2: skills in cleared vs failed levels

Level 1, `grid_region` against the other skills of each final version (episodes that called it / that had it):

| game | `grid_region`, cleared | `grid_region`, not cleared | other skills, cleared | other skills, not cleared |
|---|---|---|---|---|
| ls20 (v0) | 1/1 | 34/34 | never called | `obstacle_map` 22/34, `bfs_to_target` 10/34, `player_detector` 5/34 |
| ft09 (v10) | 3/3 | 54/57 | never called | 0 to 5 episodes each |
| vc33 (v5) | 25/26 | 34/34 | 1/26 at most | 4/34 at most |

- **Nothing separates cleared from failed levels.** Of 18 comparisons, one had p < 0.05: `grid_region` calls per move on vc33. It disappears when v5 and its successors are compared only with each other (p = 0.63), so it only shows that those versions both cleared more and looked at the grid more.
- **Only one edit cites this evidence:** ft09's import of `read_3x3`, "used in v11 (which reached Level 2) and is a proven helper". That rested on a single cleared episode.
- **All 32 proposed deletes came from the fixed rule**, none from the Meta LLM.

The tables for every level, including Levels 2 and 3, are in [`tables.md`](tables.md#f3-for-the-final-parents-skills-in-cleared-vs-failed-levels).

## Question 3: against #23

![#23 and #25](figures/vs_issue23.png)

All evolution episodes up to each round (seeds 1–5):

| game | up to round | highest level reached, #23 / #25 | levels cleared per episode | Level 1 clears | tokens per level cleared | rounds with no new version | edits dropped |
|---|---|---|---|---|---|---|---|
| ls20 | 5 | 2 / 2 | 0.15 / 0.04 | 3 of 20 / 1 of 25 | 7.4 M / 25.3 M | 2 / 1 | 80 % / 62 % |
| ls20 | 10 | 2 / 2 | 0.17 / 0.03 | 5 of 30 / 1 of 30 | 6.5 M / 30.3 M | 5 / 5 | 82 % / 73 % |
| ls20 | 15 | 2 / 2 | 0.13 / 0.03 | 6 of 45 / 1 of 35 | 8.0 M / 35.6 M | 7 / 9 | 80 % / 78 % |
| ft09 | 5 | 1 / 1 | 0 / 0 | 0 of 30 / 0 of 25 | — / — | 0 / 1 | 59 % / 66 % |
| ft09 | 10 | 2 / 1 | 0.04 / 0 | 2 of 50 / 0 of 35 | 31.7 M / — | 1 / 4 | 75 % / 75 % |
| ft09 | 15 | 2 / 2 | 0.07 / 0.05 | 5 of 75 / 3 of 60 | 17.8 M / 21.5 M | 1 / 4 | 77 % / 71 % |
| vc33 | 5 | 1 / **3** | 0 / 0.28 | 0 of 30 / 6 of 25 | — / 3.8 M | 0 / 1 | 67 % / 71 % |
| vc33 | 10 | 2 / **3** | 0.03 / 0.38 | 1 of 40 / 16 of 45 | 31.3 M / 3.1 M | 3 / 2 | 74 % / 69 % |
| vc33 | 15 | 2 / **3** | 0.04 / 0.45 | 2 of 55 / 26 of 60 | 20.1 M / 2.8 M | 5 / 4 | 73 % / 76 % |

- **#23's episodes had 20 minutes less, but that does not explain vc33.** All three Level 2 clears came before 3 h 40 min (at 0:36, 1:07 and 3:14), and so did every Level 1 clear of v5 (the latest at 1:42).
- **On new seeds, #23's final versions did as well or better on the other two games:** 0.68 on ls20 (here 0.71) and 0.80 with 2 of 5 clears on ft09 (here 0.70 with none).

**Most episodes still end on the time limit**, often long before the 400 moves are used:

| game | evolution episodes ended by the time limit | at move (lowest – median – highest) | #23 |
|---|---|---|---|
| ls20 | 35 of 35 | 94 – 201 – 364 | 43 of 45 |
| ft09 | 58 of 60 | 16 – 129 – 361 | 70 of 75 |
| vc33 | 55 of 60 | 20 – 87 – 380 | 9 of 55 |

## How far to trust this

- **vc33's v5 is better than its start and than #23's best:** 10 of 10 Level 1 clears over both sets of seeds, against 1 of 10 for v0 and 3 of 10 for #23's v14.
- **Its Level 2 rate is uncertain.** 3 of 10 episodes shows that Level 2 can be cleared, not how often.
- **Each setting ran once.** #18 found that when such a jump comes is largely luck. One run with Fix F and one without cannot show that Fix F helped or hurt.
- **Five seeds are too few for the small differences** on ls20 and ft09. The unchanged v0 scored 0.69 and 0.71 on ls20 here, and 0.81 and 0.73 in #23.
- **The seed does not change the level.** Seeds 6–10 test reliability on the same levels, and the cleared/failed split shows the model's randomness, not different tasks.
- **Changes during the run:**
  - The issue asks for 6-hour jobs. From round 2 on they were 48-hour jobs, at the owner's request.
  - The model was down for about 19 hours from 29 December. ft09's round 13 and vc33's round 11 were cut off and replayed from the start.
  - ls20 finished first, so later rounds had 10 episodes sharing the model and not 15.

## Recommendation

- **Don't run Fix F again as it is.** The model does not pick up the new edits when they are only offered. To test composing, first ask for a compose edit outright in a cheap offline replay, and only play it if good ones appear.
- **Continue vc33 from v5.** It is the first version that clears Level 2. New edits should add to its text and not replace it.
- **Check the goal in the prompt.** ft09 again spent its rounds on a wrong goal, as #23 did.
- **Speed up play before adding rounds.** 148 of the 155 evolution episodes ran out of time, not moves.

## Per game: which versions were kept

![ls20](figures/ls20_lineage.png)
![ft09](figures/ft09_lineage.png)
![vc33](figures/vc33_lineage.png)
