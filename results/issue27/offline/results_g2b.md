## Retest of G2 with a stronger instruction (2027-01-01): the stop rule is cleared, but **no reply tests the link**

The owner chose to strengthen G2 and test it again. While the KEY CHANGES block lists something, the turn message now also ends with:

> Begin your reply with one line that starts with "KEY CHANGES:" and says what a listed change could mean and which action would test it. Put that line in `notes` too.

Same 26 ls20 episodes, both conditions drawn again (52 calls, all answered). The rules below were committed (c367b08) before the first reply.

| count | with | without | one-sided McNemar | first test (with / without) |
|---|---|---|---|---|
| reply **links** the far change to where the block went (this issue's rule, limit p <= 0.05) | **11 of 26** | 0 of 26 | p = 0.0005 | 4 / 0 |
| reply sets out to **test** that link (added for this retest) | **0 of 26** | 0 of 26 | p = 1 | not counted |

- **The stop rule is no longer met.** All 26 replies begin with the line, 22 keep a KEY CHANGES line in their notes (8 of them name the cell), and every reply still has a valid code block.
- **I do not call the change effective.** I had fixed beforehand that the second count must be clearly higher too, because copying the block into the line can meet the first. It is zero: the player names a possible meaning (trigger, timer, trail, collision) and then carries on with its earlier plan, although the line asks for a test.
- Of the other 15 replies with the block, 2 only repeat the timing, 2 name the wrong cell, and 11 give another meaning or write about something else.
- The replies were read by Claude in shuffled order. The new first line gives the condition away, so this reading was not really blind. The fixed text rule gives 17 and 0.
- Only the one turn after the first touch is tested. Whether the player acts on its note later in the level cannot be seen offline. ls20's round 0 and final check measure that (6 of 10 clears needed).

G1 and G3 were not repeated. Their Meta input would now be one sentence longer.

### Decision needed
Go-ahead for the cluster: the smoke job first and, if it passes, the run. **Recommended**, with a low expectation for G2: G1 and G3 passed, the stop rule is cleared, and only real episodes can show whether the player acts on the line.
