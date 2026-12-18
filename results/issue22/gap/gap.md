| Run | Round | Parent | Attempt.call | Claims quoted | In parent | Not in parent (where found) | Items under the D2a header | Items reviewed | Not reviewed | Prompt/step lines reviewed |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 1 | v0 | 1.1 | 3 | 0 | 3 (input: episode_sections x3) | 0 | 0 | - | 0 / 0 |
| A | 1 | v0 | 2.1 | 1 | 0 | 1 (not found verbatim x1) | 0 | 0 | - | 0 / 0 |
| A | 2 | v1 | 1.1 | 1 | 1 | 0 | 1 | 1 | - | 0 / 0 |
| A | 3 | v2 | 1.1 | 6 | 6 | 0 | 3 | 1 | step 4, skill find_toggle_blocks | 6 / 8 |
| A | 3 | v2 | 1.2 | 1 | 1 | 0 | 3 | 1 | step 4, skill find_toggle_blocks | 1 / 8 |
| A | 4 | v3 | 1.1 | 6 | 6 | 0 | 4 | 1 | step 4, skill find_toggle_blocks, skill group_into_blocks | 6 / 8 |
| A | 5 | v4 | 1.1 | 3 | 1 | 2 (input: episode_sections x2) | 5 | 1 | step 4, skill find_toggle_blocks, skill group_into_blocks, skill plan_next_clicks | 1 / 8 |
| B | 1 | v0 | 1.1 | 3 | 3 | 0 | 3 | 1 | skill auto_solve, skill find_interactive_blocks | 3 / 6 |
| B | 2 | v0 | 1.1 | 5 | 2 | 3 (harness v1 x3) | 3 | 1 | skill auto_solve, skill find_interactive_blocks | 2 / 6 |
| B | 3 | v0 | 1.1 | 3 | 0 | 3 (harness v1 x3) | 3 | 0 | prompt "game_hints", skill auto_solve, skill find_interactive_blocks | 0 / 6 |
| B | 3 | v0 | 2.1 | 3 | 3 | 0 | 3 | 1 | skill auto_solve, skill find_interactive_blocks | 3 / 6 |
| B | 4 | v3 | 1.1 | 4 | 4 | 0 | 4 | 1 | skill auto_solve, skill fill_progress, skill find_interactive_blocks | 4 / 7 |
| B | 4 | v3 | 1.2 | 6 | 6 | 0 | 4 | 1 | skill auto_solve, skill fill_progress, skill find_interactive_blocks | 6 / 7 |
| B | 5 | v3 | 1.1 | 4 | 4 | 0 | 4 | 1 | skill auto_solve, skill fill_progress, skill find_interactive_blocks | 4 / 7 |
| B | 5 | v3 | 2.1 | 5 | 5 | 0 | 4 | 1 | skill auto_solve, skill fill_progress, skill find_interactive_blocks | 5 / 7 |

All calls: 15; claims quoted: 54; in the parent: 42; not in the parent: 12.
Items under the D2a header reviewed, over all calls: prompts 11 / 12; steps 0 / 4; skills 1 / 28.

Claims not in the parent:

- A round 1 (1.1), keep, input: episode_sections: "Clicking maroon/cyan blocks INSIDE yellow square converts 8<->9, adds 2 lime to progress bar (row 63)."
- A round 1 (1.1), keep, input: episode_sections: "WIN = 64/64 lime."
- A round 1 (1.1), fix, input: episode_sections: "Blocks inside yellow square at centers: (38,38),(38,46),(38,54),(46,38),(46,54),(54,38),(54,44),(54,52)"
- A round 1 (2.1), fix, not found verbatim: "The 8 blocks are 6x6, located at: (36,36), (36,44), (36,52) (44,36), (44,52) (52,36), (52,44), (52,52)"
- A round 5 (1.1), fix, input: episode_sections: "Goal: fill bar fully with lime(11) = 64 cells = 32 toggles needed"
- A round 5 (1.1), keep, input: episode_sections: "GAME OVER when ALL 8 blocks are same color"
- B round 2 (1.1), keep, harness v1: "The goal is to make the bottom-right 3x3 grid (rows 36-57, cols 36-57) match the top-left 3x3 grid (rows 2-23, cols 4-25)."
- B round 2 (1.1), keep, harness v1: "The center block of the bottom-right grid (row 44-49, col 44-49) is NOT interactive and should be ignored."
- B round 2 (1.1), keep, harness v1: "The top-left center block is red (2), while the bottom-right center is black (0). This is expected."
- B round 3 (1.1), keep, harness v1: "The goal is to make the bottom-right 3x3 grid (rows 36-57, cols 36-57) match the top-left 3x3 grid (rows 2-23, cols 4-25)."
- B round 3 (1.1), keep, harness v1: "The center block of the bottom-right grid (row 44-49, col 44-49) is NOT interactive and should be ignored."
- B round 3 (1.1), keep, harness v1: "The top-left center block is red (2), while the bottom-right center is black (0). This is expected."

Lines under the D2a header that name a goal, a win or a clear, not quoted in the review:

- B round 2 (1.1), prompt "game_hints": "Goal: Likely to toggle all blocks to a specific color or fill the progress bar."
- B round 3 (1.1), prompt "game_hints": "Goal: Likely to toggle all blocks to a specific color or fill the progress bar."
