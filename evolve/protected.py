"""Fix G, G1 (issue #27): keep the prompt text that cleared a level.

In #25 every later vc33 version replaced the strategy text of v5, the first
version to clear Level 2, and all of them scored lower. With G1 such text can
be added to but not thrown away.

- What: the prompt lines earlier Meta edits wrote, i.e. every line of the
  version's prompts that is not a line of the seed harness (evolve/seed_v0.py
  as the config builds it). So the base system and format prompts are not
  protected; a line a Meta edit put into one of them is. Skills and steps are
  not covered.
- When: the start version or an accepted version cleared a level in at least
  `protect_min_clears` (3) of its episodes. From then on its lines are
  protected for all its descendants. Read from archive.json along the current
  parent's line of ancestors, so nothing new is stored and a resume finds the
  same lines.
- What an edit may do: add lines, or put "On Level N:" in front of a protected
  line. Validate drops an edit that removes or rewords one (stage
  `protected_text`), and the Meta LLM reads that in the next round like every
  other drop.
- Two lines are the same line if they differ only in spacing or in the list
  marker ("-", "3."): adding a point to a numbered list renumbers the rest. A
  line may move to another prompt: the player still reads it.

What an edit must keep cannot also count against it. So for a prompt edit the
protected lines are left out of the text the repeat check compares (two edits
that both resend 900 protected characters and add one different line each
would be 90% "the same") and out of the text the fact-check reads (it was
checked when it was written).

Deterministic, no model. A new line can still contradict a protected one; no
check here sees that.
"""

from __future__ import annotations

import re
from typing import Any, Callable

from evolve.harness import Harness
from evolve.seed_v0 import build_v0

STAGE = "protected_text"
MIN_CLEARS = 3
MARKER = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
ON_LEVEL = re.compile(r"^\s*On Level (\d+)\s*:\s*", re.IGNORECASE)

FORMAT_APPEND = """\
 {"op":"append","target":"prompt","name":KEY,"content":LINES,"rationale":R}   (adds LINES at the end of that prompt; what is there stays)
"""
VALIDATE_TEXT = """\
- PROTECTED TEXT: once a version has cleared a level in at least {min_clears} of its
  episodes, the prompt lines that earlier edits had written are protected. The
  PROTECTED TEXT section lists them. You may add lines (the append edit adds
  them without resending the prompt) and you may put "On Level N:" in front of
  a protected line. An edit that removes or rewords one is dropped.
"""


def key(line: str) -> tuple[int | None, str]:
    """(the N of a leading "On Level N:", the line without it): what makes two
    lines the same. ("", spacing and list markers ignored.)"""
    text = MARKER.sub("", line)
    level = None
    found = ON_LEVEL.match(text)
    if found:
        level, text = int(found.group(1)), MARKER.sub("", text[found.end():])
    return level, re.sub(r"\s+", " ", text).strip()


def base_lines(cfg: dict[str, Any]) -> set[str]:
    seed = build_v0(cfg.get("v0_drop_prompts") or (), cfg.get("v0_task"))
    return {key(line)[1] for text in seed.prompts.values() for line in text.splitlines()}


def written_lines(harness: Harness, base: set[str]) -> list[dict[str, Any]]:
    """The harness's prompt lines that are not the seed harness's, once each."""
    out, seen = [], set()
    for name, text in harness.prompts.items():
        for line in text.splitlines():
            k = key(line)
            if not k[1] or k[1] in base or k in seen:
                continue
            seen.add(k)
            out.append({"prompt": name, "line": line.strip(), "key": k})
    return out


def clears_of(entry: dict[str, Any]) -> dict[int, int]:
    """level -> the number of the version's episodes that cleared it."""
    counts: dict[int, int] = {}
    for episode in entry.get("episodes") or []:
        levels = {int(c["level"]) for c in episode.get("level_clears") or []}
        if not levels and episode.get("solved"):
            levels = {1}
        for level in levels:
            counts[level] = counts.get(level, 0) + 1
    return counts


def protected_lines(versions: list[dict[str, Any]], parent: str, load: Callable[[str], Harness],
                    cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """The lines protected for the children of `parent`: from every version of
    its line (itself included) that cleared a level often enough. Each has the
    first such version (`by`) and that version's clears."""
    need = int((cfg.get("fix_g") or {}).get("protect_min_clears", MIN_CLEARS))
    by_name = {v["version"]: v for v in versions}
    line, name = [], parent
    while name in by_name:
        line.append(by_name[name])
        name = by_name[name].get("parent")
    base = base_lines(cfg)
    out: dict[tuple[int | None, str], dict[str, Any]] = {}
    for entry in reversed(line):
        clears = {level: n for level, n in clears_of(entry).items() if n >= need}
        if not clears:
            continue
        for item in written_lines(load(entry["version"]), base):
            out.setdefault(item["key"], item | {"by": entry["version"], "clears": dict(sorted(clears.items())),
                                                "episodes": len(entry["episodes"])})
    return list(out.values())


def _kept(protected: tuple[int | None, str], present: set[tuple[int | None, str]]) -> bool:
    level, text = protected
    if protected in present:
        return True
    return level is None and any(t == text for _level, t in present)


def _keys(harness: Harness) -> set[tuple[int | None, str]]:
    return {key(line) for text in harness.prompts.values() for line in text.splitlines()}


def check(before: Harness, after: Harness, protected: list[dict[str, Any]]) -> tuple[bool, str]:
    """(ok, message) for one edit: `before` and `after` it."""
    had, has = _keys(before), _keys(after)
    lost = [p for p in protected if _kept(p["key"], had) and not _kept(p["key"], has)]
    if not lost:
        return True, f"all {len(protected)} protected lines kept"
    first = lost[0]["line"]
    quoted = first if len(first) <= 60 else first[:57] + "..."
    return False, (f"removes or rewords {len(lost)} of {len(protected)} protected lines, e.g. \"{quoted}\"; add lines "
                   "instead, or put \"On Level N:\" in front")


def new_text(edit: dict[str, Any], protected: list[dict[str, Any]]) -> str:
    """A prompt edit's content without the protected lines it had to keep."""
    keys = {p["key"][1] for p in protected}
    return "\n".join(line for line in str(edit.get("content") or "").splitlines() if key(line)[1] not in keys)


def section(protected: list[dict[str, Any]], cfg: dict[str, Any]) -> dict[str, Any]:
    need = int((cfg.get("fix_g") or {}).get("protect_min_clears", MIN_CLEARS))
    head = "PROTECTED TEXT"
    if not protected:
        return {"data": [], "text": f"{head}: none. No version in the current parent's line had text written by an "
                                    f"edit and cleared a level in at least {need} of its episodes."}
    lines = [f"{head} ({len(protected)} prompt lines). A version that contained them cleared a level in at least {need} "
             "of its episodes. Keep every one of them; you may put \"On Level N:\" in front of a line, and add new lines."]
    group = None
    for item in protected:
        here = (item["prompt"], item["by"])
        if here != group:
            group = here
            cleared = ", ".join(f"Level {level} in {n} of {item['episodes']} episodes" for level, n in item["clears"].items())
            lines.append(f"- prompt \"{item['prompt']}\", protected since {item['by']}, which cleared {cleared}:")
        lines.append(f"    | {item['line']}")
    return {"data": [{k: v for k, v in item.items() if k != "key"} for item in protected], "text": "\n".join(lines)}
