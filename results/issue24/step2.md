| Goal | #20, v0's 5 episodes | #20, all 30 episodes, no clear | #16 rounds 0-4, 25 episodes, 4 clears |
|---|---|---|---|
| "The goal is to fill the progress bar on row 63 (teal->lime)." (#20's v2-v5 prompt) | `contradicted`: 4 times, 4 ep. | `contradicted`: 116 times, 26 ep. | `contradicted`: 89 times, 21 ep.; not true at 4 of 4 clears |
| fill the bar, as one of several conditions (made up) | `untested`: 4 times, 4 ep. | `untested`: 116 times, 26 ep. | `contradicted`: 89 times, 21 ep.; not true at 4 of 4 clears |
| "The level clears when the bar reaches 18/64" (the issue's example) | `contradicted`: 7 times, 4 ep. | `contradicted`: 134 times, 29 ep. | `contradicted`: 101 times, 21 ep.; not true at 4 of 4 clears |
| "The level clears when the bar is nearly empty (around 6/64 filled)." (#22's replay outputs) | `contradicted`: 9 times, 5 ep. | `contradicted`: 151 times, 30 ep. | `contradicted`: 110 times, 23 ep.; not true at 3 of 4 clears |
| "The goal is to EMPTY the progress bar (0 lime cells)." (#22's replay outputs) | `untested`: 0 times, 0 ep. | `untested`: 0 times, 0 ep. | `contradicted`: 0 times, 0 ep.; not true at 4 of 4 clears |
| "Make all blocks the same colour" (the issue's example) | `contradicted`: 23 times, 5 ep. | `contradicted`: 348 times, 30 ep. | `contradicted`: 600 times, 23 ep.; not true at 4 of 4 clears |
| "The goal is to convert all 8 blocks in the 3x3 grid to cyan (8)." (#22's replay outputs) | `contradicted`: 14 times, 5 ep. | `contradicted`: 192 times, 30 ep. | `contradicted`: 143 times, 20 ep.; not true at 4 of 4 clears |
| "This requires 32 effective clicks." (#22's replay outputs) | `contradicted`: 4 times, 4 ep. | `contradicted`: 116 times, 26 ep. | `contradicted`: 89 times, 21 ep.; not true at 4 of 4 clears |
| "Match the top-left grid" (the issue's example) | `untested`: 0 times, 0 ep. | `untested`: 0 times, 0 ep. | `untested`: 0 times, 0 ep. |
| **The scorer's own win condition** (test side only) | `untested`: 0 times, 0 ep. | `untested`: 0 times, 0 ep. | `supported`: 0 times, 0 ep.; not true at 0 of 4 clears |

vc33 (#16, 25 episodes, 12 clears): "fill the counter", no place given, is looked up on the every-step region found there ([[0, 0, 0, 63]]): `contradicted`: 47 times, 16 ep.; not true at 12 of 12 clears.

Example lines, as the Meta LLM would read them:

- #20, round 1 (v0's 5 episodes):
  `contradicted by the measured facts: "The goal is to fill the progress bar on row 63 (teal->lime).": reached 4 times in 4 episodes without a clear; not true at 0 of 0 clears`
- #20, round 1:
  `contradicted by the measured facts: "The goal is to convert all 8 blocks in the 3x3 grid to cyan (8).": reached 14 times in 5 episodes without a clear; not true at 0 of 0 clears`
- #16, round 5 (25 episodes, 4 clears):
  `contradicted by the measured facts: "The level clears when the bar is nearly empty (around 6/64 filled).": reached 110 times in 23 episodes without a clear; not true at 3 of 4 clears`
