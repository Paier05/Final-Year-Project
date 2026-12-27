"""The skill archive (issue #25, Fix F, part F1).

The Meta LLM only saw the current parent's skills: a skill of a rejected
version was gone, even when that version cleared levels. The archive keeps
every distinct skill (name + source) that was in a *played* version, accepted
or rejected, in `<run dir>/skill_archive.jsonl`, one entry per line. An edit
dropped at Validate is not in it: it was never played, so it has no evidence.

- `build` makes every entry from the run's own files (archive.json, the saved
  harnesses, the trajectories), so writing the file again gives the same file;
  the loop does it before every Meta input and after every gate.
- `section` is what the Meta LLM reads: at most 8 skills the current parent
  does not have, ranked by the levels cleared in the episodes that called the
  skill divided by the episodes that had it (ties: lifetime calls), each with
  its signature, docstring line, one evidence line and its source, in at most
  6,000 characters; the lowest-ranked entries lose their source first.
- `resolve` turns `{"op": "add", "target": "skill", "from_archive": ID}` into
  an add of that exact source under its own name. The test is the edit's own,
  or the one the skill passed Validate with when it was first added.

Deterministic, no model.
"""

from __future__ import annotations

import json
import os
from typing import Any, Callable

from evolve import level_split
from evolve.checkpoint import read_json
from evolve.edits import EditError
from evolve.harness import Harness, skill_signature

FILE = "skill_archive.jsonl"
MAX_SKILLS = 8
MAX_CHARS = 6000


def _tests(root: str, versions: list[dict[str, Any]]) -> dict[str, str]:
    """id -> the test snippet the skill passed Validate with (the first one)."""
    from evolve.analyze import source_hash

    out: dict[str, str] = {}
    for entry in versions:
        path = os.path.join(root, "reports", f"round_{entry['round']}", "validation.json")
        attempts = (read_json(path) or {}).get("attempts") or []
        for item in (attempts[-1].get("passed") if attempts else None) or []:
            edit = item["edit"]
            if edit.get("target") == "skill" and edit.get("content") and str(edit.get("test") or "").strip():
                sid = level_split.skill_id(str(edit.get("name")), source_hash(edit["content"]))
                out.setdefault(sid, str(edit["test"]))
    return out


