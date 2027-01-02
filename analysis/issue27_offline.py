"""Issue #27, before the run: the three offline tests of Fix G (no game is
played by a model here).

    python -m analysis.issue27_offline inputs
    python -m analysis.issue27_offline draw [--workers 5]      # model calls
    python -m analysis.issue27_offline check [--procs 2]       # Validate, no model
    python -m analysis.issue27_offline blind                   # G2: replies without their condition, for reading
    python -m analysis.issue27_offline table

G1  The Meta inputs of #25's vc33 rounds 6-15 (parent v5 in all of them),
    rebuilt from the saved analysis (the length must be the one #25 recorded),
    with Fix G's sections and prompt lines added; two draws each = 20.
    Counted: every edit of a prompt, applied alone to v5: is it dropped as
    `protected_text`? STOP if more than half are.
G2  Every ls20 episode of #25 (evolve run and final check) in which the block
    stepped on the switch on Level 1. The episode is replayed through the real
    player loop with the recorded replies up to the turn after the first touch,
    once with #25's config and once with #27's, and that turn's message is
    sent to the player model once per condition.
    A reply LINKS the two changes if it says that the change of the region at
    rows 55-60, cols 3-8, or part of it (by place, or as the bottom-left
    pattern; a first touch changes rows 57-58), came from
    where the block went (the cell (30, 19), or the object there), or sets out
    to test that. Repeating both facts apart does not count.
    Two counts: a fixed text rule (`links`), and a reading of the replies in
    shuffled order without their condition (`blind`; a reply that quotes the
    block gives its condition away, which is reported).
    "Clearly more common" = one-sided exact McNemar p <= 0.05 on the pairs,
    by the reading. STOP otherwise.
G2b (2027-01-01, the owner's decision after G2 met its stop rule.) The same
    test with the stronger instruction (`key_changes_ask`): the turn message
    ends by asking for a first line on what a listed change could mean and
    which action would test it. Same 26 episodes, both conditions drawn
    again. Fixed before the first reply:
    - the same rule for LINKS and the same limit, STOP if p > 0.05;
    - because copying the block into the asked line can meet that rule, a
      second, stricter count, TESTS: the reply sets out to test the link, i.e.
      its text, code or notes name an action or a move whose purpose is to see
      whether the region changes again (or what it does), or it looks at the
      region after such a move. Restating the block, or a guess about it
      without a test, does not count. The fix is called effective only if this
      count too is clearly higher (same limit);
    - the replies must still have a code block as often as without it.
    The readings are made from shuffled replies without their condition; the
    asked line often gives it away, so the reading is not really blind here.
G3  The Meta input a run starting from ft09's start harness gets in round 1,
    from #23's five control episodes of that harness (seeds 6-10, Level 1
    cleared in all, Level 2 in none); 20 draws. An output passes both checks
    if an edit of a named skill does the same on Level 1 and works from a
    saved Level 2 state. STOP if none does.
    CHANGED after the first six outputs had been checked: the other-level
    check ran a new skill only with the player's old calls and the edit's own
    test. An output "passed" because its test clicked Level 1's positions on
    Level 2, which the old skill does too, and skills that take positions as
    arguments were never called with the Level 2 positions their own prompt
    text gives. Now those calls are tried, and what the old skill does as well
    does not count (evolve/general_skills.py: Level1Checker.later). Both
    counts are in the table: `outputs_passing_both` and `first_rule`.

All three use the live run's sections (Fix F's too: it stays on), models and
settings (config_evolve_27.yaml). Resumable: what is saved is not requested or
checked again. The endpoint and key come from QWEN_BASE_URL / QWEN_API_KEY and
are never written.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import random
import re
import shutil
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from math import comb
from typing import Any

os.environ.setdefault("OPERATION_MODE", "offline")

import numpy as np  # noqa: E402

from analysis.issue25_replay import _load, _read, _write  # noqa: E402

CONFIG, OLD = "config_evolve_27.yaml", "config_evolve_25.yaml"
OUT = "results/issue27/offline"
G1_ROUNDS = range(6, 16)
CONDITIONS = {"without": OLD, "with": CONFIG}


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


def vc33_state(n: int) -> dict[str, Any]:
    from evolve.harness import load_harness

    root = "runs/vc33-v10"
    archive = _read(os.path.join(root, "archive.json"))
    parent = next(r["parent_after"] for r in archive["rounds"] if r["round"] == n - 1)
    versions = [v for v in archive["versions"] if v["round"] < n]
    return {"root": root, "round": n, "versions": versions, "parent": load_harness(parent, os.path.join(root, "harnesses")),
            "entry": next(v for v in versions if v["version"] == parent)}


def g1_inputs(out: str) -> None:
    from evolve import fix_g
    from evolve.harness import load_harness
    from evolve.propose import meta_messages

    made_general = None
    for n in G1_ROUNDS:
        s = vc33_state(n)
        reports = os.path.join(s["root"], "reports", f"round_{n}")
        report = _read(os.path.join(reports, "analysis.json"))
        attempts = _read(os.path.join(reports, "attempts.json"))
        attempts = attempts["attempts"] if isinstance(attempts, dict) else attempts
        sent = attempts[0]["meta"]["prompt_chars"]
        rebuilt = sum(len(m["content"]) for m in meta_messages(report, s["parent"], _load(OLD, "vc33")))
        if rebuilt != sent or s["parent"].version != "v5":
            raise SystemExit(f"vc33 round {n}: parent {s['parent'].version}, rebuilt {rebuilt} characters, #25 sent {sent}")
        cfg = _load(CONFIG, "vc33")
        if made_general is not None:  # the same parent and episodes: the skills' survey is the same
            cfg = dict(cfg, fix_g=cfg["fix_g"] | {"general_skills": False})
        made = fix_g.sections(s["versions"], lambda v: load_harness(v, os.path.join(s["root"], "harnesses")), s["parent"], cfg)
        made_general = made.pop("general", made_general)
        report["fix_g"] = made | {"general": made_general}
        messages = meta_messages(report, s["parent"], _load(CONFIG, "vc33"))
        _write(os.path.join(out, "g1", f"input_{n:02d}.json"), {
            "round": n, "parent": "v5", "chars_25": sent, "chars": sum(len(m["content"]) for m in messages),
            "protected": made["protected"]["data"], "general_named": made_general["names"], "messages": messages})
        print(f"G1 round {n}: {sent} -> {sum(len(m['content']) for m in messages)} chars; "
              f"{len(made['protected']['data'])} protected lines; skills named {made_general['names']}", flush=True)


def g3_state() -> dict[str, Any]:
    """The start harness as v0 with the control's episodes as its round 0."""
    from evolve.score import summarise
    from evolve.harness import load_harness
    from evolve_run import start_from

    cfg = _load(CONFIG, "ft09")
    folder = tempfile.mkdtemp(prefix="i27g3_")
    start_from("baselines/issue27_start_ft09", folder)
    v0 = load_harness("v0", os.path.join(folder, "harnesses"))
    shutil.rmtree(folder, ignore_errors=True)
    rows = _read("runs/control_v8/ft09/reports/round_0/episodes.json")
    entry = {"version": "v0", "parent": None, "round": 0, "episodes": rows, "gate": {"decision": "baseline"}, **summarise(rows)}
    return {"cfg": cfg, "parent": v0, "entry": entry, "versions": [entry], "round": 1}


