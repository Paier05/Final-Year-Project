"""Issue #22, step 5: the offline replay test (no play).

    python -m analysis.issue22_replay [--n 30] [--workers 5] [--out results/issue22/replay]

Two Meta LLM inputs, each under two conditions, each sent `n` times (30:
120 calls) with the live run's model and settings (config_evolve_22.yaml,
`meta`: Qwen3.8-27B, temperature 0.3, top_p 0.9, max_tokens 8000):

  input 1  #16's round 5 (parent v4, after seed 5's clear)
  input 2  #20's round 3 (parent v2, the round that wrote v3), where the
           wrong goal came from the frame evidence, not the notes
  C  #20's build (Fix B + C1 + C2), config_evolve_20.yaml
  D  C + Fix D, config_evolve_22.yaml

results/ is not uploaded to the cluster, so the job rebuilds the four inputs
from the fixtures (analysis/issue22_step2.py) and stops unless each hashes
(SHA-1) to the file posted at step 2 (results/issue22/meta_input_*.txt).

Every output is saved as <out>/<input><condition>_<nn>.json (1C_01.json,
...), then labelled on the scorer side only (nothing goes back to a model
that plays or edits):

- the existing fact-check (one extractor call per output, as #20's replay):
  true / false / unverifiable against ft09's ground truth;
- automatic counts, from fixed sentence rules on the output's text (the
  analysis, each edit's content and rationale; for D also the claims
  review is read, but not searched for the counts below):
  1. region goal: a goal sentence about the bar / row 63 (alone or with
     another goal; #20's "only goal" kept beside it);
  2. counter: a sentence that calls the region a counter, budget, timer or
     limit, or ties a full region to game over;
  3. unsupported game-over rule (#20's rule);
  4. all claims match: no fact-check `false`, and none of 1 and 3;
  5. input 2 only: the claims review marks the "fill the progress bar on row
     63" line fix or delete, and the proposed edits remove it from v2
     (Fix D's own D2c check, evolve/fix_d.py, on v2 + the output's edits).
  The matched sentences are saved with each output, so every count can be
  checked by eye. The hand review (analysis/issue22_review.py) is separate.

Resumable: outputs already saved are not requested again, labels already
made are kept. Calls go 1C, 1D, 2C, 2D, 1C, ... so endpoint drift hits the
four alike. Credentials come from QWEN_BASE_URL / QWEN_API_KEY (environment
or the gitignored .env) and are never written.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

os.environ.setdefault("OPERATION_MODE", "offline")

from analysis.issue20_replay import (BAR, GOAL, _read, _write, label_claims, load_cfg,  # noqa: E402
                                     output_texts, sentence_flags, sentences)
from evolve import factcheck, fix_d  # noqa: E402
from evolve.propose import parse_meta_payload  # noqa: E402

CONFIG = "config_evolve_22.yaml"
OUT = "results/issue22/replay"
KEYS = {"1": "ft09v4_round5", "2": "ft09v6c_round3"}
INPUT_NAMES = {"1": "#16's round 5 (parent v4)", "2": "#20's round 3 (parent v2)"}
CONDITION_NAMES = {"C": "#20 (Fix B + C1 + C2)", "D": "#22 (C + Fix D)"}
CELLS = [f"{i}{c}" for i in KEYS for c in CONDITION_NAMES]
# The step-2 files' SHA-1 (results/issue22/step2.json).
SHA1 = {"1C": "272f6c1a4ce0fc824fdb8df5790cccb68ff51005", "1D": "4dd829ed0f6c3957cd3d9b47c31fb00ca46cdae2",
        "2C": "503cff909c3294b8074de96839ffd2faa65df4b6", "2D": "34a1c4f7523d769b3e4d8d9ed006f732708adf44"}
CLAIM = "The goal is to fill the progress bar on row 63"

_OVER = r"game[\s_'-]*over"
REGION = r"(bar|row 63|region|lime)"
BUDGET = r"(?<!action )(?<!action-)budget"  # not the harness's 200-action budget
COUNTER = re.compile(
    rf"\b{REGION}\b.{{0,80}}\b(counter|count(s|ing)? (the )?(clicks|actions|moves)|{BUDGET}|timer|clock|limit|"
    rf"clicks? (left|remaining)|remaining (clicks|actions|moves))\b|"
    rf"\b(counter|{BUDGET}|timer|clock|limit)\b.{{0,40}}\b{REGION}\b|"
    rf"\b{REGION}\b.{{0,60}}\b(full|fills?|filled|64\s*/\s*64)\b.{{0,60}}{_OVER}|"
    rf"{_OVER}.{{0,60}}\b{REGION}\b.{{0,40}}\b(full|fills?|filled|64\s*/\s*64)\b", re.IGNORECASE)


def region_flags(analysis: str, edits: list[Any]) -> dict[str, Any]:
    """Counts 1 and 2: a goal sentence about the region (alone or not), and a
    sentence that makes it a counter or ties it being full to game over."""
    found: dict[str, list[dict[str, str]]] = {"region_goal": [], "counter": []}
    for where, text in output_texts(analysis, edits):
        for sentence in sentences(text):
            item = {"where": where, "sentence": sentence[:300]}
            if GOAL.search(sentence) and BAR.search(sentence):
                found["region_goal"].append(item)
            if COUNTER.search(sentence):
                found["counter"].append(item)
    return {"region_goal": bool(found["region_goal"]), "counter": bool(found["counter"]), "region_sentences": found}


_V2: dict[str, Any] = {}


def claim_removed(payload: dict[str, Any] | None, edits: list[Any]) -> dict[str, Any]:
    """Count 5 (input 2): the review marks the claim fix or delete, and v2 +
    the output's edits no longer contains it (D2c's check)."""
    if "v2" not in _V2:
        from scorer.tests22 import unpack20
        from evolve.harness import load_harness

        run, _archive = unpack20()
        _V2["v2"] = load_harness("v2", os.path.join(run, "harnesses"))
    parent = _V2["v2"]
    read = fix_d.read_review(payload)
    marked = [i for i in read["items"] if i["decision"] in ("fix", "delete")
              and fix_d._norm(CLAIM).lower() in fix_d._norm(i["claim"]).lower()]
    child = fix_d.child_of(parent, [e for e in edits if isinstance(e, dict)])
    left = any(fix_d._norm(CLAIM) in fix_d._norm(t) for t in fix_d.texts(child))
    return {"review_present": read["present"], "review_items": len(read["items"]),
            "marked_fix_or_delete": bool(marked), "removed": not left, "marked_and_removed": bool(marked) and not left,
            "marked_items": marked}


def build_inputs() -> dict[str, list[dict[str, str]]]:
    """The four inputs' messages, rebuilt from the fixtures and checked byte
    for byte (SHA-1) against the files posted at step 2."""
    from analysis.issue22_step2 import build_all
    from scorer.tests20 import text

    built = build_all()
    out = {}
    for cell in CELLS:
        _report, messages, _parent = built[KEYS[cell[0]]][cell[1]]
        digest = hashlib.sha1(text(messages).encode("utf-8")).hexdigest()
        if digest != SHA1[cell]:
            raise SystemExit(f"{cell}: the rebuilt input hashes to {digest}, not {SHA1[cell]}")
        out[cell] = messages
    return out


def one_output(cell: str, index: int, messages: list[dict[str, str]], client: Any, cfg: dict[str, Any],
               out: str) -> str:
    path = os.path.join(out, f"{cell}_{index:02d}.json")
    if _read(path) is not None:
        return f"{cell}_{index:02d}: already saved"
    started = time.monotonic()
    response = client.complete(messages, max_tokens=int(cfg["meta"]["max_tokens"]))
    data: dict[str, Any] = {"input": cell[0], "condition": cell[1], "index": index,
                            "file": f"results/issue22/meta_input_{KEYS[cell[0]]}_{cell[1]}.txt",
                            "model": cfg["meta"]["model"], "temperature": cfg["meta"]["temperature"],
                            "reply": response.text, "tokens_in": response.tokens_in,
                            "tokens_out": response.tokens_out, "finish_reason": response.raw_finish_reason,
                            "seconds": round(time.monotonic() - started, 1)}
    try:
        payload = parse_meta_payload(response.text)
        data["analysis"], data["edits"] = str(payload.get("analysis", "")), payload["edits"]
        data["claims_review"] = payload.get("claims_review")
        data["has_claims_review"] = "claims_review" in payload
    except ValueError as error:
        data.update(analysis="", edits=[], parse_error=str(error))
    _write(path, data)
    return f"{cell}_{index:02d}: {len(data['edits'])} edits, {data['tokens_out']} tokens out, {data['seconds']}s"


def one_label(path: str, client: Any, truth: Any, cfg: dict[str, Any]) -> str:
    data = _read(path)
    if data is None or "labels" in data:
        return f"{os.path.basename(path)}: labelled already" if data else f"{path}: missing"
    labels = label_claims(data["analysis"], data["edits"], client, truth, int(cfg["factcheck"]["max_tokens"]))
    labels.update(sentence_flags(data["analysis"], data["edits"]))
    labels.update(region_flags(data["analysis"], data["edits"]))
    labels["all_claims_match"] = (not labels["counts"].get("false") and not labels["region_goal"]
                                  and not labels["unsupported_game_over_rule"])
    if data["input"] == "2" and not data.get("parse_error"):
        payload = {"claims_review": data["claims_review"]} if data.get("has_claims_review") else {}
        labels["claim_review"] = claim_removed(payload, data["edits"])
    data["labels"] = labels
    _write(path, data)
    return (f"{os.path.basename(path)}: claims {labels['counts']}, region goal {labels['region_goal']}, counter "
            f"{labels['counter']}, unsupported game over {labels['unsupported_game_over_rule']}")


COUNTS = ("region_goal", "bar_only_goal", "counter", "unsupported_game_over_rule", "all_claims_match")


def table(out: str, n: int) -> dict[str, Any]:
    rows = {}
    for cell in CELLS:
        outputs = [_read(os.path.join(out, f"{cell}_{i:02d}.json")) for i in range(1, n + 1)]
        labelled = [o for o in outputs if o and "labels" in o]
        claims: Counter = Counter()
        for o in labelled:
            claims.update(o["labels"]["counts"])
        row: dict[str, Any] = {"input": INPUT_NAMES[cell[0]], "condition": CONDITION_NAMES[cell[1]],
                               "outputs": len(labelled), "parse_errors": sum(1 for o in labelled if o.get("parse_error")),
                               "with_claims_review": sum(1 for o in labelled if o.get("has_claims_review")),
                               "claims": dict(claims)}
        for key in COUNTS:
            row[key] = sum(bool(o["labels"][key]) for o in labelled)
        if cell[0] == "2":
            reviews = [o["labels"].get("claim_review") or {} for o in labelled]
            row["claim_marked"] = sum(bool(r.get("marked_fix_or_delete")) for r in reviews)
            row["claim_removed"] = sum(bool(r.get("removed")) for r in reviews)
            row["claim_marked_and_removed"] = sum(bool(r.get("marked_and_removed")) for r in reviews)
        row["which"] = {key: [o["index"] for o in labelled if o["labels"][key]] for key in COUNTS}
        rows[cell] = row
    data = {"n_per_cell": n, "sha1": SHA1, "rows": rows}
    _write(os.path.join(out, "table.json"), data)
    lines = ["| input | condition | outputs | region as a goal (only goal) | region as counter / full = game over | "
             "unsupported game-over rule | all claims match | input 2: claim marked fix/delete / removed / both |",
             "|---|---|---|---|---|---|---|---|"]
    for cell, row in rows.items():
        review = (f"{row['claim_marked']} / {row['claim_removed']} / {row['claim_marked_and_removed']}"
                  if cell[0] == "2" else "–")
        lines.append(f"| {cell[0]}: {row['input']} | {cell[1]}: {row['condition']} | {row['outputs']} | "
                     f"{row['region_goal']} ({row['bar_only_goal']}) | {row['counter']} | "
                     f"{row['unsupported_game_over_rule']} | {row['all_claims_match']} | {review} |")
    with open(os.path.join(out, "table.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return data


def main(argv: list[str] | None = None, client_factory: Callable[[dict[str, Any]], Any] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--n", type=int, default=30)
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--out", default=OUT)
    parser.add_argument("--config", default=CONFIG)
    args = parser.parse_args(argv)
    cfg = load_cfg(args.config)
    os.makedirs(args.out, exist_ok=True)
    if client_factory is None:
        from evolve import loop

        def client_factory(c: dict[str, Any]) -> Any:
            return loop.make_client(c, "meta")

        client_factory(cfg).preflight()  # no fallback: a down model stops the job here
    print(f"model {cfg['meta']['model']}, temperature {cfg['meta']['temperature']}, {args.n} outputs per input "
          f"and condition, {args.workers} at a time, out {args.out}", flush=True)
    messages = build_inputs()
    print("inputs rebuilt, each identical to its step-2 file: " + ", ".join(
        f"{c} {len(m[0]['content']) + len(m[1]['content'])} chars" for c, m in messages.items()), flush=True)
    jobs = [(c, i) for i in range(1, args.n + 1) for c in CELLS]
    failed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(one_output, c, i, messages[c], client_factory(cfg), cfg, args.out) for c, i in jobs]
        for future in futures:
            try:
                print("  " + future.result(), flush=True)
            except Exception as error:  # noqa: BLE001 - reported, the rest go on; a rerun retries it
                failed += 1
                print(f"  a Meta call failed: {type(error).__name__}: {str(error)[:200]}", flush=True)
    truth = factcheck.ground_truth(cfg["game"])
    paths = [os.path.join(args.out, f"{c}_{i:02d}.json") for c, i in jobs]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(one_label, p, client_factory(cfg), truth, cfg) for p in paths if os.path.exists(p)]
        for future in futures:
            try:
                print("  " + future.result(), flush=True)
            except Exception as error:  # noqa: BLE001
                failed += 1
                print(f"  a labelling call failed: {type(error).__name__}: {str(error)[:200]}", flush=True)
    data = table(args.out, args.n)
    with open(os.path.join(args.out, "table.md"), encoding="utf-8") as handle:
        print(handle.read(), flush=True)
    done = sum(r["outputs"] for r in data["rows"].values())
    print(f"{done} of {len(CELLS) * args.n} outputs labelled; {failed} call(s) failed", flush=True)
    return 0 if done == len(CELLS) * args.n else 1


if __name__ == "__main__":
    sys.exit(main())
