"""The edit vocabulary of stage 2 and how an edit is applied to a harness.

Every edit is a dict:

    {"op": "add" | "edit" | "delete" | "merge",
     "target": "skill" | "prompt" | "step",
     "name": ...,  "names": [...],          # skills and prompts
     "index": n,   "indices": [i, j],       # steps, 1-based, parent numbering
     "content": "...", "test": "...",       # new text / source, skill test
     "rationale": "...", "source": "rule" | "meta", "id": "r2-e3"}

Issue #25 (Fix F, only when the config turns it on) adds two forms:

    {"op": "add", "target": "skill", "from_archive": "<name>@<hash8>"}
        restores that exact skill of the run's skill archive under its name
        (evolve/skill_archive.py fills in the name, the source and the test);
    {"op": "compose", "target": "skill", "name": N, "parts": [A, B, ...],
     "content": SOURCE, "test": CODE}
        a new skill that calls two or more skills which are the parent's or
        were restored from the archive in the same edit set. The parts stay.

Issue #27 (Fix G, G1, only when the config turns it on) adds one more:

    {"op": "append", "target": "prompt", "name": N, "content": LINES}
        LINES at the end of the prompt N, whose text stays as it is.

Step indices always refer to the *parent's* numbering, whatever was added or
removed before them in the same round. LLMs get shifting indices wrong, and a
dropped edit would otherwise silently re-target every later one, so steps carry
stable ids while edits are applied.
"""

from __future__ import annotations

import builtins
import copy
from dataclasses import dataclass, field
from typing import Any

from evolve.harness import CORE_PROMPTS, Harness

OPS = ("add", "edit", "delete", "merge")
COMPOSE = "compose"  # #25: an op only when the config's fix_f turns it on
APPEND = "append"    # #27: an op only when the config's fix_g protects text
TARGETS = ("skill", "prompt", "step")

# Names a skill may not take: the sandbox API, the preloaded modules, builtins.
RESERVED_NAMES = frozenset(
    {"action", "grid", "objects", "diff", "status", "history", "notes", "COLOURS",
     "np", "math", "collections", "itertools", "functools", "heapq", "print",
     # #16: the action record in the sandbox. A skill may read it, not take its name.
     "action_log"}
) | frozenset(dir(builtins))


class EditError(ValueError):
    """The edit is malformed or does not apply to this harness."""


class MissingPart(EditError):
    """#25: a compose edit's parts are not in the harness (yet): `names`."""

    def __init__(self, names: list[str]) -> None:
        super().__init__(f"compose skill: no such skill {names} in the harness")
        self.names = names


@dataclass
class Workspace:
    harness: Harness
    step_ids: list[int]
    next_step_id: int = 1000
    applied: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_parent(cls, parent: Harness, version: str, round_index: int) -> "Workspace":
        child = parent.child(version, round_index)
        return cls(harness=child, step_ids=list(range(1, len(child.steps) + 1)))

    def clone(self) -> "Workspace":
        return copy.deepcopy(self)


def normalise(edit: dict[str, Any], source: str, archive: dict[str, dict[str, Any]] | None = None,
              compose: bool = False, append: bool = False) -> dict[str, Any]:
    """Coerce an LLM-written edit into the canonical shape, or raise. #25:
    `archive` (id -> entry) allows an add from the skill archive, `compose`
    the compose edit; without them both are refused, as before. #27: `append`
    allows the append edit of a prompt."""
    if not isinstance(edit, dict):
        raise EditError("edit is not an object")
    op = str(edit.get("op", "")).lower().strip()
    target = str(edit.get("target", "")).lower().strip().rstrip("s")
    if op not in OPS and not (compose and op == COMPOSE) and not (append and op == APPEND):
        raise EditError(f"unknown op {op!r}")
    if target not in TARGETS:
        raise EditError(f"unknown target {edit.get('target')!r}")
    if op == COMPOSE and target != "skill":
        raise EditError("compose works on skills only")
    if op == APPEND and target != "prompt":
        raise EditError("append works on prompts only")
    out: dict[str, Any] = {"op": op, "target": target, "source": source}
    for key in ("name", "content", "test", "rationale"):
        if edit.get(key) is not None:
            out[key] = str(edit[key])
    # #27: asked for LINES, the Meta LLM often sends a list of them
    if append and target == "prompt" and isinstance(edit.get("content"), (list, tuple)):
        out["content"] = "\n".join(str(line) for line in edit["content"])
    if edit.get("names") is not None:
        out["names"] = [str(n) for n in edit["names"]]
    if edit.get("index") is not None:
        out["index"] = _as_index(edit["index"])
    if edit.get("indices") is not None:
        out["indices"] = [_as_index(i) for i in edit["indices"]]
    for key in ("replay_strip", "replay_rename"):
        if key in edit:
            out[key] = edit[key]
    if op == COMPOSE:
        parts = edit.get("parts")
        out["parts"] = list(dict.fromkeys(str(p) for p in parts)) if isinstance(parts, (list, tuple)) else []
    if archive is not None and edit.get("from_archive") is not None:
        if (op, target) != ("add", "skill"):
            raise EditError("'from_archive' works only with an add of a skill")
        from evolve.skill_archive import resolve

        out = resolve(out | {"from_archive": edit["from_archive"]}, archive)
    return out


