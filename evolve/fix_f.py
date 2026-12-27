"""Fix F (issue #25): let the Meta LLM build new skills out of earlier ones.

Three parts, each switched on by the config's `fix_f`:

- F1 `skill_archive`: every skill of every played version, kept in
  `<run dir>/skill_archive.jsonl`, up to 8 of them shown to the Meta LLM; an
  add edit with `from_archive` restores one (evolve/skill_archive.py).
- F2 `compose`: an edit that builds one skill out of two or more existing or
  restored ones, with its own Validate check (evolve/compose.py).
- F3 `level_split`: which skills were called in the episodes that cleared a
  level and in those that did not (evolve/level_split.py). F1 ranks its
  entries with the same numbers.

This module joins them to the loop: the switches, the texts of the Meta
prompt, the two sections and the measures. Nothing here tells the Meta LLM
which skills to combine. Without `fix_f` in the config everything is as in #23.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from evolve import level_split, skill_archive
from evolve.edits import COMPOSE
from evolve.harness import Harness, load_harness

FORMAT_ARCHIVE = """\
 {"op":"add","target":"skill","from_archive":ID,"rationale":R}   (restores that skill of the SKILL ARCHIVE)
"""
FORMAT_COMPOSE = """\
 {"op":"compose","target":"skill","name":N,"parts":[A,B],"content":SOURCE,"test":CODE,"rationale":R}
"""
GUIDANCE_COMPOSE = """\
- A compose edit builds one skill from two or more existing or archived skills, and must call them.
"""


def flags(cfg: dict[str, Any]) -> dict[str, bool]:
    settings = cfg.get("fix_f") or {}
    return {key: bool(settings.get(key)) for key in ("skill_archive", "compose", "level_split")}


def meta_texts(cfg: dict[str, Any]) -> dict[str, str]:
    """What META_SYSTEM gets: the edit format's lines and the guidance line."""
    on = flags(cfg)
    return {"fix_f_format": (FORMAT_ARCHIVE if on["skill_archive"] else "") + (FORMAT_COMPOSE if on["compose"] else ""),
            "fix_f_guidance": GUIDANCE_COMPOSE if on["compose"] else ""}


# ---------------------------------------------------------------------------
# The archive file and the two sections
# ---------------------------------------------------------------------------


def _loader(harness_root: str) -> Any:
    return lambda version: load_harness(version, harness_root)


def refresh_archive(root: str, versions: list[dict[str, Any]], harness_root: str) -> list[dict[str, Any]]:
    return skill_archive.refresh(root, versions, _loader(harness_root))


def archive_entries(root: str, cfg: dict[str, Any]) -> dict[str, dict[str, Any]] | None:
    """id -> entry for Validate; None = the config has no archive."""
    return {e["id"]: e for e in skill_archive.load(root)} if flags(cfg)["skill_archive"] else None


def sections_from(versions: list[dict[str, Any]], entries: list[dict[str, Any]], parent: Harness,
                  cfg: dict[str, Any]) -> dict[str, Any]:
    """The sections from archive entries already built (the offline replay
    calls this for a past round of another run)."""
    settings, on = cfg.get("fix_f") or {}, flags(cfg)
    out: dict[str, Any] = {}
    if on["level_split"]:
        out["level_split"] = level_split.section(level_split.episodes_of(versions), parent,
                                                 int(settings.get("level_split_max_chars", level_split.MAX_CHARS)))
    if on["skill_archive"]:
        out["skill_archive"] = skill_archive.section(entries, parent,
                                                     int(settings.get("archive_max_skills", skill_archive.MAX_SKILLS)),
                                                     int(settings.get("archive_max_chars", skill_archive.MAX_CHARS)))
    return out


def sections(root: str, versions: list[dict[str, Any]], harness_root: str, parent: Harness,
             cfg: dict[str, Any]) -> dict[str, Any]:
    """The round's sections, from the versions evaluated so far."""
    entries = refresh_archive(root, versions, harness_root) if flags(cfg)["skill_archive"] else []
    return sections_from(versions, entries, parent, cfg)


