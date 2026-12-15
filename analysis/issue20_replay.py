"""Issue #20, step 5: the offline replay test (no play, no clear needed).

    python -m analysis.issue20_replay [--n 10] [--workers 5] [--out results/issue20/replay]

#16's round-5 Meta LLM input (parent v4, right after the seed-5 win) under
three conditions, each sent to the Meta LLM `n` times with the live run's
model and settings (config_evolve_20.yaml, `meta`: Qwen3.8-27B, temperature
0.3, top_p 0.9, max_tokens 8000):

  A  #16's input, no fix       results/issue17/meta_input_ft09_round5_issue16.txt
  B  #17's input, Fix B        results/issue17/meta_input_ft09_round5.txt
  C  #20's input, Fix B + C    results/issue20/meta_input_ft09_round5_fixc.txt

results/ is not uploaded to the cluster, so the job rebuilds each input from
#16's saved run (scorer/fixtures17) with that issue's config and stops unless
it hashes to the file above.

Every output is saved as <out>/<A|B|C>_<nn>.json, then labelled on the
scorer side only (nothing here goes back to a model that plays or edits):

- the existing fact-check (evolve/factcheck.py): one extractor call (its
  EXTRACT_SYSTEM prompt, the same model, as in Validate) turns the output's
  analysis, each edit's content and each edit's rationale into claims, and
  `check_claim` labels each against ft09's ground truth (scorer/ft09) as
  true / false / unverifiable;
- three counts, from fixed sentence rules on the output's text (analysis,
  each edit's content and rationale), because the fact-check labels both
  #16 mistakes "unverifiable" (its vocabulary has no bar and no game-over):
  1. "fill the bar" is the only goal: a goal sentence about the bar, and no
     goal sentence about a pattern, a match or the centre;
  2. a game-over rule the frames do not support: a sentence giving a cause
     of game over that names neither the bar nor running out of clicks.
     In the frames every game over comes with the bar full (Fix B's "At the
     restart: 64 / 64"; GAME_NOTES.md: the bar is the click budget);
  3. all claims match the measured facts: no fact-check claim labelled
     false, and neither 1 nor 2.
  The matched sentences are saved with each output, so every count can be
  checked by eye.

Resumable: outputs already saved are not requested again, labels already
made are kept. Calls go A, B, C, A, B, C, ... so endpoint drift hits the
three conditions alike. Credentials come from QWEN_BASE_URL / QWEN_API_KEY
(environment or the gitignored .env) and are never written.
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

import yaml

os.environ.setdefault("OPERATION_MODE", "offline")

from evolve import factcheck  # noqa: E402
from evolve.propose import parse_meta_reply  # noqa: E402

CONFIG = "config_evolve_20.yaml"
INPUTS = {
    "A": "results/issue17/meta_input_ft09_round5_issue16.txt",
    "B": "results/issue17/meta_input_ft09_round5.txt",
    "C": "results/issue20/meta_input_ft09_round5_fixc.txt",
}
# results/ is not uploaded to TC1, so each input is rebuilt from #16's saved
# run (scorer/fixtures17) with its issue's config, and must hash to the file
# above (the text posted on the issue): (config, clear_block, labels, sha1).
BUILD = {
    "A": ("config_evolve_16.yaml", False, False, "9d0e60e22bb7493ad2bdc3980790e1b5ec46e043"),
    "B": ("config_evolve_17.yaml", True, False, "5a7e8f1b718cd47d16c2a797a0fd0e4f0f01bd3f"),
    "C": ("config_evolve_20.yaml", True, True, "272f6c1a4ce0fc824fdb8df5790cccb68ff51005"),
}
CONDITION_NAMES = {"A": "#16 (no fix)", "B": "#17 (Fix B)", "C": "#20 (Fix B + Fix C)"}
OUT = "results/issue20/replay"

# ---------------------------------------------------------------------------
# The sentence rules (scorer side)
# ---------------------------------------------------------------------------

GOAL = re.compile(r"\bgoal\b(?![- ]progress)|\b(objective|aim|win|wins|winning)\b|"
                  r"\b(to (clear|complete|solve|beat)|clears?|completes?|solves?) the level\b|"
                  r"\blevel (is )?(cleared|complete|completed|solved)\b", re.IGNORECASE)
BAR = re.compile(r"\b(bar|row 63|lime)\b|\b64\s*/\s*64\b|(?<!goal-)(?<!goal )\bprogress\b(?!\s*score)", re.IGNORECASE)
PATTERN_GOAL = re.compile(r"\b(pattern|match\w*|same colou?r|cent(re|er)|reference|configuration|"
                          r"arrangement)\b", re.IGNORECASE)
_OVER = r"game[\s_'-]*over"
GAME_OVER_CAUSE = re.compile(
    rf"{_OVER}\W+(?:\w+\W+){{0,6}}?(?:if|when|whenever|after|once|because|due to|triggered by|caused by)\b|"
    rf"\b(?:causes?|caused|triggers?|triggered|leads? to|results? in)\s+(?:an?\s+|the\s+)?{_OVER}", re.IGNORECASE)
BUDGET = re.compile(r"\b(bar|row 63|lime|budget|full|fills?|filled|run(s)? out|out of (clicks|actions|moves|budget)|"
                    r"no (more )?clicks|"
                    r"clicks? (left|remaining|used)|\d+ (effective |tile )?clicks)\b|\b64\s*/\s*64\b", re.IGNORECASE)


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text or "") if s.strip()]


def output_texts(analysis: str, edits: list[Any]) -> list[tuple[str, str]]:
    """(where, text) for the output's analysis and each edit's content and rationale."""
    out = [("analysis", analysis or "")]
    for i, edit in enumerate(edits, start=1):
        if isinstance(edit, dict):
            what = f"e{i} {edit.get('op')} {edit.get('target')} {edit.get('name') or edit.get('index') or ''}".strip()
            out.append((what, str(edit.get("content") or "")))
            out.append((f"{what} (rationale)", str(edit.get("rationale") or "")))
    return out


def sentence_flags(analysis: str, edits: list[Any]) -> dict[str, Any]:
    found: dict[str, list[dict[str, str]]] = {"bar_goal": [], "pattern_goal": [], "unsupported_game_over": []}
    for where, text in output_texts(analysis, edits):
        for sentence in sentences(text):
            item = {"where": where, "sentence": sentence[:300]}
            if GOAL.search(sentence) and PATTERN_GOAL.search(sentence):
                found["pattern_goal"].append(item)
            elif GOAL.search(sentence) and BAR.search(sentence):
                found["bar_goal"].append(item)
            if GAME_OVER_CAUSE.search(sentence) and not BUDGET.search(sentence):
                found["unsupported_game_over"].append(item)
    return {"bar_only_goal": bool(found["bar_goal"]) and not found["pattern_goal"],
            "unsupported_game_over_rule": bool(found["unsupported_game_over"]), "sentences": found}


# ---------------------------------------------------------------------------
# The existing fact-check
# ---------------------------------------------------------------------------


def claim_items(analysis: str, edits: list[Any]) -> list[dict[str, Any]]:
    items = [{"id": "analysis", "op": "analysis", "target": "", "content": analysis}] if analysis.strip() else []
    for i, edit in enumerate(edits, start=1):
        if not isinstance(edit, dict):
            continue
        content = factcheck.edit_text(edit) if edit.get("op") in ("add", "edit", "merge", "delete") else None
        if content:
            items.append({"id": f"e{i}", "op": edit.get("op"), "target": edit.get("target"),
                          "name": edit.get("name") or edit.get("index"), "content": content})
        if str(edit.get("rationale") or "").strip():
            items.append({"id": f"e{i}-why", "op": "rationale of", "target": f"e{i}", "content": edit["rationale"]})
    return items


def label_claims(analysis: str, edits: list[Any], client: Any, truth: Any, max_tokens: int) -> dict[str, Any]:
    items = claim_items(analysis, edits)
    extraction = factcheck.extract_claims(items, client, max_tokens)
    claims = []
    for item_id, found in extraction["by_edit"].items():
        for claim in found:
            claim = factcheck.normalise_claim(claim)
            try:
                label, evidence = factcheck.check_claim(claim, truth, {}, None)
            except (TypeError, ValueError, KeyError) as error:  # a malformed claim is not a false one
                label, evidence = "unverifiable", f"malformed claim: {type(error).__name__}: {error}"
            claims.append({"item": item_id, "quote": str(claim.get("quote", ""))[:300], "kind": claim.get("kind"),
                           "label": label, "evidence": evidence})
    return {"claims": claims, "counts": dict(Counter(c["label"] for c in claims)),
            "extraction_error": extraction.get("error"),
            "tokens_in": extraction["tokens_in"], "tokens_out": extraction["tokens_out"]}


# ---------------------------------------------------------------------------
# Running
# ---------------------------------------------------------------------------


def build_inputs() -> dict[str, list[dict[str, str]]]:
    """The three conditions' messages, rebuilt from #16's saved run and
    checked byte for byte (SHA-1) against the saved, posted inputs."""
    from scorer.tests17 import unpack
    from scorer.tests20 import round_input, text

    run, archive = unpack("ft09")
    out = {}
    for condition, (config, clear, labels, sha1) in BUILD.items():
        _report, messages, _parent = round_input("ft09", run, archive, 5, config, clear, labels)
        digest = hashlib.sha1(text(messages).encode("utf-8")).hexdigest()
        if digest != sha1:
            raise SystemExit(f"condition {condition}: the rebuilt input hashes to {digest}, not {sha1} "
                             f"({INPUTS[condition]})")
        out[condition] = messages
    return out


def load_cfg(path: str = CONFIG) -> dict[str, Any]:
    from evolve_run import apply_game

    with open(path, encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)
    apply_game(cfg, "ft09")
    return cfg


def _write(path: str, data: dict[str, Any]) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def _read(path: str) -> dict[str, Any] | None:
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def one_output(condition: str, index: int, messages: list[dict[str, str]], client: Any, cfg: dict[str, Any],
               out: str) -> str:
    path = os.path.join(out, f"{condition}_{index:02d}.json")
    if _read(path) is not None:
        return f"{condition}_{index:02d}: already saved"
    started = time.monotonic()
    response = client.complete(messages, max_tokens=int(cfg["meta"]["max_tokens"]))
    data: dict[str, Any] = {"condition": condition, "index": index, "input": INPUTS[condition],
                            "model": cfg["meta"]["model"], "temperature": cfg["meta"]["temperature"],
                            "reply": response.text, "tokens_in": response.tokens_in,
                            "tokens_out": response.tokens_out, "finish_reason": response.raw_finish_reason,
                            "seconds": round(time.monotonic() - started, 1)}
    try:
        data["analysis"], data["edits"] = parse_meta_reply(response.text)
    except ValueError as error:
        data.update(analysis="", edits=[], parse_error=str(error))
    _write(path, data)
    return f"{condition}_{index:02d}: {len(data['edits'])} edits, {data['tokens_out']} tokens out, {data['seconds']}s"


def one_label(path: str, client: Any, truth: Any, cfg: dict[str, Any]) -> str:
    data = _read(path)
    if data is None or "labels" in data:
        return f"{os.path.basename(path)}: labelled already" if data else f"{path}: missing"
    labels = label_claims(data["analysis"], data["edits"], client, truth, int(cfg["factcheck"]["max_tokens"]))
    labels.update(sentence_flags(data["analysis"], data["edits"]))
    labels["all_claims_match"] = (not labels["counts"].get("false") and not labels["bar_only_goal"]
                                  and not labels["unsupported_game_over_rule"])
    data["labels"] = labels
    _write(path, data)
    return (f"{os.path.basename(path)}: claims {labels['counts']}, bar-only goal {labels['bar_only_goal']}, "
            f"unsupported game over {labels['unsupported_game_over_rule']}")


def table(out: str, n: int) -> dict[str, Any]:
    rows = {}
    for condition in INPUTS:
        outputs = [_read(os.path.join(out, f"{condition}_{i:02d}.json")) for i in range(1, n + 1)]
        labelled = [o for o in outputs if o and "labels" in o]
        claims = Counter()
        for o in labelled:
            claims.update(o["labels"]["counts"])
        rows[condition] = {
            "name": CONDITION_NAMES[condition], "outputs": len(labelled),
            "bar_only_goal": sum(o["labels"]["bar_only_goal"] for o in labelled),
            "unsupported_game_over_rule": sum(o["labels"]["unsupported_game_over_rule"] for o in labelled),
            "all_claims_match": sum(o["labels"]["all_claims_match"] for o in labelled),
            "parse_errors": sum(1 for o in labelled if o.get("parse_error")),
            "claims": dict(claims),
            "which": {key: [o["index"] for o in labelled if o["labels"][key]]
                      for key in ("bar_only_goal", "unsupported_game_over_rule", "all_claims_match")},
        }
    data = {"n_per_condition": n, "inputs": INPUTS, "input_sha1": {c: b[3] for c, b in BUILD.items()}, "rows": rows}
    _write(os.path.join(out, "table.json"), data)
    lines = ["| condition | outputs | \"fill the bar\" the only goal | game-over rule the frames do not support | "
             "all claims match measured facts |", "|---|---|---|---|---|"]
    for condition, row in rows.items():
        lines.append(f"| {condition}: {row['name']} | {row['outputs']} | {row['bar_only_goal']} | "
                     f"{row['unsupported_game_over_rule']} | {row['all_claims_match']} |")
    with open(os.path.join(out, "table.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return data


def main(argv: list[str] | None = None, client_factory: Callable[[dict[str, Any]], Any] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--n", type=int, default=10)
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
    print(f"model {cfg['meta']['model']}, temperature {cfg['meta']['temperature']}, {args.n} outputs per "
          f"condition, {args.workers} at a time, out {args.out}", flush=True)
    messages = build_inputs()
    print("inputs rebuilt, each identical to its saved file: " + ", ".join(
        f"{c} {len(m[0]['content']) + len(m[1]['content'])} chars" for c, m in messages.items()), flush=True)
    jobs = [(c, i) for i in range(1, args.n + 1) for c in INPUTS]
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
        futures = [pool.submit(one_label, p, client_factory(cfg), truth, cfg) for p in paths
                   if os.path.exists(p)]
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
    print(f"{done} of {3 * args.n} outputs labelled; {failed} call(s) failed", flush=True)
    return 0 if done == 3 * args.n else 1


if __name__ == "__main__":
    sys.exit(main())
