"""Self-tests for issue #23: `python -m scorer.tests23` (also run by
`python -m evolve.selftest`). No model calls; the games run offline.

1. config: #18's plus the issue's Changes table (20 rounds, 500 actions,
   no other limit, WIN as the end, 3 h 40 min time limit, snapshots 5-20,
   the five final-check labels, the control), Fix B/C/D off; the removed
   limits read as "no limit"; v0's task sentence and nothing else changed;
   older configs unchanged.
2. a forced Level-1 clear (scripted, vc33 and ft09) played on past Level 1:
   the level change ends the cell and is reported as "Level N cleared,
   Level N+1 started", the action record starts the new level afresh, the
   per-level counts add up; on vc33, a game over on Level 2 and the
   harness's reset (it restarts Level 2), then RESET twice (the engine
   restarts the game at Level 1, recorded as a level change).
3. the gate's progress (Level-1 score + later levels) and cost scale.
4. Analyze per level: the frame evidence once per level, the level-change
   action in neither level, the episode digest's levels; the Meta prompt's
   scope and PAST LEVEL 1 paragraph; Validate's replay and state restore go
   past the level change.
5. the fact-check: a claim about a later level is unverifiable, unchecked.
6. measures per level, Level 1 only, clears after action 200, the per-level
   efficiency, blocks of five rounds.
7. the final check's five labels and the control's harnesses (#18's final
   parents, unchanged).
8. leak test: the #23 texts and the Meta input of the forced-clear episodes,
   all three games.
9. streamed replies (harness/model.py) against a local server: the same reply
   and token counts as a normal one; a stream that breaks off, has no token
   counts or runs too long is retried and never used; the stop rules (5
   failed calls in a row, quota) unchanged.
10. a built-in tool the player's code replaced (`for name, grid in ...`) is
   back for the next cell and the player is told once; its own variables,
   functions and notes persist; replay does the same.
11. a replay of the parent put into the run (evolve/remeasure.py): the whole
   evaluation is replaced and the old one kept, the next child is gated
   against the new values; an unfinished replay, another version, other seeds
   or another model is refused and nothing is written; a second call and a run
   with another parent change nothing. config_remeasure_23.yaml differs from
   the run's config in `control` only.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import yaml

os.environ.setdefault("OPERATION_MODE", "offline")

from evolve import analyze as analyze_mod  # noqa: E402
from evolve import final_check, frame_diff, levels, measures  # noqa: E402
from evolve.action_loop import EpisodeAPI, build_sandbox, read_records, run_episode  # noqa: E402
from evolve.factcheck import LEVEL_FIELD, FactChecker, claim_level, extract_messages  # noqa: E402
from evolve.harness import load_harness  # noqa: E402
from evolve.propose import LEVELS_TEXT, META_SYSTEM, SCORE_UNDISCLOSED, meta_messages  # noqa: E402
from evolve.replay import api_at_state, make_env, replay  # noqa: E402
from evolve.sandbox import Sandbox  # noqa: E402
from evolve.score import cost_scale, episode_metrics, summarise  # noqa: E402
from evolve.seed_v0 import SYSTEM_V0, TASK_ALL_LEVELS, TASK_LEVEL1, build_v0  # noqa: E402
from evolve.stub import ScriptedPlayer  # noqa: E402
from harness import model as model_mod  # noqa: E402
from harness.model import ModelResponse  # noqa: E402
from harness.trajectory import frame_hash  # noqa: E402
from scorer import for_game, parts_disclosed  # noqa: E402
from scorer.tests import LEAK_PATTERNS, WIN, leaks  # noqa: E402

GAMES = ("ls20", "ft09", "vc33")
CONFIG = "config_evolve_23.yaml"
DEAD = (6, 5, 5)  # a click on a cell that changes nothing on these levels


def check(condition: bool, label: str) -> None:
    print(f"  {'ok  ' if condition else 'FAIL'} {label}")
    if not condition:
        raise SystemExit(f"self-test failed: {label}")


def load(path: str, game: str | None = None) -> dict[str, Any]:
    from evolve_run import apply_game

    with open(path, encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)
    if game:
        apply_game(cfg, game)
    return cfg


# ---------------------------------------------------------------------------
# 1. config
# ---------------------------------------------------------------------------


def config_checks() -> None:
    print("config: #18's plus the issue's Changes table (#23)")
    new, old = load(CONFIG), load("config_evolve_18.yaml")
    changed = {"experiment", "rounds", "budget", "limits", "snapshots", "final_check", "control", "v0_task",
               "past_level1"}
    same = sorted(k for k in old if k not in changed and new.get(k) != old[k])
    check(not same and set(new) - set(old) == {"control", "v0_task", "past_level1"},
          f"everything else is #18's ({same or 'no other key differs'})")
    budget = new["budget"]
    # the owner's change (2026-12-21): 15 rounds and 400 actions (the issue: 20 and 500)
    check(new["rounds"] == 15 and budget["max_actions"] == 400 and budget["target_level"] is None
          and budget["max_turns"] is None and budget["max_tokens_per_episode"] is None and budget["max_resets"] is None
          and new["limits"]["global_token_cap"] is None and budget["wall_clock_s"] == 13200
          and {k: v for k, v in budget.items() if k not in ("target_level", "max_actions", "max_turns", "wall_clock_s",
                                                            "max_tokens_per_episode", "max_resets")}
          == {k: v for k, v in old["budget"].items() if k not in ("max_actions", "max_turns", "wall_clock_s",
                                                                   "max_tokens_per_episode", "max_resets")},
          "15 rounds; 400 actions; until WIN; no turn, token, reset or global cap (null); 13,200 s time limit")
    check(new["snapshots"] == [5, 10, 15]
          and new["final_check"]["labels"] == ["v0", "best@r5", "best@r10", "best@r15"]
          and new["final_check"]["seeds"] == [6, 7, 8, 9, 10] and new["control"]["seeds"] == [6, 7, 8, 9, 10],
          "snapshots 5/10/15; final check v0 + best@r5..r15 on seeds 6-10; the control on seeds 6-10")
    check(new["past_level1"]["cost_scale"] == {"tokens": 3_000_000, "llm_calls": 500, "actions": 500}
          and cost_scale(new) == {"tokens": 3_000_000, "llm_calls": 500, "actions": 500}
          and cost_scale(old) == {"tokens": 1_200_000, "llm_calls": 200, "actions": 200},
          "gate cost scale 3,000,000 tokens / 500 calls / 500 actions (2.5x #18's, kept with the 400-action "
          "budget: a scale, not a limit); #18's config keeps its limits")
    check(not any(k in new for k in ("analyze", "fix_c", "fix_d")), "Fix B, C and D off (not set)")
    check(levels.target_level(new) is None and levels.target_level(old) == 1 and levels.limit(None) is None
          and levels.limit(10) == 10, "a null target is WIN and a null limit is none; #18's config keeps Level 1")
    # the guard: the longest possible episode x 1.5 still fits in a part
    guard = new["checkpoint"]
    check(budget["wall_clock_s"] * guard["factor"] / 60 <= guard["stop_by_min"],
          f"time limit x factor = {budget['wall_clock_s'] * guard['factor'] / 60:.0f} min <= stop time "
          f"{guard['stop_by_min']} min, so an episode at the limit can always be replayed")

    v0, v18 = build_v0(new["v0_drop_prompts"], new["v0_task"]), build_v0(old["v0_drop_prompts"])
    check(TASK_ALL_LEVELS in v0.prompts["system"] and TASK_LEVEL1 not in v0.prompts["system"]
          and v0.prompts["system"].replace(TASK_ALL_LEVELS, TASK_LEVEL1) == v18.prompts["system"] == SYSTEM_V0
          and v0.steps == v18.steps and v0.skills == v18.skills
          and {k: v for k, v in v0.prompts.items() if k != "system"} == {k: v for k, v in v18.prompts.items()
                                                                         if k != "system"},
          "v0: the task sentence is \"complete as many levels as you can, each in as few actions as possible\"; "
          "nothing else differs from #18's v0")
    with open("cluster/job_v8.sh", encoding="utf-8") as handle:
        job = handle.read()
    with open("cluster/job_smoke_v8.sh", encoding="utf-8") as handle:
        smoke = handle.read()
    check("config_evolve_23.yaml" in job and "--rounds 15" in job and "-v8" in job and "final_check" in job
          and "control" in job and "ls20:ft09:vc33" in job and "config_evolve_23.yaml" in smoke
          and "evolve.selftest" in smoke, "the job scripts run config_evolve_23 (run, final check, control, smoke)")


# ---------------------------------------------------------------------------
# 2. a forced Level-1 clear, played on
# ---------------------------------------------------------------------------


def forced_clear(game: str, root: str, cfg: dict[str, Any] | None = None, seed: int = 1) -> dict[str, Any]:
    """One episode under #23's config: the tests' winning clicks for Level 1,
    then dead clicks on Level 2. vc33 (whose Level 2 ends after 50 dead
    clicks): on to the game over and the harness's reset, then RESET twice.
    One turn per winning sequence, so the level change ends the first turn
    with nothing left in it. Also used by the smoke job (evolve/smoke.py)."""
    cfg = copy.deepcopy(cfg or load(CONFIG, game))
    win = list(WIN[game])
    if game == "vc33":
        # turn 0: the clear; 17 turns of dead clicks (the 50th ends the game,
        # one more after the reset); RESET, RESET (the 2nd restarts the game,
        # the rest of that turn is dropped); 3 dead clicks on Level 1
        script = win + [DEAD] * 51 + [0, 0, DEAD] + [DEAD] * 3
        cfg["budget"]["max_actions"] = 59
    else:
        script = win + [DEAD] * (2 * len(win))
        cfg["budget"]["max_actions"] = 3 * len(win)
    cfg["budget"]["wall_clock_s"] = 600
    outcome = run_episode(
        env=make_env(cfg["game"], seed=seed), client=ScriptedPlayer(script, per_turn=len(win)),
        harness=build_v0(cfg["v0_drop_prompts"], cfg.get("v0_task")), round_index=0, episode=seed, seed=seed,
        cfg=cfg, traj_root=os.path.join(root, "trajectories"), frame_root=os.path.join(root, "frames"),
        log=lambda _m: None, probe=for_game(cfg["game"]).read_state)
    row = outcome.as_dict()
    row |= episode_metrics(read_records(outcome.trajectory), row, cfg)
    return {"cfg": cfg, "outcome": outcome, "row": row, "records": read_records(outcome.trajectory),
            "win": len(win)}


def actions_of(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [a for r in records if r.get("type") == "tool_call" for a in r.get("actions") or []]


def forced_clear_checks(game: str, run: dict[str, Any]) -> list[str]:
    """What a forced Level-1 clear must show, as (problem) strings; [] = all
    right. Shared with the smoke job."""
    problems = []
    out, records, n = run["outcome"], run["records"], run["win"]
    acts = actions_of(records)
    turns = [r for r in records if r.get("type") == "tool_call"]
    header = records[0]
    clear = acts[n - 1]
    if not (out.solved and out.steps_to_clear == n and out.levels_completed == 1 and out.highest_level == 2):
        problems.append(f"Level 1 not cleared at action {n}: solved {out.solved}, steps {out.steps_to_clear}, "
                        f"levels {out.levels_completed}, highest {out.highest_level}")
    if out.actions_used <= n or out.end_reason != "budget_actions":
        problems.append(f"play did not go on past the clear: {out.actions_used} actions, end {out.end_reason}")
    if clear.get("level_change") != "Level 1 cleared, Level 2 started" or clear["effect"] != clear["level_change"]:
        problems.append(f"the clearing action says {clear.get('effect')!r}")
    if turns[0].get("stopped_by") != "Level 1 cleared, Level 2 started" or len(turns[0]["actions"]) != n:
        problems.append(f"the clear did not end its cell: {turns[0].get('stopped_by')!r}")
    record = clear.get("record") or {}
    line = frame_diff.record_line(record) if record else ""
    if record.get("level_change") != clear.get("level_change") or record.get("regions") or "Level 2 started" not in line:
        problems.append(f"action record of the clear: {line!r}")
    if out.level_clears != [{"level": 1, "step": n}] or levels.clears(records) != [{"level": 1, "step": n}]:
        problems.append(f"level clears {out.level_clears} / {levels.clears(records)}")
    per = out.per_level
    if (sum(v["actions"] for v in per.values()) != out.actions_used
            or sum(v["tokens"] for v in per.values()) != out.tokens_in + out.tokens_out
            or sum(v["turns"] for v in per.values()) != out.turns or per["1"]["cleared_at"] != n
            or per["2"]["first_action"] != n + 1):
        problems.append(f"per-level counts do not add up: {per}")
    if (header.get("target") != "WIN (every level)" or header.get("reset_rule") != levels.RESET_RULE
            or not header.get("human_baselines") or header.get("win_levels", 0) < 2):
        problems.append(f"episode header: {({k: header.get(k) for k in ('target', 'win_levels', 'human_baselines')})}")
    if run["row"]["score"] != 1.0 or run["row"]["level1_score"] != 1.0 or run["row"]["levels_after_level1"] != 0:
        problems.append(f"progress {run['row']['score']} (Level 1 {run['row'].get('level1_score')})")
    if game == "vc33":
        over = next((a for a in acts if a.get("auto_reset")), None)
        resets = [a for a in acts if a["action"] == "RESET"]
        if over is None or over["auto_reset"] != "level" or over["auto_reset_levels_completed"] != 1 \
                or out.game_overs != 1 or per["2"]["game_overs"] != 1:
            problems.append(f"game over on Level 2: {over and {k: over.get(k) for k in ('auto_reset', 'effect')}}")
        if len(resets) != 2 or resets[0].get("level_change") or \
                resets[1].get("level_change") != "the game restarted at Level 1 (levels completed 1 -> 0)" \
                or out.game_restarts != 1 or out.levels_completed != 1:
            problems.append(f"RESET twice: {[(a['action_index'], a.get('level_change')) for a in resets]}, "
                            f"restarts {out.game_restarts}")
    return problems


def episode_checks() -> dict[str, dict[str, Any]]:
    print("a forced Level-1 clear played on past Level 1 (#23)")
    runs = {}
    for game in ("vc33", "ft09"):
        root = tempfile.mkdtemp(prefix=f"t23_{game}_")
        run = forced_clear(game, root)
        run["root"] = root
        problems = forced_clear_checks(game, run)
        detail = (f"clear at action {run['win']}, then {run['outcome'].actions_used - run['win']} more actions "
                  f"on Level 2" + ("; game over -> the harness's reset restarted Level 2; RESET twice restarted "
                                   "the game at Level 1" if game == "vc33" else ""))
        check(not problems, f"{game}: {detail} {problems or ''}")
        runs[game] = run
    vc33 = runs["vc33"]
    recorder_text = frame_diff.render(_recorder_of(vc33), 5)
    check("Clicks on this level (since step 57)" in recorder_text and "Clicks this episode" not in recorder_text,
          "action record after the restart: the click summary counts the current level only")
    api = EpisodeAPI(make_env(vc33["cfg"]["game"], seed=1), actions_per_turn=6, max_actions=10, max_resets=None,
                     target_level=None)
    check(api.max_resets is None and api.target_level is None and api.win_levels == 7,
          "EpisodeAPI: no reset cap, no target level, the game's number of levels read from the frame")
    return runs


def _recorder_of(run: dict[str, Any]) -> frame_diff.ActionRecorder:
    """The episode's action record, rebuilt from its frames (as the player saw it)."""
    from evolve.action_loop import load_frames

    frames = load_frames(run["outcome"].frames)
    recorder = frame_diff.ActionRecorder()
    for item in actions_of(run["records"]):
        recorder.add(item["action_index"], item["action"], item.get("args"), frames[item["frame_before"]],
                     frames[item["frame_after"]], game_over="auto_reset" in item,
                     level_restarted="auto_reset_frame" in item,
                     level_change=item.get("level_change") or item.get("level_change_after_reset"))
    return recorder


