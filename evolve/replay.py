"""Deterministic replay of logged code cells, with no model in the loop.

ls20 is deterministic and seed-independent (verified 2026-11-01: #8's 200
logged actions reproduce every frame hash under a different seed), and the
sandbox forbids randomness and clocks. So re-running an episode's logged cells,
in order, against a fresh environment reproduces the episode -- *if the harness
is the same*. Validate uses that two ways:

- fidelity:    replay under the parent harness; turns that reproduce exactly are
               the trustworthy evidence base.
- candidate:   replay under the edited harness (optionally with the cells
               rewritten, e.g. an inline helper stripped so the promoted skill
               is the one that runs). Any turn that reproduced under the parent
               but not under the candidate is a behaviour change the edit caused.

A turn "reproduces" when it issues the same actions with the same arguments and
errors (or not) the same way. Printed output is not compared: dict and set
ordering of strings varies with the per-process hash seed, and stdout is not
behaviour.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Callable

from evolve import levels
from evolve.action_loop import EpisodeAPI, action_record_cfg, build_sandbox
from evolve.harness import Harness
from evolve.sandbox import TurnOver

_ARCADE = None
_ARCADE_LOCK = threading.Lock()


def make_env(game_id: str, seed: int = 0) -> Any:
    """One shared Arcade, a fresh environment per call."""
    global _ARCADE
    import arc_agi

    with _ARCADE_LOCK:
        if _ARCADE is None:
            _ARCADE = arc_agi.Arcade()
        return _ARCADE.make(game_id, seed=seed)


@dataclass
class ReplayResult:
    turns: int = 0
    reproduced: list[bool] = field(default_factory=list)
    errors: list[bool] = field(default_factory=list)
    skill_calls: dict[str, int] = field(default_factory=dict)
    skill_errors: dict[str, int] = field(default_factory=dict)
    skills_failed_to_load: dict[str, str] = field(default_factory=dict)
    first_divergence: int | None = None
    trace: list[tuple[str, str]] = field(default_factory=list)
    # #25: per turn, the skill calls of its cell (SkillCounter.events)
    turn_events: list[list[dict[str, Any]]] = field(default_factory=list)

    @property
    def n_reproduced(self) -> int:
        return sum(self.reproduced)


def tool_calls(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in records if r.get("type") == "tool_call"]


def replay(
    records: list[dict[str, Any]],
    harness: Harness,
    cfg: dict[str, Any],
    transform: Callable[[str], str] | None = None,
    stop_at_divergence: bool = False,
    keep_args: bool = False,
) -> ReplayResult:
    """`keep_args` (#27): the skill calls in `turn_events` keep their arguments
    as code (action_loop.args_code)."""
    budget = cfg["budget"]
    env = make_env(cfg["game"])
    api = EpisodeAPI(
        env,
        actions_per_turn=int(budget["actions_per_turn"]),
        max_actions=int(budget["max_actions"]),
        max_resets=levels.limit(budget.get("max_resets")),
        # #23: past Level 1 when the run plays past it
        target_level=levels.target_level(cfg),
        # #16: replayed cells see the same action_log the player's cells saw
        action_record=action_record_cfg(cfg) is not None,
    )
    sandbox, counter, failed = build_sandbox(api, harness, float(budget["cell_time_limit_s"]))
    if keep_args:
        counter.screen = lambda: api.grid
    result = ReplayResult(skills_failed_to_load=failed)
    for record in tool_calls(records):
        api.begin_turn(int(record["turn"]))
        code = record.get("code")
        if not code or record.get("parse_failure"):
            result.reproduced.append(True)  # nothing ran then, nothing runs now
            result.errors.append(False)
            result.turn_events.append([])
            result.turns += 1
            continue
        if transform is not None:
            code = transform(code)
        api.restore(sandbox.namespace)
        counter.begin_cell()
        n_events = len(counter.events)
        cell = sandbox.run(code, filename=f"<turn {record['turn']}>")
        sandbox.restore_tools()  # #23: as in the episode
        now = [(a["action"], a.get("args") or {}) for a in api.turn_actions]
        then = [(a["action"], a.get("args") or {}) for a in record.get("actions") or []]
        same = now == then and bool(cell.error) == bool(record.get("error"))
        result.reproduced.append(same)
        result.errors.append(bool(cell.error))
        result.turn_events.append(counter.events[n_events:])
        result.turns += 1
        if not same and result.first_divergence is None:
            result.first_divergence = int(record["turn"])
            if stop_at_divergence:
                break
        if api.done_reason:
            break
    result.skill_calls = dict(counter.calls)
    result.skill_errors = dict(counter.errors)
    result.trace = list(counter.trace)
    return result


def states_along(
    records: list[dict[str, Any]], cfg: dict[str, Any], fractions: tuple[float, ...]
) -> list[tuple[str, list[tuple[str, dict]]]]:
    """Action prefixes that rebuild real recorded states (for skill tests).

    Returns [(label, [(action, args), ...])] -- replaying the prefix on a fresh
    environment lands exactly on the recorded state at that fraction of the
    episode.
    """
    actions: list[tuple[str, dict]] = []
    for record in tool_calls(records):
        for item in record.get("actions") or []:
            actions.append((item["action"], item.get("args") or {}))
    out = []
    for fraction in fractions:
        cut = int(len(actions) * fraction)
        out.append((f"after {cut} actions", actions[:cut]))
    return out


def api_at_state(
    prefix: list[tuple[str, dict]], cfg: dict[str, Any], seed: int = 0,
    probe: Callable[[Any], dict[str, Any]] | None = None, action_record: bool | None = None,
    known_every_step: list | tuple = (),
) -> EpisodeAPI:
    """A fresh EpisodeAPI advanced through `prefix`, with a fresh turn budget.

    #16: `seed` makes the env the episode's own; `action_record` (default: as
    the config says) builds the record along the prefix, so `action_log` in
    the restored state holds what it held at that point of the episode."""
    budget = cfg["budget"]
    env = make_env(cfg["game"], seed=seed)
    api = EpisodeAPI(
        env,
        actions_per_turn=10**9,
        max_actions=10**9,
        max_resets=10**9,
        target_level=levels.target_level(cfg),  # #23
        probe=probe,
        action_record=action_record_cfg(cfg) is not None if action_record is None else action_record,
        known_every_step=known_every_step,
    )
    for action, args in prefix:
        api.begin_turn(0)
        action_id = 0 if action == "RESET" else int(action.replace("ACTION", ""))
        try:
            api.action(action_id, **({"x": args["x"], "y": args["y"]} if args else {}))
        except TurnOver:
            # a clear or an exhausted cap ends the prefix; #23: a level change
            # only ends the cell it happened in, so the prefix goes on
            if api.done_reason:
                break
        except ValueError:
            break
    api.actions_per_turn = int(budget["actions_per_turn"])
    api.max_actions = int(budget["max_actions"])
    api.max_resets = levels.limit(budget.get("max_resets"))
    api.done_reason = None
    api.begin_turn(0)
    return api
