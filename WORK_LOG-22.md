# Work Log — Issue #22: Evolve-harness v7 on ft09: Fix D — measure what the every-step region depends on, and mark the harness's own old claims as unverified

**Issue:** https://github.com/Paier05/Final-Year-Project/issues/22
**Branch:** `experiment/22-evo-harness-v7-ft09-fix-d`
**Started:** 2026-12-16 23:57

## Understanding the issue

#20 (Fix B + Fix C) made the Meta LLM rank measured facts above the
player's notes, but the wrong goal came back from the measured facts
themselves: part B of the frame evidence says the row-63 region "changed on
742 of 742 steps that changed anything", and the Meta LLM read "the region
that changes on every click" as the goal ("The goal is to fill the progress
bar on row 63", in every accepted strategy prompt v2–v5). It is the click
budget. And once written into the harness, the Meta LLM treated its own
earlier text as established (v3: `GAME MECHANICS (ESTABLISHED)`).

Fix D, deterministic, no model call, no game knowledge, every round:

- **D1** (frame evidence part B): for each `regular` region, measured lines
  under its line: what the change depends on (which actions, how many cells
  per step, whether that amount differed by action or by clicked cell), its
  fill (cells differing from the episode's first frame) at every game over
  and after every restart, and at clears (Fix B's count). **D1c**: one fixed
  generic sentence (`evolve/prompts/fix_d_regions.md`) after them, only when
  there is a regular region.
- **D2a**: in CURRENT HARNESS, text not in v0 is shown under
  `### Written by earlier Meta LLM rounds (unverified guesses, not measured)`.
- **D2b**: a fixed claims-review paragraph (`evolve/prompts/fix_d_review.md`)
  after C1's in the Meta system prompt; the reply gets a `claims_review`
  field (one line in the reply format).
- **D2c**: after Propose, a claim marked fix/delete whose quoted text is still
  in the child → one retry message; still there → `stale_claim_kept` in
  `rejected_edits.jsonl`. No edit is dropped. A missing field →
  `no_claims_review`.

Then: step 2 (post D1 lines on #20's round-3 and #16's round-5 inputs, the
full rebuilt #20 round-3 input, the two texts; ask the owner about Run B
from #16's v4; **wait**), smoke, the offline replay test (C vs D on two
inputs, 30 calls each, hand review), Run A (v0) and Run B (#16's v4) live.

Assumptions and choices (to be shown to the owner at step 2):

- **Which regions get D1.** The issue says "each `regular` region (one that
  changes on every step that changes anything)". The frame evidence calls a
  region regular at >= 50 % of changing steps; D1 uses exactly the regions
  part B prints as `regular`, so the lines always sit under a printed line.
  The share is in that line, so a 60 % region is not presented as every-step.
- **What "the action" is.** The dependence line is about the player's game
  actions (ACTION1–7, clicks per clicked cell), on steps that changed the
  screen. A player RESET and the harness's restart after a game over are
  restarts: they are reported by the fill line, and their own change of the
  region on a separate line, not mixed into "the amount per action".
- **Base for D2a.** "Not in v0" is compared with the seed v0
  (`evolve/seed_v0.py` with the config's `v0_drop_prompts`), not the run's
  own v0: Run B's v0 is #16's v4, whose Meta-written text must be marked
  (the issue §7). For Run A the two are the same harness (checked).
- **D2a granularity**: a whole prompt, step or skill (source with its
  docstring). Every non-v0 item in #16's and #20's runs is a new prompt or
  skill; no v0 prompt or step was ever edited.
- Untracked files unrelated to this issue (`.vscode/`, `experiments/`) were
  there before, as at the start of #15–#20. Left untouched.

## Plan

1. Branch, this log.
2. D1 in `evolve/frame_evidence.py` (+ a shared fill helper in
   `evolve/clear_block.py`), D1c text file; flags through Analyze.
3. `evolve/fix_d.py`: flags, the two texts, D2a section, claims-review
   parsing, the D2c check and retry, store entries; Propose and the loop.
4. `--start-harness` in `evolve_run.py` (Run B).
5. `config_evolve_22.yaml` (20's + `fix_d`), tests `scorer/tests22.py` on
   #20's run (new fixture) and #16's (fixtures17), all earlier tests passing.
6. Step 2: D1 lines, rebuilt #20 round-3 input, the texts; ask about Run B; wait.
7. After the answer: TC1, smoke, replay job, tables, live runs, report.

## Progress log

### 2026-12-16 23:57 — Preconditions, branch, reading

- What I did: `git remote -v` (Paier05/Final-Year-Project), `gh auth status`
  (Paier05, repo scope), `git fetch`; #20's branch is at origin's c56b2db.
  Read the issue (no comments), the workflow file, `WORK_LOG-20.md`, and
  the frame-evidence, clear-block, Fix C, Analyze, Propose, loop, rejected
  store, edits and `evolve_run.py` code.
- Found:
  - #20's round-3 report (parent v2): part B's regular region is
    `rows 63-63, cols 0-63`, 916 of 916 changing steps. Measured by hand on
    v2's 5 episodes: every click that changed the screen changed it by 2
    cells (890 clicks), on every clicked cell; the one exception is a step
    of 20 cells in seed 2 (to check: a RESET?). 64 / 64 differ from the
    first frame at every one of the 25 game overs, 0 / 64 after every
    restart.
  - The 916 changing steps include the harness's restart steps (the bar
    returns to empty: 64 cells), so the dependence line has to keep
    restarts apart from actions.
  - Every non-v0 item in #16's and #20's harnesses is a new prompt or a new
    skill (some rule-promoted: #20's v1 `tile_color`, `find_blocks`).
  - `runs/` is not in git, so `tc1.py upload` does not carry #20's run:
    the tests and the replay job need a fixture of it, as #17 made for #16.
- Next: implement D1, D2.

## Open questions / risks

- D2a marks everything not in v0, as the issue says. A skill promoted by
  the rules from the player's own helper is not Meta LLM text, but it would
  sit under the "Written by earlier Meta LLM rounds" header too.

## Summary (fill in at the end)