def g3_inputs(out: str) -> None:
    from evolve import analyze as analyze_mod
    from evolve import fix_f, fix_g, skill_archive
    from evolve.propose import meta_messages

    from scorer import parts_disclosed

    s = g3_state()
    cfg, v0 = s["cfg"], s["parent"]
    report = analyze_mod.analyze(v0, s["entry"], s["versions"], game=cfg["game"], disclose=parts_disclosed(cfg))
    entries = skill_archive.build(s["versions"], lambda _v: v0, tests={})
    report["fix_f"] = fix_f.sections_from(s["versions"], entries, v0, cfg)
    report["fix_g"] = fix_g.sections(s["versions"], lambda _v: v0, v0, cfg)
    messages = meta_messages(report, v0, cfg)
    _write(os.path.join(out, "g3", "input.json"), {
        "chars": sum(len(m["content"]) for m in messages), "named": fix_g.named_of(report), "entries": entries,
        "protected": report["fix_g"]["protected"]["data"], "general": report["fix_g"]["general"], "messages": messages})
    print(f"G3: {sum(len(m['content']) for m in messages)} chars; named {fix_g.named_of(report)}; "
          f"{len(report['fix_g']['protected']['data'])} protected lines", flush=True)


class _Recorded:
    """Gives an episode's recorded replies back, then stops it at `turn` and
    keeps the message that turn would send."""

    class Stop(Exception):
        pass

    def __init__(self, replies: list[str], turn: int) -> None:
        self.replies, self.turn, self.n, self.messages = replies, turn, 0, None

    def complete(self, messages: list[dict[str, str]], max_tokens: int | None = None) -> Any:
        from harness.model import ModelResponse

        if self.n == self.turn:
            self.messages = messages
            raise self.Stop
        self.n += 1
        return ModelResponse(self.replies[self.n - 1], tokens_in=1, tokens_out=1, latency_ms=1)


