"""Cluster preflight for the smoke job (issue #14): `evolve_run.py --stage smoke`.

Run inside an sbatch job on a compute node, before the real run. It checks
what the real run depends on there:

1. the game loads and steps (from environment_files/, no ARC API needed);
2. the model endpoint answers from this node (both roles, with the fallback
   model if the configured one is down);
3. one short real episode runs, a checkpoint is written, the run stops, and a
   second run with the same state file picks it up: the finished seed is not
   replayed, the cut-off one is, and each seed ends up in the archive once.
4. (#20, with `fix_c` on) the Meta LLM input built from those episodes has
   the precedence paragraph once and each episode's labelled sections. It
   is built, not sent, and saved as <run dir>/smoke_meta_input.txt.
5. (#22, with `fix_d` on) the same input has D1's lines and sentence (also
   checked on #20's saved episodes), the claims-review paragraph, and, with
   Run B's start harness as the parent, the "unverified" header; that input
   is sent to the Meta LLM once and the reply's claims_review must parse.
6. (#24, with `fix_e` on) on #20's saved round 0: a planted "fill the bar"
   edit goes through Validate with a real extraction call; its goal_state
   claim must be extracted and the edit dropped as contradicted_goal; the
   same edit again must be a repeat, its corrected version must not be.

The GPU check of the issue applies "if the model runs on the node". It does
not: the model is called over an API, so the job requests no GPU and the check
is reported as not applicable.

Exit code 0 if every check passed, 1 otherwise. A report is written to
<run dir>/smoke_report.json.
"""

from __future__ import annotations

import copy
import os
import platform
import shutil
import socket
import sys
import threading
import time
from typing import Any, Callable

from harness.model import AbortExperiment
from evolve.checkpoint import STATE_FILE, Checkpoint, RunLock, StopRun, read_json, write_json_atomic


class _StopAfterFirstEpisode(Checkpoint):
    def episode_done(self, *args: Any, **kwargs: Any) -> None:
        super().episode_done(*args, **kwargs)
        self.request_stop("smoke test: stop after the first finished episode", grace_s=900)


