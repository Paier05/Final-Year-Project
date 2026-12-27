"""Issue #25, before the run: the offline replay (no play).

    python -m analysis.issue25_replay inputs                    # rebuild the three inputs
    python -m analysis.issue25_replay draw [--n 20] [--workers 12]
    python -m analysis.issue25_replay check [--procs 6]         # Validate, no model
    python -m analysis.issue25_replay table

Per game, one Meta input of #23's run, from a round whose parent had cleared
and failed episodes, with the two sections of Fix F added, sent `n` times with
the live run's model and settings (config_evolve_25.yaml, `meta`):

  ls20  round 15 (parent v1, 2 of 5 cleared Level 1)
  ft09  round 8  (parent v1, no clear in the run so far: split by score);
        with v1's first evaluation, the one this input was built from
        (archive.before_remeasure.json)
  vc33  round 14 (parent v6, 1 of 5 cleared Level 1)

The input is rebuilt from #23's saved analysis and harness and must have the
length #23 recorded for the call it made (`prompt_chars`); only then are the
sections and the new prompt lines added. Archive and F3 see only the versions
evaluated before that round.

`check` runs each output's whole edit set through Validate as the live run
would (with #23's rejected edits from before the round), except the
fact-check, which needs more model calls. So "passed" here means every
deterministic check. Counted per game: compose edits and archive imports
proposed, those that reached the compose check, and those that passed it.

Resumable: what is saved is not requested or checked again. The endpoint and
key come from QWEN_BASE_URL / QWEN_API_KEY and are never written.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from typing import Any

os.environ.setdefault("OPERATION_MODE", "offline")

import yaml  # noqa: E402

CONFIG, OLD = "config_evolve_25.yaml", "config_evolve_23.yaml"
ROUNDS = {"ls20": 15, "ft09": 8, "vc33": 14}
OUT = "results/issue25/replay"


def _load(path: str, game: str) -> dict[str, Any]:
    from evolve_run import apply_game

    with open(path, encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)
    apply_game(cfg, game)
    return cfg


def _read(path: str) -> Any:
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _write(path: str, data: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=1, ensure_ascii=False)
        handle.write("\n")
    os.replace(path + ".tmp", path)


def state(game: str, runs: str = "runs") -> dict[str, Any]:
    """#23's run of `game` as it stood when the round began."""
    from evolve.harness import load_harness

    root, n = os.path.join(runs, f"{game}-v8"), ROUNDS[game]
    name = "archive.before_remeasure.json" if game == "ft09" else "archive.json"
    archive = _read(os.path.join(root, name))
    versions = [v for v in archive["versions"] if v["round"] < n]
    parent = next(r["parent_after"] for r in archive["rounds"] if r["round"] == n - 1)
    return {"root": root, "round": n, "versions": versions, "parent": load_harness(parent, os.path.join(root, "harnesses")),
            "entry": next(v for v in versions if v["version"] == parent)}


def build(game: str) -> dict[str, Any]:
    from evolve import fix_f, skill_archive
    from evolve.harness import load_harness
    from evolve.propose import meta_messages

    s = state(game)
    reports = os.path.join(s["root"], "reports", f"round_{s['round']}")
    report = _read(os.path.join(reports, "analysis.json"))
    attempts = _read(os.path.join(reports, "attempts.json"))
    attempts = attempts["attempts"] if isinstance(attempts, dict) else attempts
    sent = attempts[0]["meta"]["prompt_chars"]
    rebuilt = sum(len(m["content"]) for m in meta_messages(report, s["parent"], _load(OLD, game)))
    if rebuilt != sent:
        raise SystemExit(f"{game}: the rebuilt input has {rebuilt} characters, #23 sent {sent}")
    entries = skill_archive.build(s["versions"], lambda v: load_harness(v, os.path.join(s["root"], "harnesses")),
                                  tests=skill_archive._tests(s["root"], s["versions"]))
    cfg = _load(CONFIG, game)
    report["fix_f"] = fix_f.sections_from(s["versions"], entries, s["parent"], cfg)
    messages = meta_messages(report, s["parent"], cfg)
    return {"game": game, "round": s["round"], "parent": s["parent"].version, "chars_23": sent,
            "chars": sum(len(m["content"]) for m in messages),
            "section_chars": {k: len(v["text"]) for k, v in report["fix_f"].items()},
            "parent_levels": [e["levels_completed"] for e in s["entry"]["episodes"]],
            "parent_level1_scores": [e["level1_score"] for e in s["entry"]["episodes"]],
            "archive_shown": report["fix_f"]["skill_archive"]["data"], "entries": entries, "messages": messages}


