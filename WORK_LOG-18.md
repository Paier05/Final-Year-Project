# Work Log — Issue #18: Evolve-harness v6: ls20, ft09 and vc33 for 10 rounds — does a longer run find a better, more token-efficient way to clear level 1?

**Issue:** https://github.com/Paier05/Final-Year-Project/issues/18
**Branch:** `experiment/18-evo-harness-v6-10-rounds-tc1`
**Started:** 2026-12-08 21:33

## Understanding the issue

Every run so far stopped after 5 rounds. #18 runs #16's loop (5 seeds, the
state-change and repeat checks, "Rejected since current parent", the
player's action record) on **ls20, ft09 and vc33**, Level 1, for **10
rounds** per game, no early stopping. #17's Fix B stays off. The three games
are separate runs (`runs/<game>-v6`), run in parallel as three processes in
**one** SLURM job (TC1 allows 2 jobs; 18 CPUs / 60 GB).

Two questions: (1) does the harness keep improving after round 5; (2) does
a longer run find a cheaper way to clear Level 1 (player tokens and actions
per clear)?

New in the code:
- `best@r5` (the parent after round 5's gate) recorded in `archive.json`;
- per round: clear rate, tokens per clear, tokens and actions per cleared
  episode, cheapest clear, tokens per episode, score per token, Meta LLM
  tokens, best-so-far, candidate mean, Validate drops by check, harness
  size, Meta input size, last accepted improvement; per game, rounds 1–5 vs
  6–10 (gain, change in tokens per clear, run cost, gain per 1M tokens,
  plateau start);
- a final check after round 10: v0, best@r5 and best@r10 on new seeds 6–10,
  no evolution, `runs/final_check_v6/results.jsonl`;
- `scripts/plot_final_check.py` (three figures + CSV) and its test;
- ls20 under #16's rules, with a `GAME_NOTES.md` and the leak test.

Decisions from the user (in chat, 2026-12-08, before any code):
- **ls20: full #16 rules.** v0 = the same v0 as ft09/vc33 (#14's v0 without
  the `knowledge` prompt), and the Meta LLM gets the neutral score
  paragraph (parts hidden). The scorer and its weights stay #14's. The issue
  says both "ls20 starts from #14's v0" and "no game knowledge in v0 or the
  Analyze report"; #14's v0 has ls20 action rules mined in #8 and #14 told
  the Meta LLM the goal's conditions, so the two could not both hold.
- **Model: flash, else 27B.** Keep the rule: `qwen38-flash-next-autoround`
  if it answers when part 1 starts, else `Qwen/Qwen3.8-27B-FP8` for both
  roles; each game keeps its first model. If flash is used, the noise check
  against #16 (all 27B) compares two models, and the report says so.

## Plan

1. Branch (stacked on #17's, since nothing is merged), this log.
2. `config_evolve_18.yaml` = #16's config + 10 rounds, ls20 weights (from
   #14), ls20 v0 without `knowledge`, parts hidden for ls20, token cap
   raised for 11 versions, `best@r5`, the final-check settings. No
   `analyze.clear_block` (Fix B off).
3. `evolve/measures.py`: per-round and per-run measures, written to
   `archive.json` after every gate; `best@r5` / `best@r10` snapshots.
4. Final check: `evolve_run.py --stage final_check` (checkpointed, resumable,
   per game), merged `runs/final_check_v6/results.jsonl`.
5. `scripts/plot_final_check.py` + test.
6. `scorer/ls20/GAME_NOTES.md` from #14's ground truth; leak patterns for
   ls20; the #15/#16 leak tests run on all three games.
7. `cluster/job_v6.sh` (three games, one job), smoke job; tests; commit.
8. TC1: `MyTCinfo`, disk, upload to `~/evo-harness-18`, smoke check, part 1.
   Then "continue" per the issue's step 5; final check; figures; report.

## Progress log

### 2026-12-08 21:33 — Preconditions, branch, the user's two decisions

- What I did: checked the remote and `gh auth status` (Paier05); read the
  issue (no comments), the workflow file, `WORK_LOG-17.md`,
  `WORK_LOG-16.md`, the loop, runner, score and scorer code.
- Result / what I found:
  - Untracked files unrelated to this issue (`.vscode/`, `experiments/`,
    `results/round*_ls20.log`, `results/run_info.json`, `runs/`), as at the
    start of #15–#17. Left untouched.
  - No PR is open for #14–#17, so this branch is **stacked on
    `experiment/17-evo-harness-v5-ft09-tc1`** (9f5ec50). #17's Fix B is a
    config switch (`analyze.clear_block`), off unless a config sets it.
  - #17's final report and PR still wait for the user's OK; not touched.
  - The model URL and key given in chat are the same as the local `.env`
    (compared without printing). **Preflight 21:30: both backends down**
    (flash and 27B: HTTP 500 "connection refused"), as during #17. Step 1
    (code) does not need the model; the cluster steps do.
  - ls20's knowledge in #14's setting: v0's `knowledge` prompt (four mined
    action rules) and the disclosed score paragraph plus per-episode
    "which part failed" lines. The #15/#16 leak test checks both are absent
    (`"position 0.4" not in full and "LEARNED SKILL LIBRARY" not in full`).
    Asked the user; answers above.
- Next step: step 2–7 of the plan.

### 2026-12-08 22:45 — Step 1 implemented and tested (the issue's step 1)