def build(versions: list[dict[str, Any]], load: Callable[[str], Harness],
          episodes: list[dict[str, Any]] | None = None, tests: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """One entry per distinct skill of the played `versions` (archive entries),
    in the order they first appeared."""
    from evolve.analyze import source_hash

    episodes = level_split.episodes_of(versions) if episodes is None else episodes
    entries: dict[str, dict[str, Any]] = {}
    for version in versions:
        harness = load(version["version"])
        for name, source in sorted(harness.skills.items()):
            digest = source_hash(source)
            sid = level_split.skill_id(name, digest)
            if sid not in entries:
                signature, doc = skill_signature(source)
                first_line = next((line.strip() for line in doc.splitlines() if line.strip()), "")
                entries[sid] = {"id": sid, "name": name, "source_hash": digest, "signature": signature,
                                "doc": first_line, "source": source.rstrip() + "\n", "versions": [],
                                "test": (tests or {}).get(sid)}
            gate = version.get("gate") or {}
            entries[sid]["versions"].append({
                "version": version["version"], "round": version["round"], "gate": gate.get("decision", "baseline"),
                "score_mean": version.get("score_mean"), "gate_mean": version.get("gate_mean")})
    for sid, entry in entries.items():
        name = entry["name"]
        mine = [e for e in episodes if sid in e["skills"].values()]
        calls: dict[str, int] = {}
        called = clears = 0
        for episode in mine:
            used = [c for c in episode["cells"] if c["calls"].get(name)]
            for cell in used:
                calls[str(cell["level"])] = calls.get(str(cell["level"]), 0) + cell["calls"][name]
            if used:
                called += 1
                clears += episode["cleared"]
        entry |= {
            "episodes": len(mine), "episodes_called": called, "calls": sum(calls.values()),
            "calls_per_level": dict(sorted(calls.items(), key=lambda kv: int(kv[0]))),
            "level_clears_when_called": clears, "rank_score": round(clears / len(mine), 4) if mine else 0.0,
            "levels": level_split.skill_split(episodes, sid)}
    return list(entries.values())


def write(root: str, entries: list[dict[str, Any]]) -> str:
    path = os.path.join(root, FILE)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        for entry in entries:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    return path


def load(root: str) -> list[dict[str, Any]]:
    path = os.path.join(root, FILE)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def refresh(root: str, versions: list[dict[str, Any]], load_version: Callable[[str], Harness]) -> list[dict[str, Any]]:
    entries = build(versions, load_version, tests=_tests(root, versions))
    write(root, entries)
    return entries


# ---------------------------------------------------------------------------
# The section the Meta LLM reads
# ---------------------------------------------------------------------------


def ranked(entries: list[dict[str, Any]], parent: Harness) -> list[dict[str, Any]]:
    """The entries the current parent does not have, best first."""
    own = level_split.parent_ids(parent)
    return sorted((e for e in entries if e["id"] not in own), key=lambda e: (-e["rank_score"], -e["calls"], e["id"]))


def evidence_line(entry: dict[str, Any]) -> str:
    shown = ", ".join(f"{v['version']} ({v['gate']})" for v in entry["versions"][:6])
    if len(entry["versions"]) > 6:
        shown += f" and {len(entry['versions']) - 6} more"
    per_level = ", ".join(f"Level {k}: {n}" for k, n in entry["calls_per_level"].items())
    text = (f"in {shown}; {entry['episodes']} episodes had it, {entry['episodes_called']} called it, {entry['calls']} "
            f"calls" + (f" ({per_level})" if per_level else "")
            + f"; levels cleared in the episodes that called it: {entry['level_clears_when_called']}")
    return text


def render(entries: list[dict[str, Any]], parent: Harness, max_chars: int = MAX_CHARS) -> tuple[str, list[str]]:
    """(text, ids shown with their source). `entries` are already ranked."""
    head = ("SKILL ARCHIVE: skills of versions already played in this run, accepted or rejected, that the current "
            "harness does not have. Ranked by the levels cleared in the episodes that called the skill, per episode "
            "that had it. An add edit with \"from_archive\" and the id restores that exact code under its name.")
    if not entries:
        return head + "\nNone yet.", []

    def item(index: int, entry: dict[str, Any], source: bool) -> str:
        lines = [f"{index}. {entry['id']}: {entry['signature']} - {entry['doc'][:200]}", f"   {evidence_line(entry)}"]
        if entry["name"] in parent.skills:
            lines.append("   the current harness has a different skill with this name")
        lines += ["   | " + line for line in entry["source"].rstrip().splitlines()] if source \
            else ["   (code left out: section too long)"]
        return "\n".join(lines)

    with_source = len(entries)
    shown = list(entries)
    while True:
        text = "\n".join([head] + [item(i, e, i <= with_source) for i, e in enumerate(shown, start=1)])
        if len(text) <= max_chars:
            return text, [e["id"] for e in shown[:with_source]]
        if with_source:  # the lowest-ranked entry that still has its source
            with_source -= 1
        elif len(shown) > 1:  # not one source fits: fewer entries
            shown.pop()
        else:
            return text[:max_chars], []


def section(entries: list[dict[str, Any]], parent: Harness, max_skills: int = MAX_SKILLS,
            max_chars: int = MAX_CHARS) -> dict[str, Any]:
    best = ranked(entries, parent)[:max_skills]
    text, sources = render(best, parent, max_chars)
    return {"data": {"entries": len(entries), "not_in_parent": len(ranked(entries, parent)),
                     "shown": [e["id"] for e in best], "with_source": sources}, "text": text}


# ---------------------------------------------------------------------------
# The edit
# ---------------------------------------------------------------------------


def resolve(edit: dict[str, Any], entries: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The add edit with the archived skill's name, source and test filled in.
    Raises EditError for an id the archive does not have."""
    wanted = str(edit["from_archive"]).strip()
    entry = entries.get(wanted)
    if entry is None:
        raise EditError(f"the skill archive has no entry {wanted!r}")
    out = dict(edit, from_archive=wanted, name=entry["name"], content=entry["source"])
    if not str(out.get("test") or "").strip():
        out.pop("test", None)
        if entry.get("test"):
            out["test"] = entry["test"]
    return out