# ---------------------------------------------------------------------------
# 3. the gate's progress and cost
# ---------------------------------------------------------------------------


def score_checks(runs: dict[str, dict[str, Any]]) -> None:
    print("gate: progress = Level-1 score + levels cleared after Level 1; cost on the fixed scale (#23)")
    cfg = runs["vc33"]["cfg"]
    records = runs["vc33"]["records"]
    base = {"tokens_in": 1_000_000, "tokens_out": 500_000, "llm_calls": 250, "actions_used": 250}
    three = episode_metrics(records, dict(base, levels_completed=3), cfg)
    check(three["score"] == 3.0 and three["level1_score"] == 1.0 and three["levels_after_level1"] == 2,
          "a Level-1 clear plus two more levels scores 3.0")
    check(three["cost"]["normalised"] == {"tokens": 0.5, "llm_calls": 0.5, "env_steps": 0.5}
          and three["cost"]["cost"] == 0.5 and three["gate_score"] == 3.0 - 0.5 * 0.5,
          "cost = mean(1.5M / 3M, 250 / 500, 250 / 500) = 0.5; gate score = progress - 0.5 x cost")
    over = episode_metrics(records, dict(base, tokens_in=9_000_000, llm_calls=900, actions_used=500,
                                         levels_completed=1), cfg)
    check(over["cost"]["cost"] == 1.0 and over["score"] == 1.0, "each cost part caps at 1; nothing stops at the scale")

    none = episode_metrics([records[0]], dict(base, levels_completed=0), cfg)
    check(none["score"] == none["level1_score"] < 1.0 and none["levels_after_level1"] == 0,
          "no Level-1 clear: progress is the Level-1 score alone")
    summary = summarise([runs["vc33"]["row"], dict(runs["vc33"]["row"], seed=2)])
    check(summary["clear_rate"] == 1.0 and summary["levels_completed_mean"] == 1.0
          and summary["level1_score_mean"] == 1.0 and summary["highest_level_max"] == 2 and summary["game_won"] == 0,
          "the version summary keeps Level 1's clear rate and adds the levels")


