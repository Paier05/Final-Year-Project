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

## Summary

- **Done:** 15 rounds each for ls20, ft09 and vc33 (400 moves, playing past
  Level 1), the final check and the control on seeds 6–10, and the final report
  (issue comment 8122365733; `results/issue23/report.md`, `tables.md`,
  `figures/`, all built by `analysis/issue23_report.py`).
- **Result:** ls20 and ft09 kept their round-1 version; only vc33 improved
  later (v14). On new seeds: ls20 0.73 → 0.68, ft09 0.40 → 0.80, vc33 0.27 →
  0.60. #18's final harnesses stay ahead on ft09 and vc33 (1.00, 5/5 each).
- **Level 2:** reached 32 times, never cleared.
- **More moves:** 3 of 18 Level 1 clears came after move 200, all on vc33.
- **Main problems found:** the player gets stuck or fills the move-counter bar
  as if it were the goal; most edits are repeats; five seeds are too few for
  small differences.
- **Changes from the issue:** 15 rounds (not 20), 400 moves (not 500),
  time-limit endings accepted, streaming from part 7, built-in tools restored
  from part 10, ft09's v1 measured again after round 10.
- **PR:** not opened; the owner asked to push to the branch only.

### 2026-12-21 15:15 — #18's branch merged; reset behaviour checked locally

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

### 2026-12-21 15:35 — code for playing past Level 1; tests