def section_texts(report: dict[str, Any]) -> list[str]:
    made = report.get("fix_f") or {}
    return [made[key]["text"] for key in ("level_split", "skill_archive") if key in made]


# ---------------------------------------------------------------------------
# Measures
# ---------------------------------------------------------------------------


def edit_kind(edit: Any) -> str:
    if not isinstance(edit, dict):
        return "malformed"
    if edit.get("from_archive"):
        return "archive import"
    if edit.get("op") == COMPOSE:
        return "compose"
    return f"{edit.get('op')} {edit.get('target')}"


def round_measures(attempts: list[dict[str, Any]], analysis: dict[str, Any]) -> dict[str, Any]:
    """Edits by type over the round's attempts (`passed`: the final one's),
    the compose check's results, and the sections' sizes in characters."""
    proposed: Counter = Counter()
    dropped: Counter = Counter()
    for attempt in attempts:
        meta = attempt.get("meta") or {}
        proposed.update(edit_kind(e) for e in (attempt.get("rules") or []) + (meta.get("edits") or [])
                        + (meta.get("over_cap") or []))
        dropped.update(edit_kind(d.get("edit")) for d in attempt.get("dropped") or [])
    passed = Counter(edit_kind(p["edit"]) for p in (attempts[-1].get("passed") if attempts else None) or [])
    checks = [(a.get("info") or {}).get("compose") or {} for a in attempts]
    made = analysis.get("fix_f") or {}
    return {
        "edits_proposed_by_type": dict(proposed), "edits_dropped_by_type": dict(dropped),
        "edits_passed_by_type": dict(passed),
        "compose_check": {k: sum(int(c.get(k) or 0) for c in checks)
                          for k in ("checked", "passed", "dropped", "unverifiable")},
        "compose_flags": dict(Counter(f for c in checks for r in c.get("results") or [] for f in r.get("flags") or [])),
        "section_chars": {k: len(v["text"]) for k, v in made.items()},
    }


def composed_skills(root: str, archive: dict[str, Any]) -> dict[str, list[str]]:
    """id -> parts of every skill a passed compose edit of the run made."""
    import os

    from evolve.analyze import source_hash
    from evolve.checkpoint import read_json

    out = {}
    for row in archive["rounds"]:
        path = os.path.join(root, "reports", f"round_{row['round']}", "validation.json")
        attempts = (read_json(path) or {}).get("attempts") or []
        for item in (attempts[-1].get("passed") if attempts else None) or []:
            if item["edit"].get("op") == COMPOSE:
                sid = level_split.skill_id(item["edit"]["name"], source_hash(item["edit"]["content"]))
                out[sid] = list(item["edit"]["parts"])
    return out


def record_measures(archive: dict[str, Any], root: str) -> None:
    """`composed` on every version whose harness holds a composed skill: per
    level, the player's own calls to it, and the calls to each of its parts:
    direct (from the player's cell) and nested (from inside any skill)."""
    made = composed_skills(root, archive)
    for entry in archive["versions"]:
        ids = {name: level_split.skill_id(name, usage["source_hash"])
               for name, usage in (entry.get("skill_usage") or {}).items()}
        mine = {name: made[sid] for name, sid in ids.items() if sid in made}
        if not mine:
            continue
        episodes = level_split.episodes_of([entry])
        out = {}
        for name, parts in mine.items():
            levels: dict[str, Any] = {}
            for cell in (c for e in episodes for c in e["cells"]):
                row = levels.setdefault(str(cell["level"]), {"composed_calls": 0, "parts_direct": dict.fromkeys(parts, 0),
                                                             "parts_nested": dict.fromkeys(parts, 0)})
                nested = cell["nested"]
                row["composed_calls"] += cell["calls"].get(name, 0) - nested.get(name, 0)
                for part in parts:
                    row["parts_direct"][part] += cell["calls"].get(part, 0) - nested.get(part, 0)
                    row["parts_nested"][part] += nested.get(part, 0)
            out[name] = {"id": ids[name], "parts": parts, "levels": dict(sorted(levels.items(), key=lambda kv: int(kv[0])))}
        entry["composed"] = out
