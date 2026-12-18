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

### 2026-12-17 00:24 — Fix D implemented (step 1)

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
- Full suite `python -m evolve.selftest`: **476 checks pass, 0 fail**
  (4 min 48 s; #20's last count was 399). Then a stub end-to-end test of the
  replay script was added to tests22 (74 checks, all pass).

### 2026-12-17 00:29 — Step 2 posted; waiting for the owner on Run B

- `analysis/issue22_step2.py` (fixtures only, no play) →
  `results/issue22/`: the four replay inputs, `meta_input_<input>_<C|D>.txt`
  (input 1 = #16's round 5, C 53,297 chars = #20's saved file byte for byte,
  D 55,014; input 2 = #20's round 3, C 48,670 incl. headers = 48,640 as #20
  sent, D 50,272) and `step2.json` (D1 lines, texts, D2a items, SHA-1s).
- D1 on #20's round 3: "changed by 2 cells after every screen-changing click
  (890 of 890), on all 18 cells …", restarts 64 cells (harness) / 20 (one
  RESET), "at each of the 25 game overs: 64 / 64 …; after each of the 26
  restarts …: 0 / 64". #16's round 5 adds "at the clear (seed 5): 6 / 64".
- Read the rebuilt #20 round-3 input by eye: the reply-format line in EDIT
  FORMAT, the D2b paragraph right after C1's, pointers for `strategy` and
  `find_clickable_blocks`, the header after SKILLS with both texts.
- `analysis/issue22_replay.py` and `cluster/job_replay22.sh` written for
  step 5 (local work only). Its automatic counts are rough, like #20's:
  on #20's 30 replay outputs the "region as a goal" rule also fires on
  negated goal sentences, and "200-action budget" near "bar" read as a
  counter until the rule excluded the harness's action budget. The hand
  review decides, as in #20.
- Commits `dd2bc64` (Fix D), `4eb8ab1` (--start-harness), `d428763`
  (tests, smoke), `e993664` (config, jobs, replay script), `17f9ce7`
  (step-2 data); branch pushed. Secret scan of both comments: clean.