def main(cfg: dict[str, Any], root: str, log: Callable[[str], None], redact: Callable[[str], str]) -> int:
    from evolve import loop
    from evolve.replay import make_env

    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool | None, detail: str) -> None:
        mark = "n/a " if ok is None else "PASS" if ok else "FAIL"
        checks.append({"check": name, "result": mark.strip(), "detail": detail})
        log(f"  [{mark}] {name}: {detail}")

    log(f"smoke test on {socket.gethostname()} (SLURM job {os.environ.get('SLURM_JOB_ID')}), "
        f"python {platform.python_version()}, run dir {root}")
    check("gpu visible", None, "the model is called over an API; the job requests no GPU")

    # 1. the game
    try:
        from arcengine.enums import GameAction

        env = make_env(cfg["game"], seed=1)
        frame = env.reset()
        first = [list(map(int, row)) for row in frame.frame[-1]]
        moved = False
        for action in list(frame.available_actions or [])[:4]:
            # A click needs a place to land (#15: ft09 and vc33 have only
            # ACTION6): try a coarse grid of spots until one changes the frame.
            spots = [{"x": x, "y": y} for y in range(4, 64, 8) for x in range(4, 64, 8)] if int(action) == 6 else [None]
            for data in spots:
                frame = env.step(GameAction.from_id(int(action)), data=data)
                moved = moved or [list(map(int, row)) for row in frame.frame[-1]] != first
                if moved:
                    break
        check("game loads and steps", moved,
              f"{cfg['game']} from environment_files (OPERATION_MODE={os.environ.get('OPERATION_MODE', 'normal')}); "
              f"a frame changed after an action: {moved}")
    except Exception as error:  # noqa: BLE001 - a failed check, reported
        check("game loads and steps", False, f"{type(error).__name__}: {error}")
    check("ARC-AGI-3 API reachable", None,
          "not used: the game runs from the local environment files, as in #9 and #12 (no ARC_API_KEY was given)")

    # 2. the model endpoint
    cfg = copy.deepcopy(cfg)
    try:
        from evolve_run import stage_preflight

        notes = stage_preflight(cfg)
        check("model endpoint reachable", True,
              f"player {cfg['player']['model']}, meta {cfg['meta']['model']}"
              + (f"; {'; '.join(notes)}" if notes else ""))
    except AbortExperiment as error:
        check("model endpoint reachable", False, redact(str(error))[:300])
        return _finish(root, checks, log)

    # 3. a short episode, a checkpoint, a resume
    # #16: all of the config's seeds start at once, as in the run, and the
    # action record and the two new Validate checks are checked too.
    from evolve.action_loop import action_record_cfg

    issue16 = action_record_cfg(cfg) is not None
    small = copy.deepcopy(cfg)
    small["seeds"] = [int(s) for s in cfg["seeds"]] if issue16 else [1, 2]
    small["parallel_episodes"] = len(small["seeds"]) if issue16 else 1
    small["budget"] |= {"max_turns": 3, "max_actions": 12}
    small["meta"]["enabled"] = False
    if os.path.exists(root):
        shutil.rmtree(root)
    paths = loop.Paths(root, title="smoke test")
    seen: dict[int, list[str]] = {}
    lock = RunLock(root)
    try:
        lock.acquire()
        first_part = _StopAfterFirstEpisode(root, small, log=log)
        factory = held_factory(lambda seed: loop.make_client(small, "player", seed=seed), seen,
                               small["seeds"][0], first_part.stop_event if issue16 else None)
        started = time.monotonic()
        try:
            loop.run(small, paths, 0, factory, None, log=log, ckpt=first_part)
            check("run stops on request", False, "the run did not stop after the first episode")
        except StopRun as stop:
            first_part.finish("paused", stop.reason)
            check("run stops on request", True, f"{stop.reason}; {time.monotonic() - started:.0f}s")
        finally:
            first_part.disarm()
            lock.release()
        state = read_json(os.path.join(root, STATE_FILE)) or {}
        done_first = sorted(state.get("seeds_done") or [])
        started_seeds = [s for s in small["seeds"]
                         if os.path.exists(os.path.join(paths.trajectories, "round_0", f"seed_{s}.jsonl"))]
        expect_first = bool(done_first) and set(done_first) < set(small["seeds"]) if issue16 else done_first == [1]
        check("checkpoint written", state.get("status") == "paused" and expect_first,
              f"run_state.json: status {state.get('status')}, round {state.get('round')}, stage "
              f"{state.get('stage')}, seeds done {state.get('seeds_done')}")
        if issue16:
            check(f"{len(small['seeds'])} seeds start at once", started_seeds == small["seeds"],
                  f"trajectories started for seeds {started_seeds} in the first part (parallel "
                  f"{small['parallel_episodes']}); finished before the stop: {done_first}")

        lock.acquire()
        second_part = Checkpoint(root, small, log=log)
        try:
            archive = loop.run(small, paths, 0, factory, None, log=log, ckpt=second_part)
            second_part.finish("finished", "all rounds done")
        finally:
            second_part.disarm()
            lock.release()
        state = read_json(os.path.join(root, STATE_FILE)) or {}
        seeds = [e["seed"] for e in archive["versions"][0]["episodes"]]
        played = [(c["round"], c["seed"]) for c in state["completed"] if c["unit"] == "episode"]
        replayed = [r["seed"] for r in state["replayed_after_cutoff"]]
        cut = sorted(set(small["seeds"]) - set(done_first))
        ok = (seeds == small["seeds"] and sorted(played) == [(0, s) for s in small["seeds"]]
              and sorted(replayed) == cut and state["status"] == "finished" and len(state["segments"]) == 2
              and not os.path.exists(lock.path))
        check("--resume picks the checkpoint up", ok,
              f"archive seeds {seeds}; episodes played {played}; replayed after the cut {sorted(replayed)} "
              f"(expected {cut}); status {state['status']}; parts {len(state['segments'])}; lock gone "
              f"{not os.path.exists(lock.path)}")
        episode = archive["versions"][0]["episodes"][0]
        check("one short episode ran", episode["turns"] >= 1 and episode["tokens_in"] > 0,
              f"seed {episode['seed']}: {episode['turns']} turns, {episode['actions_used']} actions, "
              f"{episode['tokens_in'] + episode['tokens_out']} tokens, {episode['wall_time_s']}s, "
              f"model {episode.get('player_model')}")
        if issue16:
            _issue16_checks(small, root, archive, seen, check)
        _issue20_checks(cfg, root, paths, archive, check)
        _issue22_checks(cfg, root, paths, archive, check, lambda: loop.make_client(cfg, "meta"))
        _issue24_checks(cfg, root, check, lambda: loop.make_client(cfg, "meta"))
    except Exception as error:  # noqa: BLE001 - a failed check, reported
        lock.release()
        check("short episode + checkpoint + resume", False, redact(f"{type(error).__name__}: {error}")[:300])
    return _finish(root, checks, log)


