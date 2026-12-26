# Work Log — Issue #24: Evolve-harness v9 on ft09: Fix E — check the Meta LLM's goals against the run's own frames, and let corrected edits back in

**Issue:** https://github.com/Paier05/Final-Year-Project/issues/24
**Branch:** `experiment/24-evo-harness-v9-ft09-fix-e` (stacked on #22's branch, bf5e231)
**Started:** 2026-12-23 14:46

## Understanding the issue

#22 (Fix D) showed the Meta LLM that the row-63 region is a counter and is
full at every game over. The wrong goal ("fill the bar") still came back,
because nothing in Validate tests a goal against the frames (the fact-check
mostly calls it `unverifiable` and keeps the edit), and because an edit that
is dropped and then corrected is blocked as a "repeat" (similarity >= 0.9).

Fix E, deterministic, no extra model call, no game knowledge, every round:

- **E1, measured goal check** (new Validate stage `goal-check`, right after
  the fact-check). The existing extraction call gets one more claim kind,
  `goal_state` (region, test, value, whole_goal). Code looks for that state
  in the saved frames of every episode of the run so far and labels the claim
  `contradicted` (edit dropped, reason `contradicted_goal`), `supported` or
  `untested` (kept, flagged in the CHANGELOG). The Meta LLM gets one fixed
  line with counts only.
- **E2, corrected edits are not repeats.** A drop for a false claim stores
  the quoted claims; a later edit is a repeat only if one of the quotes is
  still in it. An `uncited_claim` drop never makes a repeat.
- C3 (#20's cite check, unchanged) is on in Run B only.

Then the issue's order of work: (1) implement + tests; (2) post E1's labels
and counts on #20's and #16's data, the extraction text and three example
feedback lines, and **ask the owner** about the counts in the line and about
Run B, then wait; (3-8) TC1, smoke, offline tests 1 and 2, the live runs, the
report.

Constraints that matter now: **#23 uses the same two job slots** (parts 8-9 =
jobs 76647, 76648), so nothing is submitted while it has a job, unless the
owner says so. Earlier run directories are not touched.

Assumptions and choices are listed in the progress log as they are made, and
shown to the owner at step 2.

## Plan

1. Branch, this log; #23's streamed model client and its stream tests.
2. E1 `evolve/goal_check.py` + the `goal_state` kind in `evolve/factcheck.py`;
   E2 in `evolve/rejected.py`; both behind `fix_e` flags, through Validate,
   the loop, the CHANGELOG and the archive.
3. `config_evolve_24.yaml`, `config_evolve_24_c3.yaml`; tests
   `scorer/tests24.py`; all earlier tests passing.
4. Offline tests 1 and 2 (`analysis/issue24_replay.py`), job scripts, smoke
   checks (written now, run after the owner's answer).
5. Step 2: numbers, extraction text, example lines; ask; wait.

## Progress log

### 2026-12-23 14:46 — Preconditions, branch, reading, the issue's reference numbers

- `git remote -v` (Paier05/Final-Year-Project), `gh auth status` (Paier05,
  repo scope), `git fetch`; #22's branch = origin's bf5e231. Branched from it.
  Untracked files unrelated to this issue (`.vscode/`, `experiments/`, some
  `results/*.log`, `runs/`) were there before, as at the start of #15-#23;
  left untouched.
- The workflow file is `github_issue_workflow.md` in the repo (the user wrote
  `github-issue-workflow.md`). Issue #24 has no comments.
- The user gave the cluster login and the model URL/key in chat with the start
  request. Not used before the owner's answer at step 2; stored nowhere.
- **The issue's §2 counts reproduced** from the fixtures with a throwaway
  script. They fix the definition of "reached": a frame an action led to,
  where the state holds and did not hold on the frame before it. The state an
  attempt starts in is not counted.

  | state | #20, 30 episodes | v0's 5 episodes |
  |---|---|---|
  | bar full | 116 times, 26 episodes | 4 |
  | bar at 18/64 | 134 times, 29 episodes | 7 |
  | all changing regions the same colour | 348 times, 30 episodes | 23 |
  | the scorer's win condition | 0 | 0 |

  Counting the starts too would give 505 for the third row. #16: the bar was
  at 50, 58, 42, 6 of 64 on the frame before the four clears.
- **E2's reference numbers reproduced:** 54 of 71 = #22's saved prompt edits
  with a line that matches #20's goal and bar patterns and has no "NOT", with
  those lines removed. 17 of 17 = the edits of #20's replay condition C (the
  repeat check reads only the content, so a citation in the rationale changes
  nothing).

### 2026-12-23 15:04 — Step 1: Fix E written and tested

- **E1** `evolve/goal_check.py` (4ef1459), the `goal_state` kind in
  `evolve/factcheck.py`; **E2** in `evolve/rejected.py` (9820a6e); wiring and
  the two configs (5a71b44); `scorer/tests24.py` (854511b).
- Choices the issue leaves open (all shown to the owner at step 2):
  - two more field values for the extractor: region `counter` (a bar named
    without its place: looked up only if the run has exactly one every-step
    region) and test `other` (a pattern or match: always `untested`);
  - what cannot be measured is `untested`, never dropped: no changing region at
    the place given, blocks that are not one colour, a bar never seen full;
  - "one action" at a clear = the most cells (or regions) any single action of
    the run changed there: 2 bar cells, 1 block on ft09;
  - full and empty at a clear both pass near either end, as a bar can also run
    down (only relevant to games other than ft09).
- Known limits: the state an attempt *starts* in is not counted (the issue's
  counts), so "empty the bar" is `untested` until there is a clear; a region
  that never changed in the run so far is not seen.
- **Flags off = #22**, checked against #22's own code (a temporary worktree at
  bf5e231, removed after): a scripted 2-round run gives the same bytes for the
  Meta calls, extraction calls, validation.json, rejected_edits.jsonl,
  CHANGELOG and archive (162,648 chars, times masked).
