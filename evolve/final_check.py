"""Final check of an evolve run on new seeds (issue #18).

After round 10, v0, best@r5 and best@r10 of each game are played on seeds
6-10 (config `final_check`), with no evolution: no Analyze, no Propose, no
gate. The gate chose versions on seeds 1-5, so this shows whether the chosen
version suits the game or mainly those 5 seeds.

One game per process, as the run: `evolve_run.py --stage final_check --game G
--run-dir runs/G-v6`. Output under <out>/<game>/ (out = runs/final_check_v6):

    manifest.json        which version each label is, the seeds
    reports/round_i/     episodes.json of label i (i = 0, 1, 2 in label order)
    trajectories/, frames/, run_state.json, events.log
    results.jsonl        one line per episode of this game

and <out>/results.jsonl, all games merged (rewritten after every label, read
by scripts/plot_final_check.py). A line: game, version_label, version_id,
seed, score, cleared, actions, player_tokens (+ tokens in/out, the end
reason, the model, `same_as`).

A label whose version an earlier label already names (best@r10 = best@r5 when
nothing was accepted after round 5; best@r5 = v0) is not played again: its
lines copy the earlier label's episodes, with `same_as` set to that label.

The labels' episodes are checkpointed as the run's are (evolve/loop.evaluate
with a Checkpoint): "round" i of the state file is label i, an episode cut by
the end of a job is replayed on --resume, finished ones are kept.

Issue #23: the labels come from the config (v0, best@r5, best@r10, best@r15,
best@r20), and a line also carries the Level-1 score, the levels completed,
the highest level, each level's first clear and the game overs. The control
(config `control`, `evolve_run.py --stage control`) plays one fixed harness
per game, #18's final parent copied into baselines/, the same way: label
"control", one "round", output under <control root>/<game>/.
"""

from __future__ import annotations

import copy
import json
import os
import time
from typing import Any, Callable

from evolve.checkpoint import Checkpoint, read_json, write_json_atomic
from evolve.harness import load_harness
from scorer import short_name

LABELS = ("v0", "best@r5", "best@r10")
FIELDS = ("game", "version_label", "version_id", "seed", "score", "cleared", "actions", "player_tokens",
          "tokens_in", "tokens_out", "steps_to_clear", "end_reason", "player_model", "same_as",
          # #23: past Level 1
          "level1_score", "levels_completed", "highest_level", "level_clears", "game_overs", "wall_time_s")


def settings(cfg: dict[str, Any]) -> dict[str, Any]:
    fc = cfg.get("final_check") or {}
    return {"seeds": [int(s) for s in fc.get("seeds") or [6, 7, 8, 9, 10]],
            "labels": list(fc.get("labels") or LABELS),
            "root": fc.get("root") or os.path.join("runs", "final_check_v6")}


def check_cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    """The run's config with the final check's seeds, all played at once."""
    out = copy.deepcopy(cfg)
    seeds = settings(cfg)["seeds"]
    out["seeds"] = seeds
    out["episodes_per_round"] = len(seeds)
    out["parallel_episodes"] = len(seeds)
    return out


def plan(archive: dict[str, Any], labels: list[str]) -> list[dict[str, Any]]:
    """[{label, version, same_as}] from the run's archive. v0 is "v0"; best@rS
    is archive["snapshots"]["best@rS"]. A missing snapshot is an error: the
    run has not reached that round."""
    snaps = archive.get("snapshots") or {}
    out: list[dict[str, Any]] = []
    for label in labels:
        if label == "v0":
            version = "v0"
        elif label in snaps:
            version = snaps[label]["version"]
        else:
            raise ValueError(f"{label} is not in the run's archive.json snapshots "
                             f"(has {sorted(snaps)}): the run has not reached that round")
        same = next((p["label"] for p in out if p["version"] == version), None)
        out.append({"label": label, "version": version, "same_as": same})
    return out


def result_lines(game: str, item: dict[str, Any], episodes: list[dict[str, Any]],
                 same_as: str | None = None) -> list[dict[str, Any]]:
    lines = []
    for e in sorted(episodes, key=lambda e: e["seed"]):
        tokens_in, tokens_out = int(e.get("tokens_in") or 0), int(e.get("tokens_out") or 0)
        lines.append({
            "game": game, "version_label": item["label"], "version_id": item["version"], "seed": int(e["seed"]),
            "score": e["score"], "cleared": bool(e.get("solved")), "actions": int(e.get("actions_used") or 0),
            "player_tokens": tokens_in + tokens_out, "tokens_in": tokens_in, "tokens_out": tokens_out,
            "steps_to_clear": e.get("steps_to_clear"), "end_reason": e.get("end_reason"),
            "player_model": e.get("player_model"), "same_as": same_as,
            "level1_score": e.get("level1_score", e["score"]), "levels_completed": e.get("levels_completed"),
            "highest_level": e.get("highest_level"), "level_clears": e.get("level_clears"),
            "game_overs": e.get("game_overs"), "wall_time_s": e.get("wall_time_s"),
        })
    return lines


def write_lines(path: str, lines: list[dict[str, Any]]) -> None:
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        for line in lines:
            handle.write(json.dumps({k: line.get(k) for k in FIELDS}) + "\n")
    os.replace(tmp, path)


