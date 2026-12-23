"""Issue #24, step 2: E1's labels and counts on saved runs, no new play and no
model call.

    python -m analysis.issue24_step2 [--out results/issue24]

The goals are sentences of earlier harnesses and Meta LLM outputs (or the
issue's own examples), each with its goal_state fields **filled in by hand**
as the extraction text asks: this shows what the code does with a claim, not
yet how well the model extracts it (offline test 1 measures that). They are
looked up in #20's ft09 run (scorer/fixtures22: 30 episodes, no clear) and in
#16's ft09 and vc33 runs (scorer/fixtures17: rounds 0-4). The scorer's win
condition is looked up the same way, on the test side only.

Writes step2.json, step2.md and extract_prompt.txt (the whole extraction
system prompt with the new kind).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Any

os.environ.setdefault("OPERATION_MODE", "offline")

from evolve import factcheck, goal_check  # noqa: E402
from evolve.goal_check import GoalChecker, load_history  # noqa: E402

BAR = {"rows": [63, 63], "cols": None, "region": None}
COUNTER = {"rows": None, "cols": None, "region": "counter"}
BLOCKS = {"rows": None, "cols": None, "region": "all changing regions"}
# (key, the sentence, where it is from, the fields)
GOALS = [
    ("full", "The goal is to fill the progress bar on row 63 (teal->lime).", "#20's v2-v5 prompt",
     BAR | {"test": "full", "value": None, "whole_goal": True}),
    ("full_partial", "fill the bar, as one of several conditions", "made up",
     BAR | {"test": "full", "value": None, "whole_goal": False}),
    ("at18", "The level clears when the bar reaches 18/64", "the issue's example",
     COUNTER | {"test": "count", "value": 18, "whole_goal": True}),
    ("at6", "The level clears when the bar is nearly empty (around 6/64 filled).", "#22's replay outputs",
     COUNTER | {"test": "count", "value": 6, "whole_goal": True}),
    ("empty", "The goal is to EMPTY the progress bar (0 lime cells).", "#22's replay outputs",
     COUNTER | {"test": "empty", "value": None, "whole_goal": True}),
    ("same", "Make all blocks the same colour", "the issue's example",
     BLOCKS | {"test": "same_colour", "value": None, "whole_goal": True}),
    ("cyan", "The goal is to convert all 8 blocks in the 3x3 grid to cyan (8).", "#22's replay outputs",
     BLOCKS | {"test": "same_colour", "value": "cyan", "whole_goal": True}),
    ("steps", "This requires 32 effective clicks.", "#22's replay outputs",
     {"test": "steps", "value": 32, "whole_goal": True}),
    ("match", "Match the top-left grid", "the issue's example",
     {"rows": None, "cols": None, "region": None, "test": "other", "value": None, "whole_goal": True}),
]
EXAMPLES = [("#20, round 1 (v0's 5 episodes)", "ft09-v6c", 1, "full"), ("#20, round 1", "ft09-v6c", 1, "cyan"),
            ("#16, round 5 (25 episodes, 4 clears)", "ft09", 5, "at6")]


def look_up(run_name: str) -> dict[str, Any]:
    from scorer.tests17 import unpack
    from scorer.tests22 import unpack20
    from scorer.tests24 import win_state

    _run, archive = unpack20() if run_name == "ft09-v6c" else unpack(run_name)
    versions = archive["versions"] if run_name == "ft09-v6c" else [v for v in archive["versions"] if v["round"] <= 4]
    last = max(v["round"] for v in versions) + 1
    rounds = {}
    for round_index in range(1, last + 1):  # what round r's Validate has: every episode of rounds 0..r-1
        entries = [v for v in versions if v["round"] < round_index]
        checker = GoalChecker(load_history(entries))
        goals = {}
        for key, sentence, _where, claim in GOALS:
            if run_name == "vc33" and key not in ("full", "steps"):
                continue
            if run_name == "vc33" and key == "full":
                claim = claim | COUNTER
            if run_name == "vc33" and key == "steps":
                continue
            goals[key] = checker.judge(claim, sentence)
        if run_name != "vc33":
            holds, near, compared, agree = win_state(entries)
            found = goal_check.look_up(checker.history, holds, near)
            goals["win"] = {"label": goal_check.label(found, True), **found, "steps_compared": compared,
                            "steps_agreeing": agree}
        rounds[round_index] = {"info": {k: v for k, v in checker.info().items() if k in (
            "episodes", "attempts", "clears", "regions", "every_step_regions")}, "goals": goals}
    return {"run": run_name, "rounds": rounds}


def cell(result: dict[str, Any]) -> str:
    text = f"`{result['label']}`: {result['reached']} times, {result['episodes']} ep."
    if result["clears"]:
        text += f"; not true at {result['not_true_at']} of {result['clears']} clears"
    return text


def markdown(runs: dict[str, Any]) -> str:
    r20, r16 = runs["ft09-v6c"]["rounds"], runs["ft09"]["rounds"]
    names = {key: (f'"{sentence}" ({where})' if where != "made up" else f"{sentence} (made up)")
             for key, sentence, where, _claim in GOALS} | {"win": "**The scorer's own win condition** (test side only)"}
    columns = [("#20, v0's 5 episodes", r20[1]), ("#20, all 30 episodes, no clear", r20[max(r20)]),
               ("#16 rounds 0-4, 25 episodes, 4 clears", r16[max(r16)])]
    lines = ["| Goal | " + " | ".join(name for name, _r in columns) + " |", "|---" * 4 + "|"]
    for key, name in names.items():
        lines.append(f"| {name} | " + " | ".join(cell(r["goals"][key]) for _n, r in columns) + " |")
    vc33 = runs["vc33"]["rounds"][5]
    lines += ["", f"vc33 (#16, 25 episodes, 12 clears): \"fill the counter\", no place given, is looked up on the "
              f"every-step region found there ({vc33['info']['every_step_regions']}): {cell(vc33['goals']['full'])}.", "",
              "Example lines, as the Meta LLM would read them:", ""]
    for where, run, round_index, key in EXAMPLES:
        lines += [f"- {where}:", f"  `{goal_check.feedback_line(runs[run]['rounds'][round_index]['goals'][key])}`"]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="results/issue24")
    args = parser.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)
    names = ["ft09-v6c", "ft09", "vc33"]
    with ProcessPoolExecutor(3) as pool:
        runs = dict(zip(names, pool.map(look_up, names)))
    runs = json.loads(json.dumps(runs), object_hook=lambda d: {int(k) if k.isdigit() else k: v for k, v in d.items()})
    for name, value in (("step2.json", json.dumps(runs, indent=1)), ("step2.md", markdown(runs)),
                        ("extract_prompt.txt", factcheck.extract_system(True))):
        with open(os.path.join(args.out, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(value)
    print(markdown(runs))
    for name in names:
        for index, data in runs[name]["rounds"].items():
            print(name, "round", index, data["info"]["episodes"], "episodes", data["info"]["clears"], "clears |",
                  ", ".join(f"{k} {v['label']}" for k, v in data["goals"].items()))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
