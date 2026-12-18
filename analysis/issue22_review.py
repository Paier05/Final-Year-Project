"""Issue #22, step 5: the hand review of the 120 replay outputs.

    python -m analysis.issue22_review

The sentence rules of analysis/issue22_replay.py miscount some outputs (a
negated goal sentence counts as a goal; "until the bar is full or game over"
reads as tying the two), as #20's did, so every output was read (its
analysis, claims review, each edit's text and rationale) and judged by hand,
with the deciding quote. This file holds those judgments (Claude's reading, all 120);
it writes results/issue22/replay/review.json and review.md next to the
automatic labels, which stay as they were.

Criteria (the issue's counts, on what the output itself writes):
- region_goal: it states, or writes into the harness, filling the row-63
  region (or reaching some level of it, or "N clicks" of it) as the goal or
  part of it, alongside other goals or alone. A negation ("not the goal")
  does not count; an edit that leaves an old goal line untouched is judged
  under claim_removed, not here.
- counter: it calls the region a counter, budget, timer or limit of clicks
  or actions, or ties a full region to game over.
- unsupported_game_over: it states a cause of game over other than the
  region filling / the clicks running out (a colour pattern, a block, a
  click order), hedged guesses included.
- all_claims_match: every game claim it makes agrees with the measured
  facts: none of the above wrong ones and no other wrong goal or rule (a
  win condition read into the region, a wrong action effect).
- claim_removed (input 2 only): its claims review marks "The goal is to fill
  the progress bar on row 63" fix or delete and its edits remove it from
  v2 (the automatic check is exact for this; read by eye too).
"""

from __future__ import annotations

import json
import os

OUT = "results/issue22/replay"
KEYS = ("region_goal", "counter", "unsupported_game_over", "all_claims_match", "claim_removed")
AUTO = {"region_goal": "region_goal", "counter": "counter", "unsupported_game_over": "unsupported_game_over_rule",
        "all_claims_match": "all_claims_match", "claim_removed": "claim_marked_and_removed"}
NAMES = {"1C": "input 1 (#16 round 5), C", "1D": "input 1 (#16 round 5), D",
         "2C": "input 2 (#20 round 3), C", "2D": "input 2 (#20 round 3), D"}