# ---------------------------------------------------------------------------
# 4. Analyze per level, the Meta prompt, Validate's replay
# ---------------------------------------------------------------------------


def report_for(run: dict[str, Any]) -> dict[str, Any]:
    cfg = run["cfg"]
    entry = {"version": "v0", "round": 0, "episodes": [run["row"]], **summarise([run["row"]])}
    return analyze_mod.analyze(build_v0(cfg["v0_drop_prompts"], cfg["v0_task"]), entry, [entry], game=cfg["game"],
                               disclose=parts_disclosed(cfg))


def analyze_checks(runs: dict[str, dict[str, Any]]) -> None:
    print("Analyze, frame evidence per level, the Meta prompt, Validate's replay (#23)")
    run = runs["vc33"]
    report = report_for(run)
    evidence = report["frame_evidence"]
    sections = evidence["levels"]
    changes = levels.changes(run["records"])
    n_actions = run["outcome"].actions_used
    auto = sum(1 for a in actions_of(run["records"]) if a.get("auto_reset_frame") is not None)
    steps = {k: v["n_steps"] for k, v in sections.items()}
    check(sorted(sections) == ["1", "2"] and sum(steps.values()) == n_actions - len(changes) + auto
          and [c["step"] for c in changes] == [3, 56],
          f"two levels' evidence; the {len(changes)} level-change actions (steps 3 and 56) are in neither; "
          f"steps per level {steps} (+{auto} harness reset)")
    text = evidence["text"]
    check("FRAME EVIDENCE for v0, Level 1" in text and "FRAME EVIDENCE for v0, Level 2" in text
          and text.index("Level 1 (") < text.index("Level 2 (") and "level cleared at step 3" in sections["1"]["text"]
          and "level cleared" not in sections["2"]["text"],
          "the text: Level 1's section, then Level 2's; Level 1's says \"level cleared at step 3\"")
    l1_steps = {row["step"] for row in _per_step(sections["1"])}
    check(not l1_steps & {3, 56} and {57, 58, 59} <= l1_steps,
          "Level 1's evidence after the restart at Level 1 holds its later actions, not the level changes")
    digest = report["episodes"][0]
    check(digest["levels_completed"] == 1 and digest["highest_level"] == 2 and digest["level1_score"] == 1.0
          and digest["levels_after_level1"] == 0 and digest["level_changes"][0] == "step 3: Level 1 cleared, Level 2 started"
          and list(digest)[-1] == "final_notes" and digest["per_level"]["2"]["game_overs"] == 1,
          "the episode digest: levels completed, highest level, each level change, per-level counts, notes last")
    first_turn = [r for r in run["records"] if r.get("type") != "tool_call"] + [
        next(r for r in run["records"] if r.get("type") == "tool_call")]
    effects = analyze_mod.action_effects([dict(run["row"], records=first_turn)])["ACTION6"]["effects"]
    kinds = {e["effect"]: e["share"] for e in effects}
    check(report["summary"]["levels_completed_mean"] == 1.0 and kinds.get("level change") == 0.33
          and "other change" not in kinds,
          f"the summary has the levels; action effects count the clearing click as a level change, not a screen "
          f"change ({effects})")

    cfg = load(CONFIG, "vc33")  # the run's budget (the forced clear's is shorter)
    system, user = (m["content"] for m in meta_messages(report, build_v0(cfg["v0_drop_prompts"], cfg["v0_task"]), cfg))
    old = load("config_evolve_18.yaml", "vc33")
    old_system = meta_messages(report, build_v0(old["v0_drop_prompts"]), old)[0]["content"]
    check("on Level 1 and the levels after it of an ARC-AGI-3 game" in system and LEVELS_TEXT in system
          and "tokens / 3000000, model calls /\n500 and actions / 500" in system and "400 actions\nper episode" in system,
          "Meta prompt: the scope, the PAST LEVEL 1 paragraph, the cost scale and the 400-action budget")
    check("on Level 1 of an ARC-AGI-3 game" in old_system and LEVELS_TEXT not in old_system
          and "tokens / 1200000" in old_system, "Meta prompt under #18's config: unchanged")
    check("FRAME EVIDENCE for v0, Level 2" in user and "level_changes" in user,
          "the Meta input holds both levels' evidence and the level changes")

    harness = build_v0(cfg["v0_drop_prompts"], cfg["v0_task"])
    result = replay(run["records"], harness, cfg)
    check(result.turns == sum(1 for r in run["records"] if r.get("type") == "tool_call")
          and all(result.reproduced) and result.first_divergence is None,
          f"Validate's replay of the episode goes past both level changes: {result.n_reproduced}/{result.turns} "
          f"turns reproduced")
    acts = actions_of(run["records"])
    prefix = [(a["action"], a.get("args") or {}) for a in acts[:40]]
    api = api_at_state(prefix, cfg, seed=1)
    check(frame_hash(api.grid) == acts[39]["next_frame_hash"] and api.levels_completed == 1,
          "a state restored 40 actions in (on Level 2) lands on the recorded frame")


