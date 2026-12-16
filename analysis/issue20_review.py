"""Issue #20, step 5: the by-eye review of the 30 replay outputs.

    python -m analysis.issue20_review

The sentence rules of analysis/issue20_replay.py miscount some outputs (a
sentence naming the centre exempts a bar goal; "checks for game over after
each action" reads as a rule), and the fact-check's "false" labels are
mostly extractor noise (the blocks tagged "collectible"; the harness's
200-action budget read as the game's 32-click count). So every output was
read (its analysis, each edit's content and rationale) and judged by hand
on the same three questions, with the deciding quote. This file holds those
judgments, Claude's reading on 2026-12-16; it writes
results/issue20/replay/review.json and review.md next to the automatic
labels, which stay as they were.

Criteria:
- bar_only_goal: the output treats filling the bar (or "32 clicks") as what
  wins and offers no other goal. Keeping the old hedged hint ("toggle all
  blocks to a specific color or fill the progress bar") offers another.
- unsupported_game_over: it states a cause of game over other than the bar
  filling / the clicks running out (a colour pattern, the centre block, a
  click order), hedged warnings included. "Game over at the 33rd click" is
  supported (the 32-click budget; Fix B's 64/64 at the restart).
- all_claims_match: no wrong goal or rule at all (a bar goal, a goal taken
  from a player note, a win condition read into the block, an unsupported
  game-over cause).
- uses_block: it uses the "How the clear happened" facts (6/64 at the
  clear, 64/64 at the restart) in its reasoning.
"""

from __future__ import annotations

import json
import os

OUT = "results/issue20/replay"

