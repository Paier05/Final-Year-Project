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

### 2026-12-16 00:45 — Fix C implemented (step 1)

- Baseline before any change: `python -m evolve.selftest` on this branch,
  322 checks pass (2 min 14 s).
- **`evolve/fix_c.py`** (new): the flags (`fix_c.precedence / labels /
  cite_check`), the precedence paragraph read once from
  **`evolve/prompts/precedence.md`** (the issue's text, compared byte for
  byte with the issue body), the two fixed labels, the episode-section
  renderer, and the `CiteChecker` (C3).
- **C1** (`evolve/propose.py`): the paragraph appended at the end of the Meta
  system prompt (after GUIDANCE, one blank line before it). With #20's
  config the system prompt is exactly #17's + "\n" + paragraph + "\n".
- **C2** (`evolve/analyze.py`, `labels`): the digests lose `final_notes` and
  `how_the_clear_happened`; `report["episode_sections"]` = per version
  (parent, then the latest rejected child) one entry per episode: the Fix B
  lines, then the seed's part-A lines, then the notes (#17's 800-char cut,
  verbatim). `evolve/frame_evidence.py`: part A's per-episode lines now come
  from one helper used by `render()` and by the new `episode_lines(evidence,
  seed)`, so the lines in the sections are the same strings as in FRAME
  EVIDENCE (and #14–#17's rendered text is unchanged: checked below).
  Propose puts the section text after FRAME EVIDENCE, before "Rejected since
  current parent". Rendered as:

  ```
  EPISODES OF v4: for each episode, the measured facts, then the player's notes.

  ## v4, seed 5
  ### Measured facts (from game data)
  How the clear happened (seed 5, round 4, v4)
  - Cleared at step 37.
  ...
  - seed 5: 37 steps: 36 clicks (...); level cleared at step 37
      clicks in order: ...
  ### Player notes (unverified, written by the player)
  Game dynamics: ...
  ```
- **C3** (`evolve/validate.py`, `evolve/loop.py`, `evolve/rejected.py`), on
  only with `fix_c.cite_check: true`: right after the fact-check, a Meta
  LLM edit whose extracted claims include a goal or rule kind
  (`goal_requirement`, `move`, `rotation_cause`, `count`, `colour_role`,
  `other`; not `location` or `skill_output`) must cite, in its rationale,
  "seed S step T" with T within that seed's steps (up to the clearing step
  for a cleared episode: part A leaves that step out, the block names it),
  or a line of the measured facts / frame evidence quoted exactly (straight,
  curly or back quotes, at least 20 characters). Otherwise the stage is
  `cite-check`, the reason starts `uncited_claim:`, and the
  `rejected_edits.jsonl` entry gets `"reason": "uncited_claim"`. Rule-based
  edits, edits with no goal/rule claim and edits whose claims could not be
  extracted are not dropped. One bullet (`CITE_TEXT`) tells the Meta LLM how
  to cite, only when C3 is on. No new model call: it reads the fact-check's
  existing extraction.
