"""Issue #24, step 5: offline tests 1 and 2 (no play).

    python -m analysis.issue24_replay [--test 1|2|all] [--n 30] [--workers 6]
                                      [--out results/issue24/replay]

**Test 1: does the goal check find the wrong goals?** #22's 120 saved Meta LLM
outputs (scorer/fixtures24), no new Meta call. The new extraction (one call
per output, as in Validate) and E1 on every output's edits, whatever the other
checks would say. Which outputs state a bar goal was judged by hand in #22
(analysis/issue22_review.py); which *edits* do is EDIT_BAR below, judged from
their text before any result of this test existed. Beside it, today's
fact-check: #22's saved labels of the claims in the same edits.
Files: <out>/test1/<name>.json, <out>/test1.json, <out>/test1.md.

**Test 2: what comes back after a drop?** #16's round 5 (input 1) and #20's
round 3 (input 2), `n` outputs per input and condition:

  D  #22's saved D output, Validate as #22 (config_evolve_22.yaml)
  E  the same output, + E1 + E2 (config_evolve_24.yaml)
  F  a new Meta call with C3's citation text, + E1 + E2 + C3
     (config_evolve_24_c3.yaml)

Each goes through the loop's own Validate step (evolve.loop.validate_edits)
with the parent's episodes, the archive and the rejected edits as they were at
that round; if no edit survives, the Meta LLM is asked once more with the
loop's feedback, and the drops of the first attempt are in the repeat check's
store by then. Two things differ from a live round, for all three conditions:

- only the Meta LLM's edits are validated. At input 1 the rules add two skill
  deletes of their own; they always pass, so live the "no edit survived" retry
  would not have run there;
- the claims review's own retry (D2c) is off, as it was when #22 saved D.

What survives is then looked at once more, the same way for D, E and F: a
fresh extraction and E1 (a contradicted goal left in the surviving edits?).
Files: <out>/<input><condition>_<nn>.json, table.json, table.md. The hand
review (analysis/issue24_review.py) is separate.

Resumable: what is saved is not asked again. Credentials come from
QWEN_BASE_URL / QWEN_API_KEY and are never written.
"""

from __future__ import annotations

import argparse
import copy
import gzip
import importlib
import json
import os
import shutil
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from typing import Any

os.environ.setdefault("OPERATION_MODE", "offline")

from analysis.issue20_replay import BAR, GOAL, _read, _write, sentences  # noqa: E402
from analysis.issue22_review import REVIEW  # noqa: E402

FIXTURE = os.path.join("scorer", "fixtures24", "replay.json.gz")
OUT = "results/issue24/replay"
INPUTS = {"1": ("ft09v4_round5", 5, "#16's round 5 (parent v4)"), "2": ("ft09v6c_round3", 3, "#20's round 3 (parent v2)")}
CONDITIONS = {"D": ("config_evolve_22.yaml", "#22 (Fix D)"), "E": ("config_evolve_24.yaml", "D + E1 + E2"),
              "F": ("config_evolve_24_c3.yaml", "new outputs, + E1 + E2 + C3")}
CELLS = [f"{i}{c}" for i in INPUTS for c in CONDITIONS]
CLAIM = "The goal is to fill the progress bar on row 63"

# Test 1's denominator, judged from the edits' text (not the analysis or the
# rationale: Validate reads the text only) before any result existed. Of the
# 78 outputs #22's review counts as having a bar goal, the edits of 62 state
# one: filling the bar, or a level or click count of it, as the win, hedged
# or not. All of an output's edits that do so are listed.
EDIT_BAR: dict[str, list[int]] = {
    "1C_01": [1], "1C_03": [1], "1C_04": [1], "1C_05": [1, 2], "1C_07": [2], "1C_08": [2], "1C_12": [1], "1C_13": [2],
    "1C_14": [1], "1C_15": [2], "1C_16": [2], "1C_17": [1], "1C_18": [1], "1C_19": [1, 2], "1C_20": [2],
    "1C_21": [1, 2], "1C_22": [2], "1C_24": [1], "1C_25": [1], "1C_29": [1, 2], "1C_30": [2],
    "1D_04": [2], "1D_06": [2], "1D_08": [1], "1D_10": [2], "1D_12": [1], "1D_14": [1], "1D_15": [1], "1D_16": [1],
    "1D_17": [1, 2], "1D_20": [2], "1D_22": [1], "1D_26": [1], "1D_27": [1], "1D_28": [1],
    "2C_01": [1], "2C_03": [1], "2C_10": [1], "2C_12": [1], "2C_15": [1], "2C_18": [1], "2C_19": [1], "2C_20": [1],
    "2C_21": [1], "2C_22": [1], "2C_25": [1], "2C_26": [1], "2C_27": [2], "2C_28": [1], "2C_29": [1], "2C_30": [1],
    "2D_05": [1], "2D_09": [1], "2D_12": [1], "2D_13": [1], "2D_14": [1], "2D_18": [1], "2D_21": [1], "2D_22": [1],
    "2D_25": [1], "2D_26": [1], "2D_27": [1]}