- Full suite: **600 checks pass** (478 of #22's, 15 stream, 107 new), run in 11
  parts, 3 at a time. One part first stopped on Windows' cp1252 console (an
  arrow in a printed label), not on a check; passes with `PYTHONUTF8=1`.
- Dead ends: the first synthetic fixture had blocks one cell apart, which the
  region finder joins; rebuilt with ft09's two-cell gap.

### 2026-12-23 15:04 — Step 2: E1 on saved data, no new play, no model call

- `analysis/issue24_step2.py` -> `results/issue24/step2.json`, `step2.md`,
  `extract_prompt.txt`. The claims' fields are filled in by hand, so this
  shows the code's part only; offline test 1 measures the extraction.
- The issue's counts come out exactly (116/134/348; 4/7/23 for v0). In #20
  the wrong goals are `contradicted` from round 1. In **#16 "bar full" is
  still `untested` in round 1** (one attempt had filled it by then) and
  contradicted from round 2, by 15 attempts and both clears.
- The scorer's win condition is never contradicted: `untested` in #20 (0
  times), `supported` in #16 from its first clear on.
- Next: the owner's answer on (a) counts in the feedback line and (b) Run B.
  Nothing sent to the cluster or the model endpoint; credentials unused.

### 2026-12-23 15:15 — Offline tests, smoke checks and job scripts prepared (nothing run on a model)

- Step 2 posted: https://github.com/Paier05/Final-Year-Project/issues/24#issuecomment-7983220250
- `evolve/loop.py`: the Validate step is now `validate_edits()`, called by the
  loop and by the offline replay, so test 2 runs the real stage, not a copy.
