## Offline tests of Fix G (2027-01-01): G1 and G3 pass, **G2 meets its stop rule**

No cluster job has been submitted. 92 calls to the 27B with the live run's settings, all answered. Code: `analysis/issue27_offline.py`; every reply is in `results/issue27/offline/`.

| test | stop and ask if | result | |
|---|---|---|---|
| **G1** protected text | more than half of the prompt edits are dropped as `protected_text` | **0 of 20** dropped; all 20 were `append` edits | pass |
| **G2** KEY CHANGES | replies linking the two changes are not clearly more common with the block | **4 of 26 with** the block, **0 of 26 without** (one-sided McNemar p = 0.0625; the limit set beforehand was 0.05) | **stop** |
| **G3** general skills | no output passes both checks | **4 of 20** outputs pass both | pass |

### G1
- Inputs: #25's vc33 rounds 6-15 (parent v5), two outputs each. The appended lines are mostly "On Level 2: ..." instructions, with v5's text left in place.
- In 17 of 20 outputs at least one edit also passed the rest of Validate (without the fact-check, which was not run). In the other 3 the appended text named a skill that does not exist.

### G2
- The block does its part: in all 26 episodes it lists the far change and the cell that caused it.
- The player mostly ignores it: only 4 of the 26 replies with the block mention it, and those 4 are the ones that make the link. The other 22 do not use it, although the added line asks for a note about it.
- The replies were read in shuffled order without their condition, by Claude, not by a person. The fixed text rule in the script gives the same counts (4 and 0).
- This tests one turn, the one right after the first touch. In play the block stays for the whole level, so its effect over a level is not measured here.

### G3
- The Meta LLM does what it is asked: 18 of 20 outputs edit a named skill. The other 2 hit the 8,000-token limit and cannot be read.
- Many edits are bad: 26 of the 48 edits of named skills change what the skill does on Level 1 (for example, they return Level 2's block layout there). The new check drops these.
- In 3 of the 20 outputs such an edit also passes the rest of Validate (again without the fact-check).
- "Works on Level 2" means that the skill reads or changes something there that the old one did not. It does not mean that it solves the level.

### Changed after seeing the first outputs
- **G3's other-level check.** It passed one output only because its test clicked Level 1's positions on Level 2, and it never tried the Level 2 positions that an edit set writes in its own prompt text. Both are fixed. The first version of the check would have given 5 of 20, so the verdict is the same.
- **A bug in `append`.** 11 of the first 24 append edits sent their lines as a JSON list, which would have put a raw Python list into the player's prompt. Fixed.

### Decision needed on G2
1. **Strengthen G2 and repeat its offline test first (recommended).** For example, the player must begin its reply with one line on what a listed change could mean. Same 26 episodes, same stop rule, 52 calls. The wording would differ from the one line this issue specifies.
2. **Run as it is.** Round 0 plus the final check still tests G2 on ls20 (6 of 10 clears needed), but these counts suggest a small effect.
3. **Run without G2**, with G1 and G3 only.