def first_touch(records: list[dict[str, Any]], frames: Any) -> tuple[int, int] | None:
    """(turn index, action index) of the first Level-1 action that put the
    block at (30, 19) and changed the region at rows 55-60, cols 3-8."""
    for i, turn in enumerate(r for r in records if r.get("type") == "tool_call"):
        for a in turn.get("actions") or []:
            if not a["action"].startswith("ACTION") or a.get("levels_completed") or a.get("auto_reset") or a.get("frame_after") is None:
                continue
            f, g = np.asarray(frames[a["frame_before"]]), np.asarray(frames[a["frame_after"]])
            if f.shape == g.shape and (f[55:61, 3:9] != g[55:61, 3:9]).any() and (f[30:35, 19:24] != g[30:35, 19:24]).any():
                return i, a["action_index"]
    return None


def g2_inputs(out: str, folder_name: str = "g2") -> None:
    from evolve.action_loop import load_frames, read_records, run_episode
    from evolve.harness import load_harness
    from evolve.key_changes import ASK_LINE
    from evolve.replay import make_env

    made = []
    seen = 0
    for root in ("runs/ls20-v10", "runs/final_check_v10/ls20"):
        for path in sorted(glob.glob(f"{root}/trajectories/round_*/seed_*.jsonl")):
            if "frame_steps" in path:
                continue
            path = path.replace("\\", "/")
            records = read_records(path)
            seen += 1
            touch = first_touch(records, load_frames(path.replace("trajectories", "frames").replace(".jsonl", ".npz")))
            turns = [r for r in records if r.get("type") == "tool_call"]
            if touch is None or touch[0] + 1 >= len(turns):
                continue
            header = records[0]
            harness = load_harness(header["version"], "runs/ls20-v10/harnesses")
            item: dict[str, Any] = {"trajectory": path, "version": header["version"], "seed": header["seed"],
                                    "touch_turn": turns[touch[0]]["turn"], "touch_action": touch[1], "messages": {}}
            for name, config in CONDITIONS.items():
                cfg = _load(config, "ls20")
                if folder_name == "g2" and "fix_g" in cfg:
                    cfg["fix_g"]["key_changes_ask"] = False
                client = _Recorded([str(t["reply"]) for t in turns], touch[0] + 1)
                folder = tempfile.mkdtemp(prefix="i27g2_")
                try:
                    run_episode(env=make_env(cfg["game"], seed=header["seed"]), client=client, harness=harness, round_index=0,
                                episode=header["seed"], seed=header["seed"], cfg=cfg, traj_root=os.path.join(folder, "t"),
                                frame_root=os.path.join(folder, "f"), log=lambda _m: None)
                except _Recorded.Stop:
                    pass
                finally:
                    shutil.rmtree(folder, ignore_errors=True)
                item["messages"][name] = client.messages
            old, new = (item["messages"][c][1]["content"] for c in CONDITIONS)
            block = next((b for b in new.split("\n\n") if b.startswith("KEY CHANGES")), "")
            item |= {"block": block, "asked": ASK_LINE in new,
                     "same_otherwise": _status_free(new.replace(block + "\n\n", "").replace(ASK_LINE + "\n\n", "")) == _status_free(old),
                     # a first touch changes rows 57-58 only, a later one others of 55-60
                     "listed": bool(re.search(r"rows 5[5-9]–(5[5-9]|60), cols 3–8: .*\(30, 19\)", block))}
            made.append(item)
            print(f"G2 {path[5:]}: touch in turn {item['touch_turn']}, action {touch[1]}; block {len(block)} chars, "
                  f"lists it {item['listed']}; otherwise the same message {item['same_otherwise']}", flush=True)
    _write(os.path.join(out, folder_name, "inputs.json"), made)
    print(f"G2: {len(made)} episodes with a touch, of {seen}; the block lists it in {sum(i['listed'] for i in made)}; "
          f"asked in {sum(i['asked'] for i in made)}; otherwise the same in {sum(i['same_otherwise'] for i in made)}")


