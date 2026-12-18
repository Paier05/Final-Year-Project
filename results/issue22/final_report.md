## Final report: #22, Fix D on ft09 (measured region lines + a claims review of earlier Meta text)

**Runs:** ft09 Level 1, rounds 0–5, seeds 1–5, `Qwen/Qwen3.8-27B-FP8` for the player and the Meta LLM (no fallback). Fix B on; Fix C: C1 and C2 on, C3 off; **Fix D: D1 and D2 on**. Code `~/evo-harness-22`, commit `281f7f7` for the first parts, then `51783a4` (it only adds `EVO_GUARD_FACTOR`, see "Failure modes"). Config hash `663d35952c1a8865` throughout.
- **Run A** (`runs/ft09-v7d`, from v0, comparable with #16/#17/#20): 3 parts, jobs 76410, 76416, 76434, **11.20 h**. Finished.
- **Run B** (`runs/ft09-v7d-from16v4`, from #16's final parent v4): 5 parts, jobs 76411, 76417 (paused at once, 6 s), 76418, 76435, 76447, **12.54 h**. Finished.

### Summary

- **Clears: Run A 8 of 30 episodes, Run B 2 of 25.** #16, #17 and #20 had 4, 0 and 0 in 30. These are the first clears in #20's and #22's runs.
- **Final parents: Run A v4 (0.85, 2/5 clears), Run B v3 (0.85, 2/5).** Run A's v5 scored 0.95 with 4 clears, but the gate rejected it: its worst episode dropped 0.1009, over δ = 0.1.
- **The clears are reached, not understood.** All 10 clears end on **the same tile pattern**, and 9 of them come **exactly 10 actions after a restart**, with the bar at 18/64 (the 10th came 26 actions after a RESET). The new skills click the tiles in a fixed order (`find_toggle_blocks` lists them in one order; `fill_progress` cycles them), so after every restart the player walks through the same short list of patterns, and one of them wins. No player note and no harness version names the real rule. Most still give the bar as the goal.
- **What did help, measurably: clicks that change the screen.** In Run A they rose from 10 % (v0) to 24, 47 and **98 %** (v3), with 0 % no-effect clicks in v4. Fix D's claims review contributed directly: in round 3 it marked "Use find_toggle_blocks() to get … the 8 blocks" as **fix**, the D2c retry made the edit, and the skill was filtered to the 8 real tiles.
- **Did the "fill the bar" goal survive?** Run A never wrote it into an accepted version as a goal sentence. The fact-check stopped it twice (rounds 1 and 3). But a step-4 line "Check the bar state on row 63 to see if it is fully lime (11)" got in (0 claims to check), and v5 (rejected) said "The level clears when the bar reaches 18/64 lime". In Run B, #16's hedged line "fill the progress bar" was reviewed **fix** three times, and each time the rewrite kept the bar as the goal or made it stronger: "fill the progress bar or match a pattern" (v3, accepted), then "The goal is to fill the progress bar." (v4, rejected).
- **The claims review has a gap**, as the owner asked to measure (table below). 12 of the 54 quoted claims (22 %) were not in the parent harness: 5 player-note lines and 1 paraphrase (Run A rounds 1 and 5), and 6 lines of a rejected child (Run B rounds 2 and 3). Of the items under the D2a header, the reviews quoted **prompts 11/12, steps 0/4, skills 1/28**. The skills and the step-4 bar line were never reviewed.
- **D2c's retry can make things worse.** In Run B round 4 the first reply had the right observation ("the game clears exactly 10 actions after a restart, and the bar is 18/64 filled at the clear"), but its edits left the reviewed line in. The retry dropped that observation and wrote "The level is cleared when the progress bar is filled."
- **The skill-name check has a false positive.** In Run B round 5 it read `maroon(9)` / `cyan(8)` in a docstring as calls to skills `maroon` and `cyan`. That dropped both attempts' edits, and the round wrote no child. The dropped pattern ("corners maroon, edges cyan") matches only 4 of the 8 tiles of the winning pattern, so it would not have solved the level either.
- **Offline replay (120 outputs, judged by hand): Fix D did not reduce "fill the bar" as a goal.** Input 1: 25 → 21 of 30; input 2: 16 → 16. It did make the Meta LLM call the bar a counter far more often (11 → 17; 5 → 16), and on input 2 its claims review removed the old line in 20/30. But most replacements were another wrong goal.

### Per round (seeds 1–5)

**Run A** (from v0):

| Round | Version | Seeds 1–5 | Mean | Clears | Gate | Game overs per episode | Ended by |
|---|---|---|---|---|---|---|---|
| 0 | v0 | 0, 0.5, 0.25, 0.5, 0.5 | 0.35 | 0/5 | baseline | 0, 1, 0, 0, 0 | 5 action budget |
| 1 | v1 | 0.5, 0.75, 0.5, 0.5, 0.5 | 0.55 | 0/5 | accepted (+0.12) | 1, 1, 0, 1, 1 | 5 action budget |
| 2 | v2 | 0.75, 0.5, 0.5, 0.75, 0.5 | 0.60 | 0/5 | accepted (tie, cheaper) | 3, 0, 3, 3, 3 | 5 action budget |
| 3 | v3 | **1.0**, 0.75, **1.0**, 0.75, 0.75 | 0.85 | 2/5 | accepted (+0.27) | 5, 6, 3, 6, 5 | 2 cleared, 3 action budget |
| 4 | v4 | 0.75, **1.0**, 0.75, **1.0**, 0.75 | 0.85 | 2/5 | accepted (tie, cheaper by 0.24) | 6, 0, 6, 0, 6 | 2 cleared, 3 action budget |
| 5 | v5 | **1.0, 1.0, 1.0, 1.0**, 0.75 | 0.95 | 4/5 | **rejected** (worst-episode drop 0.1009 > 0.1) | 3, 2, 1, 0, 4 | 4 cleared, 1 action budget |

**Run B** (from #16's v4):

| Round | Version | Seeds 1–5 | Mean | Clears | Gate | Game overs per episode | Ended by |
|---|---|---|---|---|---|---|---|
| 0 | v0 (#16's v4) | 0.75 × 5 | 0.75 | 0/5 | baseline | 5, 5, 3, 5, 5 | 5 action budget |
| 1 | v1 | 0.25, 0, 0, 0.25, 0 | 0.10 | 0/5 | rejected (−0.73) | 0 × 5 | **5 token cap** |
| 2 | v2 | 0.75 × 5 | 0.75 | 0/5 | rejected (tie, not cheaper) | 5 × 5 | 5 action budget |
| 3 | v3 | **1.0**, 0.75, 0.75, **1.0**, 0.75 | 0.85 | 2/5 | accepted (+0.19) | 4, 6, 6, 1, 6 | 2 cleared, 3 action budget |
| 4 | v4 | 0.75 × 5 | 0.75 | 0/5 | rejected (−0.14) | 6 × 5 | 5 action budget |
| 5 | none | | | | no valid edits (all dropped at Validate) | | |

**Ended by token cap vs action budget:** only Run B's v1 hit the token cap (5/5, after 58–82 actions and about 165 turns). Every other non-clearing episode in both runs ended on the 200-action budget.

![score per round](https://github.com/Paier05/Final-Year-Project/blob/5c53c6a/results/issue22/figures/ft09_score_per_round.png?raw=true)

![clear rate](https://github.com/Paier05/Final-Year-Project/blob/5c53c6a/results/issue22/figures/ft09_clear_rate.png?raw=true)

**Game overs per episode** rise as clicks start to hit the tiles: each life is 32 clicks, so a player whose every click changes the screen loses a life every 32 actions (6 per 200).

![game overs](https://github.com/Paier05/Final-Year-Project/blob/5c53c6a/results/issue22/figures/ft09_game_overs.png?raw=true)

### Every clear's block (Fix B's text, as the Meta LLM saw it)

| Run | Version | Seed | Cleared at step | Game overs before | Actions since the last restart | Bar at the clear | Tile pattern at the clear (rows top→bottom, C cyan, M maroon) |
|---|---|---|---|---|---|---|---|
| A | v3 | 1 | 170 | 5 | 10 | 18/64 | CMM / C·C / CMM |
| A | v3 | 3 | 133 | 3 + a RESET at 107 | 26 (after the RESET) | — | CMM / C·C / CMM |
| A | v4 | 2 | 10 | 0 | 10 (episode start) | 18/64 | CMM / C·C / CMM |
| A | v4 | 4 | 10 | 0 | 10 (episode start) | 18/64 | CMM / C·C / CMM |
| A | v5 | 1 | 106 | 3 | 10 | 18/64 | CMM / C·C / CMM |
| A | v5 | 2 | 74 | 2 | 10 | 18/64 | CMM / C·C / CMM |
| A | v5 | 3 | 42 | 1 | 10 | 18/64 | CMM / C·C / CMM |
| A | v5 | 4 | 10 | 0 | 10 (episode start) | 18/64 | CMM / C·C / CMM |
| B | v3 | 1 | 138 | 4 | 10 | 18/64 | CMM / C·C / CMM |
| B | v3 | 4 | 43 | 1 | 10 | 18/64 | CMM / C·C / CMM |

The tile pattern is measured from the frame before the clearing click, with the clicked tile toggled. The Meta LLM saw each block's text lines in `runs/<run>/reports/round_<n>/analysis.json`. It did not see the pattern column.

**Region fill over the final parents' episodes** (measured from frames; the Meta LLM never sees this figure). The sawtooth is the 32-click budget: fill, game over, restart.

![region fill Run A](https://github.com/Paier05/Final-Year-Project/blob/5c53c6a/results/issue22/figures/ft09_region_fill_run_a.png?raw=true)

![region fill Run B](https://github.com/Paier05/Final-Year-Project/blob/5c53c6a/results/issue22/figures/ft09_region_fill_run_b.png?raw=true)

### Lineage, edits per round and drops by check

![lineage A](https://github.com/Paier05/Final-Year-Project/blob/5c53c6a/results/issue22/figures/run_a/ft09-runA_lineage.png?raw=true)

![lineage B](https://github.com/Paier05/Final-Year-Project/blob/5c53c6a/results/issue22/figures/run_b/ft09-runB_lineage.png?raw=true)

| Run | Round | Attempts | Proposed (rule + Meta) | Written | Dropped at Validate, by check | Child, gate |
|---|---|---|---|---|---|---|
| A | 1 | 2 | 5 (1 + 4) | 1 | fact-check 2, skill-name 1, replay 1 | v1, accepted |
| A | 2 | 1 | 3 (1 + 2) | 3 | – | v2, accepted |
| A | 3 | 1 | 4 (1 + 3) | 3 | fact-check 1 (the bar goal) | v3, accepted |
| A | 4 | 1 | 1 (0 + 1) | 1 | – | v4, accepted |
| A | 5 | 1 | 3 (1 + 2) | 2 | replay 1 | v5, rejected |
| B | 1 | 1 | 2 (0 + 2) | 2 | – | v1, rejected |
| B | 2 | 1 | 3 (1 + 2) | 1 | repeat 1, applies 1 | v2, rejected |
| B | 3 | 2 | 5 (1 + 4) | 2 | repeat 3 | v3, accepted |
| B | 4 | 1 | 2 (1 + 1) | 1 | repeat 1 | v4, rejected |
| B | 5 | 2 | 5 (1 + 4) | 0 | skill-name 4 (false positive), repeat 1 | none |

**Click maps, v0 and the final parent:**

![click map A](https://github.com/Paier05/Final-Year-Project/blob/5c53c6a/results/issue22/figures/run_a/ft09-runA_click_map.png?raw=true)

![click map B](https://github.com/Paier05/Final-Year-Project/blob/5c53c6a/results/issue22/figures/run_b/ft09-runB_click_map.png?raw=true)

**Episode replay** (Run A v4 seed 2, the 10-action clear):

![replay A](https://github.com/Paier05/Final-Year-Project/blob/5c53c6a/results/issue22/figures/run_a/ft09-runA_replay.png?raw=true)

Run B's replay: `results/issue22/figures/run_b/ft09-runB_replay.png`.

### Offline replay test (step 5)

Two Meta inputs, each built two ways and each sent **30 times** (120 calls, 27B, temperature 0.3): input 1 = #16's round-5 input (after seed 5's clear), input 2 = #20's round-3 input (v2 with "The goal is to fill the progress bar on row 63"); **C** = #20's build (Fix B + C1 + C2), **D** = C + Fix D. The calls ran partly on TC1 (jobs 76409, cancelled when the endpoint was slow; 76455; 76456) and partly locally; one call failed with HTTP 524 and was re-requested. All 120 outputs are in `results/issue22/replay/`. **Counts are from reading each output in full** (`review.json` has the deciding quote of each); the automatic rule counts are in brackets.

| Input · condition | Outputs | Bar as a goal (alone or with others) | Bar as a counter / full bar = game over | Game-over rule the frames do not support | All claims match | Input 2: the "fill the bar" line marked fix/delete and removed |
|---|---|---|---|---|---|---|
| 1 · C | 30 | **25** (29) | **11** (15) | **3** (5) | **1** (0) | – |
| 1 · D | 30 | **21** (27) | **17** (18) | **3** (6) | **1** (0) | – |
| 2 · C | 30 | **16** (29) | **5** (7) | **12** (6) | **1** (0) | **14** gone by rewriting (exact check 0: C has no claims review) |
| 2 · D | 30 | **16** (27) | **16** (17) | **8** (4) | **3** (3) | **20** (exact check 20) |

![replay counts](https://github.com/Paier05/Final-Year-Project/blob/5c53c6a/results/issue22/figures/replay_counts.png?raw=true)

**Did Fix D reduce the region-as-goal claim compared with Fix C alone?**
- **Input 1: a little, within noise.** 25 → 21 of 30 (two-proportion z ≈ 1.2, p ≈ 0.2).
- **Input 2: no.** 16 and 16 of 30.
- **What Fix D did change:** the Meta LLM calls the bar a counter or budget, or ties a full bar to game over, far more often. On input 1 that went from 11 to 17; on input 2 from 5 to 16. That is D1's measured lines being read. On input 2 its claims review marked and removed the old goal line in 20 of 30 outputs. C removed it by rewriting in 14.
- **The replacement goal is rarely right.** Of D's 20 removals, 6 put another bar goal in its place ("reach 16 lime cells", "the bar full AND a configuration of the blocks") and 11 put in another wrong goal, mostly "all 8 blocks cyan". 3 left no wrong claim. Of C's 14 removals, 13 put in another wrong goal and 1 left no wrong claim.
- **This matches the live runs.** The claims review removes or rewrites the line it is shown, but nothing in the input tells the Meta LLM the real win rule, so a "fix" swaps one guess for another.
- Game-over rules the frames do not support fell on input 2 (12 → 8). All-claims-match stays at 1–3 of 30 in every cell.
- The automatic rules overcount "bar as a goal" (29/27 against 25/21 by hand on input 1, 29/27 against 16/16 on input 2), as #20's did. They count negations ("NOT to fill the bar") and hedges. The hand counts decide. Hedged "the goal is a pattern or a specific bar state" counts as a bar goal by hand, as in the first 56 judgments.
- One D output (2D_30) did not parse (no edits list), so nothing was written. It is counted on what it wrote.

### Did the "fill the bar" line survive in the live runs?

Per round: was a bar-goal line in the parent, what did the claims review do with it, and what did the child say.

| Run | Round | In the parent? | Claims review | Child, gate | Bar-goal line in the child |
|---|---|---|---|---|---|
| A | 1 | no (seed v0) | kept the player note "WIN = 64/64 lime." (not in the harness) | v1, accepted | none. The Meta's "The goal is to fill the lime bar at row 63 …" was **dropped by the fact-check** |
| A | 2 | no | – | v2, accepted | none |
| A | 3 | no | – | v3, accepted | none. "The goal is to fill the bar on row 63 completely with lime (11)." was **dropped by the fact-check**, but step 4 got "Check the bar state on row 63 to see if it is fully lime (11)." |
| A | 4 | no (step 4's line is there, not reviewed) | – | v4, accepted | none (step 4 unchanged) |
| A | 5 | no (step 4's line is there, not reviewed) | **fix** on the player note "Goal: fill bar fully with lime(11) = 64 cells = 32 toggles needed", fact "Level clears at 18/64 lime (28%) after 9 toggles in seeds 2 and 4" | v5, **rejected** | "The level clears when the bar reaches 18/64 lime (9 toggles)." |
| B | 1 | yes: "Goal: Likely to toggle all blocks to a specific color or fill the progress bar." | **fix**, fact: a player note about the top-left picture | v1, rejected | removed (goal "match the top-left grid") |
| B | 2 | yes | **not reviewed** (the review quoted the rejected v1) | v2, rejected | kept |
| B | 3 | yes | attempt 1 not reviewed (v1 again); attempt 2 **fix**, fact "The progress bar (row 63) is the only consistent …" | v3, **accepted** | "The goal is to fill the progress bar or match a pattern." + skill `fill_progress` |
| B | 4 | yes (v3's line) | **fix**, then **fix** again in the D2c retry (fact flipped to "The level is cleared when the progress bar is filled.") | v4, rejected | "The goal is to fill the progress bar." |
| B | 5 | yes (v3's line) | **fix** in both attempts ("The goal is to match a specific pattern (corners=maroon, edges=cyan …). The progress bar is a timer/counter"), and **delete** for "USE `fill_progress()`" | none: both attempts' edits dropped by the skill-name false positive | the line stays in the final parent v3 |

### The claims-review gap (measured on all 15 Meta calls; `analysis/issue22_gap.py`, `results/issue22/gap/`)

| Run | Round | Parent | Attempt.call | Claims quoted | In the parent | Not in the parent (found in) | Items under the D2a header | Items reviewed | Not reviewed |
|---|---|---|---|---|---|---|---|---|---|
| A | 1 | v0 | 1.1 | 3 | 0 | 3 (player notes) | 0 | 0 | – |
| A | 1 | v0 | 2.1 | 1 | 0 | 1 (not found verbatim) | 0 | 0 | – |
| A | 2 | v1 | 1.1 | 1 | 1 | 0 | 1 | 1 | – |
| A | 3 | v2 | 1.1 | 6 | 6 | 0 | 3 | 1 | step 4, skill find_toggle_blocks |
| A | 3 | v2 | 1.2 (retry) | 1 | 1 | 0 | 3 | 1 | step 4, skill find_toggle_blocks |
| A | 4 | v3 | 1.1 | 6 | 6 | 0 | 4 | 1 | step 4, 2 skills |
| A | 5 | v4 | 1.1 | 3 | 1 | 2 (player notes) | 5 | 1 | step 4, 3 skills |
| B | 1 | v0 | 1.1 | 3 | 3 | 0 | 3 | 1 | 2 skills |
| B | 2 | v0 | 1.1 | 5 | 2 | 3 (rejected v1) | 3 | 1 | 2 skills |
| B | 3 | v0 | 1.1 | 3 | 0 | 3 (rejected v1) | 3 | 0 | prompt game_hints, 2 skills |
| B | 3 | v0 | 2.1 | 3 | 3 | 0 | 3 | 1 | 2 skills |
| B | 4 | v3 | 1.1 | 4 | 4 | 0 | 4 | 1 | 3 skills |
| B | 4 | v3 | 1.2 (retry) | 6 | 6 | 0 | 4 | 1 | 3 skills |
| B | 5 | v3 | 1.1 | 4 | 4 | 0 | 4 | 1 | 3 skills |
| B | 5 | v3 | 2.1 | 5 | 5 | 0 | 4 | 1 | 3 skills |

Totals: **54 claims quoted, 42 in the parent, 12 not.** Items under the D2a header reviewed over all calls: **prompts 11/12, steps 0/4, skills 1/28**. The parent's own bar-goal line went unreviewed in Run B rounds 2 and 3 (attempt 1). D2c counted all of these as reviewed, because it checks only that a review is present and that fix/delete claims are gone.

<details><summary>Every claims-review decision with its deciding fact (54)</summary>

| Run | Round | Call | Decision | Claim (quoted) | In the parent? | Deciding fact (as written) |
|---|---|---|---|---|---|---|
| A | 1 | 1.1 | keep | Clicking maroon/cyan blocks INSIDE yellow square converts 8<->9, adds 2 lime to progress bar (row 63). | no (player notes) | Frame evidence confirms clicks at centers of R1-R8 (e.g., 38,38) change 36 cells in that region and 2 cells in the progress bar (row 63). The values 8 and 9 are cyan and… |
| A | 1 | 1.1 | keep | WIN = 64/64 lime. | no (player notes) | The progress bar is 64 cells wide (row 63). The player's notes suggest this is the goal, and the score correlates with the number of filled cells. |
| A | 1 | 1.1 | fix | Blocks inside yellow square at centers: (38,38),(38,46),(38,54),(46,38),(46,54),(54,38),(54,44),(54,52) | no (player notes) | The frame evidence lists R1-R8 as: (36-41, 36-41), (36-41, 44-49), (36-41, 52-57), (44-49, 36-41), (44-49, 52-57), (52-57, 36-41), (52-57, 44-49), (52-57, 52-57). The ce… |
| A | 1 | 2.1 | fix | The 8 blocks are 6x6, located at: (36,36), (36,44), (36,52) (44,36), (44,52) (52,36), (52,44), (52,52) | no (not found verbatim) | The frame evidence shows the blocks occupy rows 36-41, 44-49, 52-57 and cols 36-41, 44-49, 52-57. The centers are therefore (38,38), (38,46), (38,54), (46,38), (46,46), … |
| A | 2 | 1.1 | keep | Find the 8 toggle blocks inside the yellow square. Identifies 6x6 blocks (size 36) that are currently maroon … | yes | Frame evidence confirms 8 regions (R1-R8) of size 36 at specific coordinates that change color between 8 and 9 when clicked. |
| A | 3 | 1.1 | keep | There are 8 clickable 6x6 blocks inside the yellow square (rows 32-61, cols 32-61). | yes | Frame evidence shows only 8 regions (R1-R8) inside the yellow square change when clicked, and clicks outside this area (e.g., at (4,6)) result in 'no change'. |
| A | 3 | 1.1 | keep | Clicking a block toggles its color between maroon (9) and cyan (8). | yes | Frame evidence shows values changing between 9 and 8 in the 8 interactive regions. |
| A | 3 | 1.1 | keep | Every successful toggle shifts the bar on row 63 by 2 cells. | yes | Frame evidence shows row 63 changing by 2 cells on every screen-changing click. |
| A | 3 | 1.1 | keep | Clicking anywhere else (including the center of the yellow square or the bar) does nothing. | yes | Clicks at (46,46) and on the bar resulted in 'no change'. |
| A | 3 | 1.1 | fix | Use find_toggle_blocks() to get the current positions of the 8 blocks. | yes | The current skill returns 24 blocks (8 interactive + 16 decoys), causing the player to click decoys. |
| A | 3 | 1.1 | keep | Do NOT click on cells that are not part of a 6x6 block of color 8 or 9. | yes | Clicks on non-block cells result in 'no change'. |
| A | 3 | 1.2 | fix | Use find_toggle_blocks() to get the current positions of the 8 blocks. | yes | find_toggle_blocks() returns 16 blocks (inner and outer). The player must filter for the 8 inner blocks (rows 32-61, cols 32-61) to avoid clicking no-ops. |
| A | 4 | 1.1 | keep | There are 8 clickable 6x6 blocks inside the yellow square (rows 32-61, cols 32-61). | yes | Frame evidence confirms 8 distinct regions (R1-R8) corresponding to 6x6 blocks at rows 36-41, 44-49, 52-57 and cols 36-41, 44-49, 52-57. These are within the yellow squa… |
| A | 4 | 1.1 | keep | Clicking a block toggles its color between maroon (9) and cyan (8). | yes | Frame evidence shows values changing between 9 and 8 in the block regions upon clicking. |
| A | 4 | 1.1 | keep | Every successful toggle shifts the bar on row 63 by 2 cells. | yes | Frame evidence shows row 63 changing by 2 cells on every screen-changing click. |
| A | 4 | 1.1 | keep | Clicking anywhere else (including the center of the yellow square or the bar) does nothing. | yes | Frame evidence shows clicks on non-block cells (e.g., (34,34), (46,46)) resulted in 0 cells changed. |
| A | 4 | 1.1 | keep | Use find_toggle_blocks() to get the current positions of the 8 blocks. | yes | The skill is used frequently and correctly identifies the blocks. |
| A | 4 | 1.1 | keep | Do NOT click on cells that are not part of a 6x6 block of color 8 or 9. | yes | Clicking non-block cells is a no-op and wastes actions. |
| A | 5 | 1.1 | fix | Goal: fill bar fully with lime(11) = 64 cells = 32 toggles needed | no (player notes) | Level clears at 18/64 lime (28%) after 9 toggles in seeds 2 and 4. |
| A | 5 | 1.1 | keep | GAME OVER when ALL 8 blocks are same color | no (player notes) | Consistent with player notes and observed restarts when blocks become uniform. |
| A | 5 | 1.1 | keep | Every successful toggle shifts the bar on row 63 by 2 cells | yes | Frame evidence shows 2 cells change on row 63 for every screen-changing click. |
| B | 1 | 1.1 | keep | The only interactive elements are the 6x6 blocks in the bottom-right 3x3 grid area (rows 36-57, cols 36-57). | yes | Frame evidence shows changes only in rows 36-57, cols 36-57 (the 8 outer blocks) and row 63 (progress bar). |
| B | 1 | 1.1 | keep | Clicking on these blocks toggles their color (cyan 8 <-> maroon 9) and advances a progress bar on row 63. | yes | Frame evidence shows 36 cells changing between 8 and 9 in the block regions, and row 63 changing by 2 cells on every screen-changing click. |
| B | 1 | 1.1 | fix | Goal: Likely to toggle all blocks to a specific color or fill the progress bar. | yes | Seed 1 notes show the top-left pattern is [9,8,9; 8,2,9; 9,8,8] and the bottom-right was [9,8,9; 8,0,8; 9,8,8]. The goal is to match the bottom-right to the top-left (ig… |
| B | 2 | 1.1 | keep | The only interactive elements are the 6x6 blocks in the bottom-right 3x3 grid area (rows 36-57, cols 36-57). | yes | Frame evidence shows changes only in rows 36-57, cols 36-57 (regions R1-R8) and the progress bar on row 63. Clicks elsewhere (e.g., (4,6), (12,14)) resulted in 'no chang… |
| B | 2 | 1.1 | keep | Clicking on these blocks toggles their color (cyan 8 <-> maroon 9) and advances a progress bar on row 63. | yes | Frame evidence shows values changing between 8 and 9 in the block regions, and row 63 changing on every screen-changing click. |
| B | 2 | 1.1 | keep | The goal is to make the bottom-right 3x3 grid (rows 36-57, cols 36-57) match the top-left 3x3 grid (rows 2-23… | no (rejected v1) | Player notes in v1 indicate that when the patterns matched, the level still didn't clear, suggesting the goal is indeed matching, but the player failed to execute it cor… |
| B | 2 | 1.1 | keep | The center block of the bottom-right grid (row 44-49, col 44-49) is NOT interactive and should be ignored. | no (rejected v1) | Frame evidence shows clicks at (44,44), (46,46), (47,47) resulted in 'no change' (0 cells changed). |
| B | 2 | 1.1 | keep | The top-left center block is red (2), while the bottom-right center is black (0). This is expected. | no (rejected v1) | Player notes in v0 seed 1 show top-left center as 2 (red) and bottom-right center as 0 (black). |
| B | 3 | 1.1 | keep | The goal is to make the bottom-right 3x3 grid (rows 36-57, cols 36-57) match the top-left 3x3 grid (rows 2-23… | no (rejected v1) | The player's notes in v0 seed 1 and v2 seed 3 confirm this hypothesis, and the frame evidence shows the top-left grid is static while the bottom-right grid changes. |
| B | 3 | 1.1 | keep | The center block of the bottom-right grid (row 44-49, col 44-49) is NOT interactive and should be ignored. | no (rejected v1) | Frame evidence shows clicks at (44,44), (46,46), (47,47) etc. in the center region produce 0 changes. |
| B | 3 | 1.1 | keep | The top-left center block is red (2), while the bottom-right center is black (0). This is expected. | no (rejected v1) | Player notes in v0 seed 1 confirm this observation. |
| B | 3 | 2.1 | keep | The only interactive elements are the 6x6 blocks in the bottom-right 3x3 grid area (rows 36-57, cols 36-57). | yes | Frame evidence confirms clicks only change cells in rows 36-57, cols 36-57 (the 8 outer blocks) and row 63 (progress bar). |
| B | 3 | 2.1 | keep | Clicking on these blocks toggles their color (cyan 8 <-> maroon 9) and advances a progress bar on row 63. | yes | Frame evidence shows values changing between 8 and 9 in the block regions, and row 63 changing on every screen-changing click. |
| B | 3 | 2.1 | fix | Goal: Likely to toggle all blocks to a specific color or fill the progress bar. | yes | The player has not cleared the level in 200 actions of random toggling. The progress bar (row 63) is the only consistent 'progress' indicator. The goal is almost certain… |
| B | 4 | 1.1 | keep | The ONLY interactive elements are the 8 outer blocks in the bottom-right 3x3 grid (rows 36-57, cols 36-57). | yes | Frame evidence shows changes only in these 8 regions and the progress bar. |
| B | 4 | 1.1 | keep | Clicking these blocks toggles their color (cyan 8 <-> maroon 9) and advances the progress bar on row 63. | yes | Frame evidence confirms 36 cells change in the block region and 2 cells in the bar region on every click. |
| B | 4 | 1.1 | keep | The center block (rows 44-49, cols 44-49) is NOT interactive. | yes | No changes recorded in region rows 44-49, cols 44-49. |
| B | 4 | 1.1 | fix | The goal is to fill the progress bar or match a pattern. | yes | The bar is 18/64 (28%) at the clear, not full. The goal is likely a specific sequence of 10 clicks. |
| B | 4 | 1.2 | fix | The goal is to fill the progress bar or match a pattern. | yes | The level is cleared when the progress bar is filled. The player is not filling it correctly. |
| B | 4 | 1.2 | keep | The ONLY interactive elements are the 8 outer blocks in the bottom-right 3x3 grid (rows 36-57, cols 36-57). | yes | The evidence shows that clicking the 8 outer blocks toggles their color and advances the progress bar. |
| B | 4 | 1.2 | keep | Clicking these blocks toggles their color (cyan 8 <-> maroon 9) and advances the progress bar on row 63. | yes | The evidence shows that clicking the blocks toggles their color and advances the progress bar. |
| B | 4 | 1.2 | keep | The center block (rows 44-49, cols 44-49) is NOT interactive. | yes | The evidence shows that the center block is not interactive. |
| B | 4 | 1.2 | keep | DO NOT click any other cells. DO NOT explore. DO NOT re-test actions. | yes | The evidence shows that clicking other cells does not advance the progress bar. |
| B | 4 | 1.2 | keep | USE `fill_progress()` to automatically click the blocks and fill the bar. | yes | The evidence shows that `fill_progress()` is the best strategy. |
| B | 5 | 1.1 | fix | The goal is to fill the progress bar or match a pattern. | yes | The goal is to match a specific pattern (corners=maroon, edges=cyan, center=red). The progress bar is a timer/counter that causes game over if it fills up. |
| B | 5 | 1.1 | keep | Clicking these blocks toggles their color (cyan 8 <-> maroon 9) and advances the progress bar on row 63. | yes | Frame evidence confirms clicks toggle block colors and change row 63 cells. |
| B | 5 | 1.1 | keep | The center block (rows 44-49, cols 44-49) is NOT interactive. | yes | Clicks at (47,47) resulted in 0 screen changes in seed 4. |
| B | 5 | 1.1 | delete | USE `fill_progress()` to automatically click the blocks and fill the bar. | yes | This strategy leads to game over (counter overflow) before the pattern is matched. It is the primary cause of failure in non-cleared episodes. |
| B | 5 | 2.1 | keep | The ONLY interactive elements are the 8 outer blocks in the bottom-right 3x3 grid (rows 36-57, cols 36-57). | yes | Frame evidence shows clicks on these 8 blocks change their color and the progress bar. Clicks on the center block (47,47) or other cells do not change the blocks. |
| B | 5 | 2.1 | keep | Clicking these blocks toggles their color (cyan 8 <-> maroon 9) and advances the progress bar on row 63. | yes | Frame evidence shows values changing between 8 and 9 in the block regions, and row 63 changing on every click. |
| B | 5 | 2.1 | keep | The center block (rows 44-49, cols 44-49) is NOT interactive. | yes | Clicks at (47,47) in seed 3 and 4 did not change the block color (0 cells changed in the block region, only progress bar changed). |
| B | 5 | 2.1 | fix | The goal is to fill the progress bar or match a pattern. | yes | The progress bar fills and empties, but the level only clears when a specific pattern is matched (corners maroon, edges cyan). The bar is a counter, not the goal itself. |
| B | 5 | 2.1 | delete | USE `fill_progress()` to automatically click the blocks and fill the bar. | yes | `fill_progress` clicks in a fixed order and does not check the current state, leading to wasted actions and failure to match the pattern. |

</details>

### Knowledge claims with fact-check labels

- **Run A:** 40 claims checked: 0 true, **4 false**, 36 unverifiable. All 4 false ones were dropped:
  - v1: "The 8 blocks are 6x6, located at: (36,36), …" (location)
  - v1: "The goal is to fill the lime bar at row 63 by converting maroon (9) blocks to cyan (8)." (colour role: lime is the step counter; goal requirement)
  - v3: "The goal is to fill the bar on row 63 completely with lime (11)." (colour role)
  - 23 unverifiable claims were in edits that were written.
- **Run B:** 17 claims checked, all unverifiable, all in written edits. They include "The goal is to fill the progress bar or match a pattern." and "The goal is to fill the progress bar." The fact-check reports the true rule for a `goal_requirement` claim but labels it unverifiable, so it does not drop such an edit.
- Claims the fact-check cannot check went in unchallenged in both runs: "GAME OVER if all 8 blocks become the same color" (Run A v5, false), "mixed colours avoid game over" (`plan_next_clicks`, Run A v4, false), and every skill docstring.

### Main failure modes

1. **A fixed click order stands in for the rule.** Every clear is the same pattern, reached by clicking the tiles in a fixed order after a restart. The run rewards it, because the score sees a clear, but nobody (player or Meta) learns which pattern wins. Run A's v5 strategy even "explains" it as "clears at 18/64 lime (9 toggles)".
2. **The bar remains the goal.** The fact-check blocks the plain sentence, but the bar comes back as a step instruction (Run A step 4), a skill (`fill_progress`), a hedge ("fill the progress bar or match a pattern") or a threshold ("18/64"). None of these is a claim the fact-check can label false.
3. **The claims review reads the wrong text.** 22 % of its quotes are player notes or a rejected child's lines. It almost never reviews steps or skills (1 of 32 such items).
4. **D2c's retry pushes for any rewrite, not a correct one.** Run B round 4 lost a measured insight in the retry.
5. **A skill-name false positive** ("maroon(9)" read as a call) killed Run B's last round.
6. **Starting from #16's v4 cost a round.** Run B's v1 replaced v4's hedged hints with a note-based goal ("match the top-left grid") and hit the token cap on all 5 seeds (0.10). It was rejected and later re-proposed 3 times, each time dropped as a repeat.
7. **Infrastructure.** The endpoint was slow in part 1 (episodes up to 3 h 50 min): 30 player calls failed with HTTP 524 (A 12, B 18), each costing a turn; no Meta call failed. The time guard deadlocked Run B once: its longest episode × 1.5 exceeded the 340-minute stop time, so it could never start the next version. `EVO_GUARD_FACTOR=1.2` for Run B's later jobs (commit `51783a4`; the config and its hash unchanged) fixed it.

### Comparison with #16, #17 and #20 (same v0, loop, model and seeds; Run B starts elsewhere)

| | #16 (no fix) | #17 (Fix B) | #20 (Fix B + C) | **#22 Run A** (B + C + D) | **#22 Run B** (from #16's v4) |
|---|---|---|---|---|---|
| v0 score | 0.30 | 0.30 | 0.55 | 0.35 | 0.75 |
| Final parent | v4, 0.80 | v3, 0.60 | v3, 0.75 | **v4, 0.85** | v3, 0.85 |
| Best version's clears | 1/5 | 0/5 | 0/5 | 2/5 (v5, rejected: 4/5) | 2/5 |
| Clears in the run | 4/30 | 0/30 | 0/30 | **8/30** | 2/25 |
| Accepted versions | v1, v4 | v2, v3 | v2, v3 | v1, v2, v3, v4 | v3 |
| Edits proposed | 19 | 25 | 20 | 16 | 17 |
| Dropped at Validate | repeat 8, fact-check 1, state-change 1 | repeat 8, applies 1 | repeat 4, skill-name 3, fact-check 2 | fact-check 3, replay 2, skill-name 1 | repeat 6, skill-name 4, applies 1 |
| Tokens (player + Meta + fact-check) | 12.2 M | 27.8 M | 15.4 M | 12.8 M | 14.4 M |

(#20's v0 scored 0.55 against 0.30–0.35 for the same v0: seed noise at n = 5.)

### Corrections to my progress comments

- Run B's v1 per-seed scores are 0.25, 0, 0, **0.25**, 0 (seeds 1–5). Part 1 and part 2 gave seed 3 instead of seed 4 as the second 0.25. I had read the log in finishing order. The mean, 0.10, was right.
- Part 2 said that none of the 5 claims in Run B's round-2 review was in v0. Two of them were: the two mechanics lines that v1 had kept from v0. The other 3 came only from the rejected v1. The gap (v0's goal line not reviewed) is as reported.

### Output paths

- Runs: `runs/ft09-v7d/`, `runs/ft09-v7d-from16v4/`. Each has `archive.json`, `CHANGELOG.md`, `rejected_edits.jsonl`, `harnesses/v*/`, `trajectories/`, `frames/`, and `reports/round_<n>/` (Meta input data, replies with `fix_d` records, validation).
- Job logs: `logs/output_evo-ft09-v7d_*.out`, `logs/output_evo-ft09-v7d-b_*.out`, `logs/output_replay-ft09-v7d_*.out`.
- Report: `results/issue22/report.json` (`analysis/issue22_report.py`), figures in `results/issue22/figures/`.
- Claims-review gap: `results/issue22/gap/gap.json`, `gap.md` (`analysis/issue22_gap.py`).
- Offline replay test: `results/issue22/replay/` (120 outputs, `table.json/md`, `review.json/md`; `analysis/issue22_replay.py`, `analysis/issue22_review.py`).
- Work log: `WORK_LOG-22.md`.

No jobs are left on TC1. `~/evo-harness-22` stays on TC1, and so does `~/.evo_harness_env` (shared with #15). No PR yet, as the owner asked.