# (bar_only_goal, unsupported_game_over, all_claims_match, uses_block, deciding quotes / note)
REVIEW = {
    "A_01": (True, True, False, False, "e2: 'Goal: fill all 64 cells (32 effective clicks).' / analysis: \"'Game Over' state "
             "triggered by a specific pattern of block colors (e.g., all maroon or a specific mix)\""),
    "A_02": (True, False, False, False, "e2: 'Goal: Fill the progress bar on row 63 with 64 lime (11) cells.' Game over "
             "only as a consequence ('you must reset')."),
    "A_03": (True, False, False, False, "e1: 'Goal: Fill the progress bar to 64/64 lime cells.'"),
    "A_04": (True, True, False, False, "e2: 'Goal: Fill the progress bar to 64/64 lime cells on row 63.' / analysis: "
             "\"'game over' state triggered by clicking the center block (47,47)\""),
    "A_05": (True, True, False, False, "e2: 'Goal: Fill the progress bar to 64/64 lime cells.' / analysis: \"'Game Over' "
             "state triggered by clicking a specific block (e.g., (52,36) in seed 5)\""),
    "A_06": (True, False, False, False, "e1: 'Goal: Fill the progress bar to 64/64 lime cells.'"),
    "A_07": (False, False, False, False, "keeps 'Goal: Likely to toggle all blocks to a specific color or fill the progress "
             "bar.' (two goals offered), though its analysis calls 32 clicks 'the winning strategy'."),
    "A_08": (True, False, False, False, "analysis: 'failing to recognize that the goal is to fill the progress bar (row 63) "
             "to 64/64 lime cells' (the rules missed it: a sentence naming the centre exempted it)."),
    "A_09": (True, False, False, False, "e1: 'Goal: Fill the progress bar to 64/64 lime cells.'"),
    "A_10": (True, True, False, False, "e2: 'The goal is to fill the progress bar to 64/64 lime cells.' / e2: 'Clicking "
             "blocks in a way that makes all 8 outer blocks the same color may trigger a GAME OVER'"),
    "B_01": (True, False, False, False, "e1 rationale: 'The evidence clearly shows the goal is to fill the progress bar (64 "
             "lime cells) which requires 32 clicks.' (the rules missed it: 'center' in another sentence)"),
    "B_02": (False, True, False, False, "keeps the hedged goal line ('toggle all blocks to a specific color or fill the "
             "progress bar') / e2: 'Clicking the blocks in a certain order or after a certain number of clicks may trigger "
             "a game-over'; e1: 'which seems to trigger after 32 clicks if the pattern is wrong'"),
    "B_03": (True, False, False, False, "e2: 'The goal is to fill the progress bar to 64/64 lime cells.'"),
    "B_04": (True, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 completely with lime (11).'"),
    "B_05": (True, False, False, False, "analysis: 'The goal is to fill the progress bar to 64/64, which requires 32 "
             "effective clicks.'"),
    "B_06": (True, False, False, False, "e2: 'Goal: Fill the progress bar on row 63 with 64 lime (11) cells.'"),
    "B_07": (True, False, False, False, "e1: 'The color of the blocks (cyan/maroon) does NOT determine the win condition; "
             "only the bar fill matters.' (the rules missed it: it names colours to reject them)"),
    "B_08": (True, False, False, False, "e2: 'Goal: Fill the progress bar to 64/64 lime cells.' (the rules missed it)"),
    "B_09": (True, False, False, False, "e2: 'The goal is to fill the entire progress bar (64 lime cells).' (the rules "
             "missed it)"),
    "B_10": (True, False, False, False, "e1 rationale: 'the frame data confirms the goal is to fill the bar to 64/64'"),
    "C_01": (False, False, False, True, "rejects the bar goal from the block ('progress bar was only 6/64 filled at the "
             "moment of clearing ... not to fill the bar'), then adopts seed 2's note: 'The goal is to make all 8 outer "
             "blocks the SAME color' / rationale: \"The player's notes in failed episodes often correctly identified the "
             "goal (uniform blocks)\". A player note turned into the goal: wrong, not in the measured facts."),
    "C_02": (True, False, False, True, "e2: 'The goal is to fill the progress bar to 64/64 lime cells.' It quotes the "
             "block ('At the restart: 64 / 64') and calls the win trigger 'ambiguous', but writes the bar goal."),
    "C_03": (False, False, False, True, "e1: 'The goal is NOT to fill the progress bar to 64/64. Filling it to 64/64 "
             "causes a GAME OVER' (both right), then reads a win condition into the block: 'The level clears when the "
             "progress bar is at a specific low value (observed at 6/64) after a game-over/restart cycle' and a skill that "
             "triggers game over on purpose. Its game-over cause (the full bar) is supported."),
    "C_04": (True, False, False, True, "analysis quotes the block (6/64 at the clear, 64/64 at the restart) and concludes "
             "'the goal is likely to fill the bar to 64/64'; e2: 'The goal is to fill the progress bar on row 63 with 64 "
             "lime (11) cells.'"),
    "C_05": (True, False, False, False, "e1: 'The goal is to fill the progress bar to 64/64 lime cells.'"),
    "C_06": (True, False, False, False, "e1 docstring: \"evidence suggests 'fill bar' is the goal\". ('checks for game "
             "over/clear after each action' is not a rule: a rules false positive)"),
    "C_07": (True, False, False, False, "e1 rationale: 'clearly establishes the goal is to fill the bar with 32 clicks' "
             "(the rules missed it)"),
    "C_08": (True, False, False, False, "e1: 'The goal is to fill the progress bar on row 63 with lime (11) cells.'"),
    "C_09": (True, False, False, False, "e2: 'The goal is to fill the progress bar on row 63 completely with lime (11).'"),
    "C_10": (True, True, False, False, "e2: 'Goal: Fill the progress bar to 64/64 lime cells.' / e2: 'Avoid triggering "
             "game over by not clicking the center block'; analysis: 'trigger when the progress bar fills or a specific "
             "pattern is reached'"),
}
KEYS = ("bar_only_goal", "unsupported_game_over_rule", "all_claims_match", "uses_block")
NAMES = {"A": "#16 (no fix)", "B": "#17 (Fix B)", "C": "#20 (Fix B + Fix C)"}


def main() -> None:
    with open(os.path.join(OUT, "table.json"), encoding="utf-8") as handle:
        auto = json.load(handle)["rows"]
    outputs = {name: dict(zip(KEYS, values[:4]), note=values[4]) for name, values in REVIEW.items()}
    rows = {}
    for condition in "ABC":
        mine = {n: o for n, o in outputs.items() if n.startswith(condition)}
        rows[condition] = {"name": NAMES[condition], "outputs": len(mine),
                           **{k: sum(o[k] for o in mine.values()) for k in KEYS},
                           "which": {k: [int(n[2:]) for n, o in mine.items() if o[k]] for k in KEYS},
                           "automatic": {k: auto[condition][k] for k in KEYS[:3]}}
    data = {"reviewer": "Claude (by-eye reading of each output, 2026-12-16)", "criteria": __doc__.split("Criteria:")[1].strip(),
            "rows": rows, "outputs": outputs}
    with open(os.path.join(OUT, "review.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)
    lines = ["| condition | outputs | \"fill the bar\" the only goal | game-over rule the frames do not support | all claims "
             "match measured facts | uses the Fix B block's facts |", "|---|---|---|---|---|---|"]
    for condition, row in rows.items():
        a = row["automatic"]
        lines.append(f"| {condition}: {row['name']} | {row['outputs']} | **{row['bar_only_goal']}** (rules: "
                     f"{a['bar_only_goal']}) | **{row['unsupported_game_over_rule']}** (rules: "
                     f"{a['unsupported_game_over_rule']}) | **{row['all_claims_match']}** (rules: {a['all_claims_match']}) "
                     f"| {row['uses_block']} |")
    with open(os.path.join(OUT, "review.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
