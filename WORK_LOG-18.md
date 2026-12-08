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

## Open questions / risks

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