- **ls20 under #16's rules.** `scorer.parts_disclosed(cfg)`: the config's
  `score.disclose_parts` if set, else the game's rule (old configs never set
  it, so #14–#17 behave as before). `apply_game` copies it from
  `score.by_game.<game>`. Analyze takes `disclose=` and the loop passes it;
  Propose's score paragraph uses it. With config 18, ls20's Meta input has
  the neutral score paragraph and no goal parts / failure lines; v0 drops
  `knowledge` for ls20 too (`v0_drop_prompts` was already global).
- **`scorer/ls20/GAME_NOTES.md`**: #14's ground truth written down (layout,
  roles, win rule, rotation switch, 3 lives × 42 moves, maze distances
  7 / 6 + 7, internal names, the score's parts), from `ground_truth()` and
  `level1_maze()` printed today. **Leak patterns for ls20** added to
  `scorer/tests.py` (internal names, win rule, the score paragraph's and
  failure line's words, budget, the old `knowledge` prompt). Not a pattern:
  where the block moves, which the frame evidence measures from frames.
  #16's "patterns cover exactly ft09, vc33" check relaxed to "at least".
  Scanned before adding: v0 without `knowledge`, the Meta system prompt, the
  neutral score paragraph, the #16 texts, the sandbox API and the
  fact-check extractor prompt have no hit; only the disclosed paragraph and
  Analyze's ls20 branch do (both off for ls20 now).
- **`evolve/measures.py`** (deterministic, from the run's files): per
  version `efficiency` (clear rate, tokens per clear incl. failed episodes,
  medians per cleared episode, cheapest clear, tokens per episode, score per
  1M tokens, player tokens in/out) and `harness_size`; per round `measures`
  (candidate, best-so-far, Meta tokens = Propose + fact-check extraction,
  edits proposed, drops per Validate check, merge-eq split from replay, Meta
  input / rejected section / frame evidence chars, last accepted and last
  improved round, cumulative tokens, wall time from `run_state.json`'s
  stages); per run `summary` (rounds 1–5 vs 6–10: gain, change in the best
  version's tokens per clear, player/Meta tokens, wall, gain per 1M tokens,
  accepted, edits, drops; plateau start = first round r with no accept in
  r+1..r+3). `best@rS` snapshots (config `snapshots: [5, 10]`) written once.
  The loop rebuilds all of it after every gate (`measures: true` only).
- **Final check** (`evolve/final_check.py`, `evolve_run.py --stage
  final_check`): per game, v0 / best@r5 / best@r10 from the archive's
  snapshots on seeds 6–10, through `loop.evaluate` with a Checkpoint (label
  i = "round" i: time guard, cut-off replay, resume). A label naming an
  earlier label's version is copied with `same_as`, not replayed. Lines in
  `runs/final_check_v6/<game>/results.jsonl`, merged into
  `runs/final_check_v6/results.jsonl` after each label. Models pinned to the
  game run's `run_state.json`.
- **`scripts/plot_final_check.py`**: the three figures + CSV from the
  results and the archives only; one colour per label (the dataviz
  reference palette's first three slots, validated colour-blind safe for all
  pairs; aqua is under 3:1 contrast, so every bar carries its value). Looked
  at on a fixture: fixed two collisions ("no clear" on the y axis; equal end
  labels in seen-vs-unseen now merged and nudged).
- **`config_evolve_18.yaml`** = #16's + rounds 10, ls20 weights (#14) with
  `disclose_parts: false`, token cap 100 M (11 versions × 5 × 1.2 M = 66 M
  would pass #16's 60 M and stop the run early), `measures`, `snapshots`,
  `final_check`. No `analyze.clear_block`.
- **Job scripts**: `cluster/job_v6.sh` (the issue's template: three runners,
  USR1 passed on, `GAMES`, `MODE=final_check`; `SERVE_MODEL=1` refused, as
  #16 never served the model on a GPU) and `cluster/job_smoke_v6.sh` (tests,
  three smoke stages at once, earlier runs' directories untouched).
  `evolve/smoke.py` adds, with config 18: one real Meta call, player and
  Meta tokens apart in the round measures, a leak scan of the real Meta input.
- **Tests** `scorer/tests18.py` (in `python -m evolve.selftest`): config vs
  #16 (only the #18 keys differ), Fix B off for all three games, ls20 setting,
  #14/#16 configs unchanged; measures on hand-built data; a scripted 3-round
  ls20 run (measures, snapshots, tokens per round equal the attempts' and the
  episodes', resume changes nothing); the leak test on ls20 (v0, fixed texts,
  every Meta input and rejected section, stored reports, the player's turn
  messages and record, the sandbox) and a full Meta input for all three
  games under config 18; the final check (plan, refusal of a missing
  snapshot, same_as, results fields, resume, a replayed label); the plot
  script on `scripts/fixtures/` (3 PNGs at 150 dpi, CSV = the results).
  `python -m scorer.tests18`: all pass, 83 s.
- Offline stub run (ls20, 6 rounds, config 18): best@r5 recorded after
  round 5's gate, measures in every round; the final check in stub mode on a
  copy wrote 15 lines with best@r10 = best@r5 copied.
- **Smoke stage on ls20 would have failed**: its #16 state-change check adds
  a skill that clicks (`action(6, x=0, y=0)`); ls20 has no click, so the
  skill ran 0 env steps (checked on the stub run's episodes: "no change, 0
  env steps") and the check needs > 0. Now the skill takes the game's first
  action (a click for ft09/vc33 as before, ACTION1 for ls20: 5 env steps).
- **Full suite (`python -m evolve.selftest`): 391 checks pass, 0 fail**
  (322 before #18 + 69), 200 s locally; the SIGUSR1 checks skip on Windows
  and run in the cluster smoke job. The first full run failed one #18
  check: the summary's `time_used_s` (written at the last gate) was compared
  for equality with `run_state.json`'s, which is saved once more at the
  loop's end; it passed alone by rounding luck. Test changed to <=.
- Smoke stage run offline with the model calls replaced by the stub player
  and stub Meta (a scratch script, not in the repo; the model is down): every
  check PASSES for ls20, ft09 and vc33, the new ones included.

### 2026-12-08 23:00 — Step 1 committed and pushed; blocked before step 2

- Commits `c0598d4` (ls20 under #16's rules), `9716028` (measures,
  snapshots, final check, smoke), `bb52dfc` (config, job scripts, graphs),
  `ccb1960` + `e14b48a` (tests); branch pushed. Job scripts stored with LF
  (`.gitattributes`), checked with `file` on the committed blobs.
- Step-1 summary posted on the issue (comment 7519461824).
- **TC1 unreachable** (22:55): port 22 timed out; only the Ethernet adapter
  is up, no VPN; the internet works. Needs the NTU VPN.
- **Model still down** (22:50): flash and 27B both HTTP 500 "connection
  refused". The smoke check needs the model from the compute node.
- Next: when the VPN is up, step 2 (`MyTCinfo`, disk, upload to
  `~/evo-harness-18`, `put-env`, `file`/`cat` the scripts, `logs/`); when the
  model answers here, step 3 (`sbatch cluster/job_smoke_v6.sh`), then part 1.

### 2026-12-09 10:18 — VPN and model back; TC1 set up (step 2); smoke check submitted (step 3)

- The user reconnected the VPN and said the model is up.
- Local preflight (config 18, 10:15): `qwen38-flash-next-autoround` still
  HTTP 500; `Qwen/Qwen3.8-27B-FP8` OK. So the rule puts **both roles on 27B**,
  the model all of #16 ran on: the noise check against #16 compares the same
  model.
- TC1, one connection: `MyTCinfo`: QoS `normal`, MaxTRESPU cpu=20, gpu=1,
  mem=64G, MaxSubmit 2, MaxWall 6 h, partition `UGGPU-TC1`. No jobs of mine
  queued. Home 4.6 GB used (`/tc1home/FYP`, 78 T free on the filesystem;
  `quota` prints nothing). `ncdu` is there.
- Upload: commit `eda6324` (code at `e14b48a` + this log) and
  `environment_files/{ls20,ft09,vc33}` to **`~/evo-harness-18`**; earlier
  directories not touched. `file cluster/*.sh`: no CRLF; `grep -c '\r'`: 0
  in both #18 scripts; `cat` of both on the cluster matches the repo.
  `logs/` there; conda env `evo-harness` exists (reused).
- `~/.evo_harness_env` rewritten over SFTP with the given URL and key, mode
  600 (it was #17's; shared with #15).
- **Smoke check: job 75833** (`cluster/job_smoke_v6.sh`, 15 min, 18 CPUs /
  60 GB), pending at submission. Disconnected; one check after its limit.

### 2026-12-09 10:36 — Smoke check 75833: one check failed (a false positive); fixed; not resubmitted

- `sacct`: 75833 **FAILED 1:0**, 10:18:16–10:25:44 (7 min 28 s), TC1N04,
  MaxRSS 337 MB. Queue empty. Logs and the three smoke run directories
  copied back (110 files, 0.67 MB).
  1. **Test suite on the node: all self-tests passed** (396 `ok` lines: the
     391 + the SIGUSR1 checks that skip on Windows), commit `eda6324`.
  2. **ls20 and ft09: smoke test PASSED**, every check: game steps; model
     from TC1N04 (flash HTTP 500 → 27B for player and Meta); 5 seeds started
     at once; stop, checkpoint (`paused`, seeds done [1, 4] / [1]), resume
     replayed exactly the cut seeds, lock gone; action record in every turn
     message and on every action; `action_log`; state-change check (ls20: 5
     env steps with the new move skill, every-step = the step counter row
     61–62 and `moves_left`); repeat check; **player and Meta tokens apart**
     (ls20: 75,974 player tokens over 5 episodes, Meta 0 in round 0; one real
     27B Meta call 12,401 in + 1,894 out in 44 s; ft09: 55,633; 11,578 + 496
     in 19 s); leak scan of the real Meta input: none (34,414 / 33,447
     chars). vc33 passed every check but the last.
  3. Earlier runs' directories (`~/evo-harness/runs/{v3,ft09,vc33}`,
     `~/evo-harness-16/runs/{ft09,vc33}-v4`, `~/evo-harness-17/runs/ft09-v5`):
     0 files changed.
- **The failure**: vc33, "leak scan of the real Meta LLM input" found
  `solution: '(61,33)'` (the vc33 pattern for the winning button). Rebuilt
  that input locally from the copied-back run (32,802 chars, the length the
  job logged): the string is in **the player's own `final_notes`**: "Now
  testing: lime(38,29) size8, maroon(61,25) size16, maroon(61,33) size16"
  — object positions from the object list the player is shown each turn.
  The player's notes have gone to the Meta LLM verbatim since #12. So it is
  not game knowledge from the harness: the check was too blunt. The leak
  patterns were made for scripted runs, where nothing but a leak can produce
  such text; a real input carries the player's notes, replies and the frame
  evidence of its own clicks.
- **Fix** (`evolve/smoke.py` `split_leaks`): each hit of a real Meta input is
  "an observation" when its matched text is in the player's own text
  (`reply`, `code`, `stdout`, `notes`, `error`) or the frame evidence, and
  "a leak" otherwise; the check fails only on leaks and lists the
  observations. On the three copied-back inputs: ls20 and ft09 nothing;
  vc33 `(61,33)` an observation, no leak; a fact injected into the
  harness's text is still a leak. New test in `scorer/tests18.py`; the #18
  tests pass (79 s). The scripted leak tests are unchanged and strict.
- As the issue says (a failed check: stop and report), **part 1 is not
  submitted**; reported to the user and on the issue.

### 2026-12-09 16:13 — The user chose: rerun the smoke check, then part 1; the model is down again

- Posted the smoke report on the issue (comment 7538429517). The user
  answered: rerun the smoke check on the fix, then part 1 if it passes.
- Uploaded commit `1b8d0c5` to `~/evo-harness-18` (`file`: both #18
  scripts plain shell, Unix line endings).
- **Model preflight from here failed twice (16:12, 16:13)**: flash HTTP 500
  "connection refused", 27B HTTP 500 "Post <url>: EOF" (the error that
  failed #17's job 75550). **Smoke check not resubmitted**: its model check
  would fail. Next, when the model answers here: `sbatch
  cluster/job_smoke_v6.sh` from `~/evo-harness-18`, one check after ~15 min,
  then `sbatch cluster/job_v6.sh` if every check passes.

### 2026-12-10 10:46 — Model back; smoke check rerun PASSED (75889); part 1 submitted (75890)

- The user said the model is back. Local preflight 10:36: 27B OK for player
  and Meta (flash still HTTP 500), so 27B for both roles, as #16.
- TC1: queue empty; `COMMIT` = `1b8d0c5`; `~/.evo_harness_env` mode 600.
  **Smoke check rerun: job 75889, COMPLETED 0:0**, 10:37:19–10:44:42
  (7 min 23 s), TC1N04, MaxRSS 341 MB, 0 FAIL lines.
  1. Test suite on the node: all self-tests passed (397 `ok` lines).
  2. **ls20, ft09, vc33: smoke test PASSED**, every check (as 75833, now
     with the fixed scan). Player / Meta tokens in round 0: ls20 75,511 /
     0, then one Meta call 12,424 in + 1,015 out (25 s); ft09 66,449,
     11,519 + 402 (15 s); vc33 61,263, 11,991 + 624 (24 s). Leak scan of the
     real Meta inputs (34,434 / 33,071 / 33,863 chars): nothing in text the
     harness wrote; vc33 `(61,33)` and `(61, 33)` only in the player's own
     text / the frame evidence of its clicks (listed as observations).
  3. Earlier runs' directories: 0 files changed.
  The stderr line ("... already holds a final check") is the #18 test of
  that refusal, printed by the suite.
- **Part 1: `sbatch cluster/job_v6.sh` → job 75890** (ls20, ft09, vc33 in
  one job, 18 CPUs / 60 GB, 6 h, `--rounds 10 --resume`, run dirs
  `runs/<game>-v6`, new), pending at 10:46. Nothing else queued.
- 10:49, one check: **75890 RUNNING on TC1N04**; all three runners passed
  the preflight (27B for both roles) and started round 0 (v0, seeds 1–5 in
  parallel); config hashes ls20 `e8c44bada56930c6`, ft09 `c1c719048f7d7fd2`,
  vc33 `f54f5ef22d129e98`; error log empty. Disconnected. Posted on the
  issue. Next, on "continue": the issue's step 5.

### 2026-12-10 16:40 — Part 1 (75890) done: all three paused by the time guard; summary fix; part 2

- The user asked to check and continue. 15:27: 75890 still running (only
  vc33 playing); one background check at 16:29: **COMPLETED 0:0**, 10:46:47–
  15:31:40 (4 h 44 min 53 s), TC1N04, MaxRSS 471 MB. `seff`: CPU 0.20 %
  (10 min of 18 cores: the players wait on the model), memory 460 MB (seff
  prints the request as "16.00 B"). No run.lock left; error log empty.
  Disk: run dirs 15 / 10 / 19 MB, logs 450 KB; home 4.7 GB; `/tc1home/FYP`
  13 % used, 78 T free. Fetched `runs/{ls20,ft09,vc33}-v6` and `logs`
  (321 files, 37.4 MB).
- Each game stopped on the **time guard** (not starting a 5-seed batch that
  would not finish by the 340-min stop time; #16's rule, unchanged), state
  "stage evaluate, seeds done []", 27B for both roles:
  - **ls20**: rounds 0–5 done; v6 written (round 6), stopped 15:25 (needs
    ~151 min, 61 left). v1 rejected (progress −0.114, cost +0.19), rounds 2–4
    no child (15 edits proposed in rounds 1–5, 12 dropped: skill-name 4,
    fact-check 3, repeat 3, skill test 2), v5 rejected (progress −0.274).
    **best@r5 = v0** (0.7486, 1/5 clear: seed 3 in 33 actions, 90,762
    tokens; tokens per clear 2,686,026). Player 11.57 M tokens, Meta 0.20 M.
  - **ft09**: rounds 0–1 done; v2 written (round 2, 6 edits), stopped 14:24
    (needs ~181 min, 122 left). v1 accepted (0.45 → 0.75; tiles 0.75 on all
    5 seeds), no clears. Player 6.88 M, Meta 0.02 M.
  - **vc33**: rounds 0–4 done; v5 written (round 5), stopped 15:31 (needs
    ~101 min, 55 left). v1 accepted (tie, cheaper), v2 accepted (0 → 0.133),
    v3 rejected, **v4 accepted (0.2: seed 5 cleared in 138 actions, 273,911
    tokens)**. Player 10.55 M, Meta 0.07 M.
  - No model errors in part 1 (no 500s or skipped turns in the logs).
- Estimate: ft09 fits ~2 rounds a part (2-h batches), so ~5 more parts;
  ls20 2–3, vc33 ~2. ft09 runs alone after that.
- **Found:** `archive["summary"]["snapshots"]` lagged one refresh (ls20's
  summary showed `{}` while `archive["snapshots"]` had best@r5 = v0): the
  loop refreshed the measures before recording the snapshot, so after round
  10 the summary would miss best@r10. The final check reads
  `archive["snapshots"]`, so nothing used the copy. Fix: record snapshots
  first, then refresh (`evolve/loop.py`); tests18 checks that the summary's
  copy equals the record (fails on the old order, passes now). Code only:
  config hashes unchanged, so `--resume` continues; the next refresh
  rewrites ls20's summary with best@r5.
- Full suite locally: all self-tests passed (393 `ok` lines). Fix `849e527`,
  log `13b91c8`, pushed. Local preflight 16:39: 27B OK (flash HTTP 500).
  Uploaded `13b91c8`; `file`: no CRLF; secrets file mode 600; queue empty.
- **Part 2: `sbatch cluster/job_v6.sh` → job 75899** (all three: none
  finished, none failed), started 16:40:29 on TC1N03 (stop by 22:20). One
  check: all three passed the preflight on 27B and resumed as saved: ls20
  evaluating v6 (round 6), ft09 v2 (round 2), vc33 v5 (round 5). Error log
  empty. Disconnected. Posted the part-1 comment (one section per game).
  Next, on "continue": step 5 again for 75899.

### 2026-12-10 21:20 — Part 2 (75899) done: vc33 finished; part 3 (75911) for ls20 and ft09

- The background check at 22:25 was stopped by Claude Code (machine low on
  memory); the user asked at 21:13. `sacct`: **75899 COMPLETED 0:0**,
  16:40:28–19:50:24 (3 h 9 min 56 s), TC1N03, MaxRSS 396 MB; `seff` CPU
  0.14 %, memory 387 MB. It ended early because all three runners exited:
  vc33 finished 17:53; ft09 paused 19:39 (needs 181 min, 161 left); ls20
  paused 19:50 (needs 151, 150 left). Error log empty, no locks, no model
  errors. Disk: 25 / 20 / 25 MB, logs 546 KB, home 4.7 GB. Fetched (271
  files, 22.4 MB). ft09's log has numpy "Mean of empty slice" warnings from
  a player's code cell (turn 90) replayed in Analyze/Validate: harmless.
- **vc33 finished** (10 rounds, 5.96 h over 2 parts): v5 accepted (0.867,
  4/5) = **best@r5**; v6 rejected; v7 accepted (1.0, 5/5, 3 actions,
  ~2,900 tokens); v8 accepted; v9 rejected; v10 accepted = **best@r10**
  (1.0, 5/5, tokens per clear 2,468). Rounds 1–5 gain +0.867; rounds 6–10
  gain +0.133, tokens per clear 306,144 → 2,468. Player 12.75 M, Meta
  0.21 M. v7's Meta skill `fill_bar` clicks (x=61, y=33) while it is
  maroon; the Meta LLM cites the player's notes ("(33,61) adds yellow"); 6
  claims unverifiable. The coordinate reached Meta only via the player's
  own text and frame evidence (smoke check), so it was learned from play.
- The summary fix works: vc33's summary lists best@r5 and best@r10.
- **Seeds:** the seed goes to `Arcade.make(game, seed=...)` and the model
  client, but none of the three games uses it: start frames identical for
  seeds 1–10 in each game (checked locally); `vc33.py` has no seed/random.
  So the final check's seeds 6–10 replay the same levels with different
  model sampling (noted on the issue).
- ls20: v6, v7 rejected (progress −0.114 each); best v0; round 8, v8
  written. ft09: v2 accepted (0.80, first clear: seed 3, 172 actions), v3
  rejected on worst-episode drop (+0.135 > 0.1) though it cleared seed 4 in
  30 actions; round 4, v4 written.
- Local preflight 21:15: 27B OK. **Part 3: `sbatch --export=ALL,GAMES=
  ls20:ft09 cluster/job_v6.sh` → job 75911**, started 21:15:35 on TC1N03
  (stop by 02:55). Both resumed on 27B: ls20 evaluating v8, ft09 v4. Error
  log empty. Disconnected. Posted the part-2 comment. Estimate: ls20 parts
  3–4, ft09 parts 3–6. Next, on "continue": step 5 for 75911 (GAMES= the
  unfinished ones).

### 2026-12-11 01:40 — Part 3 (75911): ls20 finished; ft09 stopped by HTTP 502s; model down; watcher

- The user asked (01:18) to stop and restart the job so it runs a full 6 h
  overnight. It had already ended: **75911 COMPLETED 0:0**, 21:15:32–
  23:46:25 (2 h 30 min 53 s), TC1N03; `seff` CPU 0.14 %, memory 280 MB.
  Error log empty, no locks. Disk 30 / 28 / 25 MB, logs 611 KB, home
  4.7 GB. Fetched (79 files, 12.3 MB).
- **ls20 finished** (8.93 h over 3 parts): v8 rejected; rounds 9 and 10 no
  child. No child accepted in 10 rounds: **best@r5 = best@r10 = v0**
  (0.749, 1/5). Player 23.90 M, Meta 0.40 M. Summary copy lists both.
- **ft09**: v4 rejected (gate −0.015) though seed 5 cleared; round 5, v5
  (Meta skill `apply_pattern`): seeds 4 (cleared, 72 actions), 1, 5, 3 done
  with 0 fallback turns; during seed 2 (~23:46) **5 model calls failed in a
  row (HTTP 502)** and the run's guard stopped it: status `failed`, round 5,
  stage evaluate, seeds done [1, 3, 4, 5]. `--resume` refuses only a
  finished run or a changed config; `evaluate` moves seed 2's files to
  `partial/` and replays it. 9.12 h used.
- Local preflight 01:18 and 01:19: **HTTP 530** (origin unreachable): the
  model is down. A failure other than the time limit; as #17 (75553) and on
  the user's request, ft09 goes back on once 27B answers for both roles.
  **Watcher** (scratchpad `wait_and_submit_ft09.sh`, credentials from the
  calling command's environment only): model check from here every 10 min
  until 08:00; when 27B is OK for player and Meta, `sbatch
  --export=ALL,GAMES=ft09 cluster/job_v6.sh` once (only if nothing of mine
  is queued), one check of the resume after 3 min. Posted the part-3
  comment. A background task can be killed when the machine is low on
  memory; if so, nothing is submitted.
- (A PowerShell call with nested double quotes was split into separate
  shell words on TC1 and left a `grep` waiting on stdin; stopped. Cluster
  commands with quotes go through bash from now on.)

### 2026-12-11 11:20 — Model still down; nothing submitted overnight

- The watcher checked at 01:25, 01:36, 01:46 and 01:56 (27B OK for 0 of 2
  roles each time), then stopped when the session ended. Nothing was
  submitted: `squeue` empty, no job since 75911.
- 11:17 from here: `GET /models` and chat calls to both models return
  **HTTP 530, Cloudflare "error code: 1033"** in 0.1 s: the Cloudflare
  tunnel to the model server is down, so the whole endpoint is offline
  (not the key, not one model). Only whoever runs the server can bring it
  back.
- ft09 is still at round 5 (status `failed`, seeds 1, 3, 4, 5 done; seed 2
  replays). Next, when the model answers here on 27B for both roles:
  `sbatch --export=ALL,GAMES=ft09 cluster/job_v6.sh`, one check of the
  resume.

### 2026-12-14 14:20 — Model back; part 4 (76208) for ft09

- The user said the model is back. 14:14 from here: 27B OK for player and
  Meta (flash HTTP 500). TC1 first timed out (VPN off); after the user
  reconnected: queue empty, no job since 75911; `COMMIT` 13b91c8; secrets
  file mode 600; ft09 `run_state.json` unchanged (11,710 bytes, 10 Dec
  23:46, as copied back), `failed`, round 5, no lock.
- **Part 4: `sbatch --export=ALL,GAMES=ft09 cluster/job_v6.sh` → job
  76208**, started 14:16:39 on TC1N03 (stop by 19:56). ft09 passed the
  preflight on 27B and resumed: round 5, v5; "[v5 seed2] was cut off: kept
  in runs/ft09-v6/partial/round_5, replaying"; seeds 1, 3, 4, 5 kept. Error
  log empty. Disconnected. Posted on the issue. Next, on "continue": step 5
  for ft09 (GAMES=ft09).

### 2026-12-14 21:45 — Part 4 (76208) done: ft09 at round 8; part 5 (76227)

- **76208 COMPLETED 0:0**, 14:16:36–17:06:45 (2 h 50 min 9 s), TC1N03;
  `seff` CPU 0.03 %, memory 151 MB. Error log empty, no model errors, no
  lock. Paused on the time guard at 17:06: v8's batch needs ~181 min
  (longest episode 121 min × 1.5), 170 left. State `paused`, round 8,
  stage evaluate. Disk 30 / 38 / 25 MB, logs 619 KB, home 4.7 GB,
  `/tc1home/FYP` 12 %. Fetched ft09 and logs (92 files, 9.6 MB).
- **ft09**: round 5 seed 2 replayed (not cleared, 0.75); v5 accepted on a
  tie with v2 (cost −0.196): **best@r5 = v5** (0.80, 1/5, seed 4 in 72
  actions; tokens per clear 2,618,651). Round 6: **v6 accepted** (Meta
  skill `get_reference_pattern` + strategy prompt edit): 0.95, **4/5**
  (13 / 34 / 81 / 192 actions; seed 1 out of token budget), tokens per
  clear 802,891. Round 7: v7 rejected (0.90, 3/5; tie, cost +0.088).
  Round 8: attempt 1 dropped all 5 edits (4 repeats, 1 names a missing
  skill `current_grid`); attempt 2 passed 1 (edit skill `check_blocks`);
  v8 written. Rounds 1–5 gain +0.35. Player 26.76 M, Meta 0.18 M,
  11.96 h. A `SyntaxWarning` at turn 87 comes from a player code cell
  (harmless).
- 21:37 from here: 27B OK for both roles (flash HTTP 500). **Part 5:
  `sbatch --export=ALL,GAMES=ft09 cluster/job_v6.sh` → job 76227**,
  started 21:37:09 on TC1N06 (stop by 03:17); preflight 27B OK, resumed at
  round 8 playing v8 on seeds 1–5; error log empty. Disconnected. Posted on
  the issue. Expect rounds 8–9 in part 5, round 10 in part 6, then the
  final check. Next, on "continue": step 5 for ft09 (GAMES=ft09).

### 2026-12-15 00:15 — Part 5 (76227): v8 5/5; stopped by model errors in round 9; watcher

- The user asked to resubmit so the run goes on until the morning. It had
  already ended: **76227 COMPLETED 0:0**, 21:37:09–22:33:30 (56 min),
  TC1N06. Error log empty, no lock. Fetched (52 files, 2.8 MB).
- **ft09**: round 8, **v8 accepted** (edit skill `check_blocks`): **5/5**
  cleared (21 / 47 / 51 / 92 / 105 actions), progress 1.00, tokens per
  clear 372,731. Round 9: v9 (rule skills `to_8`, `get_3x3_blocks` +
  strategy prompt edit); seed 1 cleared (10 actions, 54,806 tokens); then
  **5 model calls in a row failed, HTTP 500 "dial tcp 127.0.0.1:1086:
  connection refused"** (gateway up, model server down) and the guard
  stopped the run: `failed`, round 9, stage evaluate, seed 1 done.
- 00:08 from here: both models HTTP 500 (connection refused at the server).
  On the user's request (as part 3 and #17's 75553), the scratchpad watcher
  `wait_and_submit_ft09.sh` runs again (credentials from the calling
  command only): model check every 10 min until 08:00; when 27B is OK for
  both roles, one `sbatch --export=ALL,GAMES=ft09 cluster/job_v6.sh` (only
  if nothing is queued), one check of the resume. It dies if the session
  ends or the machine sleeps. Posted on the issue.

### 2026-12-15 11:20 — Model back; part 6 (76278) for ft09

- The watcher checked at 00:08, 00:19, 00:29 and 00:39 (27B OK for 0 of 2
  roles each time); then Claude Code stopped it because the machine was
  low on memory. Nothing was submitted. 09:26 from here: still HTTP 500
  (connection refused at the server); TC1 queue empty, ft09 `failed`,
  round 9, no lock.
- The user said the server is back. 11:16 from here: 27B OK for player and
  Meta (flash HTTP 500). Queue empty, secrets file mode 600, `COMMIT`
  13b91c8, no lock. **Part 6: `sbatch --export=ALL,GAMES=ft09
  cluster/job_v6.sh` → job 76278** (pending on priority at submission).
  Started 11:16:33 on TC1N07; resumed round 9, replaying v9 seeds 2–5.

### 2026-12-15 15:45 — Part 6 (76278) done: ft09 finished; all three games finished

- **76278 COMPLETED 0:0**, 11:16:33–13:06:28 (1 h 49 min 55 s), TC1N07;
  `seff` CPU 0.02 %, memory 125 MB. Error log empty, 0 model errors, no
  lock. Disk 30 / 45 / 25 MB, logs 708 KB, home 4.7 GB, `/tc1home/FYP`
  13 %. Fetched (57 files, 5.6 MB). Queue empty.
- **ft09 finished** (14.72 h over 6 parts): v9 rejected (0.95, 4/5; gate
  −0.053); round 10: 4 rule edits dropped as repeats, v10 (Meta skill
  `solve_level` + strategy prompt edit) rejected (0.90, 3/5; gate −0.144).
  **best@r5 = v5** (0.80, 1/5), **best@r10 = v8** (1.00, 5/5, tokens per
  clear 372,731). Rounds 1–5 gain +0.35 (17.27 M player tokens); rounds
  6–10 gain +0.20, tokens per clear 2,618,651 → 372,731 (13.63 M). Player
  33.58 M, Meta 0.28 M. Last accepted round 8; no plateau start (the
  window after it runs past round 10).
- 15:41 from here: 27B OK for both roles (flash HTTP 500). Posted on the
  issue. Next, on "continue": the final check job (`sbatch
  --export=ALL,MODE=final_check cluster/job_v6.sh`).

### 2026-12-15 15:50 — Final check submitted (76296)

- The user said continue. Queue empty, all three `run_state.json`
  `finished`, no `runs/final_check_v6` yet, secrets file mode 600.
  **`sbatch --export=ALL,MODE=final_check cluster/job_v6.sh` → job
  76296**, started 15:45:08 on TC1N03 (6 h limit: 21:45). Each game passed
  the preflight on 27B. Plan (`evolve/final_check.py`): ls20 v0 only
  (best@r5 = best@r10 = v0, copied with `same_as`); ft09 v0, v5, v8; vc33
  v0, v5, v10; seeds 6–10, 5 at a time per game, labels one after another.

### 2026-12-16 00:30 — Final check done; figures, report, PR

- **76296 COMPLETED 0:0**, 15:45:08–18:48:54 (3 h 3 min 46 s), TC1N03;
  `seff` CPU 0.04 %, memory 382 MB. Error log empty, no model errors; all
  three `runs/final_check_v6/<game>/run_state.json` `finished`; 45 lines
  in `results.jsonl`. Disk: final check 18 MB, runs 30 / 47 / 25 MB, logs
  805 KB, home 4.8 GB, `/tc1home/FYP` 13 %. Fetched everything (95 files,
  17.8 MB). Queue empty, no job left.
- Final check (seeds 6–10): ls20 v0 0.794, 1/5 (best@r5 = best@r10 = v0,
  not replayed); ft09 v0 0.30 0/5, v5 0.70 0/5, **v8 0.95 4/5** (745,962
  tokens per clear); vc33 v0 0.00, v5 0.667 3/5, **v10 1.00 5/5** (2,444).
- `scripts/plot_final_check.py` → `figures/final_check_v6/` (three PNGs +
  CSV); opened and checked; CSV matches the logs.
- New `analysis/issue18_report.py` (reads only the copied-back runs, #16's
  ft09/vc33 runs and the CSV) → `results/issue18/`: per game
  rounds / tokens / harness / lineage / replay figures, `report.json`,
  `tables.md`. Figures opened and fixed for overlaps (legend, round-5
  label, plateau note, ls20's no-child rounds, "1 turns").
  `python -m scorer.tests18`: all #18 self-tests pass.
- Findings worth keeping: (1) the noise check is large for vc33 (#16 hit
  5/5 in round 4, this run in round 7; best-so-far differed by up to 0.80
  at the same round); ft09's ≤ 0.15. (2) 13 of ft09's 14 repeat drops in
  rounds 6–10 are the rule-based proposer, not the Meta LLM. (3) vc33's
  v10 system prompt states the answer ("click (33, 61) … 3 times"), and
  ft09's v8 reads fixed coordinates: with seeds that don't change the
  level, the final check shows reliability on this level, not
  generalisation.
- Posted the final report (figures embedded by commit `cfe51a3`). Opened
  the PR against #17's branch (stacked, as #13 on #9). The secrets file
  is kept until the user's OK (shared with #15).

- Both model backends are down at the start (2026-12-08 21:30, again 22:50).
- TC1 unreachable without the NTU VPN (2026-12-08 22:55).
- ls20 under #16's rules is a different v0 and score text from #14's, so
  ls20's rounds are not comparable with #14's (the issue already notes this
  for the #16 setting).
- **Fact-check extractor prompt** (`EXTRACT_SYSTEM`, sent to the Meta model
  in a separate, stateless call): its claim schema names generic types such
  as `rotation_switch` and the requirement kinds position / rotation / shape
  / colour. No ls20 leak pattern matches it, its output is parsed into claims
  and never shown to Propose, and it is unchanged from #16 for all games, so
  it is left as it is.
- "Wall time per round" sums the stages in `run_state.json`; an episode batch
  cut at the end of a job and replayed in the next counts only the replay.
  The run's total time (`time_used_s`) counts everything.
- Plateau start: "the first round after which no version was accepted for 3
  rounds in a row" is read as the first round r such that rounds r+1..r+3
  were all played and none accepted (r may itself be a rejection; with
  nothing ever accepted it is 0). A window that runs past round 10 does not
  count.
- 15 episodes at once (3 games × 5 seeds) against an endpoint whose backends
  have been unsteady; each part will cover fewer rounds than #16's.

## Summary (fill in at the end)

**What changed (code):** `config_evolve_18.yaml` (#16's setting, 10
rounds, Fix B off, ls20 under #16's rules); `evolve/measures.py`
(per-round and per-run token-efficiency and other measures in
`archive.json`, `best@r5` / `best@r10` snapshots, plateau start, rounds
1–5 vs 6–10); `evolve/final_check.py` + `evolve_run.py --stage
final_check` (v0 / best@r5 / best@r10 on seeds 6–10, checkpointed);
`scripts/plot_final_check.py`; ls20 `GAME_NOTES.md` and leak patterns;
`cluster/job_v6.sh` (three games in one job); `scorer/tests18.py`; one fix
during the run (`849e527`, the summary's snapshot copy lagged a round);
`analysis/issue18_report.py` for the final report.

**What ran:** ls20, ft09 and vc33, 10 rounds each on Qwen3.8-27B-FP8 (flash
was HTTP 500 throughout), in 6 parts (75890, 75899, 75911, 76208, 76227,
76278) and the final check (76296). Two model outages stopped ft09; the
cut episodes were replayed on resume.

**Results:** ls20 never beat v0 (best@r5 = best@r10 = v0, 0.749, 1/5).
ft09 best@r5 v5 (0.80, 1/5, 2.62 M tokens per clear) → best@r10 v8 (1.00,
5/5, 373k); on seeds 6–10 0.70 0/5 → 0.95 4/5. vc33 best@r5 v5 (0.867,
4/5, 306k) → best@r10 v10 (1.00, 5/5, 2,468 tokens per clear, 3 actions);
on seeds 6–10 0.667 3/5 → 1.00 5/5. Rounds 6–10 repaid their cost after
~4 (vc33) and ~6 (ft09) clears; ls20's cost 12.5 M tokens for nothing.
Recommendation: 10 rounds with an early stop if nothing is accepted in
rounds 1–5; test generalisation on another level, since the seed doesn't
change these levels.

**How it was verified:** `python -m scorer.tests18` (all pass, including the
leak test on all three games and the plot test); the smoke check (75889)
passed on TC1; every part's `sacct`, logs, `run_state.json` and locks
checked and posted; the final-check CSV checked against the logs; every
figure opened and checked; every number in the report comes from
`results/issue18/tables.md` / `report.json`, generated from the runs.

- 2026-12-16: the user chose to keep `~/.evo_harness_env` on TC1 (mode 600)
  until #15 is finished, since #15 still needs it; delete it then. No job
  running.
