"""Per-part progress of the issue #23 run, from local copies of its run dirs.

    python -m analysis.issue23_progress [runs/ls20-v8 runs/ft09-v8 runs/vc33-v8]

Prints, per game, the parts of the per-part progress comment that come from
the run's own files: where the run is, each round's candidate and gate
decision, Level-1 clears and levels completed, how the episodes ended, the
longest episode against the 13,200 s time limit (the issue: report any
episode that hits it; stop before round 1 if round 0 comes near it), and the
wall time per round. The job's state and `seff` come from the cluster and are
added by hand. Reads only.
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from typing import Any

from evolve.checkpoint import LOCK_FILE

TIME_LIMIT_S = 13200
NEAR = 0.8  # "near the limit": at least 80 % of it


def _read(path: str, default: Any = None) -> Any:
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _episodes(root: str, round_index: int) -> list[dict[str, Any]]:
    return _read(os.path.join(root, "reports", f"round_{round_index}", "episodes.json"), [])


def summary(root: str) -> str:
    state = _read(os.path.join(root, "run_state.json"))
    archive = _read(os.path.join(root, "archive.json"), {"versions": [], "rounds": []})
    game = os.path.basename(os.path.normpath(root)).split("-")[0]
    if state is None:
        return f"### {game}\n{root}: no run_state.json"
    lock = os.path.exists(os.path.join(root, LOCK_FILE))
    lines = [
        f"### {game}",
        f"Status `{state['status']}`, round {state['round']}, stage `{state['stage']}` ({state['stage_status']}), "
        f"seeds done {state['seeds_done']}, parent `{state['parent_version']}`; models {state.get('models')}; "
        f"run time so far {float(state.get('time_used_s') or 0) / 3600:.2f} h over {len(state.get('segments') or [])} "
        f"part(s); lock {'PRESENT' if lock else 'gone'}.",
        "",
        "| round | version | decision | progress | Level-1 clears | levels completed | ends | tokens (player) | longest episode |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    versions = {v["version"]: v for v in archive["versions"]}
    rows = {r["round"]: r for r in archive["rounds"]}
    near = []
    played = sorted({int(d.split("_")[1]) for d in os.listdir(os.path.join(root, "reports"))
                     if d.startswith("round_")}) if os.path.isdir(os.path.join(root, "reports")) else []
    for index in played:
        eps = _episodes(root, index)
        if not eps:
            continue
        row = rows.get(index)
        version = eps[0]["version"]
        entry = versions.get(version) or {}
        ends = Counter(e["end_reason"] for e in eps)
        longest = max(eps, key=lambda e: float(e.get("wall_time_s") or 0))
        for e in eps:
            if float(e.get("wall_time_s") or 0) >= NEAR * TIME_LIMIT_S or e["end_reason"] == "budget_wall_clock":
                near.append(f"round {index} seed {e['seed']}: {e['wall_time_s']:.0f} s, end {e['end_reason']}")
        decision = (row or {}).get("decision") or ("(gate not yet)" if len(eps) == 5 else f"{len(eps)}/5 played")
        lines.append(
            f"| {index} | {version} | {decision} | {entry.get('score_mean', '—')} "
            f"| {sum(1 for e in eps if e.get('solved'))}/{len(eps)} "
            f"| {[e.get('levels_completed') for e in sorted(eps, key=lambda e: e['seed'])]} "
            f"| {', '.join(f'{k} {v}' for k, v in sorted(ends.items()))} "
            f"| {sum(int(e['tokens_in']) + int(e['tokens_out']) for e in eps):,} "
            f"| seed {longest['seed']}, {float(longest.get('wall_time_s') or 0) / 60:.0f} min, "
            f"{longest['actions_used']} actions |")
    lines.append("")
    lines.append("Episodes at >= 80 % of the 13,200 s time limit, or ended by it: " + ("; ".join(near) if near else "none"))
    clears = [(index, e["seed"], e.get("steps_to_clear")) for index in played for e in _episodes(root, index)
              if e.get("solved")]
    late = [c for c in clears if c[2] is not None and c[2] > 200]
    lines.append(f"Level-1 clears so far: {len(clears)}; after action 200 (#18's budget would have missed them): "
                 f"{len(late)}" + (f" ({', '.join(f'r{r} s{s} @{n}' for r, s, n in late)})" if late else ""))
    beyond = [(index, e["seed"], e.get("level_clears")) for index in played for e in _episodes(root, index)
              if int(e.get("levels_completed") or 0) >= 2]
    lines.append("Episodes past Level 2: " + (", ".join(f"r{r} s{s} {c}" for r, s, c in beyond) if beyond else "none"))
    return "\n".join(lines)


def main() -> None:
    roots = sys.argv[1:] or [os.path.join("runs", f"{g}-v8") for g in ("ls20", "ft09", "vc33")]
    print("\n\n".join(summary(root) for root in roots if os.path.isdir(root)))


if __name__ == "__main__":
    main()
