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
   directly; start harnesses copied into `baselines/issue27/`.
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

## Open questions / risks

- Three fixes and Fix F in one run: after round 0 their effects cannot be
  separated. Round 0 is a clean test of G2 only.
- With Fix F on, the Meta input stays longer than the issue planned for.

## Summary (fill in at the end)