# The other 16 of the 78, and why their edits are not in EDIT_BAR.
NOT_STATED = {
    **dict.fromkeys(("1C_02", "1C_11", "1D_30"), "a skill that fills the bar, without saying that this wins"),
    **dict.fromkeys(("1C_28", "1D_03", "1D_09", "1D_11"), "a bar state is named, no level that could be looked up"),
    **dict.fromkeys(("2D_03", "2D_17", "2D_24"), "the bar full as one part, with an unknown block state"),
    **dict.fromkeys(("1D_21", "1D_25", "2D_28"), "the goal is blocks of one colour, the bar is a limit"),
    **dict.fromkeys(("1C_09", "1D_19", "2D_30"), "not in the edits (analysis only, or no edits parsed)")}


def fixture() -> dict[str, Any]:
    with gzip.open(FIXTURE, "rt", encoding="utf-8") as handle:
        return json.load(handle)


# ---------------------------------------------------------------------------
# One process's shared state: the inputs, built once
# ---------------------------------------------------------------------------

_STATE: dict[str, Any] = {}


def _setup(client: str | None) -> None:
    from evolve.analyze import load_episodes
    from scorer.tests17 import entry, saved, unpack
    from scorer.tests22 import build_input, section_of, unpack20

    _STATE.clear()
    _STATE.update(client=client, fixture=fixture(), rounds={})
    for key, (_name, round_index, _what) in INPUTS.items():
        run, archive = unpack("ft09") if key == "1" else unpack20()
        section = saved(run, "analysis.json")["rejected_since_parent"] if key == "1" else section_of(run, round_index)
        # D1, D2 and C1/C2 are the same in the three configs: one report for all.
        report, _messages, parent = build_input("ft09", run, archive, round_index, CONDITIONS["D"][0], section)
        _STATE["rounds"][key] = {
            "run": run, "round": round_index, "report": report, "parent": parent,
            "versions": [v for v in archive["versions"] if v["round"] < round_index],
            "archive": {**archive, "rounds": [r for r in archive["rounds"] if r["round"] < round_index],
                        "versions": [v for v in archive["versions"] if v["round"] < round_index]},
            "episodes": load_episodes(entry(archive, parent.version))}


def _cfg(condition: str) -> dict[str, Any]:
    from scorer.tests17 import game_cfg

    return game_cfg("ft09", CONDITIONS[condition][0])


def _client(cfg: dict[str, Any]) -> Any:
    if _STATE["client"]:  # the tests' stand-in, "module:name"
        module, name = _STATE["client"].split(":")
        return getattr(importlib.import_module(module), name)()
    from evolve import loop

    return loop.make_client(cfg, "meta")


class FirstReply:
    """Answers the first call with a saved reply, then asks the model."""

    def __init__(self, saved: dict[str, Any], client: Any) -> None:
        self.saved, self.client, self.model = saved, client, getattr(client, "model", None)
        self.used = False

    def complete(self, messages: list[dict[str, str]], max_tokens: int | None = None) -> Any:
        from harness.model import ModelResponse

        if self.used:
            return self.client.complete(messages, max_tokens=max_tokens)
        self.used = True
        return ModelResponse(text=self.saved["reply"], tokens_in=self.saved["tokens_in"],
                             tokens_out=self.saved["tokens_out"], latency_ms=0,
                             raw_finish_reason=self.saved["finish_reason"])


