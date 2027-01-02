"""The action harness: play one ls20 Level-1 episode with a harness version.

One turn = one player-LLM call. The reply's code cell runs in the sandbox
(`evolve/sandbox.py`), which has the episode API and the harness's skills
preloaded and acts on the game through `action()`, capped per turn. Every tool
call -- every executed cell -- is one JSONL record.

The same `EpisodeAPI` + `Sandbox` pair is used by Validate to *replay* logged
cells against a live environment without any model, which is why everything a
cell can observe is deterministic.
"""

from __future__ import annotations

import collections.abc
import hashlib
import itertools
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np

from harness.episode import _effect_text
from harness.model import AbortExperiment, ModelCallError
from harness.perception import (
    COLOUR_NAMES,
    connected_components,
    describe_grid,
    frame_diff,
    grid_from_frame,
)
from harness.trajectory import frame_hash
from evolve.frame_diff import ActionLog, ActionRecorder
from evolve.frame_diff import render as render_action_record
from evolve import key_changes, levels
from evolve.harness import EVOLVE_DIR, Harness
from evolve.sandbox import (
    Sandbox,
    SandboxViolation,
    TurnOver,
    called_names,
    defined_functions,
)

TRAJ_ROOT = os.path.join(EVOLVE_DIR, "trajectories")
FRAME_ROOT = os.path.join(EVOLVE_DIR, "frames")

CODE_RE = re.compile(r"```[ \t]*(?:python|py)?[ \t]*\n(.*?)```", re.DOTALL | re.IGNORECASE)
OPEN_CODE_RE = re.compile(r"```[ \t]*(?:python|py)[ \t]*\n(.*)$", re.DOTALL | re.IGNORECASE)
MAX_NOTES_CHARS = 2000


def trajectory_path(round_index: int, seed: int, root: str = TRAJ_ROOT) -> str:
    return os.path.join(root, f"round_{round_index}", f"seed_{seed}.jsonl")


def frames_path(round_index: int, seed: int, root: str = FRAME_ROOT) -> str:
    return os.path.join(root, f"round_{round_index}", f"seed_{seed}.npz")


def action_record_cfg(cfg: dict[str, Any]) -> dict[str, Any] | None:
    """The action-record settings (#16 change 5), or None when it is off.
    Configs before #16 have no `action_record`: the player sees what it saw."""
    settings = cfg.get("action_record") or {}
    return settings if settings.get("enabled") else None


# ---------------------------------------------------------------------------
# The API the player's code sees
# ---------------------------------------------------------------------------