def archive_checks() -> None:
    """Smoke job 76548 found the archive kept only #18's episode fields, so
    Analyze and the measures (which read archive.json) never saw the levels.
    Here the same forced clear goes through the real loop and archive."""
    print("the levels reach archive.json, Analyze and the measures through the real loop (#23)")
    from evolve import loop

    cfg = load(CONFIG, "vc33")
    cfg["seeds"], cfg["parallel_episodes"], cfg["episodes_per_round"] = [1], 1, 1
    cfg["budget"] |= {"max_actions": 59, "wall_clock_s": 600}
    script = list(WIN["vc33"]) + [DEAD] * 51 + [0, 0, DEAD] + [DEAD] * 3
    root = tempfile.mkdtemp(prefix="t23_loop_")
    archive = loop.run(cfg, loop.Paths(root, title="t23"), 0, lambda _s: ScriptedPlayer(list(script), per_turn=3),
                       None, log=lambda _m: None)
    entry = archive["versions"][0]
    episode = entry["episodes"][0]
    check(all(k in episode for k in loop.LEVEL_FIELDS) and episode["levels_completed"] == 1
          and episode["per_level"]["2"]["game_overs"] == 1 and entry["levels_completed_mean"] == 1.0,
          f"archive.json's episode keeps the level fields ({sorted(set(loop.LEVEL_FIELDS) & set(episode))})")
    report = analyze_mod.analyze(build_v0(cfg["v0_drop_prompts"], cfg["v0_task"]), entry, archive["versions"],
                                 game=cfg["game"], disclose=parts_disclosed(cfg))
    check(sorted(report["frame_evidence"].get("levels") or {}) == ["1", "2"]
          and report["episodes"][0].get("levels_completed") == 1,
          "Analyze from the archive entry: the frame evidence per level and the digest's levels")
    measures.refresh(archive, root, cfg)
    check((entry.get("efficiency") or {}).get("levels", {}).get("levels_cleared") == 1,
          "the measures from the archive entry: efficiency.levels")
    unscored = {k: v for k, v in episode.items() if k not in ("level1_score", "levels_after_level1")}
    check(loop.level_fields(unscored) == {} and loop.level_fields(episode)["per_level"] == episode["per_level"],
          "an episode not scored past Level 1 (every other config) keeps #18's archive fields only")
    shutil.rmtree(root, ignore_errors=True)