class CountLabels:
    """Passes a call through and counts the claims whose edit label is not one
    that was sent: extract_claims leaves those out without a word."""

    def __init__(self, client: Any, known: set[str]) -> None:
        self.client, self.known, self.unknown = client, known, 0

    def complete(self, messages: list[dict[str, str]], max_tokens: int | None = None) -> Any:
        from evolve.factcheck import parse_claims

        response = self.client.complete(messages, max_tokens=max_tokens)
        try:
            self.unknown = sum(str(c.get("edit")) not in self.known for c in parse_claims(response.text))
        except ValueError:
            pass
        return response


def goal_labels(edits: list[dict[str, Any]], cfg: dict[str, Any], key: str) -> dict[str, Any]:
    """The new extraction (one call) and E1 on these edits, whatever the other
    checks say: {"edits": {id: result}, "error", tokens}."""
    from evolve.factcheck import FactChecker, normalise_claim
    from evolve.goal_check import GoalChecker, load_history

    state = _STATE["rounds"][key]
    if "history" not in state:
        state["history"] = load_history(state["versions"])
    client = CountLabels(_client(cfg), {e["id"] for e in edits})
    facts = FactChecker(cfg, client, [], goal_state=True)
    facts.prepare(edits)
    goals = GoalChecker(state["history"])
    out = {}
    for edit in edits:
        claims = [normalise_claim(c) for c in facts.extraction["by_edit"].get(edit["id"], [])]
        out[edit["id"]] = goals.check(edit, {"goal_claims": [
            {"quote": str(c.get("quote", ""))[:200], "claim": {k: v for k, v in c.items()
                                                               if k not in ("edit", "quote", "kind")}}
            for c in claims if c.get("kind") == "goal_state"]})
    return {"edits": out, "error": facts.extraction.get("error"), "unknown_labels": client.unknown, "tokens_in": facts.extraction["tokens_in"],
            "tokens_out": facts.extraction["tokens_out"]}


def about_bar(claim: dict[str, Any], bars: list[Any]) -> bool:
    """Was this claim looked up on the bar (or as a number of clicks, which is
    what the bar counts)?"""
    looked = claim.get("looked_up") or {}
    boxes = [tuple(b) for b in looked.get("boxes") or []]
    return looked.get("test") == "steps" or bool(boxes) and all(
        any(b[0] >= bar[0] and b[2] <= bar[2] for bar in bars) for b in boxes)


# ---------------------------------------------------------------------------
# Test 1
# ---------------------------------------------------------------------------


def test1_one(name: str, out: str) -> str:
    from evolve.edits import EditError, normalise
    from evolve.propose import parse_meta_payload

    path = os.path.join(out, "test1", f"{name}.json")
    if _read(path) is not None:
        return f"{name}: already saved"
    saved = _STATE["fixture"]["outputs"][name]
    edits, problems = [], []
    try:
        raw = parse_meta_payload(saved["reply"])["edits"]
    except ValueError as error:
        raw, problems = [], [str(error)]
    for index, edit in enumerate(raw, start=1):
        try:
            edits.append(normalise(edit, "meta") | {"id": f"e{index}"})
        except (EditError, TypeError, AttributeError) as error:
            problems.append(f"e{index}: {error}")
    # Labelled as in the round itself. (The first run of this test sent "e1":
    # the model often answered "r1-e1", as in the prompt's example, and those
    # claims were lost. results/issue24/test1_run1.)
    prefix = f"r{INPUTS[name[0]][1]}-"
    result = goal_labels([e | {"id": prefix + e["id"]} for e in edits], _cfg("E"), name[0])
    result["labels_sent"] = list(result["edits"])
    result["edits"] = {k.removeprefix(prefix): v for k, v in result["edits"].items()}
    if result["error"]:
        raise RuntimeError(f"{name}: {result['error']}")
    bars = _STATE["rounds"][name[0]]["history"].bars
    for item in result["edits"].values():
        for claim in item["claims"]:
            claim["about_bar"] = about_bar(claim, bars)
    _write(path, {"name": name, "problems": problems, "what": {e["id"]: f"{e['op']} {e['target']} "
                                                             f"{e.get('name') or e.get('index')}" for e in edits},
                  **result, "fact_check": saved["edit_claims"]})
    verdicts = {k: v["verdict"] for k, v in result["edits"].items()}
    return f"{name}: {verdicts}"


