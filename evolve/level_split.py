"""Skills in cleared vs failed levels (issue #25, Fix F, part F3).

Analyze counted each skill's calls but never split them by whether the level
was cleared. This module does, per level, over every episode of the run so far
(all evaluated versions, accepted or rejected):

- an episode *reached* level k if it completed k - 1 levels, and *cleared* it
  if it completed k. A level's numbers count only the calls made while the
  player was on that level. A level change ends its cell, so every cell is on
  one level: the levels completed after the cell before it, plus one.
- a skill's episodes are those whose harness held it with the same source (its
  id, `<name>@<first 8 hex digits of its source hash>`).
- per skill and level, in each group: episodes, how many of them called it,
  calls per episode, and the median action (counted on this level) at which the
  cell of its first call started; and in how many of the clearing cells it was
  called.
- a level no episode of the run has cleared yet: Level 1 is split by the
  Level-1 score ("higher-scoring" / "lower-scoring", cut between two different
  scores as near to half as possible; no split if all scores are equal); a
  later level is not split.
- per pair of skills: the cells in which both were called.
- how far: the episodes grouped by the highest level reached, and the skills
  each group called.

`section` renders it for the Meta LLM as counts only. The gate does not use
it. Deterministic, no model, no game knowledge.
"""

from __future__ import annotations

import itertools
import os
import statistics
from collections import Counter
from typing import Any

from evolve.action_loop import read_records
from evolve.harness import Harness
from evolve.replay import tool_calls

MAX_CHARS = 3000
GROUP_NAMES = {"clear": ("cleared", "not cleared"), "score": ("higher-scoring", "lower-scoring")}

_CELLS: dict[tuple[str, float, int], list[dict[str, Any]]] = {}


def skill_id(name: str, source_hash: str) -> str:
    return f"{name}@{source_hash[:8]}"


# ---------------------------------------------------------------------------
# Episodes as cells
# ---------------------------------------------------------------------------


