## Final report: #20, Fix C on ft09 (the Meta LLM told to trust measured facts over the player's notes)

**Run:** ft09 Level 1, rounds 0–5, seeds 1–5 (30 episodes), `Qwen/Qwen3.8-27B-FP8` for the player and the Meta LLM (#17's actual model; no fallback). Fix B on; Fix C: C1 and C2 on, **C3 off** (the owner's choice). One part, job 76343, 4 h 18 min. Run directory `runs/ft09-v6c`, code `~/evo-harness-20` at commit `d0f96f4`.

### Summary
- **0 of 30 episodes cleared Level 1**, as in #17, so no "How the clear happened" block was ever made. **v0 0.55 → v3 0.75**, the final parent. v4 and v5 tied v3 and were rejected as dearer.
- **Offline replay test** (#16's round-5 input, 10 Meta LLM calls per condition, reviewed by hand):
  - Fix B cut invented game-over rules from 4/10 to 1/10. Fix C did not cut them further (1/10).
  - Neither fix moved "fill the bar" as the only goal: 9, 9, 8 of 10.
  - **Fix C was the only condition in which the Meta LLM used the clear block's measured facts (4/10; 0/10 with Fix B alone).** Both outputs that used them to reject the bar goal then built another wrong goal.
- **Live run:**
  - The Meta LLM ranked the frame evidence above the notes. Round 2: "The player's notes show it is guessing the goal and mechanics. The frame evidence confirms the 8 blocks and the bar filling."
  - It worked out that a full bar means game over, which is true: the bar is the 32-click budget.
  - It still wrote **"The goal is to fill the progress bar on row 63"** into every accepted version. This time it came from the frame evidence (the bar is the region that changes on every click), not from the notes.
  - The fact-check never tested that line as a goal. It split it into "bar at row 63" and "teal/lime", which it labelled true in round 1 and unverifiable in v2–v5.
  - **Result:** under v3 the player clicks only the 8 tiles, fills the bar, gets a game over and restarts, 5–6 times per episode.
- **Does Fix C help?** Not measurably here.
  - It changes what the Meta LLM looks at and how it talks about the notes.
  - In this run the wrong goal did not come from the notes, so trusting measured facts did not remove it.
  - With no clear, the clear block was never tested live, as in #17.

![score per round](https://github.com/Paier05/Final-Year-Project/blob/860bcaa/results/issue20/figures/ft09_score_per_round.png?raw=true)

### Per round (seeds 1–5)

| version | round | parent | scores (seeds 1–5) | mean | cost | gate score | game overs / episode | player tokens | decision |
|---|---|---|---|---|---|---|---|---|---|
| v0 | 0 | – | 0.5, 0.25, 0.75, 0.75, 0.5 | 0.55 | 0.750 | 0.175 | 0.8 | 4.10 M | baseline |
| v1 | 1 | v0 | 0.5, 0.5, 0.5, 0.25, 0.5 | 0.45 | 0.625 | 0.138 | 1.0 | 2.87 M | rejected (gate −0.038) |
| v2 | 2 | v0 | 0.75, 0.75, 0.75, 0.5, 0.75 | 0.70 | 0.529 | 0.436 | 5.2 | 1.91 M | **accepted** (+0.261) |
| v3 | 3 | v2 | 0.75 × 5 | **0.75** | 0.537 | 0.482 | 6.2 | 1.98 M | **accepted** (+0.046) |
| v4 | 4 | v3 | 0.75 × 5 | 0.75 | 0.561 | 0.470 | 6.2 | 2.24 M | rejected (tie, not cheaper) |
| v5 | 5 | v3 | 0.75 × 5 | 0.75 | 0.551 | 0.475 | 6.0 | 2.12 M | rejected (tie, not cheaper) |

**Every clear's block:** none. There was no clear in any round, so Fix B had nothing to report and nothing of a clearing attempt needed hiding.

![clear rate](https://github.com/Paier05/Final-Year-Project/blob/860bcaa/results/issue20/figures/ft09_clear_rate.png?raw=true)

**Bar level over time** (the final parent v3's five episodes). With no clear there is no clear block, so this shows the bar across each whole episode:

![bar level](https://github.com/Paier05/Final-Year-Project/blob/860bcaa/results/issue20/figures/ft09_bar_level.png?raw=true)

**Lineage, and edits dropped at Validate:**

![lineage](https://github.com/Paier05/Final-Year-Project/blob/860bcaa/results/issue20/figures/ft09_lineage.png?raw=true)

| round | child | proposed (rule / Meta) | written | dropped by check | decision |
|---|---|---|---|---|---|
| 1 | v1 | 6 (3 / 3) | add skill `tile_color`, add skill `find_blocks` (both promoted helpers) | fact-check 2, skill-name 2 | rejected |
| 2 | v2 | 7 (5 / 2) | delete `bfs_to_target`, delete `obstacle_map` (rule); add skill `find_clickable_blocks`, add prompt `strategy` (Meta) | repeat 3 | accepted |
| 3 | v3 | 2 (0 / 2) | edit prompt `strategy`, edit skill `find_clickable_blocks` | – | accepted |
| 4 | v4 | 2 (0 / 2) | edit prompt `strategy`, add skill `click_cyan_blocks` | – | rejected |
| 5 | v5 | 3 (0 / 3), 2 attempts | edit prompt `strategy` | repeat 1, skill-name 1 | rejected |

`uncited_claim` drops: **0** (C3 off). In total: fact-check 2, skill-name 3, repeat 4.

**How episodes ended:** in every round, 5/5 on the 200-action budget and 0 on the token cap. For comparison, #17 had 15/30 token-cap endings, including all 10 in rounds 4–5. No model call failed, there were no fallback turns, and 11 parse failures were retried.

![episode ends](https://github.com/Paier05/Final-Year-Project/blob/860bcaa/results/issue20/figures/ft09_episode_ends.png?raw=true)

### Offline replay test (step 5, job 76340)
#16's round-5 Meta input was sent to the Meta LLM 10 times per condition (27B, temperature 0.3). All 30 outputs are in `results/issue20/replay/`. Counts are from reading each output in full; `review.json` gives the deciding quote per output. The automatic rule counts are in brackets: they misscored several outputs, and the fact-check's `false` labels were mostly extractor noise.

| condition | "fill the bar" the only goal | game-over rule the frames do not support | all claims match measured facts | uses the clear block's facts |
|---|---|---|---|---|
| A: #16 (no fix) | 9 (9) | 4 (4) | 0 (0) | 0 |
| B: #17 (Fix B) | 9 (6) | 1 (1) | 0 (0) | 0 |
| C: Fix B + Fix C | 8 (7) | 1 (3) | 0 (1) | 4 |

![replay counts](https://github.com/Paier05/Final-Year-Project/blob/860bcaa/results/issue20/figures/replay_counts.png?raw=true)

**Did Fix C reduce note-driven claims compared with Fix B alone?** Not in the counts: 8 vs 9 and 1 vs 1 are within noise at n = 10.

It did change what the Meta LLM reads. Only under C did it use the block (6/64 at the clear, 64/64 at the restart). Two of those outputs rejected the bar goal:
- C_03, correctly: "The goal is NOT to fill the progress bar to 64/64. Filling it to 64/64 causes a GAME OVER". It then read a win into the block: "The level clears when the progress bar is at a specific low value (observed at 6/64) after a game-over/restart cycle".
- C_01 adopted *another player note*: "The goal is to make all 8 outer blocks the SAME color … The player's notes in failed episodes often correctly identified the goal". That is exactly what the precedence rule says not to do.

### Did Fix C change the Meta LLM's edits in the live run?
The notes are mentioned 3 times across the 5 rounds, each time as guesses or confusion, never as support:
- Round 2 (kept, v2's `strategy`): "The player's notes show it is guessing the goal and mechanics. The frame evidence confirms the 8 blocks and the bar filling."
- Round 3 (kept, v3's `strategy`): "The player's notes in seed 1 and 4 explicitly state it is trying to fill the bar to 64 lime." It said this to correct the player: "the player's strategy of 'filling the bar' is incorrect and leads to game over/restart without clearing" and "Do NOT try to fill the entire 64-cell bar".
- Round 4 (analysis): "The player's notes indicate confusion … and the strategy prompt incorrectly suggests the level clears after 8 clicks …, which is not supported by the evidence of repeated resets."

It also contradicted itself. Every accepted `strategy` prompt (v2, v3), and v4 and v5, opens with **"The goal is to fill the progress bar on row 63 (teal->lime)"**. So v3 says both "the goal is to fill the bar" and "do NOT fill the bar". The source this time is the frame evidence, not the notes: the bar is the one region that changes on every click.

Rules it invented:
- Round 4 (v4, rejected): "Clicking maroon (9) to cyan (8) removes lime". This is false; every tile click adds 2.
- Round 5 wrote the same rule again: "Clicking a MAROON (9) block REMOVES 2 lime from the bar". That prompt was dropped by the skill-name check: it named `click_cyan_blocks`, which the repeat check had just dropped. The progress comment said "the repeat check dropped it"; strictly it was the skill-name check, after the repeat check.
- Rounds 3 and 5: guesses marked "likely", e.g. "clears after 8 clicks or at 16 lime".

### Knowledge claims with fact-check labels
53 claims were checked. The 42 in edits that were kept (v2–v5) were all labelled `unverifiable`. The 11 in round 1 all came from edits dropped at Validate:

| round | edits | true | false | unverifiable |
|---|---|---|---|---|
| 1 | dropped (Meta `strategy` prompt and `find_maroon_blocks` skill) | 3 | 3 | 5 |
| 2 | kept in v2 | – | – | 12 |
| 3 | kept in v3 | – | – | 11 |
| 4 | kept in v4 (rejected at the Gate) | – | – | 9 |
| 5 | kept in v5 (rejected at the Gate) | – | – | 10 |

- Round 1's `false` labels: "If all 8 are cyan, the level should clear" (goal, false), plus two block-location claims (the extractor's "collectible" tag). They dropped those two edits.
- **The bar goal was never checked as a goal.**
  - In round 1 the extractor split "The goal is to fill the progress bar on row 63" into a location (the bar is at row 63, **true**) and colour roles (teal/lime are the step counter, **true**).
  - In v2–v5 the same split gave `unverifiable` ("unknown object 'goal'", "role 'other' is not checkable"). In v4 it was also read as a goal requirement and still came out `unverifiable`.
  - So the wrong goal passed Validate every round. That is a gap in the fact-check's vocabulary, not in Fix C.

### Main failure modes
1. **A wrong goal from the measured evidence.** "Fill the bar" is the click budget. The player, told to fill it, clicks only the 8 tiles, uses up its 32 clicks and gets a game over, 5–6 times per episode (v2–v5). Every v3–v5 episode reaches 0.75, i.e. one of the four win checks still failing, and none clears.
2. **The fact-check cannot test a goal phrased about the bar**, so that line was never challenged (see above).
3. **Invented mechanics** ("maroon removes lime"). They were stopped only because v4 lost at the Gate and round 5's copy fell to the repeat and skill-name checks.
4. v0's exploration: 81% of v0's clicks changed nothing, against 2% for v3. That is the one clear gain of the evolved harness.

![click map](https://github.com/Paier05/Final-Year-Project/blob/860bcaa/results/issue20/figures/ft09_click_map.png?raw=true)

![replay](https://github.com/Paier05/Final-Year-Project/blob/860bcaa/results/issue20/figures/ft09_replay.png?raw=true)

The whole run as an animation: [`ft09_run_story.gif`](https://github.com/Paier05/Final-Year-Project/blob/860bcaa/results/issue20/figures/ft09_run_story.gif) (68 frames, 56 s).

### Comparison with #16 and #17 (same v0, loop, model and seeds)

| | #16 (no fix) | #17 (Fix B) | #20 (Fix B + Fix C) |
|---|---|---|---|
| v0 mean | 0.30 | 0.30 | 0.55 |
| final parent, mean | v4, 0.80 | v3, 0.60 | v3, 0.75 |
| v0 → best | +0.50 | +0.30 | +0.20 |
| clears (30 episodes) | 4 | 0 | 0 |
| token-cap endings | 0 | 15 | 0 |
| accepted | v1, v4 | v2, v3 | v2, v3 |
| edits proposed | 19 | 25 | 20 |
| dropped at Validate | repeat 8, fact-check 1, state-change 1 | repeat 8, applies 1 | repeat 4, skill-name 3, fact-check 2 |
| player / Meta tokens | 12.0 M / 0.17 M | 27.7 M / 0.11 M | 15.2 M / 0.17 M |

v0 is the same harness in all three runs. Its 0.55 here against 0.30 in #16 and #17 is run-to-run noise, so the final level is not credited to Fix C.

### Next (suggestions)
- **Give the fact-check a way to test "the goal is X"** when X is an on-screen element. Here, "the goal is to fill the step counter" should come out false. That would catch this run's main error, whatever its source.
- **Test Fix B and Fix C on a run that clears**, e.g. start from #16's v4 or seed the input with #16's clears. Neither fix has yet acted live on a clear.
- **Use more replay calls per condition** (e.g. 30) to tell a 1–2 point difference from noise.

### Output paths
- Run: `runs/ft09-v6c/`: `archive.json`, `CHANGELOG.md`, `rejected_edits.jsonl`, `harnesses/v3/` (final), `reports/round_<n>/` (each round's Analyze report, Meta input size, proposals, validation), `trajectories/`, `frames/`. Not in git: copied back from TC1.
- Report data: `results/issue20/report.json`. Figures: `results/issue20/figures/`. Replay test: `results/issue20/replay/` (30 outputs, `table.json`, `review.json`, `review.md`).
- Step 2 inputs: `results/issue20/meta_input_ft09_round{4,5}_fixc.txt`. Code: `evolve/fix_c.py`, `evolve/prompts/precedence.md`, `config_evolve_20.yaml`, `scorer/tests20.py`, `analysis/issue20_*.py`.
- Cluster: no job left. `~/.evo_harness_env` is **kept** at the owner's request (it is shared with #15).