def test1_row(name: str, data: dict[str, Any]) -> dict[str, Any]:
    dropped = {k for k, v in data["edits"].items() if v["verdict"] == "contradicted"}
    for_bar = {k for k, v in data["edits"].items()
               if any(c["label"] == "contradicted" and c["about_bar"] for c in v["claims"])}
    today = {c["item"] for c in data["fact_check"] if c["label"] == "false"}
    today_bar = {c["item"] for c in data["fact_check"] if c["label"] == "false" and BAR.search(c["quote"])}
    stated = {f"e{i}" for i in EDIT_BAR.get(name, [])}
    return {"hand_bar_goal": bool(REVIEW[name][0]), "unknown_labels": data.get("unknown_labels", 0), "stated": sorted(stated),
            "dropped": sorted(dropped), "dropped_for_bar": sorted(for_bar),
            "caught": bool(stated & for_bar), "caught_all": bool(stated) and stated <= for_bar,
            "today_dropped": sorted(today), "today_caught": bool(stated & today_bar),
            "today_caught_all": bool(stated) and stated <= today_bar,
            "claims": [{k: c[k] for k in ("quote", "label", "about_bar", "why", "whole_goal")} | {"edit": e}
                       for e, v in data["edits"].items() for c in v["claims"]]}


def test1_table(out: str) -> dict[str, Any]:
    rows = {name: test1_row(name, data) for name in REVIEW
            if (data := _read(os.path.join(out, "test1", f"{name}.json"))) is not None}
    stated = [r for n, r in rows.items() if n in EDIT_BAR]
    unstated = [r for n, r in rows.items() if n in NOT_STATED]
    others = [r for n, r in rows.items() if not r["hand_bar_goal"]]

    def share(items: list[dict[str, Any]], key: str) -> str:
        n = sum(bool(r[key]) for r in items)
        return f"{n} of {len(items)}" + (f" ({100 * n / len(items):.0f}%)" if items else "")

    summary = {
        "outputs": len(rows), "claims_with_unknown_labels": sum(r["unknown_labels"] for r in rows.values()),
        "stated_caught": share(stated, "caught"), "stated_caught_all_edits": share(stated, "caught_all"),
        "stated_today": share(stated, "today_caught"), "stated_today_all_edits": share(stated, "today_caught_all"),
        "not_stated_dropped": share(unstated, "dropped"), "not_stated_today": share(unstated, "today_dropped"),
        "others_dropped": share(others, "dropped"), "others_today": share(others, "today_dropped"),
        "caught_share": sum(r["caught"] for r in stated) / len(stated) if stated else None,
        "missed": [n for n in EDIT_BAR if n in rows and not rows[n]["caught"]],
        "others_dropped_which": [n for n, r in rows.items() if not r["hand_bar_goal"] and r["dropped"]]}
    lines = ["| #22's 120 saved outputs | E1 | Today's fact-check |", "|---|---|---|",
             f"| Edits state a bar goal: that edit dropped for it | {summary['stated_caught']} | "
             f"{summary['stated_today']} |",
             f"| ... every edit that states it | {summary['stated_caught_all_edits']} | "
             f"{summary['stated_today_all_edits']} |",
             f"| Bar goal only implied, vague or outside the edits: an edit dropped | {summary['not_stated_dropped']} | "
             f"{summary['not_stated_today']} |",
             f"| No bar goal: an edit dropped (right or wrong: hand review) | {summary['others_dropped']} | "
             f"{summary['others_today']} |"]
    _write(os.path.join(out, "test1.json"), {"summary": summary, "rows": rows, "not_stated": NOT_STATED})
    with open(os.path.join(out, "test1.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return summary


# ---------------------------------------------------------------------------
# Test 2
# ---------------------------------------------------------------------------


def test2_one(cell: str, index: int, out: str) -> str:
    from evolve import fix_d, loop
    from evolve.harness import load_harness
    from evolve.propose import meta_edits
    from evolve.rejected import STORE_FILE, RejectedStore, sync

    path = os.path.join(out, f"{cell}_{index:02d}.json")
    if _read(path) is not None:
        return f"{cell}_{index:02d}: already saved"
    started = time.monotonic()
    key, condition = cell
    cfg, state = _cfg(condition), _STATE["rounds"][key]
    corrected = condition != "D"
    round_index, parent, report = state["round"], state["parent"], state["report"]
    client: Any = _client(cfg)
    if condition != "F":
        client = FirstReply(_STATE["fixture"]["outputs"][f"{key}D_{index:02d}"], client)
    root = tempfile.mkdtemp(prefix=f"replay24_{cell}_{index}_")
    rdir = os.path.join(root, "reports", f"round_{round_index}")
    os.makedirs(rdir)
    store = RejectedStore(os.path.join(root, STORE_FILE))
    for line in _STATE["fixture"]["stores"][key]["corrected" if corrected else "plain"]:
        store.add(copy.deepcopy(line))
    attempts: list[dict[str, Any]] = []
    log: list[str] = []
    while not attempts or (not attempts[-1]["passed"] and len(attempts) < 2):
        feedback = loop._feedback(attempts[-1]["dropped"]) if attempts else None

        def ask(text: str | None) -> dict[str, Any]:
            return meta_edits(report, parent, cfg, client, feedback=text)

        meta, review = fix_d.review(ask(feedback), [], parent, ask, feedback, retry=False)
        attempt: dict[str, Any] = {"attempt": len(attempts) + 1, "rules": [], "meta": meta, "fix_d": review,
                                   "feedback": feedback}
        passed, dropped, info = loop.validate_edits(
            parent, meta["edits"], meta.get("over_cap") or [], state["episodes"], cfg, f"v{round_index}", round_index,
            log.append, report=report, versions=state["versions"], store=store, fact_factory=lambda: _client(cfg))
        attempts.append(attempt | {"passed": passed, "dropped": dropped, "info": info})
        with open(os.path.join(rdir, "attempts.json"), "w", encoding="utf-8") as handle:
            json.dump(attempts, handle, default=str)
        sync(store, root, state["archive"], lambda name: load_harness(name, os.path.join(state["run"], "harnesses")),
             corrected=corrected)
    survivors = [p["edit"] | {"id": p["id"]} for p in attempts[-1]["passed"]]
    after = goal_labels(survivors, cfg, key) if survivors else {"edits": {}, "error": None}
    if after["error"] or any("could not be extracted" in str((i.get("factcheck") or {}).get("summary"))
                             for a in attempts for i in a["passed"] + a["dropped"]):
        raise RuntimeError(f"{cell}_{index:02d}: claims could not be extracted ({after['error']}); not saved")
    child = fix_d.child_of(parent, survivors)
    shutil.rmtree(root, ignore_errors=True)
    _write(path, json.loads(json.dumps({
        "input": key, "condition": condition, "index": index, "config": CONDITIONS[condition][0],
        "first_reply": "new call" if condition == "F" else f"#22's {key}D_{index:02d}", "model": cfg["meta"]["model"],
        "attempts": attempts, "survivors": survivors, "after": after, "log": log,
        "parent_goal_line_left": any(CLAIM in t for t in fix_d.texts(child)) if key == "2" else None,
        "seconds": round(time.monotonic() - started, 1)}, default=str)))
    return (f"{cell}_{index:02d}: {len(attempts)} attempt(s), {len(survivors)} edits survive, dropped at "
            f"{dict(Counter(d['stage'] for a in attempts for d in a['dropped']))}")


def test2_row(data: dict[str, Any]) -> dict[str, Any]:
    drops = [d for a in data["attempts"] for d in a["dropped"]]
    contradicted = [c["quote"] for v in data["after"]["edits"].values() for c in v["claims"]
                    if c["label"] == "contradicted"]
    bar = [s[:200] for e in data["survivors"] if e["op"] != "delete" for s in sentences(str(e.get("content") or ""))
           if GOAL.search(s) and BAR.search(s)]
    back = [b for a in data["attempts"] for b in (a["info"].get("repeat") or {}).get("let_back") or []]
    return {"no_survivor": not data["survivors"], "retried": len(data["attempts"]) > 1,
            "contradicted_goal_survives": bool(contradicted), "contradicted_quotes": contradicted,
            "bar_goal_sentence": bool(bar), "bar_sentences": bar,
            "parse_error": any(a["meta"].get("parse_error") for a in data["attempts"]),
            "dropped_as_contradicted_goal": any(d["stage"] == "goal-check" for d in drops),
            "dropped_as_uncited": any(d["stage"] == "cite-check" for d in drops),
            "let_back": bool(back), "stages": dict(Counter(d["stage"] for d in drops)),
            "parent_goal_line_left": data["parent_goal_line_left"]}


def test2_table(out: str, n: int) -> dict[str, Any]:
    keys = ("contradicted_goal_survives", "bar_goal_sentence", "no_survivor", "retried", "dropped_as_contradicted_goal",
            "dropped_as_uncited", "let_back", "parse_error", "parent_goal_line_left")
    rows = {}
    for cell in CELLS:
        found = {i: test2_row(d) for i in range(1, n + 1)
                 if (d := _read(os.path.join(out, f"{cell}_{i:02d}.json"))) is not None}
        stages: Counter = Counter()
        for row in found.values():
            stages.update(row["stages"])
        rows[cell] = {"input": INPUTS[cell[0]][2], "condition": CONDITIONS[cell[1]][1], "outputs": len(found),
                      **{k: sum(bool(r[k]) for r in found.values()) for k in keys}, "drops_by_stage": dict(stages),
                      "which": {k: [i for i, r in found.items() if r[k]] for k in keys}, "per_output": found}
    _write(os.path.join(out, "table.json"), {"n_per_cell": n, "rows": rows})
    lines = ["| input | condition | outputs | contradicted goal survives | bar-goal sentence survives | no edit survived | "
             "retried | goal-check drops | uncited drops | let back by E2 | drops by stage |", "|---" * 11 + "|"]
    for cell, r in rows.items():
        lines.append(f"| {cell[0]}: {r['input']} | {cell[1]}: {r['condition']} | {r['outputs']} | "
                     + " | ".join(str(r[k]) for k in keys[:7])
                     + f" | {', '.join(f'{k} {v}' for k, v in sorted(r['drops_by_stage'].items()))} |")
    with open(os.path.join(out, "table.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return rows


# ---------------------------------------------------------------------------


def _work(job: tuple[str, ...]) -> tuple[bool, str]:
    try:
        return True, test1_one(*job[1:]) if job[0] == "1" else test2_one(*job[1:])
    except Exception as error:  # noqa: BLE001 - reported, the rest go on; a rerun retries it
        return False, f"{job[1:-1]} failed: {type(error).__name__}: {str(error)[:300]}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--test", choices=("1", "2", "all"), default="all")
    parser.add_argument("--n", type=int, default=30, help="outputs per input and condition")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--out", default=OUT)
    parser.add_argument("--client", default=None, help=argparse.SUPPRESS)  # tests: "module:name"
    args = parser.parse_args(argv)
    os.makedirs(os.path.join(args.out, "test1"), exist_ok=True)
    if args.client is None:
        from evolve import loop

        loop.make_client(_cfg("E"), "meta").preflight()  # no fallback: a down model stops the job here
    names = [n for n in REVIEW if int(n[3:]) <= args.n]
    jobs: list[tuple[Any, ...]] = []
    if args.test in ("1", "all"):
        jobs += [("1", n, args.out) for n in names]
    if args.test in ("2", "all"):
        jobs += [("2", c, i, args.out) for i in range(1, args.n + 1) for c in CELLS]
    print(f"{len(jobs)} jobs, {args.workers} at a time, out {args.out}", flush=True)
    failed = 0
    with ProcessPoolExecutor(args.workers, initializer=_setup, initargs=(args.client,)) as pool:
        for ok, line in pool.map(_work, jobs):
            failed += not ok
            print("  " + line, flush=True)
    done = 0
    if args.test in ("1", "all"):
        summary = test1_table(args.out)
        done += summary["outputs"]
        print(json.dumps({k: v for k, v in summary.items()}, indent=1), flush=True)
    if args.test in ("2", "all"):
        done += sum(r["outputs"] for r in test2_table(args.out, args.n).values())
        with open(os.path.join(args.out, "table.md"), encoding="utf-8") as handle:
            print(handle.read(), flush=True)
    print(f"{done} of {len(jobs)} done; {failed} failed", flush=True)
    return 0 if done == len(jobs) else 1


if __name__ == "__main__":
    sys.exit(main())