def read_lines(path: str) -> list[dict[str, Any]]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def merge(out_root: str) -> str:
    """<out>/results.jsonl from every game's own file. Each game's process
    calls this after writing its own file, so the last call sees every
    game's final lines (games never write each other's files)."""
    games = sorted(d for d in os.listdir(out_root) if os.path.isfile(os.path.join(out_root, d, "results.jsonl")))
    lines = [line for game in games for line in read_lines(os.path.join(out_root, game, "results.jsonl"))]
    path = os.path.join(out_root, "results.jsonl")
    write_lines(path, lines)
    return path


def control_settings(cfg: dict[str, Any]) -> dict[str, Any]:
    """#23: the control's seeds, output root and harness per game."""
    control = cfg.get("control") or {}
    if not control.get("harnesses"):
        raise ValueError("the config has no control.harnesses")
    return {"seeds": [int(s) for s in control.get("seeds") or [6, 7, 8, 9, 10]],
            "root": control.get("root") or os.path.join("runs", "control"),
            "harnesses": dict(control["harnesses"])}


def control_cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(cfg)
    seeds = control_settings(cfg)["seeds"]
    out["seeds"] = seeds
    out["episodes_per_round"] = len(seeds)
    out["parallel_episodes"] = len(seeds)
    return out


def run_control(cfg: dict[str, Any], out_root: str, player_factory: Callable[[int], Any],
                log: Callable[[str], None], ckpt: Checkpoint) -> list[dict[str, Any]]:
    """#23: play the game's control harness on the control seeds, no
    evolution. `cfg` is control_cfg(run config)."""
    from evolve import loop

    game = short_name(cfg["game"])
    source = os.path.normpath(control_settings(cfg)["harnesses"][game])
    harness = load_harness(os.path.basename(source), os.path.dirname(source))
    root = os.path.join(out_root, game)
    paths = loop.Paths(root, title="control")
    item = {"label": "control", "version": os.path.basename(source), "same_as": None}
    write_json_atomic(os.path.join(root, "manifest.json"), {
        "game": game, "game_id": cfg["game"], "harness": source.replace(os.sep, "/"),
        "harness_version": harness.version, "seeds": cfg["seeds"], "budget": cfg["budget"],
    })
    log(f"--- control of {game}: {source} (version {harness.version}); seeds {cfg['seeds']}")
    started = time.monotonic()
    episodes = loop.evaluate(harness, 0, cfg, paths, player_factory, log, ckpt)
    if not ckpt.stage_was_completed(0, "evaluate"):
        ckpt.stage_done(0, "evaluate", time.monotonic() - started)
    lines = result_lines(game, item, episodes)
    write_lines(os.path.join(root, "results.jsonl"), lines)
    merge(out_root)
    log(f"  control ({harness.version}): Level-1 clears {sum(1 for line in lines if line['cleared'])}/{len(lines)}, "
        f"levels completed {[line['levels_completed'] for line in lines]}")
    ckpt.position(0, "evaluate", "done", None, seeds_done=[])
    return lines


def run(cfg: dict[str, Any], run_dir: str, out_root: str, player_factory: Callable[[int], Any],
        log: Callable[[str], None], ckpt: Checkpoint) -> list[dict[str, Any]]:
    """Play every label of one game's run on the final-check seeds. `cfg` is
    check_cfg(run config)."""
    from evolve import loop

    game = short_name(cfg["game"])
    archive = read_json(os.path.join(run_dir, "archive.json"))
    if archive is None:
        raise ValueError(f"{run_dir} has no archive.json")
    items = plan(archive, settings(cfg)["labels"])
    root = os.path.join(out_root, game)
    paths = loop.Paths(root, title="final check")
    harness_root = os.path.join(run_dir, "harnesses")
    seen = {v["version"]: v.get("score_mean") for v in archive["versions"]}
    write_json_atomic(os.path.join(root, "manifest.json"), {
        "game": game, "game_id": cfg["game"], "run_dir": run_dir.replace(os.sep, "/"), "seeds": cfg["seeds"],
        "labels": [dict(item, round=i, score_mean_seeds_1_5=seen.get(item["version"])) for i, item in enumerate(items)],
    })
    log(f"--- final check of {game}: " + ", ".join(
        f"{i['label']} = {i['version']}" + (f" (same as {i['same_as']}, not played again)" if i["same_as"] else "")
        for i in items) + f"; seeds {cfg['seeds']}")
    lines: list[dict[str, Any]] = []
    by_label: dict[str, list[dict[str, Any]]] = {}
    for index, item in enumerate(items):
        if item["same_as"]:
            copied = [dict(line, version_label=item["label"], same_as=item["same_as"]) for line in by_label[item["same_as"]]]
            by_label[item["label"]] = copied
            lines += copied
            continue
        harness = load_harness(item["version"], harness_root)
        started = time.monotonic()
        episodes = loop.evaluate(harness, index, cfg, paths, player_factory, log, ckpt)
        if not ckpt.stage_was_completed(index, "evaluate"):
            ckpt.stage_done(index, "evaluate", time.monotonic() - started)
        by_label[item["label"]] = result_lines(game, item, episodes)
        lines += by_label[item["label"]]
        write_lines(os.path.join(root, "results.jsonl"), lines)
        merge(out_root)
        clears = sum(1 for line in by_label[item["label"]] if line["cleared"])
        log(f"  {item['label']} ({item['version']}): mean progress "
            f"{sum(line['score'] for line in by_label[item['label']]) / len(episodes):.3f}, clears {clears}/{len(episodes)}")
    write_lines(os.path.join(root, "results.jsonl"), lines)
    merge(out_root)
    ckpt.position(len(items) - 1, "evaluate", "done", None, seeds_done=[])
    return lines