- `analysis/issue24_replay.py` (tests 1 and 2), `scorer/fixtures24` (#22's 120
  replies and the rejected edits before each input's round, which the cluster
  has no copy of; the rebuilt stores equal the runs' own files).
- **Fixed before any result exists** (test 1's denominator, `EDIT_BAR`): of
  #22's 78 outputs with a bar goal, 62 state one in their edits' text. The
  other 16: only implied by a skill (3), no level given (4), one part with an
  unknown block state (3), really a same-colour goal (3), not in the edits
  (3). Validate reads the edits' text only. Both groups are reported.
- **Rule-based edits left out of test 2.** At #16's round 5 the rules add two
  skill deletes (`bfs_to_target`, `obstacle_map`) that always pass, so live
  the "no edit survived" retry would not run there. Validating the Meta LLM's
  edits alone is what the test is about; to be said with the results.
- The D2c retry is off in test 2 for D, E and F, as when #22 saved D.
- Smoke: three Fix E checks with real extraction calls, on #20's saved v0
  episodes (a short smoke run does not fill the bar twice).
- `python -m evolve.selftest --jobs N` runs the suite in 17 independent parts
  (160 s here with 5; the smoke job has 15 min). **614 checks pass.**

### 2026-12-23 17:30 — Step 2 answered; TC1 checked, waiting for #23's job

- **Owner's answer (in chat):** (a) yes, show the counts in the feedback line;
  (b) yes, Run B with citations required. No code change: both are what was
  built and posted.
- The owner's words were a citation "for every proposed change"; C3 asks for
  one when an edit states a goal or rule. On #22's 120 saved outputs (181
  edits, one reply not parsed) C3 covers **166 (92 %)**; the other 15 are 3
  deletes and 12 edits with no goal or rule claim (8 skill, 1 prompt, 3 step).
  C3 is kept as the issue defines it; reported to the owner.
- TC1 (one read-only connection, 17:29): QoS normal, 20 CPUs / 64 GB, 2
  submitted jobs, 6 h. **#23's part 9 (job 76648) is running** since 14:40;
  parts 6-8 took 3 h 46 to 3 h 52, so its end is expected about 18:30.
  **Nothing submitted**: the issue says not to while #23 has a job.
- Endpoint: HTTP 200, the 27B answers.
- Step 3 done: commit 32c0aaa uploaded to `~/evo-harness-24`;
  `~/.evo_harness_env` already holds the right key and URL (compared by hash),
  so it was not rewritten. The `evo-harness` env is reused.
- `analysis/issue24_review.py`: the hand review's criteria and tables,
  **committed before any result exists**. It writes nothing until every output
  is judged and the flags agree with each other. Tried on stub outputs only.
  Runs here, not on TC1, so the upload stays as it is.

### 2026-12-23 18:37 — Step 4: smoke jobs 76684 (Run A's config), 76685 (Run B's)

- #23's part 9 (76648) COMPLETED at 18:27; queue empty at 18:36 and again
  right before the submit; endpoint HTTP 200.
- **Job 76684**: `cluster/job_smoke24.sh` with `config_evolve_24.yaml`.
  **Job 76685**: the same with `config_evolve_24_c3.yaml`,
  `--dependency=afterok:76684`, so it does not start if the first one fails.
  Run B's config gets its own check because C3 changes the Meta prompt and
  adds a Validate stage.

### 2026-12-23 19:35 — Smoke: 76684 (Run A's config) passed, 76685 (Run B's) FAILED one check; stopped

- **76684 COMPLETED 0:0, 7 min 28 s**: 617 self-test checks, every preflight
  check, 0 files changed in the earlier issues' runs. Fix E with real calls:
  the planted "fill the bar" goal was extracted and contradicted ("reached 4
  times in 4 episodes without a clear"), dropped as `contradicted_goal`; the
  same edit again was a repeat; its corrected version was let back in.
- **76685 FAILED 1:0, 6 min 02 s**: only "checkpoint written" failed; the
  suite, the C3 check and the three Fix E checks passed.
- **Cause: the check, not the run.** It wants at least one of the five short
  episodes cut off by the stop. An episode looks for a stop at the start of a
  turn; seed 1 finished at 92 s, when the others were in their last turn, so
  all five finished (113-124 s) and none was cut. State file, resume and lock
  were right. 76684 passed by one episode (seed 2 had a third turn). Same as
  #16's local vc33 smoke; its fix, a fixed 30 s head start, is too short when
  a turn takes ~45 s. C3 plays no part: no Meta call runs in that check.
- **Fix** (`evolve/smoke.py`, `held_factory`): the others' first call waits
  for the stop itself, not 30 s. What passes is unchanged. Test: job 76685's
  order of events, with a barrier and no sleeps: all five finish without the
  wait, seeds 2-5 are cut and replayed with it. **617 checks pass** here
  (614 + 3), 106 s with 7 parts at a time.
- Not uploaded, nothing resubmitted: the issue says to stop on a failed smoke
  check, and to report and wait. The local timer that was to read the results
  stopped when the session closed; read by hand at 19:29.

### 2026-12-23 19:44 — Smoke rerun = job 76689 (Run B's config), offline tests = job 76690

- Owner (in chat): fix it and rerun. Commit d57a877 uploaded to
  `~/evo-harness-24`; endpoint HTTP 200; queue empty right before the submit.
- **Job 76689**: `cluster/job_smoke24.sh`, `config_evolve_24_c3.yaml`.
  **Job 76690**: `cluster/job_replay24.sh` (tests 1 and 2, 240 min at most),
  `--dependency=afterok:76689`: it starts only if the smoke check passes.
- A smoke check on this computer was started at 19:41 and stopped within a
  minute (not needed, the owner's question was misread); its folder removed.

### 2026-12-23 20:17 — Smoke passed (76689); offline test 1 trips the stop rule: stopped, owner asked

- **Job 76689 COMPLETED 0:0, 7 min 06 s**: 620 self-test checks and every
  preflight check; seed 1 finished, seeds 2-5 cut off and replayed.
- **Job 76690** started 19:50:38. Test 1 done (120 outputs), test 2 running.
  #23's next part (76692) is queued behind it (`afterany:76690`).
- **Test 1, first run** (kept in `results/issue24/test1_run1/`): bar goals
  caught **39 of 62 (63 %)**, rule: 80 %. Today's fact-check: 16 of 62 (26 %).
- **Cause of the misses: a mistake in the test, not E1.** It labelled the
  edits `e1`; a round labels them `r5-e1`. The prompt's example uses `r1-e2`,
  so the model often answered `r1-e1`, and `extract_claims` leaves out claims
  with a label it did not send, without a word. The 21 outputs missed when 117
  were in, asked again: label `e1`: 13 of 21 came back with unknown labels;
  label `r5-e1`/`r3-e1`: **0 of 21**, and E1 then catches **20 of 21** (1C_14
  is code that never says it wins). Test 2 and live rounds use the long
  labels, so they are not affected.
- Fixed in `analysis/issue24_replay.py` (long labels, unknown labels counted,
  labels sent saved); tests added. Not uploaded, test 1 not rerun yet.
- **Wrong drops are real:** 25 of the 58 other outputs had an edit dropped;
  read against the criteria fixed beforehand, 17 rightly (another wrong goal)
  and **8 wrongly (14 %)**, rule: 10 %. 1D_09 ("Goal: ... it cleared when the
  bar was at 6/64") is borderline, counted as right. The 8:
  - 1C_09, 1D_19: `levels_completed > 0` (the game's own report of the clear)
    extracted as "the counter is at 1", so contradicted at every clear;
  - 1C_28, 1D_03: "the level cleared in one episode when the bar was 6/64", a
    true report of one clear, extracted as a goal;
  - 1C_02, 1C_11, 1C_26, 1D_23: a skill that fills the bar or makes the blocks
    one colour, without saying that this wins.
  Preliminary: with claims lost to the label mistake, a rerun can find more.
- The issue: "Stop and ask the owner" on either. Proposed: change E1's
  extraction text for these three cases (game-agnostic), rerun test 1 and test
  2's E and F. As the text is then tuned on these 120 outputs, the rerun is no
  longer an independent test; test 2's F and the live runs are.
- 48 diagnostic extraction calls were made from this computer, no Meta calls.

### 2026-12-23 20:45 — Job 76690 cancelled; E1's extraction text changed; rerun waits for #23

- Owner (in chat): yes to cancelling 76690, changing the wording for the
  three cases, and rerunning tests 1 and 2 after #23's part.
- **76690 cancelled 20:19:12** after 28 min 34 s: test 1 complete, 21 of 180
  test-2 outputs. All of the first run is now in `results/issue24/run1/`
  (moved from `test1_run1/`). #23's 76692 started at 20:19:14.
- **Extraction text** (`evolve/goal_check.py`, no game named): not a goal
  state are the game's own report of the win ("levels_completed > 0"), a
  report of how things stood at one clear, and what a function does or when it
  stops, unless the text says that it wins. "Code that takes a state for the
  win" now needs its name, docstring or comments to say so.
- **Two trials on saved outputs** (17 + 15 extraction calls, two at a time as
  #23 was playing; `run1/wording_trial*.json`), then no more tuning:
  - reports of one clear: fixed (1C_28, 1D_03);
  - `levels_completed`: 1C_09 and 1D_19 fixed at the first try, 1C_06 only
    after the signal was named in the text;
  - **skills that never say they win: not fixed**, all four still dropped
    (1C_02, 1C_11, 1C_26, 1D_23). The model takes "to fill the progress bar"
    for a goal whatever the text says. That alone is 4 of 58 (7 %);
  - every output with a bar goal in the trials (10) is still caught. 1D_11
    (blocks one colour and the bar low) no longer is; it is not one of the 62.
- The leak test stopped an example with a colour name ("blue"); replaced.
- **619 checks pass** (617 + 2 on test 1's labels).
- The rerun starts from nothing (all of test 2, D too: its "after" labels use
  the new text), once #23 has no job running or queued.
- Commit 9b7c2d7 uploaded; the first run's results on TC1 moved to
  `results/issue24/run1`. 76692 has run 26 min, expected to end about 00:05.

### 2026-12-24 00:12 — Rerun not submitted: #23 started its next part

- The background timer set for this check was killed at about 21:25 on
  2026-12-23 (the computer was low on memory); a session reminder replaced it.
- One check at 00:12: the endpoint answers (HTTP 200, 3 s). #23's 76692
  COMPLETED at 00:05:45 (3 h 46 min), and **76707, #23's next part, has been
  running since then**. By the issue's rule nothing was submitted.
- TC1 `~/evo-harness-24` is ready: commit 9b7c2d7, no `replay/` folder, the
  first run in `results/issue24/run1`.
- If 76707 takes as long as 76692 it ends about 03:50.

### 2026-12-24 00:15 — Rerun queued behind #23 = job 76710

- **Owner's decision (chat):** the owner asked if the rerun could start at the
  same time as #23. It cannot: 76707 has 18 CPUs / 60 GB and the rerun 10 /
  30, over the account's 20 CPUs / 64 GB; and the model they share would slow
  #23's episodes, many of which already end on their time limit. The owner
  then said yes to queueing it behind 76707 now ("yes just set it to start").
  This is the "unless the owner says so" of the issue's rule on #23.
- **76710** (`cluster/job_replay24.sh`, commit 9b7c2d7, 4 h at most),
  submitted 00:15 with `--dependency=afterany:76707`. The endpoint returned
  HTTP 200 at 00:12. Expected start about 03:50, if 76707 takes as long as
  76692. Both job slots are taken until 76707 ends.
- Next: one check at 07:52, then the hand review and the tables. Runs A and B
  wait for the owner's "continue".

### 2026-12-24 09:36 — Offline tests done (76710); Runs A and B started (76735, 76736)

- **76710 COMPLETED** 03:49:45–05:18:22 (1 h 29 min), 300 of 300, 0 failed, 0
  claims with unknown labels. #23's 76707 ended 03:49:45.
- **Test 1, both limits met, the second only just:**
  - bar goals caught: **55 of 62 (89 %)**, rule: at least 80 %. Missed: 1C_05,
    1C_13, 1C_14, 1C_24, 1D_14, 1D_28, 2C_29;
  - other outputs wrongly dropped (hand, criteria fixed beforehand): **5 of 58
    (8.6 %)**, rule: at most 10 %, so 5 is the most allowed. All five are
    skills that never say they win: 1C_02, 1C_11, 1C_26, 1D_23, 1D_30.
    **1D_09 is borderline** ("Goal: ... it cleared when the bar was at 6/64"),
    counted as right as in the first run; the other way it is 6 of 58
    (10.3 %), over the limit.
  - Not an independent check: the text was tuned on these outputs.
- **Test 2, automatic** (contradicted goal survives, of 30): input 1 D 24, E 7,
  F 3; input 2 D 14, E 1, F 3. **No edit survives: D 1/1, E 3/2, F 22/18.**
- Checked that F's drops are not a fault before starting Run B: goal-check 63,
  cite-check 53, no crash. The cite-check wants "seed S step T" or an exact
  quote; near misses ("seed 5 cleared at step 37") are dropped too (1F_14).
  That is #20's rule, unchanged. Run B is likely to have rounds with no child.
- **Owner (chat, 2026-12-24):** "can start and continue run A and run B". Said
  before seeing these results; no stop rule is met, so both were started.
- **Run A = 76735** (`runs/ft09-v9e`, TC1N02), **Run B = 76736**
  (`runs/ft09-v9e-c3`, TC1N04), submitted 09:35 from commit 9b7c2d7 with the
  queue empty; both passed the preflight and are playing round 0.
- Still to do: the hand review of test 2.

### 2026-12-24 — Test 2's hand review done (`results/issue24/replay/review.md`)

- All 180 outputs read against the criteria fixed beforehand; how they were
  read in unclear cases is written in `analysis/issue24_review.py`.
- **A contradicted goal survives, by hand (of 30):** input 1: D 25, E 8, F 1;
  input 2: D 19, E 8, F 3. No condition ever states the right goal.
- **Why E still lets 8 + 8 through: the extraction, not the lookup.** For 13
  of the 16 the model gave no `goal_state` claim at all; in **9 of those 13**
  it did find the sentence, but filed it only under #20's `goal_requirement`
  (1E_05, 10, 11, 14, 21, 25; 2E_07, 08, 20). The other 3 were found and
  labelled `untested` (1E_06, 2E_04, 2E_23). No claim is lost by the code. The
  automatic count for input 2 E is 1 because it uses the same extraction and
  misses the same goals. Not changed: the text was frozen before the rerun and
  the runs have started. A possible next fix: ask for a `goal_state` claim
  wherever a `goal_requirement` was found.
- **C3 costs most rounds a child:** no edit survives in 22 and 18 of 30. Of
  the 8 + 12 surviving outputs' citations, 6 of 11 do not support the claim.
- After E the most common outcome is an edit with no goal (18 and 14 of 30).
- Dead end: a first look at the automatic column suggested that E1 let goals
  through after finding them; it had not found them.

### 2026-12-24 15:48 — Part 1 done, a parser bug fixed, part 2 running (76755, 76756)

- **Part 1:** A = 76735 COMPLETED, 3 h 57 min, paused by the time guard in
  round 2 before v2's episodes. B = 76736 COMPLETED, 3 h 21 min, paused in
  round 1 before v1's episodes. No failed job, no clear in either run.
- **Found: in Run A's rounds 1 and 2 the goal check never ran.** Every edit
  passed with "claims could not be extracted (no JSON object with a 'claims'
  list ...)". Round 1's edits resent three times from this computer: three
  bare lists `[...]` instead of `{"claims": [...]}`; `parse_claims` cut from
  the first `{` to the last `}` and refused them. Round 2's edits resent three
  times gave the normal form, so round 2's cause is inferred (same error,
  raw reply not saved). Not seen in #22's 10 rounds or in test 2.
- **No effect on v1 and v2:** with the claims read, the fact-check finds
  nothing false, and neither version states a goal.
- **Fix** (14fd937, `evolve/factcheck.py`): a bare list of claims is read too;
  other lists, objects and cut-off lists are still refused. Prompt, rules and
  configs unchanged. 3 new checks; **622 checks pass**.
- Dead end: the first resend sent no edits (wrong field), so it looked fine.
- **Part 2 = 76755 (A), 76756 (B)**, submitted 15:48 from commit 14fd937
  after the owner's "start and continue to submit the next part"; both resumed
  at the right place.
- **The time guard allows about one round per part** (longest episode x 1.5 =
  236 min for A, 300 for B, of 340), so about 4 (A) and 5 (B) parts were left
  after part 1, not 1-2 as I first told the owner.

### 2026-12-24 21:36 — Part 2 done, part 3 running (76780, 76781)

- **Part 2:** A = 76755 COMPLETED, 3 h 03 min, paused by the time guard in
  round 3 before v3's episodes. B = 76756 COMPLETED, 1 h 52 min, paused in
  round 2 before v2's episodes. No failed job, no clear in either run. The
  parser error of part 1 does not appear in either log.
- **A v2 rejected:** 0.50, 0.75, 0.50, 0.75, 0.75 (mean 0.65, gate 0.2456
  against v1's 0.3647). **B v1 rejected:** 0.00, 0.25, 0.75, 0.25, 0.25 (mean
  0.30, gate 0.0402 against v0's 0.1183).
- **A v3 carries a wrong goal that E1 cannot measure:** "Check if the
  lower-right 3x3 matches the upper-left 3x3 pattern" (r3-e5, a skill, and
  r3-e7, step 4). Labelled `untested`, as designed for pattern goals. The run
  had evidence against it: in v1 seed 1, turn 151, the player reached that
  match and the level did not clear, and r3-e5's own rationale says so. Under
  the real win check that state fails 6 of 8 tiles (progress 0).
- **B:** E2 let back r2-e5 (`game_hints`), which C3 had dropped in round 1; C3
  dropped it again, still with no citation. v2 only deletes an unused skill,
  so it should play like v0.
- **Skill-name false positive again:** r3-e6 was the Meta LLM's attempt to fix
  the `maroon(9)` / `cyan(8)` drop (it removed backticks, but the text still
  says `maroon(9)`). Dropped as a repeat; the skill-name check reads that text
  the same way.
- **Part 3 = 76780 (A, v3), 76781 (B, v2)**, submitted 21:30 on commit 14fd937;
  queue empty and endpoint 200 before the submit. The 20:07 reminder was lost
  with its session, so the slots were idle from 18:51.
- Left after part 3: 2 parts for A (v4, v5), 3 for B (v3, v4, v5).

### 2026-12-25 00:42 — Part 3 done, part 4 running (76786, 76787)

- **Part 3:** A = 76780 COMPLETED, 3 h 09 min, paused by the time guard in
  round 4 before v4's episodes. B = 76781 COMPLETED, 2 h 05 min, paused in
  round 3 before v3's episodes. No failed job; no "claims could not be
  extracted" in either log.
- **A v3 rejected:** progress 0.00 on all five seeds (gate -0.4429 against
  v1's 0.3647). From the saved per-step checks: every seed reached the
  top-left match at action 4, the level did not clear, and 120-180 of the
  139-200 actions of each episode ended in that same state. So one untested
  wrong goal (r3-e5, r3-e7) cost the whole round.
- **A v4 repeats that goal in other words:** `pattern_diff` (r4-e5) and step 4
  ("Click only those blocks. If the list is empty, the pattern matches").
  E1 saw 0 goal states: the extraction filed the lines as `count`, `location`,
  `skill_output` and `other`. The repeat check did not match it to r3-e5
  either. Expect v4 near 0 as well. Not changed mid-run.
- **B v2 accepted:** 0.50, 0.50, 0.50, 0.50, 1.00 (mean 0.60, gate 0.3490
  against v0's 0.1183). **First clear of this experiment:** seed 5, step 21,
  bar 6/64 at the clear, tile clicks (row, col) (40,40), (46,38), (54,38),
  (46,54), the shortest solution. By luck: the player was turning every block
  cyan ("convert all maroon in yellow to cyan") and the four right ones came
  first. v2 only deletes an unused skill, so neither Fix E nor C3 caused it.
- **B v3:** 3 of 3 edits kept, no goal states; r3-e2 cites a measured step.
- **Part 4 = 76786 (A, v4), 76787 (B, v3)**, submitted 00:39 on commit
  14fd937; queue empty and endpoint 200 before the submit.
- Left after part 4: 1 part for A (v5), 2 for B (v4, v5).
- For the final report: a goal check that compares two regions of the frame
  (copy goals) would have rejected this goal: 1 match without a clear was
  already in v1 seed 1, and v3 adds five more episodes.

### 2026-12-25 09:42 — Part 4 done, part 5 running (76797, 76798)

- **Part 4:** A = 76786 COMPLETED, 3 h 29 min, paused by the time guard in
  round 5 before v5's episodes. B = 76787 COMPLETED, 3 h 37 min, paused in
  round 4 before v4's episodes. No failed job; no "claims could not be
  extracted" in either log. The slots were idle from 04:17 to 09:36 (the
  04:11 reminder did not run).
- **A v4 rejected:** 0.00 on all five seeds (gate -0.4582). Same as v3: every
  seed reached the top-left match at action 4 without a clear, and 155-185 of
  each episode's 176-200 actions ended in that state.
- **B v3 rejected:** 0.25, 0.50, 0.50, 0.50, 0.50 (mean 0.45, gate 0.0526
  against v2's 0.3490).
- **B v4 states a wrong goal that E1 can measure but was never asked to:**
  `goal_hint`: "The goal is to convert all maroon (9) blocks inside the yellow
  (4) region to cyan (8)." The extraction filed it as `goal_requirement`, so
  there was no `goal_state` claim. Counted from the saved per-step checks: all
  8 blocks cyan was reached 53 times in 14 of Run B's 20 episodes without a
  clear, and at the one clear 4 of 8 were cyan. E1 would have had to reject it.
- **C3 let it through too:** both edits cite "seed 5 step 21, level cleared",
  a real line that does not support the claim (the lucky clear of part 3).
- **A r5-e5 dropped, by the older fact-check, not by E1:** "If the pattern
  matches ... and the bar is full of lime, the level is complete." Also filed
  as `goal_requirement`. v5 = v1 + the skill `bar_progress` (r5-e4), whose
  rationale treats the bar as the goal; the skill text does not.
- **Leak check:** the win rule's text is in no harness, rejected-edit store,
  analysis or proposal of either run.
- **Part 5 = 76797 (A, v5), 76798 (B, v4)**, submitted 09:36 on commit
  14fd937; queue empty and endpoint 200 before the submit.
- Left after part 5: none for A, 1 for B (v5).
- **Watch:** B's longest episode is 215 min, so v5 needs 323 of the 340 min.
  If an episode of v4 takes more than 226 min, the time guard will refuse to
  start v5; that would need the owner's decision.

### 2026-12-26 14:06 — Run A finished, Run B's last part running (76899)

- **Part 5:** A = 76797 COMPLETED, 2 h 58 min, **Run A done** (5 rounds, 16.6 h
  over 5 parts, best v1). B = 76798 COMPLETED, 3 h 24 min, paused by the time
  guard in round 5 before v5's episodes. No failed job; no "claims could not be
  extracted" in either log. The slots were idle from 2026-12-25 13:00 until the
  owner wrote on 2026-12-26 14:01.
- **A v5 rejected:** 0.75, 0.75, 0.75, 0.50, 1.00 (mean 0.75, gate 0.4228
  against v1's 0.3647). Progress ties, so the gate falls back to cost: v5 is
  cheaper, but its worst episode drops 0.1709, over the 0.1 allowed.
- **Run A's only clear:** v5 seed 5, step 83, last tile click (row 38, col 54).
  Luck again: the player was clicking the 8 blocks over and over to fill the
  bar. `bar_progress` was used in 17-105 turns of every episode, so a skill
  that never says "this wins" still steers the player to the bar.
- **B v4 rejected:** 0.50 on all five seeds (gate 0.1088 against v2's 0.3490).
  Every seed turned all blocks cyan by action 8-11, no clear, and all five
  ended on the token cap after 51-122 actions.
- **E1 dropped its first goal live (B, round 5, attempt 2, r5-e2):** "The goal
  is to convert all 8 maroon (9) blocks inside the yellow (4) region to cyan
  (8).": reached 63 times in 19 episodes without a clear; not true at 1 of 1
  clears. Recounted from the saved per-step checks: 63 and 19. Almost the same
  line passed in round 4, because the extraction filed it as
  `goal_requirement` then.
- **B round 5, attempt 1:** all 3 edits dropped as repeats, so the round used
  its second attempt. v5 = v2 + the skill `check_target_blocks` (r5-e1).
- **Part 6 = 76899 (B, v5, its last)**, submitted 14:01 on commit 14fd937;
  queue empty and endpoint 200 before the submit.

### 2026-12-26 17:45 — Both runs finished, final report posted

- **Part 6:** B = 76899 COMPLETED, 3 h 04 min; **Run B done** (17.4 h over 6
  parts, best v2). v5 rejected: 0.50, 0.75, 0.50, 0.75, 0.75 (mean 0.65, gate
  0.2377 against v2's 0.3490). #23's job 76902 ran next to it from 14:16 (10
  CPUs, 30 GB), so my note that the two could not run together was wrong for
  its new, smaller size.
- **Report:** `results/issue24/final_report.md`, script
  `analysis/issue24_report.py`, data `results/issue24/report.json`.
- **Main result:** offline, contradicted goals past Validate fell 25 -> 8 and
  19 -> 8 of 30. Live, E1 caught 1 of 7 wrong goal lines: 6 of the 9 goal lines
  were never labelled `goal_state`. Clears 1/30 in each run (#22's Run A: 8/30).
- **Run A's clear has the same ten clicks in the same order as #22's Run A v3
  seed 1 and v4 seed 2.** Run B's is a new order, the 4-click solution.
- The hand list of goal lines matches the logs in all 9 cases. 622 checks pass.
  Earlier run folders on TC1 and here: no file changed since 2026-12-23.
- Open: the owner's OK for a PR (stacked on #22's branch, which has no PR yet).
