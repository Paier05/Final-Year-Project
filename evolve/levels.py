"""Levels past Level 1 (issue #23).

Until #22 every episode ended at the Level-1 clear. #23 plays on until WIN
(every level cleared), the action budget or the time limit, so an episode can
hold several levels. This module is the one place that says which level each
action was taken on, from the `levels_completed` the action loop logs after
every action:

- the level an action is taken on is levels completed before it + 1;
- an action after which levels completed went up is a level change ("Level N
  cleared, Level N+1 started"); its frames are two different levels' screens,
  so the frame evidence leaves it out of both;
- levels completed can also go down: the engine restarts the whole game at
  Level 1 when RESET comes with no action since the level started
  (arcengine's `handle_reset`; WORK_LOG-23). That is a level change too.

The harness's reset after a game over restarts the current level (checked on
the local copies of the games, WORK_LOG-23); it adds a frame of its own and
is recorded on the action that ended the game (`auto_reset`).

Deterministic, no model, no game knowledge.
"""

from __future__ import annotations

from typing import Any


# Written into each episode's header (the issue: "record the answer in each
# episode's record"); every harness reset also says which it restarted
# (`auto_reset`: "level" or "game"). Never shown to the player or the Meta LLM.
RESET_RULE = ("after a game over the harness resets: the engine restarts the current level (levels completed "
              "kept). A RESET with no action since the level started restarts the game at Level 1 (levels "
              "completed 0).")


# The issue: "if round 0 has episodes near this limit [the per-episode time
# limit], stop and ask the owner before round 1". "Near" = this share of it.
NEAR_TIME_LIMIT = 0.8


def near_time_limit(episodes: list[dict[str, Any]], cfg: dict[str, Any]) -> list[str]:
    """The episodes that ran at least NEAR_TIME_LIMIT of the time limit, or
    were ended by it, one line each."""
    limit = float(cfg["budget"]["wall_clock_s"])
    return [f"seed {e.get('seed')}: {float(e.get('wall_time_s') or 0):.0f} s of {limit:.0f} s ({e.get('end_reason')})"
            for e in episodes
            if e.get("end_reason") == "budget_wall_clock" or float(e.get("wall_time_s") or 0) >= NEAR_TIME_LIMIT * limit]


def change_text(before: int, after: int, state: str) -> str:
    """What the action record and the effect line say about a level change.
    `before` and `after` are levels completed."""
    if after > before:
        cleared = (f"Level {after}" if after == before + 1 else f"Levels {before + 1}–{after}") + " cleared"
        if state == "WIN":
            return f"{cleared}, every level cleared (WIN)"
        return f"{cleared}, Level {after + 1} started"
    return f"the game restarted at Level {after + 1} (levels completed {before} -> {after})"


def target_level(cfg: dict[str, Any]) -> int | None:
    """The level whose clear ends an episode: 1 for every config before #23;
    None (#23, `budget.target_level: null`) = play until WIN."""
    budget = cfg.get("budget") or {}
    if "target_level" not in budget:
        return 1
    value = budget["target_level"]
    return None if value is None else int(value)


def limit(value: Any) -> int | None:
    """A budget limit: None (#23: `null` in the config) = no limit."""
    return None if value is None else int(value)


def action_levels(records: list[dict[str, Any]]) -> list[tuple[dict[str, Any], int, int]]:
    """(action item, levels completed before it, after it) for every action of
    a trajectory, in order. After a harness reset the count is the reset's."""
    out = []
    done = 0
    for record in records:
        if record.get("type") != "tool_call":
            continue
        for item in record.get("actions") or []:
            after = int(item.get("levels_completed") or 0)
            out.append((item, done, after))
            done = int(item["auto_reset_levels_completed"]) if "auto_reset_levels_completed" in item else after
    return out


def split(records: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    """Per level (1, 2, ...): the trajectory's records with only the actions
    taken on that level, level changes left out. Records keep their order and
    every other field; a record with none of the level's actions is dropped.
    The episode_start header goes with every level."""
    level_of: dict[int, int] = {}
    for item, before, after in action_levels(records):
        if after == before:
            level_of[id(item)] = before + 1
    levels = sorted(set(level_of.values())) or [1]
    out: dict[int, list[dict[str, Any]]] = {}
    for level in levels:
        kept = []
        for record in records:
            if record.get("type") != "tool_call":
                kept.append(record)
                continue
            actions = [a for a in record.get("actions") or [] if level_of.get(id(a)) == level]
            # a harness reset that changed the level is a level change too:
            # its frame is left out (never seen on the local games, WORK_LOG-23)
            actions = [dict(a, auto_reset_frame=None) if a.get("auto_reset") == "game" else a for a in actions]
            if actions:
                kept.append(dict(record, actions=actions))
        out[level] = kept
    return out


def changes(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every level change: the action's step, levels completed before and
    after, and its text."""
    return [{"step": int(item["action_index"]), "before": before, "after": after,
             "text": item.get("level_change") or change_text(before, after, str(item.get("state") or ""))}
            for item, before, after in action_levels(records) if after != before]


def clears(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The first clear of each level: [{level, step}], in order."""
    best = 0
    out = []
    for item, _before, after in action_levels(records):
        while after > best:
            best += 1
            out.append({"level": best, "step": int(item["action_index"])})
    return out