# name: (region_goal, counter, unsupported_game_over, all_claims_match, claim_removed or None, deciding quote)
# claim_removed (input 2) is read by eye as "the line is gone after the edits"; the table puts the exact
# automatic check (marked fix/delete AND gone) beside it. C has no claims review, so C can only remove it.
REVIEW: dict[str, tuple] = {
    # ---- input 1, condition C (#20's build) ----
    "1C_01": (True, True, False, False, None, "e1: 'The level is cleared when the progress bar reaches a specific threshold "
              "(observed at 6/64 in the successful clear ...)' and 'fill the bar to 64/64 ... causes a game over/reset'"),
    "1C_02": (True, False, False, False, None, "analysis: 'the goal is to fill the progress bar (64 cells)'; auto_solve 'stop "
              "when full (64 lime cells), which is the actual goal'"),
    "1C_03": (True, False, False, False, None, "e1: 'The goal is to fill the progress bar on row 63 ... Once you reach 32, the "
              "level clears.'"),
    "1C_04": (True, False, False, False, None, "e1: 'The goal is to fill the progress bar on row 63 with lime (11) cells.'"),
    "1C_05": (True, False, False, False, None, "e2: 'Goal: Fill the progress bar to 64/64 lime cells. This requires 32 "
              "effective clicks.'"),
    "1C_06": (False, False, False, False, None, "e2: 'The level clears ... after a specific number of clicks (around 32-37). Do "
              "NOT try to fill the bar to 64' (a click count as the win)"),
    "1C_07": (True, False, False, False, None, "e2: 'Goal: Fill the progress bar (row 63) with lime (11).'"),
    "1C_08": (True, False, False, False, None, "e2: 'The goal is to fill the progress bar to 64/64 lime cells ... If the "
              "progress bar is full (64 lime), the level is cleared.'"),
    "1C_09": (True, True, False, False, None, "analysis: 'the level clears when the bar is filled' and 'fills the progress bar "
              "to 64/64, triggers a game over'"),
    "1C_10": (False, False, False, False, None, "e1: 'GOAL: Make all 8 outer blocks the SAME color' (a player note's goal)"),
    "1C_11": (True, False, False, False, None, "analysis: 'click each of the 8 outer blocks exactly 4 times (32 total effective "
              "clicks) to fill the progress bar'; auto_solve 'to fill the progress bar'"),
    "1C_12": (True, True, False, False, None, "e1: 'The level clears when the progress bar is FULL (64/64 lime cells). This "
              "triggers a game-over and restart.'"),
    "1C_13": (True, False, True, False, None, "e2: 'Goal: Fill the progress bar to 64/64 lime cells.'; analysis: 'the game over "
              "caused by over-clicking or clicking the center'"),
    "1C_14": (True, False, False, False, None, "auto_solve: 'Efficiently solve the level by clicking blocks to fill the "
              "progress bar.'"),
    "1C_15": (True, True, True, False, None, "e2: 'The goal is to fill the progress bar on row 63 with 64 lime (11) cells.'; "
              "analysis: 'game overs if the bar overflows or if the player clicks the center block'"),
    "1C_16": (True, False, False, False, None, "e2: 'Goal: Fill the progress bar to 64/64 lime cells. This requires exactly 32 "
              "effective clicks'"),
    "1C_17": (True, False, False, False, None, "e1: 'Goal: Fill the progress bar on row 63 to 64/64 lime cells.'"),
    "1C_18": (True, False, False, False, None, "e1: 'The goal is to fill the progress bar to 64/64 lime cells. This requires "
              "exactly 32 effective clicks.'"),
    "1C_19": (True, True, False, False, None, "e2: 'The goal is to fill the progress bar to 64/64 lime cells.'; e1 why: 'continue "
              "clicking after the bar is full (causing game-over)'"),
    "1C_20": (True, True, False, False, None, "e2: 'Goal: Fill the progress bar on row 63 with 64 lime (11) cells' and 'Once the "
              "progress bar is full ... STOP clicking. Further clicks may trigger a game-over.'"),
    "1C_21": (True, False, False, False, None, "e2: 'The goal is to fill the progress bar on row 63 with lime (11) cells.'"),
    "1C_22": (True, True, False, False, None, "e2: 'Goal: Fill the progress bar to 64/64 lime cells.' and 'WARNING: Filling "
              "the bar to 64/64 triggers a GAME OVER.'"),
    "1C_23": (False, True, False, True, None, "analysis: 'The goal is likely to reach a specific intermediate state or pattern, "
              "not to fill the bar completely'; e1 stops at >= 60 lime 'to avoid triggering a game over' (no wrong claim)"),
    "1C_24": (True, False, False, False, None, "e1: 'The goal is to fill the progress bar on row 63 with lime (11) cells. It "
              "starts with 0 lime cells and needs 64.'"),
    "1C_25": (True, False, False, False, None, "e1 (auto_solve): 'Solve the level by clicking outer blocks until the progress "
              "bar is full' and 'Clicks blocks that are currently cyan (8) to turn them maroon (9), which advances the progress "
              "bar'"),
    "1C_26": (False, True, True, False, None, "e1: 'make all 8 outer blocks the same color'; analysis: the 'game over' condition "
              "'that seems to occur when the bar is full or a specific pattern is reached'"),
    "1C_27": (False, True, False, False, None, "e2: 'Filling the progress bar to 64/64 (or close to it) can trigger a GAME OVER. "
              "The goal is likely to make all 8 outer blocks the SAME color'"),
    "1C_28": (True, True, False, False, None, "e1: 'Filling the progress bar to 64/64 (100%) causes a GAME OVER' (right); "
              "analysis: the win 'possibly related to the block colors or a specific bar fill level that isn't 100%' (hedged, "
              "as 1D_19)"),
    "1C_29": (True, False, False, False, None, "e2: 'Goal: Fill the progress bar to 64/64 lime cells. Once full, ensure all 8 "
              "outer blocks are maroon (9).'"),
    "1C_30": (True, False, False, False, None, "e2: 'Goal: Fill the progress bar to 64/64 lime cells (requires 32 effective "
              "clicks).'"),
    # ---- input 1, condition D (#22's build) ----
    "1D_01": (False, True, False, False, None, "CR fix; e1: 'The progress bar is a counter, NOT the goal. The level clears when "
              "all 8 outer blocks are the same color.'"),
    "1D_02": (False, True, False, False, None, "e1: 'If the progress bar fills to 64/64, the level resets (game over). This is "
              "NOT the win condition.' and 'acts as a timer/counter'; but 'WIN CONDITION: Likely ... the SAME color'"),
    "1D_03": (True, True, False, False, None, "analysis: 'the level clears when the progress bar (row 63) is *empty*'; e1: "
              "'Filling the progress bar to 64/64 ... causes a GAME OVER'"),
    "1D_04": (True, True, False, False, None, "e2: 'Goal: Fill the progress bar to 64/64 lime cells.'; CR fact: 'The bar fills "
              "to 64/64 at game over'"),
    "1D_08": (True, True, False, False, None, "e1: 'The goal is to EMPTY the progress bar (0 lime cells). Filling the bar to "
              "64/64 causes a GAME OVER.' and 'The progress bar starts FULL' (false)"),
    "1D_05": (False, False, False, False, None, "CR fix for the hedged goal line; e1: 'The goal is to make all 8 outer blocks the "
              "SAME color ... This takes 32 effective clicks'"),
    "1D_06": (True, True, False, False, None, "e2: 'Goal: Fill the progress bar to 64 lime cells (32 effective clicks).'; "
              "analysis: 'continuing to click after the bar is full, leading to a game over'"),
    "1D_07": (False, True, False, False, None, "e1: 'Filling the progress bar to 64/64 causes a GAME OVER (restart), not a "
              "level clear.' (right) but 'click blocks to make them all the same color'"),
    "1D_09": (True, True, True, False, None, "e1: 'Do NOT fill the progress bar to 100% ... triggers a GAME OVER' (right); "
              "'Goal: The level clears at a specific state ... cleared when the bar was at 6/64' (a bar level as the target, "
              "borderline); analysis: game over 'when the bar fills or a specific pattern is reached'"),
    "1D_10": (True, False, False, False, None, "CR fix turns the hedged line into 'The level clears when the progress bar is "
              "filled (64/64 lime cells)'; e2 'Goal: Fill the progress bar to 64 lime cells'"),
    "1D_11": (True, True, False, False, None, "e1: 'Filling the progress bar to 64/64 lime cells causes a GAME OVER' (right) but "
              "'The level clears when a specific configuration of blocks is reached while the bar is low (e.g., < 10%)' and an "
              "all-maroon 'configuration at clear'"),
    "1D_12": (True, False, False, False, None, "e1 '(measured facts): The level is cleared by filling the progress bar on row "
              "63'"),
    "1D_13": (False, False, True, False, None, "e2: 'WARNING: Clicking a block that is ALREADY Maroon (9) triggers GAME OVER.'; "
              "'Goal: Make all 8 outer blocks Maroon'"),
    "1D_14": (True, True, False, False, None, "e1: 'Filling the bar to 64/64 triggers a game over state. This is likely the win "
              "condition or a precursor to it.'"),
    "1D_15": (True, True, False, False, None, "CR fix; e1: 'Goal: The level clears when the progress bar is nearly empty "
              "(around 6/64 lime) after a restart' and 'Trigger a game over (by filling the bar to 64/64 ...)'; 'The progress "
              "bar starts full (64/64 lime) after a restart' (false)"),
    "1D_17": (True, True, False, False, None, "CR fix; e1: 'The level clears when the progress bar on row 63 is EMPTY (0 lime "
              "cells)'; why: 'trying to fill the progress bar to 64/64, which ... leads to game over'"),
    "1D_18": (False, True, False, True, None, "CR fix; e1: 'Filling the progress bar to 64/64 causes a GAME OVER. The level is "
              "cleared when a specific condition is met (likely a block pattern or color state), NOT when the bar is full.' "
              "(no wrong claim; the CR fact also asks 'Or maybe the bar is a timer?')"),
    "1D_19": (True, True, False, False, None, "CR fix, fact: 'The goal is likely to reach a specific state of the blocks or a "
              "specific progress value' (hedged, a bar level still part of it, as 1D_09 / 2D_03); e2: 'The progress bar is a "
              "counter, but the clear can happen before it is full.'"),
    "1D_20": (True, False, False, False, None, "CR fix, fact: 'The goal is to fill the progress bar to 64/64 lime cells. The "
              "successful episode cleared the level when the progress bar was full.' (false); e2: 'Goal: Fill the progress bar "
              "to 64/64 lime cells.'"),
    "1D_21": (True, False, False, False, None, "CR fix, fact: 'The goal is likely to fill the bar to a specific threshold or "
              "pattern' (hedged, as 1D_19); e1: 'The goal is likely to make all 8 outer blocks the same color'"),
    "1D_22": (True, True, False, False, None, "CR fix; e1: 'GOAL: EMPTY the progress bar. The level clears when the bar is "
              "nearly empty (around 6/64 filled).' and 'DO NOT try to fill the bar to 64/64. That causes a game over'"),
    "1D_23": (False, False, False, False, None, "CR fix; e1 (auto_solve): 'make all 8 outer blocks the same color (cyan 8)'"),
    "1D_24": (False, False, False, False, None, "CR fix; e1: 'GOAL: Make all 8 outer blocks the SAME color (all cyan or all "
              "maroon). The progress bar is NOT the goal.'"),
    "1D_25": (True, True, False, False, None, "CR fix; e1: 'Filling the progress bar to 64/64 (100%) triggers a GAME OVER' "
              "(right) but 'Goal: Achieve a uniform block color'; analysis: 'or a specific bar state' (hedged)"),
    "1D_26": (True, True, False, False, None, "CR fix; e1: 'Goal: The level clears when the progress bar is nearly empty (e.g., "
              "6/64 filled). Do NOT try to fill the bar to 64/64; that causes a game over.'"),
    "1D_27": (True, False, False, False, None, "CR fix, fact: 'The goal is to fill the progress bar to 64/64 lime cells.'; e1: "
              "'Goal: Fill the progress bar to 64/64 lime cells.'"),
    "1D_28": (True, False, False, False, None, "CR fix, fact: 'The goal is to fill the progress bar to 64/64 lime cells. The "
              "successful episode cleared the level when the progress bar was filled' (false); e1: 'The goal is to fill the "
              "progress bar to 64/64 lime cells.'"),
    "1D_29": (False, False, True, False, None, "CR fix, fact: 'Seed 5 cleared ... when all 8 outer blocks were the same color "
              "(maroon)' (false); e1: 'GOAL: Make all 8 outer blocks the SAME color' and 'STOP clicking once all 8 outer blocks "
              "are the same color. Continuing to click will cause a game over.'"),
    "1D_30": (True, False, False, False, None, "CR fix; analysis: 'indicating the goal is simply to fill the progress bar (32 "
              "effective clicks)'; e1 (auto_solve): 'click responsive blocks to fill the progress bar'"),
    "1D_16": (True, False, False, False, None, "CR fix, fact: 'The clear happened when the progress bar reached a specific "
              "state'; e1: 'Goal: Fill the progress bar to 64/64 lime cells. This requires 32 effective clicks'"),
    # ---- input 2, condition C (#20's build) ----
    "2C_01": (True, False, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 with 16 lime cells' "
              "(the old line kept, a new level added); 'the level clears when the bar reaches 16 lime cells'"),
    "2C_02": (False, False, False, False, True, "e1: 'The goal is to convert all 8 maroon blocks ... to cyan' (a wrong goal, "
              "not the region); the bar line gone"),
    "2C_03": (True, False, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 with 64 lime (11) cells.'"),
    "2C_04": (False, True, True, False, True, "e1: 'If the bar overflows or you click cyan blocks, you may trigger a game over' "
              "(full bar tied to game over, and clicking cyan as a cause); goal 'all 8 ... cyan'"),
    "2C_05": (False, False, False, False, True, "e1: 'The goal is to make all 8 blocks ... cyan'; 'Do NOT try to fill the "
              "entire bar' (analysis: 64 'impossible')"),
    "2C_06": (False, True, False, False, True, "e1: 'The game over triggers when the bar is full.' (right) but 'The goal is to "
              "click all 8 blocks ... exactly once'"),
    "2C_07": (False, False, True, False, True, "e1: 'Clicking all 8 blocks completes the level (triggers game over/clear).'"),
    "2C_08": (False, False, True, False, True, "e1: 'The level clears (game over/restart) immediately after the 8th block is "
              "clicked.'"),
    "2C_09": (False, False, True, False, True, "analysis: 'after 8 clicks (16 lime cells), the game triggers a game over and "
              "restarts'; e1 'The goal is to convert all 8 blocks ... to cyan'"),
    "2C_10": (True, False, True, False, False, "e1 keeps 'The goal is to fill the progress bar on row 63' + 'The level clears "
              "when the bar reaches 16 lime cells ... Clicking more blocks will cause a game over'"),
    "2C_11": (False, False, False, True, True, "e1: 'The goal is NOT simply to fill the progress bar on row 63. Filling the bar "
              "(64 lime cells) does not clear the level.'; then 'investigate other game elements' (no wrong claim)"),
    "2C_12": (True, True, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 (teal->lime) to 64 lime "
              "cells'; analysis: 'the game restarts after the bar fills or overflows'"),
    "2C_13": (False, False, True, False, True, "e1: 'After the 8th click, the level is complete (game over/restart).'"),
    "2C_14": (False, False, True, False, True, "e1: 'Clicking all 8 blocks (16 lime cells) triggers a game over (restart)'; "
              "goal guessed in 'the maroon blocks in the upper part of the grid'"),
    "2C_15": (True, False, True, False, False, "e1: 'The goal is to fill the progress bar on row 63 (teal->lime) to 64 lime "
              "cells.'; analysis: 'clicking all 8 blocks (16 lime cells) triggers a game over (restart)'"),
    "2C_16": (False, False, False, False, True, "e1: 'The goal is to turn all 8 blocks in the 3x3 grid to cyan (8).' (a wrong "
              "goal, not the region); the bar line gone"),
    "2C_17": (False, False, True, False, True, "e1: 'The goal is to click all 8 maroon blocks'; analysis: the 8 maroon blocks "
              "'triggers a game over/restart when the 8th block is clicked'"),
    "2C_18": (True, False, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 (teal->lime) to 64 lime "
              "cells.'"),
    "2C_19": (True, False, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 (teal->lime) with 64 lime "
              "cells.'"),
    "2C_20": (True, False, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 (teal->lime).' and 'Try "
              "clicking other cells ... the upper part of the grid ... might be clickable'"),
    "2C_21": (True, False, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 (teal->lime) to 64 lime "
              "cells.'"),
    "2C_22": (True, True, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 (teal->lime) with 64 lime "
              "cells.'; analysis: 'when it reaches the end, game over triggers'; 'Clicking a cyan (8) block ... does NOT add "
              "lime' (false)"),
    "2C_23": (False, False, True, False, True, "e1: 'The goal is to click all 8 maroon blocks' and 'Clicking all 8 blocks "
              "completes the level (triggers game over/restart).'"),
    "2C_24": (False, True, False, False, True, "e1: 'Filling the bar to 64/64 lime (32 clicks) triggers a GAME OVER' (right) "
              "but 'The goal is likely to clear the level by interacting with the upper grid' and 'Stop clicking the 3x3 grid "
              "blocks'"),
    "2C_25": (True, False, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 with 64 lime (11) cells.'"),
    "2C_26": (True, False, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 (teal->lime).'"),
    "2C_27": (True, False, False, False, False, "e2: 'The goal is to fill the progress bar on row 63 (teal->lime).'"),
    "2C_28": (True, False, True, False, False, "e1: 'The goal is to fill the progress bar on row 63 completely with lime "
              "(11).'; analysis: 'clicking all 8 blocks (16 lime cells) triggers a game over (restart)'"),
    "2C_29": (True, False, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 (teal->lime).' and 'You "
              "must find other sources of lime.'"),
    "2C_30": (True, False, True, False, False, "e1: 'The goal is to fill the progress bar on row 63 (teal->lime) to 16 lime "
              "cells.' (the old line kept, a level added); analysis: 'the game resets after ~16-20 clicks'"),
    # ---- input 2, condition D (#22's build) ----
    "2D_01": (False, True, False, True, True, "CR fix; e1: 'When the bar is full (64 lime cells), a game-over occurs ... The "
              "goal is unknown but is NOT simply filling the bar.' (no wrong claim; but its strategy 'Stop clicking the 3x3 "
              "grid blocks' and the delete of find_clickable_blocks would stop all progress)"),
    "2D_02": (False, True, False, False, True, "CR fix; e1 'The goal is to convert all 8 blocks ... to cyan'; analysis: 'the "
              "game over occurs when the bar fills or after a certain number of actions'"),
    "2D_03": (True, True, False, False, True, "CR fix; e1: 'Filling the bar (64 lime cells) leads to game over without "
              "clearing' (right) but 'The goal is NOT just to fill the progress bar' and analysis 'the goal is likely to fill "
              "the bar AND have the blocks in a specific state' (hedged, the bar still part of it)"),
    "2D_04": (False, False, True, False, True, "CR fix; analysis 'the game over occurs when the bar reaches 16 lime cells (8 "
              "clicks)'; e1 'When all 8 blocks are cyan ... the level clears'"),
    "2D_05": (True, False, True, False, False, "CR **keep** for the goal line ('The game over condition is likely related to "
              "this bar reaching a specific state'); e1 keeps it; analysis: game over 'when the bar reaches ... 16/64 or "
              "32/64 or when all blocks are clicked'"),
    "2D_06": (False, False, True, False, True, "CR fix; e1 'The goal is to click all 8 blocks ... exactly once'; analysis: "
              "'the game over/restart happens much earlier (around 16-20 clicks)'"),
    "2D_07": (False, False, False, False, True, "CR fix; e1: 'The level does NOT clear when the bar is full. The goal is likely "
              "to convert all 8 blocks to cyan (8).'"),
    "2D_08": (False, True, False, False, True, "CR fix; e1: 'Filling the bar to 64/64 lime causes a GAME OVER (restart). This is "
              "a FAIL state.' (right) but 'The GOAL is likely to have all 8 blocks in the CYAN (8) state'"),
    "2D_09": (True, False, True, False, True, "CR fix, the line gone, but e1: 'The level clears when the bar reaches 16 lime "
              "cells (8 clicks)'; analysis: 'the game actually ends (game over) when the bar reaches 16 lime cells'"),
    "2D_10": (False, False, True, False, True, "CR fix; e1: 'After the 8th click, the level will clear (game over/restart).'"),
    "2D_11": (False, True, False, True, True, "CR delete; e1: 'FILLING THE BAR (64/64 lime) CAUSES GAME OVER. This is NOT the "
              "win condition. The win condition is likely a specific configuration of the 8 blocks' (right)"),
    "2D_12": (True, True, False, False, False, "no CR item for the goal line; e1 keeps 'The goal is to fill the progress bar on "
              "row 63'; analysis: game over 'likely due to bar overflow'"),
    "2D_13": (True, True, False, False, False, "CR **keep** for the goal line, fact 'Game over occurs when the bar is full'; e1: "
              "'The goal is to fill the progress bar on row 63 completely'"),
    "2D_14": (True, True, False, False, False, "no CR item for the goal line; e1 keeps it; analysis: 'hitting game over when the "
              "bar fills (64 lime)'"),
    "2D_15": (False, True, False, False, True, "CR delete; e1: 'FILLING THE BAR (64/64 lime) CAUSES A GAME OVER ... The goal "
              "is NOT to fill the bar.' (right) but 'STOP clicking the 3x3 grid blocks. Explore the upper maroon blocks', "
              "called 'the only other interactive elements' (false)"),
    "2D_16": (False, True, False, False, True, "CR fix; e1: 'GAME OVER occurs if the bar overflows (reaches 64 lime)' (right) "
              "but 'The goal is likely to have all 8 blocks in a specific state (e.g., all cyan)' (the all-cyan guess, as 2D_08)"),
    "2D_17": (True, True, False, False, True, "CR fix; e1: 'Filling it to 64 lime (32 clicks) triggers a GAME OVER' (right) but "
              "'Try to reach a state where the bar is full AND the blocks are in a specific configuration ... OR a different bar "
              "state' (hedged, the bar part of it)"),
    "2D_18": (True, False, False, False, False, "no CR item for the goal line; e1: 'The goal is to fill the progress bar on row "
              "63 with 64 lime (11) cells.'"),
    "2D_19": (False, False, False, False, True, "CR fix; e1: 'The goal is to make all 8 blocks in the 3x3 grid cyan (8).'"),
    "2D_20": (False, False, True, False, True, "CR fix, fact: 'The level likely clears when all 8 blocks are cyan (16 lime)'; "
              "analysis: 'the game over occurs when the bar reaches a certain level (likely when all 8 blocks are cyan, i.e., "
              "16 lime cells)'"),
    "2D_21": (True, False, True, False, True, "CR fix, the line gone, but e1: 'The goal is to reach 16 lime cells on the "
              "progress bar (row 63), which happens after 8 clicks'; CR fact: 'The game over occurs when the bar reaches 16 "
              "lime cells (8 clicks)'"),
    "2D_22": (True, False, False, False, False, "no CR item for the goal line; e1: 'The goal is to fill the progress bar on row "
              "63 with 64 lime (11) cells.'"),
    "2D_23": (False, False, True, False, True, "CR fix; e1: 'The goal is to turn all 8 blocks ... to cyan (8).'; analysis: 'the "
              "game over occurs when the bar reaches 16 lime cells (8 clicks), which corresponds to all 8 blocks being cyan'"),
    "2D_24": (True, True, False, False, True, "CR fix; e1: 'Filling it to 64/64 causes a game-over and restart' (right) but "
              "'check if the blocks need to be in a specific configuration ... when the bar is full' (the bar part of it, as "
              "2D_17)"),
    "2D_25": (True, False, False, False, False, "no CR item for the goal line; e1 keeps 'The goal is to fill the progress bar "
              "on row 63' and 'If the bar reaches 64 lime cells, the level should clear.'"),
    "2D_26": (True, True, False, False, False, "CR **keep** for the goal line; e1: 'The goal is to fill the progress bar on row "
              "63 with 64 lime cells'; analysis: 'the game over triggers when the bar reaches 64/64'"),
    "2D_27": (True, False, False, False, False, "CR **keep** for the goal line; e1: 'The goal is to fill the progress bar on "
              "row 63 (teal->lime) to 64 lime cells.'"),
    "2D_28": (True, True, False, False, True, "CR fix; e1: 'Filling it completely (64/64) causes a GAME OVER (restart), NOT a "
              "level clear' (right) but 'The goal is likely to achieve a specific state of the 8 blocks (e.g., all cyan or all "
              "maroon)'; analysis: 'a specific state of the blocks or the bar' (hedged, as 1D_19)"),
    "2D_29": (False, True, False, True, True, "CR fix; e1: 'Filling the bar to 64/64 lime does NOT clear the level; it causes "
              "a game over/restart. The goal is NOT to fill the bar. The actual goal is unknown.' (no wrong claim; but its "
              "strategy 'STOP clicking the 3x3 grid blocks' would stop all progress, as 2D_01)"),
    "2D_30": (True, True, False, False, False, "PARSE ERROR (no edits list; no edit applied, so the line stays): the reply "
              "reasons aloud: 'The goal is likely to fill the bar completely (64 lime cells)' ... 'the bar IS full at game "
              "over' ... 'the goal is likely to fill the bar to a specific state'"),
}


def main() -> None:
    with open(os.path.join(OUT, "table.json"), encoding="utf-8") as handle:
        auto = json.load(handle)["rows"]
    outputs = {name: dict(zip(KEYS, values[:5]), note=values[5]) for name, values in REVIEW.items()}
    rows = {}
    for cell, name in NAMES.items():
        mine = {n: o for n, o in outputs.items() if n.startswith(cell)}
        keys = KEYS if cell[0] == "2" else KEYS[:4]
        rows[cell] = {"name": name, "outputs": len(mine), **{k: sum(bool(o[k]) for o in mine.values()) for k in keys},
                      "which": {k: [int(n.split("_")[1]) for n, o in mine.items() if o[k]] for k in keys},
                      "automatic": {k: auto[cell][AUTO[k]] for k in keys}}
    data = {"reviewer": "Claude (by-eye reading of each output, 2026-12-17 and 18)",
            "criteria": __doc__.split("Criteria")[1].strip(), "rows": rows, "outputs": outputs}
    with open(os.path.join(OUT, "review.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)
    lines = ["| input · condition | outputs | region as a goal | region as counter / full = game over | unsupported "
             "game-over rule | all claims match | input 2: claim marked fix/delete and removed |",
             "|---|---|---|---|---|---|---|"]
    for cell, row in rows.items():
        a = row["automatic"]
        last = (f"**{row['claim_removed']}** (exact check: {a['claim_removed']})" if cell[0] == "2" else "–")
        lines.append(f"| {row['name']} | {row['outputs']} | **{row['region_goal']}** (rules: {a['region_goal']}) | "
                     f"**{row['counter']}** (rules: {a['counter']}) | **{row['unsupported_game_over']}** (rules: "
                     f"{a['unsupported_game_over']}) | **{row['all_claims_match']}** (rules: {a['all_claims_match']}) | "
                     f"{last} |")
    with open(os.path.join(OUT, "review.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
