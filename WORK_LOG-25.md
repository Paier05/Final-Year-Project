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

### 2026-12-27 — Fix F built, off by default (accce37 … 18b7c89)

- **What I did:** config, time guard, call tracing, F3, F1, F2, the Meta
  prompt, the measures, tests, smoke checks, job scripts. Without `fix_f` in
  the config nothing changes: #23's config builds the same Meta prompt as
  before (tested), and the whole older self-test passes (718 checks with the
  new ones).
- **Time guard:** an episode batch needs min(longest x 1.5, longest + 15
  min); stages keep x 1.5. With the longest batch at 4 h 05, a part needs 260
  of its 340 min, so at most 80 min of stages fit before a batch.
- **Decisions the issue leaves open** (each is in the module's text too):
  - *F3, one level per cell:* a level change ends its cell, so a cell's level
    is the levels completed after the cell before it, plus one.
  - *F3, "no clear yet"* is decided over the whole run, not per skill: once
    any episode cleared the level, every skill is split by cleared / not.
  - *F3, score split:* cut between two different scores, as near to half as
    possible; of two equal cuts the smaller top group; equal scores, no split.
  - *F1, ranking:* all levels cleared by an episode that called the skill
    count, divided by all episodes that had it (as the issue words it).
  - *F1, the test of a restored skill:* the edit's own; else the one it passed
    Validate with when it was first added; v0's skills and promoted helpers
    never had one, so their skill test is "n/a" instead of a failure.
  - *F2, parts* must be the parent's or restored in the same set, not a plain
    add of the same set (the issue names only those two).
  - *F2, order:* a compose edit listed before the import of its part waits for
    it, as edits that fail only the skill-name check already do.
  - *Repeat check:* a restored skill let through for a compose edit is dropped
    as a repeat after all if no compose edit that uses it passes; the rest of
    the set is then checked again without it.
  - *Compose check:* what changes after every action (the step bar) counts on
    neither side; a level that the parts' own actions cleared must be cleared
    too. With no cell that called every part (always so for a part just
    restored), a stand-in runs each part once in the start / middle / late
    states, flagged `no_shared_cell`.
- **A limit of the compose check, found while testing:** a part whose actions
  changed nothing in the test cells (a move into a wall) is not missed if the
  composed skill leaves it out. My first test composed "up, then left" where
  left was blocked, and the version without "left" passed, correctly by the
  rule. The test now uses two moves that both act.

### 2026-12-27 — F3 on #23's episodes: no skill separates cleared from failed levels

- `analysis/issue25_f3.py` -> `results/issue25/f3_issue23.md`. Evolution
  episodes: ls20 45 (6 cleared Level 1), ft09 75 (5), vc33 55 (2). Level 2 was
  reached by 13 and cleared by none, so it has no split.
- The plain counts mislead: an episode that clears Level 1 leaves it early and
  so calls everything less (ft09 `block_state`: 64 calls against 181). I added
  calls per 10 actions, Fisher's test on called / not called and a permutation
  test on the rate. The Meta LLM's section keeps the issue's counts only.
- Of the 22 skill-levels with both groups in the evolution episodes, none has
  p < 0.05. With the final check's episodes added, one does (vc33
  `game_state`, rate, p = 0.04), about what chance gives over that many tests.
- Left out: #23's control episodes. They played #18's harnesses, which cleared
  Level 1 in 5 of 5 on ft09 and vc33, but with other prompts and other skills.

### 2026-12-27 — Offline replay started; I overloaded the endpoint once

- Inputs: ls20 round 15 (parent v1, 2 of 5 cleared), ft09 round 8 (parent v1,
  no clear in the run yet, so split by score), vc33 round 14 (parent v6, 1 of
  5). Each rebuilt input has exactly the length #23 recorded for the call it
  sent; then the two sections and the new prompt lines are added (+6,200 to
  +8,200 characters).