class EpisodeAPI:
    """Game state + the functions preloaded into the sandbox.

    `action()` is the only way to touch the environment. It enforces the
    per-turn cap, the episode action budget and the reset cap, and raises
    `TurnOver` (not an error) to end the cell when one of them is hit or Level 1
    is cleared.

    `probe(env)`, if given, reads the game's internal state after every action
    into the action's trajectory record (`game_state`). That is what the
    goal-progress score reads. Nothing in `preload()` exposes it, so the
    player's code cannot see it.

    `action_record` (#16): every action also gets a record of what it changed
    on screen (evolve/frame_diff.py), stored in its trajectory record
    (`record`) and readable in the sandbox as `action_log`. Built from this
    episode's frames only.

    #23: `target_level=None` plays on until WIN; `max_resets=None` has no cap.
    A level change (evolve/levels.py) is reported as such instead of a frame
    diff, ends the cell, and is kept with the per-level counts: actions, game
    overs and player RESETs on each level, and the action of each level's
    first clear. `solved` / `steps_to_clear` stay about Level 1.
    """

    def __init__(
        self,
        env: Any,
        actions_per_turn: int,
        max_actions: int,
        max_resets: int | None,
        target_level: int | None = 1,
        probe: Callable[[Any], dict[str, Any]] | None = None,
        action_record: bool = False,
        known_every_step: list | tuple = (),
    ) -> None:
        from arcengine.enums import GameAction

        self._GameAction = GameAction
        self.env = env
        self.actions_per_turn = actions_per_turn
        self.max_actions = max_actions
        self.max_resets = max_resets
        self.target_level = target_level
        self.probe = probe

        frame = env.reset()
        self.grid = grid_from_frame(frame.frame if frame else None)
        self.state = frame.state.value if frame else "UNKNOWN"
        self.levels_completed = int(frame.levels_completed) if frame else 0
        self.win_levels = int(getattr(frame, "win_levels", 0) or 0) if frame else 0
        self.available = list(frame.available_actions or []) if frame else []

        self.frames: list[np.ndarray] = [self.grid.copy()]
        self.history: list[dict[str, Any]] = []
        self.actions_used = 0
        self.resets_used = 0
        self.turn = 0
        self.turn_actions: list[dict[str, Any]] = []
        self.done_reason: str | None = None
        self.solved = False
        self.steps_to_clear: int | None = None
        self.start_state = probe(env) if probe else None
        self.recorder = ActionRecorder(known_every_step) if action_record else None
        self.action_log = ActionLog(self.recorder.records) if self.recorder else None
        # #23: per level ("1", "2", ...), and the highest levels completed so far
        self.per_level: dict[str, dict[str, Any]] = {}
        self.best_levels = self.levels_completed
        self.game_overs = 0
        self.game_restarts = 0  # times levels completed went down (a restart at Level 1)
        self.level_actions: list[dict[str, Any]] = []  # #27: the current level's action records

    def level_stats(self, level: int) -> dict[str, Any]:
        return self.per_level.setdefault(str(level), {
            "first_action": self.actions_used + 1, "actions": 0, "turns": 0, "llm_calls": 0, "tokens": 0,
            "game_overs": 0, "resets": 0, "cleared_at": None})

    # -- turn bookkeeping (harness side) -------------------------------------

    def begin_turn(self, turn: int) -> None:
        self.turn = turn
        self.turn_actions = []

    # -- functions exposed to the sandbox ------------------------------------

    def action(self, a: Any, x: Any = None, y: Any = None) -> dict[str, Any]:
        if self.done_reason:
            raise TurnOver(self.done_reason)
        if len(self.turn_actions) >= self.actions_per_turn:
            raise TurnOver(f"turn action cap ({self.actions_per_turn}) reached")

        action_id = _parse_action_id(a)
        if action_id != 0 and action_id not in self.available:
            names = ", ".join(f"ACTION{i}" for i in sorted(self.available)) or "none"
            raise ValueError(f"ACTION{action_id} is not available; available: {names}")
        data = None
        if action_id == 6:
            if x is None or y is None:
                raise ValueError("ACTION6 needs x (column) and y (row)")
            x, y = int(x), int(y)
            if not (0 <= x <= 63 and 0 <= y <= 63):
                raise ValueError("ACTION6 x and y must be in 0..63")
            data = {"x": x, "y": y}

        action = self._GameAction.from_id(action_id)
        level_before = self.levels_completed
        stats = self.level_stats(level_before + 1)
        if action_id == 0:
            frame = self.env.reset()
            self.resets_used += 1
            stats["resets"] += 1
        else:
            frame = self.env.step(action, data=data)
        self.actions_used += 1
        stats["actions"] += 1

        before = self.grid
        frame_index_before = len(self.frames) - 1
        self.grid = grid_from_frame(frame.frame if frame else None)
        self.frames.append(self.grid.copy())
        self.state = frame.state.value if frame else "UNKNOWN"
        self.levels_completed = int(frame.levels_completed) if frame else self.levels_completed
        self.available = list(frame.available_actions or []) if frame else self.available
        diff = frame_diff(before, self.grid, max_cells=0)
        name = "RESET" if action_id == 0 else f"ACTION{action_id}"
        effect = _effect_text(diff, self.state, self.levels_completed)
        # #23: a level change is two levels' screens, not a change on one
        change = None
        if self.target_level is None and self.levels_completed != level_before:
            change = levels.change_text(level_before, self.levels_completed, self.state)
            effect = change

        record = {
            "turn": self.turn,
            "action": name,
            "args": data or {},
            "effect": effect,
            "n_changed": diff.get("n_changed"),
            "frame_before": frame_index_before,
            "frame_after": len(self.frames) - 1,
            "next_frame_hash": frame_hash(self.grid),
            "state": self.state,
            "levels_completed": self.levels_completed,
            "action_index": self.actions_used,
        }
        if change is not None:
            record["level_change"] = change
        if self.probe is not None:
            record["game_state"] = self.probe(self.env)
        after = self.grid
        game_over = False
        if self.state == "GAME_OVER" and (self.target_level is None or self.levels_completed < self.target_level):
            game_over = True
            self.game_overs += 1
            stats["game_overs"] += 1
            if self.max_resets is not None and self.resets_used >= self.max_resets:
                self.done_reason = "game_over_reset_cap"
            else:
                frame = self.env.reset()
                self.resets_used += 1
                self.grid = grid_from_frame(frame.frame if frame else None)
                self.frames.append(self.grid.copy())
                self.state = frame.state.value if frame else self.state
                self.available = list(frame.available_actions or []) if frame else self.available
                record["effect"] += "; game over, the harness reset the level"
                record["auto_reset_frame"] = len(self.frames) - 1
                if self.probe is not None:
                    record["auto_reset_state"] = self.probe(self.env)
                if self.target_level is None:
                    # #23: which level the reset restarted (WORK_LOG-23: the
                    # current one), read from the engine's own count
                    restarted = int(frame.levels_completed) if frame else self.levels_completed
                    record["auto_reset"] = "level" if restarted == self.levels_completed else "game"
                    record["auto_reset_levels_completed"] = restarted
                    if restarted != self.levels_completed:
                        reset_change = levels.change_text(self.levels_completed, restarted, self.state)
                        record["effect"] = record["effect"].replace("the harness reset the level",
                                                                    "the harness's reset: " + reset_change)
                        record["level_change_after_reset"] = reset_change
                        self.levels_completed = restarted
        if self.target_level is None and self.levels_completed < level_before:
            self.game_restarts += 1
        if self.recorder is not None:
            record["record"] = self.recorder.add(
                self.actions_used, name, data, before, after,
                game_over=game_over, level_restarted="auto_reset_frame" in record,
                level_change=record.get("level_change") or record.get("level_change_after_reset"),
            )
        if "level_change" in record or "level_change_after_reset" in record:
            self.level_actions = []  # #27: a new level (or the game again): its own changes only
        else:
            self.level_actions.append(record)
        self.turn_actions.append(record)
        self.history.append(
            {"turn": self.turn, "action": name, "args": data or {}, "effect": record["effect"]}
        )

        if self.target_level is not None:
            if self.levels_completed >= self.target_level or self.state == "WIN":
                self.solved = True
                self.steps_to_clear = self.actions_used
                self.done_reason = "level1_solved"
                raise TurnOver("level 1 cleared")
        else:
            # #23: every first clear of a level; Level 1's is `steps_to_clear`
            while self.levels_completed > self.best_levels:
                self.best_levels += 1
                self.level_stats(self.best_levels)["cleared_at"] = self.actions_used
            if self.levels_completed >= 1 and not self.solved:
                self.solved = True
                self.steps_to_clear = self.actions_used
            if self.state == "WIN":
                self.done_reason = "game_won"
                raise TurnOver("every level cleared")
        if self.actions_used >= self.max_actions and not self.done_reason:
            self.done_reason = "budget_actions"
        if self.done_reason == "game_over_reset_cap":
            raise TurnOver(self.done_reason)
        if "level_change" in record or "level_change_after_reset" in record:
            raise TurnOver(record.get("level_change") or record["level_change_after_reset"])

        return {
            "action": name,
            "n_changed": diff.get("n_changed"),
            "state": self.state,
            "levels_completed": self.levels_completed,
            "game_over": game_over,
            "effect": record["effect"],
        }

    def grid_fn(self) -> np.ndarray:
        return self.grid.copy()

    def objects_fn(self, g: Any = None) -> list[dict[str, Any]]:
        # Keep "id": the observation lists objects as id=N, so the player's code
        # must be able to read the same field.
        target = self.grid if g is None else np.asarray(g)
        return connected_components(target)

    @staticmethod
    def diff_fn(a: Any, b: Any) -> list[tuple[int, int, int, int]]:
        a, b = np.asarray(a), np.asarray(b)
        if a.shape != b.shape:
            raise ValueError(f"grids differ in shape: {a.shape} vs {b.shape}")
        rows, cols = np.nonzero(a != b)
        return [(int(r), int(c), int(a[r, c]), int(b[r, c])) for r, c in zip(rows, cols)]

    def status_fn(self) -> dict[str, Any]:
        return {
            "actions_used": self.actions_used,
            "actions_left": self.max_actions - self.actions_used,
            "turn": self.turn,
            "turn_actions_left": self.actions_per_turn - len(self.turn_actions),
            "state": self.state,
            "levels_completed": self.levels_completed,
            "available_actions": list(self.available),
            "resets": self.resets_used,
        }

    def highest_level(self) -> int:
        """#23: the highest level reached (a WIN counts its last level)."""
        level = self.best_levels + 1
        return min(level, self.win_levels) if self.win_levels else level

    def history_fn(self, n: int = 10) -> list[dict[str, Any]]:
        return [dict(h) for h in self.history[-int(n):]] if n else []

    def preload(self) -> dict[str, Any]:
        names = {
            "action": self.action,
            "grid": self.grid_fn,
            "objects": self.objects_fn,
            "diff": self.diff_fn,
            "status": self.status_fn,
            "history": self.history_fn,
            "COLOURS": dict(COLOUR_NAMES),
        }
        if self.action_log is not None:
            names["action_log"] = self.action_log
        return names

    def restore(self, namespace: dict[str, Any]) -> None:
        """Put `action_log` back before a cell runs: it is read-only, so a
        cell that rebinds the name changes nothing for the next one."""
        if self.action_log is not None:
            namespace["action_log"] = self.action_log


