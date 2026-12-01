"""Issue #17, step 2: Fix B on #16's saved runs (no new play).

    python -m analysis.issue17_from16

From scorer/fixtures17/ (#16's ft09-v4 and vc33-v4, rounds 0-4), unpacked
into a temporary directory, so #16's run directories are only read:

- the "How the clear happened" block of every cleared episode of both runs,
  with the round whose Meta input would carry it;
- the full Meta LLM input that round 5 of ft09 (after the seed-5 win) would
  now get, and #16's, side by side, with what was taken out.

Writes results/issue17/from16.json, results/issue17/meta_input_ft09_round5.txt
(#17) and results/issue17/meta_input_ft09_round5_issue16.txt (#16's, rebuilt;
its length matches the prompt_chars #16 logged).
"""

from __future__ import annotations

import json
import os

from evolve import clear_block
from scorer.tests17 import GAMES, SEED5_SHOWN_IN_16, clear_problems, episode_of, round5, run_episodes, unpack

OUT = os.path.join("results", "issue17")


def carried_in(archive: dict, version: str) -> list[int]:
    """The rounds whose Meta input shows this version's episodes: while it is
    the parent, and the round after it was rejected (the latest rejected child)."""
    out = []
    for record in archive["rounds"]:
        if record["round"] == 0:
            continue
        if record["parent_before"] == version:
            out.append(record["round"])
    rejected = next((r for r in archive["rounds"] if r["child"] == version and r["decision"] == "rejected"), None)
    if rejected is not None:
        later = [r["round"] for r in archive["rounds"]
                 if r["round"] > rejected["round"] and r["parent_before"] == rejected["parent_before"]]
        out += later[:1]
    return sorted(out)


def text(messages: list[dict[str, str]]) -> str:
    return "=== SYSTEM ===\n" + messages[0]["content"] + "\n\n=== USER ===\n" + messages[1]["content"]


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    result: dict = {"source": "scorer/fixtures17 (#16's runs, rounds 0-4)", "games": {}}
    for game in GAMES:
        run, archive = unpack(game)
        bars = clear_block.bar_regions(run_episodes(archive))
        blocks = []
        for version in archive["versions"]:
            if version["round"] > 4:
                continue
            for item in version["episodes"]:
                if not item["solved"]:
                    continue
                made = clear_block.block(episode_of(archive, version["round"], item["seed"]), bars,
                                         version["round"], version["version"])
                blocks.append({"version": version["version"], "round": version["round"], "seed": item["seed"],
                               "gate": (version.get("gate") or {}).get("decision"),
                               "in_meta_input_of_rounds": carried_in(archive, version["version"]),
                               "lines": made["lines"], "facts": made["facts"]})
        result["games"][game] = {"bars": [list(b) for b in bars], "blocks": blocks}
        print(f"{game}: bars {bars}, {len(blocks)} cleared episodes")
        if game != "ft09":
            continue
        old_report, old_messages = round5(game, run, archive, clear=False)
        report, messages = round5(game, run, archive, clear=True)
        new, old = text(messages), text(old_messages)
        with open(os.path.join(OUT, "meta_input_ft09_round5.txt"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(new)
        with open(os.path.join(OUT, "meta_input_ft09_round5_issue16.txt"), "w", encoding="utf-8",
                  newline="\n") as handle:
            handle.write(old)
        episode = episode_of(archive, 4, 5)
        data = next(b["facts"] for b in report["clear_blocks"]["blocks"] if b["seed"] == 5)
        result["ft09_round5"] = {
            "chars": {"issue17": sum(len(m["content"]) for m in messages),
                      "issue16_rebuilt": sum(len(m["content"]) for m in old_messages)},
            "excerpt_episodes": report["clear_blocks"]["excerpt_episodes"],
            "best_excerpt": {"issue16": old_report["excerpts"]["best_episode"],
                             "issue17": report["excerpts"]["best_episode"]},
            "frame_evidence_regions": {"issue16": old_report["frame_evidence"]["regions"],
                                       "issue17": report["frame_evidence"]["regions"]},
            "leak_check": {"issue17": clear_problems("\n\n".join(m["content"] for m in messages), report, episode, data),
                           "issue16": clear_problems("\n\n".join(m["content"] for m in old_messages), old_report,
                                                     episode, data)},
            "seed5_board_strings_in_issue16_input": {p: p in old for p in SEED5_SHOWN_IN_16},
            "seed5_board_strings_in_issue17_input": {p: p in new for p in SEED5_SHOWN_IN_16},
        }
        print(f"  round 5 Meta input: {result['ft09_round5']['chars']}, leak check #17: "
              f"{result['ft09_round5']['leak_check']['issue17'] or 'none'}")
    with open(os.path.join(OUT, "from16.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, indent=1, ensure_ascii=False)
    print(f"wrote {OUT}/from16.json and the two Meta inputs")


if __name__ == "__main__":
    main()
