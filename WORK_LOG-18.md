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

## Open questions / risks

- Both model backends are down at the start (2026-12-08 21:30).
- ls20 under #16's rules is a different v0 and score text from #14's, so
  ls20's rounds are not comparable with #14's (the issue already notes this
  for the #16 setting).

## Summary (fill in at the end)