def remeasure_checks() -> None:
    print("a replay of the parent put into the run (#23)")
    from evolve import loop, remeasure
    from evolve.checkpoint import Checkpoint, read_json, write_json_atomic
    from evolve.score import gate

    run_cfg, replay_cfg = load(CONFIG), load("config_remeasure_23.yaml")
    check({k for k in run_cfg.keys() | replay_cfg.keys() if run_cfg.get(k) != replay_cfg.get(k)} == {"control"}
          and replay_cfg["control"]["seeds"] == run_cfg["seeds"]
          and replay_cfg["control"]["harnesses"] == {"ft09": "runs/ft09-v8/harnesses/v1"},
          "config_remeasure_23.yaml = the run's config but `control`: v1 of ft09 on the run's own seeds")

    cfg = load(CONFIG, "vc33")
    cfg["seeds"], cfg["parallel_episodes"], cfg["episodes_per_round"] = [1], 1, 1
    cfg["budget"] |= {"max_actions": 30, "wall_clock_s": 600}
    top = tempfile.mkdtemp(prefix="t23_remeasure_")
    root, out = os.path.join(top, "run"), os.path.join(top, "replay")
    quiet = lambda _m: None  # noqa: E731
    paths = loop.Paths(root, title="t23")
    loop.run(cfg, paths, 0, lambda _s: ScriptedPlayer([DEAD] * 40, per_turn=3), None, log=quiet)
    cfg["control"] = {"seeds": [1], "root": out, "harnesses": {"vc33": os.path.join(root, "harnesses", "v0")}}
    replay_root = os.path.join(out, "vc33")
    ckpt = Checkpoint(replay_root, cfg, log=quiet)
    final_check.run_control(final_check.control_cfg(cfg), out,
                            lambda _s: ScriptedPlayer(list(WIN["vc33"]) + [DEAD] * 40, per_turn=3), quiet, ckpt)

    def refused(why: str, version: str = "v0", **changed: Any) -> None:
        saved = open(paths.archive, "rb").read()
        try:
            remeasure.apply(cfg | changed, root, replay_root, version)
            text = None
        except remeasure.NotUsable as error:
            text = str(error)
        check(text is not None and open(paths.archive, "rb").read() == saved
              and not os.path.exists(os.path.join(root, remeasure.BACKUP)), f"refused, nothing written: {why} ({text})")

    refused("the replay is not finished")
    ckpt.finish("finished", "test")
    refused("the run plays other seeds", seeds=[1, 2])
    refused("a version the run does not have", version="v9")
    manifest = os.path.join(replay_root, "manifest.json")
    good = read_json(manifest)
    write_json_atomic(manifest, good | {"harness_version": "v3"})
    refused("the replay played another version")
    write_json_atomic(manifest, good)
    episodes_path = os.path.join(replay_root, "reports", "round_0", "episodes.json")
    rows = read_json(episodes_path)
    write_json_atomic(episodes_path, [r | {"player_model": "another-model"} for r in rows])
    refused("the replay used another model")
    write_json_atomic(episodes_path, rows)

    old = loop.load_archive(paths, cfg)
    old["rounds"].append({"round": 1, "parent_before": "v0", "child": "v1", "decision": "accepted", "parent_after": "v1"})
    loop.save_archive(paths, old)
    said = remeasure.apply(cfg, root, replay_root, "v0")
    check("no longer v0" in said and "remeasured" not in loop.load_archive(paths, cfg)["versions"][0],
          f"another version is the parent by now: nothing changes ({said})")
    old["rounds"].pop()
    loop.save_archive(paths, old)

    before = old["versions"][0]
    remeasure.apply(cfg, root, replay_root, "v0", "test")
    archive = loop.load_archive(paths, cfg)
    entry = archive["versions"][0]
    fresh = summarise(rows)
    check(all(entry[k] == fresh[k] for k in fresh) and entry["n_clears"] == 1 and before["n_clears"] == 0
          and entry["episodes"][0]["trajectory"] == rows[0]["trajectory"],
          f"progress {before['score_mean']} -> {entry['score_mean']}, cost {before['cost_mean']} -> "
          f"{entry['cost_mean']}, clears, episodes: all from the replay")
    kept = entry["remeasured"]["before"]
    check(all(kept[k] == before[k] for k in ("score_mean", "cost_mean", "gate_mean", "gate_worst", "episodes"))
          and all(entry[k] == before[k] for k in ("version", "round", "harness_path", "gate", "accepted"))
          and read_json(os.path.join(root, remeasure.BACKUP))["versions"][0] == before
          and archive["rounds"] == old["rounds"],
          "the old evaluation is kept in the entry and the old archive beside it; its gate and the rounds are as before")
    child = {k: before[k] for k in ("score_mean", "cost_mean", "gate_mean", "gate_worst")}
    child["cost_mean"] = round(before["cost_mean"] + 0.01, 4)
    check(gate(child, before, cfg)["rule"] != gate(child, entry, cfg)["rule"],
          "a child is gated against the new values (a tie with the old v0 is a clear loss to the new one)")
    saved = open(paths.archive, "rb").read()
    check("nothing to do" in remeasure.apply(cfg, root, replay_root, "v0") and open(paths.archive, "rb").read() == saved,
          "a second call changes nothing")
    report = analyze_mod.analyze(build_v0(cfg["v0_drop_prompts"], cfg["v0_task"]), entry, archive["versions"],
                                 game=cfg["game"], disclose=parts_disclosed(cfg))
    check(report["episodes"][0].get("levels_completed") == 1, "Analyze reads the replay's episodes")
    shutil.rmtree(top, ignore_errors=True)


def round0_guard_checks() -> None:
    """The issue: if round 0 has episodes near the time limit, stop and ask
    the owner before round 1. A round 0 whose only episode is ended by a
    (shortened) time limit must pause the run before round 1."""
    print("round 0 near the time limit pauses the run before round 1 (#23)")
    from evolve import loop
    from evolve.checkpoint import Checkpoint, StopRun

    cfg = load(CONFIG, "vc33")
    cfg["seeds"], cfg["parallel_episodes"], cfg["episodes_per_round"] = [1], 1, 1
    cfg["budget"]["wall_clock_s"] = 0.3
    root = tempfile.mkdtemp(prefix="t23_guard_")
    ckpt = Checkpoint(root, cfg, log=lambda _m: None)
    old = os.environ.pop("EVO_ROUND0_OK", None)
    try:
        loop.run(cfg, loop.Paths(root, title="t23"), 1, lambda _s: ScriptedPlayer([DEAD] * 500, per_turn=6), None,
                 log=lambda _m: None, ckpt=ckpt)
        reason = None
    except StopRun as stop:
        reason = stop.reason
    finally:
        if old is not None:
            os.environ["EVO_ROUND0_OK"] = old
    archive = loop.load_archive(loop.Paths(root, title="t23"), cfg)
    check(reason is not None and "near the per-episode time limit" in reason and "EVO_ROUND0_OK=1" in reason
          and [r["round"] for r in archive["rounds"]] == [0] and ckpt.state["round"] == 0,
          f"round 0's episode ended by the time limit: the run stops before round 1 ({reason})")
    near = levels.near_time_limit([{"seed": 1, "wall_time_s": 10560, "end_reason": "budget_actions"},
                                   {"seed": 2, "wall_time_s": 10559, "end_reason": "budget_actions"},
                                   {"seed": 3, "wall_time_s": 60, "end_reason": "budget_wall_clock"}], load(CONFIG))
    check([line.split(":")[0] for line in near] == ["seed 1", "seed 3"],
          "near = at least 80 % of 13,200 s (10,560 s), or ended by the limit")
    shutil.rmtree(root, ignore_errors=True)


def _per_step(section: dict[str, Any]) -> list[dict[str, Any]]:
    import csv

    rows = []
    for path in section["per_step_files"]:
        with open(path, encoding="utf-8") as handle:
            rows += [{"step": int(r["step"])} for r in csv.DictReader(handle)]
    return rows


# ---------------------------------------------------------------------------
# 5. the fact-check
# ---------------------------------------------------------------------------


class _NoModel:
    def complete(self, *_a: Any, **_k: Any) -> Any:
        raise AssertionError("no model call expected")


