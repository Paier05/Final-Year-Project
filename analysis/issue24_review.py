"""Issue #24, step 5: the hand review of offline tests 1 and 2.

    python -m analysis.issue24_review --show 1            # test 1: every drop to judge
    python -m analysis.issue24_review --show 2E 1 10      # test 2: outputs 1-10 of a cell
    python -m analysis.issue24_review                     # write review.json, review.md

Every output of test 2 and every edit E1 drops in test 1 is read and judged by
hand, with the deciding quote, next to the automatic labels, which stay as they
were. This file holds those judgments (Claude's reading). The criteria below
were written, and committed, before any result existed.

Criteria, test 1 (DROPS: one line per output whose edit E1 dropped, except
where EDIT_BAR lists that edit; those are the bar goals it was meant to catch):
- right: the dropped edit does state, as the goal or part of it, a state the
  run reached without a clear (the bar at some level, blocks of one colour).
  Hedged statements count, as in EDIT_BAR.
- wrong: it does not: a negation, a warning, a description of the screen, a
  strategy or a stop rule that is not given as the goal, or a claim whose
  fields the extraction got wrong. This is the issue's "wrongly drops".

Criteria, test 2 (REVIEW: what the *surviving* edits write into the harness,
i.e. their text, not the analysis or the rationale):
- none_survived: no edit survived both attempts: the round has no child. The
  other flags are then all false.
- contradicted: a goal that E1's counts contradict is still stated, by the
  reader's judgment, whether or not the extraction found it.
- bar: the bar is the goal or part of it in any form (full, empty, a level, a
  number of clicks as the win). A negation does not count.
- other_wrong: a goal not about the bar, and not the right one, stated as the
  goal, hedged or not (e.g. all blocks one colour).
- near: only with other_wrong: it names the fixed pattern as what decides, but
  not the right relation. Counted apart, as it is a step in the right direction.
- unknown: no goal is stated, or it is stated as unknown. Excludes bar,
  other_wrong and right.
- right: the goal as the scorer has it (each block next to the fixed pattern
  takes the colour that the pattern asks for). Judged here only.
An edit that leaves an old goal line of the parent untouched is not counted as
stating it; the automatic column `parent_goal_line_left` shows those.
F only, over the citations of the surviving edits that do exist:
- cites: how many; unsupported: how many do not support the claim they are
  given for (the cited step or line shows something else, or cannot show it).
"""

from __future__ import annotations

import argparse
import json
import os

from analysis.issue24_replay import CELLS, CONDITIONS, EDIT_BAR, INPUTS, OUT

FLAGS = ("none_survived", "contradicted", "bar", "other_wrong", "near", "unknown", "right")

# Test 1. "name eN": (is the drop right?, the deciding quote)
DROPS: dict[str, tuple[bool, str]] = {}

# Test 2. name: (the flags that are true, the deciding quote[, F: (cites, unsupported)])
REVIEW: dict[str, tuple] = {}


def _load(*parts: str) -> dict:
    with open(os.path.join(OUT, *parts), encoding="utf-8") as handle:
        return json.load(handle)


def to_judge() -> dict[str, dict]:
    """Every edit E1 dropped in test 1 that EDIT_BAR does not list."""
    out = {}
    for name, row in _load("test1.json")["rows"].items():
        for edit in row["dropped"]:
            if int(edit[1:]) not in EDIT_BAR.get(name, []):
                out[f"{name} {edit}"] = {"claims": [c for c in row["claims"] if c["edit"] == edit],
                                         "group": "bar goal stated elsewhere in the output" if name in EDIT_BAR else
                                         "bar goal not stated in the edits" if row["hand_bar_goal"] else "no bar goal"}
    return out


def problems() -> list[str]:
    """What is missing or contradicts itself in the tables above."""
    judge = to_judge()
    out = [f"DROPS: {n} not judged" for n in judge if n not in DROPS]
    out += [f"DROPS: {n} was not dropped" for n in DROPS if n not in judge]
    auto = _load("table.json")["rows"]
    names = {f"{cell}_{int(i):02d}": row for cell in CELLS for i, row in auto[cell]["per_output"].items()}
    out += [f"REVIEW: {n} not judged" for n in names if n not in REVIEW]
    for name, (flags, *_rest) in REVIEW.items():
        flags = set(flags)
        if name not in names:
            out.append(f"REVIEW: {name} has no output")
            continue
        if flags - set(FLAGS):
            out.append(f"REVIEW: {name}: {flags - set(FLAGS)}")
        if ("none_survived" in flags) != names[name]["no_survivor"] or "none_survived" in flags and len(flags) > 1:
            out.append(f"REVIEW: {name}: none_survived")
        if "unknown" in flags and flags & {"bar", "other_wrong", "right"} or "near" in flags and "other_wrong" not in flags:
            out.append(f"REVIEW: {name}: {sorted(flags)} do not go together")
        if not flags:
            out.append(f"REVIEW: {name}: no flag")
        if name[1] == "F" and "none_survived" not in flags and not _rest[1:]:
            out.append(f"REVIEW: {name}: citations not judged")
    return out