def inputs(out: str) -> None:
    for game in ROUNDS:
        made = build(game)
        _write(os.path.join(out, f"input_{game}.json"), made)
        print(f"{game}: round {made['round']}, parent {made['parent']} (levels {made['parent_levels']}, Level-1 scores "
              f"{made['parent_level1_scores']}); rebuilt = #23's {made['chars_23']} chars; with Fix F {made['chars']} "
              f"(sections {made['section_chars']}); archive shown {made['archive_shown']['shown']}")


def one_draw(game: str, index: int, messages: list[dict[str, str]], cfg: dict[str, Any], out: str) -> str:
    from evolve import loop
    from evolve.propose import parse_meta_payload

    path = os.path.join(out, "outputs", f"{game}_{index:02d}.json")
    if _read(path) is not None:
        return f"{game}_{index:02d}: already saved"
    started = time.monotonic()
    response = loop.make_client(cfg, "meta").complete(messages, max_tokens=int(cfg["meta"]["max_tokens"]))
    data: dict[str, Any] = {"game": game, "index": index, "model": cfg["meta"]["model"],
                            "temperature": cfg["meta"]["temperature"], "reply": response.text,
                            "tokens_in": response.tokens_in, "tokens_out": response.tokens_out,
                            "finish_reason": response.raw_finish_reason, "seconds": round(time.monotonic() - started, 1)}
    try:
        payload = parse_meta_payload(response.text)
        data["analysis"], data["edits"] = str(payload.get("analysis", "")), payload["edits"]
    except ValueError as error:
        data.update(analysis="", edits=[], parse_error=str(error))
    _write(path, data)
    return f"{game}_{index:02d}: {len(data['edits'])} edits, {data['tokens_out']} tokens out, {data['seconds']}s"


def draw(out: str, n: int, workers: int) -> int:
    from evolve_run import redact, stage_preflight

    made = {g: _read(os.path.join(out, f"input_{g}.json")) for g in ROUNDS}
    cfg = _load(CONFIG, "ls20")
    stage_preflight(cfg)
    failed = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(one_draw, g, i, made[g]["messages"], cfg, out) for i in range(1, n + 1) for g in ROUNDS]
        for job in as_completed(jobs):
            try:
                print("  " + job.result(), flush=True)
            except Exception as error:  # noqa: BLE001 - reported; a rerun asks for it again
                failed += 1
                print(f"  a Meta call failed: {type(error).__name__}: {redact(str(error))[:200]}", flush=True)
    print(f"{failed} call(s) failed")
    return 1 if failed else 0


def one_check(game: str, index: int, out: str) -> str:
    """One output's edit set through Validate (no fact-check)."""
    from evolve import fix_f
    from evolve.analyze import load_episodes
    from evolve.compose import ComposeChecker
    from evolve.rejected import RejectedStore
    from evolve.state_change import StateChangeChecker
    from evolve.validate import validate
    from scorer import for_game

    path = os.path.join(out, "outputs", f"{game}_{index:02d}.json")
    data = _read(path)
    if data is None or "checked" in data:
        return f"{game}_{index:02d}: {'checked already' if data else 'missing'}"
    cfg, s = _load(CONFIG, game), state(game)
    cap = int(cfg["meta"]["max_edits"])
    edits = [dict(e, source="meta") if isinstance(e, dict) else {"raw": e, "source": "meta"} for e in data["edits"][:cap]]
    kinds = [fix_f.edit_kind(e) for e in edits]
    result: dict[str, Any] = {"kinds": kinds, "over_cap": len(data["edits"]) - len(edits)}
    if {"compose", "archive import"} & set(kinds):  # the other outputs have nothing of Fix F to check
        episodes = load_episodes(s["entry"])
        folder = tempfile.mkdtemp(prefix="i25_")
        try:
            store = RejectedStore(os.path.join(folder, "rejected_edits.jsonl"))
            with open(os.path.join(s["root"], "rejected_edits.jsonl"), encoding="utf-8") as handle:
                for entry in (json.loads(line) for line in handle if line.strip()):
                    if entry["round"] < s["round"]:
                        store.add(entry)
            states = StateChangeChecker(cfg, episodes, for_game(cfg["game"]).read_state)
            archive = {e["id"]: e for e in _read(os.path.join(out, f"input_{game}.json"))["entries"]}
            _child, passed, dropped, info = validate(
                s["parent"], edits, episodes, cfg, "replay", s["round"], log=lambda _m: None, rejected=store,
                state_checker=states, skill_archive=archive, compose_checker=ComposeChecker(cfg, episodes, states.regions))
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        result |= {
            "passed": [{"id": p["id"], "what": p["what"], "kind": fix_f.edit_kind(p["edit"])} for p in passed],
            "dropped": [{"id": d["id"], "what": d["what"], "kind": fix_f.edit_kind(d["edit"]), "stage": d["stage"],
                         "reason": d["reason"]} for d in dropped],
            "compose": info["compose"], "exempt": (info.get("repeat") or {}).get("exempt")}
    data["checked"] = result
    _write(path, data)
    return f"{game}_{index:02d}: {kinds}; " + "; ".join(
        f"{d['what']}: {d['stage']}" for d in result.get("dropped", []) if d["kind"] in ("compose", "archive import"))


