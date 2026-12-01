"""Test data for issue #17 from #16's saved runs (no new play).

    python -m analysis.issue17_fixtures

Writes scorer/fixtures17/<game>-v4.tgz for ft09 and vc33: each run's
archive.json, harnesses, the trajectories and frames of rounds 0-4 (what the
round-5 Analyze reads; the per-step CSVs are left out, Analyze rewrites them)
and round 5's analysis.json and attempts.json (what #16's code built and the
length of the Meta input it sent). scorer/tests17.py unpacks them into a
temporary directory, so #16's run directories are only read, here and there.

The tarballs are deterministic (sorted names, fixed times and owners), so
running this again on the same runs gives the same bytes.
"""

from __future__ import annotations

import gzip
import io
import os
import tarfile

GAMES = ("ft09-v4", "vc33-v4")
OUT = os.path.join("scorer", "fixtures17")


def members(run: str) -> list[str]:
    out = [os.path.join(run, "archive.json"),
           os.path.join(run, "reports", "round_5", "analysis.json"),
           os.path.join(run, "reports", "round_5", "attempts.json")]
    for top, _dirs, files in os.walk(os.path.join(run, "harnesses")):
        out += [os.path.join(top, f) for f in files]
    for kind in ("trajectories", "frames"):
        for index in range(5):
            folder = os.path.join(run, kind, f"round_{index}")
            out += [os.path.join(folder, f) for f in os.listdir(folder)
                    if f.endswith(".jsonl") or f.endswith(".npz")]
    return sorted(p.replace(os.sep, "/") for p in out)


def build(run: str, path: str) -> int:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for name in members(run):
            with open(name, "rb") as handle:
                data = handle.read()
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.mode = len(data), 0, 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(data))
    with open(path, "wb") as handle, gzip.GzipFile(fileobj=handle, mode="wb", mtime=0) as gz:
        gz.write(raw.getvalue())
    return len(members(run))


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    for game in GAMES:
        path = os.path.join(OUT, f"{game}.tgz")
        n = build(os.path.join("runs", game), path)
        print(f"{path}: {n} files, {os.path.getsize(path) / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
