"""Per-part progress of the issue #25 run, from local copies of its run dirs.

    python -m analysis.issue25_progress [runs/ls20-v10 runs/ft09-v10 runs/vc33-v10]

#23's progress table (analysis/issue23_progress.py) at the 14,400 s time
limit, and per round what is new in #25: edits by type, the compose check's
results, archive imports, the player's calls to composed skills, and at which
action the episodes that ended on the time limit stopped. Reads only; the
job's state comes from the cluster.
"""

from __future__ import annotations

import os
import sys

from analysis import issue23_progress as old

RUNS = ("runs/ls20-v10", "runs/ft09-v10", "runs/vc33-v10")


def fix_f_lines(root: str) -> list[str]:
    archive = old._read(os.path.join(root, "archive.json"), {"versions": [], "rounds": []})
    versions = {v["version"]: v for v in archive["versions"]}
    lines = ["", "| round | edits proposed | dropped | compose check (ok / weaker / unverifiable) | composed skills: the "
                 "player's calls | time-limit endings (at action) |", "|---|---|---|---|---|---|"]

    def counts(kinds: dict[str, int]) -> str:
        return ", ".join(f"{k} {n}" for k, n in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))) or "–"

    for row in archive["rounds"]:
        made = (row.get("measures") or {}).get("fix_f") or {}
        child = versions.get(row.get("child")) or {}
        checked = made.get("compose_check") or {}
        composed = ", ".join(f"`{n}` {sum(x['composed_calls'] for x in c['levels'].values())}"
                             for n, c in (child.get("composed") or {}).items())
        ends = [str(e["actions_used"]) for e in child.get("episodes") or [] if e["end_reason"] == "budget_wall_clock"]
        lines.append(f"| {row['round']} | {counts(made.get('edits_proposed_by_type') or {})} | "
                     f"{counts(made.get('edits_dropped_by_type') or {})} | "
                     f"{checked.get('passed', 0)} / {checked.get('dropped', 0)} / {checked.get('unverifiable', 0)} | "
                     f"{composed or '–'} | {len(ends)}{' (' + ', '.join(ends) + ')' if ends else ''} |")
    return lines


def main(argv: list[str]) -> int:
    old.TIME_LIMIT_S = 14400
    for root in argv or RUNS:
        print(old.summary(root).replace("13,200 s", "14,400 s"))
        print("\n".join(fix_f_lines(root)) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