def check(out: str, n: int, procs: int) -> int:
    failed = 0
    with ProcessPoolExecutor(max_workers=procs) as pool:
        jobs = {pool.submit(one_check, g, i, out): f"{g}_{i:02d}" for i in range(1, n + 1) for g in ROUNDS}
        for job in as_completed(jobs):
            try:
                print("  " + job.result(), flush=True)
            except Exception as error:  # noqa: BLE001 - reported; a rerun checks it again
                failed += 1
                print(f"  {jobs[job]}: check failed: {type(error).__name__}: {error}", flush=True)
    return 1 if failed else 0


def table(out: str, n: int) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    for game in ROUNDS:
        made = _read(os.path.join(out, f"input_{game}.json"))
        got = [d for d in (_read(os.path.join(out, "outputs", f"{game}_{i:02d}.json")) for i in range(1, n + 1)) if d]
        done = [d for d in got if "checked" in d]
        kinds: Counter = Counter(k for d in done for k in d["checked"]["kinds"])
        drops: Counter = Counter((d["kind"], d["stage"]) for o in done for d in o["checked"].get("dropped", []))
        passes: Counter = Counter(p["kind"] for o in done for p in o["checked"].get("passed", []))
        results = [r for o in done for r in (o["checked"].get("compose") or {}).get("results", [])]
        rows[game] = {
            "round": made["round"], "parent": made["parent"], "parent_levels": made["parent_levels"],
            "chars_23": made["chars_23"], "chars": made["chars"], "section_chars": made["section_chars"],
            "outputs": len(got), "checked": len(done), "parse_errors": sum(1 for d in got if d.get("parse_error")),
            "model": sorted({d["model"] for d in got}), "edits_by_type": dict(kinds),
            "outputs_with_compose": sum("compose" in d["checked"]["kinds"] for d in done),
            "outputs_with_import": sum("archive import" in d["checked"]["kinds"] for d in done),
            "compose_check": dict(Counter(r["verdict"] for r in results)),
            "compose_flags": dict(Counter(f for r in results for f in r["flags"])),
            "passed": dict(passes),
            "dropped": {f"{k}: {stage}": c for (k, stage), c in sorted(drops.items()) if k in ("compose", "archive import")},
            "composed": sorted({f"{r['name']} ({' + '.join(r['parts'])}): {r['verdict']}" for r in results})}
    _write(os.path.join(out, "table.json"), rows)
    lines = ["| game | input (#23) | outputs (unreadable) | edits by type | outputs with a compose edit / an import | compose "
             "edits proposed → reached the compose check → passed it | passed every check: compose / import | where the "
             "others were dropped |", "|---|---|---|---|---|---|---|---|"]
    for game, r in rows.items():
        types = ", ".join(f"{k} {v}" for k, v in sorted(r["edits_by_type"].items(), key=lambda kv: -kv[1]))
        lines.append(
            f"| {game} | round {r['round']}, parent {r['parent']} | {r['outputs']} ({r['parse_errors']}) | {types} | "
            f"{r['outputs_with_compose']} / {r['outputs_with_import']} | {r['edits_by_type'].get('compose', 0)} → "
            f"{sum(r['compose_check'].values())} → {r['compose_check'].get('ok', 0)}"
            + (f" (+{r['compose_check']['unverifiable']} unverifiable)" if r["compose_check"].get("unverifiable") else "")
            + f" | {r['passed'].get('compose', 0)} / {r['passed'].get('archive import', 0)} | "
            f"{'; '.join(f'{k} {v}' for k, v in r['dropped'].items()) or '–'} |")
    with open(os.path.join(out, "table.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    for game, r in rows.items():
        print(f"{game}: flags {r['compose_flags']}; composed: {r['composed']}")
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("step", choices=("inputs", "draw", "check", "table"))
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--procs", type=int, default=6)
    parser.add_argument("--out", default=OUT)
    args = parser.parse_args(argv)
    if args.step == "inputs":
        inputs(args.out)
    elif args.step == "draw":
        return draw(args.out, args.n, args.workers)
    elif args.step == "check":
        return check(args.out, args.n, args.procs)
    else:
        table(args.out, args.n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
