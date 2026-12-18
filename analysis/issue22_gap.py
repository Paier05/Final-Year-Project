"""Issue #22: the claims-review gap, measured on the finished runs (no model call).

    python -m analysis.issue22_gap [--out results/issue22/gap]

D2c (evolve/fix_d.py) checks that a reply has a claims review and that the
claims it marks fix/delete are gone from the child. It does not check where
a quoted claim comes from. For every Meta call of every round of both runs
(reports/round_N/attempts.json, fix_d.calls), this script records:

- each quoted claim: is it in the parent harness (normalised whitespace,
  as D2c's own check), and there in the text under the D2a header
  ("Written by earlier Meta LLM rounds") or in seed-v0 text; if it is not in
  the parent, where it is found: another harness version of the run (e.g. a
  rejected child), else the section of the round's analysis input
  (reports/round_N/analysis.json: rejected_since_parent, episode_sections,
  ...), else "not found verbatim";
- coverage: the items under the D2a header (prompt keys, steps, skills, as
  fix_d.unverified lists them) and, per item, whether any claim quoted in
  that call lies in it. An item with no quoted claim was not reviewed. For
  prompts and steps also per line: a line is reviewed when a quoted claim
  lies in it or it lies in a quoted claim; the unreviewed lines that name a
  goal, a win or a clear are listed.

Diff lines in the input start with "+" / "-"; those prefixes are stripped
before searching, so a claim quoted from a diff is still found. Writes
<out>/gap.json (every claim) and <out>/gap.md (the tables).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from analysis.issue20_replay import load_cfg  # noqa: E402
from evolve import fix_d  # noqa: E402
from evolve.harness import Harness, load_harness  # noqa: E402

CONFIG = "config_evolve_22.yaml"
OUT = "results/issue22/gap"
RUNS = (("A", "runs/ft09-v7d"), ("B", "runs/ft09-v7d-from16v4"))
DIFF_PREFIX = re.compile(r"(^|\n)\s*[+-](?=\s)")
GOAL_LINE = re.compile(r"\b(goal|win|wins|won|clear|clears|cleared|complete[sd]?)\b", re.I)


def _norm(text: Any) -> str:
    return " ".join(DIFF_PREFIX.sub(r"\1", str(text or "")).split())


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def _items(parent: Harness, reference: Harness) -> list[tuple[str, str]]:
    """The parent's items under the D2a header, as (label, text)."""
    moved = fix_d.unverified(parent, reference)
    return ([(f'prompt "{k}"', parent.prompts[k]) for k in moved["prompts"]]
            + [(f"step {i}", parent.steps[i - 1]) for i in moved["steps"]]
            + [(f"skill {n}", parent.skills[n]) for n in moved["skills"]])


def _lines(label: str, raw: str, quotes: list[str]) -> dict[str, Any]:
    """Per-line coverage of a prompt or step item (skills: code, not lines of claims)."""
    if label.startswith("skill"):
        return {}
    lines = [line for line in (_norm(x) for x in raw.splitlines()) if line]
    missed = [line for line in lines if not any(q in line or line in q for q in quotes)]
    return {"lines": len(lines), "lines_reviewed": len(lines) - len(missed),
            "goal_lines_not_reviewed": [line for line in missed if GOAL_LINE.search(line)]}


def _source(quote: str, run_dir: str, parent: str, analysis: dict[str, Any]) -> str:
    """Where a claim that is not in the parent was found."""
    root = os.path.join(run_dir, "harnesses")
    for version in sorted(os.listdir(root), key=lambda v: int(v[1:])):
        if version != parent and any(quote in _norm(t) for t in fix_d.texts(load_harness(version, root))):
            return f"harness {version}"
    for key, value in analysis.items():
        if any(quote in _norm(s) for s in _strings(value)):
            return f"input: {key}"
    return "not found verbatim"