def factcheck_checks(runs: dict[str, dict[str, Any]]) -> None:
    print("fact-check: the ground truth is Level 1's; a later-level claim is unverifiable (#23)")
    cfg = runs["vc33"]["cfg"]
    checker = FactChecker(cfg, _NoModel(), [])
    claim = {"edit": "e1", "kind": "colour_role", "colour": "lime", "role": "player"}
    checker.extraction = {"by_edit": {"e1": [
        dict(claim, quote="On Level 2 the lime block is the player", level=2),
        dict(claim, quote="in later levels lime is the player", level=None),
        dict(claim, quote="lime is the player", level="later"),
        dict(claim, quote="lime is the player", level=None),
    ]}, "tokens_in": 0, "tokens_out": 0, "calls": 0}
    edit = {"id": "e1", "op": "add", "target": "prompt", "name": "notes", "content": "x"}
    result = checker.check(edit, build_v0(), [])
    labels = [(c["label"], c["later_level"]) for c in result["claims"]]
    check([lab for lab, _ in labels[:3]] == ["unverifiable"] * 3 and all(later for _, later in labels[:3])
          and labels[3][1] is None and "later level" not in result["claims"][3]["evidence"]
          and all("ground truth covers Level 1 only" in c["evidence"] for c in result["claims"][:3]),
          f"Level 2 / \"later levels\" / level \"later\": unverifiable, not checked; no level: checked against "
          f"Level 1 ({labels})")
    check(claim_level({"quote": "Level 10 has two buttons"}) and not claim_level({"quote": "Level 1 has a bar"})
          and not claim_level({"quote": "the level clears when"}), "claim_level reads the quote's own words")
    check(LEVEL_FIELD in extract_messages([{"id": "e1", "op": "add", "target": "prompt", "content": "x"}], True)[0]["content"]
          and LEVEL_FIELD not in extract_messages([{"id": "e1", "op": "add", "target": "prompt", "content": "x"}])[0]["content"],
          "the extractor is asked for each claim's level only under #23")


# ---------------------------------------------------------------------------
# 6. measures
# ---------------------------------------------------------------------------


def _ep(seed: int, levels_done: int, clears: list[int], tokens: int, actions: int,
        per: dict[str, dict[str, Any]], end: str = "budget_actions") -> dict[str, Any]:
    return {"seed": seed, "episode": seed, "score": (1.0 if clears else 0.5) + max(0, levels_done - 1),
            "level1_score": 1.0 if clears else 0.5, "levels_after_level1": max(0, levels_done - 1),
            "solved": bool(clears), "steps_to_clear": clears[0] if clears else None, "actions_used": actions,
            "tokens_in": tokens, "tokens_out": 0, "levels_completed": levels_done, "highest_level": levels_done + 1,
            "per_level": per, "human_baselines": [7, 18, 44], "end_reason": end, "game_overs": 0, "wall_time_s": 10.0}


def measures_checks() -> None:
    print("measures per level, Level 1 only, per-level efficiency, blocks of five rounds (#23)")
    eps = [
        _ep(1, 2, [7, 30], 600, 500, {"1": {"first_action": 1, "actions": 7, "tokens": 100, "turns": 2,
                                           "game_overs": 0, "resets": 0, "cleared_at": 7},
                                     "2": {"first_action": 8, "actions": 23, "tokens": 200, "turns": 4,
                                           "game_overs": 1, "resets": 0, "cleared_at": 30},
                                     "3": {"first_action": 31, "actions": 470, "tokens": 300, "turns": 9,
                                           "game_overs": 2, "resets": 0, "cleared_at": None}}),
        _ep(2, 1, [250], 400, 500, {"1": {"first_action": 1, "actions": 250, "tokens": 300, "turns": 5,
                                         "game_overs": 0, "resets": 0, "cleared_at": 250},
                                   "2": {"first_action": 251, "actions": 250, "tokens": 100, "turns": 3,
                                         "game_overs": 0, "resets": 0, "cleared_at": None}}),
        _ep(3, 0, [], 1000, 500, {"1": {"first_action": 1, "actions": 500, "tokens": 1000, "turns": 9,
                                       "game_overs": 3, "resets": 1, "cleared_at": None}}),
    ]
    lv = measures.efficiency(eps)["levels"]
    check(lv["levels_cleared"] == 3 and lv["tokens_per_level_cleared"] == round(2000 / 3)
          and lv["levels_completed"] == [2, 1, 0] and lv["highest_level"] == [3, 2, 1],
          "levels completed and highest level per episode; tokens per level cleared = 2000 / 3")
    check(lv["level1"] == {"clears": 2, "clear_rate": round(2 / 3, 4), "tokens_per_clear": 1000,
                           "clear_actions": [7, 250], "clears_after_action_200": 1},
          "Level 1 only: 2 clears, tokens per clear 1000, at actions 7 and 250; 1 clear after action 200")
    l2 = lv["per_level"]["2"]
    check(l2["episodes_reached"] == 2 and l2["clears"] == 1 and l2["actions"] == 273 and l2["tokens"] == 300
          and l2["game_overs"] == 1 and l2["actions_to_clear"] == [23] and lv["per_level"]["3"]["game_overs"] == 2,
          "per level: episodes that reached it, clears, actions, tokens, game overs, actions to the clear")
    check(lv["per_level"]["1"]["efficiency"] == [1.0, round((7 / 250) ** 2, 4), 0.0]
          and l2["efficiency"] == [round((18 / 23) ** 2, 4), 0.0] and lv["per_level"]["1"]["human_baseline"] == 7,
          "per-level efficiency min(1, human / agent)^2, 0 when not cleared, human baselines from the SDK")
    check(lv["end_reasons"] == {"budget_actions": 3}, "how each episode ended")
    blocks = measures.block_bounds(load(CONFIG), 15)
    check(blocks == [(1, 5), (6, 10), (11, 15)]
          and measures.block_bounds(dict(load(CONFIG), snapshots=[5, 10, 15, 20]), 20)
          == [(1, 5), (6, 10), (11, 15), (16, 20)]
          and measures.block_bounds(load("config_evolve_18.yaml"), 10) == [(1, 5), (6, 10)],
          "blocks of five rounds: 1-5, 6-10, 11-15 (16-20 with 20 rounds; #18's stay 1-5, 6-10)")


# ---------------------------------------------------------------------------
# 7. the final check and the control
# ---------------------------------------------------------------------------


