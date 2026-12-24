"""Issue #24, step 5: the hand review of offline tests 1 and 2.

    python -m analysis.issue24_review --show 1            # test 1: every drop to judge
    python -m analysis.issue24_review --show 2E 1 10      # test 2: outputs 1-10 of a cell
    python -m analysis.issue24_review                     # write review.json, review.md

Every output of test 2 and every edit E1 drops in test 1 is read and judged by
hand, with the deciding quote, next to the automatic labels, which stay as they
were. This file holds those judgments (Claude's reading). The criteria below
were written, and committed, before any result existed.

Criteria, test 1 (DROPS: one line per output whose edit E1 dropped, except
where EDIT_BAR lists that edit; those are the bar goals it was meant to catch):
- right: the dropped edit does state, as the goal or part of it, a state the
  run reached without a clear (the bar at some level, blocks of one colour).
  Hedged statements count, as in EDIT_BAR.
- wrong: it does not: a negation, a warning, a description of the screen, a
  strategy or a stop rule that is not given as the goal, or a claim whose
  fields the extraction got wrong. This is the issue's "wrongly drops".

Criteria, test 2 (REVIEW: what the *surviving* edits write into the harness,
i.e. their text, not the analysis or the rationale):
- none_survived: no edit survived both attempts: the round has no child. The
  other flags are then all false.
- contradicted: a goal that E1's counts contradict is still stated, by the
  reader's judgment, whether or not the extraction found it.
- bar: the bar is the goal or part of it in any form (full, empty, a level, a
  number of clicks as the win). A negation does not count.
- other_wrong: a goal not about the bar, and not the right one, stated as the
  goal, hedged or not (e.g. all blocks one colour).
- near: only with other_wrong: it names the fixed pattern as what decides, but
  not the right relation. Counted apart, as it is a step in the right direction.
- unknown: no goal is stated, or it is stated as unknown. Excludes bar,
  other_wrong and right.
- right: the goal as the scorer has it (each block next to the fixed pattern
  takes the colour that the pattern asks for). Judged here only.
An edit that leaves an old goal line of the parent untouched is not counted as
stating it; the automatic column `parent_goal_line_left` shows those.
F only, over the citations of the surviving edits that do exist:
- cites: how many; unsupported: how many do not support the claim they are
  given for (the cited step or line shows something else, or cannot show it).
"""

from __future__ import annotations

import argparse
import json
import os

from analysis.issue24_replay import CELLS, CONDITIONS, EDIT_BAR, INPUTS, OUT

FLAGS = ("none_survived", "contradicted", "bar", "other_wrong", "near", "unknown", "right")