def _status_free(text: str) -> str:
    """A turn message without its clock."""
    return re.sub(r"\d+(\.\d+)?\s*(s|min|h)\b", "T", text)


# ---------------------------------------------------------------------------
# Model calls
# ---------------------------------------------------------------------------


def _jobs(out: str, tests: str) -> list[tuple[str, str, Any]]:
    """(kind, path of the output, messages) of every call, the tests mixed so
    that a break in the service does not fall on one of them."""
    g1 = [("meta", os.path.join(out, "g1", "outputs", f"{n:02d}_{i}.json"),
           lambda n=n: _read(os.path.join(out, "g1", f"input_{n:02d}.json"))["messages"]) for i in (1, 2) for n in G1_ROUNDS]
    g3 = [("meta", os.path.join(out, "g3", "outputs", f"{i:02d}.json"),
           lambda: _read(os.path.join(out, "g3", "input.json"))["messages"]) for i in range(1, 21)]
    g2 = []
    for folder in ("g2", "g2b"):
        items = _read(os.path.join(out, folder, "inputs.json")) or []
        g2 += [("player", os.path.join(out, folder, "outputs", f"{k:02d}_{c}.json"), lambda m=item["messages"][c]: m)
               for k, item in enumerate(items) for c in CONDITIONS if folder in tests.split(":")]
    order = g1 * ("g1" in tests.split(":")) + g2 + g3 * ("g3" in tests.split(":"))
    random.Random(27).shuffle(order)
    return order


def one_call(kind: str, path: str, messages: Any) -> str:
    from evolve import loop
    from evolve.propose import parse_meta_payload

    if _read(path) is not None:
        return f"{path}: already saved"
    cfg = _load(CONFIG, "ls20" if kind == "player" else "vc33" if "g1" in path else "ft09")
    started = time.monotonic()
    client = loop.make_client(cfg, kind)
    sent = messages()
    response = client.complete(sent, max_tokens=int(cfg["meta"]["max_tokens"])) if kind == "meta" else client.complete(sent)
    data: dict[str, Any] = {"model": cfg[kind]["model"], "temperature": cfg[kind]["temperature"], "reply": response.text,
                            "tokens_in": response.tokens_in, "tokens_out": response.tokens_out,
                            "finish_reason": response.raw_finish_reason, "seconds": round(time.monotonic() - started, 1)}
    if kind == "meta":
        try:
            payload = parse_meta_payload(response.text)
            data["analysis"], data["edits"] = str(payload.get("analysis", "")), payload["edits"]
        except ValueError as error:
            data.update(analysis="", edits=[], parse_error=str(error))
    _write(path, data)
    return f"{path[len(OUT) + 1:]}: {len(data.get('edits') or [])} edits, {data['tokens_out']} tokens out, {data['seconds']}s"


