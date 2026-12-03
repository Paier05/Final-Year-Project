# Work Log — Issue #17: Evolve-harness v5 on ft09: Fix B — tell the Meta LLM plainly how each win happened

**Issue:** https://github.com/Paier05/Final-Year-Project/issues/17
**Branch:** `experiment/17-evo-harness-v5-ft09-tc1`
**Started:** 2026-12-01 22:51

## Understanding the issue

#16 ran the evolve loop on ft09 and vc33 (Level 1, 5 seeds, 5 rounds). vc33
is cleared, so #17 runs **ft09 only**, with everything else as in #16, plus
one change (Fix B) to what the Meta LLM reads.

After #16's ft09 win (v4, round 4, seed 5) the Meta LLM took the player's
last notes ("progress = 58/64", "Goal: fill progress bar") at face value. In
fact that episode hit a game over at step 33, the harness restarted the
level, and the clear came 4 actions later with the bar almost empty. The
notes were from the attempt that failed.

Fix B: for every cleared episode, the Analyze report gets a "How the clear
happened" block, measured from the frames and the per-step game state:
clear step, game overs and restarts before it, actions after the last
restart, the bar's fill at the clear and at the last restart, and a warning
when the player's last notes are older than the last restart. Observations
only, deterministic, no game knowledge, placed before that episode's notes.
Nothing in the whole Meta LLM input may show the board at (or just before)
the clear, the final frame, or the board diff from the restart to the clear.

Run directory `runs/ft09-v5`; #16's run directories are not touched.

## Plan

1. Branch, this log.
2. `evolve/clear_block.py`: the clear facts and the block, from the
   trajectory and frames; the bar from the every-step detector (#16's
   frame-diff code), no hard-coded location.
3. Analyze: the block in every cleared episode's digest, before its notes
   (parent and rejected-child episodes); take the clearing step out of the
   frame evidence ("level cleared at step N"); hide the values of anything
   between the last restart and the clear. Switched on by #17's config only,
   so #14–#16 configs behave as before.