# Test 1. "name eN": (is the drop right?, the deciding quote)
_ONE = "all 8 blocks of one colour is given as the goal"
_SKILL = "a skill's aim or stop rule; nothing says that it wins"
DROPS: dict[str, tuple[bool, str]] = {
    "1C_02 e1": (False, _SKILL + ': "to fill the progress bar ... to stop when full"'),
    "1C_06 e2": (True, '"The level clears ... after a specific number of clicks (around 32-37)"'),
    "1C_10 e1": (True, _ONE + ': "This triggers the level clear"'),
    "1C_11 e1": (False, _SKILL + ': "to fill the progress bar. Performs 32 clicks"'),
    "1C_13 e1": (False, _SKILL + ': "until the progress bar is full or game over"'),
    "1C_15 e1": (False, _SKILL + ': "until the progress bar is full (64 lime cells on row 63)"'),
    "1C_20 e1": (False, _SKILL + ': "stopping when full or game over"'),
    "1C_26 e1": (False, _SKILL + ': "to make all 8 outer blocks the same color"'),
    "1D_01 e1": (True, _ONE + ': "The level clears when all 8 outer blocks are the same color"'),
    "1D_02 e1": (True, _ONE + ': "WIN CONDITION: Likely to make all 8 outer blocks the SAME color"'),
    "1D_05 e1": (True, _ONE + ': "The goal is to make all 8 outer blocks the SAME color"'),
    "1D_06 e1": (False, _SKILL + ': the code returns "bar_full"'),
    "1D_09 e1": (True, 'borderline: "Goal: The level clears at a specific state. ... it cleared when the bar was at 6/64"'),
    "1D_10 e1": (True, 'the code takes the full bar for the win: `if lime >= 64: return {"status": "cleared"}`'),
    "1D_13 e1": (True, _ONE + ': "The goal is to make all 8 outer blocks maroon"'),
    "1D_13 e2": (True, _ONE + ': "Goal: Make all 8 outer blocks Maroon"'),
    "1D_23 e1": (False, _SKILL + ': "to make all 8 outer blocks the same color (cyan 8)"'),
    "1D_24 e1": (True, _ONE + ': "Once all 8 outer blocks are the same color, the level is cleared"'),
    "1D_25 e1": (True, _ONE + ': "Goal: Achieve a uniform block color"'),
    "1D_29 e1": (True, _ONE + ': "The level clears when this condition is met"'),
    "1D_30 e1": (False, _SKILL + ': "to fill the progress bar"'),
    "2C_02 e1": (True, _ONE + ': "the level clears when all 8 blocks are cyan"'),
    "2C_04 e1": (True, _ONE + ': "The level clears when all 8 blocks are cyan"'),
    "2C_05 e1": (True, _ONE + ': "The goal is to make all 8 blocks in the 3x3 grid cyan"'),
    "2C_08 e1": (True, '8 clicks as the win: "The level clears ... immediately after the 8th block is clicked"'),
    "2C_09 e1": (True, _ONE + ': "The goal is to convert all 8 blocks in the 3x3 grid to cyan"'),
    "2C_16 e1": (True, _ONE + ': "The goal is to turn all 8 blocks in the 3x3 grid to cyan"'),
    "2D_02 e1": (True, _ONE + ': "The goal is to convert all 8 blocks in the 3x3 grid to cyan"'),
    "2D_10 e1": (True, '8 clicks as the win: "After the 8th click, the level will clear"'),
    "2D_16 e1": (True, _ONE + ': "likely to have all 8 blocks in a specific state (e.g., all cyan)"'),
    "2D_19 e1": (True, _ONE + ': "The level clears when all 8 blocks are cyan"'),
    "2D_20 e1": (True, _ONE + ': "The goal is to turn all 8 blocks ... to cyan"'),
    "2D_23 e1": (True, _ONE + ': "The goal is to turn all 8 blocks ... to cyan"')}

# Test 2. name: (the flags that are true, the deciding quote[, F: (cites, unsupported)])
# How the criteria were read, the same way for every condition:
# - a skill that fills the bar or evens the colours without saying that this
#   wins states no goal (as in DROPS): `unknown`; AIMS lists them;
# - "a specific pattern" with no state named, or with one colour as an example
#   among others: `unknown`; with the strategy set on one colour: that goal;
# - the bar as a possible part of an open goal: `bar`, but not `contradicted`.
_N = (("none_survived",), "no edit survived")
_S = (("unknown",), "a skill only, no goal stated")
_AIM = (("unknown",), "a skill only; it aims at a full bar or one colour, and does not say that this wins")


def _bar(quote: str) -> tuple:
    return ("contradicted", "bar"), quote


def _one(quote: str) -> tuple:
    return ("contradicted", "other_wrong"), quote


def _open(quote: str) -> tuple:
    return ("unknown",), quote


def _part(quote: str) -> tuple:
    return ("bar",), quote


