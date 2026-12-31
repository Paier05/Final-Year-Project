"""Fix G (issue #27): keep the text that cleared a level, show the player rare
changes, and make skills work beyond Level 1.

Three parts, each switched on by the config's `fix_g`:

- G1 `protect_text`: prompt lines of a version that cleared a level stay for
  its descendants; the append edit (evolve/protected.py).
- G2 `key_changes`: the KEY CHANGES block in the player's turn message and one
  neutral line after the turn procedure (evolve/key_changes.py).
- G3 `general_skills`: skills with fixed positions that fail on a later level
  are named to the Meta LLM; the Level-1 check of their edits
  (evolve/general_skills.py).

This module joins them to the loop: the switches, the texts of the Meta prompt,
the sections and the measures. Without `fix_g` in the config everything is as
in #25.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Callable

from evolve import general_skills, key_changes, protected
from evolve.harness import Harness

KEYS = ("protect_text", "key_changes", "general_skills")


def flags(cfg: dict[str, Any]) -> dict[str, bool]:
    settings = cfg.get("fix_g") or {}
    return {key: bool(settings.get(key)) for key in KEYS}


def meta_texts(cfg: dict[str, Any]) -> dict[str, str]:
    """What META_SYSTEM gets besides `check_texts` and `player_text`."""
    return {"fix_g_format": protected.FORMAT_APPEND if flags(cfg)["protect_text"] else ""}


def check_texts(cfg: dict[str, Any]) -> str:
    on, settings = flags(cfg), cfg.get("fix_g") or {}
    text = ""
    if on["protect_text"]:
        text += protected.VALIDATE_TEXT.format(min_clears=int(settings.get("protect_min_clears", protected.MIN_CLEARS)))
    if on["general_skills"]:
        text += general_skills.VALIDATE_TEXT
    return text


def player_text(cfg: dict[str, Any]) -> str:
    return key_changes.player_text(cfg)


def step_line(cfg: dict[str, Any]) -> str | None:
    """The line rendered after the turn procedure; not part of the harness."""
    return key_changes.STEP_LINE if flags(cfg)["key_changes"] else None


# ---------------------------------------------------------------------------
# The round's sections
# ---------------------------------------------------------------------------


def _slim_survey(made: dict[str, Any]) -> dict[str, Any]:
    keep = ("seed", "turn", "call", "result", "why", "actions", "changed", "returned")
    return {"levels": made["levels"], "skills": {
        name: {**skill, "fails_on": general_skills.fails_on(skill), "levels": {
            level: {**row, "calls": [{k: c.get(k) for k in keep} for c in row.get("calls") or []]}
            for level, row in skill["levels"].items()}}
        for name, skill in made["skills"].items()}}


def sections(versions: list[dict[str, Any]], load: Callable[[str], Harness], parent: Harness,
             cfg: dict[str, Any]) -> dict[str, Any]:
    """`versions`: the archive's entries evaluated so far. #27's sections of
    the Meta input, as data and text."""
    from evolve.analyze import load_episodes
    from evolve.state_change import every_step_regions

    on = flags(cfg)
    out: dict[str, Any] = {}
    if on["protect_text"]:
        out["protected"] = protected.section(protected.protected_lines(versions, parent.version, load, cfg), cfg)
    if on["general_skills"]:
        entry = next(v for v in versions if v["version"] == parent.version)
        episodes = load_episodes(entry)
        others = [e for v in reversed(versions) if v["version"] != parent.version
                  and any(int(x.get("highest_level") or 1) > 1 for x in v["episodes"]) for e in load_episodes(v)]
        made = general_skills.survey(parent, episodes, cfg, every_step_regions(episodes), others)
        out["general"] = general_skills.section(made) | {"data": _slim_survey(made)}
    return out


def section_texts(report: dict[str, Any]) -> list[str]:
    made = report.get("fix_g") or {}
    return [made[key]["text"] for key in ("general", "protected") if (made.get(key) or {}).get("text")]


def protected_of(report: dict[str, Any]) -> list[dict[str, Any]]:
    """The protected lines of a stored report, ready for the check."""
    data = ((report.get("fix_g") or {}).get("protected") or {}).get("data") or []
    return [dict(item, key=protected.key(item["line"])) for item in data]


def named_of(report: dict[str, Any]) -> list[str]:
    return list(((report.get("fix_g") or {}).get("general") or {}).get("names") or [])


# ---------------------------------------------------------------------------
# Measures
# ---------------------------------------------------------------------------


def round_measures(attempts: list[dict[str, Any]], analysis: dict[str, Any]) -> dict[str, Any]:
    made = analysis.get("fix_g") or {}
    metas = [e for a in attempts for e in ((a.get("meta") or {}).get("edits") or []) + ((a.get("meta") or {}).get("over_cap") or [])
             if isinstance(e, dict)]
    dropped = [d for a in attempts for d in a.get("dropped") or []]
    passed = (attempts[-1].get("passed") if attempts else None) or []
    named = named_of(analysis)
    checks = [r for a in attempts for r in ((a.get("info") or {}).get("level1") or {}).get("results") or []]
    skills = ((made.get("general") or {}).get("data") or {}).get("skills") or {}
    return {
        "protected_lines": len(((made.get("protected") or {}).get("data")) or []),
        "append_proposed": sum(1 for e in metas if e.get("op") == "append"),
        "append_passed": sum(1 for p in passed if p["edit"].get("op") == "append"),
        "dropped_protected_text": sum(1 for d in dropped if d.get("stage") == protected.STAGE),
        "skills_named": named,
        "skills_fixed": sorted(n for n, s in skills.items() if s["fixed"]),
        "other_level": {n: {level: row["results"] for level, row in s["levels"].items()} for n, s in skills.items()},
        "edits_of_named": sum(1 for e in metas if e.get("target") == "skill" and e.get("name") in named),
        "level1_checked": len(checks), "dropped_level1_broken": sum(1 for r in checks if r["verdict"] == "broken"),
        "general_passed": sum(1 for r in checks if r["verdict"] == "same" and any(x["works"] for x in r["later"].values())),
        "section_chars": {k: len(v.get("text") or "") for k, v in made.items()},
    }


def notes_use(notes: str, listed: dict[str, Any]) -> bool:
    """Do the notes name something the turn's block listed: the block itself,
    a listed region's rows or columns, or the cell its changes followed? A
    text match, so a measure of mention, not of understanding."""
    text = notes.lower()
    if "key change" in text:
        return True
    for r0, c0, r1, c1 in listed.get("regions") or []:
        for lo, hi in ((r0, r1), (c0, c1)):
            if lo != hi and re.search(rf"\b{lo}\s*(?:-|–|to|:)\s*{hi}\b", text):
                return True
    return any(re.search(rf"\(\s*{a}\s*,\s*{b}\s*\)", text) for a, b in listed.get("cells") or [])


def player_measures(records: list[dict[str, Any]]) -> dict[str, Any]:
    """One episode's use of the block, from its trajectory."""
    turns = [r for r in records if r.get("type") == "tool_call" and r.get("key_changes") is not None]
    listed = [r for r in turns if r["key_changes"]["regions"]]
    return {"turns": len(turns), "turns_listed": len(listed),
            "chars_mean": round(sum(r["key_changes"]["chars"] for r in turns) / len(turns), 1) if turns else None,
            "chars_max": max((r["key_changes"]["chars"] for r in turns), default=None),
            "turns_answered": sum(1 for r in turns if r["key_changes"].get("answered")),
            "turns_notes_use": sum(1 for r in listed if notes_use(str(r.get("notes") or ""), r["key_changes"])),
            "errors": sum(1 for r in turns if r["key_changes"].get("error"))}


def record_measures(archive: dict[str, Any], load: Callable[[str], Harness], cfg: dict[str, Any]) -> None:
    """`fix_g` on every version: its protected lines, its skills with fixed
    positions, and how the player used the block."""
    from evolve.action_loop import read_records

    on = flags(cfg)
    for entry in archive["versions"]:
        harness = load(entry["version"])
        row: dict[str, Any] = {}
        if on["protect_text"]:
            lines = protected.protected_lines(archive["versions"], entry["version"], load, cfg)
            row["protected_lines"] = len(lines)
            row["written_lines"] = len(protected.written_lines(harness, protected.base_lines(cfg)))
        if on["general_skills"]:
            row["skills_fixed"] = [n for n in sorted(harness.skills) if general_skills.fixed_positions(n, harness.skills)]
        if on["key_changes"]:
            per = {str(e["seed"]): player_measures(read_records(e["trajectory"])) for e in entry["episodes"]}
            total = Counter()
            for made in per.values():
                total.update({k: made[k] for k in ("turns", "turns_listed", "turns_answered", "turns_notes_use", "errors")})
            row["key_changes"] = {**total, "by_seed": per}
        entry["fix_g"] = row