def _parse_action_id(a: Any) -> int:
    if isinstance(a, str):
        text = a.strip().upper()
        if text == "RESET":
            return 0
        text = text.replace("ACTION", "")
        if not text.isdigit():
            raise ValueError(f"unknown action {a!r}; use 1..7 or 0 for RESET")
        a = int(text)
    if isinstance(a, bool) or not isinstance(a, (int, np.integer)):
        raise ValueError(f"action must be an int 0..7, got {a!r}")
    a = int(a)
    if not 0 <= a <= 7:
        raise ValueError(f"action must be 0..7, got {a}")
    return a


# ---------------------------------------------------------------------------
# Skills: loaded into the sandbox and counted
# ---------------------------------------------------------------------------


@dataclass
class SkillCounter:
    calls: dict[str, int] = field(default_factory=dict)
    errors: dict[str, int] = field(default_factory=dict)
    last_error: dict[str, str] = field(default_factory=dict)
    # (skill, fingerprint of its return value) per call, in call order. This is
    # what merge-equivalence compares: two skills that leave the actions
    # unchanged can still return different values, and a cell that only prints
    # or stores a result would hide that from an action-only comparison.
    trace: list[tuple[str, str]] = field(default_factory=list)
    # #25: calls made from inside another skill (they are in `calls` too), and
    # one event per call, in the order the calls began: its depth (0 = called
    # by the cell itself), the episode's action numbers taken inside it
    # (first..last; none if last < first), its error, and whether it returned
    # nothing ("none"), something empty ("empty") or a value ("value"); None =
    # it never returned (the turn ended, a timeout, or it raised).
    nested: dict[str, int] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    stack: list[str] = field(default_factory=list)
    clock: Callable[[], int] = lambda: 0  # the actions used so far
    # #27: the screen now; when set, every event keeps its arguments as code
    # and says whether it returned one value over and over ("flat")
    screen: Callable[[], np.ndarray] | None = None

    def begin_cell(self) -> None:
        """Before every cell: a timeout can end the last one anywhere, even
        between a call's push and its pop."""
        self.stack.clear()

    def snapshot(self) -> tuple[dict[str, int], dict[str, int]]:
        return dict(self.calls), dict(self.errors)


