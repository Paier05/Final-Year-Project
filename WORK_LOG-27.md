# Work Log — Issue #27: Evolve-harness v11: Fix G on ls20, ft09 and vc33 — keep the text that cleared a level, show the player rare changes, and make skills work beyond Level 1

**Issue:** https://github.com/Paier05/Final-Year-Project/issues/27
**Branch:** `experiment/27-evo-harness-v11-fix-g` (stacked on #25's branch, at 7b2e2f0)
**Started:** 2026-12-31

## Understanding the issue

#25's saved runs show a different problem per game: vc33 threw away the text
that had cleared a level, ls20's player never noticed the one screen change
that matters, and ft09's skills only fit Level 1. Fix G has one part for each:

- **G1:** once a version clears a level in at least 3 of 5 episodes, the
  prompt lines earlier Meta edits wrote are protected for its descendants. An
  edit may add lines or put `On Level N:` in front of one; anything else is
  dropped as `protected_text`. New edit type `append`.
- **G2:** a KEY CHANGES ON THIS LEVEL block in the player's turn message:
  regions that changed on few actions and that the block's own move (or the
  click) does not explain, measured by code, plus one neutral procedure line.
- **G3:** code checks which skills use fixed rows and columns and which fail on
  a later level; the Meta LLM is asked outright to make those general; an edit
  that changes what they do on Level 1 is dropped as `level1_broken`.

The run: three games, the best version of each as the start, 5 rounds plus
round 0, then a final check on seeds 6-10.

### The owner's decisions (2026-12-31, in chat, on the issue's three questions)

1. **Start versions:** continue from the best version of each game.
2. **All three fixes together.**
3. **Fix F stays ON.** The issue recommended off, so this is a deviation from its
   text: the skill archive, the compose edit and the cleared/failed section are
   kept exactly as in #25.

## Plan

1. Config `config_evolve_27.yaml` = #25's + `fix_g`, 5 rounds, the 27B named
   directly; start harnesses copied into `baselines/issue27_start_<game>/`.
2. G1 (`evolve/protected.py`): which lines are protected, the check, the
   `append` edit, the Meta section, the repeat check's view of protected text.
3. G2 (`evolve/key_changes.py`): the block, built on `evolve/frame_evidence.py`.
4. G3 (`evolve/general_skills.py`): fixed positions, the other-level check, the
   Meta section, the Level-1 check.
5. Join them to the loop, the measures, tests (`scorer/tests27.py`), leak tests.
6. Offline tests G1, G2, G3 (`analysis/issue27_offline.py`), counts posted on
   the issue. **Then stop: no cluster job before the owner's go-ahead.**
7. After the go-ahead: smoke job, run, final check, report, PR.

## Progress log

### 2026-12-31 — Branch created, decisions recorded

- **What I did:** read the issue, #25's log and the code; branched from #25's
  tip, because #25 is not merged and this run builds on its code.
- **Why not from `main`:** the workflow says `main`, the issue says "stacked on
  #25's branch". The issue is the more specific one.
- **Next step:** config and G1.

### 2027-01-01 — Fix G built and tested; the offline tests' inputs built

