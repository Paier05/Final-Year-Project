"""Issue #25, before the run: F3 on #23's saved episodes (no model, no play).

    python -m analysis.issue25_f3 [--runs runs] [--out results/issue25/f3_issue23]

For each game, the skills called in episodes that cleared a level against
those that did not (evolve/level_split.py), over

  evolution  every evaluated episode of #23's run, seeds 1-5: what the Meta
             LLM would have read after its last round;
  all        the same plus the final check's episodes (seeds 6-10) of the
             run's own versions.

#23's control run is left out: it played #18's harnesses, which share almost
no skill source with #23's.

Two columns the Meta LLM's section does not have, for the question "does any
skill separate cleared from failed levels?":

- calls per 10 actions on the level: an episode that clears a level leaves it
  early, so its plain call count is lower whatever the skill did;
- p: Fisher's exact test on called / not called, and a permutation test
  (10,000 shuffles, fixed seed) on the calls per 10 actions, both two-sided,
  not corrected for the number of skills tested (the count is given).

Writes <out>.json and <out>.md.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
from typing import Any

from evolve import level_split
from evolve.harness import load_harness

GAMES = ("ls20", "ft09", "vc33")


def fisher(a: int, n: int, b: int, m: int) -> float:
    """Two-sided p for a of n against b of m."""
    total, hits = n + m, a + b
    p = [math.comb(n, k) * math.comb(m, hits - k) / math.comb(total, hits)
         for k in range(max(0, hits - m), min(n, hits) + 1)]
    seen = math.comb(n, a) * math.comb(m, b) / math.comb(total, hits)
    return min(1.0, sum(x for x in p if x <= seen * (1 + 1e-9)))


def permutation(x: list[float], y: list[float], n: int = 10_000) -> float:
    if not x or not y or len(set(x + y)) == 1:
        return 1.0
    rng, pool = random.Random(25), x + y
    seen = abs(sum(x) / len(x) - sum(y) / len(y))
    hits = 0
    for _ in range(n):
        rng.shuffle(pool)
        a, b = pool[:len(x)], pool[len(x):]
        hits += abs(sum(a) / len(a) - sum(b) / len(b)) >= seen - 1e-12
    return (hits + 1) / (n + 1)


def final_check_versions(runs: str, game: str, versions: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The final check's episodes as archive entries of the versions played."""
    folder = os.path.join(runs, "final_check_v8", game)
    if not os.path.exists(os.path.join(folder, "manifest.json")):
        return []
    with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as handle:
        labels = [x for x in json.load(handle)["labels"] if not x.get("same_as")]
    with open(os.path.join(folder, "results.jsonl"), encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]
    out = []
    for label in labels:
        own = versions[label["version"]]
        episodes = [{"seed": r["seed"], "win_levels": own["episodes"][0].get("win_levels"),
                     "level1_score": r["level1_score"],
                     "trajectory": os.path.join(folder, "trajectories", f"round_{label['round']}", f"seed_{r['seed']}.jsonl")}
                    for r in rows if r["version_label"] == label["label"]]
        out.append({"version": f"{label['version']} (final check)", "round": 100 + label["round"], "episodes": episodes,
                    "skill_usage": own["skill_usage"]})
    return out


def rate(episode: dict[str, Any], name: str, level: int, actions: dict[int, int]) -> float:
    calls = sum(c["calls"].get(name, 0) for c in episode["cells"] if c["level"] == level)
    return 10 * calls / max(1, actions.get(level, 0))  # 0: it ended right at the clear before


def _actions(episode: dict[str, Any], path: str) -> dict[int, int]:
    """Actions taken on each level of an episode."""
    from evolve.action_loop import read_records
    from evolve.replay import tool_calls

    out: dict[int, int] = {}
    for cell, record in zip(episode["cells"], tool_calls(read_records(path))):
        out[cell["level"]] = out.get(cell["level"], 0) + len(record.get("actions") or [])
    return out


