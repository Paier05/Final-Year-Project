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

### 2026-12-17 00:25 — Fix D implemented (step 1)

- The 20-cell change in v2's seed 2 is the player's RESET (the region goes
  back to empty). So restarts are reported apart from actions, as planned.
- **D1** (`evolve/frame_evidence.py`): `build(..., dependence, sentence)`;
  `region_dependence()` reads, for each regular region, the per-step rows
  the region detection already made (its changed cells inside the box) and
  the trajectory's game overs (`state == GAME_OVER`), harness restarts
  (`auto_reset_frame`), player RESETs and the clear (Fix B's clear step);
  fills use `clear_block.filled()`, the count Fix B's block uses (factored
  out of `clear_block.facts`, same numbers). `dependence_lines()` renders
  under the region's line (4-space indent, "- "):
  - "does not depend on the action: changed by K cells after every
    screen-changing click (N of N), on all C cells where a click changed
    the screen; the amount was the same whatever cell was clicked; the
    clicks that changed nothing on screen (M) did not change it either" — or,
    when not uniform, "depends on the action: … by action: …" and a
    "by clicked cell:" line with each cell's amounts;
  - "on restarts: after <restart> xN: K cells";
  - "at each of the N game overs: X / T differ from the start; after each of
    the N restarts (…): Y / T" (a spread "X / T at a, …" when they differ);
  - "at the clear (seed S): X / T differ from the start, on the frame before
    the clearing action".
  D1c's sentence follows the regular regions (before "- rare:"), only when
  there is one. Without the flags the frame evidence is #20's, byte for
  byte (checked on #20's saved round-3 text).
- Wording caught on the way: the no-change clause first read "the N clicks
  that changed nothing"; ft09's leak scanner flags "<32> clicks" (the
  budget), so for that one value of N a measured count would read as a game
  fact. The count now follows the noun. My code comment explaining this
  quoted the phrase and failed the leak test on `frame_evidence.py`'s
  source (the whole suite stopped there); reworded.
- **D2** (`evolve/fix_d.py`, new):
  - D2a `harness_section()`: an item not in the seed v0 keeps its place with
    the pointer `(shown below, under "Written by earlier Meta LLM rounds")`;
    its text follows under the header after SKILLS, in the same order
    (prompt key, `--- step N ---`, skill source). Nothing new → #20's text.
  - D2b: `evolve/prompts/fix_d_review.md` (and D1c's
    `fix_d_regions.md`), both taken from the issue body by script, so byte
    for byte the issue's text; appended after C1's paragraph (blank line
    between); the reply format gets one line,
    ` "claims_review": [{"claim": …, "decision": "keep" | "fix" | "delete", "fact": …}],`.
  - D2c `review()`, inside the Propose stage: the reply's fix/delete claims
    are looked for (spaces normalised, substring) in the parent and in the
    child = parent + the reply's edits (and the rule edits) applied before
    Validate. Any left → one retry through the existing feedback channel
    ("FEEDBACK ON YOUR PREVIOUS ATTEMPT THIS ROUND"), listing them; the
    retry's reply replaces the first (it is the Meta LLM's revised
    proposal); still left (and not re-marked keep) → `stale_claim_kept`.
    One retry per round. If the retry cannot be parsed, the first reply
    goes on. A reply with no field (or not a list) → `no_claims_review`.
    Both are written to `rejected_edits.jsonl` (types that match no edit
    type, so the repeat check ignores them) from attempts.json's `fix_d`
    record. The archive gets a per-round `fix_d` record; the Meta tokens
    count both replies.
  - Choice: the D2c retry is a second Meta call inside the same Propose
    attempt, not a new attempt in attempts.json. A new attempt would use up
    the round's one validation retry and, if the retry's edits all failed,
    lose the first reply's valid edits: D2c must drop nothing.
- **`--start-harness DIR`** (`evolve_run.py`): copies the harness in as v0 of
  a new run (manifest edit `source: start-harness`, CHANGELOG says so); on
  resume it must equal the run's v0. Run B's harness copied to
  `baselines/issue16_ft09_v4` (runs/ is not uploaded to TC1).
- `config_evolve_22.yaml` = #20's + `fix_d` (all four on).
- Smoke (`evolve/smoke.py`, `_issue22_checks`): D1 + D1c in round 1's input
  (and on #20's round-3 episodes from the fixture, which have the region),
  D2b in the system prompt, the D2a header with Run B's start harness as the
  parent, and **one real Meta call** on that input whose claims_review must
  parse (D2c run on it without the retry).
- Test data: `scorer/fixtures22/ft09-v6c.tgz` (1.9 MB, #20's run rounds 0–5
  + round 3's report, `analysis/issue22_fixtures.py`).
- **Tests `scorer/tests22.py`** (all pass, ~1.5 min): config; Fix D off =
  #20's inputs byte for byte (3 inputs); #20's round 3 rebuilt with config
  20 equals the saved analysis.json and is 48,640 chars as #20 sent; D1 on
  #20's v2–v5: one regular region rows 63-63 cols 0-63 = Fix B's bar box,
  "does not depend on the action" (2 cells), game-over and restart counts
  equal to Fix B's count done independently (v2 25 game overs all 64/64,
  26 restarts all 0/64; v3 29/31; v4 28/31; v5 28/30); #16's round 5: seed
  5's clear 6 / 64 = Fix B's block; vc33: its regular region (rows 0-63,
  the pooled region that holds row 0) gets well-formed lines; D1's code has
  no row number or game name; synthetic: no regular region → no lines, no
  sentence, #20's text; a region changed by 1 or 3 cells by clicked cell →
  "depends on the action" + "by clicked cell: (1,1) x3: 1 cell; (3,5) x2: 3
  cells"; D2a on #20's v3 (strategy and the Meta skill under the header,
  system/format/v0 skills/steps in place, v0 → no header); D2b texts
  verbatim, once, after C1's, same bytes for all inputs, system prompt =
  #20's + paragraph + one format line; D2c (8 cases incl. the issue's three,
  a retry that fixes it, the retry already used, an unparseable retry, a
  misquote); determinism; leaks (fixed texts, fix_d.py, D1 lines have no
  role/colour words, the Fix D inputs have no scanner match #20's input of
  the same round does not have); through the loop from #20's v2 via
  `--start-harness`: 3 Meta calls (round 1, its retry, round 2),
  stale_claim_kept then no_claims_review in the store, the edit passed,
  round 2 gated, the smoke check's three Fix D checks pass.
- Leak scan note: #16's round-5 input (with or without Fix D) has one
  scanner match, "32 clicks", in a #16 Meta LLM rationale in the history
  section — loop output already in #17's and #20's inputs. The test checks
  that Fix D adds no match.
- vc33 note: the frame evidence pools all changed cells, so vc33's "regular"
  region is rows 0-27 or 0-63 (the step bar on row 0 together with the
  columns below it, see `evolve/frame_diff.py`'s docstring), not row 0
  alone. D1 reports on that region as found ("the amount varied …").
  Re-detecting regions is outside the issue ("reuses the region detection
  already there").

## Open questions / risks

- D2a marks everything not in v0, as the issue says. A skill promoted by
  the rules from the player's own helper is not Meta LLM text, but it would
  sit under the "Written by earlier Meta LLM rounds" header too.

## Summary (fill in at the end)
