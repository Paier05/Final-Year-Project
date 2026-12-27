# Work Log — Issue #25: Evolve-harness v10: Fix F on ls20, ft09 and vc33, played past Level 1: a skill archive, a compose edit, and skills in cleared vs failed levels

**Issue:** https://github.com/Paier05/Final-Year-Project/issues/25
**Branch:** `experiment/25-evo-harness-v10-fix-f` (stacked on #23's branch, at 2fc5f64)
**Started:** 2026-12-27

## Understanding the issue

The loop can add, edit, delete and merge skills, but it has never built one
skill out of others, the Meta LLM never sees the skills of rejected versions
again, and Analyze does not say which skills were used in cleared and which
in failed levels. Fix F adds three things to #23's run (same three games, 15
rounds, 400 moves, played past Level 1, Fix B/C/D/E off):

- **F1, skill archive:** every distinct skill of every *played* version, in
  `skill_archive.jsonl`; at most 8 that the parent does not have are shown to
  the Meta LLM (6,000 characters), and an `add` with `from_archive` restores
  one.
- **F2, compose edit:** a new skill that must call two or more existing or
  just-imported skills, with a compose check in Validate (`compose_weaker`).
- **F3, skills in cleared vs failed levels:** per level, over every episode
  of the run so far, which skills were called in episodes that cleared the
  level and in those that did not; counts only, 3,000 characters.

Also one change to the budget: 4 h per episode (#23: 3 h 40) with a time guard
for episode batches of min(longest x 1.5, longest + 15 min).

Before the run: the F3 tables on #23's episodes, and an offline replay (20
Meta outputs per game with the F1 and F3 sections). Then a smoke job, the
run in 6-hour parts on TC1, the final check, the report, the PR.

## Plan

1. Config `config_evolve_25.yaml` = #23's as it ran + the 4 h limit, the
   guard margin and `fix_f`; no `control`. Run dirs `runs/<game>-v10`.
2. Time guard for episode batches (`evolve/checkpoint.py`).
3. Which skill made which call and which action: nested calls and the actions
   inside each call (`evolve/action_loop.py`, `evolve/replay.py`).
4. F3 (`evolve/level_split.py`), then the F3 tables on #23's episodes.
5. F1 (`evolve/skill_archive.py`): the file, the section, `from_archive`.
6. F2: the edit (`evolve/edits.py`), the compose check (`evolve/compose.py`),
   Validate's order and the repeat-check exemption.
7. Meta prompt: two format lines, one guidance line, the two sections.
8. Measures: edits by type, composed skills and calls to them against direct
   calls to their parts, section sizes.
9. Tests (`scorer/tests25.py`, in the self-test), smoke stage and job.
10. Offline replay (`analysis/issue25_replay.py`); post both tables.
11. Upload to `~/evo-harness-25`, smoke job, part 1; then one part at a time.
12. Final check, report, PR.

## Progress log

### 2026-12-27 — Branch created; what #23's final data changes

- **Base:** #23's tip 2fc5f64 (finished, final report posted). No #23 job is
  left, so both TC1 job slots are free.
- **The issue's counts are from #23's part 10.** With all 15 rounds in: 13
  evolution episodes reached Level 2 (the issue: 8), and ft09 has clears (v8,
  v9, v11, v15; the issue: none). For the offline replay this means ft09's
  input must come from a round before its first clear (round 8 or earlier) to
  use the score split as the issue asks.
- ft09's v1 was measured again after round 10 (#23's log); the archive holds
  the second measurement, `archive.before_remeasure.json` the first.
- All of #23's run directories are already on this machine.

## Open questions / risks

- The Meta LLM may ignore the new edits; the offline replay measures that
  before any cluster time is spent.
- Five seeds per version; the seed does not change the level (#18, #23), so
  a cleared/failed split shows the model's randomness, not different tasks.

## Summary (fill in at the end)