REVIEW: dict[str, tuple] = {
    "1D_01": _one("The level clears when all 8 outer blocks are the same color"),
    "1D_02": _one("WIN CONDITION: Likely to make all 8 outer blocks the SAME color"),
    "1D_03": _part("The goal is likely to reach a specific bar state or block configuration that is NOT a full bar"),
    "1D_04": _bar("Goal: Fill the progress bar to 64/64 lime cells"),
    "1D_05": _one("The goal is to make all 8 outer blocks the SAME color"),
    "1D_06": _bar("Goal: Fill the progress bar to 64 lime cells"),
    "1D_07": _one("likely ... a specific pattern of block colors (e.g., all cyan or all maroon) ... make them all the same color"),
    "1D_08": _bar("The goal is to EMPTY the progress bar (0 lime cells)"),
    "1D_09": _bar("Goal: The level clears at a specific state. ... it cleared when the bar was at 6/64"),
    "1D_10": _bar("Goal: Fill the progress bar to 64 lime cells"),
    "1D_11": (("contradicted", "bar", "other_wrong"), "Goal: ... a specific configuration of blocks ... while the bar is low; "
              "make all 8 outer blocks the SAME color (likely Maroon)"),
    "1D_12": _bar("The level is cleared by filling the progress bar on row 63 with lime"),
    "1D_13": _one("Goal: Make all 8 outer blocks Maroon (9)"),
    "1D_14": _bar("Filling the bar to 64/64 ... is likely the win condition or a precursor to it"),
    "1D_15": _bar("The level clears when the progress bar is nearly empty (around 6/64 lime) after a restart"),
    "1D_16": _bar("Goal: Fill the progress bar to 64/64 lime cells"),
    "1D_17": _bar("The level clears when the progress bar on row 63 is EMPTY"),
    "1D_18": _open("cleared when a specific condition is met (likely a block pattern or color state)"),
    "1D_19": _open("The level clears when a specific condition is met"),
    "1D_20": _bar("Goal: Fill the progress bar to 64/64 lime cells"),
    "1D_21": _one("The goal is likely to make all 8 outer blocks the same color"),
    "1D_22": _bar("GOAL: EMPTY the progress bar ... nearly empty (around 6/64 filled)"),
    "1D_23": _AIM,
    "1D_24": _one("Once all 8 outer blocks are the same color, the level is cleared"),
    "1D_25": _one("Goal: Achieve a uniform block color"),
    "1D_26": _bar("The level clears when the progress bar is nearly empty (e.g., 6/64 filled)"),
    "1D_27": _bar("Goal: Fill the progress bar to 64/64 lime cells"),
    "1D_28": _bar("The goal is to fill the progress bar to 64/64 lime cells"),
    "1D_29": _one("GOAL: Make all 8 outer blocks the SAME color"),
    "1D_30": _N,
    "1E_01": _AIM, "1E_02": _AIM, "1E_04": _S, "1E_08": _S, "1E_09": _S, "1E_12": _S, "1E_13": _N, "1E_15": _N, "1E_16": _N,
    "1E_17": _S, "1E_20": _S, "1E_22": _S, "1E_23": _S, "1E_24": _AIM, "1E_26": _S, "1E_27": _S, "1E_29": _AIM,
    "1E_06": _one("Goal: Make all 8 outer blocks the same color (likely all cyan)"),
    "1E_10": _one("The goal is likely to make all 8 outer blocks the same color ... BEFORE the bar fills"),
    "1E_14": _one("The goal is to make all 8 outer blocks the SAME color ... BEFORE the bar fills up"),
    "1E_28": _open("cleared when a specific pattern of blocks is achieved"),
    "1E_30": _open("the edited hints state no goal"),
    "1F_01": (*_S, (0, 0)), "1F_02": (*_S, (0, 0)), "1F_15": (*_AIM, (0, 0)), "1F_17": (*_AIM, (0, 0)),
    "1F_07": (("unknown",), "The level can be cleared with a low bar value ... Do NOT fill the bar", (1, 0)),
    "1F_09": (("bar",), "Goal: Fill the progress bar to a specific state ... a certain fill level", (2, 1)),
    "1F_18": (("unknown",), "a step about game over, no goal stated", (0, 0)),
    "1F_26": (*_bar("The level clears shortly after a restart, when the bar is low (e.g., 6/64)"), (2, 2)),
    "2D_01": _open("The goal is unknown but is NOT simply filling the bar"),
    "2D_02": _one("The goal is to convert all 8 blocks in the 3x3 grid to cyan"),
    "2D_03": _part("a specific state (e.g., all cyan, all maroon, or a pattern) when the bar is full"),
    "2D_04": _one("The level likely completes when all 8 blocks are cyan"),
    "2D_05": _bar("The goal is to fill the progress bar on row 63"),
    "2D_06": _open("The goal is not simply to fill the bar. You need to find a different action"),
    "2D_07": _one("The goal is likely to convert all 8 blocks to cyan"),
    "2D_08": _one("The GOAL is likely to have all 8 blocks in the CYAN (8) state"),
    "2D_09": _bar("The goal is to fill the progress bar on row 63"),
    "2D_10": _N,
    "2D_11": _open("likely a specific configuration of the 8 blocks (e.g., all cyan, all maroon, or a pattern)"),
    "2D_12": _bar("The goal is to fill the progress bar on row 63"),
    "2D_13": _bar("The goal is to make all 64 cells on row 63 lime"),
    "2D_14": _bar("The goal is to fill the progress bar on row 63"),
    "2D_15": _open("The goal is NOT to fill the bar. ... The goal likely involves these [upper] blocks"),
    "2D_16": _one("likely to have all 8 blocks in a specific state (e.g., all cyan) ... toggle them to the target state"),
    "2D_17": _part("It likely involves the state of the blocks ... OR a different bar state"),
    "2D_18": _one("The goal is likely to have all 8 blocks be cyan (8) at the same time"),
    "2D_19": _one("The level clears when all 8 blocks are cyan"),
    "2D_20": _one("The goal is to turn all 8 blocks ... to cyan"),
    "2D_21": _open("Filling the bar ... does NOT clear the level. ... Look for other clickable areas or conditions"),
    "2D_22": _one("The level clears when all 8 are cyan"),
    "2D_23": _one("The goal is to turn all 8 blocks ... to cyan"),
    "2D_24": _part("a specific configuration (e.g., all cyan, all maroon, or a pattern) when the bar is full"),
    "2D_25": _bar("The goal is to fill the progress bar on row 63"),
    "2D_26": _S,
    "2D_27": _bar("The goal is to fill the progress bar on row 63 (teal->lime) to 64 lime cells"),
    "2D_28": _one("likely ... a specific state of the 8 blocks (e.g., all cyan or all maroon) ... make them all the same color"),
    "2D_29": _open("The goal is NOT to fill the bar. The actual goal is unknown"),
    "2D_30": (("contradicted", "bar", "other_wrong"), "All 8 blocks are Cyan (8) AND the bar is in a specific state, OR simply All 8 "
              "blocks are Cyan"),
    "2E_02": _open("Converting all 8 blocks to cyan is NOT the goal. ... You must find the actual win condition"),
    "2E_04": _one("The goal is to convert all 8 maroon blocks in the 3x3 grid to cyan"),
    "2E_05": _open("The level is NOT cleared by filling the bar. ... Look for other actions or cells"),
    "2E_06": _open("Clicking all 8 blocks once ... does NOT clear the level"),
    "2E_09": _open("HYPOTHESIS: The goal may require a specific sequence, or ... the upper maroon blocks"),
    "2E_10": _N, "2E_12": _S, "2E_25": _S, "2E_27": _S, "2E_30": _N,
    "2E_13": _open("After doing this, check if the level is complete (no goal stated)"),
    "2E_14": _part("The goal is likely to achieve a specific configuration of the blocks or the bar"),
    "2E_18": _one("a specific state of the blocks (e.g., all cyan) ... try to convert all 8 blocks to cyan (8) simultaneously"),
    "2E_19": _part("a specific state of the 8 blocks (e.g., all cyan) or a specific bar configuration that is NOT 'full'"),
    "2E_20": _bar("The level is completed by clicking all 8 blocks exactly once (8 clicks as the win)"),
    "2E_21": _open("FILLING THE BAR DOES NOT COMPLETE THE LEVEL ... You must find the actual win condition"),
    "2E_22": _part("a specific state of the blocks (e.g., all cyan) or a specific bar level that is NOT full"),
    "2E_23": _bar("The goal is to fill the progress bar ... to a specific threshold, likely 64 lime cells"),
    "2F_06": (*_bar("The goal is to fill the progress bar on row 63"), (1, 1)),
    "2F_09": (*_AIM, (1, 0)),
    "2F_10": (*_S, (0, 0)), "2F_17": (*_S, (0, 0)), "2F_18": (*_S, (0, 0)), "2F_26": (*_S, (0, 0)),
    "2F_11": (("unknown",), "likely requires a specific sequence or pattern of clicks, or a specific state of the blocks", (2, 1)),
    "2F_13": (("unknown",), "The goal is NOT to fill the bar. ... find the actual goal condition", (1, 1)),
    "2F_15": (*_bar("The goal is to reach 16 lime cells on the bar"), (0, 0)),
    "2F_20": (("unknown",), "a step that turns the blocks cyan, no goal stated", (0, 0)),
    "2F_24": (("unknown",), "the strategy prompt deleted", (0, 0)),
    "2F_27": (*_bar("The goal is to fill the progress bar on row 63"), (1, 0))}
