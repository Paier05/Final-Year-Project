"""Stage 3 · Validate, compose check (issue #25, Fix F, part F2).

A compose edit builds one skill that calls two or more skills of the harness
(its `parts`). The merge-equivalence replay would drop any such skill that
does more than its parts, so a compose edit is checked for the other thing:
that it is not weaker than the parts it replaces.

- Test states: cells of the parent's episodes in which every part was called,
  on any level, up to 5, round-robin over the seeds; the level of each is
  recorded. With no such cell (always so when a part was just imported from
  the archive), the start / middle / late states of the skill tests are used
  and the result is flagged `no_shared_cell`.
- What the parts did there: the parent's episode was replayed with every
  skill call tracked (evolve/replay.py `turn_events`), so each action of the
  cell is matched to the calls it was taken in, and its changed cells come from
  the saved frames. In a start / middle / late state there is no such cell: a
  stand-in is run there instead, each part called once, in the listed order (a
  part that needs arguments: with those of a recorded call; without one it is
  left out).
- A composed skill that takes no actions: wherever all the parts ran without
  an error, it must run without an error and return something (not None, not
  empty).
- A composed skill that takes actions: run from the same state, the cells its
  actions change must include the cells the parts' own actions changed, a level
  the parts' own actions cleared must be cleared too (the screens of two levels
  are not compared), and it must not cause a game over or a level reset that
  the original cell did not.
- If the actions cannot be matched to the parts (the replay does not
  reproduce the cell): it must change at least as many cells as the whole
  original cell did, with no new game over or level reset. Flagged
  `actions_not_matched`.
- What changes after every action whatever it is (a step counter's region,
  found as in evolve/state_change.py) counts on neither side: a composed skill
  that needs fewer actions would otherwise fail for moving the counter less.
- What it cannot see: a part whose actions changed nothing in the test states
  (a move into a wall) is not missed if the composed skill leaves it out there.
- Failing in any test state drops the edit: `compose_weaker`. A state that
  cannot be restored, or where the check does not apply, is left out; with no
  state left the edit is kept and flagged `unverifiable`.

Deterministic, no model. Env steps are counted apart from the episodes' cost.
"""

from __future__ import annotations

import ast
from typing import Any

import numpy as np

from evolve.action_loop import build_sandbox, load_frames
from evolve.frame_diff import changed_cells, grow, in_box
from evolve.harness import Harness
from evolve.replay import ReplayResult, api_at_state, tool_calls
from evolve.sandbox import called_names
from evolve.skill_names import _bound_names
from evolve.state_change import _spread, call_code, every_step_regions, takes_actions
from harness.trajectory import frame_hash

STAGE = "compose_weaker"
MAX_STATES = 5


def static_check(edit: dict[str, Any]) -> tuple[bool, str]:
    """The source calls every listed part by name, and binds none of them."""
    called = called_names(edit["content"])
    missing = [p for p in edit["parts"] if not called.get(p)]
    if missing:
        return False, f"the composed skill does not call its part(s) {', '.join(missing)}"
    shadowed = sorted(set(edit["parts"]) & _bound_names(ast.parse(edit["content"])))
    if shadowed:
        return False, f"the composed skill rebinds the name(s) of its part(s) {', '.join(shadowed)}"
    return True, f"calls every part: {', '.join(edit['parts'])}"


def shared_cells(episodes: list[dict[str, Any]], parts: list[str], limit: int = MAX_STATES) -> list[dict[str, Any]]:
    """Up to `limit` cells in which every part was called, round-robin over
    the seeds, spread over each seed's hits."""
    queues: dict[int, list[dict[str, Any]]] = {}
    for episode in episodes:
        seed = int(episode.get("seed", episode["episode"]))
        records = tool_calls(episode["records"])
        hits = [i for i, r in enumerate(records) if all((r.get("skill_calls") or {}).get(p) for p in parts)]
        queues[seed] = [{"seed": seed, "episode": episode, "index": i, "record": records[i],
                         "level": (int(records[i - 1].get("levels_completed") or 0) if i else 0) + 1,
                         "prefix": [(a["action"], a.get("args") or {}) for r in records[:i]
                                    for a in r.get("actions") or []]}
                        for i in _spread(hits)]
    out: list[dict[str, Any]] = []
    while len(out) < limit and any(queues.values()):
        for seed in sorted(queues):
            if queues[seed] and len(out) < limit:
                out.append(queues[seed].pop(0))
    return out


def _effects(items: list[dict[str, Any]], frames: Any, boxes: list[Any]) -> dict[str, Any]:
    """What some actions did: the cells they changed (outside the every-step
    regions; a level change's two screens are not compared), the levels they
    cleared, and whether they caused a game over or a level reset."""
    changed: set[tuple[int, int]] = set()
    cleared = 0
    for a in items:
        if a.get("level_change"):
            cleared += "cleared" in a["level_change"]
            continue
        before, after = np.asarray(frames[a["frame_before"]]), np.asarray(frames[a["frame_after"]])
        if before.shape == after.shape:
            changed |= {c for c in changed_cells(before, after) if not any(in_box(c, b) for b in boxes)}
    return {"actions": len(items), "cells": changed, "cleared": cleared,
            "game_over": any(a.get("state") == "GAME_OVER" or "auto_reset_frame" in a for a in items),
            "level_reset": any(a["action"] == "RESET" for a in items)}