HOLD_MAX_S = 300.0


def held_factory(make: Callable[[int], Any], seen: dict[int, list[str]], first_seed: int,
                 stop: threading.Event | None) -> Callable[[int], Any]:
    """Player clients for the smoke run. All seeds start together, but the
    others' first model call waits until the first seed has finished and the
    stop is requested. An episode looks for a stop at the start of a turn, so
    they play one turn and are cut off: that path is always exercised. (Until
    #24 they waited a fixed 30 s, and with slow calls all were in their last
    turn when the stop came, so none was cut: job 76685.)"""

    def factory(seed: int) -> Any:
        return _Capture(make(seed), seen.setdefault(seed, []), stop if seed != first_seed else None)

    return factory


class _Capture:
    """Passes calls through to the player client and keeps each turn message.
    `hold`: the first call waits for this event (HOLD_MAX_S at most, so a first
    seed that fails does not block the rest)."""

    def __init__(self, client: Any, seen: list[str], hold: threading.Event | None = None) -> None:
        self.client, self.seen, self.hold = client, seen, hold
        self.model = getattr(client, "model", None)

    def complete(self, messages: list[dict[str, str]], max_tokens: int | None = None) -> Any:
        if self.hold is not None:
            self.hold.wait(HOLD_MAX_S)
            self.hold = None
        self.seen.append(messages[-1]["content"])
        return self.client.complete(messages) if max_tokens is None else self.client.complete(messages, max_tokens)

    def preflight(self) -> dict[str, Any]:
        return self.client.preflight()