def install_skills(
    sandbox: Sandbox, skills: dict[str, str], counter: SkillCounter
) -> dict[str, str]:
    """Load each skill and wrap it so calls and errors are counted.

    Returns {name: error} for skills that failed to load; those are left out of
    the namespace rather than aborting the episode.
    """
    failed: dict[str, str] = {}
    for name, source in sorted(skills.items()):
        try:
            sandbox.load_skill_source(name, source)
        except (SandboxViolation, Exception) as error:  # noqa: BLE001
            failed[name] = f"{type(error).__name__}: {error}"
            sandbox.namespace.pop(name, None)
    for name in skills:
        fn = sandbox.namespace.get(name)
        if callable(fn) and name not in failed:
            sandbox.namespace[name] = _counted(name, fn, counter)
    return failed


def _counted(name: str, fn: Callable[..., Any], counter: SkillCounter) -> Callable[..., Any]:
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        counter.calls[name] = counter.calls.get(name, 0) + 1
        if counter.stack:  # #25: called from inside another skill
            counter.nested[name] = counter.nested.get(name, 0) + 1
        event = {"skill": name, "depth": len(counter.stack), "first": counter.clock() + 1,
                 "last": counter.clock(), "error": None, "returned": None}
        if counter.screen is not None:
            event["args"] = args_code(args, kwargs, counter.screen())
        counter.events.append(event)
        counter.stack.append(name)
        try:
            result = fn(*args, **kwargs)
        except Exception as error:  # TurnOver/timeout are BaseException: not counted
            counter.errors[name] = counter.errors.get(name, 0) + 1
            counter.last_error[name] = event["error"] = f"{type(error).__name__}: {error}"
            counter.trace.append((name, f"raised {type(error).__name__}"))
            raise
        finally:
            if counter.stack:
                counter.stack.pop()
            event["last"] = counter.clock()
        event["returned"] = _returned(result)
        if counter.screen is not None:
            event["flat"] = _flat(result)
        counter.trace.append((name, fingerprint(result)))
        return result

    wrapper.skill_name = name  # type: ignore[attr-defined]
    return wrapper


def _plain(value: Any) -> Any:
    """`value` in Python's own types, or TypeError."""
    if isinstance(value, (np.integer, np.floating, np.bool_)):
        return value.item()
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple, set, frozenset)):
        return type(value)(_plain(v) for v in value)
    if isinstance(value, dict):
        return {_plain(k): _plain(v) for k, v in value.items()}
    raise TypeError(type(value).__name__)


def args_code(args: tuple, kwargs: dict[str, Any], screen: np.ndarray, max_chars: int = 1000) -> str | None:
    """#27: a call's arguments as code that makes them again, or None. An
    array equal to the screen is written grid()."""
    def one(value: Any) -> str:
        if isinstance(value, np.ndarray):
            if value.shape == screen.shape and np.array_equal(value, screen):
                return "grid()"
            raise TypeError("array")
        return repr(_plain(value))

    try:
        text = ", ".join([one(a) for a in args] + [f"{k}={one(v)}" for k, v in kwargs.items()])
    except (TypeError, ValueError, RecursionError):
        return None
    return text if len(text) <= max_chars else None


def _flat(value: Any) -> bool:
    """#27: a list of two or more items that are all the same."""
    if isinstance(value, np.ndarray):
        value = value.ravel().tolist()
    return isinstance(value, (list, tuple)) and len(value) > 1 and len({repr(v) for v in value}) == 1