def cells(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every cell of a trajectory: the level it ran on, the action of that
    level it started at (1 = the level's first), its skill calls (`nested`:
    those made from inside another skill) and the levels it cleared first."""
    done = best = 0
    taken: Counter = Counter()
    out = []
    for record in tool_calls(records):
        level = done + 1
        actions = record.get("actions") or []
        peak = max([int(a.get("levels_completed") or 0) for a in actions], default=done)
        out.append({"level": level, "at": taken[level] + 1, "calls": dict(record.get("skill_calls") or {}),
                    "nested": dict(record.get("skill_calls_nested") or {}),
                    "clears": list(range(best + 1, peak + 1))})
        best = max(best, peak)
        taken[level] += len(actions)
        done = int(record.get("levels_completed") or 0)
    return out


def _cells_of(path: str) -> list[dict[str, Any]]:
    info = os.stat(path)
    key = (os.path.abspath(path), info.st_mtime, info.st_size)
    if key not in _CELLS:
        _CELLS[key] = cells(read_records(path))
    return _CELLS[key]


def episodes_of(versions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every episode of the given archive entries, with the ids of the skills
    its harness held (from the entry's `skill_usage`)."""
    out = []
    for entry in versions:
        ids = {name: skill_id(name, usage["source_hash"]) for name, usage in (entry.get("skill_usage") or {}).items()}
        for episode in entry["episodes"]:
            mine = _cells_of(episode["trajectory"])
            cleared = max((k for c in mine for k in c["clears"]), default=0)
            top = int(episode.get("win_levels") or 0) or cleared + 1
            out.append({"version": entry["version"], "round": entry["round"], "seed": episode.get("seed"),
                        "skills": ids, "cells": mine, "cleared": cleared, "reached": min(cleared + 1, top),
                        "level1_score": episode.get("level1_score", episode.get("score"))})
    return out


# ---------------------------------------------------------------------------
# The numbers
# ---------------------------------------------------------------------------


def split_mode(episodes: list[dict[str, Any]], level: int) -> str:
    """"clear" once any episode of the run cleared the level; before that,
    "score" for Level 1 and "none" for a later level."""
    if any(e["cleared"] >= level for e in episodes):
        return "clear"
    return "score" if level == 1 else "none"


def groups(episodes: list[dict[str, Any]], level: int, mode: str) -> list[list[dict[str, Any]]]:
    """The episodes (all reached the level) in two groups, or in one when
    there is no split."""
    if mode == "clear":
        return [[e for e in episodes if e["cleared"] >= level], [e for e in episodes if e["cleared"] < level]]
    if mode == "score":
        scores = sorted((float(e["level1_score"] or 0.0) for e in episodes), reverse=True)
        cuts = [i for i in range(1, len(scores)) if scores[i] < scores[i - 1]]
        if cuts:
            cut = min(cuts, key=lambda i: (abs(i - len(scores) / 2), i))
            return [[e for e in episodes if float(e["level1_score"] or 0.0) >= scores[cut - 1]],
                    [e for e in episodes if float(e["level1_score"] or 0.0) < scores[cut - 1]]]
    return [episodes]


def _group_numbers(episodes: list[dict[str, Any]], sid: str, level: int) -> dict[str, Any]:
    name = sid.rsplit("@", 1)[0]
    first, calls, called = [], 0, 0
    for episode in episodes:
        mine = [c for c in episode["cells"] if c["level"] == level and c["calls"].get(name)]
        calls += sum(c["calls"][name] for c in mine)
        if mine:
            called += 1
            first.append(mine[0]["at"])
    n = len(episodes)
    return {"episodes": n, "called_in": called, "share": round(called / n, 4) if n else None, "calls": calls,
            "calls_per_episode": round(calls / n, 2) if n else None,
            "first_call_action_median": statistics.median(first) if first else None}


def skill_level(episodes: list[dict[str, Any]], sid: str, level: int, mode: str) -> dict[str, Any] | None:
    """One skill on one level; None if no episode that had it reached it."""
    mine = [e for e in episodes if sid in e["skills"].values() and e["reached"] >= level]
    if not mine:
        return None
    parts = groups(mine, level, mode)
    out: dict[str, Any] = {"episodes": len(mine), "split": mode if len(parts) == 2 else "none",
                           "groups": [_group_numbers(g, sid, level) for g in parts]}
    if mode == "clear":
        name = sid.rsplit("@", 1)[0]
        clearing = [c for e in mine for c in e["cells"] if level in c["clears"]]
        out["clearing_cells"] = len(clearing)
        out["called_in_clearing_cell"] = sum(1 for c in clearing if c["calls"].get(name))
    return out


def levels_of(episodes: list[dict[str, Any]]) -> list[int]:
    return list(range(1, max((e["reached"] for e in episodes), default=1) + 1))


def skill_split(episodes: list[dict[str, Any]], sid: str) -> dict[str, Any]:
    """One skill's numbers on every level its episodes reached."""
    out = {}
    for level in levels_of(episodes):
        numbers = skill_level(episodes, sid, level, split_mode(episodes, level))
        if numbers is not None:
            out[str(level)] = numbers
    return out


def pairs(episodes: list[dict[str, Any]], ids: list[str], level: int, mode: str) -> list[dict[str, Any]]:
    """Cells of this level in which two of the skills were both called, per
    group; only pairs that ever were."""
    out = []
    for a, b in itertools.combinations(sorted(ids), 2):
        mine = [e for e in episodes if {a, b} <= set(e["skills"].values()) and e["reached"] >= level]
        names = [i.rsplit("@", 1)[0] for i in (a, b)]
        parts = groups(mine, level, mode) if mine else []
        cells_per_group = [sum(1 for e in g for c in e["cells"]
                               if c["level"] == level and all(c["calls"].get(n) for n in names)) for g in parts]
        if sum(cells_per_group):
            out.append({"pair": [a, b], "split": mode if len(parts) == 2 else "none", "cells": cells_per_group,
                        "episodes": [len(g) for g in parts]})
    return sorted(out, key=lambda p: (-sum(p["cells"]), p["pair"]))


def how_far(episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The episodes by the highest level reached, highest first, with the
    skills each group called (any level): episodes that called it, episodes
    that had it."""
    out = []
    for level in sorted({e["reached"] for e in episodes}, reverse=True):
        mine = [e for e in episodes if e["reached"] == level]
        had: Counter = Counter(sid for e in mine for sid in e["skills"].values())
        called: Counter = Counter()
        for e in mine:
            used = {n for c in e["cells"] for n, k in c["calls"].items() if k}
            called.update(sid for name, sid in e["skills"].items() if name in used)
        out.append({"level": level, "episodes": len(mine),
                    "skills": [{"id": sid, "called_in": n, "had_it": had[sid]}
                               for sid, n in sorted(called.items(), key=lambda kv: (-kv[1] / had[kv[0]], -kv[1], kv[0]))]})
    return out


def build(episodes: list[dict[str, Any]], ids: list[str]) -> dict[str, Any]:
    """Everything F3 reports, for the skills `ids`."""
    out: dict[str, Any] = {"episodes": len(episodes), "versions": len({e["version"] for e in episodes}),
                           "skills": sorted(ids), "how_far": how_far(episodes), "levels": {}}
    for level in levels_of(episodes):
        mode = split_mode(episodes, level)
        mine = [e for e in episodes if e["reached"] >= level]
        rows = {sid: skill_level(episodes, sid, level, mode) for sid in sorted(ids)}
        out["levels"][str(level)] = {
            "reached": len(mine), "cleared": sum(1 for e in mine if e["cleared"] >= level), "split": mode,
            "skills": {sid: row for sid, row in rows.items() if row is not None},
            "pairs": pairs(episodes, list(ids), level, mode)}
    return out


# ---------------------------------------------------------------------------
# The section the Meta LLM reads
# ---------------------------------------------------------------------------


def _n(value: Any) -> str:
    return "-" if value is None else f"{value:g}"


def group_text(numbers: dict[str, Any]) -> str:
    if not numbers["episodes"]:
        return "0 episodes"
    text = f"{numbers['called_in']}/{numbers['episodes']} episodes"
    if numbers["called_in"]:
        text += (f", {_n(round(numbers['calls_per_episode'], 1))} calls each, first at action "
                 f"{_n(numbers['first_call_action_median'])}")
    return text


def level_text(row: dict[str, Any]) -> str:
    """One skill's numbers on one level, in one line."""
    if row["split"] == "none":
        return "; ".join(group_text(g) for g in row["groups"])
    text = "; ".join(f"{name} {group_text(g)}" for name, g in zip(GROUP_NAMES[row["split"]], row["groups"]))
    if row.get("clearing_cells"):
        text += f"; in {row['called_in_clearing_cell']}/{row['clearing_cells']} clearing cells"
    return text


def render(data: dict[str, Any], names: dict[str, str], max_chars: int = MAX_CHARS) -> str:
    """`names`: how each id is written (the current harness's skills by name,
    the others by id). Later levels come first, so a cut takes Level 1."""
    lines = [f"SKILLS IN CLEARED VS FAILED LEVELS: counts from every episode of this run so far ({data['episodes']} "
             f"episodes, {data['versions']} versions) whose harness had the skill with the same code. \"x/y episodes\": "
             "x of the y episodes that had it called it on that level; \"calls each\": calls on that level per "
             "episode that had it; \"first at action\": the median action, counted on that level, at which the cell "
             "that first called it started.",
             "HOW FAR, by the highest level reached (episodes that called the skill / episodes that had it):"]
    for row in data["how_far"]:
        called = ", ".join(f"{names.get(s['id'], s['id'])} {s['called_in']}/{s['had_it']}" for s in row["skills"])
        lines.append(f"- Level {row['level']}, {row['episodes']} episode(s): {called or 'no skill called'}")
    for level in sorted(data["levels"], key=int, reverse=True):
        block = data["levels"][level]
        note = {"clear": "", "score": "; no clear yet, so split by Level-1 score", "none": "; no clear yet"}
        lines.append(f"LEVEL {level}: reached by {block['reached']} episodes, cleared by {block['cleared']}"
                     f"{note[block['split']]}. The current harness's skills:")
        used = {sid: sum(g["calls"] for g in row["groups"]) for sid, row in block["skills"].items()}
        for sid in sorted((s for s, n in used.items() if n), key=lambda s: (-used[s], s)):
            lines.append(f"- {names.get(sid, sid)}: {level_text(block['skills'][sid])}")
        never = [f"{names.get(sid, sid)} (had by {block['skills'][sid]['episodes']} episodes)"
                 for sid, n in sorted(used.items()) if not n]
        if never:
            lines.append(f"- never called on this level: {', '.join(never)}")
        if not used:
            lines.append("- none of them was in a harness that reached it")
        if block["pairs"]:
            shown = [f"{' + '.join(names.get(i, i) for i in p['pair'])} " + "|".join(str(n) for n in p["cells"])
                     for p in block["pairs"]]
            what = f" ({'|'.join(GROUP_NAMES[block['split']])})" if block["split"] != "none" else ""
            lines.append(f"- cells that called both{what}: " + ", ".join(shown))
    return cut(lines, max_chars)


def cut(lines: list[str], max_chars: int) -> str:
    """The lines that fit, with a note on how many were left out."""
    text = "\n".join(lines)
    kept = list(lines)
    while len(text) > max_chars and len(kept) > 1:
        kept.pop()
        text = "\n".join(kept) + f"\n({len(lines) - len(kept)} more lines left out: section too long)"
    return text if len(text) <= max_chars else text[:max_chars]


def parent_ids(parent: Harness) -> dict[str, str]:
    """id -> name of the current harness's skills."""
    from evolve.analyze import source_hash

    return {skill_id(name, source_hash(source)): name for name, source in parent.skills.items()}


def section(episodes: list[dict[str, Any]], parent: Harness, max_chars: int = MAX_CHARS) -> dict[str, Any]:
    names = parent_ids(parent)
    data = build(episodes, list(names))
    return {"data": data, "text": render(data, names, max_chars)}