def rows_of(versions: list[dict[str, Any]]) -> dict[str, Any]:
    episodes = level_split.episodes_of(versions)
    for episode, item in zip(episodes, (e for v in versions for e in v["episodes"])):
        episode["actions"] = _actions(episode, item["trajectory"])
    ids = sorted({sid for e in episodes for sid in e["skills"].values()})
    out: dict[str, Any] = {"episodes": len(episodes), "reached": {}, "rows": []}
    for level in level_split.levels_of(episodes):
        mode = level_split.split_mode(episodes, level)
        here = [e for e in episodes if e["reached"] >= level]
        out["reached"][level] = {"reached": len(here), "cleared": sum(e["cleared"] >= level for e in here), "split": mode}
        for sid in ids:
            numbers = level_split.skill_level(episodes, sid, level, mode)
            if numbers is None or not any(g["calls"] for g in numbers["groups"]):
                continue
            name = sid.rsplit("@", 1)[0]
            mine = [e for e in here if sid in e["skills"].values()]
            row = {"level": level, "skill": sid, **numbers}
            parts = level_split.groups(mine, level, mode)
            row["per_10_actions"] = [round(sum(rate(e, name, level, e["actions"]) for e in g) / len(g), 2) if g else None
                                     for g in parts]
            if len(parts) == 2 and all(parts):
                a, b = numbers["groups"]
                row["p_called"] = round(fisher(a["called_in"], a["episodes"], b["called_in"], b["episodes"]), 4)
                row["p_rate"] = round(permutation(*[[rate(e, name, level, e["actions"]) for e in g] for g in parts]), 4)
            out["rows"].append(row)
    out["how_far"] = level_split.how_far(episodes)
    return out


def _cell(group: dict[str, Any], per_10: float | None) -> str:
    if not group["episodes"]:
        return "0 episodes"
    text = f"{group['called_in']}/{group['episodes']}"
    if group["called_in"]:
        text += f"; {group['calls_per_episode']:g}; {per_10:g}; {group['first_call_action_median']:g}"
    return text


def markdown(data: dict[str, Any]) -> str:
    lines = []
    for game, sets in data.items():
        for which, block in sets.items():
            lines.append(f"\n### {game}, {which} ({block['episodes']} episodes)\n")
            for level, info in block["reached"].items():
                rows = sorted((r for r in block["rows"] if r["level"] == level),
                              key=lambda r: (-r["episodes"], r["skill"]))
                split = info["split"] != "none"
                lines.append(f"Level {level}: reached by {info['reached']}, cleared by {info['cleared']}"
                             + ("" if split else " (no clear, so no split)") + ".\n")
                if not rows:
                    continue
                a, b = level_split.GROUP_NAMES.get(info["split"], ("all", ""))
                lines += ([f"| skill | {a} | {b} | in the clearing cell | p called | p rate |", "|---|---|---|---|---|---|"]
                          if split else ["| skill | episodes |", "|---|---|"])
                for r in rows:
                    cells = [_cell(g, p) for g, p in zip(r["groups"], r["per_10_actions"])]
                    if split:
                        cells += [""] * (2 - len(cells))
                        clearing = f"{r['called_in_clearing_cell']}/{r['clearing_cells']}" if "clearing_cells" in r else "–"
                        lines.append(f"| `{r['skill']}` | {cells[0]} | {cells[1]} | {clearing} | {r.get('p_called', '–')} | "
                                     f"{r.get('p_rate', '–')} |")
                    else:
                        lines.append(f"| `{r['skill']}` | {cells[0]} |")
                lines.append("")
    return "\n".join(lines).strip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--runs", default="runs")
    parser.add_argument("--out", default="results/issue25/f3_issue23")
    args = parser.parse_args(argv)
    data: dict[str, Any] = {}
    for game in GAMES:
        with open(os.path.join(args.runs, f"{game}-v8", "archive.json"), encoding="utf-8") as handle:
            versions = json.load(handle)["versions"]
        load_harness(versions[-1]["version"], os.path.join(args.runs, f"{game}-v8", "harnesses"))  # the data is there
        extra = final_check_versions(args.runs, game, {v["version"]: v for v in versions})
        data[game] = {"evolution": rows_of(versions)} | ({"all": rows_of(versions + extra)} if extra else {})
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out + ".json", "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)
        handle.write("\n")
    with open(args.out + ".md", "w", encoding="utf-8", newline="\n") as handle:
        handle.write("Cells: episodes that called it / that had it; calls per episode; calls per 10 actions on the level; "
                     "median action of the first call.\n\n" + markdown(data))
    for game, sets in data.items():
        for which, block in sets.items():
            tested = [r for r in block["rows"] if "p_called" in r]
            low = [(r["level"], r["skill"], r["p_called"], r["p_rate"]) for r in tested
                   if min(r["p_called"], r["p_rate"]) < 0.05]
            print(f"{game} {which}: {block['episodes']} episodes, {block['reached']}; {len(tested)} skill-levels tested; "
                  f"p < 0.05: {low or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