def draw(out: str, workers: int, minutes: float | None = None, tests: str = "g1:g2:g3") -> int:
    """`minutes`: start no call after that long; a rerun goes on from there."""
    from evolve_run import redact, stage_preflight

    stage_preflight(_load(CONFIG, "ls20"))
    failed = 0
    until = time.monotonic() + 60 * minutes if minutes else None
    todo = [job for job in _jobs(out, tests) if _read(job[1]) is None]

    def start(*job: Any) -> str:
        return "left for the next run" if until and time.monotonic() > until else one_call(*job)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(start, *job) for job in todo]
        for done, job in enumerate(as_completed(jobs), start=1):
            try:
                print(f"  {done}/{len(jobs)} " + job.result(), flush=True)
            except Exception as error:  # noqa: BLE001 - reported; a rerun asks for it again
                failed += 1
                print(f"  {done}/{len(jobs)} a call failed: {type(error).__name__}: {redact(str(error))[:200]}", flush=True)
    print(f"{failed} call(s) failed; {sum(_read(job[1]) is None for job in todo)} still missing")
    return 1 if failed else 0


# ---------------------------------------------------------------------------
# Checks (no model)
# ---------------------------------------------------------------------------


def _full_validate(cfg: dict[str, Any], s: dict[str, Any], edits: list[Any], items: list[dict[str, Any]], named: list[str],
                   entries: list[dict[str, Any]], store_path: str | None) -> dict[str, Any]:
    """The edit set through Validate as the live run would, but for the
    fact-check (more model calls)."""
    from evolve.analyze import load_episodes
    from evolve.compose import ComposeChecker
    from evolve.general_skills import Level1Checker
    from evolve.rejected import RejectedStore
    from evolve.state_change import StateChangeChecker
    from evolve.validate import validate
    from scorer import for_game

    episodes = load_episodes(s["entry"])
    folder = tempfile.mkdtemp(prefix="i27_")
    try:
        store = RejectedStore(os.path.join(folder, "rejected_edits.jsonl"))
        if store_path:
            with open(store_path, encoding="utf-8") as handle:
                for entry in (json.loads(line) for line in handle if line.strip()):
                    if entry["round"] < s["round"]:
                        store.add(entry)
        states = StateChangeChecker(cfg, episodes, for_game(cfg["game"]).read_state)
        level1 = Level1Checker(cfg, s["parent"], episodes, named, states.regions)
        _child, passed, dropped, info = validate(
            s["parent"], edits, episodes, cfg, "offline", s["round"], log=lambda _m: None, rejected=store,
            state_checker=states, skill_archive={e["id"]: e for e in entries},
            compose_checker=ComposeChecker(cfg, episodes, states.regions), protected=items, level1_checker=level1)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return {"passed": [{"id": p["id"], "what": p["what"], "op": p["edit"].get("op"), "target": p["edit"].get("target")} for p in passed],
            "dropped": [{"id": d["id"], "what": d["what"], "op": (d.get("edit") or {}).get("op"),
                         "target": (d.get("edit") or {}).get("target"), "stage": d["stage"], "reason": d["reason"]} for d in dropped],
            "level1": info["level1"]}


def _alone(edit: Any, parent: Any) -> tuple[Any, Any, str | None]:
    """(normalised edit, the parent with it, or the reason it cannot apply)."""
    from evolve.edits import EditError, Workspace, apply_edit, normalise

    try:
        made = normalise(edit, "meta", archive={}, compose=True, append=True)
        trial = Workspace.from_parent(parent, "offline", 1)
        apply_edit(trial, made)
        return made, trial.harness, None
    except EditError as error:
        return None, None, str(error)