def _inside(events: list[dict[str, Any]], names: set[str]) -> set[int]:
    """The action numbers taken inside calls of `names`."""
    return {n for e in events if e["skill"] in names for n in range(e["first"], e["last"] + 1)}


class ComposeChecker:
    """One per Validate call. `baselines`: the parent's replay per episode."""

    def __init__(self, cfg: dict[str, Any], episodes: list[dict[str, Any]],
                 regions: list[Any] | None = None) -> None:
        self.cfg = cfg
        self.episodes = episodes
        self.regions = every_step_regions(episodes) if regions is None else regions
        self.boxes = [grow(b) for b in self.regions]
        self.env_steps = 0
        self.results: list[dict[str, Any]] = []
        self._frames: dict[int, Any] = {}

    # -- running code from a restored state -----------------------------------

    def _run(self, harness: Harness, code: str, prefix: list, seed: int,
             expected_hash: str | None) -> dict[str, Any] | None:
        """The cell's actions, frames, skill events and error; None if the
        state is not the recorded one or the skills do not load."""
        api = api_at_state(prefix, self.cfg, seed=seed, action_record=True, known_every_step=self.regions)
        self.env_steps += api.actions_used
        if expected_hash and frame_hash(api.grid) != expected_hash:
            return None
        api.max_actions = api.max_resets = 10**9  # the per-turn cap still applies
        sandbox, counter, failed = build_sandbox(api, harness, float(self.cfg["budget"]["cell_time_limit_s"]))
        if failed:
            return None
        used = api.actions_used
        level = api.levels_completed + 1
        api.begin_turn(0)
        api.restore(sandbox.namespace)
        counter.begin_cell()
        result = sandbox.run(code, filename="<compose>")
        self.env_steps += api.actions_used - used
        return {"actions": list(api.turn_actions), "frames": api.frames, "events": counter.events,
                "error": result.error, "level": level}

    # -- what the parts did ----------------------------------------------------

    def _original(self, state: dict[str, Any], parts: set[str], base: ReplayResult) -> dict[str, Any]:
        """The recorded cell: what the parts' own actions did (`matched`), or
        what the whole cell did, and whether every part ran without an error."""
        index, record, episode = state["index"], state["record"], state["episode"]
        items = record.get("actions") or []
        if episode["episode"] not in self._frames:
            self._frames[episode["episode"]] = load_frames(episode["frames"])
        frames = self._frames[episode["episode"]]
        matched = index < len(base.turn_events) and all(base.reproduced[:index + 1])
        mine = items
        if matched:
            inside = _inside(base.turn_events[index], parts)
            mine = [a for a in items if int(a["action_index"]) in inside]
        whole = _effects(items, frames, self.boxes)
        return {"matched": matched, "parts": _effects(mine, frames, self.boxes), "cell": whole,
                "parts_ran": not any((record.get("skill_errors") or {}).get(p) for p in parts)}

    def _stand_in(self, state: dict[str, Any], parts: list[str], harness: Harness) -> dict[str, Any] | None:
        """No recorded cell calls every part: each part once, from the state."""
        calls = [call_code({"name": p}, harness, self.episodes)[0] for p in parts]
        run_parts = [p for p, c in zip(parts, calls) if c]
        code = "\n".join(f"try:\n    {c}\nexcept Exception:\n    pass" for c in calls if c) or "pass"
        done = self._run(harness, code, state["prefix"], state["seed"], None)
        if done is None:
            return None
        inside = _inside(done["events"], set(parts))
        mine = [a for a in done["actions"] if int(a["action_index"]) in inside]
        return {"matched": True, "parts": _effects(mine, done["frames"], self.boxes),
                "cell": _effects(done["actions"], done["frames"], self.boxes), "parts_called": run_parts,
                "parts_ran": not any(e["error"] for e in done["events"] if e["skill"] in parts)}

    # -- one state ---------------------------------------------------------------

    def _state(self, edit: dict[str, Any], harness: Harness, code: str, state: dict[str, Any],
               original: dict[str, Any] | None, acts: bool) -> dict[str, Any]:
        name = edit["name"]
        out = {"seed": state["seed"], "turn": state.get("turn"), "level": state.get("level"), "where": state["where"]}
        if original is None:
            return out | {"verdict": "unverifiable", "why": "the state could not be restored"}
        if "parts_called" in original:
            out["parts_called"] = original["parts_called"]
        if not acts and not original["parts_ran"]:
            return out | {"verdict": "unverifiable", "why": "a part raised an error here"}
        done = self._run(harness, code, state["prefix"], state["seed"], state.get("frame_hash"))
        if done is None:
            return out | {"verdict": "unverifiable", "why": "the replay did not reproduce the logged frame"}
        out["level"] = done["level"]
        mine = [e for e in done["events"] if e["skill"] == name]
        if not mine:
            return out | {"verdict": "unverifiable", "why": "the edit's test does not call the skill here"}
        error = next((e["error"] for e in mine if e["error"]), None)
        out["error"] = error or (done["error"] if done["error"] and done["error"].startswith("Timeout") else None)
        if not acts:
            if out["error"]:
                return out | {"verdict": "weaker", "why": f"it fails where the parts run: {out['error']}"}
            if not any(e["returned"] == "value" for e in mine):
                return out | {"verdict": "weaker", "why": "it returns nothing where the parts run"}
            return out | {"verdict": "ok"}

        inside = _inside(done["events"], {name})
        own = _effects([a for a in done["actions"] if int(a["action_index"]) in inside], done["frames"], self.boxes)
        parts, cell = original["parts"], original["cell"]
        out |= {"matched": original["matched"], "actions": own["actions"], "cells": len(own["cells"]),
                "original_actions": (parts if original["matched"] else cell)["actions"],
                "original_cells": len((parts if original["matched"] else cell)["cells"])}
        for key, label in (("game_over", "a game over"), ("level_reset", "a level reset")):
            if own[key] and not cell[key]:
                return out | {"verdict": "weaker", "why": f"it causes {label} that the original cell did not"}
        if original["matched"]:
            missing = parts["cells"] - own["cells"]
            if parts["cleared"] > own["cleared"]:
                return out | {"verdict": "weaker", "why": "the parts' own actions cleared the level and it does not"}
            if missing and not own["cleared"]:
                return out | {"verdict": "weaker",
                              "why": f"it leaves {len(missing)} of the {len(parts['cells'])} screen cells unchanged that "
                                     "the parts' own actions changed"}
        elif len(own["cells"]) < len(cell["cells"]) and not own["cleared"]:
            return out | {"verdict": "weaker", "why": f"it changes {len(own['cells'])} screen cells, the original cell "
                                                      f"changed {len(cell['cells'])}"}
        return out | {"verdict": "ok"}

    # -- the check -----------------------------------------------------------------

    def check(self, edit: dict[str, Any], harness: Harness, baselines: dict[Any, ReplayResult],
              fallback: list[tuple[str, list]], fallback_seed: int = 0) -> dict[str, Any]:
        """`harness` holds the edit; `fallback`: the skill tests' (label,
        prefix) states, start / middle / late, of the episode of `fallback_seed`."""
        before = self.env_steps
        parts = list(edit["parts"])
        acts = takes_actions(harness, edit["name"])
        code, how = call_code(edit, harness, self.episodes)
        cells = shared_cells(self.episodes, parts)
        states = [c | {"where": "a cell that called every part", "turn": int(c["record"]["turn"]),
                       "frame_hash": c["record"].get("frame_hash_before")} for c in cells] or \
                 [{"seed": fallback_seed, "prefix": prefix, "where": label} for label, prefix in fallback]
        results = []
        for state in states:
            original = self._original(state, set(parts), baselines[state["episode"]["episode"]]) if cells else \
                self._stand_in(state, parts, harness)
            results.append(self._state(edit, harness, code, state, original, acts) if code else
                           {"seed": state["seed"], "where": state["where"], "verdict": "unverifiable", "why": how})
        flags = [] if cells else ["no_shared_cell"]
        if any(r.get("matched") is False for r in results):
            flags.append("actions_not_matched")
        weaker = [r for r in results if r["verdict"] == "weaker"]
        ok = [r for r in results if r["verdict"] == "ok"]
        verdict = "weaker" if weaker else "ok" if ok else "unverifiable"

        def at(r: dict[str, Any]) -> str:
            level = f", Level {r['level']}" if r.get("level") else ""
            return (f"seed {r['seed']} turn {r['turn']}{level}" if r.get("turn") is not None else
                    f"the state {r['where']}{level}")

        if weaker:
            summary = f"weaker than its parts at {at(weaker[0])}: {weaker[0]['why']}" + (
                f" (and at {len(weaker) - 1} more of the {len(results)} test states)" if len(weaker) > 1 else "")
        elif ok:
            summary = f"not weaker than its parts in {len(ok)} of {len(results)} test states"
        else:
            summary = "could not be checked in any test state: " + "; ".join(sorted({r["why"] for r in results}))
        outcome = {"verdict": verdict, "summary": summary, "takes_actions": acts, "call": how, "flags": flags,
                   "states": results, "env_steps": self.env_steps - before}
        self.results.append({"id": edit.get("id"), "name": edit["name"], "parts": parts, **outcome})
        return outcome

    def info(self) -> dict[str, Any]:
        count = {v: sum(1 for r in self.results if r["verdict"] == v) for v in ("ok", "weaker", "unverifiable")}
        return {"checked": len(self.results), "passed": count["ok"], "dropped": count["weaker"],
                "unverifiable": count["unverifiable"], "env_steps": self.env_steps, "results": self.results}
