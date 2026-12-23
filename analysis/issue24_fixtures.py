"""Test data for issue #24's offline tests (no new play).

    python -m analysis.issue24_fixtures

Writes scorer/fixtures24/replay.json.gz, what the replay job needs and the
cluster has no copy of (results/ and runs/ are not uploaded):

- "outputs": #22's 120 saved Meta LLM replies (results/issue22/replay), each
  with the fact-check labels #22 gave the claims in its edits' text
  ("today's fact-check" of offline test 1);
- "stores": the rejected edits each input's round had behind it, for the
  repeat check: #16's before round 5, #20's before round 3. "plain" is the
  run's own rejected_edits.jsonl up to there; "corrected" is the same,
  rebuilt with #24's E2 (the quoted false claims stored).

The run directories are only read. Deterministic.
"""

from __future__ import annotations

import glob
import gzip
import json
import os
import tempfile
from typing import Any

from evolve.harness import load_harness
from evolve.rejected import STORE_FILE, RejectedStore, sync

OUT = os.path.join("scorer", "fixtures24", "replay.json.gz")
RUNS = {"1": ("runs/ft09-v4", 5), "2": ("runs/ft09-v6c", 3)}


def outputs() -> dict[str, Any]:
    out = {}
    for path in sorted(glob.glob("results/issue22/replay/[12][CD]_*.json")):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        out[os.path.basename(path)[:-5]] = {
            **{k: data[k] for k in ("reply", "tokens_in", "tokens_out", "finish_reason")},
            "edit_claims": [c for c in data["labels"]["claims"] if c["item"].startswith("e") and "-why" not in c["item"]]}
    return out


def store(run: str, round_index: int) -> dict[str, list[dict[str, Any]]]:
    with open(os.path.join(run, STORE_FILE), encoding="utf-8") as handle:
        plain = [e for e in map(json.loads, handle) if e["round"] < round_index]
    with open(os.path.join(run, "archive.json"), encoding="utf-8") as handle:
        archive = json.load(handle)
    archive["rounds"] = [r for r in archive["rounds"] if r["round"] < round_index]
    rebuilt = {}
    for corrected in (False, True):
        made = RejectedStore(os.path.join(tempfile.mkdtemp(prefix="fix24_"), STORE_FILE))
        sync(made, run, archive, lambda name: load_harness(name, os.path.join(run, "harnesses")), corrected=corrected)
        rebuilt[corrected] = [e for e in made.entries if e["round"] < round_index]
    assert rebuilt[False] == plain, f"{run}: the store rebuilt without E2 is not the run's own"
    return {"plain": plain, "corrected": rebuilt[True]}


def main() -> None:
    data = {"outputs": outputs(), "stores": {k: store(run, r) for k, (run, r) in RUNS.items()}}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    text = json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8")
    with open(OUT, "wb") as handle, gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0) as zipped:
        zipped.write(text)
    print(f"wrote {OUT}: {len(data['outputs'])} outputs, {os.path.getsize(OUT)} bytes")
    for key, both in data["stores"].items():
        print(key, RUNS[key], len(both["plain"]), "rejected edits;", sum(1 for e in both["corrected"] if e.get("false_claims")),
              "with false claims:", [(e["id"], e["rejected_by"][:24], e.get("false_claims")) for e in both["corrected"]])


if __name__ == "__main__":
    main()
