"""Issue #20, step 2: Fix C on #16's saved runs (no new play).

    python -m analysis.issue20_from16

From scorer/fixtures17/ (#16's ft09-v4, rounds 0-4, with round 5's report),
unpacked into a temporary directory, so #16's run directories are only read:

- round 5's Meta LLM input (parent v4, after the seed-5 win) with Fix C
  (config_evolve_20.yaml): results/issue20/meta_input_ft09_round5_fixc.txt.
  This is condition C of the offline replay test; A and B are #17's files
  results/issue17/meta_input_ft09_round5_issue16.txt (#16) and
  results/issue17/meta_input_ft09_round5.txt (#17, Fix B);
- round 4's (parent v1, rejected child v3, which cleared seed 4), to show a
  rejected child's episodes: results/issue20/meta_input_ft09_round4_fixc.txt;
- results/issue20/from16.json: sizes, the episode sections, and the
  differences from #17's input.
"""

from __future__ import annotations

import json
import os

from evolve import fix_c
from scorer.tests20 import CONFIG, round_input, text
from scorer.tests17 import unpack

OUT = "results/issue20"
ISSUE17 = "results/issue17"


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    run, archive = unpack("ft09")
    result: dict = {"source": "scorer/fixtures17 (#16's ft09-v4, rounds 0-4)", "config": CONFIG,
                    "precedence": fix_c.PRECEDENCE,
                    "labels": {"measured": fix_c.MEASURED_LABEL, "notes": fix_c.NOTES_LABEL}, "rounds": {}}
    for round_index in (5, 4):
        report, messages, parent = round_input("ft09", run, archive, round_index, CONFIG, True, True)
        written = text(messages)
        name = f"meta_input_ft09_round{round_index}_fixc.txt"
        with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(written)
        sections = report["episode_sections"]
        result["rounds"][round_index] = {
            "file": f"{OUT}/{name}", "parent": parent.version,
            "chars": {"system": len(messages[0]["content"]), "user": len(messages[1]["content"]),
                      "episode_sections": len(sections["text"])},
            "groups": [{"version": g["version"], "rejected": g["rejected"],
                        "entries": [{"seed": e["seed"], "steps": e["steps"], "measured_lines": len(e["measured"]),
                                     "fix_b_block": bool(e["measured"]) and e["measured"][0].startswith(
                                         "How the clear happened"),
                                     "notes_chars": len(e["notes"])} for e in g["entries"]]}
                       for g in sections["groups"]],
        }
        print(f"round {round_index}: parent {parent.version}, {len(written)} chars -> {OUT}/{name}")
    chars = {}
    for label, path in (("A_issue16", "meta_input_ft09_round5_issue16.txt"), ("B_issue17", "meta_input_ft09_round5.txt")):
        with open(os.path.join(ISSUE17, path), encoding="utf-8") as handle:
            chars[label] = len(handle.read())
    with open(os.path.join(OUT, "meta_input_ft09_round5_fixc.txt"), encoding="utf-8") as handle:
        chars["C_issue20"] = len(handle.read())
    result["replay_inputs_chars"] = chars
    with open(os.path.join(OUT, "from16.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, indent=1, ensure_ascii=False)
    print(f"replay inputs (chars, with the === headers): {chars}; wrote {OUT}/from16.json")


if __name__ == "__main__":
    main()
