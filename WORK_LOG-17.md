# Work Log — Issue #17: Evolve-harness v5 on ft09: Fix B — tell the Meta LLM plainly how each win happened

**Issue:** https://github.com/Paier05/Final-Year-Project/issues/17
**Branch:** `experiment/17-evo-harness-v5-ft09-tc1`
**Started:** 2026-12-01 22:51

## Understanding the issue

#16 ran the evolve loop on ft09 and vc33 (Level 1, 5 seeds, 5 rounds). vc33
is cleared, so #17 runs **ft09 only**, with everything else as in #16, plus
one change (Fix B) to what the Meta LLM reads.

After #16's ft09 win (v4, round 4, seed 5) the Meta LLM took the player's
last notes ("progress = 58/64", "Goal: fill progress bar") at face value. In
fact that episode hit a game over at step 33, the harness restarted the
level, and the clear came 4 actions later with the bar almost empty. The
notes were from the attempt that failed.

Fix B: for every cleared episode, the Analyze report gets a "How the clear
happened" block, measured from the frames and the per-step game state:
clear step, game overs and restarts before it, actions after the last
restart, the bar's fill at the clear and at the last restart, and a warning
when the player's last notes are older than the last restart. Observations
only, deterministic, no game knowledge, placed before that episode's notes.
Nothing in the whole Meta LLM input may show the board at (or just before)
the clear, the final frame, or the board diff from the restart to the clear.

Run directory `runs/ft09-v5`; #16's run directories are not touched.

## Plan

1. Branch, this log.
2. `evolve/clear_block.py`: the clear facts and the block, from the
   trajectory and frames; the bar from the every-step detector (#16's
   frame-diff code), no hard-coded location.
3. Analyze: the block in every cleared episode's digest, before its notes
   (parent and rejected-child episodes); take the clearing step out of the
   frame evidence ("level cleared at step N"); hide the values of anything
   between the last restart and the clear. Switched on by #17's config only,
   so #14–#16 configs behave as before.
4. Meta prompt: one line saying the block exists (only with #17's config).
5. `config_evolve_17.yaml`, tests (`scorer/tests17.py`): the issue's six
   tests, the leak test extended, old configs byte-identical.
6. Check on #16's saved data (no new play): the seed-5 block, vc33's cleared
   episodes, and the full Meta input the seed-5 win would now produce. Post,
   **wait for the user's answer**.
7. TC1: credentials, `MyTCinfo`, upload, smoke check, part 1.

## Progress log

### 2026-12-01 22:51 — Preconditions, branch

- What I did: checked the remote and `gh auth status` (Paier05, repo scope);
  read the issue (no comments yet), the workflow file, `WORK_LOG-16.md`, the
  Analyze, frame-evidence, frame-diff and Propose code, and #16's saved ft09
  run.
- Result / what I found:
  - Untracked files unrelated to this issue (`.vscode/`, `experiments/`,
    `results/round*_ls20.log`, `results/run_info.json`, `runs/`), as at the
    start of #15 and #16. Left untouched.
  - No PR is open for #16, so this branch is **stacked on
    `experiment/16-evo-harness-v4-ft09-vc33-tc1`** (82374dd), as #16 was on
    #15.
  - #16's ft09 run has **4 clears**, not 1: v1 round 1 seeds 1 and 5, v3
    round 3 seed 4 (v3 rejected), v4 round 4 seed 5. All four had at least
    one game over before the clear (1, 1, 5 and 1). The win the issue
    describes is **v4, round 4, seed 5**: game over at step 33 (the bar
    full), the harness restarted the level, steps 34–36 were clicks planned
    for the old board, step 37 (`auto_solve`'s first click) cleared it.
  - Its last notes are turn 9's ("29 effective clicks done, progress =
    58/64", "Goal: fill progress bar to 64 lime"). Turn 10's code set new
    notes at its end, but its first click cleared the level and the cell
    stopped before that line ran, so the recorded notes never changed.
  - **A leak already in #16's input.** The round-5 Meta LLM input (after
    that win) has, in the best-episode excerpt, the player's turn-10 reply
    listing all nine blocks' colours one step before the clear, and the
    clearing step's effect string with its colour counts (`536x 9->4, 476x
    8->4`). Fix B has to remove these, not only add the block.
  - The frame evidence of a version with a clear has one "regular" region
    covering the whole screen (rows 0–63, cols 0–63, 100 % of steps): the
    clearing step changes ~3500 cells and pools everything into one cluster.
    Taking the clearing step out (as the issue asks) also fixes this.

## Open questions / risks

## Summary (fill in at the end)