def one_check(test: str, name: str, out: str, redo: bool = False) -> str:
    from evolve import protected

    path = os.path.join(out, test, "outputs", f"{name}.json")
    data = _read(path)
    if data is None or ("checked" in data and not redo):
        return f"{test} {name}: {'checked already' if data else 'missing'}"
    cfg = _load(CONFIG, "vc33" if test == "g1" else "ft09")
    cap = int(cfg["meta"]["max_edits"])
    edits = [dict(e, source="meta") if isinstance(e, dict) else {"raw": e, "source": "meta"} for e in data["edits"][:cap]]
    result: dict[str, Any] = {"over_cap": len(data["edits"]) - len(edits)}
    if test == "g1":
        n = int(name[:2])
        s, made = vc33_state(n), _read(os.path.join(out, "g1", f"input_{n:02d}.json"))
        named, entries, store = made["general_named"], [], os.path.join(s["root"], "rejected_edits.jsonl")
    else:
        s, made = g3_state(), _read(os.path.join(out, "g3", "input.json"))
        named, entries, store = made["named"], made["entries"], None
    items = [dict(x, key=protected.key(x["line"])) for x in made["protected"]]
    rows = []
    for edit in edits:
        if str(edit.get("target", "")).lower().rstrip("s") != "prompt":
            continue
        normal, harness, why = _alone(edit, s["parent"])
        row = {"op": edit.get("op"), "name": edit.get("name")}
        if normal is None:
            rows.append(row | {"result": "does not apply", "why": why})
            continue
        ok, message = protected.check(s["parent"], harness, items)
        rows.append(row | {"result": "kept" if ok else "protected_text", "why": message,
                           "on_level": len(re.findall(r"on level \d+\s*:", str(edit.get("content") or ""), re.IGNORECASE))})
    result["prompt_edits"] = rows
    if test == "g3":  # each edit of a named skill on its own: both checks
        from evolve.analyze import load_episodes
        from evolve.general_skills import Level1Checker, calls_for, call_at, level_states, texts_of
        from evolve.state_change import every_step_regions

        episodes = load_episodes(s["entry"])
        checker = Level1Checker(cfg, s["parent"], episodes, named, every_step_regions(episodes))
        checker.texts = texts_of([_alone(e, s["parent"])[0] for e in edits])
        singles = []
        for edit in edits:
            normal, harness, why = _alone(edit, s["parent"])
            if normal is None or not checker.applies_to(normal):
                continue
            got = checker.check(normal, harness)
            # the first rule: the player's calls, else the test snippet as it is
            first = False
            for i, state in enumerate(level_states(episodes, 2, normal["name"], checker.limit)):
                calls = calls_for(normal["name"], harness, checker.recorded, 2)
                codes = [calls[i % len(calls)]] * bool(calls) + [str(normal.get("test") or "")] * bool(normal.get("test"))
                first = first or any(call_at(harness, c, normal["name"], state, cfg, checker.regions)["result"] == "works" for c in codes)
            singles.append({"name": normal["name"], "level1": got["verdict"], "summary": got["summary"], "later": got["later"],
                            "fixed_after": got["fixed"], "first_rule": got["verdict"] == "same" and first, "both": got["verdict"] == "same" and any(r["works"] for r in got["later"].values())})
        result["named_edits"] = singles
    result["validate"] = _full_validate(cfg, s, edits, items, named, entries, store)
    data["checked"] = result
    _write(path, data)
    if test == "g1":
        return f"g1 {name}: prompt edits {[(r['op'], r['result']) for r in rows]}"
    return f"g3 {name}: named-skill edits {[(r['name'], r['level1'], 'L2 works' if r['both'] else 'no') for r in result['named_edits']]}"


def check(out: str, procs: int, redo: bool = False) -> int:
    names = [("g1", f"{n:02d}_{i}") for n in G1_ROUNDS for i in (1, 2)] + [("g3", f"{i:02d}") for i in range(1, 21)]
    failed = 0
    with ProcessPoolExecutor(max_workers=procs) as pool:
        jobs = {pool.submit(one_check, t, n, out, redo): f"{t} {n}" for t, n in names}
        for job in as_completed(jobs):
            try:
                print("  " + job.result(), flush=True)
            except Exception as error:  # noqa: BLE001 - reported; a rerun checks it again
                failed += 1
                print(f"  {jobs[job]}: check failed: {type(error).__name__}: {error}", flush=True)
    return 1 if failed else 0


# ---------------------------------------------------------------------------
# G2: which replies link the two changes
# ---------------------------------------------------------------------------

REGION = re.compile(r"rows?\s*5[5-9]|rows?\s*60|55\s*[-–:]\s*6[01]|cols?\s*3\s*[-–:]\s*[89]|bottom[- ]left|lower[- ]left", re.IGNORECASE)
PLACE = re.compile(r"\(?\b30\s*,\s*19\b|\b19\s*,\s*30\b|rows?\s*3[0-4]|cols?\s*(19|2[0-3])\b|\b(enter|stepp?|touch|reach|land|mov|pass|cross|stand)\w*\b"
                   r"[^.\n]{0,60}\b(object|cell|tile|switch|marker|plus|pattern|shape|it|there)\b", re.IGNORECASE)
