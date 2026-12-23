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
