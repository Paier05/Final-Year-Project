# Work Log — Issue #23: Evolve-harness v8: ls20, ft09 and vc33 for 20 rounds, 500 moves and no other limits: does a longer run clear Level 1 with fewer tokens?

**Issue:** https://github.com/Paier05/Final-Year-Project/issues/23
**Branch:** `experiment/23-evo-harness-v8-20-rounds-500-moves`
**Started:** 2026-12-21

## Understanding the issue

#18 ran ls20, ft09 and vc33 for 10 rounds with a 200-action budget, every
episode ending at the Level-1 clear. Most episodes that did not clear were
stopped by a limit, and nothing was ever allowed past Level 1. #23 runs the
same three runs (#18's config, Fix B/C/D off) with:

- 20 rounds, no early stopping; snapshots best@r5/10/15/20; final check on
  seeds 6–10 for v0 and the four snapshots;
- an episode ends only at WIN (all levels), 500 actions (counted across
  levels) or the per-episode time limit (13,200 s, a safety net only);
  no turn cap, no per-episode token cap, no reset cap, no global token cap;
- v0's task sentence: "complete as many levels as you can, each in as few
  actions as possible" (nothing else in v0 changes);
- the action record reports a level change as "Level N cleared, Level N+1
  started"; Analyze and the frame evidence split each episode at its level
  changes and report per level; the fact-check's ground truth is Level 1
  only, so claims about later levels are unverifiable (flagged, kept);
- gate progress = Level-1 score (#18's scorer) + levels cleared after
  Level 1; gate cost scaled by 3,000,000 tokens / 500 calls / 500 actions;
- the per-level efficiency score min(1, human/agent)² (human baselines from
  the SDK's EnvironmentInfo) is reported, not gated;
- after round 20, a control: #18's final parents (ls20 v0, ft09 v8, vc33 v10)
  on seeds 6–10 at 500 moves, past Level 1, no evolution;
- new measures (per level, per block of five rounds, Level-1-only measures
  comparable with #18, clears after action 200), a final report answering
  questions 1–4, and the PR.

On TC1: one job runs all three games (as `cluster/job_v6.sh`), a smoke job
first (one short episode per game at the new budget, a forced Level-1 clear
that must continue to Level 2, the game-over reset check, leak tests, the
removed limits). A job id and a progress comment after each part.

## Plan

1. Merge #18's branch into this one (its code is not on #22's branch);
   resolve the 5 conflicts as unions; full self-test.
2. Config `config_evolve_23.yaml` (= #18's + the issue's Changes table).
   Removed limits as `null`, which the code reads as "no limit".
3. Action loop: `target_level: null` = play until WIN; end reasons
   `game_won`, `budget_actions`, `budget_wall_clock`; per-level fields in the
   outcome (levels completed, highest level reached, the action of each
   clear, actions / tokens / game overs per level); the human baselines and
   the reset rule in each episode's header.
4. Action record: the level-change line; a new level restarts the
   every-step detection and the per-level click summary.
5. v0's task sentence (config switch, so older configs keep #18's v0).
6. Score: gate progress and cost scale; the Meta prompt's SCORE paragraph
   says what the gate now measures.
7. Analyze / frame evidence per level; fact-check: later-level claims
   unverifiable.
8. Measures: per level, per block of 5 rounds, Level-1-only, clears after
   action 200, per-level efficiency, end reasons, wall time.
9. Final check with 5 labels; the control as its own stage, #18's three
   harnesses copied into `baselines/`.
10. Tests (`scorer/tests23.py`, in the self-test) and a smoke stage for #23.
11. Cluster scripts (`cluster/job_v8.sh`, `cluster/job_smoke_v8.sh`), upload to
    `~/evo-harness-23`, smoke job, then part 1; parts until 20 rounds; final
    check + control; report; PR.

## Progress log

### 2026-12-21 — branch created

- What I did: read the issue, `github_issue_workflow.md`, and #18's and #22's
  branches. Created this branch from #22's head (bf5e231), as the issue asks
  ("stacked on #22's branch").
- Why: nothing is merged yet; #22's branch is the newest code.
- Result / what I found: #18's code (`config_evolve_18.yaml`,
  `cluster/job_v6.sh`, `evolve/measures.py`, `evolve/final_check.py`, the
  `best@rS` snapshots, `scripts/plot_final_check.py`) is only on #18's branch
  (stacked on #17, a sibling of #20/#22). The issue builds on all of it, so
  #18's branch has to be merged in. A trial merge gives 5 conflicts
  (`evolve/analyze.py`, `evolve/loop.py`, `evolve/selftest.py`,
  `evolve/smoke.py`, `evolve_run.py`), each one where #18 and #20/#22 added
  separate things at the same spot. Aborted to commit this log first.
- Next step: fill in Understanding and Plan, then merge #18's branch.

## Open questions / risks

- The working tree has untracked files from earlier sessions (`.vscode/`,
  `experiments/`, `results/round*_*.log`, `results/run_info.json`, `runs/`).
  They are not part of this issue and are left alone (not added, not
  deleted), as on #18–#22.

## Summary (fill in at the end)

### 2026-12-21 15:40 — #18's branch merged; reset behaviour checked locally

- What I did: merged `experiment/18-evo-harness-v6-10-rounds-tc1` (commit
  25c1ad0). The 5 conflicts were resolved as unions: `analyze()` takes both
  #20/#22's flags and #18's `disclose`; `loop.py` imports both, keeps #22's
  warning and #18's `record_measures`; `selftest.py` runs tests17, 20, 22
  and 18; `smoke.py` runs #20/#22's checks and #18's; `evolve_run.py` uses
  #18's `job_limits()` plus #22's `EVO_GUARD_FACTOR`. Full self-test passed
  (`python -m evolve.selftest`, exit 0).
- Also checked, on the local copies of the games, what a reset does after
  Level 1 (`arcengine/base_game.py` and a probe script: vc33 and ft09, Level
  1 cleared with the tests' winning clicks, then Level 2):
  - **after a game over on Level 2, the harness's reset (`env.reset()`)
    restarts Level 2**; levels completed stays 1 (vc33: game over after 50
    dead clicks; ft09's dead clicks never end the game);
  - a player RESET in the middle of Level 2 also restarts Level 2;
  - but **a RESET with no action since the level started restarts the whole
    game at Level 1, levels completed 0** (`handle_reset`: `_action_count ==
    0` → `full_reset`; `set_level` zeroes the count). So a player RESET right
    after the harness's game-over reset, two RESETs in a row, or a RESET as
    the first action of a new level, throws away every level cleared.
  The smoke job checks the first point again on TC1, as the issue asks.
- Why: the issue asks for the answer in the work log and in each episode's
  record; the second point can cost an episode all its levels.
- Next step: the code changes, starting with the action loop.