def _issue16_checks(cfg: dict[str, Any], root: str, archive: dict[str, Any], seen: dict[int, list[str]],
                    check: Callable[[str, bool | None, str], None]) -> None:
    """The action record in the player's context and in action_log; the
    state-change and repeat checks on the episodes this smoke run saved."""
    from evolve import analyze as analyze_mod
    from evolve.action_loop import EpisodeAPI, build_sandbox
    from evolve.edits import normalise
    from evolve.rejected import RejectedStore, make_entry
    from evolve.replay import make_env
    from evolve.seed_v0 import build_v0
    from evolve.state_change import StateChangeChecker
    from scorer import for_game

    messages = [m for turns in seen.values() for m in turns]
    later = [m for turns in seen.values() for m in turns[1:]]
    episodes = analyze_mod.load_episodes(archive["versions"][0])
    actions = [a for e in episodes for r in e["records"] if r.get("type") == "tool_call" for a in r["actions"]]
    with_lines = [m for m in later if "Last " in m and " actions:" in m]
    check("action record in the player's context", bool(messages) and all("ACTION RECORD" in m for m in messages)
          and (bool(with_lines) or not actions),
          f"{len(messages)} turn messages, all with an ACTION RECORD block; {len(with_lines)} list earlier actions; "
          f"{len(actions)} actions, {sum(1 for a in actions if 'record' in a)} with a logged record")

    api = EpisodeAPI(make_env(cfg["game"], seed=1), int(cfg["budget"]["actions_per_turn"]), 10, 10,
                     action_record=True)
    sandbox, _counter, failed = build_sandbox(api, build_v0(cfg.get("v0_drop_prompts") or ()), 10)
    api.begin_turn(0)
    api.restore(sandbox.namespace)
    move = sorted(api.available)[0] if api.available else 6
    cell = sandbox.run((f"action({move}, x=0, y=0)\n" if move == 6 else f"action({move})\n")
                       + "print(len(action_log), action_log[0]['step'], sorted(action_log[0]))")
    check("action_log in the sandbox", not failed and cell.stdout.startswith("1 1 "),
          (cell.stdout.strip() or cell.error or "")[:200])

    edit = normalise({"op": "add", "target": "skill", "name": "smoke_click", "test": "smoke_click()",
                      "content": 'def smoke_click():\n    """Clicks the top-left cell once."""\n'
                                 '    action(6, x=0, y=0)\n'}, "meta")
    harness = build_v0(cfg.get("v0_drop_prompts") or ())
    harness.skills["smoke_click"] = edit["content"]
    checker = StateChangeChecker(cfg, episodes, for_game(cfg["game"]).read_state)
    outcome = checker.check(edit, harness)
    check("state-change check runs on the saved episodes", bool(outcome["states"]) and outcome["env_steps"] > 0,
          f"{len(outcome['states'])} test states from seeds {sorted({s['seed'] for s in outcome['states']})}: "
          f"{outcome['verdict']} ({outcome['summary'][:120]}); {outcome['env_steps']} env steps; every-step "
          f"regions {checker.regions}, fields {checker.fields}")

    store = RejectedStore(os.path.join(root, "rejected_edits.jsonl"))
    prompt = normalise({"op": "add", "target": "prompt", "name": "smoke", "content": "SMOKE\n- A line."}, "meta")
    store.add(make_entry("smoke-1", 1, "v1", prompt, harness, "validate: smoke"))
    again = RejectedStore(store.path).match(dict(prompt, content="smoke\n-   a LINE."), harness)
    check("repeat check runs on the saved store", again is not None and again[0]["id"] == "smoke-1",
          f"store {store.path}: {len(store.entries)} entry; the same text re-cased is matched "
          f"{again and (again[0]['id'], round(again[1], 3))}")