CAUSE = re.compile(r"\b(caus|trigger|toggl|rotat|because|when(ever)?|each time|every time|after|result|chang\w+ (when|as|on)|link|respon|"
                   r"activat|flip|cycl|test (if|whether|that)|see if|check (if|whether))\w*", re.IGNORECASE)


def links(reply: str) -> bool:
    """The fixed rule: within two neighbouring sentences the reply names the
    region, the place or a move onto something, and a word that ties them."""
    parts = [p for p in re.split(r"(?<=[.!?])\s+|\n+", reply) if p.strip()]
    for i in range(len(parts)):
        text = " ".join(parts[i:i + 2])
        if REGION.search(text) and PLACE.search(text) and CAUSE.search(text):
            return True
    return False


def blind(out: str, folder: str = "g2") -> None:
    items = _read(os.path.join(out, folder, "inputs.json"))
    names = [f"{k:02d}_{c}" for k in range(len(items)) for c in CONDITIONS]
    random.Random(2027 if folder == "g2" else 20270101).shuffle(names)
    key, pages = {}, []
    for i, name in enumerate(names, start=1):
        data = _read(os.path.join(out, folder, "outputs", f"{name}.json"))
        key[str(i)] = name
        pages.append(f"===== reply {i} =====\n{data['reply'] if data else '(missing)'}\n")
    _write(os.path.join(out, folder, "blind_key.json"), key)
    with open(os.path.join(out, folder, "blind_replies.txt"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(pages))
    print(f"{len(names)} replies in blind_replies.txt; write the numbers of those that link the changes to blind_reading.json "
          "as {\"links\": [..]} before opening blind_key.json")


def mcnemar(only_with: int, only_without: int) -> float:
    """One-sided exact p: the link more often with the block."""
    n = only_with + only_without
    return sum(comb(n, k) for k in range(only_with, n + 1)) / 2 ** n if n else 1.0


def g2_table(out: str, folder: str) -> dict[str, Any]:
    """The pairs of one G2 test: by the text rule (`rule`), the reading of the
    shuffled replies (`read`) and, in G2b, the stricter reading (`tests`)."""
    from evolve.action_loop import extract_code
    from evolve.key_changes import answered

    items = _read(os.path.join(out, folder, "inputs.json")) or []
    reading = _read(os.path.join(out, folder, "blind_reading.json")) or {}
    key = _read(os.path.join(out, folder, "blind_key.json")) or {}
    found = {how: {key[str(i)] for i in reading[name]} for how, name in (("read", "links"), ("tests", "tests")) if name in reading}
    pairs = []
    for k, item in enumerate(items):
        got = {c: _read(os.path.join(out, folder, "outputs", f"{k:02d}_{c}.json")) for c in CONDITIONS}
        if all(got.values()):
            pairs.append({"listed": item["listed"], "quotes": "key change" in got["with"]["reply"].lower(),
                          "answered": answered(got["with"]["reply"]),
                          **{f"code_{c}": bool((extract_code(d["reply"]) or "").strip()) for c, d in got.items()},
                          **{f"rule_{c}": links(d["reply"]) for c, d in got.items()},
                          **{f"{how}_{c}": f"{k:02d}_{c}" in names for how, names in found.items() for c in CONDITIONS}})
    made: dict[str, Any] = {"episodes": len(items), "pairs": len(pairs), "block_lists_the_change": sum(p["listed"] for p in pairs),
                            "replies_naming_the_block": sum(p["quotes"] for p in pairs),
                            "replies_beginning_with_the_line": sum(p["answered"] for p in pairs),
                            "replies_with_code": {c: sum(p[f"code_{c}"] for p in pairs) for c in CONDITIONS}}
    for how in ("rule", *found):
        only_with = sum(p[f"{how}_with"] and not p[f"{how}_without"] for p in pairs)
        only_without = sum(p[f"{how}_without"] and not p[f"{how}_with"] for p in pairs)
        made[how] = {"with": sum(p[f"{how}_with"] for p in pairs), "without": sum(p[f"{how}_without"] for p in pairs),
                     "only_with": only_with, "only_without": only_without, "p": round(mcnemar(only_with, only_without), 7)}
    made["stop"] = made["read"]["p"] > 0.05 if "read" in made else None
    return made


def table(out: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    g1 = [d for d in (_read(p) for p in sorted(glob.glob(os.path.join(out, "g1", "outputs", "*.json")))) if d]
    rows = [r for d in g1 for r in d.get("checked", {}).get("prompt_edits", [])]
    lost = sum(r["result"] == "protected_text" for r in rows)
    result["G1"] = {
        "outputs": len(g1), "checked": sum("checked" in d for d in g1), "unreadable": sum(bool(d.get("parse_error")) for d in g1),
        "prompt_edits": len(rows), "by_op_and_result": {f"{o}: {r}": n for (o, r), n in sorted(Counter((str(x["op"]), x["result"]) for x in rows).items())},
        "protected_text": lost, "share": round(lost / len(rows), 3) if rows else None, "stop": bool(rows) and lost > len(rows) / 2,
        "outputs_with_append": sum(any(r["op"] == "append" for r in d.get("checked", {}).get("prompt_edits", [])) for d in g1),
        "validate_stages": dict(Counter(x["stage"] for d in g1 for x in d.get("checked", {}).get("validate", {}).get("dropped", []))),
        "outputs_with_a_passed_edit": sum(bool(d.get("checked", {}).get("validate", {}).get("passed")) for d in g1)}

    result["G2"] = g2_table(out, "g2")
    if os.path.exists(os.path.join(out, "g2b", "inputs.json")):
        result["G2b"] = g2_table(out, "g2b")

    g3 = [d for d in (_read(p) for p in sorted(glob.glob(os.path.join(out, "g3", "outputs", "*.json")))) if d]
    done = [d["checked"] for d in g3 if "checked" in d]
    singles = [r for d in done for r in d["named_edits"]]
    both = sum(any(r["both"] for r in d["named_edits"]) for d in done)
    result["G3"] = {
        "outputs": len(g3), "checked": len(done), "unreadable": sum(bool(d.get("parse_error")) for d in g3),
        "outputs_with_an_edit_of_a_named_skill": sum(bool(d["named_edits"]) for d in done), "named_edits": len(singles),
        "level1": dict(Counter(r["level1"] for r in singles)), "edits_passing_both": sum(r["both"] for r in singles),
        "outputs_passing_both": both, "first_rule": sum(any(r["first_rule"] for r in d["named_edits"]) for d in done), "stop": bool(done) and both == 0,
        "by_skill": {n: dict(Counter("both" if r["both"] else r["level1"] for r in singles if r["name"] == n)) for n in sorted({r["name"] for r in singles})},
        "no_fixed_positions_after": sum(not r["fixed_after"] for r in singles),
        "validate_stages": dict(Counter(x["stage"] for d in done for x in d["validate"]["dropped"])),
        "outputs_where_such_an_edit_passes_validate": sum(any(p["target"] == "skill" and any(r["both"] and r["name"] in p["what"] for r in d["named_edits"])
                                                             for p in d["validate"]["passed"]) for d in done)}
    _write(os.path.join(out, "table.json"), result)
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("step", choices=("inputs", "draw", "check", "blind", "table"))
    parser.add_argument("--tests", default="g1:g2:g3", help="for inputs, draw and blind; also g2b")
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--minutes", type=float, default=None, help="for draw")
    parser.add_argument("--redo", action="store_true", help="check: also outputs already checked")
    parser.add_argument("--procs", type=int, default=2)
    parser.add_argument("--out", default=OUT)
    args = parser.parse_args(argv)
    if args.step == "inputs":
        for test in args.tests.split(":"):
            {"g1": g1_inputs, "g2": g2_inputs, "g2b": lambda out: g2_inputs(out, "g2b"), "g3": g3_inputs}[test](args.out)
    elif args.step == "draw":
        return draw(args.out, args.workers, args.minutes, args.tests)
    elif args.step == "check":
        return check(args.out, args.procs, args.redo)
    elif args.step == "blind":
        blind(args.out, "g2b" if args.tests == "g2b" else "g2")
    else:
        table(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