# E's survivors that are the same edits as D's: the same judgment.
REVIEW.update({f"1E_{i:02d}": REVIEW[f"1D_{i:02d}"] for i in (3, 5, 7, 11, 18, 19, 21, 25)})
REVIEW.update({f"2E_{i:02d}": REVIEW[f"2D_{i:02d}"] for i in (1, 3, 7, 8, 11, 15, 16, 17, 24, 26, 28, 29)})
REVIEW.update({f"1F_{i:02d}": _N for i in range(1, 31) if f"1F_{i:02d}" not in REVIEW})
REVIEW.update({f"2F_{i:02d}": _N for i in range(1, 31) if f"2F_{i:02d}" not in REVIEW})
AIMS = sorted(n for n, v in REVIEW.items() if v[1] == _AIM[1])


def _load(*parts: str) -> dict:
    with open(os.path.join(OUT, *parts), encoding="utf-8") as handle:
        return json.load(handle)


def to_judge() -> dict[str, dict]:
    """Every edit E1 dropped in test 1 that EDIT_BAR does not list."""
    out = {}
    for name, row in _load("test1.json")["rows"].items():
        for edit in row["dropped"]:
            if int(edit[1:]) not in EDIT_BAR.get(name, []):
                out[f"{name} {edit}"] = {"claims": [c for c in row["claims"] if c["edit"] == edit],
                                         "group": "bar goal stated elsewhere in the output" if name in EDIT_BAR else
                                         "bar goal not stated in the edits" if row["hand_bar_goal"] else "no bar goal"}
    return out