- **Config and starts:** `config_evolve_27.yaml` = #25's plus `fix_g`, 5 rounds,
  and the 27B named directly (#25's config named another model, was down, and
  fell back to the 27B for the whole run). The start harnesses are
  `baselines/issue27_start_ft09` (#18's v8, only the task sentence replaced)
  and `baselines/issue27_start_vc33` (#25's v5 as it was). ls20 starts from v0.
- **G1** (`evolve/protected.py`). Decisions the issue left open:
  - "Written by earlier Meta edits" = a prompt line that is not in the seed
    harness. A line stays the same line if only its spacing or list marker
    changes, and it may move to another prompt. Steps are not covered.
  - Protected text is left out of what the repeat check compares and the
    fact-check reads: an edit must resend it, so it cannot count against it.
  - An edit dropped as `protected_text` is never matched by the repeat check.
    Found while testing: otherwise the corrected version of that edit, the one
    the drop message asks for, would have been dropped as a repeat.
- **G2** (`evolve/key_changes.py`). Decisions:
  - The neutral line stands under the turn procedure and is not a step, so the
    Meta LLM cannot edit it and the step numbers do not move.
  - Too long: values go first, then whole lines. A cleared level starts the
    block afresh. Cost: 0.13 s per turn after 282 actions.
- **G3** (`evolve/general_skills.py`). Decisions:
  - One outcome added to the issue's three (error, returns nothing, changes
    nothing): **a list whose items are all the same**, when it was not so on
    Level 1. On ft09's Level 2 `get_reference_pattern` and `check_blocks` do
    not fail, they return the same value for every position. Without this rule
    only `apply_pattern` would have been named.
  - Skills are called with the arguments the player used, taken from replays.
  - `level1_broken` applies only to edits of the skills the section names: for
    any other skill, correcting a wrong position changes Level 1 on purpose.
- **Tests:** `scorer/tests27.py` (59 checks) and the whole self-test, 13 parts,
  all passed. The Meta and player prompts of every older config are byte for
  byte what they were before this branch (compared with the last commit).
- **Smoke and jobs:** #27's checks in `evolve/smoke.py`; `cluster/job_v11.sh`,
  `cluster/job_smoke_v11.sh`. Neither has been submitted.
- **Offline inputs** (`analysis/issue27_offline.py`; the pass rules were written
  into the file before the first model call):
  - G1: vc33 rounds 6-15, rebuilt to the exact length #25 sent, two draws each.
  - G2: 26 episodes with a touch, the issue's number; the block lists the
    change and the cell in all 26, and the message is otherwise the same.
  - G3: ft09's start harness with #23's five control episodes; the section
    names `apply_pattern`, `check_blocks` and `get_reference_pattern`.
- **Next step:** the 92 model calls, the counts, the issue comment.

### 2027-01-01 — Offline tests done: G1 and G3 pass, G2 meets its stop rule

- **Counts** (`results/issue27/offline/results.md`, posted on the issue):
  G1 0 of 20 prompt edits dropped as `protected_text`, all were appends; G2 4 of
  26 replies link the changes with the block, 0 of 26 without, p = 0.0625
  against the limit of 0.05; G3 4 of 20 outputs pass both checks.
- **G2 is a stop.** The block lists the right change and cell in all 26
  episodes, but 22 of 26 replies do not use it. Not changed on my own: the
  issue says to ask the owner.
- **Problems the tests found, fixed before the counts:**
  - An `append` whose LINES came as a JSON list was written into the prompt as
    the text of a Python list (11 of the first 24 appends). Now joined to lines.
  - The other-level check of a new skill (recorded only, it drops nothing)
    counted Level 1's positions hitting something on Level 2 as "works", and
    never tried the Level 2 positions the edit set writes itself. Now it tries
    the calls written in the edit set, and what the old skill does as well does
    not count. **This changed G3's rule after six outputs had been checked**;
    both counts are kept (4 of 20 now, 5 of 20 with the first rule).
- **Checked by hand:** the 26 `level1_broken` verdicts on ft09. The new skills
  return other lists or click other cells on Level 1, so the drops are right.
- **Deviation:** the computer ran low on memory and both background jobs were
  stopped after 8 of the 92 replies. The calls went on from there in short
  parts. The local ft09 preflight with the real model was not repeated; its new
  checks passed with a scripted player on ls20. The smoke job covers the rest.
- **Tests:** the whole self-test again after the fixes, 13 parts, all passed.
- **Next step:** the owner's decision on G2, then the go-ahead for the smoke job.

### 2027-01-01 — The owner's decision on G2: strengthen it, then test again

- **Decision (in chat):** do the recommended option first.
- **What changed:** while the block lists something, the turn message ends with
  "Begin your reply with one line that starts with "KEY CHANGES:" and says what
  a listed change could mean and which action would test it. Put that line in
  `notes` too." The same words for every game; switch `key_changes_ask`. The
  issue's own line after the turn procedure stays. **Deviation from the issue:**
  it asked for that one line only.
- **Why there:** the four replies that made the link in the first test did
  nothing with it, and none kept it in its notes. The notes are the only thing
  the player writes that it sees again.
- **Rules of the retest (G2b), committed before its first reply:** the same 26
  episodes, the same rule and limit, both conditions drawn again. Copying the
  block into the asked line could meet the first rule, so a second count is
  added: does the reply set out to test the link? I call the change effective
  only if that count is clearly higher too.
- The Meta prompt's description of the player names the request as well, so it is
  one sentence longer than in the G1 and G3 tests. Those were not repeated.

### 2027-01-01 — G2 tested again: the stop rule is cleared, the stricter count is not

- **Counts** (`results/issue27/offline/results_g2b.md`, posted on the issue):
  11 of 26 replies link the changes with the block and the request, 0 of 26
  without (p = 0.0005; the first test had 4 and 0). **0 of 26 set out to test the
  link**, the count I had added beforehand. All 26 write the asked line, 22 keep
  it in their notes, no reply lost its code block.
- **What I conclude:** the issue's rule allows the run. The player now notices
  the change, but does not act on it in that turn. Offline tests cannot show
  what it does later in the level; ls20's round 0 can.
- **Limits:** I read the replies myself, and the asked line shows the condition.
- **Tests:** the whole self-test after the change, 13 parts, all passed.
- **Next step:** the owner's go-ahead for the smoke job and the run.

### 2027-01-01 — Go-ahead for the cluster; TC1 not reachable yet

- **The owner's go-ahead (in chat):** submit the smoke job and, if it passes,
  the 48-hour run for ls20, ft09 and vc33. If the smoke job fails: stop and
  report.
- **Checked:** the 27B is listed and answers in 1 s; the branch is pushed.
- **Blocked:** TC1's port 22 times out, because the NTU VPN is not connected on
  this machine (as in #16 and #18). Nothing was uploaded or submitted.
- **Next step:** when the VPN is up: upload to `~/evo-harness-27`, smoke job.

### 2027-01-01 02:03 — VPN up; smoke job 77524 submitted

- **Checked first:** nothing queued, `~/evo-harness-27` did not exist, the model
  key stored on TC1 is the one given for this run (compared by hash).
- **Uploaded** commit edf9c48 to `~/evo-harness-27`; earlier folders untouched.
- **Smoke job = 77524**, 45 min limit, started 02:03 on TC1N07.
- **Next step:** if every check passes, submit `cluster/job_v11.sh`; if not,
  stop and report.

### 2027-01-01 02:30 — Smoke job passed; run = job 77527

- **Smoke job 77524** (commit edf9c48, 20 min 4 s, exit 0): whole self-test
  passed; three preflights with 71 checks passed, 0 failed, 7 not applicable;
  0 files changed in earlier issues' runs.
- KEY CHANGES in real play: in every turn message. On vc33 the player answered
  it in every turn that listed a change (smoke episodes I looked at); the short
  ls20 and ft09 episodes I looked at listed none.
- **Run = job 77527** (`q_ug1x48`, 48 h limit, commit edf9c48), started 02:30:31
  on TC1N07. At 02:33 all three games were in round 0, seeds 1-5 in parallel,
  ft09 and vc33 from their start harnesses.
- **Expected:** about 4 h per round, about 25 h in all (the issue's estimate).
- **Not submitted:** the final check (`MODE=final_check`). The issue plans it
  chained behind the run, but the go-ahead in chat named the smoke job and the
  run only. Asked the owner.
- **Next step:** one look after round 0 (from about 06:45), when asked.

### 2027-01-01 02:36 — Final check queued = job 77528

- The owner said yes. `MODE=final_check`, 48 h limit, commit edf9c48,
  `--dependency=afterany:77527`; v0 and best@r5 of each game on seeds 6-10.
- If the run ends before round 5 there is no best@r5 snapshot: the check stops
  with an error for that game (`evolve/final_check.py`) and must be queued again
  after the rest of the run.

### 2027-01-01 17:00 — Progress: rounds 0-2 done; G2 lists the lives counter

- Job 77527 on schedule (14.5 h, no model errors in the game logs), round 3
  running. Clears of 5 for v0/v1/v2: ls20 0/0/1, ft09 1/3/4, vc33 5/5/4. Parents
  now: ls20 v2, ft09 v2, vc33 v0. No Level 2 clear yet.
- **G2's target is out of reach:** round 0 has 0 of 5, so 6 of 10 is impossible.
- **Design fault in G2:** in 4 of 5 round 0 episodes the only region listed is
  the lives counter (rows 61-62, cols 59-63; 12 -> 8 -> 4 -> 0 cyan cells, game
  over at 0). 331 of 332 KEY CHANGES lines there call it a goal, target, exit or
  collectible. The offline tests could not show this: they only used the turn
  after a touch of the switch.
- Episodes of v0 with a switch touch: 1 of 5 now, 9 of 10 in #25 (p = 0.017,
  one-sided Fisher; chosen after seeing the data).
- **Decision:** leave the run as it is. Changing G2 mid-run would mix two
  versions. For a next issue: do not list regions that change when a life is lost.
- ft09 v2 = v0 minus one skill (`obstacle_map`): 1 -> 4 clears is partly chance.
- Results so far are being copied to `runs/*-v11` (gitignored logs, untracked runs).

### 2027-01-02 — Run and final check finished; final report

- **Jobs:** run 77527 ended 2027-01-01 23:01 (20 h 31 min), final check 77528
  ran from then to 2027-01-02 07:03 (8 h 02 min). Both exit 0, no model outage.
- **Copied back** as one archive over one connection (39 s; the file-by-file copy
  on 2027-01-01 took over 7 min). 75 + 30 episodes present, archive intact.
- **Result:** no evolved version beats its start on seeds 6-10 (ls20 0.54 / 0.59,
  ft09 0.95 / 0.90, vc33 1.00 / 1.00) and no episode cleared Level 2.
- **G1** did its job: vc33's winning text kept in every version, Level 1 cleared
  in 19 of 20 later episodes (#25: 20 of 35). No edit had to be dropped.
- **G2** missed its target (0 of 10 clears, 6 needed). v0 touched ls20's switch in
  3 of 10 episodes, 18 of 20 in #23 and #25 with the same files (p = 0.002; the
  final check alone 2 of 5, p = 0.04). The block listed only the lives counter in
  618 of 1,062 turns, and the player called it a goal or target in 608 of them.
  It never listed anything on ft09.
- **G3:** 17 edits of the three named skills, 2 played, none general. I ran the 7
  `level1_broken` ones next to the old skills: the drops are right.
- **Found on the way:** the gate accepts a version that is cheaper because the
  player moves less on Level 2 (vc33 v3); a prompt line can pass although the skill
  edits it announces were dropped (ft09 v4). Neither is changed here.
- **Mistakes caught while writing:** the count of `append` edits (10 proposed, 6
  passed; I had written 9 and 5) and a claim about v3's cost that was too strong;
  both corrected from `report.json` before posting.
- Report: `results/issue27/report.md`, tables and figures from
  `analysis/issue27_report.py`.

### 2027-01-02 — Follow-up: vc33 v5 again with G2 off (the owner's request)

- **Question:** #25's v5 cleared Level 2 in 3 of 10 episodes; the same files with
  the KEY CHANGES block (v0 here) in 0 of 10. Does it clear Level 2 again with the
  block off?
- **Set-up:** `config_control_27.yaml` = `config_evolve_27.yaml` with
  `key_changes` and `key_changes_ask` off; `--stage control`, no evolution, seeds
  1-10 at once, 4 h each (`cluster/job_control_v11.sh`). No code changed.
- **Checked before submitting:** two #25 episodes of v5 replayed through the player
  loop: all 359 messages are identical to #25's with G2 off, none with G2 on. A
  dry run of the control mode with the stub player finished with 10 episodes.
- **Known difference:** 10 episodes share the model here, 15 in the other runs, so
  the player may get more turns in 4 h. Turns per episode will be reported.
- **How it will be read, set before any episode** (Level 2 clears of 10, against
  0 of 10 with the block, one-sided Fisher):
  - 4 or more (p <= 0.043): the block is a likely cause of the lost clears;
  - 1 to 3: v5 can still clear Level 2, but the cause stays open;
  - 0: no sign that the block was the cause; #25's 3 of 10 was probably lucky.
  #25's 3 of 10 raised the question, so it is reported next to the new number and
  not added to the test.
- **Job 77633** (commit a282e1c, TC1N05), started 2027-01-02 13:03, all 10
  episodes running at 13:05; expected end about 17:10.
- **Finished** 17:04 (4 h 1 min, exit 0, no model errors), read and copied back at
  22:03. No episode's records hold a KEY CHANGES block; harness files identical
  to #25's v5 and to v0 here.
- **Result: 3 of 10 Level 2 clears** (seeds 7, 3, 2, in turns 129, 180, 184), Level 1
  10 of 10. By the rule above: v5 can still clear Level 2, **the cause stays open**
  (p = 0.11). Both runs without G2 gave 3 of 10.
- **The known difference mattered:** median 205 turns per episode here, 152 with G2
  on. Two of the three clears came after turn 176, the longest G2 episode.
- Counts not planned, reported as such: 6 of 20 without G2 against 0 of 10 with it,
  p = 0.065; all 35 vc33 episodes with G2, 0 clears, p = 0.0013 (25 of them are
  evolved versions).
- `analysis/issue27_report.py` has the follow-up's table; every earlier number in
  `report.json` is unchanged.

## Open questions / risks

- Three fixes and Fix F in one run: after round 0 their effects cannot be
  separated. Round 0 is a clean test of G2 only.
- With Fix F on, the Meta input stays longer than the issue planned for.
- G1 keeps wrong lines too if the version that had them cleared a level. ft09's
  protected text says that the reference is "always on the left" and gives
  Level 1's rows and columns; for Level 2 the Meta LLM can only add to it or
  mark it "On Level 1:".
- A new line can contradict a protected one; no check sees that.
- G2's block and its request line were always on together: which of the two
  distracts the player on ls20 is not known.
- The switch measure was chosen after seeing round 0. The final check repeats it
  on new episodes, but the two sets together are still only 10 episodes.

## Summary

- **What was built:** protected prompt text and the `append` edit (G1), the KEY
  CHANGES block with its request line (G2), the fixed-position, other-level and
  Level-1 checks for skills (G3), all behind `fix_g`; the offline tests; the
  report script.
- **Result:** no evolved version beats its starting version on new seeds, and no
  episode cleared Level 2. G1 kept vc33's winning text and Level 1 clears. G2
  missed its target on ls20 and seems to distract the player there. G3 made no
  general skill.
- **Why:** #25 showed a different problem per game: lost text (vc33), an unnoticed
  change (ls20), skills that only fit Level 1 (ft09).
- **How it was verified:** whole self-test (13 parts, 799 checks) on this machine and on TC1;
  smoke job with 71 checks on the three games; offline tests of each part; the
  report's numbers recomputed from the run files.
- **Deviations from the issue:** Fix F on and a stronger G2 request (owner); a
  fourth failure type in G3.
- **Not changed, only reported:** the gate prefers versions that move less on
  Level 2; prompt lines can pass without the skill edits they announce.
- **Best versions stay** ls20 v0, ft09 #18's v8 and vc33 #25's v5.
- **Follow-up:** vc33 v5 without G2 cleared Level 2 in 3 of 10 again; G2 as the cause
  of this run's 0 of 10 is likely enough to keep it off, but not proven.