- What I did (all behind config switches, so every earlier config runs as
  before; `config_evolve_23.yaml` = #18's + the Changes table, checked by a
  test that every other key equals #18's):
  - **Removed limits = `null`** (the issue lets me choose: I chose `null`,
    read as "no limit" by `evolve/levels.py::limit`): `max_turns`,
    `max_tokens_per_episode`, `max_resets`, `limits.global_token_cap`.
    `target_level: null` = play until WIN. `wall_clock_s: 13200`.
  - `evolve/levels.py` (new): which level each action was on (levels
    completed before it + 1), the level changes and the first clear of each
    level, the split of a trajectory per level, the change texts.
  - Action loop: end reasons `game_won` (state WIN), `budget_actions`,
    `budget_wall_clock`. A level change replaces the frame-diff effect with
    "Level N cleared, Level N+1 started" (or "the game restarted at Level 1
    (levels completed 1 -> 0)") and **ends the cell** (the player's next turn
    sees the new level; before #23 the clear ended the cell too). Per level:
    actions, turns, model calls, tokens (a turn counts on the level it
    started on), game overs, player RESETs, the action of its first clear.
    Each episode's header: the human baselines (SDK `EnvironmentInfo`), the
    number of levels, and the reset rule; each harness reset after a game
    over records `auto_reset: "level"|"game"`.
  - Action record: the level-change line; a new level restarts the
    every-step detection and the click summary ("Clicks on this level (since
    step N)"), so the record never compares two levels' screens.
  - v0: `v0_task: all_levels` swaps only the task sentence (test: v0 equals
    #18's v0 with that sentence swapped back).
  - Gate: progress = Level-1 score + max(0, highest levels completed − 1);
    cost on `past_level1.cost_scale` (3 M tokens / 500 calls / 500 actions).
  - **Meta prompt (a choice the issue does not spell out):** its first line
    said the harness is for "Level 1", and its SCORE paragraph says progress
    is in [0, 1] with "a Level-1 clear scores 1.0". Left as is, the Meta LLM
    would be told the wrong score. Under #23's config the first line says
    "Level 1 and the levels after it", the cost line shows the new scales,
    and one generic paragraph (PAST LEVEL 1) after the SCORE paragraph says
    what the gate now adds per later level and that the frame evidence is per
    level. No game facts; leak-tested. #18's config gets the old text.
  - Analyze: the frame evidence is built once per level (`per_level_section`,
    each level from its own actions; the level-change action in neither,
    shown as "level cleared at step N"); the digest adds levels completed,
    highest level, the level changes and per-level counts; action effects
    count a level change as "level change".
  - Validate's replay and state restore use the config's target level, so
    they follow the parent's episodes past the clear (before, the replay
    would have stopped at the Level-1 clear).
  - Fact-check: under #23 the extractor also gives each claim's level; a
    claim about Level 2+ (that field, or its quote's own words) is labelled
    unverifiable with "the ground truth covers Level 1 only" and not checked.
    The false claims keep `later_level: null`, for the report's review.
  - Measures: `efficiency.levels` (levels completed, highest level, per level
    actions / tokens / game overs / actions to the clear / efficiency, tokens
    per level cleared, Level-1-only numbers, clears after action 200, end
    reasons); blocks follow the snapshots (1–5, 6–10, 11–15, 16–20).
  - Final check: labels from the config (5); lines carry the level fields.
    **Control:** `--stage control`, #18's final parents copied unchanged into
    `baselines/issue18_{ls20_v0,ft09_v8,vc33_v10}` (test: file for file equal
    to #18's run dirs). The ls20 control is #18's v0 with its Level-1 task
    sentence: the control holds the harness fixed, as the issue says.
  - Smoke: the short episodes use the config's limits (no turn cap; 12
    actions or 300 s end them), plus #23's checks (removed limits, forced
    Level-1 clear on ft09/vc33, game over on Level 2 on vc33, frame evidence
    per level, leak scan of that Meta input). ls20 has no scripted Level-1
    solution in the tests, so its forced clear is n/a (the issue asks for one).
  - `cluster/job_v8.sh` (MODE run / final_check / control), `job_smoke_v8.sh`.
- Result: `python -m scorer.tests23` passes (config, forced clears on vc33
  and ft09 played on into Level 2, the game over and resets, gate, Analyze
  per level, the Meta prompt, replay past the clear, fact-check, measures,
  final check and control, leaks on all three games). A 1-round stub run of
  vc33 with the new config ran end to end.
- Local preflight of the endpoint (2026-12-21 15:30): the flash model returns
  HTTP 500; `Qwen/Qwen3.8-27B-FP8` answers. By the model rule both roles
  will use the 27B (as all of #18).
- Risk seen while testing: with no turn cap, a player whose turns take no
  action never uses up its 500 actions, so only the time limit (3 h 40)
  ends the episode. The 5-failures-in-a-row abort in the model client still
  stops a run whose model is down. As the issue asks, episodes that hit the
  time limit will be reported.
- Next step: full self-test, commit, upload to `~/evo-harness-23`, smoke job.

### 2026-12-21 16:10 — full self-test passes; code committed

- What I did: the first full run of `python -m evolve.selftest` with the #23
  changes was stopped by Claude Code (the machine ran low on memory while the
  session was idle; not a test failure: 387 checks had passed, none failed).
  The owner chose to re-run it locally. I ran the same modules in the same
  order as `evolve.selftest`'s `main()`, a few per call, in the foreground:
  core + selftest14 + tests (225 checks), tests16 + tests17 (97), tests20
  (82), tests22 (74), tests18 + tests23 (125). **All 603 checks passed.**
- Committed in five steps (551ebdd .. 57377e7): play past Level 1 / null
  limits; gate progress, Meta prompt and v0 sentence; Analyze per level and
  the fact-check; measures, final check, control and baselines; config,
  job scripts, smoke checks and tests.
- Next step: upload to `~/evo-harness-23`, rewrite the secrets file, smoke
  job.

### 2026-12-21 16:45 — smoke job 76548: one check failed; fixed

- What I did: submitted the smoke job (76548, commit 995fe3a, TC1N07,
  15:58–16:16, FAILED exit 1) and read every check line.
- Result: the test suite passed on TC1. Per game, every check passed
  (game, endpoint, stop/checkpoint/resume with 5 seeds, action record,
  state-change and repeat checks, player vs Meta tokens with one real Meta
  call, leak scan of the real Meta input) **except "removed limits"**. The
  #23 checks that passed:
  - forced Level-1 clear: ft09 cleared at action 4 and vc33 at action 3,
    each going on into Level 2;
  - vc33's game over on Level 2: **the harness's reset restarted Level 2**
    (levels completed stayed 1), and RESET, RESET restarted the game at
    Level 1, as found locally;
  - the frame evidence per level, and the leak scan of that Meta input.
  Earlier runs' directories were untouched.
- The failure: the short episodes ended as they should (`budget_actions`,
  and on vc33 `budget_wall_clock` at 300 s; no turn cap in any of 115 turn
  messages), but archive.json's episodes had no `levels_completed` /
  `per_level`. **Cause:** `loop.version_entry` keeps only a fixed list of
  episode fields (`EPISODE_FIELDS`), so the level fields were in
  episodes.json but not in archive.json. Analyze and the measures read the
  archive, so the real run would have fallen back silently to #18's
  frame evidence (no per-level split) and no level measures. My tests built
  the report from the full rows and missed it; the smoke check caught it.
- Fix: `loop.level_fields` keeps the #23 fields in the archive for an
  episode scored past Level 1 (other configs' entries unchanged). New test
  `archive_checks` in tests23 sends the forced clear through `loop.run` and
  checks archive.json, Analyze from the archive entry (per-level evidence)
  and the measures. tests23, tests18 and tests16 pass locally.
- Speed seen in the smoke: about 40–60 s per player turn with 15 episodes
  calling the 27B at once (vc33 seed 1: 5 turns, 4 actions in 318 s).
- Next step: commit, upload, smoke again.

### 2026-12-21 17:05 — round-0 guard (while smoke 76551 runs)

- What I did: the issue says "if round 0 has episodes near this limit, stop
  and ask the owner before round 1", but a part runs on from round 0 into
  round 1 by itself. Under #23's config the loop now pauses (status
  `paused`, like the time guard) after round 0 when a round-0 episode ran
  at least **80 %** of the 13,200 s limit (10,560 s, my reading of "near")
  or was ended by it. `sbatch --export=ALL,EVO_ROUND0_OK=1 cluster/job_v8.sh`
  is the owner's go-ahead (an environment variable, so the config hash, the
  run's identity, does not change; as #22's `EVO_GUARD_FACTOR`). Commit
  23ab560; tests23 passes (a round 0 ended by a shortened limit pauses the
  run before round 1).
- Note: smoke 76551 runs commit 8d6b9c4. Part 1 will run 23ab560, which
  adds only this guard, its test and comments; the guard's own path runs
  between round 0 and round 1 only.

### 2026-12-21 17:15 — smoke 76551 passed; part 1 submitted

- Smoke job 76551 (commit 8d6b9c4, TC1N07, 16:27–16:45, COMPLETED 0:0):
  test suite passed; ls20, ft09, vc33 `smoke test: PASSED`. Removed limits
  pass (archive episodes now carry the level fields); forced Level-1 clears
  on ft09 (action 4) and vc33 (action 3) go on into Level 2; vc33's game
  over on Level 2: the harness's reset restarted Level 2 (`auto_reset:
  level`, levels completed 1), RESET RESET restarted the game at Level 1;
  frame evidence per level; leak scans clean; 12 earlier run dirs untouched.
  **Answer to the issue's game-over question, from the smoke job on TC1:
  the auto-reset restarts the current level, not Level 1.**
- Uploaded HEAD 8643b30 (adds the round-0 guard) and submitted **part 1 =
  job 76555** (`sbatch cluster/job_v8.sh`, all three games). Comment posted.
- Next step: when part 1 ends (or on "continue"): `sacct`, each game's log,
  `run_state.json` and lock, fetch, progress comment, resubmit. Check round
  0's longest episodes against 10,560 s (the guard pauses the run if so).

### 2026-12-21 17:35 — part 1 (job 76555) at 47 min: round 0 still playing

- Checked (owner asked for progress): job 76555 RUNNING on TC1N07 since
  16:48. All 15 round-0 episodes are still playing; none finished. Per
  episode, turns / actions so far: ls20 27–41 / 32–84, ft09 27–34 / 79–180,
  vc33 24–57 / 38–188. Two Level-1 clears already, both now on Level 2:
  **ls20 seed 2** (cleared within its first 32 actions) and **vc33 seed 3**.
- Speed: about 0.6–1.3 turns per minute (40–100 s per turn). #18's v0
  episodes ran about 2 turns per minute (ls20: 96 turns in 50 min). At this
  speed the slow episodes (ls20 seeds 2–4, vc33 seed 1: under 1 action per
  minute) would reach only about 150–250 actions by the 13,200 s limit, so
  round 0 is likely to have episodes ended by the time limit. The round-0
  guard would then pause those games before round 1 (around 20:30 TC1 time)
  and the question goes to the owner.

### 2026-12-21 19:35 — part 1 at 2 h 44 min: round 0 will end on the time limit

- Checked (owner asked): job 76555 RUNNING; all 15 round-0 episodes still
  playing, none finished, locks held. Actions so far (of 500) / levels:
  - ls20: 199/0, 132/1, 178/1, 130/0, 231/0 (seeds 1–5);
  - ft09: 134/0, 327/0, 201/0, 345/0, 252/0;
  - vc33: 189/0, 360/0, 47/1, 205/1, 369/0.
  Level-1 clears: 4 of 15 (ls20 seeds 2 and 3, vc33 seeds 3 and 4), all
  now on Level 2; none past Level 2. Game overs with the harness's reset
  restarting the level: up to 7 per vc33 episode.
- vc33 seed 3 has played 84 turns but only 47 actions: it reached Level 2
  by action ~46 and has taken about 1 action in its last 55 turns. That is
  the no-turn-cap risk noted on 2026-12-21: only the time limit ends it.
- Projection: 55 min remain before the 13,200 s limit (episodes started
  ~16:48, limit ~20:28). At the current 0.8–2.3 actions per minute none
  reaches 500 actions (the fastest, vc33 seed 5 and seed 2 and ft09 seed 4,
  get to about 460–490). So round 0 will very likely end on the time limit
  in all three games, the round-0 guard will pause each run before round 1
  (~20:30), and the decision goes to the owner.

### 2026-12-21 19:45 — owner's change: 15 rounds, 400 actions; new part 1 = job 76569

- **Owner's decision (in chat, 19:33–19:36):** "reduce to 15 version first
  and 400 action budget"; answers: accept time-limit endings (go on past
  round 0 with EVO_ROUND0_OK=1), cancel job 76555 now and restart; "keep it
  running until the time limit and I will come and continue". I told the
  owner first that 400 actions changes little against the time limit (at
  the speeds seen only ~4 of 15 episodes would reach 400 in 3 h 40).
- Deviations from the issue, recorded: **rounds 15 (issue: 20)**,
  **max_actions 400 (issue: 500)**, snapshots 5/10/15 and final-check
  labels v0, best@r5, best@r10, best@r15 (issue: + best@r20), blocks
  1–5 / 6–10 / 11–15; episodes may end on the time limit and the run goes
  on. The gate's cost scale stays 3 M / 500 / 500 (the issue's scale; it is
  not a limit). "First": the run can be extended to 20 rounds later with
  `--rounds 20` (evolve_run extends a finished run).
- Job 76555 stopped cleanly with `scancel --signal=USR1 --batch` at 19:35
  (COMPLETED 0:0 after 2 h 47 min; all three runs `paused`, locks gone).
  Its round 0 (500 actions, 15 unfinished episodes, cut) is moved aside on
  TC1 to `runs/<game>-v8-500a`; to be fetched and reported as a side result.
  In its logs: 31 failed player calls, all HTTP 524 (the endpoint's proxy
  timed out at 100 s): ls20 6, ft09 18, vc33 7; each was a turn with no
  action. The 2 × HTTP 500 per game are the preflight probe of the flash
  model.
- A test caught a real mismatch while changing the budget: the Meta
  prompt's cost line used the action *budget* as the action scale ("actions
  / 400") while the gate divides by the cost scale (500). Fixed: the cost
  line shows the cost scale's value. Earlier configs' prompts are
  byte-identical (tests22's rebuilt Meta inputs match their saved files;
  tests17 passes); tests23 passes. Commit cc6a695. No new smoke job: the
  code paths are the smoke-tested ones; only config values and that prompt
  line changed.
- **New part 1 = job 76569** (`sbatch --export=ALL,EVO_ROUND0_OK=1
  cluster/job_v8.sh`, commit cc6a695, all three games, fresh `runs/<game>-v8`).
  It runs to its 6-hour limit; the owner will say "continue".

### 2026-12-22 00:55 — part 1 (job 76569) results; part 2 = job 76580, part 3 = job 76581 queued after it

- The owner asked (00:47) for the progress and to "reset the timer" so the
  run goes on all night. Job 76569 had already ended: COMPLETED 0:0 after
  3 h 43 min (19:39–23:23), well before its 6-hour limit, so nothing was
  running and nothing needed stopping.
  - **ls20 and vc33**: round 0 done, then round 1's Analyze, Propose,
    Validate and Write (v1 written); the time guard then paused both
    before v1's episodes ("needs about 331 min (longest episode 221 min x
    1.5), 116 min left"). As expected with 3 h 40 episodes, a part fits
    one evaluation, and only if it starts at the beginning of the part.
  - **ft09 FAILED at 22:14** (2 h 34 min): "5 model calls failed in a
    row", all HTTP 524 (the endpoint's proxy timeout). Round 0 had 1 of 5
    episodes done (seed 4: 400 actions in 101 min, no clear); seeds 1, 2,
    3, 5 are replayed from the start. Before resubmitting I sent one
    request to the endpoint from here: HTTP 200 in 0.4 s. A "failed" run
    resumes like a paused one (the checkpoint sets it running again), so
    ft09 went into part 2 with the others: the failure was the endpoint,
    not the run.
  - Failed player calls (HTTP 524) in part 1: ls20 4, ft09 14, vc33 5.
- **Round 0 (v0, 400 actions, past Level 1):**
  - ls20: progress 0.8057, gate 0.5885, Level 1 cleared 1/5 (seed 1, at
    action 117; Level 2 not cleared). Ends: 4 on the time limit (seeds 1,
    2, 4, 5 at 152–385 actions), 1 at 400 actions (seed 3, 193 min).
    0.7–2.1 actions per minute, 164–196 turns and 0.94–1.25 M tokens per
    episode, 1–3 game overs.
  - vc33: progress 0.1333, gate -0.1041, 0/5 clears. Ends: 4 at 400
    actions (114–215 min), 1 on the time limit (seed 4, 381 actions);
    7–8 game overs per episode.
  - Compared with the cut 500-action attempt (job 76555, 4/15 Level-1
    clears at 2 h 44, incl. ls20 s2/s3 and vc33 s3/s4): the same seeds
    did not clear this time; the player runs at temperature 0.2, so single
    episodes vary.
- **Round 1 versions (to be evaluated in part 2):** ls20 v1 = v0 + skill
  `snap_to_grid` (claim "moves in 5-cell increments" unverifiable); the
  strategy prompt was dropped (claimed black cells are the target, but
  black is the rotation switch). vc33 v1 = v0 + skill `find_orange_cells`
  + a system-prompt edit (both unverifiable: the claim extractor returned
  no JSON); the rule-based skill `find_path` was dropped by the skill-name
  check: it calls `deque` without importing it, so the check was right.
- **Part 2 = job 76580** (`sbatch --export=ALL,EVO_ROUND0_OK=1
  cluster/job_v8.sh`, commit cc6a695 unchanged on TC1), started 00:48 on
  TC1N06; all three resumed after the preflight (ls20 and vc33 evaluate
  v1, ft09 replays v0 seeds 1, 2, 3, 5).
- **Part 3 = job 76581**, queued with `--dependency=afterany:76580` so the
  run goes on through the night without a gap: part 2 will pause ls20 and
  vc33 after ~3 h 45 (the time guard), ~4:35, and the cluster would
  otherwise sit idle until the owner is back. MaxSubmit 2 allows exactly
  this one queued job. If a game fails in part 2, part 3 resumes it too;
  to be checked at the next "continue".
- Fetched part 1's runs and logs (and the 500-action attempt's
  `runs/<game>-v8-500a`, to be reported later).
- Pace: one round per part for each game (an episode up to 3 h 40 x 1.5 =
  331 min fits only at the start of a part), so 15 rounds take about 15
  parts.

### 2026-12-22 11:00 — parts 2–3 (jobs 76580, 76581) done; the model endpoint is down; parts 4–5 failed preflight

- Owner (10:46): "what is the progress now and continue".
- **Job 76580** COMPLETED 00:48–04:32 (3 h 44), **job 76581** (chained)
  COMPLETED 04:32–08:18 (3 h 46). Every game paused on the time guard,
  as expected (one evaluation per part). States: ls20 round 3 (parent v1,
  v3 written), vc33 round 3 (parent v0, v3 written), ft09 round 2 (parent
  v1, v2 written). Run time so far: ls20 11.2 h, vc33 10.6 h, ft09 10.1 h.
- Failed player calls (HTTP 524): ls20 3 + 7, ft09 14 + 52, vc33 1 + 3
  (76580 + 76581). ft09's v1 evaluation (76581) lost 52 of ~420 calls, and
  its turns took ~2.5 min each (46–168 actions in 220 min).
- **Results:**
  - ls20 v1 (+ skill `snap_to_grid`): progress 0.8171 vs 0.8057, 2/5
    Level-1 clears (seed 2 at action 35, seed 3 at action 74); accepted
    on the cost tie-break. v2 (+ rule skill `get_teal_pos`): 0.6229, 0/5,
    rejected. v3 = v1 + a system-prompt edit ("move directly to the goal").
  - ft09 v0 (round 0 finished in 76580): 0.40, 0/5, 3 at 400 actions, 2 on
    the time limit. v1 (+ skills `get_block`, `block_state`, prompt edit
    with the game's dynamics): 0.65, 0/5, accepted (gate +0.36). v2 = v1 +
    3 rule skills, 1 Meta skill, 2 unused skills deleted.
  - vc33 v1 (+ `find_orange_cells`, prompt edit): 0.0667, rejected; v2
    (only an unused skill deleted): 0.0667, rejected. A version that
    changes nothing the player uses scored 0.067 below v0: the noise
    between evaluations is at least that. v3 = v0 + skill `game_state`
    (three repeats dropped by the repeat check).
  - Level-1 clears so far: ls20 3 (all before action 200), ft09 0, vc33
    0. No episode has cleared Level 2.
- **Something to report, not to fix now:** with episodes ending on the
  time limit, a slow endpoint lowers the gate's cost: fewer actions and
  tokens fit in 3 h 40. ft09 v1's cost fell from 0.40 to 0.18 while the
  endpoint was at its slowest. Its progress gain (+0.25, five times epsilon)
  carries the acceptance on its own, but cost comparisons between rounds
  now partly measure the endpoint. Also, the progress script showed
  "lock PRESENT": stale `run.lock` copies from the first fetch, taken while
  job 76569 ran (fetch does not delete files). TC1 has no locks, so I
  deleted the local copies.
- **Endpoint down, and a mistake of mine:** at 10:47 I sent the endpoint
  one test request, then submitted part 4 (76588) and part 5 (76589,
  `afterany`) in the same command. The `&&` did not check the HTTP code,
  and the probe had returned **HTTP 500**: the gateway is up but both model
  backends refuse connections ("dial tcp 127.0.0.1:1167 / :1090:
  connection refused", the 27B and flash). Both jobs started at once and
  stopped at the preflight after 16 and 14 s ("PREFLIGHT FAILED ... the
  gateway is up but its model backend is not"). Nothing changed: run
  states still paused at 08:16–08:18 with 3 segments each, and no locks.
  From now on I read the probe's code before submitting.
- A local loop (on this machine, not TC1) now probes the 27B every 5 min
  for up to 12 h. It waits for the 27B, not flash: a part on the fallback
  model would mix models within the runs. When the 27B answers twice in
  a row a minute apart, part 4 and a chained part 5 are submitted.

### 2026-12-22 15:55 — endpoint back; parts 4–5 resubmitted = jobs 76597, 76598

- The endpoint watcher on this machine was stopped by Claude Code (the
  computer was low on memory) after its 11:19 probe; every probe from 10:49
  to 11:19 had returned HTTP 500. It was not restarted, so nothing ran
  between 08:18 and 15:50.
- Owner (15:49): the model is up again; run two consecutive parts as last
  night. Checked first this time: three 171-token test requests to the 27B
  all completed, then one more had to return HTTP 200 for the submit
  command to go ahead. TC1: queue empty, all three runs paused, no locks.
- **Part 4 = job 76597**, started 15:50:17 on TC1N07 (commit cc6a695, no
  change). All three passed the preflight on the 27B and resumed: ls20 v3
  (round 3), ft09 v2 (round 2), vc33 v3 (round 3), 5 seeds each.
- **Part 5 = job 76598**, queued with `--dependency=afterany:76597`. At
  ~3 h 45 per part: part 4 ends ~19:35, part 5 ~23:20.

### 2026-12-23 01:43 — parts 4–5 (jobs 76597, 76598) results; parts 6–7 = jobs 76638, 76639; why calls fail

- Owner (01:38): check the progress and run two parts until the morning, as
  the last two times.
- **Job 76597** COMPLETED 15:50–19:54 (4 h 05), **job 76598** COMPLETED
  19:54–23:37 (3 h 43).

  | game | 76597 | 76598 | now |
  |---|---|---|---|
  | ls20 | v3 evaluated; rounds 4–7 without a child; v8 written; paused | FAILED 21:42, 5 failed calls in a row, v8 0/5 episodes | round 8, parent v1 |
  | ft09 | FAILED 17:10, 5 in a row, v2 0/5 | FAILED 22:00, 5 in a row, v2 0/5 | round 2, parent v1 |
  | vc33 | v3 evaluated; v4 written; paused | v4 evaluated; v5 written; paused | round 5, parent v0 |

- **Results:** ls20 v3 (prompt "move directly to the goal") 0.6914, 0/5,
  rejected. vc33 v3 (+ `game_state`) 0.0, rejected; v4 (+ `level_state`)
  0.0667, rejected. No new Level-1 clear: ls20 3/20 episodes, ft09 0/10,
  vc33 0/25.
- **ls20 rounds 4–7 ended "without a child"**: every edit was dropped at
  Validate in both attempts (repeats of rejected edits, claims the game
  contradicts, `solve_level` / `navigate_to` skills that change nothing or
  fail their test). That is the loop working as designed, not a failure,
  but those rounds count towards the 15 with nothing evaluated.
- **Failed player calls:** ls20 3 + 22, ft09 13 + 36, vc33 0 + 21.
- **Cause found (correction: the cutoff is ~125 s, not the 100 s I wrote
  earlier).** Over every recorded turn of the three games no successful
  reply took longer than 125 s. The model writes ~9 tokens/s with our 15
  episodes in parallel, so a reply over ~1,100 tokens is cut off (HTTP
  524) although `max_tokens` allows 1500. Each failed call is 3 tries of
  125 s = 381 s and a turn without an action. The retry sends the same
  prompt with the same seed, so a reply that was too long is likely too
  long again; 5 in a row stop the whole game's evaluation. ft09 is hit
  hardest because its replies are the longest (median 910 tokens for v1,
  against 540–680 for ls20 and vc33).
- **Cost:** share of episode time spent in cut-off calls: ft09 v1 30 %
  (5.5 of 18.5 h), ft09 v2 38 %, ls20 v8 27 %, vc33 v4 14 %. So ft09 v1's
  46–168 actions and its low cost (0.18) are partly this cutoff.
- **Possible fix, tested but NOT applied:** ask for the reply as a stream.
  The cutoff is on the wait for the first byte; one streamed request got
  its first byte after 3.7 s and was still receiving at 165 s (my limit).
  Same model, prompt and sampling settings, and no config change (the
  config hash, the run's identity, stays). It changes conditions between
  rounds, so it is the owner's decision.
- **Part 6 = job 76638**, started 01:39:21 on TC1N05 after the 27B returned
  HTTP 200 on 4 requests; all three resumed (ls20 v8, ft09 v2, vc33 v5).
  **Part 7 = job 76639**, `--dependency=afterany:76638`. Code unchanged
  (cc6a695), so ft09 may stop on the cutoff again.

### 2026-12-23 02:06 — change: the model's replies are streamed (from part 7, job 76639)

- **Owner's decision (chat, 01:53):** "yes just change it and state that in
  the worklog", after I explained the cutoff and the effects (entry above).
- **What changed:** only `harness/model.py`, how a reply travels. The
  request asks for a stream (`stream`, `stream_options.include_usage`), and
  the client puts the pieces back together and returns the same whole reply,
  finish reason and token counts as before. The player, the Meta LLM and the
  fact-check extractor share this client, so it applies to all three.
- **What did not change:** the evolution loop, gate, scorers, prompts,
  skills, model, sampling settings, budgets and `config_evolve_23.yaml`
  (same config hash, so the runs resume). The rules that stop a run (5 failed
  calls in a row, quota, auth) are the same.
- **Safeguards:** a reply counts only if its finish reason and its token
  counts arrived; a stream that breaks off, carries an error or has no
  token counts is thrown away and retried. All tries of one call share a
  limit of 2 x `request_timeout_s` (player 360 s; a failed call took 381 s
  before), so an episode does not overrun its time limit by more than now
  and the time guard still lets the next part start.
- **Tests:** 15 new checks against a local server (`stream_checks` in
  `scorer/tests23.py`); the whole suite passes, 624 checks in three
  parallel lanes. On the real endpoint: the same prompt streamed and not
  streamed gave the same text and token counts (41 in, 112 out); three
  parallel 2,400-token replies through the harness client took 291 s each
  and arrived complete with no retry (the old cutoff: ~125 s).
- **Deployed 02:04** (commit fd17abd): `harness/model.py`,
  `scorer/tests23.py` and `COMMIT` replaced one by one with a rename while
  job 76638 ran; checksums match the commit. Job 76638 (part 6) loaded the
  old code at its start and finishes with it. **Job 76639 (part 7) is the
  first part with streaming**, one part earlier than I had told the owner
  (after both of tonight's jobs).
- **For the final report:** versions evaluated in parts 1–6 were played
  without streaming, those from part 7 on with it. The current parents were
  played without: ls20 v1 lost 3 of 863 turns to the cutoff and vc33 v0 5 of
  798, so their comparisons are hardly affected. ft09 v1 lost 52 of 419
  turns (30 % of its time): a later ft09 version gets more turns, which can
  raise its progress and also its cost. Meta replies were under the same
  cutoff and can now be longer too.

### 2026-12-23 10:55 — parts 6–7 (jobs 76638, 76639) results: streaming works; parts 8–9 = jobs 76647, 76648

- Owner (10:51): check the progress and continue for two more.
- **Job 76638** COMPLETED 01:39–05:31 (3 h 52, no streaming), **job 76639**
  COMPLETED 05:31–09:17 (3 h 46, the first with streaming). No game failed;
  all paused on the time guard. Now: ls20 round 11 (parent v1), ft09 round 4
  (parent v1), vc33 round 10 (parent v6).
- **Streaming did what it was for.** Failed player calls: 76638 ls20 4, ft09
  36, vc33 2; 76639 **0, 0, 0**. Replies that took longer than 125 s and
  would have been lost: ls20 v10 42 of 857 turns (max 183 s), ft09 v3 166 of
  661 (max 189 s), vc33 v6 6 of 727. ft09's time lost to the cutoff: v1 30 %,
  v2 21 %, v3 0 %. Speed is unchanged (~9 tokens/s), so ls20 and ft09
  episodes still end on the time limit.
- **Results:**

  | game | version | progress | L1 clears | decision |
  |---|---|---|---|---|
  | ls20 | v8 (+ `block_pos`, `find_path`) | 0.6572 | 1/5 (s3 @96) | rejected |
  | ls20 | v10 (+ `plan_path`) | 0.6343 | 1/5 (s1 @130) | rejected |
  | ft09 | v2 (+ 4 skills, 2 unused deleted) | 0.55 | 0/5 | rejected |
  | ft09 | v3 (+ `compare_all_quadrants`) | 0.40 | 0/5 | rejected |
  | vc33 | v5 (+ `game_state`) | 0.1333 | 0/5 | accepted (tie, cheaper) |
  | vc33 | v6 (+ `row0_state`) | 0.20 | 1/5 (s3 @237) | accepted (gate +0.058) |

- **vc33's first Level-1 clear** (v6 seed 3, action 237): also the run's
  first clear after action 200, so #18's budget would have missed it. The
  gain rests on that one seed: the other four scored 0, and the noise seen
  between versions is ~0.07, so v6 is not yet shown to be better.
- **No child:** ls20 round 9, vc33 rounds 7, 8 and 9 (every edit dropped at
  Validate). vc33's best@r5 snapshot = v5.
- **Streaming decided no gate so far:** ft09 v2 and v3 have less progress
  than v1 (-0.10, -0.25), so they would be rejected at equal cost too, and
  ls20 v10 was cheaper than v1 but 0.18 lower in progress.
- Clears so far: ls20 5/30 episodes, ft09 0/20, vc33 1/35; no Level 2.
- **Part 8 = job 76647**, started 10:52:12 on TC1N02 after the 27B returned
  HTTP 200 (commit fd17abd); all three resumed (ls20 v11, ft09 v4, vc33
  v10). **Part 9 = job 76648**, `--dependency=afterany:76647`.

### 2026-12-23 19:55 — parts 8–9 (jobs 76647, 76648) results: six versions rejected, ft09 v4 and v5 were broken by a harness bug; part 10 = job 76692

- Owner (19:47): continue two more parts, record them here and on the issue.
- **Job 76647** COMPLETED 10:52–14:40 (3 h 49), **job 76648** COMPLETED
  14:40–18:27 (3 h 47). 0 failed model calls in all six logs. All three runs
  paused on the time guard: ls20 round 14 (parent v1), ft09 round 6 (parent
  v1), vc33 round 14 (parent v6), each with its next version written.
- **Results** (no Level-1 clear in 30 episodes):

  | game | version | progress | L1 clears | ends | decision |
  |---|---|---|---|---|---|
  | ls20 | v11 (+ `go_to_goal`) | 0.5429 | 0/5 | time limit 5 | rejected |
  | ls20 | v13 (+ `plan_moves`) | 0.6229 | 0/5 | time limit 5 | rejected |
  | ft09 | v4 (+ `read_quadrants`) | 0.30 | 0/5 | time limit 5 | rejected, **not a valid test** |
  | ft09 | v5 (+ `read_quadrants`) | 0.30 | 0/5 | time limit 5 | rejected, **not a valid test** |
  | vc33 | v10 (+ prompt `level1_click_direct`) | 0.00 | 0/5 | 400 moves 5 | rejected |
  | vc33 | v11 (+ prompt `level1_directive`) | 0.00 | 0/5 | 400 moves 5 | rejected |

- **No child:** ls20 round 12, vc33 rounds 12 and 13.
- Clears so far: ls20 5/40 episodes, ft09 0/30, vc33 1/45; no Level 2.
- **Found: the player can destroy a built-in tool for the whole episode.**
  ft09 v4 made 1, 1, 9, 9, 4 moves and v5 0, 3, 13, 1, 9, in 168–555 turns
  per episode. Cause: the player loops over the new skill's result with
  `for name, grid in read_quadrants().items()`, which replaces the built-in
  `grid()` with a list. The sandbox namespace persists across turns
  (`Sandbox.run`, `evolve/sandbox.py`) and nothing restores the built-ins, so
  from then on `block_state()` and every skill that calls `grid()` raises
  `TypeError: 'list' object is not callable`, usually on line 2, before any
  move. The error does not name `grid`, and the player repeats the same cell.
- **How much:** turns with an "object is not callable" error: ft09 v4
  1,570 of 1,703 (92 %), v5 1,290 of 1,344 (96 %). Every other version: 0–3 %
  (ls20 v8 26 of 879, v3 10 of 1,126; ft09 v3 7 of 661, v0 1 of 652; rest 0).
- **What it means:** 0.30 for v4 and v5 measures the crash, not the skill.
  ft09's rounds 4 and 5 say nothing about `read_quadrants`. ft09 v6, waiting
  to be played, adds a skill of the same name that also returns a dict of
  grids, so it is likely to fail the same way.
- **Not changed yet, the owner decides** (harness code, mid-run). Proposed:
  put the built-in tools back at the start of each turn if the player's code
  replaced them, and say so in the turn's output. Variables, functions and
  skills the player defines keep persisting. No config value changes.
- **Part 10 = job 76692**, submitted 19:51 after the 27B returned HTTP 200,
  `--dependency=afterany:76690`: #24's offline tests (76690, 19:50:38, 4 h at
  most) run first. **Part 11 is not submitted yet**: MaxSubmit is 2 and both
  slots are taken until 76690 ends.

### 2026-12-23 20:03 — Fix: built-in tools are restored after each cell; part 10 (76692) is the first part with it

- **Owner's decision (chat, ~19:54):** "yes just fix it and queue to the next
  job", after the entry above.
- **What changed** (commit 86f4520): `Sandbox.restore_tools`
  (`evolve/sandbox.py`) puts back the preloaded API and modules a cell
  replaced or deleted. `run_episode` calls it after each cell, names them in
  the turn's record (`restored_tools`) and tells the player once, in the next
  turn's LAST CELL block. `replay` does the same.
- **What did not change:** the player's own variables, functions, notes and
  its versions of skills persist as before. System prompt, loop, gate,
  scorers and `config_evolve_23.yaml` are the same, so the runs resume. A turn
  that replaces no built-in has the same record and message as before.
- **Limits:** a cell that replaces `grid` and calls `grid()` later in the
  same cell still fails, once. A skill's name overwritten by a variable
  (`block_pos = block_pos(g)`, ls20 v8, part of its 26 failed turns) is not
  restored: outside what the owner approved.
- **Tests:** 9 new checks (`restore_checks` in `scorer/tests23.py`). Whole
  suite in 9 parts, 4 at a time: 630 checks pass, 0 fail. The 3 others of last
  time's 624 compare the baselines with #18's run folders, which this
  separate checkout does not have; compared by hand, all three identical.
- **On the real episodes (offline, the recorded cells run again):**
  - Current parents ls20 v1, ft09 v1, vc33 v6 (15 episodes): identical with
    and without the fix, 0 restores. Their scores stay valid as references.
  - ft09 v4: turns with an error 1,690 -> 165 of 1,703. v5: 1,319 -> 443 of
    1,344. These are the old cells, not new play: the player had no note yet.
  - Dead end: the first version of this check called v4 and v5 "identical"
    too. It turned the fix off inside reused worker processes, so it stayed
    off for the "new" side. Corrected; the numbers above are from the rerun.
- **Deployed 20:01** to `~/evo-harness-23` (4 files + `COMMIT`, checksums
  match) with 76692 still pending, so part 10 loads it at its start.
- **For the final report:** parts 1–9 ran without this fix, part 10 on with
  it. ft09 v4 and v5 are not valid tests of `read_quadrants`; their rounds are
  not replayed.

### 2026-12-23 23:02 — Part 10 (76692) running since 20:19; part 11 = job 76707

- #24's offline tests (76690) were cancelled at 20:19 after 28 min (not from
  this session), so **part 10 (76692)** started at 20:19:14 on TC1N02, with
  the restore fix (`COMMIT` = 86f4520). At 23:00: all 15 episodes playing
  (ls20 v14, ft09 v6, vc33 v14), 0 failed model calls.
- **The fix works in real play:** ft09 v6 has made 54–183 moves per episode
  so far (v4 and v5: 0–13 in a whole episode), with no "object is not
  callable" error. Seed 3 replaced a built-in once; it was restored.
- **Part 11 = job 76707**, submitted 23:00 after the 27B returned HTTP 200,
  `--dependency=afterany:76692`. This is the second of the two parts the
  owner asked for; the check planned for 23:57 is no longer needed.

### 2026-12-24 00:20 — Part 10 (76692) done; ls20 finished its 15 rounds; part 11 (76707) running

- **Part 10 = job 76692**, COMPLETED 20:19–00:05 (3 h 46), 0 failed model
  calls. First part with the restore fix. Time-limit endings: ls20 v14 5 of 5,
  ft09 v6 5 of 5, vc33 v14 2 of 5.

| game | version | progress | cost | L1 clears | gate |
|---|---|---|---|---|---|
| ls20 | v14 | 0.7257 | 0.3564 | 1/5 (s5 @127) | rejected vs v1 (0.8171) |
| ft09 | v6 | 0.6500 | 0.2965 | 0/5 | rejected vs v1 (0.6500): tie, not cheaper |
| vc33 | v14 | 0.2667 | 0.4665 | 1/5 (s2 @109) | **accepted** vs v6 (0.2000) |

- **ls20 is finished:** round 15 had no child (every edit dropped), so the run
  ends with parent v1. ft09's round 7 had no child either.
- **ft09 v6 is a valid test** (the crash is gone): 89–230 moves per episode,
  90 of 685 turns with an error (v1: 41 of 419), 1 "not
  callable" error, 2 restores, both in seed 3.
- **The lost calls decided a gate for the first time.** v6 ties v1 on progress
  and loses on cost. Cost per turn is about the same (v1 0.1752 / 83.8 calls,
  v6 0.2965 / 137.6 calls, both 0.0021). v1 looks cheaper because it had fewer
  turns: it lost 52 to the cutoff and the endpoint was slower. So this
  rejection says little about v6's skill, and a later ft09 version that only
  ties v1 will be rejected the same way. The earlier note "streaming has not
  decided any gate" no longer holds. Nothing changed in the run; the final
  check replays the round-5 snapshot (v1) with streaming, which gives its
  cost under the new conditions.
- **vc33 v14's gain is one seed's clear plus 0.33 in another**, gate-score
  gain +0.0613: within the noise seen so far (~0.07).
- **Level 2:** two more episodes reached it, none cleared it. ls20 v14 s5: 166
  moves, two level resets. vc33 v14 s2: 217 moves, four level resets (every 50
  moves), and it stayed on Level 2 this time (v6 s3 had fallen back).
- Totals over 130 episodes: L1 clears ls20 6/45, ft09 0/35, vc33 2/50; Level 2
  reached 8 times, cleared 0.
- **Part 11 = job 76707** running since 00:05 (ft09 v8, vc33 v15; ls20 exits at
  once), expected end about 03:55. After it vc33 is finished and ft09 has
  rounds 9–15 left. Part 12 is not submitted: #24's 76710 holds the second
  slot, queued behind 76707.

### 2026-12-25 10:38 — Part 11 (76707) done, vc33 finished; does the player still chase the progress bar?

- **Part 11 = job 76707**, COMPLETED 2026-12-24 00:05–03:49.

| game | version | progress | cost | L1 clears | gate |
|---|---|---|---|---|---|
| ft09 | v8 | 0.7000 | 0.4548 | 1/5 (s1 @10) | rejected vs v1 (0.6500): tie (+0.05), not cheaper |
| vc33 | v15 | 0.0000 | 0.3582 | 0/5 | rejected vs v14 (0.2667) |

- **vc33 is finished:** 15 rounds, parent v14. ft09 is paused at round 9 with
  v9 written, not played. Part 12 is not submitted: #24's 76797 and 76798 hold
  both slots.
- **ft09's first Level 1 clear of this run** (v8 s1, move 10). v8 was rejected
  on cost again (see part 10's note on v1's cost).
- Totals over 140 episodes: L1 clears ls20 6/45, ft09 1/40, vc33 2/55; Level 2
  reached 9 times, cleared 0.

**The owner asked whether the focus on the progress bar is gone. It is not.**
The bar counts moves; a full bar is a game over. Share of turns whose reply or
notes name filling the bar as something to do (regex; samples read by hand,
some hits only ask the question or deny it, so read these as rough):

| game | by round |
|---|---|
| vc33 (row 0) | r0 27, r1 63, r2 25, r3 68, r4 47, r5 58, r6 71, r10 81, r11 91, r14 71, r15 82 % |
| ft09 (row 63) | r0 3, r1 29, r2 48, r3 11, r6 25, r8 15 % (r4, r5 left out: the crash) |
| ls20 | r0, r1, r8, r14: 0 % |

- **vc33 got worse, and the harness teaches it.** v14 (the final parent) has
  the skills `row0_state` and `game_state` (orange/yellow counts of row 0) and
  the prompt `level1_reset_strategy`, which treats converting the orange cells
  as the task. Clicks on row 0 itself: r0 17 %, r14 29 %, r15 100 %.
- **v15's edit rests on a false claim:** "the successful episode (seed 2)
  cleared Level 1 by clicking orange cells in row 0 directly". Both vc33
  clears end on a click on the maroon button (x 61, y 33) with the bar not full
  (v14 s2: 9th move after a restart; v6 s3: 37th; the bar lasts 50). v15 told
  the player to ignore the buttons: 1 of 2,000 clicks hit them, 0 progress in
  5 of 5. The fact-check marked all nine of its claims unverifiable.
- **ft09 is mixed.** v1's prompt says a full row 63 is a game over, and v6 and
  v8 name the bar as a limit at least as often as a goal (r6 30 %, r8 19 % of
  turns), but every episode still tries it as a goal at some point.
- #23 has no check for this. #24's Fix E1 is the goal check, on ft09 only.

### 2026-12-26 14:17 — Part 12 = job 76902 running (ft09 only, round 9)

- The owner asked for #23 to use the free slot. Submitted after the 27B
  returned HTTP 200:
  `sbatch --cpus-per-task=10 --mem=30G --export=ALL,EVO_ROUND0_OK=1,GAMES=ft09 cluster/job_v8.sh`.
  Started 14:16:03 on TC1N07, resumed round 9, evaluating v9 (5 seeds);
  `COMMIT` 86f4520, config unchanged. Expected end about 18:00.
- **10 CPUs / 30 GB instead of 18 / 60**, given on the command line (the script
  is unchanged), so it fits beside #24's 76899 (10 CPUs / 30 GB) under the
  20 CPU / 64 GB per-user limit. ft09 alone had about a third of 18 before.
- From this part on ft09 plays with 10 episodes on the endpoint at once (5 of
  #24's) instead of 15, and later perhaps 5: turns may be faster, so versions
  may get more turns and a higher cost than v1. For the final report.
- Left idle from 2026-12-24 03:49: no part was submitted until now.

### 2026-12-26 17:36 — Part 13 = job 76917 queued behind part 12; the control can run beside ft09

- #24's 76899 ended at 17:05, so one slot is free. **Part 13 = job 76917**
  (ft09, 10 CPUs / 30 GB) submitted 17:34 after HTTP 200,
  `--dependency=afterany:76902`.
- Part 12 (76902) at 17:33: round 9, v9, 0 failed calls. Seed 1 ended at 0.50
  (400 actions); seed 2 has cleared Level 1; seeds 2–5 still playing.
- **Plan for the other slot:** ls20 and vc33 have finished, and the control
  plays #18's fixed harnesses, so it does not depend on ft09's rounds. Once
  part 12 ends and frees a slot, the control for ls20 and vc33 (10 episodes)
  can run beside ft09 (5): 15 episodes on the endpoint, as in parts 1–11. Then
  their final checks the same way (ls20 2 versions, vc33 up to 4). ft09 got the
  free slot first because its rounds decide when the issue is finished.
- 10 CPUs / 30 GB is enough: 15 episodes used at most 0.5 GB and 9 CPU-minutes
  in a whole part (sacct).

### 2026-12-26 21:52 — Parts 12 and 13 done; part 14 = 76945 (ft09 + control), part 15 = 76946 (ft09 + final check)

- **Parts 12 and 13** = jobs 76902 (14:16–18:00) and 76917 (18:00–21:44), both
  COMPLETED, 0 failed model calls. ft09 is at round 11, parent still v1.

| version | progress | cost | turns | L1 clears | gate |
|---|---|---|---|---|---|
| v9 | 0.6500 | 0.4300 | 189 | 1/5 (s2 @9) | rejected: tie, not cheaper |
| v10 | 0.6500 | 0.5485 | 225 | 0/5 | rejected: tie, not cheaper |

- **ft09 cannot replace v1 any more unless it gets much better.** v6, v8, v9
  and v10 all tie v1 on progress (0.65–0.70) and lose on cost. v1's cost
  (0.1752, 84 turns) dates from the slow endpoint with 52 lost calls; versions
  now get 138–225 turns in the same time. At v9's and v10's costs a version
  needs progress above 0.78–0.84 to pass; the best so far is 0.70. This is the
  part-10 caveat, now four gates in a row. For the owner to decide: re-measure
  v1 on seeds 1–5 under today's conditions (one part), or leave it.
- **v9 s2 cleared Level 1 in 9 moves, then made no move at all on Level 2:**
  289 turns of printing the same grids until the time limit (no harness error:
  1 syntax error in 289). All blocks were maroon there and `read_all_grids`
  reported no difference to the target, so it had nothing to act on. Across
  v6–v10 27–99 % of an episode's turns make no move.
- Totals over 150 episodes: L1 clears ls20 6/45, ft09 2/50, vc33 2/55; Level 2
  reached 10 times, cleared 0.
- **The one-time check set for 18:14 did not run** (nothing recorded, no control
  job on TC1), so the second slot stayed idle until now.
- **Parts 14 and 15, one job for two tasks.** The two-job limit counts waiting
  jobs, so to run through the night each job starts `job_v8.sh` twice (no code
  change): `sbatch --cpus-per-task=10 --mem=30G --time=360 --export=ALL,EVO_ROUND0_OK=1 …
  --wrap='GAMES=ft09 bash cluster/job_v8.sh & MODE=control GAMES=ls20:vc33 bash cluster/job_v8.sh & wait'`.
  - **Part 14 = 76945**, started 21:50 on TC1N01: ft09 round 11 (v11), and the
    control of ls20 (#18 v0) and vc33 (#18 v10) on seeds 6–10. All three
    passed the preflight and are playing.
  - **Part 15 = 76946**, `afterany:76945`: ft09 round 12, and the final check
    of ls20 and vc33, v0 first (one version per game per part).
  - No USR1 signal in a wrapped job; the runners stop by themselves at 340 min.
  - 15 episodes on the endpoint at once, as in parts 1–11.
- **v9 s2's clear was luck** (read after the entry above): the centre already
  matched the TR grid after 4 clicks without a clear, so the player decided
  "the goal is to fill the progress bar to 64" and clicked four more blocks;
  the last one (45, 53) cleared the level. v10's rationale for
  `read_all_grids` says it "cleared in 9 actions by matching center to TR",
  which is wrong; v11 adds the same skill again.

### 2026-12-26 22:05 — ft09's parent v1 is measured again (the owner's OK); parts 14 and 15 replaced

- **Owner, 21:52: "yes do it"** to replaying v1 on seeds 1–5 and using its new
  cost for the remaining rounds, then "after the replay just queue the
  consecutive run after it".
- 76945 had played 4½ minutes and 76946 was waiting: both cancelled by me, so
  that round 11 also gets the fair comparison. No finished episode was lost;
  the cut ones are kept in `partial/` and replayed.
- **Part 14 = job 76948**, started 21:55 on TC1N05: the replay of v1
  (`config_remeasure_23.yaml`, `runs/remeasure_v8/ft09`, seeds 1–5) and the
  control of ls20 and vc33 (seeds 6–10).
- **Part 15 = job 76950**, `afterany:76948`: puts the replay into the run, then
  ft09 round 11 (v11, already written); beside it the final check of ls20 and
  vc33, v0 first.
- **What is replaced** (`evolve/remeasure.py`): v1's whole evaluation (progress,
  cost, gate score, worst gate score, episodes), because progress and cost
  come from the same episodes. **Decided before any result is known:** the new
  values are used whatever they are, better or worse. From round 12 on Analyze
  also reads the new episodes; round 11's edits were written from the old ones.
- **What is kept:** the old evaluation in the entry (`remeasured.before`), the
  old archive as `archive.before_remeasure.json`, the old episodes' files. The
  gates of v2–v10 are not redone. Loop, gate rule, prompts, model and
  `config_evolve_23.yaml` (config hash) are unchanged.
- **Safety:** a replay that is unfinished, of another version, on other seeds or
  another model is refused; then no round is played, so nothing is gated
  against the old v1. If the replay is cut off in part 14, part 15 finishes it
  first and takes those minutes off the rounds' time limit.
- **Tests:** 12 new checks (`remeasure_checks` in `scorer/tests23.py`);
  the whole suite passes (642 checks, 0 fail). Rehearsed on a copy of the real run with the stub player: config hash
  unchanged, apply, round 11's gate against the new values, a full round 12.
  Dead end: the first version of the test hung, its scripted player ran out of
  moves and waited for the 10-minute limit.
- **For the final report:** rounds 1–10 of ft09 were gated against v1 as
  measured in part 3, rounds 11–15 against v1 as measured in part 14. v6, v8,
  v9 and v10 lost only on the old cost; say what the new values would have
  given them.
- **Load on the endpoint, for the comparison:** the replay plays among 15
  episodes at once; so does round 11 (5 + 10 of the final check). v9 and v10
  had 5–10. Rounds 12–15 should keep 15 where possible, else turns and cost
  shift again.

### 2026-12-27 02:40 — Part 14 done: v1 replayed, control of ls20 and vc33; part 16 queued

- **Part 14 = 76948 COMPLETED**, 21:55:02–01:35:28 (3 h 40 min), 0 failed
  model calls. **Part 15 = 76950** running since 01:35:28 on TC1N05: the
  replay was put into the run ("--- remeasure" line in
  `logs/ft09-v8_76950.log`), then ft09 round 11; beside it the final check's
  v0 of ls20 and vc33. **Part 16 = job 76969**, `afterany:76950` (27B answered
  HTTP 200 first): ft09 round 12 and the final check's next labels (ls20 v1,
  vc33 v5).
- **ft09 v1, old and new evaluation (seeds 1–5):**

| | progress | cost | gate | worst gate | turns | moves | clears |
|---|---|---|---|---|---|---|---|
| part 3 (no streaming) | 0.6500 | 0.1752 | 0.5624 | 0.4041 | 84 | 92 | 0/5 |
| part 14 | 0.7500 | 0.2920 | 0.6040 | 0.5861 | 139 | 122 | 0/5 |

- **The replay makes v1 harder to beat, not easier.** Its cost was an
  artefact, as suspected (+0.12), but its progress was too low as well (0.75
  on every seed now). With the new values v6 (gate 0.5018), v8 (0.4726), v9
  (0.4350) and v10 (0.3758) would all have been rejected too, so the unfair
  comparison did not change any of these decisions. This corrects the entry of
  2026-12-26 that blamed the rejections on the old cost alone.
- A child now needs progress above 0.80 and a gate score above 0.604. 0.75 is
  where episodes without a clear stop, so that is about two clears in five.
- **Control, #18's final harnesses on seeds 6–10 under #23's budget:**

| game | harness | progress | Level 1 | Level 2 |
|---|---|---|---|---|
| ls20 | #18 v0 | 0.6685 | 0/5 | not reached |
| vc33 | #18 v10 | 1.0000 | 5/5, all at move 3 | reached 5/5, cleared 0/5 |

- **vc33's 5/5 is real but is a stored answer.** #18 v10's prompt says to
  click the maroon button at (33, 61) three times, and its skill `fill_bar`
  does it. It repeats #18's own final check (5/5). #23's vc33 started again
  from v0 and its best version (v14) cleared 1 of 5 on seeds 1–5, so for
  Level 1 on vc33 #23 has so far ended worse than #18.
- **It does not carry over to Level 2:** each of the five episodes spent 397
  moves there and lost 7 times (every 50 moves) without clearing it. Time was
  not the limit: all five ended on the 400 moves.
- ls20 #18 v0 had 0.794 and 1/5 in #18's final check on the same seeds: the
  same harness moves by 0.13 between runs. (#18's budget was different.)
- **For the final report:** compare #23's versions with the control only on
  seeds 6–10 (final check), not with the seeds 1–5 values above.

### 2026-12-27 10:40 — Parts 15 and 16 done: ls20's final check finished; parts 17 and 18 queued

- **76950 COMPLETED** 01:35–05:18, **76969 COMPLETED** 05:18–09:01, 0 failed
  model calls in both. The queue was empty from 09:01 until 10:37.
- **ft09 rounds 11 and 12**, gated against the re-measured v1 (progress 0.75,
  cost 0.2920, gate 0.6040, worst 0.5861):

| version | progress | cost | gate | worst | turns | Level 1 | gate decision |
|---|---|---|---|---|---|---|---|
| v11 | 0.7000 | 0.2735 | 0.5632 | 0.3623 | 128 | 1/5 (s1 @86) | rejected |
| v12 | 0.7000 | 0.2822 | 0.5589 | 0.3513 | 146 | 0/5 | rejected |

  v11's cleared episode then made 12 moves in 101 turns on Level 2.
- **The proposals go round in circles:** v10, v11, v12 and v13 all add a skill
  called `read_all_grids`. The repeat check drops the rule edits that repeat,
  but lets the Meta LLM's rewrites of the same skill through.
- **Final check, seeds 6–10:**

| game | version | progress | Level 1 | tokens per episode |
|---|---|---|---|---|
| ls20 | v0 | 0.7257 | 0/5 | 936,628 |
| ls20 | v1 (best@r5, r10 and r15) | 0.6800 | 0/5 | 1,062,081 |
| ls20 | control, #18 v0 | 0.6685 | 0/5 | 1,093,504 |
| vc33 | v0 | 0.2667 | 1/5 (s10 @155) | 1,183,608 |
| vc33 | v5 (best@r5) | 0.0667 | 0/5 | 806,855 |
| vc33 | control, #18 v10 | 1.0000 | 5/5 (@3) | 631,827 |

- **ls20 is finished, and its evolved harness is not better than the start:**
  v1 is 0.05 below v0 on new seeds, inside the noise seen before (0.07–0.13).
  On seeds 1–5 it had won by 0.01 (0.82 against 0.81).
- **vc33:** v5 is 0.20 below v0; one cleared episode is worth 0.20. v6 and v14
  are still to be played.
- Level 2 still not cleared: 0 of 160 evolution episodes, 0 of 20 in the final
  check so far and 0 of 10 in the control.
- **Part 17 = job 76987**, running: ft09 round 13 (v13), final check vc33 v6,
  control ft09 (#18 v8, seeds 6–10). 15 episodes at once, as the v1 replay.
- **Part 18 = job 76988**, `afterany:76987`: ft09 round 14, final check vc33
  v14, and the final check of ft09's v0 through `config_final_early_23.yaml`.
- **Why the extra config (43ea643):** ft09's final check needs round 15's
  snapshot, but v0 and best@r5 (= best@r10 = v1) are already fixed. Playing
  them beside rounds 14 and 15 saves about two parts and keeps the load at 15
  episodes. Only `final_check.labels` and `final_check.root`
  (`runs/final_check_v8_early`) differ; seeds, budget, model and harnesses are
  the same. best@r15 is played afterwards if a new version wins. Tried with
  the stub player on a copy of the run: 10 lines, v0 and v1.

### 2026-12-27 16:02 — Part 17 done: ft09's control clears Level 1 in 5 of 5; part 19 queued

- **Part 17 = 76987 COMPLETED** 10:37–14:20 (3 h 43 min), 0 failed model
  calls. **Part 18 = 76988** running since 14:20 (ft09 round 14, final check
  vc33 v14 and ft09 v0). **Part 19 = job 77003**, `afterany:76988`: ft09 round
  15, the last one, and the final check of ft09's v1.
- **ft09 round 13:** v13 0.6500, cost 0.2758, gate 0.5121 (v1 0.6040), worst
  0.3491, 0/5: rejected. v14 adds `read_all_grids` again, the fifth version in
  a row.
- **Final check vc33, seeds 6–10:** v6 (best@r10) 0.0667, 0/5, as v5; v0 has
  0.2667, 1/5. v6 had been accepted on 0.20 against 0.13, resting on one
  cleared seed; that gain does not hold on new seeds.
- **Control ft09 (#18 v8, seeds 6–10):** progress 1.0000, **Level 1 cleared
  5/5** at moves 40, 42, 65, 95 and 108. Its prompt names the goal (match the
  inner blocks to the reference pattern on the left) and its skills read that
  pattern at fixed coordinates. #18's own final check had 4/5.
- **Level 2 after those clears: 0/5.** The player made 1–10 moves in 73–120
  turns there; 68–119 of the turns had no move at all. The skill still reads
  the Level 1 places. Human baseline for ft09's Level 2: 12 moves.
- **The control so far (complete):**

| game | #18's harness | progress | Level 1 | Level 2 |
|---|---|---|---|---|
| ls20 | v0 | 0.6685 | 0/5 | not reached |
| ft09 | v8 | 1.0000 | 5/5 | 0/5 |
| vc33 | v10 | 1.0000 | 5/5 | 0/5 |

- **For the final report:** on Level 1 #18's harnesses are far ahead of #23's
  on ft09 (3 clears in 65 evolution episodes) and vc33 (2 in 55). They hold
  knowledge of this one level, which #23 did not find again from v0. On Level
  2 that knowledge gave nothing: 0 of 10 cleared.

### 2026-12-27 18:49 — Part 18 done: vc33's final check finished, v14 best on new seeds; last round running

- **Part 18 = 76988 COMPLETED** 14:20–18:03 (3 h 43 min), 0 failed model
  calls. **Part 19 = 77003** running since 18:03: ft09 round 15 (v15), the
  last, and the final check of ft09's v1.
- **ft09 round 14:** v14 0.3500, cost 0.2801, gate 0.2099, worst 0.0767, 0/5:
  rejected. v15 adds `read_all_grids` again, the sixth version in a row (v10–v15);
  the same skill has scored 0.35 to 0.70 so far.
- **Final check vc33 finished (seeds 6–10):**

| version | progress | Level 1 | tokens per episode |
|---|---|---|---|
| v0 | 0.2667 | 1/5 (@155) | 1,183,608 |
| v5 (best@r5) | 0.0667 | 0/5 | 806,855 |
| v6 (best@r10) | 0.0667 | 0/5 | 800,159 |
| **v14 (best@r15)** | **0.6000** | **2/5** (@247, @395) | 1,060,223 |
| control, #18 v10 | 1.0000 | 5/5 (@3) | 631,827 |

- **v14 is the first evolved version of this run that beats v0 on new seeds**
  (+0.33, one clear more). Five episodes each: still weak evidence. Both
  clears come late, after 4 and 7 lost attempts, by repeated clicks on the
  button at x 61, y 33. One reached Level 2 and spent 153 moves there without a
  clear.
- **Final check ft09, v0:** 0.4000, 0/5. v1 is being played.
- **Is another run needed?** Only if v15 replaces v1. One of v15's five
  episodes had cleared Level 1 at 18:48; one clear with 0.75 in the other four
  would be enough. The entry of 02:40 said about two clears: 0.80 is just
  above the 0.05 margin.
- **Job 77016**, `afterany:77003`, conditional: it plays v15 on seeds 6–10
  through `config_final_late_23.yaml` (a07364f, root `runs/final_check_v8_late`)
  if `best@r15` in the archive is v15, else it ends at once. Both outcomes
  tried locally with the stub player.

### 2026-12-27 22:15 — All cluster work done; final report written and posted

- **Part 19 = 77003 COMPLETED** 18:03–21:44 (3 h 41 min), 0 failed model calls.
  **77016** ended after 1 s as planned ("best@r15 is not v15: nothing to
  play"). Queue empty, no locks. All results are copied back.
- **ft09 round 15:** v15 0.7500, cost 0.3812, 2/5 (moves 24 and 154): rejected,
  a tie on progress and not cheaper than v1 (0.2920). In the same part, under
  the same load, v1 cost 0.3368 on seeds 6–10, so the load does not explain the
  rejection. ft09 is finished with v1.
- **Final check ft09, v1 on seeds 6–10:** 0.8000, 2/5 (moves 49 and 59),
  against v0's 0.4000, 0/5.
- **Totals over 175 evolution episodes:** Level 1 cleared ls20 6/45, ft09 5/75,
  vc33 2/55; Level 2 reached 13 times, cleared 0. 24 jobs, 74.3 h.
- **Report:** `analysis/issue23_report.py` (ff14ad4) reads only the run files
  and stops if a round or a final-check episode is missing. It checks each
  clear's move in the trajectory against the run's own record. I opened every
  figure and compared the report's numbers with report.json.
- **Corrections to earlier entries:**
  - The wrong-goal shares in the report come from a new, repeatable text
    search, so they differ from the table of 2026-12-25 (vc33 round 0: 35 %,
    before 27 %; round 15: 88 %, before 82 %). The picture is the same.
  - vc33's v14 prompt does not only teach the wrong goal. It also says to stop
    clicking the bar's cells and try the maroon buttons, which is how Level 1
    is cleared.
  - archive.json names the flash model as the Meta LLM of ft09's v1. That is a
    label the replay's config wrote; v1 was proposed by the 27B like all others.
  - The control's harnesses still say "complete Level 1" (unchanged from #18),
    which may have held them back on Level 2. Noted in the report.
- **Tests:** the full suite passes, 642 checks, 0 failures.
- **Owner:** "after that just push to the branch", so no PR for now.