def _returned(value: Any) -> str:
    if value is None:
        return "none"
    if isinstance(value, np.ndarray):
        return "value" if value.size else "empty"
    if isinstance(value, collections.abc.Sized):
        return "value" if len(value) else "empty"
    return "value"


def fingerprint(value: Any) -> str:
    """Order-stable short hash of a skill's return value."""
    def default(item: Any) -> Any:
        if isinstance(item, np.ndarray):
            return {"ndarray": item.tolist(), "shape": list(item.shape)}
        if isinstance(item, (np.integer, np.floating, np.bool_)):
            return item.item()
        if isinstance(item, (set, frozenset)):
            return sorted(item, key=repr)
        return repr(item)

    try:
        text = json.dumps(value, sort_keys=True, default=default)
    except (TypeError, ValueError):
        text = repr(value)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def build_sandbox(
    api: EpisodeAPI, harness: Harness, time_limit_s: float
) -> tuple[Sandbox, SkillCounter, dict[str, str]]:
    sandbox = Sandbox(preload=api.preload(), time_limit_s=time_limit_s)
    counter = SkillCounter(clock=lambda: api.actions_used)
    failed = install_skills(sandbox, harness.skills, counter)
    return sandbox, counter, failed


# ---------------------------------------------------------------------------
# Prompt pieces
# ---------------------------------------------------------------------------


def extract_code(reply: str) -> str | None:
    """The last fenced code block in a reply, or None."""
    text = re.sub(r"<think>.*?</think>", "", reply or "", flags=re.DOTALL)
    blocks = CODE_RE.findall(text)
    if blocks:
        return blocks[-1].strip("\n")
    # A reply cut off by max_tokens can leave the fence unclosed. Keep what is
    # there; if it is not valid Python the sandbox reports the SyntaxError to
    # the model, which is more useful than discarding the turn.
    match = OPEN_CODE_RE.search(text)
    if match:
        return match.group(1).strip("\n")
    return None


def format_cell_result(record: dict[str, Any] | None) -> str:
    if record is None:
        return "LAST CELL: none yet; this is your first turn."
    lines = [f"LAST CELL (turn {record['turn']})"]
    if record.get("parse_failure"):
        lines.append("  no code was executed: your reply had no ```python code block.")
        return "\n".join(lines)
    actions = record.get("actions") or []
    if actions:
        lines.append(f"  actions taken ({len(actions)}):")
        for item in actions:
            args = f" {item['args']}" if item.get("args") else ""
            lines.append(f"    {item['action']}{args} -> {item['effect']}")
    else:
        lines.append("  actions taken: none")
    if record.get("stopped_by"):
        lines.append(f"  cell stopped early: {record['stopped_by']}")
    if record.get("error"):
        lines.append(f"  ERROR: {record['error']}")
    if record.get("restored_tools"):  # #23
        names = ", ".join(f"`{n}`" for n in record["restored_tools"])
        lines.append(f"  NOTE: your code assigned a new value to the built-in {names}. The built-in is back for "
                     "your next cell and your value is gone; use another variable name.")
    stdout = (record.get("stdout") or "").rstrip()
    lines.append("  printed output:" if stdout else "  printed output: (nothing)")
    if stdout:
        lines.extend(f"    {line}" for line in stdout.splitlines())
    return "\n".join(lines)


def format_status(api: EpisodeAPI, turn: int, max_turns: int | None) -> str:
    names = ", ".join(
        "RESET" if a == 0 else f"ACTION{a}" for a in sorted(api.available)
    )
    turns = f"{turn}" if max_turns is None else f"{turn}/{max_turns}"  # #23: no turn cap
    return (
        f"STATUS: turn {turns} | actions used {api.actions_used}/"
        f"{api.max_actions} | up to {api.actions_per_turn} actions this turn | "
        f"resets {api.resets_used} | engine state {api.state} | levels completed "
        f"{api.levels_completed}\nAVAILABLE ACTIONS: {names or 'none reported'}"
    )


def format_history(api: EpisodeAPI, n: int) -> str:
    if not api.history:
        return "RECENT ACTIONS: none yet."
    recent = api.history[-n:]
    lines = [f"RECENT ACTIONS (most recent {len(recent)} of {len(api.history)}):"]
    for entry in recent:
        args = f" {entry['args']}" if entry.get("args") else ""
        lines.append(f"  turn {entry['turn']}: {entry['action']}{args} -> {entry['effect']}")
    return "\n".join(lines)


def user_message(
    api: EpisodeAPI,
    turn: int,
    max_turns: int | None,
    last_record: dict[str, Any] | None,
    notes: str,
    max_objects: int,
    history_n: int,
    retry_note: str | None = None,
    record_text: str | None = None,
    key_text: str | None = None,
    key_ask: bool = False,
) -> str:
    observation, _ = describe_grid(api.grid, max_objects=max_objects)
    blocks = [
        format_status(api, turn, max_turns),
        "",
        "OBSERVATION",
        observation,
        "",
        format_cell_result(last_record),
        "",
        format_history(api, history_n),
        "",
    ]
    if record_text is not None:
        blocks += [record_text, ""]
    if key_text is not None:  # #27
        blocks += [key_text, ""]
    blocks += [
        "NOTES (the `notes` variable)",
        notes.strip() or "(empty)",
    ]
    if retry_note:
        blocks += ["", f"FORMAT ERROR ON YOUR LAST REPLY: {retry_note}"]
    if key_ask:  # #27
        blocks += ["", key_changes.ASK_LINE]
    blocks += ["", "Follow the turn procedure, then reply with exactly one ```python code block."]
    return "\n".join(blocks)