- Posted: summary with D1 lines, the two texts, D2a items, my six choices
  and the Run B question (comment 7777969305); the full rebuilt #20
  round-3 input, collapsed, `~~~~` fences (it contains ```) (comment
  7777970327). **Waiting for the owner's answer on Run B** before any
  cluster work.
- The user gave the cluster login and the model URL/key in chat with the
  start request. Not used before the owner's answer; stored nowhere.

### 2026-12-17 00:32 — The owner confirmed Run B; step 3 blocked on the VPN

- **The user (owner) answered in chat: yes, run A and B.** Run B starts
  from #16's v4 (`--start-harness baselines/issue16_ft09_v4`,
  `runs/ft09-v7d-from16v4`).
- Model URL and key given in chat = the local `.env` (compared without
  printing). Local preflight with config 22: `Qwen/Qwen3.8-27B-FP8` OK for
  player and Meta.
- Upload tree rebuilt locally the way `tc1.py upload` builds it (HEAD
  f16d42b, without results/, Documentation_Generated/, data/, plus the
  three games); full suite running in it.
- TC1 (10.96.189.11): **SSH connection timed out** (WinError 10060). In
  #16–#20 this meant the NTU VPN was off. Told the user; nothing sent to
  the cluster yet.
- Correction: the two headings above first carried guessed times (00:45,
  ~01:00); the commits and the comment's timestamp say 00:28–00:29 for
  step 2, so the headings now say 00:29 and 00:32.

### 2026-12-17 00:35 — VPN up (the user: "continue run it"); step 3

- TC1 reachable. `MyTCinfo`: QoS `normal`, cpu=20, gpu=1, mem=64G,
  MaxSubmit 2, MaxWall 6 h, partition `UGGPU-TC1`; no jobs of mine;
  `~/evo-harness`, `-16`, `-17`, `-18`, `-20` there (79, 46, 41, 134,
  34 MB), not touched; `~/.evo_harness_env` mode 600 (kept from #20);
  conda env `evo-harness` there.
- Full suite in the local copy of the upload tree (HEAD f16d42b): **478
  checks pass, 0 fail** (no results/, no runs/ needed).
- `tc1.py upload` (TC1_REMOTE_DIR=evo-harness-22): commit `281f7f7` →
  `~/evo-harness-22`; `file cluster/*.sh` all plain shell; both fixtures'
  SHA-1 equal to local; `put-env` rewrote `~/.evo_harness_env` (mode 600,
  same values, shared with #15). Comment 7778261470.

### 2026-12-17 00:48 — Smoke passed (job 76406); replay test submitted (job 76409)

- Job 76406: `COMPLETED` 0:0, 00:38–00:47 (9 min 7 s), TC1N06, MaxRSS
  235 MB, stderr empty. Suite on the node: all passed. Preflight all PASS,
  including #22's three: D1 (the smoke's episodes clicked nothing that
  changed the screen: no regular region, no lines, no sentence — as
  specified; on #20's round-3 episodes from the fixture, rebuilt on the
  node, the region and its line are there), D2a + D2b (paragraph once after
  C1's, format line; v0 parent → no header; Run B's start harness → header
  over `game_hints`, `auto_solve`, `find_interactive_blocks`), and one real
  Meta reply: claims_review parsed, 5 claims, all delete, 5/5 quoted
  exactly from the parent, 0 left in the child (4 edits). #16–#20's run
  directories: 0 files changed. Fetched `logs/` and the smoke run.
- Read the real reply: the smoke's input pairs #16's v4 harness with the
  smoke's own no-change episodes ("60 clicks … 0 screen changes"), so the
  Meta deleted every v4 claim, true ones too ("toggles their color").
  D2b makes it delete what the shown evidence does not support; in Run B
  the evidence is v4's own episodes. Logged as a risk.
- **Replay test: job 76409** (`sbatch cluster/job_replay22.sh`), pending at
  submission. Comment 7778694055. One check after ~25 min (local timer).

### 2026-12-17 00:56 — The user: "continue"

- Read as the issue's step-5 go-ahead for the live runs (the word the issue
  waits for), given before the replay tables exist; as in #20, where the
  owner's "run" was taken as that go-ahead. The tables are still made and
  posted; the hand review is done while the runs play.
- TC1 allows 2 submitted jobs: the replay job holds one, so Run A and
  Run B are submitted together when it ends.
- Job 76409 RUNNING since 00:53 on TC1N04; on the node the four inputs
  rebuilt and hashed to the step-2 files (1C 53,267, 1D 54,984, 2C
  48,640, 2D 50,242 chars, without the `===` headers).

### 2026-12-17 01:19 — Replay job cancelled (too slow), runs submitted (76410, 76411)

- 01:18 check of job 76409: 24 outputs printed in 25 min; Meta calls took
  60–370 s each (#20's replay: ~30 s); calls failing with HTTP 524 (the
  endpoint's proxy timing out) after the client's 2 retries. At that rate
  it would not finish inside its 2-hour limit, and it held one of the two
  job slots the runs need.
- Checked what a 524 does in a live run: `ModelClient` retries 5xx twice;
  a player call that still fails ends that turn's model calls (the turn
  takes no action, the episode goes on: `evolve/action_loop.py`); a Meta
  call that still fails propagates out of Propose and stops the run as
  `failed` (resumable with `--resume`, not resubmitted automatically).
- Decision: `scancel 76409` (26 min; 33 of 120 outputs saved, 6 calls had
  failed); **Run A job 76410** (`RUN=A`, v0, `runs/ft09-v7d`) and **Run B
  job 76411** (`RUN=B`, `--start-harness baselines/issue16_ft09_v4`,
  `runs/ft09-v7d-from16v4`) submitted at 01:19 from commit 281f7f7, both
  pending. Fetched the 33 outputs; the replay resumes **locally** (same
  script, model, settings; inputs rebuilt from the fixtures and
  hash-checked; 3 workers instead of 5; the failed and missing ones are
  requested again). This deviates from "submit the replay as its own job"
  in where the remaining calls run, not in what they measure. Comment
  7779461037.

### 2026-12-17 01:30 — Both runs started; hand review under way

- Jobs 76410 (Run A, TC1N04) and 76411 (Run B, TC1N06) RUNNING since
  01:19:43; both preflights OK (27B both roles); Run B logged "v0 copied
  from baselines/issue16_ft09_v4 (--start-harness)"; config hash
  663d3595 for both; round 0 evaluating v0, 5 seeds each; stderr empty.
  Next check: when part 1 ends (time guard pauses by 5 h 40 min, ~07:00).
- Replay: 33 outputs from the cluster read by hand so far (1C 1–10,
  1D 5/6/7/9/10, 2C 1–8/10, 2D 2–10), judgments with quotes in
  `analysis/issue22_review.py`. First reading, input 2: C removed the
  "fill the progress bar" line in 6 of 9 outputs, D in 8 of 9 (D marked
  it fix in 8, keep in 1); but both put another wrong goal in its place
  (all 8 blocks cyan, click each block once) and D often reads the game
  over as coming after 8 clicks (5 of 9). Input 1: the bar goal stays
  common in both (C 8/10, D 3/5 so far); D states "full bar = game over"
  more often (C 2/10, D 3/5). Small numbers; the remaining calls run
  locally.

### 2026-12-17 11:27 — Part 1 checked (asked by the user): both runs paused, far behind

- The previous session ended at some point after 01:31; its two local
  background tasks (the local replay, a wait loop) were stopped with it.
  36 of 120 replay outputs are saved (33 from the cluster + 3 local). The
  replay resumes where it stopped.
- Job 76410 (Run A): `COMPLETED` 0:0, 01:19–06:07 (4 h 48 min), TC1N04,
  seff CPU 0.04 %, 151 MB. `paused` round 2 evaluate, no seeds done: v2
  written, the time guard would not start its episodes (longest so far
  148 min x 1.5 > 52 min left). v0 0.35 → v1 0.55 accepted; 0/10 clears;
  all on the action budget; game overs v0 0,1,0,0,0 / v1 1,1,0,1,1.
- Job 76411 (Run B): `COMPLETED` 0:0, 01:19–06:59 (5 h 40 min), TC1N06,
  seff CPU 0.01 %, 140 MB. `paused` at the stop time, round 1 evaluate,
  v1 seeds 2–5 done (seed 1 cut off, replayed on resume). v0 (#16's v4)
  0.75 on all five, 0 clears, 3–5 game overs each. v1 so far 0, 0.25, 0, 0,
  all four on the **token cap** at 58–82 actions (~165 turns each).
- Endpoint: episodes took 56 min – 3 h 50 min; HTTP 524 on 9 (A) and 16
  (B) player calls after retries (those turns took no action). No Meta
  call failed.
- Fix D in the rounds so far:
  - D1 lines in every input as expected (Run A round 2: 238/238, "changed
    by 2 cells after every screen-changing click (234 of 234), on all 9
    cells…", 4 game overs 64/64, 4 restarts 0/64; Run B round 1: 23 game
    overs, 24 restarts).
  - Run A round 1 (parent v0, no header): the Meta still filled
    claims_review, with lines of the player's notes, and kept "WIN = 64/64
    lime". The bar goal it then wrote into a system-prompt edit (attempt 2)
    was **dropped by the fact-check** ("contradicted by the game"). v1
    (`find_toggle_blocks`) and v2 (a `strategy` prompt of correct
    mechanics, step 4 edit) contain no goal line about the bar.
  - Run B round 1: claims review on v4's `game_hints`: keep, keep, fix
    (the hedged goal line); the "fact" for the fix is a player note. v1's
    `game_hints`: "The goal is to make the bottom-right 3x3 grid … match the
    top-left 3x3 grid" and "Do NOT … use `auto_solve` (which is useless)", a
    new skill `match_pattern`. The bar goal is gone, a note-based goal took
    its place, and v1's episodes collapsed on the token cap. This is the
    risk the smoke check showed.
  - D2c: 0 retries, 0 stale_claim_kept, 0 no_claims_review in both runs.
- Correction found while writing the comment: #16's v4 itself cleared 1 of
  5 (seed 5, 0.80) in #16; the issue's "#16's v4 cleared 4 times" counts
  #16's whole run (v1 2, v3 1, v4 1), and my Run B question repeated it.
  Said so in the comment.
- **My error**: in this check I read `run_state.json` with `python3 -c` on
  the head node, against the cluster rule (no Python on the head node). It
  only read a file; from now on only `cat`/`grep` there.
- Fetched both runs and `logs/`. Progress comment 7794016499. Not
  resubmitted: the issue resumes on "continue".

### 2026-12-17 11:38 — Part 2 submitted (the user: "continue")

- Both runs `paused`, no lock files (checked with grep on the head node).
  **Run A job 76416**, **Run B job 76417** (`sbatch --export=ALL,RUN=A|B
  … cluster/job_api22.sh`, commit 281f7f7), pending at submission.
  Comment 7794189405.
- Local replay resumed with 2 workers (was 3) to keep the load on the
  slow endpoint down; 36 of 120 saved.

### 2026-12-17 11:48 — Run B's part 2 paused at once (time-guard deadlock); fixed, resubmitted (76418)

- 11:48 check: Run A job 76416 RUNNING (TC1N01), resumed at round 2 (v2
  episodes), preflight OK. **Run B job 76417 `COMPLETED` in 6 s**: "time
  guard: not starting the episodes of v1 (seeds [1]): it needs about 346
  min (longest episode so far 231 min x 1.5), 340 min left". The longest
  episode (231 min, a token-cap episode of v1 on the slow endpoint) times
  the config's factor exceeds a whole job's time before its stop time: no
  part could ever start it. Run state unchanged (`paused`, round 1,
  seeds 2–5 done; seed 1's cut-off files kept in partial/). The resume
  check of the start harness passed ("v0 is the harness in
  baselines/issue16_ft09_v4 (checked on resume)").
- The factor sits in the config, and the config hash (the whole config) is
  the run's identity: changing it there would make every resume refuse.
  Fix (commit 51783a4): `EVO_GUARD_FACTOR` in the environment overrides the
  factor for one job, recorded in run_state's notes; the config and hash
  stay. Checked locally with two stub runs (note written, hashes equal).
- Uploaded 51783a4 (only `evolve_run.py` changed; Run A's process had it
  loaded already, every other file byte-identical). **Run B part 2 = job
  76418** (`--export=ALL,RUN=B,EVO_GUARD_FACTOR=1.2`): episodes up to
  283 min can start. Run A keeps 1.5 (its longest is 148 min); it gets the
  same override if it reaches the same limit.

### 2026-12-17 12:23 — Local background tasks stopped (low memory)

- Claude Code stopped the local replay, the 17:38 cluster-check timer and
  the replay wait loop: the machine was critically low on memory. 67 of
  120 replay outputs saved (resumable); the cluster jobs were not affected.

### 2026-12-17 20:51 — Part 2 checked (asked by the user): Run A's v3 cleared 2 of 5

- Both `COMPLETED` 0:0, both `paused` early by the time guard, no lock
  files (grep only on the head node). Fetched both runs and `logs/`.
  Progress comment 7806586665.
- **Run A** job 76416 (11:38–15:31): v2 0.60 accepted (tie, cheaper);
  **v3 0.85 accepted, cleared seeds 1 and 3** (170 / 133 actions), the
  first clears in #20's and #22's runs. Paused at round 4 evaluate (v4
  written: v3 + skill `plan_next_clicks`, whose "mixed colours avoid game
  over" idea is false; fact-check: 4 unverifiable).
  - Screen-changing clicks per version (frame_steps.csv): v0 10 %, v1 24 %,
    v2 47 %, v3 98 %. The round-3 claims review marked the
    `find_toggle_blocks` claim **fix**; the first reply left it unchanged,
    D2c retried, the retry filtered the skill to the 8 inner tiles.
  - Bar goal: the fact-check dropped "The goal is to fill the bar on row
    63 completely with lime (11)" (second time), but the step-4 edit
    "Check the bar state on row 63 to see if it is fully lime (11)" passed
    with 0 claims extracted. v3's player notes name the bar as the goal,
    in the clearing episodes too: the clears look like patterns reached
    while clicking toward the bar.
- **Run B** job 76418 (11:49–15:04, factor 1.2): v1 seed 1 0.25 on the
  token cap; v1 0.10 **rejected**, parent stays v0. Round 2: the repeat
  check dropped v1's `game_hints` again (similarity 1.00), the
  `match_pattern` edit was dropped (no such skill in v0); v2 = v0 minus
  `bfs_to_target`. Paused at round 2 evaluate.
  - **Claims review gap**: round 2's review quoted 5 claims, all from the
    rejected v1's diff (shown under "rejected since v0"), none in the
    parent. v0's "Goal: Likely to toggle all blocks to a specific color or
    fill the progress bar." was not reviewed and is still in v2. D2c does
    not check that a quoted claim is in the parent. Asked the owner whether
    to add that; nothing changed, resume unchanged without an answer.
- 524 failures this part: Run A 3, Run B 2 (part 1: 9, 16).
- Next on "continue": resubmit A (factor 1.5) and B (`EVO_GUARD_FACTOR=1.2`).

### 2026-12-17 20:58 — Part 3 submitted (the user: "just continue to finish first")

- The owner: finish both runs with D2c as specified and look at the
  review gap afterwards. No changes (commit 51783a4, config 663d3595).
- Both `paused`, no lock files before submission. **Run A job 76434**
  (TC1N05): resumed round 4, evaluating v4. **Run B job 76435** (TC1N06,
  `EVO_GUARD_FACTOR=1.2`): resumed round 2, evaluating v2. Preflights OK.
  Stop by about 02:38. Comment 7806689229.
- To do at the end: measure the gap offline for every round of both runs
  (quoted claims not in the parent; parent claims never reviewed).

### 2026-12-18 16:31 — Part 3 checked (asked by the user): Run A finished, Run B paused at round 3

- Both `COMPLETED` 0:0, no lock files, 0 failed model calls. Fetched both
  runs and `logs/`. Comment 7835056337.
- **Run A** job 76434 (20:58–23:30): **finished**, 11.20 h over 3 parts.
  v4 0.85 accepted (cheaper; seeds 2 and 4 cleared in 10 actions with the
  same toggles: "first 6 blocks" of `find_toggle_blocks()`, whose order is
  fixed). Round 5's review quoted 2 player-note lines not in v4 ("GAME
  OVER when ALL 8 blocks are same color" keep; bar goal "fix" to "clears
  at 18/64 lime (9 toggles)"); v5's strategy states both (false, passed as
  unverifiable). **v5 0.95 with 4 clears, rejected**: worst-episode drop
  +0.1009 > 0.1. Final parent v4 (0.85). Clears: v3 2, v4 2, v5 4 = 8/30.
- **Run B** job 76435 (20:58–23:19, factor 1.2): v2 0.75 rejected (not
  cheaper). Round 3: attempt 1 all 3 edits repeats (dropped), review
  again quoted the rejected v1; attempt 2 reviewed v0's hedged bar goal
  as **fix** → `game_hints` "fill the progress bar or match a pattern" +
  skill `fill_progress` (clicks the 8 tiles in a fixed order to fill the
  bar). Paused at round 3 evaluate (277 > 199 min left).
- Next on "continue": resubmit Run B only (`EVO_GUARD_FACTOR=1.2`).

### 2026-12-18 16:45 — Part 4 submitted, Run B only (the user: "continue")

- Run B `paused`, no lock file. **Job 76447** (TC1N02,
  `EVO_GUARD_FACTOR=1.2`): resumed round 3, evaluating v3. Preflight OK.
  Stops by about 22:25. Comment 7835341656. One TC1 slot free.

### 2026-12-18 22:30 — Part 4 checked (asked by the user): Run B finished; both runs done

- Job 76447 `COMPLETED` 0:0, 16:45–18:01; `finished`, "all rounds done",
  12.54 h over 5 parts. Fast endpoint (episodes 11–42 min), 0 failed
  calls. Fetched Run B and `logs/`. Comment 7843444406. No TC1 jobs left.
- v3 (`fill_progress` + "fill the progress bar or match a pattern"): 0.85
  accepted, cleared seeds 1 (138 actions) and 4 (43); both clears end on
  click (39,55), the third tile of `fill_progress`'s fixed cycle.
- Round 4: `game_hints` "The goal is to fill the progress bar." (5
  unverifiable claims, passed; review retried once). v4 0.75, 0 clears,
  rejected.
- Round 5: no child. Both attempts' `match_pattern` skill ("corners=
  maroon(9), edges=cyan(8)") was dropped by the skill-name check reading
  `maroon(9)` / `cyan(8)` as skill calls: **a false positive**; the
  `game_hints` edit naming it fell with it. Not checked whether that
  pattern is the level's.
- Final: Run A v4 0.85 (8/30 clears); Run B v3 0.85 (2/25 clears).
- Left for step 8: finish the replay (67/120 saved, 56 reviewed), the
  review-gap measurement for both runs, figures, summary, PR.

### 2026-12-18 22:33 — Step 8 started (the user: "continue but not make the pr first")

- **Replay on TC1**: copied the 67 local outputs to the cluster (SFTP,
  scratch script), job 76455 made the other 52 calls (1 failed, 524:
  `1D_16`) and labels all 120; rerun 76456 queued `afterany:76455` for
  the missing one. Hand review: all 119 saved outputs judged
  (`analysis/issue22_review.py`), same criteria and precedents as the
  first 56 (hedged "or a bar level" counts as region goal, 1D_09/2D_03).
- **Review gap** (`analysis/issue22_gap.py`, `results/issue22/gap/`):
  15 Meta calls, 54 claims quoted, 42 in the parent, 12 not (player notes
  5, rejected v1 6, not found verbatim 1); items under the D2a header reviewed:
  prompts 11/12, steps 0/4, skills 1/28.
- **Report** (`analysis/issue22_report.py`, reuses #16/#17/#20's
  functions; figures in `results/issue22/figures/`, run_a/ and run_b/
  for #16's per-run figures; palette validated, slots 4-5 added).
- Measured: **all 10 clears end on the same tile pattern** (CMM / C·C /
  CMM), 9 of them exactly 10 actions after a restart, bar 18/64: the
  fixed click order of `find_toggle_blocks` / `fill_progress` reaches it.
  Run B round 5's dropped `match_pattern` ("corners maroon, edges cyan")
  matches 4 of 8 tiles. Run B round 4: the D2c retry lost the first
  reply's "clears exactly 10 actions after a restart" and wrote "cleared
  when the progress bar is filled".
- **Corrections** (go in the final report): Run B v1's second 0.25 is
  seed 4 (I read the log in finishing order in parts 1-2); Run B round
  2's review had 2 of 5 claims in v0 (I said none).
- Draft: `results/issue22/final_report.md` (replay section pending).

### 2026-12-18 23:15 — Final report posted; no PR (the owner asked)

- Replay done: 76455 (52 calls, 1 failed, labels; exits 1 for the failed
  call) + 76456 (`1D_16`, labels 120/120, exit 0). All 120 judged by hand.
  Hand counts (bar as a goal): input 1 C 25 / D 21, input 2 C 16 / D 16;
  bar as a counter 11 → 17, 5 → 16; input 2 line removed 14 → 20 (exact
  check 0 → 20), but 17 of D's 20 removals put in another wrong goal.
- Results commit 5c53c6a (figures, replay, gap, report.json), report
  a190046; branch pushed (no PR). Final report: comment 7844470557.
- No TC1 jobs left; `~/.evo_harness_env` kept (shared with #15);
  `~/evo-harness-22` kept.

## Open questions / risks

- (step 2) Run B (start from #16's v4): the owner's call; asked.
- D2a marks everything not in v0, as the issue says. A skill promoted by
  the rules from the player's own helper is not Meta LLM text, but it would
  sit under the "Written by earlier Meta LLM rounds" header too.
- D1's region is part B's pooled region. On ft09 that is exactly row 63;
  on vc33 it mixes row 0 with the columns below (rows 0-27 / 0-63), so D1
  there reports "depends on the action" for the mixture.
- D2c's "child" is the parent plus the reply's edits before Validate. An
  edit that removes the claim but is then dropped at Validate leaves the
  claim in the real child without a log line (the reply did remove it).
  The progress comments should report the claim's presence in each
  accepted version too.
- The replay test's automatic counts use sentence rules I wrote (as #20);
  the hand review, with a deciding quote per output, decides.
- Run B's v1 replaced #16's hedged goal with a goal taken from a player
  note, and collapsed on the token cap. Whether Fix D (D2b) is the cause or
  the note-reading is, the run can only show over more rounds.
- The endpoint is slow (episodes up to ~4 h, 524s): each run needs about
  3–4 more 6-hour parts, and failed player calls cost turns.
- D2b can make the Meta delete true harness text when the evidence it is
  shown does not support it (seen in the smoke, whose input mixed #16's v4
  with no-change episodes). Run B is where this matters: v4's hints are
  partly true.

## Summary (fill in at the end)

- Fix D implemented (D1 region lines + sentence, D2a header, D2b review,
  D2c check + one retry), 74 tests in `scorer/tests22.py`, smoke passed.
- Run A (v0): 5 rounds, final parent v4 0.85, 8/30 clears (v3 2, v4 2,
  v5 4; v5 0.95 rejected on the worst-episode drop). Run B (#16's v4): 5
  rounds, final parent v3 0.85, 2/25 clears.
- All 10 clears are the same tile pattern reached by a fixed click order
  (9 exactly 10 actions after a restart); no harness names the rule, and
  the bar stays the goal in step text, skills and hedges.
- Fix D's measurable effects: the claims review fixed `find_toggle_blocks`
  (screen-changing clicks 10 % -> 98 %), and in the replay the Meta LLM
  calls the bar a counter far more often; it did not reduce "fill the
  bar" as a goal (replay 25 -> 21, 16 -> 16; live: rewritten, not
  removed). Gaps: 12/54 reviewed claims not in the parent, steps 0/4 and
  skills 1/28 reviewed; D2c's retry lost a right observation once;
  skill-name false positive on `maroon(9)`.
- Final report: issue comment 7844470557. No PR yet (owner's call).