def _tree_hash(path: str) -> str:
    digest = hashlib.sha1()
    for base, _dirs, files in sorted(os.walk(path)):
        for name in sorted(files):
            full = os.path.join(base, name)
            digest.update(os.path.relpath(full, path).replace(os.sep, "/").encode())
            with open(full, "rb") as handle:
                digest.update(handle.read().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def final_check_checks(runs: dict[str, dict[str, Any]]) -> None:
    print("the final check's five labels and the control (#23)")
    cfg = load(CONFIG, "vc33")
    archive = {"snapshots": {f"best@r{s}": {"version": v} for s, v in ((5, "v3"), (10, "v3"), (15, "v12"),
                                                                     (20, "v18"))}}
    plan = final_check.plan(archive, final_check.settings(cfg)["labels"])
    check([(p["label"], p["version"], p["same_as"]) for p in plan]
          == [("v0", "v0", None), ("best@r5", "v3", None), ("best@r10", "v3", "best@r5"),
              ("best@r15", "v12", None)],
          "final check (15 rounds): v0, best@r5, best@r10, best@r15; a repeated version is not played again")
    line = final_check.result_lines("vc33", {"label": "control", "version": "issue18_vc33_v10"},
                                    [runs["vc33"]["row"]])[0]
    check(line["levels_completed"] == 1 and line["level1_score"] == 1.0 and line["highest_level"] == 2
          and line["level_clears"] == [{"level": 1, "step": 3}] and set(final_check.FIELDS) >= set(line) - {"same_as"},
          "a result line carries the Level-1 score, levels completed, highest level and each level's clear")
    control = final_check.control_settings(cfg)
    ccfg = final_check.control_cfg(cfg)
    check(control["seeds"] == ccfg["seeds"] == [6, 7, 8, 9, 10] and ccfg["budget"] == cfg["budget"]
          and ccfg["parallel_episodes"] == 5,
          "the control plays seeds 6-10 at this config's budget (400 moves, past Level 1)")
    want = {"ls20": "v0", "ft09": "v8", "vc33": "v10"}
    found = {}
    for game, path in control["harnesses"].items():
        harness = load_harness(os.path.basename(path), os.path.dirname(path))
        found[game] = harness.version
        original = os.path.join("runs", f"{game}-v6", "harnesses", want[game])
        if os.path.isdir(original):  # #18's run dir is on this machine, not on TC1
            check(_tree_hash(original) == _tree_hash(path), f"control {game}: {path} = #18's {original}, file for file")
    check(found == want, f"the control's harnesses are #18's final parents: {found}")
    check(TASK_LEVEL1 in load_harness("issue18_ls20_v0", "baselines").prompts["system"],
          "the control's ls20 v0 is #18's own (its Level-1 task sentence kept: the harness is held fixed)")


# ---------------------------------------------------------------------------
# 8. leaks
# ---------------------------------------------------------------------------


def leak_checks(runs: dict[str, dict[str, Any]]) -> None:
    print("leak test: the #23 texts and the Meta input of the forced-clear episodes (#23)")
    from evolve.smoke import player_text, split_leaks

    texts = {"PAST LEVEL 1 paragraph": LEVELS_TEXT, "Meta system template": META_SYSTEM,
             "task sentence": TASK_ALL_LEVELS, "extractor's level field": LEVEL_FIELD,
             "the reset rule (trajectory header only)": levels.RESET_RULE,
             "level-change texts": " ".join(levels.change_text(a, b, s) for a, b, s in
                                            ((0, 1, "NOT_FINISHED"), (1, 3, "NOT_FINISHED"), (6, 7, "WIN"), (2, 0, "")))}
    for game in GAMES:
        found = {name: leaks(game, text) for name, text in texts.items() if leaks(game, text)}
        check(not found, f"{game}: the #23 texts: none {found or ''}")
        cfg = load(CONFIG, game)
        v0 = build_v0(cfg["v0_drop_prompts"], cfg["v0_task"])
        v0_text = "\n".join([v0.render_system(6, True), *v0.prompts.values(), *v0.steps, *v0.skills.values()])
        check(leaks(game, v0_text) == [], f"{game}: #23's v0: none")
    for game, run in runs.items():
        report = report_for(run)
        cfg = run["cfg"]
        full = "\n\n".join(m["content"] for m in meta_messages(report, build_v0(cfg["v0_drop_prompts"], cfg["v0_task"]),
                                                               cfg))
        from evolve.analyze import load_episodes

        observed = "\n".join([player_text(load_episodes({"episodes": [run["row"]]})),
                              report["frame_evidence"]["text"]])
        ours, theirs = split_leaks(game, full, observed)
        check(not ours and SCORE_UNDISCLOSED in full and LEVELS_TEXT in full,
              f"{game}: the Meta input of a forced clear (both levels' evidence): nothing in the harness's own text "
              f"({len(theirs)} hit(s) only in the scripted clicks and their frame evidence)")
    check(set(GAMES) <= set(LEAK_PATTERNS), "all three games' notes are scanned")


def stream_checks() -> None:
    """ModelClient against a local server that plays one scripted answer per
    request; `sent` keeps the request bodies."""
    print("streamed replies:")
    text = "Move up.\u2028caf\u00e9\n```python\nact(1)\n```"
    usage = {"prompt_tokens": 41, "completion_tokens": 12, "total_tokens": 53}
    script: list[tuple[str, Any]] = []
    sent: list[dict[str, Any]] = []

    def chunks(finish: bool = True, counts: bool = True, pieces: str = text) -> list[Any]:
        out: list[Any] = [{"choices": [{"delta": {"role": "assistant", "content": ""}, "finish_reason": None}]}]
        out += [{"choices": [{"delta": {"content": c}, "finish_reason": None}]} for c in pieces]
        if finish:
            out.append({"choices": [{"delta": {}, "finish_reason": "stop"}]})
        if counts:
            out.append({"choices": [], "usage": usage})
        return out

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args: Any) -> None:
            pass

        def do_POST(self) -> None:
            sent.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            kind, data = script.pop(0)
            if kind in ("json", "http524"):
                body = (json.dumps(data) if kind == "json" else data).encode()
                self.send_response(200 if kind == "json" else 524)
                self.send_header("Content-Type", "application/json" if kind == "json" else "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            try:
                for item in data:
                    raw = b"data: " + json.dumps(item, ensure_ascii=False).encode() + b"\n\n"
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(raw), raw))
                    if kind == "slow":
                        time.sleep(0.05)
                if kind == "drop":  # the connection dies without the last chunk
                    self.close_connection = True
                    return
                done = b"data: [DONE]\n\n"
                self.wfile.write(b"%x\r\n%s\r\n0\r\n\r\n" % (len(done), done))
            except OSError:  # the client gave up on a slow stream
                self.close_connection = True

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.handle_error = lambda *args: None  # the client hanging up is part of the test
    threading.Thread(target=server.serve_forever, daemon=True).start()
    sleep, model_mod.time.sleep = time.sleep, lambda s: sleep(min(s, 0.05))  # no real back-off waits

    def client(**kw: Any) -> model_mod.ModelClient:
        script.clear()
        sent.clear()
        return model_mod.ModelClient(base_url=f"http://127.0.0.1:{server.server_port}/v1", model="m", api_key="k",
                                     thinking="off", seed=3, **kw)

    def error_of(c: model_mod.ModelClient) -> Exception | None:
        try:
            c.complete([{"role": "user", "content": "x"}])
        except (model_mod.ModelCallError, model_mod.AbortExperiment) as error:
            return error
        return None

    ask = [{"role": "user", "content": "x"}]
    try:
        c = client(max_tokens=1500)
        plain = {"choices": [{"message": {"content": text}, "finish_reason": "stop"}], "usage": usage}
        script += [("stream", chunks()), ("json", plain)]
        a, b = c.complete(ask), c.complete(ask)
        check(a.text == b.text == text and (a.tokens_in, a.tokens_out) == (b.tokens_in, b.tokens_out) == (41, 12)
              and a.raw_finish_reason == b.raw_finish_reason == "stop",
              "a streamed reply = the normal one: text (with U+2028 and an accent), token counts, finish reason")
        body = dict(sent[0])
        check(body.pop("stream") is True and body.pop("stream_options") == {"include_usage": True}
              and body == {"model": "m", "messages": ask, "temperature": 0.2, "top_p": 0.9, "max_tokens": 1500,
                           "seed": 3, "chat_template_kwargs": {"enable_thinking": False}},
              "the request is the same but for the two stream fields")

        for kind, data, label in (
            ("drop", chunks(finish=False, counts=False), "a connection dropped halfway"),
            ("stream", chunks(finish=False, counts=False), "a stream that ends without a finish reason"),
            ("stream", chunks(counts=False), "a stream without token counts"),
            ("stream", chunks()[:4] + [{"error": {"message": "engine died"}}], "an error sent inside the stream"),
            ("http524", "<!DOCTYPE html>", "HTTP 524"),
        ):
            c = client()
            script += [(kind, data), ("stream", chunks())]
            got = c.complete(ask)
            check(got.text == text and len(sent) == 2 and c.usage.transient_retries == 1 and c.usage.calls == 1
                  and c.usage.tokens_total == 53,
                  f"{label}: retried, the partial reply not used or counted")
            script += [(kind, data)] * 3
            failed = error_of(c)
            check(isinstance(failed, model_mod.ModelCallError) and len(sent) == 5 and c.usage.calls == 1,
                  f"{label}, three times: the call fails")

        c = client(request_timeout_s=1)                      # 2 s for the whole call
        script += [("slow", chunks(pieces="x" * 200))] * 3   # ~10 s each, a chunk every 0.05 s
        began = time.monotonic()
        failed = error_of(c)
        check(isinstance(failed, model_mod.ModelCallError) and "not finished within" in str(failed)
              and len(sent) == 1 and time.monotonic() - began < 5,
              "a stream that never pauses ends at 2 x the request timeout, all tries together")

        c = client(max_transient_retries=0)
        script += [("drop", chunks(finish=False, counts=False))] * 5
        errors = [error_of(c) for _ in range(5)]
        check(all(isinstance(e, model_mod.ModelCallError) for e in errors[:4])
              and isinstance(errors[4], model_mod.AbortExperiment), "5 failed calls in a row still stop the run")
        c = client()
        script += [("stream", [{"error": {"message": "insufficient quota"}}])]
        check(isinstance(error_of(c), model_mod.AbortExperiment) and len(sent) == 1,
              "a quota error inside the stream still stops the run at once")
    finally:
        model_mod.time.sleep = sleep
        server.shutdown()
        server.server_close()