- ft09 uses v1's *first* evaluation: the second came after round 10.
- The flash model still answers HTTP 500, so the replay uses the 27B, as #23.
- **Mistake:** I started with 12 calls at once (30,000 tokens in each). The
  endpoint stopped answering even an 8-token request within 60 s. I stopped
  my draw, the endpoint recovered at once (0.5 s), and it now runs with 5, as
  #22's replay did. Finished outputs were kept.

### 2026-12-27 — Offline replay: no compose edit in 60 outputs

- 60 of 60 outputs, all readable (`results/issue25/replay/`). Compose edits:
  0. Archive imports: 3 (ls20 1, ft09 2), all dropped as `repeat`. So no
  compose edit from the real model has reached the compose check yet.
- The model does not combine skills in other ways either: 0 of its 41 plain
  skill adds call a skill of the current harness (counted from the AST and by
  text search), and 9 reuse an archived skill's name with new code.
- **Why a lone import fails:** nearly every archived skill comes from a
  rejected version, whose edits are in the rejected store. The issue exempts
  an import only when a compose edit in the set uses it. I kept the rule and
  did not add a hint to the prompt (the issue fixes the prompt's new lines).
- **Decision:** go on with the smoke job and part 1 as the issue says. Part 1
  is mostly round 0 (v0's evaluation), which does not depend on the Meta
  prompt, so it is not wasted if the owner changes the prompt after this.
- My replay script first lacked an argument of the state-change check; the
  one output it hit was checked again after the fix.

### 2026-12-27 — Smoke job passed; parts 1 and 2 submitted

- Smoke job 77038 (commit 987d0d3, 20 min 7 s, exit 0): test suite and all
  preflight checks passed for ls20, ft09 and vc33; 0 files changed in the
  earlier runs' directories. ls20 has no forced Level-1 clear (no scripted
  solution in the tests); ft09 and vc33 cover that check.
- Part 1 = job 77048, started 23:31 on TC1N04. Part 2 = job 77049, chained
  with `--dependency=afterany:77048` because the owner asked for one more job
  so that the run goes on overnight. The endpoint gave HTTP 200 twice (0.5 s)
  just before. Nobody reads the endpoint before part 2 starts; the runner's
  own model check at the start of a part covers it.
- **Decision:** the Meta prompt stays as the issue has it. I raised the replay
  result with the owner; no change was asked for. If it changes later, round 0
  stays valid and rounds from 1 on would be replayed.

### 2026-12-28 — Parts 1 and 2 done (rounds 0 and 1); 48-hour jobs from part 3

- Part 1 (77048, 23:31 to 03:36) played round 0, part 2 (77049, 03:36 to
  07:42) round 1; both exit 0, models 27B for player and Meta throughout. All
  three games are paused at round 2 with the candidate v2 written.

  | game | v0: progress, L1 clears | v1: progress, L1 clears | gate |
  |---|---|---|---|
  | ls20 | 0.6914, 1/5 | 0.5543, 0/5 | rejected |
  | ft09 | 0.6000, 0/5 | 0.5000, 0/5 | rejected |
  | vc33 | 0.3333, 1/5 | 0.0667, 0/5 | rejected |

- No compose edit and no archive import in the live rounds so far.
- 24 of 30 episodes ended on the 4 h limit (ls20 10/10, ft09 9/10, vc33
  5/10), at actions 118 to 380. #23 over its whole run: ls20 43/45, ft09
  70/75, vc33 9/55. So the 20 extra minutes do not change that pattern.
- **Owner (2026-12-28):** the quota is now 48 hours; run with that limit.
  Checked on TC1: the account has QoS `q_ug1x48` (48 h, 40 CPUs, 128 GB, no
  minimum). Still 18 CPUs, 60 GB and no GPU: the runners wait for the model.
- **Deviation from the issue:** it asks for 6-hour parts.
- **Trap found before submitting:** the runner takes the smaller of the job's
  limit and the config's `stop_by_min` (340), so a 48-hour job would have
  stopped after 5 h 40. The config cannot be changed within a run (its hash is
  the run's identity). New option `--stop-by-min`; `cluster/job_v10.sh` passes
  2880 / 2860 min. Nothing about the experiment changes.
- **Estimate:** a full round took 4 h 05 in both parts, so 11 rounds (2 to 12)
  fit, about 45 h. Rounds whose edits are all dropped take minutes; #23 had 7
  (ls20), 1 (ft09) and 5 (vc33) of them in 15, so ls20 and vc33 may get
  further.
- **Risk:** a long model outage ends the job early, and one 48-hour job then
  loses more than a 6-hour part did. The state on disk is safe either way.

- **Part 3 = job 77074** (QoS `q_ug1x48`, 48 h, commit cf5b5ec), started
  2026-12-28 10:48:42 on TC1N03; SLURM ends it 2026-12-30 10:48 at the latest.
  All three games resumed at round 2 on the 27B with "time limit=2880, stop
  by=2860". Model probed first: HTTP 200 three times.
- Tests before it: whole suite, 1 of 24 pieces failed (`t18_final`: the test
  builds the arguments by hand and lacked the new `stop_by_min`); test fixed,
  that piece then passed (21 checks).
- Expected: round 12 done around 2026-12-30 08:00.

- **Part 4 = job 77076**, queued 2026-12-28 11:44 with
  `--dependency=afterany:77074` (owner: "yes just queue it"), same script and
  commit. It plays what part 3 leaves, about rounds 13 to 15 (12 h, so until
  about 2026-12-30 20:00). It does not run the final check: that is
  `MODE=final_check`, a separate job. No code upload to `~/evo-harness-25`
  while these two jobs are pending or running.

### 2026-12-30 — Model outage cut part 3 short; part 5 = job 77362

- Part 3 (77074) ran 28 h 39 min, to 2026-12-29 15:28. The 27B's server failed
  ("EngineCore encountered an issue", then HTTP 503), and the runners stopped
  after 5 failed calls in a row, as designed. Part 4 (77076) started at once
  and ended after 13 s: "not served by" the endpoint. Nobody was watching, so
  about 19 h were lost. This is the risk noted when the 48-hour jobs began.
- State: ls20 finished (15 rounds, parent v0). ft09: 12 rounds, parent v10
  (0.75). vc33: 10 rounds, parent v5 (1.20). No problems found by
  `--stage status`; no locks left; the 42 failed calls are all from the outage,
  in the batches that are replayed (ft09 round 13, vc33 round 11).
- **vc33 v5: 5/5 Level-1 clears, and seed 4 cleared Level 2 at action 27.** One
  accepted edit, the `strategy` prompt, which now names the two buttons at
  (61,25) and (61,33). These come from the player's own episodes on Level 1.
- Fix F: no compose edit; one import (`button_map@9178cfaf`, vc33 round 7),
  dropped as `repeat`.
- 2026-12-30 10:52: the 27B answered again but was not in the model list at
  first; a minute later it was. Tested with the run's client: ten calls of
  11,000 tokens at once, all done in 29 s; then three more HTTP 200.
- **Part 5 = job 77362**, 48 h limit, started 10:54:44 on TC1N06, commit
  cf5b5ec. It replaces part 4, which the owner had asked for. Remaining: ft09
  rounds 13 to 15 (until about 23:00), vc33 rounds 11 to 15 (until about
  2026-12-31 07:30).

### 2026-12-30, final check queued (job 77373)

- **Final check = job 77373** (`MODE=final_check`, 48 h limit, commit cf5b5ec),
  queued at 14:06 at the owner's request, behind part 5 with
  `--dependency=afterany:77362`. Seeds 6 to 10, versions v0, best@r5, best@r10
  and best@r15 of each game; a version that is named twice is played once.
- To play: ls20 v0 only (all its snapshots are v0); vc33 v0 and v5; ft09 v0, v4
  and v10; plus best@r15 of ft09 and vc33 if rounds 11 to 15 accept a new
  version. At about 4 h per version: 12 to 16 h, set by ft09.
- `afterany` starts it even if part 5 stops early. A game that has not reached
  round 15 then has no best@r15 snapshot: its check stops with an error before
  any episode is played, and `--resume` continues it later.
- Checked before submitting: part 5 running for 3 h 11 min, ft09 on round 13
  and vc33 on round 11; two probes of the 27B, both HTTP 200.

### 2026-12-31, run and final check finished; report

- Part 5 (77362) ended 2026-12-30 23:07: ft09 and vc33 finished round 15. The
  final check (77373) ran from then to 2026-12-31 11:10. Both exit 0, no failed
  model calls that stopped anything. Jobs in all: 61 h plus the 20 min smoke job.
- All 943 files of `runs/<game>-v10` and `runs/final_check_v10` are copied back;
  every checksum equals TC1's.
- Results: ls20 v0 0.69, no better version; ft09 v10 0.75 (0/5), new seeds
  0.70 (0/5); **vc33 v5 1.20 (5/5, Level 2 1/5), new seeds 1.40 (5/5, Level 2
  2/5)**. In #23 no episode cleared Level 2 (32 reached it).
- Fix F: 0 compose edits in 94 Meta edits; 2 imports, one dropped as `repeat`,
  one played (ft09 v13, rejected). No played skill calls another skill.
- **Why ft09's import passed the repeat check without a compose edit:** the same
  code had been rejected as a rule's promotion (type `promote`), and the check
  compares only edits of the same type (since #16). That is "the current rule"
  the issue refers to, so not a fault in Fix F. Left as it is. The module text's
  "the same code counts as the same edit however it comes in" does not cover
  promotions.
- **F3:** 18 skill-and-level pairs tested, one p < 0.05 (`grid_region`, calls per
  move, vc33 Level 1, p = 0.003). Within v0 to v4 and within v5 and its children
  it is 0.65 and 0.63, so it reflects the versions, not the skill's use.
- **Checked because it looked odd:** ft09 v15 seed 1 cleared Level 1 at move 4
  (human: 43). It compared the grid with the reference pattern and clicked the
  four blocks that differed.
- Report: `analysis/issue25_report.py` (it reuses #23's definitions and its
  saved numbers) writes `results/issue25/report.json`, `tables.md` and the
  figures; `results/issue25/report.md` is written by hand from them.
- Whole test suite on f066a1f (the code TC1 ran, plus log entries): 24 pieces,
  744 checks, none failed.

## Open questions / risks

- The Meta LLM may ignore the new edits; the offline replay measures that
  before any cluster time is spent.
- Five seeds per version; the seed does not change the level (#18, #23), so
  a cleared/failed split shows the model's randomness, not different tasks.

## Summary

- **What was built:** the skill archive (F1), the compose edit with its check
  (F2), the counts of skills in cleared vs failed levels (F3), a time guard that
  lets 4 h episodes run, and `--stop-by-min` for 48-hour jobs.
- **Result:** Fix F was hardly used: no compose edit in 60 replay outputs or 94
  live Meta edits, one archive import played (rejected version). Composing skills
  is therefore still untested. F3 changed no visible decision.
- **vc33 v5** is the first version to clear Level 2: 3 of 10 episodes, with Level
  1 cleared in 10 of 10. It came from an ordinary prompt edit, not from Fix F.
  ls20 and ft09 ended no better than in #23.
- **Deviations from the issue:** 48-hour jobs from part 3 on (owner); ft09's round
  13 and vc33's round 11 replayed after a model outage of about 19 h; the 27B for
  player and Meta LLM, as in #23, because the flash model answers HTTP 500.
- **Not done:** no change to the Meta prompt or the import rule after the replay
  (raised with the owner, no change asked for); no control run (as the issue says).