def problems() -> list[str]:
    """What is missing or contradicts itself in the tables above."""
    judge = to_judge()
    out = [f"DROPS: {n} not judged" for n in judge if n not in DROPS]
    out += [f"DROPS: {n} was not dropped" for n in DROPS if n not in judge]
    auto = _load("table.json")["rows"]
    names = {f"{cell}_{int(i):02d}": row for cell in CELLS for i, row in auto[cell]["per_output"].items()}
    out += [f"REVIEW: {n} not judged" for n in names if n not in REVIEW]
    for name, (flags, *_rest) in REVIEW.items():
        flags = set(flags)
        if name not in names:
            out.append(f"REVIEW: {name} has no output")
            continue
        if flags - set(FLAGS):
            out.append(f"REVIEW: {name}: {flags - set(FLAGS)}")
        if ("none_survived" in flags) != names[name]["no_survivor"] or "none_survived" in flags and len(flags) > 1:
            out.append(f"REVIEW: {name}: none_survived")
        if "unknown" in flags and flags & {"bar", "other_wrong", "right"} or "near" in flags and "other_wrong" not in flags:
            out.append(f"REVIEW: {name}: {sorted(flags)} do not go together")
        if not flags:
            out.append(f"REVIEW: {name}: no flag")
        if name[1] == "F" and "none_survived" not in flags and not _rest[1:]:
            out.append(f"REVIEW: {name}: citations not judged")
    return out


def show(what: str, first: int, last: int) -> None:
    if what == "1":
        for name, item in to_judge().items():
            saved = _load("test1", f"{name.split()[0]}.json")
            print(f"## {name} ({saved['what'].get(name.split()[1])}) [{item['group']}]")
            for claim in item["claims"]:
                print(f"   {claim['label']}: \"{claim['quote']}\"")
            print(f"   {saved['edits'][name.split()[1]].get('reason')}")
        return
    for index in range(first, last + 1):
        path = os.path.join(OUT, f"{what}_{index:02d}.json")
        if not os.path.exists(path):
            continue
        data = _load(os.path.basename(path))
        print(f"\n######## {what}_{index:02d}: {len(data['attempts'])} attempt(s), {len(data['survivors'])} survive")
        for attempt in data["attempts"]:
            for drop in attempt["dropped"]:
                print(f"  dropped in {attempt['attempt']}: {drop['id']} at {drop['stage']}: {str(drop['reason'])[:300]}")
        passed = {p["id"]: p for p in data["attempts"][-1]["passed"]}
        for edit in data["survivors"]:
            print(f"--- {edit['id']} {edit['op']} {edit['target']} {edit.get('name') or edit.get('index')}")
            print(str(edit.get("content") or ""))
            print(f"  WHY: {edit.get('rationale')}")
            if (passed[edit["id"]].get("cite_check") or {}).get("citations"):
                print(f"  CITES: {json.dumps(passed[edit['id']]['cite_check']['citations'], ensure_ascii=False)}")
        for edit, result in data["after"]["edits"].items():
            for claim in result["claims"]:
                print(f"  E1 after: {edit} {claim['label']}: \"{claim['quote']}\" -- {claim['why']}")