def _as_index(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise EditError(f"step index {value!r} is not an integer") from error


def describe(edit: dict[str, Any]) -> str:
    target = edit["target"]
    if target == "step":
        where = edit.get("indices") or edit.get("index")
        return f"{edit['op']} step {where}"
    names = edit.get("names")
    if edit["op"] == "merge" and names:
        return f"merge {target}s {', '.join(names)} -> {edit.get('name')}"
    if edit["op"] == COMPOSE:
        return f"compose skill {edit.get('name')} from {', '.join(edit.get('parts') or [])}"
    if edit.get("from_archive"):
        return f"add skill {edit.get('name')} from the archive ({edit['from_archive']})"
    return f"{edit['op']} {target} {edit.get('name')}"


def apply_edit(ws: Workspace, edit: dict[str, Any]) -> None:
    """Apply in place. Raises EditError if the edit cannot apply."""
    target = edit["target"]
    if edit["op"] == COMPOSE:
        _apply_compose(ws, edit)
    elif target == "skill":
        _apply_named(ws.harness.skills, edit, kind="skill", core=())
    elif target == "prompt":
        _apply_named(ws.harness.prompts, edit, kind="prompt", core=CORE_PROMPTS)
    else:
        _apply_step(ws, edit)
    ws.applied.append(edit)


def _require(edit: dict[str, Any], key: str) -> Any:
    value = edit.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        raise EditError(f"{edit['op']} {edit['target']} needs '{key}'")
    return value


def _apply_compose(ws: Workspace, edit: dict[str, Any]) -> None:
    """#25: a new skill; its parts must be the parent's skills or skills
    restored from the archive in this edit set, and they stay."""
    parts = edit.get("parts") or []
    if len(parts) < 2:
        raise EditError("compose skill needs at least two different 'parts'")
    name = _require(edit, "name")
    missing = [p for p in parts if p not in ws.harness.skills]
    if missing:
        raise MissingPart(missing)
    new = {e.get("name") for e in ws.applied if e["target"] == "skill" and not e.get("from_archive")
           and (e["op"] == COMPOSE or e["op"] == "add")}
    if new & set(parts):
        raise EditError(f"compose skill: {sorted(new & set(parts))} was added in the same edit set; the parts must be "
                        "skills of the current harness or restored from the archive")
    _apply_named(ws.harness.skills, dict(edit, op="add"), kind="skill", core=())


def _apply_named(table: dict[str, str], edit: dict[str, Any], kind: str, core: tuple) -> None:
    op = edit["op"]
    if op == "merge":
        names = edit.get("names") or []
        if len(names) < 2:
            raise EditError(f"merge {kind} needs at least two 'names'")
        missing = [n for n in names if n not in table]
        if missing:
            raise EditError(f"merge {kind}: no such {kind} {missing}")
        name = _require(edit, "name")
        content = _require(edit, "content")
        if kind == "skill" and name in RESERVED_NAMES:
            raise EditError(f"'{name}' is a reserved name")
        if any(n in core for n in names if n != name):
            raise EditError(f"core {kind} cannot be merged away")
        for n in names:
            table.pop(n, None)
        table[name] = content
        return

    name = _require(edit, "name")
    if op == "add":
        if name in table and edit.get("from_archive"):
            same = table[name].strip() == str(edit.get("content") or "").strip()
            raise EditError(f"skill {name!r} is already in the harness" if same else
                            f"a different skill named {name!r} is in the harness")
        if name in table:
            raise EditError(f"{kind} {name!r} already exists (use edit)")
        if kind == "skill" and name in RESERVED_NAMES:
            raise EditError(f"'{name}' is a reserved name")
        table[name] = _require(edit, "content")
    elif op == "edit":
        if name not in table:
            raise EditError(f"no {kind} named {name!r}")
        table[name] = _require(edit, "content")
    elif op == APPEND:
        if name not in table:
            raise EditError(f"no {kind} named {name!r} (use add)")
        table[name] = table[name].rstrip("\n") + "\n" + _require(edit, "content").strip("\n")
    elif op == "delete":
        if name not in table:
            raise EditError(f"no {kind} named {name!r}")
        if name in core:
            raise EditError(f"core {kind} {name!r} cannot be deleted")
        del table[name]


def _position(ws: Workspace, index: int) -> int:
    try:
        return ws.step_ids.index(index)
    except ValueError as error:
        raise EditError(f"step {index} does not exist (or was removed earlier)") from error


def _apply_step(ws: Workspace, edit: dict[str, Any]) -> None:
    steps, ids = ws.harness.steps, ws.step_ids
    op = edit["op"]
    if op == "add":
        content = _require(edit, "content")
        index = int(edit.get("index") or (max(ids, default=0) + 1))
        position = ids.index(index) if index in ids else len(steps)
        steps.insert(position, content)
        ids.insert(position, ws.next_step_id)
        ws.next_step_id += 1
    elif op == "edit":
        steps[_position(ws, _require(edit, "index"))] = _require(edit, "content")
    elif op == "delete":
        position = _position(ws, _require(edit, "index"))
        del steps[position]
        del ids[position]
    elif op == "merge":
        indices = edit.get("indices") or []
        if len(indices) < 2:
            raise EditError("merge step needs at least two 'indices'")
        positions = sorted(_position(ws, i) for i in indices)
        content = _require(edit, "content")
        keep = positions[0]
        for position in reversed(positions[1:]):
            del steps[position]
            del ids[position]
        steps[keep] = content
