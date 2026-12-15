# ls20 — game notes (issue #18, from #14's ground truth)

**For the scorer, the fact-check and the tests only.** Nothing in this file may
appear in v0, in hand-written harness text, in the Analyze report, in
"Rejected since current parent", in the player's action record, or in
anything sent to the player or the Meta LLM. The leak test
(`scorer/tests.py` `LEAK_PATTERNS["ls20"]`, run on ls20 by
`scorer/tests18.py`) scans for the facts below.

Until #17 these facts lived only in code: the scorer `evolve/goal_score.py`
(#12, rotation part fixed in #14) and the fact-check's ground truth
(`evolve/factcheck.py`, `ground_truth`, probed from the game at run time).
#18 runs ls20 under #16's rules (the user, 2026-12-08), so they are written
down here like ft09's and vc33's. Both modules are unchanged.

Source: `environment_files/ls20/9607627b/ls20.py` (game id `ls20-9607627b`),
human baseline 22 actions for Level 1 (arc-agi `EnvironmentInfo`). Values
below were printed from `ground_truth("ls20-9607627b")` and
`level1_maze(...)` on 2026-12-08.

## What the SDK exposes

| | |
|---|---|
| Actions | ACTION1-4 move the player sprite by one maze square (5 cells): 1 up, 2 down, 3 left, 4 right. RESET (0). No click. |
| Frame | 64x64, one display cell per grid cell. |
| Game state (internal names) | player sprite `gudziatsk`; goal sprites `plrpelhym`; player rotation `cklxociuu`, shape `fwckfzsyc`, colour `hiaauhahz`; required per goal `ehwheiwsk` (rotation), `ldxlnycps` (shape), `yjdexjsoa` (colour); goal reached `lvrnuajbl`; lives `aqygnziho`; walls tag `ihdgageizm`; move counter `_step_counter_ui`. Win check `bejndxqqzf` + `pbznecvnfr`. |

## Level 1

- Player sprite at rows 45-49, cols 34-38 (maroon, teal). Goal at rows
  10-14, cols 34-38 (in a frame, rows 9-15, cols 33-39).
- **Rotation switch** at rows 30-34, cols 19-23 (blue, black). Each touch
  advances the player's held rotation index by 1, mod 4.
- Walls yellow, floor green; the maze has 37 walkable squares (5x5 each).
- Step counter: lime, rows 61-62, cols 13-54; **42 moves per life**,
  **3 lives** (cyan, rows 61-62, cols 56-63).
- **Win rule**: the player stands on the goal **with matching rotation, shape
  and colour** (its indices equal the goal's required ones). On Level 1
  shape and colour already match at the start; the rotation does not: held 3,
  required 0, so **one touch of the switch** is needed.
- Maze distances: start → goal **7 moves**; start → switch 6, switch → goal 7,
  so a clear takes at least 13 moves (from the maze; not checked by playing).
- Nothing on Level 1 is a collectible, hazard, trail or enemy.

## Goal-progress score (evolve/goal_score.py, weights in config_evolve_18.yaml)

| part | weight | definition |
|---|---|---|
| position | 0.4 | max(0, 1 − maze moves to the goal / moves from the start (7)) |
| rotation | 0.4 | max(0, 1 − touches still needed / touches needed at the start (1)) |
| shape | 0.1 | 1 if the shape index matches (true at the start) |
| colour | 0.1 | 1 if the colour index matches (true at the start) |

A state scores the weighted sum; an episode scores its best state; a clear =
1.0. The start state scores 0.2. #12–#14 showed these parts to the Meta LLM
(the score paragraph and a "which part failed" line per episode); #18 does
not (`score.by_game.ls20.disclose_parts: false`): the Meta LLM gets the same
neutral score paragraph as for ft09 and vc33.

## Not in v0 any more

#14's v0 had a `knowledge` prompt: four action rules mined from #8's play
("LEARNED SKILL LIBRARY", e.g. "ACTION1 moves the moving object up by 5
cells", ids `ls20_action1_moves` ... `ls20_action4_moves`). #18's v0 for ls20
leaves it out (`v0_drop_prompts: [knowledge]`), as #15–#17 did for ft09 and
vc33. The frame evidence still reports where the player's block moved after
each action: that is measured from the frames, not told.