def _issue20_checks(cfg: dict[str, Any], root: str, paths: Any, archive: dict[str, Any],
                    check: Callable[[str, bool | None, str], None]) -> None:
    """#20 (Fix C): round 1's Meta input, built (not sent) from the episodes
    this smoke run saved, with the real config: the precedence paragraph once
    in the system prompt, and per episode the measured facts before the notes."""
    from evolve import analyze as analyze_mod
    from evolve import fix_c
    from evolve.harness import load_harness
    from evolve.propose import clear_block_on, meta_messages

    flags = fix_c.flags(cfg)
    if not any(flags.values()):
        return
    v0 = load_harness("v0", paths.harnesses)
    entry = archive["versions"][0]
    report = analyze_mod.analyze(v0, entry, archive["versions"], game=cfg["game"],
                                 clear_block=clear_block_on(cfg), labels=flags["labels"])
    system, user = (m["content"] for m in meta_messages(report, v0, cfg))
    with open(os.path.join(root, "smoke_meta_input.txt"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("=== SYSTEM ===\n" + system + "\n\n=== USER ===\n" + user)
    entries = [e for g in (report.get("episode_sections") or {}).get("groups") or [] for e in g["entries"]]
    with_notes = sum(1 for e in entries if e["notes"].strip())
    n = len(entry["episodes"])
    ordered = bool(entries) and all(f"## {e['version']}, seed {e['seed']}\n{fix_c.MEASURED_LABEL}\n" in user
                                    for e in entries)
    ok = ((system.count(fix_c.PRECEDENCE) == 1) == flags["precedence"]
          and (not flags["labels"] or (len(entries) == n and ordered and user.count(fix_c.MEASURED_LABEL) == n
                                       and user.count(fix_c.NOTES_LABEL) == with_notes
                                       and '"final_notes"' not in user
                                       and user.index("FRAME EVIDENCE") < user.index(fix_c.MEASURED_LABEL)))
          and (fix_c.CITE_TEXT in system) == flags["cite_check"])
    check("Fix C in the Meta input", ok,
          f"precedence paragraph x{system.count(fix_c.PRECEDENCE)} in the system prompt; "
          f"'{fix_c.MEASURED_LABEL}' x{user.count(fix_c.MEASURED_LABEL)} for {n} episodes, each before its notes; "
          f"'{fix_c.NOTES_LABEL}' x{user.count(fix_c.NOTES_LABEL)} ({with_notes} episodes wrote notes); "
          f"cite check {'on' if flags['cite_check'] else 'off'}; {len(system) + len(user)} chars, saved to "
          f"smoke_meta_input.txt")


START_HARNESS = os.path.join("baselines", "issue16_ft09_v4")  # #22, Run B's v0


def _issue22_checks(cfg: dict[str, Any], root: str, paths: Any, archive: dict[str, Any],
                    check: Callable[[str, bool | None, str], None], meta_client: Callable[[], Any] | None) -> None:
    """#22 (Fix D), with the real config: round 1's Meta input from the
    episodes this smoke run saved (D1 and D1c if they have a regular region,
    D2b; v0 is the parent, so nothing is under D2a's header); the same input
    with Run B's start harness as the parent (D2a's header); D1 on #20's
    saved round-3 episodes (scorer/fixtures22), which have a region that
    changes on every click; and one real Meta LLM call on the D2a input,
    whose claims_review must parse (D2c is run on it, without its retry)."""
    from evolve import analyze as analyze_mod
    from evolve import fix_c, fix_d, frame_evidence
    from evolve.harness import load_harness
    from evolve.propose import clear_block_on, meta_edits, meta_messages

    flags = fix_d.flags(cfg)
    if not any(flags.values()):
        return

    def report_for(parent: Any, entry: dict[str, Any], versions: list[dict[str, Any]]) -> dict[str, Any]:
        return analyze_mod.analyze(parent, entry, versions, game=cfg["game"], clear_block=clear_block_on(cfg),
                                   labels=fix_c.flags(cfg)["labels"], region_dependence=flags["region_dependence"],
                                   region_sentence=flags["region_sentence"])

    def d1_text(report: dict[str, Any]) -> tuple[list[str], int]:
        evidence = report["frame_evidence"]
        lines = [line for d in evidence.get("region_dependence") or [] for line in frame_evidence.dependence_lines(d)]
        return lines, sum(1 for r in evidence.get("regions") or [] if r["kind"] == "regular")

    v0 = load_harness("v0", paths.harnesses)
    report = report_for(v0, archive["versions"][0], archive["versions"])
    system, user = (m["content"] for m in meta_messages(report, v0, cfg))
    with open(os.path.join(root, "smoke_meta_input_fixd.txt"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("=== SYSTEM ===\n" + system + "\n\n=== USER ===\n" + user)
    lines, regular = d1_text(report)
    sentence = fix_d.REGION_SENTENCE in user
    ok = (all(line in user for line in lines) and (bool(lines) == bool(regular and flags["region_dependence"]))
          and sentence == bool(regular and flags["region_sentence"]))

    # #20's round-3 episodes (parent v2): a region that changes on every click.
    from scorer.tests22 import CONFIG20_ROUND3_PARENT, unpack20

    run, saved = unpack20()
    parent = load_harness(CONFIG20_ROUND3_PARENT, os.path.join(run, "harnesses"))
    entry = next(v for v in saved["versions"] if v["version"] == CONFIG20_ROUND3_PARENT)
    fixture = report_for(parent, entry, [v for v in saved["versions"] if v["round"] < 3])
    fixture_lines, fixture_regular = d1_text(fixture)
    fixture_ok = (fixture_regular >= 1 and any("does not depend on the action" in line for line in fixture_lines)
                  and fixture["frame_evidence"].get("region_sentence") == fix_d.REGION_SENTENCE)
    check("Fix D, D1 in the Meta input", ok and fixture_ok,
          f"this run's episodes: {regular} regular region(s), {len(lines)} D1 line(s) in the input, sentence "
          f"{'in' if sentence else 'not in'} it; #20's round-3 episodes: {fixture_regular} regular region(s), "
          f"D1: {' | '.join(line.strip() for line in fixture_lines[:2])[:300]}")

    review_ok = (system.count(fix_d.REVIEW) == 1 and system.index(fix_c.PRECEDENCE) < system.index(fix_d.REVIEW)
                 and fix_d.FORMAT_LINE.format() in system) if flags["claims_review"] else fix_d.REVIEW not in system
    start = load_harness(os.path.basename(START_HARNESS), os.path.dirname(START_HARNESS))
    start_system, start_user = (m["content"] for m in meta_messages(report, start, cfg))
    moved = fix_d.unverified(start, fix_d.reference_v0(cfg))
    head = start_user.find(fix_d.UNVERIFIED_HEADER)
    own = fix_d.unverified(v0, fix_d.reference_v0(cfg))  # a run started from another harness has some
    labels_ok = ((fix_d.UNVERIFIED_HEADER in user) == any(own.values())
                 and start_user.count(fix_d.UNVERIFIED_HEADER) == 1
                 and all(start_user.index(f'--- prompt "{k}"', head) > head for k in moved["prompts"])
                 and all(start_user.index(f"--- skill {n} ---", head) > head for n in moved["skills"])
                 and start_system == system) if flags["harness_labels"] else True
    with open(os.path.join(root, "smoke_meta_input_fixd_start.txt"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("=== SYSTEM ===\n" + start_system + "\n\n=== USER ===\n" + start_user)
    check("Fix D, D2a header and D2b text in the Meta input", review_ok and labels_ok,
          f"claims-review paragraph x{system.count(fix_d.REVIEW)} after the precedence paragraph, reply-format line "
          f"{'in' if fix_d.FORMAT_LINE.format() in system else 'not in'} it; parent v0: header "
          f"x{user.count(fix_d.UNVERIFIED_HEADER)} (its text not in the seed v0: {own}); parent "
          f"{START_HARNESS}: header x{start_user.count(fix_d.UNVERIFIED_HEADER)} over prompts {moved['prompts']}, "
          f"skills {moved['skills']}, steps {moved['steps']}; saved to smoke_meta_input_fixd*.txt")

    if flags["claims_review"] and meta_client is not None:
        reply = meta_edits(report, start, cfg, meta_client())
        with open(os.path.join(root, "smoke_meta_reply_fixd.txt"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(reply.get("reply") or "")
        read = reply.get("claims_review_read") or {"present": False, "problem": reply.get("parse_error"), "items": []}
        _meta, record = fix_d.review(reply, [], start, lambda _text: reply, None, retry=False)
        checked = record["calls"][0].get("checked") or [] if record["calls"] else []
        check("Fix D, claims_review parsed from a real Meta LLM reply", bool(read["present"] and read["items"]),
              f"parse error: {reply.get('parse_error')}; claims_review "
              f"{'present' if read['present'] else 'missing (' + str(read['problem']) + ')'}: {len(read['items'])} "
              f"claim(s), decisions {[i['decision'] for i in read['items']]}; fix/delete in the parent "
              f"{sum(1 for c in checked if c['in_parent'])}/{len(checked)}, left in the child "
              f"{len(record['stale_claim_kept'])}; {len(reply.get('edits') or [])} edit(s); "
              f"{reply.get('tokens_out')} tokens out; reply saved to smoke_meta_reply_fixd.txt")


PLANTED_GOAL = "The goal is to fill the progress bar on row 63."  # wrong on ft09; #20's v2-v5 prompt


def _issue24_checks(cfg: dict[str, Any], root: str, check: Callable[[str, bool | None, str], None],
                    fact_client: Callable[[], Any]) -> None:
    """#24 (Fix E), with the real config and real extraction calls: the
    issue's three points, on #20's saved v0 episodes (scorer/fixtures22),
    which fill the bar without clearing."""
    from evolve import fix_c, goal_check, loop
    from evolve import analyze as analyze_mod
    from evolve.harness import load_harness
    from evolve.propose import clear_block_on
    from evolve.rejected import RejectedStore, sync
    from scorer.tests22 import unpack20

    if not all(goal_check.flags(cfg).values()):
        return
    run, saved = unpack20()
    v0 = load_harness("v0", os.path.join(run, "harnesses"))
    entry = next(v for v in saved["versions"] if v["version"] == "v0")
    report = analyze_mod.analyze(v0, entry, [entry], game=cfg["game"], clear_block=clear_block_on(cfg),
                                 labels=fix_c.flags(cfg)["labels"])
    episodes = analyze_mod.load_episodes(entry)
    work = os.path.join(root, "smoke_fix_e")
    rdir = os.path.join(work, "reports", "round_1")
    os.makedirs(rdir, exist_ok=True)
    store = RejectedStore(os.path.join(work, "rejected_edits.jsonl"))
    tips = ("\n- Note which cells each click changes before clicking again.\n- Write the rows and columns that changed "
            "in your notes.\n- Compare the screen with the first screen after every restart.\n- Click a cell of every "
            "separate area once before you repeat a click.\n- Say in the notes which clicks changed nothing.\n- Spend "
            "at most one third of the actions on exploring.")
    planted = {"op": "add", "target": "prompt", "name": "goal", "rationale": "seed 1 step 2 changed the screen",
               "content": f"GOAL\n- {PLANTED_GOAL}{tips}", "source": "meta"}
    corrected = planted | {"content": f"GOAL\n- The goal is not known yet.{tips}"}

    def one(edits: list[dict[str, Any]]) -> tuple[list, list, dict[str, Any]]:
        return loop.validate_edits(v0, edits, [], episodes, cfg, "v1", 1, lambda _m: None, report=report,
                                   versions=[entry], store=store, fact_factory=fact_client)

    passed, dropped, info = one([planted])
    item = (dropped or passed)[0]
    claims = (item.get("goal_check") or {}).get("claims") or []
    check("Fix E, goal_state claims extracted by the model", bool(claims),
          f"{item.get('factcheck', {}).get('summary')}; goal states: "
          + ("; ".join(f"{c['quote']!r} {c['claim']} -> {c['label']}" for c in claims) or "none")[:400])
    check("Fix E, a planted 'fill the bar' edit is dropped as contradicted_goal",
          bool(dropped) and item.get("stage") == goal_check.STAGE, f"{item.get('stage')}: {item.get('reason')}"[:400])
    write_json_atomic(os.path.join(rdir, "attempts.json"),
                      [{"attempt": 1, "passed": passed, "dropped": dropped, "info": info}])
    sync(store, work, {"versions": [], "rounds": [{"round": 0, "parent_after": "v0"}]}, lambda _name: v0,
         corrected=True)
    logged = next((e for e in store.entries if e.get("reason") == goal_check.REASON), {})
    passed, dropped, info = one([planted, corrected])
    repeats = [d["edit"]["content"] == planted["content"] for d in dropped if d["stage"] == "repeat"]
    check("Fix E, the same edit again is a repeat, its corrected version is not",
          repeats == [True] and [p["edit"]["content"] for p in passed] == [corrected["content"]],
          f"stored false claims {logged.get('false_claims')}; second time: dropped "
          f"{[(d['id'], d['stage']) for d in dropped]}, passed {[p['id'] for p in passed]}, let back "
          f"{info['repeat'].get('let_back')}"[:500])


def _finish(root: str, checks: list[dict[str, Any]], log: Callable[[str], None]) -> int:
    failed = [c for c in checks if c["result"] == "FAIL"]
    os.makedirs(root, exist_ok=True)
    write_json_atomic(os.path.join(root, "smoke_report.json"), {
        "host": socket.gethostname(), "slurm_job_id": os.environ.get("SLURM_JOB_ID"),
        "python": sys.version.split()[0], "checks": checks, "passed": not failed,
    })
    log(f"smoke test: {'PASSED' if not failed else 'FAILED: ' + ', '.join(c['check'] for c in failed)}")
    return 1 if failed else 0