def one_round(run: str, run_dir: str, record: dict[str, Any], reference: Harness) -> list[dict[str, Any]]:
    number, parent_version = record["round"], record["parent_before"]
    reports = os.path.join(run_dir, "reports", f"round_{number}")
    with open(os.path.join(reports, "attempts.json"), encoding="utf-8") as handle:
        attempts = json.load(handle)
    with open(os.path.join(reports, "analysis.json"), encoding="utf-8") as handle:
        analysis = json.load(handle)
    parent = load_harness(parent_version, os.path.join(run_dir, "harnesses"))
    items = [(label, _norm(text)) for label, text in _items(parent, reference)]
    seed = [_norm(t) for t in fix_d.texts(reference)]
    whole = [_norm(t) for t in fix_d.texts(parent)]
    out = []
    for attempt in attempts:
        for call in (attempt.get("fix_d") or {}).get("calls", []):
            claims = []
            for item in call.get("items") or []:
                quote = _norm(item.get("claim"))
                in_items = [label for label, text in items if quote and quote in text]
                in_parent = bool(quote) and any(quote in t for t in whole)
                claims.append({
                    "claim": item.get("claim"), "decision": item.get("decision"), "fact": item.get("fact"),
                    "in_parent": in_parent,
                    "where": (in_items[0] if in_items else "seed-v0 text" if any(quote in t for t in seed)
                              else "parent (other)") if in_parent else _source(quote, run_dir, parent_version,
                                                                                 analysis),
                })
            reviewed = {c["where"] for c in claims if c["in_parent"]}
            quotes = [q for q in (_norm(c["claim"]) for c in claims) if q]
            out.append({
                "run": run, "round": number, "parent": parent_version, "attempt": attempt.get("attempt"),
                "call": call.get("call"), "present": call.get("present"), "claims": claims,
                "items": [{"item": label, "reviewed": label in reviewed, **_lines(label, raw, quotes)}
                          for (label, _), (_, raw) in zip(items, _items(parent, reference))],
            })
    return out


def tables(rows: list[dict[str, Any]]) -> str:
    lines = ["| Run | Round | Parent | Attempt.call | Claims quoted | In parent | Not in parent (where found) "
             "| Items under the D2a header | Items reviewed | Not reviewed | Prompt/step lines reviewed |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        outside = [c["where"] for c in r["claims"] if not c["in_parent"]]
        counts = {w: outside.count(w) for w in dict.fromkeys(outside)}
        missed = [i["item"] for i in r["items"] if not i["reviewed"]]
        lines.append(
            f"| {r['run']} | {r['round']} | {r['parent']} | {r['attempt']}.{r['call']} | {len(r['claims'])} "
            f"| {sum(c['in_parent'] for c in r['claims'])} "
            f"| {len(outside)}{' (' + '; '.join(f'{w} x{n}' for w, n in counts.items()) + ')' if outside else ''} "
            f"| {len(r['items'])} | {sum(i['reviewed'] for i in r['items'])} "
            f"| {', '.join(missed) if missed else '-'} "
            f"| {sum(i.get('lines_reviewed', 0) for i in r['items'])} / {sum(i.get('lines', 0) for i in r['items'])} |")
    total = [c for r in rows for c in r["claims"]]
    kinds = {kind: [i for r in rows for i in r["items"] if i["item"].startswith(kind)]
             for kind in ("prompt", "step", "skill")}
    lines += ["", f"All calls: {len(rows)}; claims quoted: {len(total)}; in the parent: "
                  f"{sum(c['in_parent'] for c in total)}; not in the parent: {sum(not c['in_parent'] for c in total)}.",
              "Items under the D2a header reviewed, over all calls: " + "; ".join(
                  f"{kind}s {sum(i['reviewed'] for i in items)} / {len(items)}" for kind, items in kinds.items()) + ".",
              "", "Claims not in the parent:", ""]
    for r in rows:
        for c in r["claims"]:
            if not c["in_parent"]:
                lines.append(f"- {r['run']} round {r['round']} ({r['attempt']}.{r['call']}), {c['decision']}, "
                             f"{c['where']}: \"{c['claim']}\"")
    lines += ["", "Lines under the D2a header that name a goal, a win or a clear, not quoted in the review:", ""]
    for r in rows:
        for i in r["items"]:
            for line in i.get("goal_lines_not_reviewed", []):
                lines.append(f"- {r['run']} round {r['round']} ({r['attempt']}.{r['call']}), {i['item']}: \"{line}\"")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", default=OUT)
    parser.add_argument("--config", default=CONFIG)
    args = parser.parse_args(argv)
    reference = fix_d.reference_v0(load_cfg(args.config))
    rows = []
    for run, run_dir in RUNS:
        with open(os.path.join(run_dir, "archive.json"), encoding="utf-8") as handle:
            rounds = json.load(handle)["rounds"]
        for record in rounds:
            if os.path.exists(os.path.join(run_dir, "reports", f"round_{record['round']}", "attempts.json")):
                rows += one_round(run, run_dir, record, reference)
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "gap.json"), "w", encoding="utf-8") as handle:
        json.dump(rows, handle, indent=1, ensure_ascii=False)
    text = tables(rows)
    with open(os.path.join(args.out, "gap.md"), "w", encoding="utf-8") as handle:
        handle.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