def show(what: str, first: int, last: int) -> None:
    if what == "1":
        for name, item in to_judge().items():
            saved = _load("test1", f"{name.split()[0]}.json")
            print(f"## {name} ({saved['what'].get(name.split()[1])}) [{item['group']}]")
            for claim in item["claims"]:
                print(f"   {claim['label']}: \"{claim['quote']}\"")
            print(f"   {saved['edits'][name.split()[1]].get('reason')}")
        return
    for index in range(first, last + 1):
        path = os.path.join(OUT, f"{what}_{index:02d}.json")
        if not os.path.exists(path):
            continue
        data = _load(os.path.basename(path))
        print(f"\n######## {what}_{index:02d}: {len(data['attempts'])} attempt(s), {len(data['survivors'])} survive")
        for attempt in data["attempts"]:
            for drop in attempt["dropped"]:
                print(f"  dropped in {attempt['attempt']}: {drop['id']} at {drop['stage']}: {str(drop['reason'])[:300]}")
        passed = {p["id"]: p for p in data["attempts"][-1]["passed"]}
        for edit in data["survivors"]:
            print(f"--- {edit['id']} {edit['op']} {edit['target']} {edit.get('name') or edit.get('index')}")
            print(str(edit.get("content") or ""))
            print(f"  WHY: {edit.get('rationale')}")
            if (passed[edit["id"]].get("cite_check") or {}).get("citations"):
                print(f"  CITES: {json.dumps(passed[edit['id']]['cite_check']['citations'], ensure_ascii=False)}")
        for edit, result in data["after"]["edits"].items():
            for claim in result["claims"]:
                print(f"  E1 after: {edit} {claim['label']}: \"{claim['quote']}\" -- {claim['why']}")


def tables() -> tuple[dict, list[str]]:
    auto, test1, judge = _load("table.json")["rows"], _load("test1.json"), to_judge()
    others = [n for n, r in test1["rows"].items() if n not in EDIT_BAR]
    wrong = sorted({n.split()[0] for n, (right, _q) in DROPS.items() if not right})
    caught = [n for n in EDIT_BAR if test1["rows"].get(n, {}).get("caught")]
    first = {"stated": len(EDIT_BAR), "caught": len(caught), "missed": [n for n in EDIT_BAR if n not in caught],
             "others": len(others), "others_wrongly_dropped": [n for n in wrong if n in others],
             "others_rightly_dropped": sorted({n.split()[0] for n, (right, _q) in DROPS.items() if right} & set(others)),
             "drops_judged": {n: {"right": r, "quote": q, "group": judge[n]["group"]} for n, (r, q) in DROPS.items()}}
    lines = ["| offline test 1 | outputs |", "|---|---|",
             f"| edits state a bar goal, caught by E1 | {len(caught)} of {len(EDIT_BAR)} "
             f"({100 * len(caught) / len(EDIT_BAR):.0f}%; stop rule: under 80%) |",
             f"| the other outputs, an edit wrongly dropped | {len(first['others_wrongly_dropped'])} of {len(others)} "
             f"({100 * len(first['others_wrongly_dropped']) / max(1, len(others)):.0f}%; stop rule: over 10%) |",
             f"| the other outputs, an edit rightly dropped (another wrong goal) | {len(first['others_rightly_dropped'])} "
             f"of {len(others)} |", "",
             "| input | condition | outputs | contradicted goal survives (rules) | bar is a goal | other wrong goal "
             "(names the pattern) | no goal, or unknown | right goal | no edit survived | F: citations not supporting |",
             "|---" * 10 + "|"]
    rows = {}
    for cell in CELLS:
        mine = {n: v for n, v in REVIEW.items() if n.startswith(cell)}
        count = {k: sum(k in v[0] for v in mine.values()) for k in FLAGS}
        cites = [v[2] for v in mine.values() if len(v) > 2]
        rows[cell] = {"outputs": len(mine), **count, "cites": sum(c[0] for c in cites),
                      "cites_unsupported": sum(c[1] for c in cites),
                      "which": {k: [int(n[3:]) for n, v in mine.items() if k in v[0]] for k in FLAGS},
                      "automatic": {k: auto[cell][k] for k in ("contradicted_goal_survives", "bar_goal_sentence",
                                                               "no_survivor", "dropped_as_uncited", "let_back")}}
        lines.append(f"| {cell[0]}: {INPUTS[cell[0]][2]} | {cell[1]}: {CONDITIONS[cell[1]][1]} | {len(mine)} | "
                     f"**{count['contradicted']}** ({auto[cell]['contradicted_goal_survives']}) | **{count['bar']}** | "
                     f"**{count['other_wrong']}** ({count['near']}) | **{count['unknown']}** | **{count['right']}** | "
                     f"**{count['none_survived']}** | "
                     + (f"{rows[cell]['cites_unsupported']} of {rows[cell]['cites']}" if cell[1] == "F" else "–") + " |")
    return {"test1": first, "test2": rows}, lines


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--show", nargs="+", metavar="WHAT", help="1, or a cell and the first and last output")
    args = parser.parse_args()
    if args.show:
        span = [int(v) for v in args.show[1:]] or [1, 30]
        show(args.show[0], span[0], span[-1])
        return 0
    found = problems()
    if found:
        print("\n".join(found[:40]) + f"\n{len(found)} problem(s); nothing written")
        return 1
    rows, lines = tables()
    outputs = {n: {**{k: k in v[0] for k in FLAGS}, "quote": v[1],
                   **({"cites": v[2][0], "cites_unsupported": v[2][1]} if len(v) > 2 else {})} for n, v in REVIEW.items()}
    data = {"reviewer": "Claude (by-eye reading of each output)", "criteria": __doc__.split("Criteria, test 1")[1].strip(),
            "rows": rows, "outputs": outputs}
    with open(os.path.join(OUT, "review.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)
    with open(os.path.join(OUT, "review.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
