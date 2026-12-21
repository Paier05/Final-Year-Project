# Work Log — Issue #23: Evolve-harness v8: ls20, ft09 and vc33 for 20 rounds, 500 moves and no other limits: does a longer run clear Level 1 with fewer tokens?

**Issue:** https://github.com/Paier05/Final-Year-Project/issues/23
**Branch:** `experiment/23-evo-harness-v8-20-rounds-500-moves`
**Started:** 2026-12-21

## Understanding the issue

(to be filled before any code: see the first progress entry)

## Plan

(to be filled before any code)

## Progress log

### 2026-12-21 — branch created

- What I did: read the issue, `github_issue_workflow.md`, and #18's and #22's
  branches. Created this branch from #22's head (bf5e231), as the issue asks
  ("stacked on #22's branch").
- Why: nothing is merged yet; #22's branch is the newest code.
- Result / what I found: #18's code (`config_evolve_18.yaml`,
  `cluster/job_v6.sh`, `evolve/measures.py`, `evolve/final_check.py`, the
  `best@rS` snapshots, `scripts/plot_final_check.py`) is only on #18's branch
  (stacked on #17, a sibling of #20/#22). The issue builds on all of it, so
  #18's branch has to be merged in. A trial merge gives 5 conflicts
  (`evolve/analyze.py`, `evolve/loop.py`, `evolve/selftest.py`,
  `evolve/smoke.py`, `evolve_run.py`), each one where #18 and #20/#22 added
  separate things at the same spot. Aborted to commit this log first.
- Next step: fill in Understanding and Plan, then merge #18's branch.

## Open questions / risks

- The working tree has untracked files from earlier sessions (`.vscode/`,
  `experiments/`, `results/round*_*.log`, `results/run_info.json`, `runs/`).
  They are not part of this issue and are left alone (not added, not
  deleted), as on #18–#22.

## Summary (fill in at the end)
