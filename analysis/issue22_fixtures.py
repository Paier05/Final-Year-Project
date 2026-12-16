"""Test data for issue #22 from #20's saved run (no new play).

    python -m analysis.issue22_fixtures

Writes scorer/fixtures22/ft09-v6c.tgz: #20's ft09 run (runs/ft09-v6c), its
archive.json, harnesses, the trajectories and frames of rounds 0-5 (the
per-step CSVs are left out: Analyze rewrites them), and round 3's
analysis.json and attempts.json (what #20's code built for the round whose
input the replay test uses, and the length of the Meta input it sent).
scorer/tests22.py unpacks it into a temporary directory, so #20's run
directory is only read. Deterministic, as #17's fixtures
(analysis/issue17_fixtures.py, whose writer this reuses).

Also copies #16's final ft09 parent (runs/ft09-v4/harnesses/v4) to
baselines/issue16_ft09_v4: Run B's start harness (--start-harness), which
the cluster has no other copy of (runs/ is not uploaded).
"""

from __future__ import annotations

import os
import shutil

from analysis import issue17_fixtures

RUN = "runs/ft09-v6c"
OUT = os.path.join("scorer", "fixtures22")
START = ("runs/ft09-v4/harnesses/v4", "baselines/issue16_ft09_v4")


def members(run: str) -> list[str]:
    out = [os.path.join(run, "archive.json"),
           os.path.join(run, "reports", "round_3", "analysis.json"),
           os.path.join(run, "reports", "round_3", "attempts.json")]
    for top, _dirs, files in os.walk(os.path.join(run, "harnesses")):
        out += [os.path.join(top, f) for f in files]
    for kind in ("trajectories", "frames"):
        for index in range(6):
            folder = os.path.join(run, kind, f"round_{index}")
            out += [os.path.join(folder, f) for f in os.listdir(folder)
                    if f.endswith(".jsonl") or f.endswith(".npz")]
    return sorted(p.replace(os.sep, "/") for p in out)


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    issue17_fixtures.members = members  # the same deterministic writer, this run's files
    path = os.path.join(OUT, "ft09-v6c.tgz")
    n = issue17_fixtures.build(RUN, path)
    print(f"wrote {path}: {n} files, {os.path.getsize(path)} bytes")
    source, target = START
    if os.path.exists(target):
        shutil.rmtree(target)
    shutil.copytree(source, target)
    print(f"copied {source} -> {target}")


if __name__ == "__main__":
    main()
