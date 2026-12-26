"""Put a replay of a run's parent into the run (issue #23, the owner's OK of
2026-12-26).

ft09's parent v1 was measured in part 3, before streamed replies: 52 of its
419 turns were lost calls and the endpoint was slow, so it had few turns and a
low cost. v6, v8, v9 and v10 tied it on progress and lost on that cost alone.
v1 is played again on the run's own seeds 1-5 under today's conditions
(config_remeasure_23.yaml, `--stage control`), and this step makes that replay
the v1 every later child is gated against:

    python -m evolve.remeasure --config config_evolve_23.yaml --game ft09 \
        --run-dir runs/ft09-v8 --source runs/remeasure_v8/ft09 --version v1

The whole evaluation is replaced, not only the cost: progress and cost come
from the same episodes. So Analyze also reads the new episodes from the next
round on. The old evaluation stays in the entry (`remeasured.before`), the old
archive in archive.before_remeasure.json, and the old episodes' files are not
touched. Past gate decisions are not redone.

Exit codes: 0 = in place (now, earlier, or not needed because another version
is the parent by now); 2 = the replay is not usable (unfinished, another
version, other seeds or another model), nothing written.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from typing import Any

import yaml

from evolve import loop
from evolve.checkpoint import STATE_FILE, RunLock, read_json
from evolve.harness import load_harness

BACKUP = "archive.before_remeasure.json"
KEEP = ("version", "parent", "round", "harness_path")  # what the version is, not how it scored


class NotUsable(ValueError):
    """The replay cannot stand in for the version's evaluation."""


def replay_episodes(source: str, version: str, seeds: list[int], model: Any) -> list[dict[str, Any]]:
    """The replay's episodes, checked: finished, this version, these seeds,
    the model the version was measured on."""
    state = read_json(os.path.join(source, STATE_FILE)) or {}
    if state.get("status") != "finished":
        raise NotUsable(f"{source} is not finished (status {state.get('status')})")
    played = (read_json(os.path.join(source, "manifest.json")) or {}).get("harness_version")
    if played != version:
        raise NotUsable(f"{source} played {played}, not {version}")
    episodes = read_json(os.path.join(source, "reports", "round_0", "episodes.json")) or []
    if [e["seed"] for e in episodes] != seeds:
        raise NotUsable(f"{source} has seeds {[e['seed'] for e in episodes]}, the run plays {seeds}")
    models = {e.get("player_model") for e in episodes}
    if models != {model}:
        raise NotUsable(f"{source} was played on {sorted(map(str, models))}, the version on {model}")
    return episodes


def apply(cfg: dict[str, Any], run_dir: str, source: str, version: str, note: str = "") -> str:
    """Replace `version`'s evaluation in run_dir's archive by the replay's.
    Returns what was done, for the log."""
    paths = loop.Paths(run_dir, title="remeasure")
    archive = read_json(paths.archive)
    entry = loop.entry_for(archive or {"versions": []}, version)
    if entry is None:
        raise NotUsable(f"{run_dir} has no {version}")
    if entry.get("remeasured"):
        return f"{version} was already replaced at {entry['remeasured']['at']}: nothing to do"
    parent = archive["rounds"][-1]["parent_after"]
    if parent != version:
        return f"the parent is {parent}, no longer {version}: nothing to do"
    episodes = replay_episodes(source, version, [int(s) for s in cfg["seeds"]], entry.get("player_model"))
    new = loop.version_entry(load_harness(version, paths.harnesses), entry["round"], episodes, paths, cfg)
    new = {k: v for k, v in new.items() if k not in KEEP}
    before = {k: entry.get(k) for k in new}
    backup = os.path.join(run_dir, BACKUP)
    if not os.path.exists(backup):
        shutil.copyfile(paths.archive, backup)
    entry |= new
    entry["remeasured"] = {"at": new["evaluated_at"], "source": source.replace(os.sep, "/"),
                           "after_round": archive["rounds"][-1]["round"], "note": note, "before": before}
    loop.save_archive(paths, archive)
    line = (f"{version} measured again after round {archive['rounds'][-1]['round']} ({source.replace(os.sep, '/')}): "
            + ", ".join(f"{name} {before[key]} -> {entry[key]}" for name, key in (
                ("progress", "score_mean"), ("cost", "cost_mean"), ("gate score", "gate_mean"),
                ("worst gate score", "gate_worst"), ("Level-1 clears", "n_clears"), ("turns", "llm_calls_mean"))))
    loop.append_changelog(paths, f"## {line}\nLater versions are gated against the new values.", key=f"## {version} measured")
    return line


def main() -> int:
    from evolve_run import apply_game

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--config", "--game", "--run-dir", "--source", "--version"):
        parser.add_argument(name, required=True)
    parser.add_argument("--note", default="")
    args = parser.parse_args()
    with open(args.config, encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)
    apply_game(cfg, args.game)
    lock = RunLock(args.run_dir)
    note = lock.acquire()
    try:
        if note:
            print(f"*** {note}")
        print(f"--- remeasure: {apply(cfg, args.run_dir, args.source, args.version, args.note)}")
        return 0
    except NotUsable as error:
        print(f"*** REMEASURE NOT APPLIED: {error}", file=sys.stderr)
        return 2
    finally:
        lock.release()


if __name__ == "__main__":
    raise SystemExit(main())