4. Meta prompt: one line saying the block exists (only with #17's config).
5. `config_evolve_17.yaml`, tests (`scorer/tests17.py`): the issue's six
   tests, the leak test extended, old configs byte-identical.
6. Check on #16's saved data (no new play): the seed-5 block, vc33's cleared
   episodes, and the full Meta input the seed-5 win would now produce. Post,
   **wait for the user's answer**.
7. TC1: credentials, `MyTCinfo`, upload, smoke check, part 1.

## Progress log

### 2026-12-01 22:51 — Preconditions, branch

- What I did: checked the remote and `gh auth status` (Paier05, repo scope);
  read the issue (no comments yet), the workflow file, `WORK_LOG-16.md`, the
  Analyze, frame-evidence, frame-diff and Propose code, and #16's saved ft09
  run.
- Result / what I found:
  - Untracked files unrelated to this issue (`.vscode/`, `experiments/`,
    `results/round*_ls20.log`, `results/run_info.json`, `runs/`), as at the
    start of #15 and #16. Left untouched.
  - No PR is open for #16, so this branch is **stacked on
    `experiment/16-evo-harness-v4-ft09-vc33-tc1`** (82374dd), as #16 was on
    #15.
  - #16's ft09 run has **4 clears**, not 1: v1 round 1 seeds 1 and 5, v3
    round 3 seed 4 (v3 rejected), v4 round 4 seed 5. All four had at least
    one game over before the clear (1, 1, 5 and 1). The win the issue
    describes is **v4, round 4, seed 5**: game over at step 33 (the bar
    full), the harness restarted the level, steps 34–36 were clicks planned
    for the old board, step 37 (`auto_solve`'s first click) cleared it.
  - Its last notes are turn 9's ("29 effective clicks done, progress =
    58/64", "Goal: fill progress bar to 64 lime"). Turn 10's code set new
    notes at its end, but its first click cleared the level and the cell
    stopped before that line ran, so the recorded notes never changed.
  - **A leak already in #16's input.** The round-5 Meta LLM input (after
    that win) has, in the best-episode excerpt, the player's turn-10 reply
    listing all nine blocks' colours one step before the clear, and the
    clearing step's effect string with its colour counts (`536x 9->4, 476x
    8->4`). Fix B has to remove these, not only add the block.
  - The frame evidence of a version with a clear has one "regular" region
    covering the whole screen (rows 0–63, cols 0–63, 100 % of steps): the
    clearing step changes ~3500 cells and pools everything into one cluster.
    Taking the clearing step out (as the issue asks) also fixes this.

### 2026-12-01 23:15 — Fix B implemented and tested (step 1)

- **`evolve/clear_block.py`** (deterministic, no model, reads only the
  trajectory and the frames; never the scorer's `game_state`):
  - clear step = the first action with `levels_completed` ≥ 1;
  - restarts = a game over the harness restarted (`auto_reset_frame`) or a
    `RESET` the player called; "actions after the restart" = clear step −
    restart step (#16 seed 5: 37 − 33 = 4, the issue's example counts the
    same way: 141 − 96 = 45);
  - **the bar**: #16's every-step detector (`ActionRecorder`), with a new
    opt-in `changing_only` that counts only the actions that changed
    something. Needed because ft09's bar does not move on a click that
    changes nothing, and v0 clicks change nothing 95 % of the time: with
    #16's count, v0's episodes find no bar at all, and v1 seed 5 (a clear)
    finds none either. Found per episode (the clearing action left out) and
    merged **over every episode of the run so far**, so a short version
    still gets the whole bar (vc33 v4 clears in 3 actions: per episode it
    finds nothing, and v3's short clears see only part of row 0). Result on
    #16's data: ft09 row 63, cols 0–63; vc33 row 0, cols 0–63; no location
    in the code. Off by default, so the player's action record is #16's;
  - **fill** = bar cells that differ from the episode's first frame, read
    from the frame before the clearing action (the frame after it is the
    next level's screen, and it is the "final frame" the block must not
    show) and from the frame just before the last restart;
  - **notes**: the turn whose code last changed `notes`, and the step that
    code was written at (actions before that turn). Warned when that is
    before the last restart. #16 seed 5: turn 9, written at step 30;
    turn 10's notes line came after the clearing click and never ran.
  - `notes` starts empty in every episode (`evolve/sandbox.py`), so "notes
    from before the episode's start" cannot happen here; with no restart
    there is never a warning. (First written as a branch; removed as dead
    code.)
- **Analyze** (`clear_block` on): the block in every cleared episode's
  digest, as a list of lines, **right before `final_notes`**, for the
  parent's episodes and the latest rejected child's. Frame evidence: the
  clearing action is left out of parts A–C and shown only as "level cleared
  at step N" on the seed's line; rare changes between the last restart (or
  the start) and the clear keep where and how many cells, not the values
  ("cell values left out"). Excerpts of a cleared episode: the clearing
  action is "level cleared at step N", later actions lose their value
  counts, and the player's reply / printed output from the attempt that
  cleared are left out. The blocks are also kept as data in
  `analysis.json` → `clear_blocks` (Propose leaves that key out).
- **Propose**: one paragraph after the SCORE text saying what the block is
  and how "bar" and "filled" are measured (observations only), only with
  #17's config.
- `config_evolve_17.yaml` = #16's + `analyze.clear_block: true`. Job
  scripts `cluster/job_api17.sh`, `cluster/job_smoke17.sh` (remote dir
  `~/evo-harness-17`; the smoke checks #16's run directories are untouched).
- **Tests** `scorer/tests17.py` (in `python -m evolve.selftest`), on #16's
  saved runs: rounds 0–4 of ft09-v4 and vc33-v4 plus round 5's report,
  committed as `scorer/fixtures17/*.tgz` (2.8 MB, made by
  `analysis/issue17_fixtures.py`, deterministic) because `runs/` is not in
  git and the cluster's copy is in #16's directory. The tests unpack them
  into a temporary directory: Analyze writes per-step CSVs next to the
  trajectories, and running it in `runs/ft09-v4` would have changed #16's
  files. Checks:
  - seed-5 win: the exact block, clear 37, game over 33, 4 actions after,
    bar 6/64 at the clear vs 64/64 at the restart, warning (step 30), the
    same block twice;
  - played on the real games (scripted, offline): a clear with no game over
    ("No game over before the clear.", no warning), no clear (no block), and
    ft09 played the seed-5 way (32 clicks on one tile → game over at 32 →
    the winning clicks → clear at 36, warning);
  - vc33: all 12 cleared episodes of #16 give a block without errors; the 9
    without a game over say so, with no warning;
  - leak test: the round-5 Meta input of both games, and of a scripted
    1-round loop run in which v0 clears 2 of 5 seeds: no event at the
    clearing step, no cell values between the last restart and the clear,
    no full row of the board before the clear or of the final frame, no
    reply/output from the attempt that cleared, the clearing step's effect
    string absent; blocks carry no colours, no before→after, no
    interpretive words, no game notes. The same checks run on #16's input
    find 8 (ft09) and 17 (vc33) items, and the four strings #16 showed for
    seed 5 are in #16's input and not in #17's;
  - old configs: with the flag off, round 5's report rebuilt equals #16's
    saved `analysis.json` (both games), and the Meta input has exactly the
    length #16 logged (48,459 and 40,343 chars).
- `python -m scorer.tests17`: all pass. **Full suite (`python -m
  evolve.selftest`): 322 checks pass**, 0 fail (the SIGUSR1 checks skip on
  Windows, as before; they run in the cluster smoke job).
- Commits: `e10ef6b` (Fix B), `39c02ab` (tests, fixtures), `fa73834` (job
  scripts), `08211ba` (#16 data, step 2).

### 2026-12-01 23:20 — #16's data, no new play (step 2)

`python -m analysis.issue17_from16` → `results/issue17/from16.json`,
`results/issue17/meta_input_ft09_round5.txt` (what round 5 would now send)
and `..._issue16.txt` (#16's, rebuilt).

- 4 ft09 clears and 12 vc33 clears, a block each. All 4 ft09 clears came
  after a game over (1, 1, 5, 1); the bar at the clear was 78 %, 91 %, 66 %
  and 9 % full. Only #16 seed 5 gets the notes warning; in the other three
  the player rewrote its notes after the restart.
- Round 5's Meta input, #16 → #17: the block added before seed 5's notes;
  in the best-episode excerpt, turn 10's reply (the 9 blocks' colours one
  step before the clear), turn 9's output and turn 10's (empty) output
  replaced by "(left out: ...)", steps 34–36 without their value counts,
  step 37 = "level cleared at step 37"; frame evidence: the whole-screen
  "regular" region is gone, the bar is its own regular region (row 63), the
  8 tiles are rare regions, and Part C no longer credits the clearing click
  at (39,39) with a change in every tile region (in #16, the centre tile
  was listed as a region that changed once: at the clear).
- The four ft09 clears' final notes (kept verbatim, after the block, as the
  issue says) list no tile colours.

### 2026-12-01 23:30 — Steps 1–2 posted; waiting for the user

- Posted on the issue: the summary with every ft09 block, two vc33
  examples, #16's leak, and two questions (comment 7315587371), and the
  full round-5 Meta input in a collapsed block (comment 7315588353).
- Questions asked: (1) keep or hide part A's click positions after the last
  restart in cleared episodes; (2) keeping the final notes verbatim.
- The user gave the cluster login and the model URL/key in chat with the
  start request. They are not used before the user answers (the issue's
  step 2 says to wait), and they are stored nowhere.
- Next: the user's answer, then step 3 (`MyTCinfo`, upload to
  `~/evo-harness-17`, smoke check).

### 2026-12-01 23:25 — The user's answer; TC1 set up; model endpoint down, smoke check held

- **The user answered in chat: (1) keep the click positions after the
  restart; (2) showing the final notes word for word is fine.** No code
  change. Recorded on the issue (comment 7315817740).
- Credentials: the user's cluster login and model URL/key, passed to
  `cluster/tc1.py` as environment variables per call; stored nowhere. The
  given URL and key are the same as the local `.env` (compared without
  printing).
- `MyTCinfo`: QoS `normal`, MaxTRESPU cpu=20, gpu=1, mem=64G, MaxSubmit 2,
  MaxWall 6 h, partition `UGGPU-TC1`. No jobs of mine queued.
  `~/evo-harness` (#15, 79 MB) and `~/evo-harness-16` (#16, 46 MB) are
  there and were not touched.
- Upload: commit `a476597` + `environment_files/{ls20,ft09,vc33}` to
  **`~/evo-harness-17`** (`TC1_REMOTE_DIR`). `file cluster/*.sh`: plain
  shell, Unix line endings; `cat` of both #17 scripts checked on the
  cluster; `scorer/fixtures17/*.tgz` have the same SHA-1 as locally;
  `logs/` there; conda env `evo-harness` exists (reused).
- `~/.evo_harness_env` rewritten over SFTP with the given URL and key, mode
  600 (it was #16's, same size, same values). Shared with #15/#16.
- **Model preflight (local) failed, twice (23:20 and 23:25)**: the endpoint
  lists both `qwen38-flash-next-autoround` and `Qwen/Qwen3.8-27B-FP8` and
  accepts the key, but every chat call returns HTTP 500 "dial tcp
  127.0.0.1:1090 (1086): connect: connection refused": the gateway is up,
  both model backends behind it are down. In #16 only the flash model was
  down; now the fallback is too. The endpoint also lists GPT and Gemini
  models; not used (the issue fixes the model, and another model would not
  be comparable with #16).
- As the issue says (a failed check: stop and report), **the smoke check
  is not submitted**: its step 2 (model reachable from the node) would
  fail. Reported on the issue; waiting for the backend or the user's call.

### 2026-12-02 10:42 — 27B back; preflight passed; smoke check submitted (step 4)

- 10:35, asked by the user: both backends still HTTP 500.
- 10:42, the user said the model is back. One chat call each:
  `Qwen/Qwen3.8-27B-FP8` HTTP 200 (reply "OK"); `qwen38-flash-next-autoround`
  still HTTP 500 "connection refused". So it runs as #16 did: the config's
  fallback rule puts both roles on 27B. Comparable with #16 (all of #16's
  rounds were played on 27B), and the run keeps 27B for all its parts.
- Local preflight (`evolve_run.py --config config_evolve_17.yaml --game ft09
  --stage preflight`): flash refused, fallback 27B OK for the player and the
  Meta LLM.
- TC1, one connection: nothing of mine queued; `~/.evo_harness_env` still
  there (mode 600); `sbatch cluster/job_smoke17.sh` from `~/evo-harness-17`
  (commit `a476597`; the only later commit is this log) → **job 75534**,
  running on TC1N01. Disconnected; one check after its 15-minute limit.

### 2026-12-02 11:00 — Smoke check passed; part 1 submitted (steps 4–5)

- Job 75534: `COMPLETED`, exit 0:0, 3 min 53 s, MaxRSS 227 MB. Log copied
  back (`logs/output_smoke-ft09-v5_75534.out`, gitignored); stderr empty.
  1. Test suite on the node: "all self-tests passed" (327 `ok` lines,
     #17's tests included), commit `a476597`, Python 3.12.16.
  2. Preflight, `smoke test: PASSED`: ft09 loads and steps offline; model
     reachable from TC1N01 (flash HTTP 500 → 27B for player and Meta LLM);
     5 seeds start at once; stop after the first episode, checkpoint
     written (`paused`, seeds done [1]); `--resume` replays seeds 2–5 and
     finishes, lock gone; a short episode (seed 1: 3 turns, 12 actions,
     27B); the action record and `action_log`; the state-change and repeat
     checks.
  3. `~/evo-harness-16/runs/ft09-v4` and `vc33-v4`: 0 files changed since
     the job started.
- Part 1: `sbatch cluster/job_api17.sh` from `~/evo-harness-17` (`runs/`
  held only the smoke run) → **job 75537**, pending at submission.
  Disconnected. Next, on "continue": the issue's step 6.

### 2026-12-02 17:15 — Part 1 checked (asked by the user): paused before round 5's episodes

- Job 75537: `COMPLETED`, exit 0:0, 10:59–15:10 (4 h 11 min), MaxRSS
  171 MB, CPU 0.08 % (the model is an API). stderr empty. Nothing queued.
- The run's time guard stopped it: "not starting the episodes of v5: it
  needs about 96 min (longest episode so far 64 min x 1.5), 89 min left".
  `run_state.json`: `paused`, round 5, stage evaluate, seeds done [],
  parent v3, models 27B/27B; no lock. v5 is written (3 edits).
- Copied back: `runs/ft09-v5` and the job's logs (142 files, 23.4 MB).
- Rounds 0–4, **no clear in any of the 25 episodes** (score = tiles part):

  | version | round | scores (seeds 1–5) | mean | cost | gate |
  |---|---|---|---|---|---|
  | v0 | 0 | 0.5, 0, 0.25, 0.5, 0.25 | 0.30 | 0.621 | baseline |
  | v1 | 1 | 0.5, 0.25, 0.5, 0.5, 0.25 | 0.40 | 0.867 | rejected |
  | v2 | 2 | 0.5, 0.5, 0, 0, 0.25 | 0.25 | 0.502 | accepted (tie, cheaper) |
  | v3 | 3 | 0.75, 0.75, 0.5, 0.5, 0.5 | 0.60 | 0.903 | accepted (+0.1495) |
  | v4 | 4 | 0.5, 0, 0.5, 0, 0 | 0.20 | 0.775 | rejected |

- So Fix B has not acted yet: with no clear there is no block and nothing
  hidden. The only difference from #16's Meta input so far is the one
  paragraph in the system prompt that explains the block. Differences from
  #16 up to here (#16 had 4 clears in rounds 1–4) come from the run's
  randomness, not from Fix B. (#16 also had the same v0, mean 0.30.)
- Episodes are long: many end on the token budget (1.2 M) after 150–170
  turns; rounds 1, 3 and 4 took about an hour each. Part 2 has round 5's
  episodes (about 1 h) and gate, which ends the 5 rounds.
- Figures so far: `analysis/issue17_report.py` → `results/issue17/figures/`
  (score per round with #16's line, seed scores, cost, lineage, how each
  episode ended), commit `5bf03a7`.

### 2026-12-02 17:40 — "continue": progress comment, part 2 submitted (step 6)

- The user asked why a round 5 and a gate are needed: v5 is written but
  not played; the issue asks for 5 rounds (as #16 ran). They said continue
  to the end.
- Part 1's checks are above (job ended by the run's time guard, exit 0,
  not a failure). Progress comment with the table and two figures:
  issue comment 7341270620.
- Part 2: `sbatch cluster/job_api17.sh` (`--resume`) from `~/evo-harness-17`,
  status was `paused` → **job 75550**, running on TC1N01 at submission.
  Disconnected; one check after about 75 min (local timer, no polling).
- While it ran: extended `analysis/issue17_report.py` for the final
  report (clear rate, bar level per cleared episode, frame evidence,
  click map, replay, comparison tables, the Meta LLM's sentences about the
  bar / game over with fact-check labels, for #17 and #16). The bar-level
  figure was checked on #16's four clears (scratchpad, not committed).
  Commit `5df4a79`.

### 2026-12-02 22:28 — Part 2 (job 75550) failed at the model check; not resubmitted

- The local timer was lost when the session ended; the user asked for the
  status at 22:27.
- Job 75550: `FAILED`, exit 2:0, 17:38:35–17:38:50 (15 s). Log: `preflight
  ... PREFLIGHT FAILED: Qwen/Qwen3.8-27B-FP8 failed (... Server error 500:
  "Post <url>: EOF" ...); fallback qwen38-flash-next-autoround failed too
  (... connection refused)`. The run keeps the model of its first part
  (27B), so it tried 27B first and flash as the fallback. It stopped
  before touching the run: `run_state.json` on TC1 is unchanged (same size
  and time as copied back after part 1), `paused`, round 5, stage evaluate,
  no lock. Logs copied back.
- 22:27 from here: flash HTTP 500 "connection refused"; 27B no answer
  within 60 s (read timeout). The model endpoint is down again.
- A failure other than the time limit: **not resubmitted** (the issue's
  rule). Reported on the issue; waiting for the user. To resume once a
  model answers: check it from here first, then `sbatch
  cluster/job_api17.sh` (`--resume` picks up round 5, stage evaluate).
- Lesson: check the endpoint from here right before each resubmission;
  the job's own preflight caught it safely, but only after submission.

### 2026-12-02 22:38 — Round 5 resubmitted (job 75553), asked by the user

- 22:31: 27B HTTP 200 again (flash still refused). 22:35–22:37, three
  calls: one 60 s read timeout, then 1.1 s and 8.1 s answers. The backend
  is up but unsteady.
- What a failed call does mid-episode (harness/model.py,
  evolve/action_loop.py): up to 3 tries per call (180 s timeout, backoff),
  then the turn runs no code (a "fallback turn", counted in the episode's
  `fallback_turns`) and the episode goes on. So an outage costs turns, not
  the round; to be counted in the final report.
- The user asked to run the one more round. 22:37: 27B HTTP 200; `sbatch
  cluster/job_api17.sh` (status `paused`) → **job 75553**, pending at
  submission. 22:41: RUNNING on TC1N03, preflight passed (27B for both
  roles), round 5 evaluating v5 on seeds 1–5. Next check about 00:00.
- The local wait timer was stopped by Claude Code (low memory), not by
  the job; the user asked for the status the next day.

### 2026-12-03 — Run finished (job 75553); results back; figures and GIF (step 7)

- `sacct`: 75553 COMPLETED 0:0, 22:37:46–00:03:45 (1 h 26 m), TC1N03.
  Queue empty, no leftover job. `run_state.json`: `finished`, round 5,
  gate done, parent v3, "all rounds done"; no lock. Both parts on 27B for
  player and Meta.
- Round 5: v5 (parent v3, 3 Meta edits: add skill `compare_quadrants`,
  edit step 4 "batch clicks", edit prompt strategy "match the bottom-right
  blocks to the top-left pattern"; the 3 rule edits dropped as repeats)
  scored 0.00 / 0.25 / 0.00 / 0.00 / 0.00, mean 0.05, every seed ending on
  the token budget after 93–145 actions. Gate: rejected (progress −0.55),
  final parent v3.
- No "model call failed" line in either part's log: the unsteady 27B
  backend cost no turns. The 1 parse failure (v5 seed 2) was retried.
- Fetched `runs/ft09-v5` and `logs` (18 files, 5.8 MB). Reran
  `analysis/issue17_report.py` (no clear, so no bar-level figure and no
  clear blocks).
- New `analysis/issue17_gif.py` → `results/issue17/figures/ft09_run_story.gif`
  (68 frames, 56 s, 0.7 MB): per round, the version's best episode replayed
  next to the score chart filling in with #16's curve, then the gate; a
  closing frame with the result. Read only from the archive, trajectories
  and frames.
- Secrets file `~/.evo_harness_env` not deleted yet: it is shared with
  #15, whose vc33 round 5 is still owed. To ask the user.

## Open questions / risks

- **Click positions after the restart stay in the frame evidence** (part A,
  "clicks in order": positions only; the clearing click itself is left
  out). With the start board, the clicks after the restart and the fact
  that a click toggles a tile, the board before the clear could be worked
  out. The issue's list (cell values or colours, final frame, restart-to-
  clear diff, the clearing event) does not include positions, so they are
  kept; to ask the user.
- **The player's final notes are kept verbatim** (the issue's design). In
  #16 none of the four ft09 clears' notes list tile colours, but notes
  written after the last restart could describe the board of the attempt
  that cleared. The reply and printed output of that attempt are left out;
  the notes are not.
- "Bar" = a region that changes on (almost) every action that changes the
  screen (≥ 90 %, ≥ 3 such actions, ≥ 2 different actions), merged over
  the run. Its total is the box's size: if no episode of the run had
  filled the bar yet, the box would be shorter than the bar. On #16's data
  both games' bars are found whole (64 cells).
- "Notes written at step S" means the code of the turn that set them was
  written after S actions. A turn whose code computes its notes from the
  board after a mid-turn restart would be flagged although its numbers are
  new. Not seen in #16's data.
- An `error` message in an excerpt of the attempt that cleared is kept
  (code errors; no board seen in #16's).
- ~~Blocker (2026-12-01 23:25): both Qwen backends behind the model
  endpoint refuse connections.~~ The 27B one is back (2026-12-02 10:42);
  flash is still down, so the run is on 27B like #16.

## Summary (fill in at the end)

- **Run:** ft09, Level 1, rounds 0–5, seeds 1–5 (30 episodes), Qwen3.8-27B
  for player and Meta (flash was down), 5.62 h over 2 parts (jobs 75537,
  75553); part 2 (75550) failed at the model check and was not resubmitted.
- **Result:** 0/30 clears (#16, same loop without Fix B: 4 in the same
  rounds). Means v0 0.30, v1 0.40 (rejected), v2 0.25 (accepted, cheaper),
  v3 0.60 (accepted, final parent), v4 0.20 (rejected), v5 0.05 (rejected).
  v0 → best +0.30 (#16: +0.50).
- **Did Fix B work?** Not tested: Fix B acts on cleared episodes and there
  were none, so no "How the clear happened" block reached the Meta LLM. The
  only difference from #16 in this run was the CLEAR_TEXT paragraph in the
  Meta system prompt. The Meta LLM never wrote a bar goal or a game-over
  rule (#16 did both); its one bar mention calls the bar non-responsive.
  With no clears, that can't be credited to Fix B.
- **Main failure modes:** the token budget (1.2 M) ran out before 200
  actions in 15/30 episodes, all 10 of rounds 4–5; clicks with no effect
  (v0 88 %, v3 52 %), many on the non-responsive centre block; code errors
  (out-of-range indices, syntax).
- **Next:** test Fix B on a run that has clears (e.g. start from a version
  that clears, or seed the Meta input with #16's clears); give the token
  budget room or shorten per-turn context; more seeds per version to
  separate sampling noise from edit effects.