def key_changes_now(api: EpisodeAPI, settings: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """#27: the KEY CHANGES block now, and what the trajectory keeps of it. A
    fault in the measuring is recorded and must not end an episode."""
    try:
        items = key_changes.measure(key_changes.level_transitions(api.level_actions, api.frames),
                                    api.recorder.every_step() if api.recorder else ())
        text = key_changes.render(items, settings["max_lines"], settings["max_chars"])
    except Exception as error:  # noqa: BLE001
        return key_changes.NONE, {"regions": [], "cells": [], "chars": len(key_changes.NONE),
                                  "error": f"{type(error).__name__}: {error}"[:200]}
    shown = items[:settings["max_lines"]]
    return text, {
        **({"asked": True} if items and settings.get("ask") else {}),
        "regions": [[i["rows"][0], i["cols"][0], i["rows"][1], i["cols"][1]] for i in shown],
        # as the block writes them: (row, col) for the block, (x, y) for a click
        "cells": [k["cell"][::-1] if i["kind"] == "clicks" else k["cell"] for i in shown for k in i["links"][:2]],
        "chars": len(text)}


# ---------------------------------------------------------------------------
# One episode
# ---------------------------------------------------------------------------


@dataclass
class EpisodeOutcome:
    round_index: int
    episode: int
    seed: int
    version: str
    solved: bool
    steps_to_clear: int | None
    end_reason: str
    actions_used: int
    turns: int
    resets_used: int
    tokens_in: int
    tokens_out: int
    llm_calls: int
    wall_time_s: float
    parse_failures: int
    fallback_turns: int
    cell_errors: int
    timeouts: int
    trajectory: str
    frames: str
    error: str | None = None
    # #23 (playing past Level 1): the highest levels completed, the highest
    # level reached, the game's number of levels, the first clear of each
    # level, game overs, restarts at Level 1, and per level ("1", "2", ...):
    # actions, turns, model calls and tokens (a turn counts on the level it
    # started on), game overs, player RESETs, the action of its first clear.
    levels_completed: int = 0
    highest_level: int = 1
    win_levels: int = 0
    level_clears: list[dict[str, Any]] = field(default_factory=list)
    game_overs: int = 0
    game_restarts: int = 0
    per_level: dict[str, dict[str, Any]] = field(default_factory=dict)
    human_baselines: list[int] = field(default_factory=list)  # per level, from the SDK

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


def run_episode(
    *,
    env: Any,
    client: Any,
    harness: Harness,
    round_index: int,
    episode: int,
    cfg: dict[str, Any],
    seed: int | None = None,
    stop_event: threading.Event | None = None,
    traj_root: str = TRAJ_ROOT,
    frame_root: str = FRAME_ROOT,
    log: Callable[[str], None] = print,
    probe: Callable[[Any], dict[str, Any]] | None = None,
) -> EpisodeOutcome:
    """Play one episode. `episode` names the files and records; #12 uses the
    seed itself (1..5), so `seed` defaults to it."""
    budget = cfg["budget"]
    obs_cfg = cfg["observation"]
    per_turn = int(budget["actions_per_turn"])
    # #23: null = no limit (only the actions and the time limit end an episode)
    max_turns = levels.limit(budget.get("max_turns"))
    wall_clock_s = float(budget["wall_clock_s"])
    max_tokens_episode = levels.limit(budget.get("max_tokens_per_episode"))
    target = levels.target_level(cfg)

    seed = episode if seed is None else seed
    record_cfg = action_record_cfg(cfg)
    started = time.monotonic()
    api = EpisodeAPI(
        env,
        actions_per_turn=per_turn,
        max_actions=int(budget["max_actions"]),
        max_resets=levels.limit(budget.get("max_resets")),
        target_level=target,
        probe=probe,
        action_record=record_cfg is not None,
    )
    sandbox, counter, failed_skills = build_sandbox(
        api, harness, float(budget["cell_time_limit_s"])
    )
    key_cfg = key_changes.settings(cfg)  # #27
    system_text = harness.render_system(per_turn, action_log=api.action_log is not None,
                                        after_steps=key_changes.STEP_LINE if key_cfg else None)

    tpath = trajectory_path(round_index, episode, traj_root)
    fpath = frames_path(round_index, episode, frame_root)
    os.makedirs(os.path.dirname(tpath), exist_ok=True)
    os.makedirs(os.path.dirname(fpath), exist_ok=True)

    outcome = EpisodeOutcome(
        round_index=round_index, episode=episode, seed=seed, version=harness.version,
        solved=False, steps_to_clear=None, end_reason="", actions_used=0, turns=0,
        resets_used=0, tokens_in=0, tokens_out=0, llm_calls=0, wall_time_s=0.0,
        parse_failures=0, fallback_turns=0, cell_errors=0, timeouts=0,
        trajectory=tpath.replace(os.sep, "/"), frames=fpath.replace(os.sep, "/"),
    )
    last_record: dict[str, Any] | None = None
    inline_defined: dict[str, str] = {}  # helper name -> key, this episode
    key_text: str | None = None
    key_made: dict[str, Any] | None = None
    key_at, key_shown = -1, None  # the action count it was measured at; the text last written down

    with open(tpath, "w", encoding="utf-8") as handle:
        header = {
            "type": "episode_start",
            "round": round_index,
            "episode": episode,
            "seed": seed,
            "version": harness.version,
            "system_prompt_chars": len(system_text),
            "skills": sorted(harness.skills),
            "skills_failed_to_load": failed_skills,
            "start_frame_hash": frame_hash(api.grid),
        }
        if api.start_state is not None:
            header["start_state"] = api.start_state
        if target is None:  # #23
            header["target"] = "WIN (every level)"
            header["win_levels"] = api.win_levels
            header["human_baselines"] = human_baselines(env)
            header["reset_rule"] = levels.RESET_RULE
        handle.write(json.dumps(header) + "\n")
        try:
            for turn in (itertools.count() if max_turns is None else range(max_turns)):
                if api.done_reason:
                    break
                if stop_event is not None and stop_event.is_set():
                    outcome.end_reason = "aborted"
                    break
                if time.monotonic() - started > wall_clock_s:
                    outcome.end_reason = "budget_wall_clock"
                    break
                if max_tokens_episode is not None and outcome.tokens_in + outcome.tokens_out > max_tokens_episode:
                    outcome.end_reason = "budget_tokens"
                    break

                turn_started = time.monotonic()
                notes = str(sandbox.namespace.get("notes", ""))[:MAX_NOTES_CHARS]
                code: str | None = None
                reply_text = ""
                retry_note: str | None = None
                tokens_in = tokens_out = latency_ms = llm_calls = 0
                parse_failed = False
                record_text = None
                if record_cfg is not None:
                    record_text = render_action_record(api.recorder, int(record_cfg.get("last_n", 20)),
                                                       int(record_cfg.get("max_click_locations", 40)))
                if key_cfg is not None and key_at != api.actions_used:
                    key_text, key_made = key_changes_now(api, key_cfg)
                    key_at = api.actions_used
                for attempt in range(2):
                    user_text = user_message(
                        api, turn, max_turns, last_record, notes,
                        int(obs_cfg["max_objects"]), int(obs_cfg["history_n"]), retry_note, record_text,
                        key_text, bool(key_made and key_made.get("asked")),
                    )
                    messages = [
                        {"role": "system", "content": system_text},
                        {"role": "user", "content": user_text},
                    ]
                    llm_calls += 1
                    try:
                        response = client.complete(messages)
                    except ModelCallError as error:
                        log(f"    [ep{episode}] model call failed: {error}")
                        break
                    tokens_in += response.tokens_in
                    tokens_out += response.tokens_out
                    latency_ms += response.latency_ms
                    reply_text = response.text
                    code = extract_code(reply_text)
                    if code is not None and code.strip():
                        break
                    outcome.parse_failures += 1
                    parse_failed = True
                    retry_note = "no ```python code block found. End your reply with exactly one."
                outcome.tokens_in += tokens_in
                outcome.tokens_out += tokens_out
                outcome.llm_calls += llm_calls
                if target is None:  # #23: the turn counts on the level it starts on
                    stats = api.level_stats(api.levels_completed + 1)
                    stats["turns"] += 1
                    stats["llm_calls"] += llm_calls
                    stats["tokens"] += tokens_in + tokens_out

                api.begin_turn(turn)
                start_hash = frame_hash(api.grid)
                start_frame = len(api.frames) - 1
                calls_before, errors_before = counter.snapshot()
                nested_before = dict(counter.nested)
                counter.begin_cell()
                cell = None
                restored: list[str] = []
                if code is not None and code.strip():
                    api.restore(sandbox.namespace)
                    cell = sandbox.run(code, filename=f"<turn {turn}>")
                    restored = sandbox.restore_tools()  # #23
                else:
                    outcome.fallback_turns += 1
                calls_after, errors_after = counter.snapshot()

                defined = defined_functions(code or "")
                for item in defined:
                    inline_defined[item["name"]] = item["key"]
                called = called_names(code or "")
                skill_calls = {
                    k: v - calls_before.get(k, 0)
                    for k, v in calls_after.items()
                    if v - calls_before.get(k, 0)
                }
                skill_errors = {
                    k: v - errors_before.get(k, 0)
                    for k, v in errors_after.items()
                    if v - errors_before.get(k, 0)
                }
                helper_calls = {
                    name: n for name, n in called.items()
                    if name in inline_defined and name not in harness.skills
                }

                if cell is not None and cell.error:
                    outcome.cell_errors += 1
                if cell is not None and cell.timed_out:
                    outcome.timeouts += 1

                record = {
                    "type": "tool_call",
                    "round": round_index,
                    "episode": episode,
                    "seed": seed,
                    "version": harness.version,
                    "turn": turn,
                    "frame_hash_before": start_hash,
                    "frame_index_before": start_frame,
                    "reply": reply_text,
                    "code": code,
                    "parse_failure": code is None or not code.strip(),
                    "retried": parse_failed,
                    "actions": api.turn_actions,
                    "stdout": cell.stdout if cell else "",
                    "error": cell.error if cell else None,
                    "timed_out": bool(cell and cell.timed_out),
                    "violation": bool(cell and cell.violation),
                    "stopped_by": cell.stopped_by if cell else None,
                    "skill_calls": skill_calls,
                    "skill_errors": skill_errors,
                    "inline_helpers_defined": defined,
                    "inline_helper_calls": helper_calls,
                    "shadowed_skills": [d["name"] for d in defined if d["name"] in harness.skills],
                    "notes": str(sandbox.namespace.get("notes", ""))[:MAX_NOTES_CHARS],
                    "actions_used": api.actions_used,
                    "state": api.state,
                    "levels_completed": api.levels_completed,
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                    "latency_ms": latency_ms,
                    # cost of this tool call (#12): model calls incl. format
                    # retries, env steps it took, and its wall time
                    "llm_calls": llm_calls,
                    "env_steps": len(api.turn_actions),
                    "wall_time_s": round(time.monotonic() - turn_started, 2),
                }
                nested = {k: v - nested_before.get(k, 0) for k, v in counter.nested.items()
                          if v - nested_before.get(k, 0)}
                if nested:
                    # #25: how many of `skill_calls` came from inside another skill
                    record["skill_calls_nested"] = nested
                if restored:
                    record["restored_tools"] = restored
                if record_text is not None:
                    # #16: what the action record added to this turn's input
                    record["action_record_chars"] = len(record_text)
                if key_made is not None:  # #27: the text only when it changed
                    record["key_changes"] = dict(key_made)
                    if key_made.get("asked"):
                        record["key_changes"]["answered"] = key_changes.answered(reply_text or "")
                    if key_text != key_shown:
                        record["key_changes"]["text"] = key_shown = key_text
                handle.write(json.dumps(record, default=_json_default) + "\n")
                handle.flush()
                last_record = record
                outcome.turns = turn + 1
            else:
                outcome.end_reason = outcome.end_reason or "budget_turns"
        except AbortExperiment:
            outcome.end_reason = "aborted"
            raise
        except Exception as error:  # noqa: BLE001 - one episode must not kill the round
            outcome.end_reason = "error"
            outcome.error = f"{type(error).__name__}: {error}"
        finally:
            outcome.solved = api.solved
            outcome.steps_to_clear = api.steps_to_clear
            outcome.actions_used = api.actions_used
            outcome.resets_used = api.resets_used
            outcome.end_reason = api.done_reason or outcome.end_reason or "budget_turns"
            outcome.wall_time_s = round(time.monotonic() - started, 1)
            if target is None:  # #23
                outcome.levels_completed = api.best_levels
                outcome.highest_level = api.highest_level()
                outcome.win_levels = api.win_levels
                outcome.level_clears = [{"level": int(k), "step": v["cleared_at"]}
                                        for k, v in sorted(api.per_level.items(), key=lambda kv: int(kv[0]))
                                        if v["cleared_at"] is not None]
                outcome.game_overs = api.game_overs
                outcome.game_restarts = api.game_restarts
                outcome.per_level = api.per_level
                outcome.human_baselines = header["human_baselines"]
            if len({f.shape for f in api.frames}) == 1:
                np.savez_compressed(fpath, frames=np.stack(api.frames).astype(np.int8))
            else:  # a level change resized the grid; keep frames individually
                np.savez_compressed(fpath, **{f"f{i}": f for i, f in enumerate(api.frames)})
            handle.write(json.dumps({"type": "episode_end", **outcome.as_dict()}) + "\n")
    return outcome


def human_baselines(env: Any) -> list[int]:
    """#23: the human baseline actions per level, from the SDK's
    EnvironmentInfo (the game's metadata.json), as #14 used for Level 1."""
    info = getattr(env, "environment_info", None)
    return [int(n) for n in (getattr(info, "baseline_actions", None) or [])]


def _json_default(value: Any) -> Any:
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    return str(value)


def load_frames(path: str) -> list[np.ndarray] | np.ndarray:
    with np.load(path) as archive:
        if "frames" in archive.files:
            return archive["frames"]
        return [archive[f"f{i}"] for i in range(len(archive.files))]


def read_records(path: str) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]