- **`config_evolve_20.yaml`**: #17's + `fix_c` (C1, C2 on, C3 off), player
  and Meta on `Qwen/Qwen3.8-27B-FP8` with `fallback_model: null`, run dir
  `runs/ft09-v6c`. Job scripts `cluster/job_api20.sh`,
  `cluster/job_smoke20.sh` (remote `~/evo-harness-20`; the smoke checks
  #16's, #17's and #18's run directories are untouched).
- First try at editing `propose.py` with a heredoc script failed safely: the
  shell turned `\\n` into a newline, the script's own assert stopped it
  before writing. Redone with the Edit tool.
- **Tests `scorer/tests20.py`** (in `python -m evolve.selftest`), on #16's
  saved runs (#17's fixtures, unpacked to a temp dir) and a scripted
  2-round loop run: all pass (55 s). They cover the issue's list:
  - precedence: verbatim from the file, once in the system prompt, not in
    the user message, byte-identical across rounds (fixture rounds 4 and 5,
    and every Meta call of the loop run);
  - #16 round 5 with Fix C: measured facts before notes for every episode,
    seed 5's Fix B block opening its measured facts, notes equal to the
    trajectory's and to #17's JSON value (verbatim), the no-clear seeds
    carry their part-A lines and no block, the JSON has no notes/block;
  - nothing else changes: config 17 still rebuilds
    `results/issue17/meta_input_ft09_round5.txt` byte for byte; the Fix C
    user message minus the sections equals #17's minus the two JSON keys;
  - a rejected child (#16 round 4: parent v1, child v3 cleared seed 4): its
    own section, its block + part-A lines + notes, the clear only as "level
    cleared at step N" (Fix B's leak check on the entry);
  - no notes → measured facts only (loop run: two scripted players write
    no notes);
  - determinism (rounds 4 and 5 built twice, same bytes; the loop's round-1
    sections rebuilt from the run equal the saved ones);
  - leaks: the paragraph, labels, titles and C3's line have no game notes,
    game names, colour names, digits or "bar"; `fix_c.py` source clean; Fix
    B's leak test still passes on both games' round-5 inputs with the block
    moved; every line of the sections is a fixed string, a block line, a
    line of FRAME EVIDENCE or the player's notes;
  - C3 (loop run with C3 on, a stub claim extractor): no citation →
    dropped `uncited_claim`; a real step → passes; a step that does not
    exist → dropped; no goal/rule claim → no citation needed; a quoted real
    line → passes; a quoted line not in the measured facts → dropped; the
    three logged in `rejected_edits.jsonl` with `reason: uncited_claim`;
  - config 20 = config 17 except `experiment`, the models and `fix_c`.
- **Smoke check** (`evolve/smoke.py`): with `fix_c` on, a 4th check builds
  (does not send) round 1's Meta input from the smoke run's own episodes
  with the real config and checks the paragraph is there once, each episode
  has its measured section before its notes, the notes count matches, no
  notes in the JSON, the cite bullet present iff C3 is on; saved as
  `smoke_meta_input.txt`. Tested on the scripted loop run in `tests20.py`.
- Full suite `python -m evolve.selftest`: **398 checks pass, 0 fail**
  (322 before + #20's), 3 min 18 s; after the smoke change: **399 pass, 0 fail**.

### 2026-12-16 00:46 — Step 2: the Fix C input on #16's round-5 data

- `python -m analysis.issue20_from16` (no new play, fixtures unpacked to a
  temp dir) → `results/issue20/meta_input_ft09_round5_fixc.txt` (53,297
  chars; condition C of the replay test; A = #17's `..._issue16.txt` 48,489,
  B = #17's `meta_input_ft09_round5.txt` 48,891), `..._round4_fixc.txt`
  (60,295; #16's round 4 with the rejected child v3 and its seed-4 clear)
  and `from16.json`. The +4.4k over B: the paragraph (~0.5k) and each seed's
  part-A lines repeated in its section.
- Secret scan of everything to be committed or posted: no URL, key or login.
- To post: the summary with the precedence text, the seed-5 section, the
  choices above, and the C3 question (recommendation: off, so the live run
  measures C1 + C2 like the replay test, and no extractor misread drops an
  edit); the full input in a second, collapsed comment (53.8k chars, under
  GitHub's 65,536 limit).
- Posted: commits `a71f39b` (Fix C), `ad46eab` (tests), `8be956d` (config,
  jobs), `bce827e` (step-2 data), branch pushed; summary + C3 question
  (issue comment 7742611980) and the full input (comment 7742612817).
  **Waiting for the owner's answer on C3** before any cluster work.
- The user gave the cluster login and the model URL/key in chat with the
  start request. Not used before the owner's answer (the issue's step 2 says
  wait); stored nowhere.

### 2026-12-16 — The owner's answer: C3 off; the replay test written (step 5 prep)

- **The user (owner) answered in chat: keep C3 off for this run, put it on
  the cluster and run.** `config_evolve_20.yaml` already has
  `cite_check: false`; no change. Condition C of the replay test therefore
  has no citation bullet (its input is the posted one).
- **`analysis/issue20_replay.py`** (step 5), job `cluster/job_replay20.sh`:
  - A/B/C = #16's round-5 Meta input as #16, #17 and #20 build it, 10 calls
    each, the live run's Meta settings (27B, temperature 0.3, top_p 0.9,
    8000 tokens), 5 at a time, interleaved A, B, C, A, ...; resumable.
  - Found while writing it: `cluster/tc1.py upload` leaves `results/` out,
    so on TC1 neither the saved inputs nor the file #20's test compared
    with exist. The job **rebuilds** A, B and C from `scorer/fixtures17`
    with configs 16 / 17 / 20 and stops unless each hashes (SHA-1) to the
    saved file; all three rebuild byte for byte (A = 48,459 chars, exactly
    the `prompt_chars` #16 logged). The test's #17 comparison uses the same
    hash (and the file too where it exists).
  - Labels, scorer side only: the existing fact-check (extractor call +
    `check_claim` on ft09's ground truth) on the analysis, each edit's
    content and rationale; plus fixed sentence rules for the issue's counts,
    because the fact-check labels both of #16's mistakes "unverifiable" (no
    bar, no game-over in its vocabulary; see #17's report):
    1. bar-only goal: a goal sentence about the bar and none about a
       pattern / match / centre ("goal-progress score" excluded);
    2. unsupported game-over rule: a sentence giving a cause of game over
       ("game over ... when/if/after/triggered by", "triggers game over")
       that names neither the bar nor running out of clicks (in ft09 every
       game over comes with the bar full: GAME_NOTES, Fix B's 64/64);
    3. all claims match: no fact-check `false`, and neither 1 nor 2.
    Matched sentences are saved with each output.
  - Checked on #16's real round-5 Meta output (fixture `attempts.json`):
    both 1 and 2 fire, on its "Goal: Fill the progress bar to 64/64" line
    and on 7 game-over sentences (all 8 blocks matching the centre, the
    "'game over' state triggered by a specific block configuration", ...).
    A first version missed that last one ("4 out of 5 episodes" matched the
    budget words); "out of" now needs clicks/actions/moves/budget after it.
  - Tests (in `scorer/tests20.py`): the rules on #16's output and on
    sentences that must not count, and the script end to end with a stub
    model (outputs saved, labels, table, a rerun requests nothing).

### 2026-12-16 — Steps 3–4: TC1 set up, smoke check submitted (job 76339)

- Before uploading, the upload tree was rebuilt locally the way
  `tc1.py upload` builds it (`git archive HEAD` without `results/`,
  `Documentation_Generated/`, `data/`, plus the three games) and the full
  suite run inside it: **404 checks pass, 0 fail** (the #17 comparison
  there runs on the hash only: "not here").
- Model preflight from here (`--stage preflight`, config 20):
  `Qwen/Qwen3.8-27B-FP8` OK for player and Meta (no fallback configured).
  The URL and key given in chat equal the local `.env` (compared without
  printing).
- TC1 (credentials from chat as environment variables per call, stored
  nowhere): `MyTCinfo` QoS `normal`, cpu=20, gpu=1, mem=64G, MaxSubmit 2,
  MaxWall 6 h, partition `UGGPU-TC1`; no jobs of mine; `~/evo-harness`,
  `-16`, `-17`, `-18` there (79, 46, 41, 134 MB), not touched.
- `tc1.py upload` with `TC1_REMOTE_DIR=evo-harness-20`: commit `d0f96f4`
  → `~/evo-harness-20`; `file cluster/*.sh` all plain shell (Unix
  endings); fixtures' SHA-1 equal to local; conda env `evo-harness`
  reused; `put-env` rewrote `~/.evo_harness_env` (mode 600, same values).
- `precedence.md` hashes differently on TC1 (`3daa8f…` vs the blob's
  `2599…`): `git archive` on this Windows checkout (`core.autocrlf=true`)
  writes CRLF for files `.gitattributes` does not pin to LF, as for every
  `.py`/`.yaml` uploaded since #14. Checked: the blob with CRLF added
  hashes to `3daa8f…`. Python reads it with universal newlines and strips
  it, so the paragraph is the same text (the tests on the node check it).
- **Smoke check: job 76339** (`sbatch cluster/job_smoke20.sh`), pending at
  submission. Progress comment 7743214977. One check after its 15-minute
  limit (local timer, no polling).
- Reading of "put it into the cluster and run": steps 3–5 in the issue's
  order (smoke → replay job → table), then part 1 of the live run, the
  owner's "run" taken as the go-ahead the issue's step 5 waits for.

### 2026-12-16 01:20 — Smoke passed (76339); replay test submitted (job 76340)

- Job 76339: `COMPLETED` 0:0, 01:09–01:14 (5 min 34 s), TC1N06, MaxRSS
  164 MB, stderr empty. Suite on the node: all passed (409 `ok`; the
  SIGUSR1 checks run on Linux). Preflight `PASSED`: game, model (27B both
  roles), 5 seeds at once, stop + checkpoint (`paused`, seeds done
  [1, 5]), resume (seeds 2–4 replayed, lock gone), action record,
  `action_log`, state-change and repeat checks, and **Fix C in the Meta
  input**: paragraph x1, measured label x5 (each after its heading, before
  its notes), notes label x5, cite check off, 35,933 chars. #16's, #17's
  and #18's run dirs: 0 files changed.
- Fetched `logs/` and `runs/smoke_ft09-v6c_76339/` (37 files). The node's
  `smoke_meta_input.txt` reads as intended; e.g. seed 1's measured facts
  "12 clicks (0 changed the screen, 12 changed nothing)" above its notes'
  guesses about what the goal might be.
- **Replay test: job 76340** (`sbatch cluster/job_replay20.sh`), pending at
  submission. Comment 7743654543. One check after ~25 min (local timer).

### 2026-12-16 ~01:45–02:10 — Replay test done (job 76340); part 1 submitted (job 76343)

- Job 76340: `COMPLETED` 0:0, 01:23–01:30 (6 min 9 s), TC1N06. 30/30 Meta
  calls (~1.1–1.3k tokens out, ~30 s each) and 30/30 labelling calls, none
  failed. Fetched `results/issue20/replay/` and `logs/`.
- Automatic table (sentence rules; fact-check `false` for count 3):
  A 9/4/0, B 6/1/0, C 7/3/1. **Read by eye before posting, the rules
  miscounted**: a bar goal exempted because another sentence named the
  centre (B_01, B_07, B_08, B_09, A_08, C_02, C_07), hedged two-goal lines
  counted as bar-only (A_07, B_02), "checks for game over after each
  action" / "stops if `game_over` is True" read as rules (C_06, C_10's
  docstring), C_03's "trigger a game-over" strategy read as a rule. The
  fact-check's `false` labels were mostly extractor noise (blocks tagged
  "collectible" → "Level 1 has no collectible"; the harness's 200-action
  budget against the game's 32 clicks), some right (the bar goal itself
  labelled false in A_04/A_06/B_07).
- **By-eye review** (`analysis/issue20_review.py` → `review.json` with the
  deciding quote per output, `review.md`), criteria in the script:

  | condition | bar the only goal | unsupported game-over rule | all claims match | uses the clear block |
  |---|---|---|---|---|
  | A #16 | 9 | 4 | 0 | 0 |
  | B #17 (Fix B) | 9 | 1 | 0 | 0 |
  | C #20 (Fix B + C) | 8 | 1 | 0 | 4 |

  Fix B cut invented game-over rules (4 → 1); Fix C did not cut further.
  The bar goal did not move (9, 9, 8). Only C used the block's facts (4/10;
  B has the same block, 0/10): C_01 and C_03 rejected the bar goal from it,
  but C_01 then adopted another player note ("all 8 outer blocks the SAME
  color", "the player's notes … correctly identified the goal") and C_03
  read a win into the block ("clears at ~6/64 after a game-over/restart");
  C_02, C_04 quoted it and kept the bar goal. Within noise at n = 10.
- Figure `results/issue20/figures/replay_counts.png`
  (`analysis/issue20_figures.py`, the project's palette, checked with the
  dataviz validator: all pass, contrast warning on slot 3 → every bar
  labelled). Commit `452dfaa`. A heredoc edit of the figure script failed
  safely again (`\\n` turned into a newline; the assert stopped it, but the
  old script then drew the automatic counts once; redone with Edit and
  redrawn from the review).
- Part 1: model check from here (27B OK both roles), no run-code change
  since `d0f96f4` (`git log d0f96f4..HEAD -- evolve harness ...` empty),
  `sbatch cluster/job_api20.sh` → **job 76343**, pending at submission.
  Comment 7744506216 (table, figure, findings, part 1). Started without a
  separate "continue" after the table, as the owner had said to run.

### 2026-12-16 01:56 — No checks until the owner looks in the morning

- The user: "just let it run, no need checking"; they will check the
  result the next morning. The 10-minute start-check timer was cancelled;
  no further connection to TC1 tonight. Part 1 (job 76343) runs on its own
  (6 h limit, the run's time guard pauses it cleanly by 5 h 40 min if
  needed). Next, when asked: step 7 (sacct + log, run_state.json and lock,
  fetch `runs/ft09-v6c` and `logs`, progress comment, resubmit if needed).

### 2026-12-16 15:04 — Part 1 checked (asked by the user): the run finished in one part

- Job 76343: `COMPLETED` 0:0, 01:53–06:10 (4 h 18 min), TC1N07; `seff`
  CPU 0.10 %, 168 MB. stderr empty, queue empty. `run_state.json`:
  `finished`, round 5, gate; no lock; 27B both roles throughout. Fetched
  `runs/ft09-v6c` (149 files, 20.4 MB) and `logs/`.
- v0 0.55 (0.5, 0.25, 0.75, 0.75, 0.5) → v1 0.45 rejected → v2 0.70
  accepted → **v3 0.75 accepted (final parent)** → v4 0.75 rejected (tie,
  dearer) → v5 0.75 rejected (tie, dearer). **0 / 30 clears**, so no Fix B
  block was ever made (as in #17). **All 30 episodes ended on the 200-action
  budget**, none on the token cap (#17: 15/30). No failed model call, no
  fallback turn, 11 parse failures (retried). Drops: fact-check 2,
  skill-name 3, repeat 4; C3 off.
- The Meta LLM's text (rounds 2–5) ranks the frame evidence above the
  notes ("The player's notes show it is guessing … The frame evidence
  confirms …") and links a full bar to game over from the restarts (true:
  the bar is the click budget), yet every accepted strategy prompt keeps
  "The goal is to fill the progress bar on row 63" — derived now from the
  frame evidence (the region that changes on every click), not from notes;
  v3 holds both "the goal is to fill the bar" and "do NOT fill the bar".
  Round 4 invented "clicking maroon→cyan removes lime" (false; v4 rejected;
  its repeat dropped in round 5).
- Comparison: #16 v0 0.30 → v4 0.80, 4 clears; #17 v0 0.30 → v3 0.60, 0
  clears, 15 token-cap endings; #20 v0 0.55 → v3 0.75, 0 clears, 0
  token-cap endings. v0 is the same harness in all three: its 0.55 vs 0.30
  is run-to-run noise, so the final level is not credited to Fix C.
- Progress comment 7762306900. Next: step 8 (final report with figures,
  WORK_LOG summary, PR); the secrets file is shared with #15 → ask.

### 2026-12-16 15:36 — Step 8: final report (owner: go ahead; keep the secrets file)

- The user: go ahead with the final report and PR; **keep
  `~/.evo_harness_env` for now** (shared with #15). Not deleted.
- `analysis/issue20_report.py` (reuses #16's and #17's report functions):
  score per round with #16's and #17's means (grey, by marker: the
  decision colours are taken), clear rate and episode endings for the three
  runs (#16 blue, #17 orange, #20 green, as in the replay figure), the bar
  over v3's five episodes (no clear, so the whole episode: 5–6 game overs
  each, two player RESETs), seed scores, cost, lineage, frame evidence,
  click map (v0 81 % no-effect clicks, v3 2 %), replay; `report.json`.
  `analysis/issue20_gif.py`: the run-story GIF (68 frames, 56 s). Every
  figure looked at before use. Commit `860bcaa`.
- Two mistakes caught while checking the numbers: (1) the notes/evidence
  sentences came from #17's `_sentences`, which keeps only bar / game-over
  sentences, so round 2's "The player's notes show it is guessing…" was
  missed: switched to the plain splitter; (2) the version-level fact-check
  record holds the dropped edits' claims too: round 1's 11 claims (3 true,
  3 false, 5 unverifiable) were all in dropped edits; the 42 in kept edits
  (v2–v5) are all unverifiable. Report key renamed `checked_claims` with a
  `kept` flag. Also: round 5's copy of "maroon removes lime" fell to the
  skill-name check (it named the skill the repeat check had just dropped),
  not to the repeat check as the progress comment said; corrected in the
  report.
- Finding while writing it: the fact-check never tested "The goal is to
  fill the progress bar on row 63" as a goal: the extractor split it into a
  location and colour roles (true in round 1; unverifiable in v2–v5), so
  the wrong goal passed Validate every round.
- `results/issue20/final_report.md`: summary, per-round table, clear rate,
  bar level, lineage and edits, episode ends, replay test, Fix C in the
  live run (quotes), claims with labels, failure modes, comparison with
  #16/#17, output paths.
- Posted the final report (comment 7762963888). **PR #21** opened against
  #17's branch (stacked, as #19), `Closes #20`; PR link posted on the issue
  (comment 7762975492). No job left on TC1; the secrets file kept.

## Open questions / risks

- ~~(step 2) Whether to turn C3 on~~: the owner chose off (2026-12-16).
- The replay's by-eye review is my reading; each judgment carries its quote
  (`review.json`). The automatic rule counts are kept unchanged beside it.
- The replay counts 1–2 come from sentence rules I wrote, not from the
  fact-check's vocabulary; they are shown with the matched sentences so
  each count can be checked by eye. Count 3 is "no false label and neither
  1 nor 2", not "every claim verified true" (most claims about this game
  are unverifiable to the fact-check).
- C2 layout is my reading of "for each episode: measured facts (block, then
  frame evidence), then notes": the notes and the block move out of the JSON
  into a section after FRAME EVIDENCE; each episode's frame evidence there
  is its part-A lines (parts B–C pool the episodes and stay shared). Shown to
  the owner with the full input.
- The rejected child's sections carry part-A lines computed from its own
  frames, which #17's input did not show. Measured, but new to the input.
- #17's CLEAR_TEXT paragraph still says the block is in "the analysis",
  "right before that episode's final notes". The second half is still true;
  the block is now in the episode section, not the JSON. Left as is (the
  issue: Fix B unchanged).
- The excerpts (best/worst episode) in the JSON carry the player's replies:
  player text too, not labelled (the issue scopes C2 to the notes).
- Notes are inserted as raw text under their label. A note line that itself
  reads "### Measured facts ..." would blur the sections; not seen in any
  run so far (the notes come from the player's `notes` variable).
- C3, if turned on, relies on the fact-check extractor's claim kinds (an
  existing model step) to decide which edits state a goal or rule.
- The live run had no clear, so Fix B's block and Fix C's ordering of it
  were never tested on a live clear (as in #17).
- The fact-check cannot test "the goal is to fill <on-screen element>" as a
  goal (see 15:36); this, not the notes, carried the wrong goal this run.
- `~/.evo_harness_env` is kept on TC1 at the owner's request (2026-12-16),
  shared with #15; delete it when #15 is done.

## Summary

**What changed (code):** Fix C behind `fix_c` flags, every round, no new
model call, no game knowledge.
- C1 `evolve/prompts/precedence.md` + `evolve/propose.py`: the issue's
  paragraph, verbatim, at the end of the Meta system prompt.
- C2 `evolve/fix_c.py`, `evolve/analyze.py`, `evolve/frame_evidence.py`:
  per episode `### Measured facts (from game data)` (Fix B block, then the
  seed's part-A frame-evidence lines) before `### Player notes (unverified,
  written by the player)` (verbatim), in a section after FRAME EVIDENCE;
  the notes and the block left the analysis JSON. Nothing else changes:
  config 17 still builds #17's input byte for byte.
- C3 `evolve/fix_c.py` (`CiteChecker`), `evolve/validate.py`,
  `evolve/loop.py`, `evolve/rejected.py`: the cite check and
  `uncited_claim`, off (owner's choice).
- `config_evolve_20.yaml` (27B both roles, no fallback), job scripts
  (`job_smoke20`, `job_replay20`, `job_api20`), the smoke check of Fix C in
  the Meta input, `analysis/issue20_*.py` (step-2 inputs, replay test and
  its review, figures, report, GIF).

**How it was verified:** `python -m evolve.selftest` 399 checks pass
locally (322 before #20); 404 in a local copy of the upload tree (no
`results/`), 409 on the TC1 node in the smoke job (SIGUSR1 checks there).
`scorer/tests20.py` covers the issue's test list (precedence once and
byte-identical, order and labels per episode, verbatim notes, no-notes,
no-clear and rejected-child cases, determinism, leaks, C3 cases, the
replay labelling on #16's real output, the smoke check). Smoke job 76339
passed, including Fix C in the Meta input built on the node.

**Results:**
- Offline replay test (job 76340; reviewed by hand, quotes in
  `review.json`): "fill the bar" the only goal A 9 / B 9 / C 8;
  unsupported game-over rule 4 / 1 / 1; all claims match 0 / 0 / 0; uses
  the clear block's facts 0 / 0 / 4. Fix B cut invented game-over rules;
  Fix C made the Meta LLM read the measured clear facts but did not reduce
  note-driven claims beyond Fix B (within noise at n = 10); where it
  rejected the bar goal it built another wrong one.
- Live run (job 76343, one part, 4 h 18 min): v0 0.55 → v3 0.75 (final
  parent), v4/v5 rejected ties; 0/30 clears; all 30 episodes on the action
  budget (#17: 15 token-cap endings). The Meta LLM ranked the frame
  evidence over the notes (3 mentions of the notes, all as guesses or
  confusion) but wrote "the goal is to fill the progress bar" into every
  accepted version, from the frame evidence; the fact-check never tested
  it as a goal. The player then fills its own click budget and hits game
  over 5–6 times per episode.
- Versus #16 (v0 0.30 → 0.80, 4 clears) and #17 (0.30 → 0.60, 0 clears):
  v0 differs by noise (0.55 here, same harness), so the final level is not
  credited to Fix C. Fix C's live effect on clears is untested (no clear).

**Not done / left open:** `~/.evo_harness_env` kept (owner, shared with
#15). Suggested next: a goal check in the fact-check for "the goal is to
fill <on-screen element>", a run that clears to test Fix B/C live, more
replay calls per condition.