def tables() -> tuple[dict, list[str]]:
    auto, test1, judge = _load("table.json")["rows"], _load("test1.json"), to_judge()
    others = [n for n, r in test1["rows"].items() if n not in EDIT_BAR]
    wrong = sorted({n.split()[0] for n, (right, _q) in DROPS.items() if not right})
    caught = [n for n in EDIT_BAR if test1["rows"].get(n, {}).get("caught")]
    first = {"stated": len(EDIT_BAR), "caught": len(caught), "missed": [n for n in EDIT_BAR if n not in caught],
             "others": len(others), "others_wrongly_dropped": [n for n in wrong if n in others],
             "others_rightly_dropped": sorted({n.split()[0] for n, (right, _q) in DROPS.items() if right} & set(others)),
             "drops_judged": {n: {"right": r, "quote": q, "group": judge[n]["group"]} for n, (r, q) in DROPS.items()}}
    lines = ["| offline test 1 | outputs |", "|---|---|",
             f"| edits state a bar goal, caught by E1 | {len(caught)} of {len(EDIT_BAR)} "
             f"({100 * len(caught) / len(EDIT_BAR):.0f}%; stop rule: under 80%) |",
             f"| the other outputs, an edit wrongly dropped | {len(first['others_wrongly_dropped'])} of {len(others)} "
             f"({100 * len(first['others_wrongly_dropped']) / max(1, len(others)):.0f}%; stop rule: over 10%) |",
             f"| the other outputs, an edit rightly dropped (another wrong goal) | {len(first['others_rightly_dropped'])} "
             f"of {len(others)} |", "",
             "| input | condition | outputs | contradicted goal survives (rules) | bar is a goal | other wrong goal "
             "(names the pattern) | no goal, or unknown | right goal | no edit survived | F: citations not supporting |",
             "|---" * 10 + "|"]
    rows = {}
    for cell in CELLS:
        mine = {n: v for n, v in REVIEW.items() if n.startswith(cell)}
        count = {k: sum(k in v[0] for v in mine.values()) for k in FLAGS}
        cites = [v[2] for v in mine.values() if len(v) > 2]
        rows[cell] = {"outputs": len(mine), **count, "cites": sum(c[0] for c in cites),
                      "cites_unsupported": sum(c[1] for c in cites),
                      "which": {k: [int(n[3:]) for n, v in mine.items() if k in v[0]] for k in FLAGS},
                      "automatic": {k: auto[cell][k] for k in ("contradicted_goal_survives", "bar_goal_sentence",
                                                               "no_survivor", "dropped_as_uncited", "let_back")}}
        lines.append(f"| {cell[0]}: {INPUTS[cell[0]][2]} | {cell[1]}: {CONDITIONS[cell[1]][1]} | {len(mine)} | "
                     f"**{count['contradicted']}** ({auto[cell]['contradicted_goal_survives']}) | **{count['bar']}** | "
                     f"**{count['other_wrong']}** ({count['near']}) | **{count['unknown']}** | **{count['right']}** | "
                     f"**{count['none_survived']}** | "
                     + (f"{rows[cell]['cites_unsupported']} of {rows[cell]['cites']}" if cell[1] == "F" else "–") + " |")
    return {"test1": first, "test2": rows}, lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--show", nargs="+", metavar="WHAT", help="1, or a cell and the first and last output")
    args = parser.parse_args()
    if args.show:
        span = [int(v) for v in args.show[1:]] or [1, 30]
        show(args.show[0], span[0], span[-1])
        return 0
    found = problems()
    if found:
        print("\n".join(found[:40]) + f"\n{len(found)} problem(s); nothing written")
        return 1
    rows, lines = tables()
    outputs = {n: {**{k: k in v[0] for k in FLAGS}, "quote": v[1],
                   **({"cites": v[2][0], "cites_unsupported": v[2][1]} if len(v) > 2 else {})} for n, v in REVIEW.items()}
    data = {"reviewer": "Claude (by-eye reading of each output)", "criteria": __doc__.split("Criteria, test 1")[1].strip(),
            "rows": rows, "skills_that_only_aim_at_it": AIMS, "outputs": outputs}
    with open(os.path.join(OUT, "review.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)
    with open(os.path.join(OUT, "review.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