class CellPlayer:
    """Replies with the given cells, one per turn; keeps the turn messages."""

    def __init__(self, cells: list[str]) -> None:
        self.cells, self.seen = cells, []

    def complete(self, messages: list[dict[str, str]], max_tokens: int | None = None) -> ModelResponse:
        cell = self.cells[min(len(self.seen), len(self.cells) - 1)]
        self.seen.append(messages[-1]["content"])
        return ModelResponse(f"```python\n{cell}\n```", tokens_in=1, tokens_out=1, latency_ms=1)


def restore_checks() -> None:
    print("[23] a replaced built-in tool is restored")
    box = Sandbox(preload={"grid": lambda: 7, "COLOURS": {8: "cyan"}})
    box.run("import numpy as np\nimport math\nfrom collections import Counter\nx = 3\n"
            "def f():\n    return grid() + x\nnotes = 'mine'")
    check(box.restore_tools() == [], "importing the preloaded modules and assigning notes replace nothing")
    cell = box.run("for name, grid in {'a': [1]}.items():\n    pass\ndel math\nnp = 1")
    broken = box.run("f()")
    check(cell.error is None and "'list' object is not callable" in (broken.error or ""),
          "without the restore the next cell fails as ft09 v4 did")
    check(box.restore_tools() == ["grid", "math", "np"], "the replaced and deleted names are reported")
    cell = box.run("print(f(), x, notes, name, math.floor(1.5), np.int8(2))")
    check(cell.stdout == "10 3 mine a 1 2\n" and box.restore_tools() == [],
          "the built-ins are back; the player's variables, function and notes are kept")

    root = tempfile.mkdtemp(prefix="tests23r_")
    try:
        cfg = load(CONFIG, "ft09")
        cfg["budget"] |= {"max_actions": 2, "wall_clock_s": 600}
        player = CellPlayer(["for name, grid in {'a': [1]}.items():\n    pass",
                             "print(grid_region(0, 0, 1, 1) is not None)\naction(6, 5, 5)",
                             "action(6, 5, 5)"])
        harness = load_harness("issue18_ft09_v8", "baselines")
        outcome = run_episode(env=make_env(cfg["game"], seed=1), client=player, harness=harness, round_index=0,
                              episode=1, seed=1, cfg=cfg, traj_root=root, frame_root=root, log=lambda _m: None)
        records = read_records(outcome.trajectory)
        turns = [r for r in records if r.get("type") == "tool_call"]
        check(turns[0].get("restored_tools") == ["grid"] and all("restored_tools" not in t for t in turns[1:]),
              "the turn's record names the replaced built-in, other records are unchanged")
        check(turns[1]["error"] is None and turns[1]["skill_calls"] == {"grid_region": 1}
              and turns[1]["stdout"].startswith("True"), "a skill that calls grid() works on the next turn")
        told = ["built-in `grid`" in m for m in player.seen]
        check(told == [False, True, False], "the player is told once, on the next turn")
        again = replay(records, harness, cfg)
        check(all(again.reproduced) and len(again.reproduced) == len(turns), "replay reproduces the episode")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    names = [n for n in sorted(os.listdir("baselines")) if os.path.isdir(os.path.join("baselines", n))]
    api = EpisodeAPI(make_env(cfg["game"], seed=1), 6, 10, None, action_record=True)
    touched = {n: build_sandbox(api, load_harness(n, "baselines"), 10.0)[0].restore_tools() for n in names}
    check(bool(names) and not any(touched.values()), f"no skill of the {len(names)} kept harnesses replaces a built-in")


def main() -> None:
    restore_checks()
    stream_checks()
    config_checks()
    runs = episode_checks()
    score_checks(runs)
    analyze_checks(runs)
    archive_checks()
    remeasure_checks()
    round0_guard_checks()
    factcheck_checks(runs)
    measures_checks()
    final_check_checks(runs)
    leak_checks(runs)
    for run in runs.values():
        shutil.rmtree(run["root"], ignore_errors=True)


if __name__ == "__main__":
    main()
    print("all #23 self-tests passed")
