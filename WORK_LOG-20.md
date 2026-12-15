# Work Log — Issue #20: Evolve-harness v6 on ft09: Fix C — make the Meta LLM trust measured facts over the player's notes

**Issue:** https://github.com/Paier05/Final-Year-Project/issues/20
**Branch:** `experiment/20-evo-harness-v6-ft09-fix-c`
**Started:** 2026-12-16 00:29

## Understanding the issue

#17 (Fix B) gave the Meta LLM a measured "How the clear happened" block for
each cleared episode, but the player's notes still sit next to the measured
facts with nothing saying which to believe when they disagree. In #16 the
Meta LLM trusted stale notes ("bar at 58/64") and built a goal and a
game-over rule on them. #17 had no clears, so Fix B never acted.

Fix C, following Park & Choi (arXiv 2607.25152: an evaluator that reads only
the agent's own account is fooled; grounding it in the real state fixes it,
and the *source* of the information matters more than its amount):

- **C1**: one fixed paragraph in the Meta LLM system prompt: measured facts
  (Fix B block, frame evidence, scores, action records) are computed from the
  game; player notes are the player's beliefs; when they disagree, trust the
  measured fact; do not turn a note into a goal, rule or skill unless the
  measured facts support it. Stored once (`evolve/prompts/precedence.md`),
  loaded verbatim, same bytes every round.
- **C2**: per episode, a `### Measured facts (from game data)` section (Fix B
  block if any, then the frame evidence) before a `### Player notes
  (unverified, written by the player)` section (final notes verbatim). Fixed
  label strings; no notes -> no notes header.
- **C3** (off by default; the owner decides at step 2): in Validate, an edit
  that adds a game goal or rule must cite a measured fact (episode + step, or
  a frame-evidence line); otherwise dropped as `uncited_claim` and logged in
  `rejected_edits.jsonl`. The check only verifies that the citation exists.

Everything else as #17 (ft09 Level 1, 5 rounds, seeds 1–5, same budgets,
gate, rules, scorer, v0, Fix B on). Plus an **offline replay test** before
the live run: #16's round-5 Meta input under A (#16, no fix), B (#17, Fix B)
and C (Fix B + Fix C), 10 Meta LLM calls each, outputs labelled with the
existing fact-check labels, a 3 × 3 table.

Assumptions and choices (to be shown to the owner at step 2):

- **Model.** #17's actual run used `Qwen/Qwen3.8-27B-FP8` for both roles
  (flash was down; `runs/ft09-v5/run_state.json`). `config_evolve_20.yaml`
  pins 27B for both roles with **no fallback**, so a backend outage stops the
  job instead of switching models (the issue: do not switch without approval).
- **Run directory.** The issue names `runs/ft09-v6`, but #18 already used
  that name (`runs/ft09-v6` locally, from #18's 10-round run). To not
  overwrite it, this run uses **`runs/ft09-v6c`**; results in
  `results/issue20/`; on TC1 the code goes to `~/evo-harness-20`.
- **Base branch.** Stacked on #17's branch (`experiment/17-evo-harness-v5-ft09-tc1`,
  9f5ec50), as the issue says; #17 has no PR yet.
- Untracked files unrelated to this issue (`.vscode/`, `experiments/`,
  `results/round*_ls20.log`, `results/run_info.json`, `runs/`) were there
  before, as at the start of #15–#18. Left untouched.

## Plan

1. Branch, this log.
2. C1: `evolve/prompts/precedence.md` + the Meta system prompt (flag
   `fix_c.precedence`).
3. C2: Analyze builds per-episode sections (measured facts, then notes) for
   the parent's episodes and the latest rejected child's; Propose places them
   after the FRAME EVIDENCE section; the notes and the Fix B block leave the
   analysis JSON (flag `fix_c.labels`). The frame-evidence section itself
   stays byte-identical.
4. C3 behind `fix_c.cite_check` (default false): a cite check in Validate,
   after the fact-check, using the fact-check's existing claim extraction to
   tell which edits state a goal or rule (no new model call), a drop reason
   `uncited_claim` in `rejected_edits.jsonl`, one line in the Meta prompt when on.
5. `config_evolve_20.yaml` (17's + `fix_c`, 27B pinned), tests
   `scorer/tests20.py` (the issue's list), all #17 tests still passing.
6. Step 2 of the issue: the Fix C Meta input from #16's round-5 data (no new
   play), posted with the precedence text; ask the owner about C3; **wait**.
7. After the answer: TC1 (MyTCinfo, upload to `~/evo-harness-20`, env),
   smoke check, offline replay job, 3 × 3 table, wait for "continue", live
   run parts, final report.

## Progress log

### 2026-12-16 00:29 — Preconditions, branch, reading

- What I did: `git remote -v` (Paier05/Final-Year-Project), `gh auth status`
  (Paier05, repo scope), read the issue (no comments), the workflow file,
  `WORK_LOG-17.md`, and the Analyze / frame-evidence / Propose / Validate /
  fact-check / rejected-store code and #17's saved round-5 Meta input.
- Result / what I found:
  - In #17's Meta input the per-episode notes and the Fix B block are keys of
    each episode in the **analysis JSON**, and the frame evidence is **one
    shared text section after the JSON** (parts A–C; part A has one entry
    per seed, parts B–C pool all episodes). So "measured facts (block, then
    frame evidence) before the notes, per episode" cannot be done by
    relabelling alone: the notes have to move after the frame evidence.
  - Chosen layout (C2): a new section after FRAME EVIDENCE, one entry per
    episode: `## <version> seed <s>`, then `### Measured facts (from game
    data)` = the Fix B block (if any) + that seed's part-A frame-evidence
    lines (verbatim, the same lines as in the shared section), then `###
    Player notes (unverified, written by the player)` = the notes verbatim
    (#17's 800-char cut). The two keys leave the JSON; the JSON otherwise and
    the FRAME EVIDENCE section are unchanged. Parts B–C stay only in the
    shared section (they pool the episodes).
  - The latest rejected child's episodes are in the JSON too (with notes),
    but #17 computed no frame evidence for them. For their measured facts the
    part-A lines are computed the same way from their own frames (with Fix
    B's clear handling) — new measured lines in the input, to show the owner.
  - C3 needs to know which edits "add a game goal or rule" without a new
    model call: the fact-check already extracts each edit's claims with a
    kind (`goal_requirement`, `move`, `colour_role`, ...). C3 reads those.
- Next: implement C1–C3 and the tests.

## Open questions / risks

- (step 2) Whether to turn C3 on: the owner's decision.

## Summary (fill in at the end)
