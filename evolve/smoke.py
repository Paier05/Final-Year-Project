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
6. (#23, episodes played until WIN) the short episodes run with no turn,
   token or reset cap (they end on 12 actions, or 300 s); the removed limits
   read as none; a forced Level-1 clear (ft09, vc33: the tests' scripted
   clicks) plays on into Level 2; on vc33 a game over on Level 2 and the
   harness's reset (which level it restarts); the frame evidence per level
   and a leak scan of that Meta input.
7. (#25, with `fix_f` on) on the episodes just played: the skill archive and
   both new sections of the Meta input (the real Meta call and the leak scan
   of 5 use them); a compose edit that passes Validate, one dropped as
   `compose_weaker` and an archive import; a composed skill played by a
   scripted player, its inner calls counted as nested; two episodes that end
   on a short time limit, and a second part, too short for longest x factor,
   that still starts a batch.
8. (#27, with `fix_g` on) the KEY CHANGES block in every turn message of the
   short episodes, and on a fixture with a rare change; an append edit that
   passes Validate and an edit dropped as `protected_text`; the fixed-position
   and other-level checks and the Level-1 check (an edit that passes, one
   dropped as `level1_broken`) on a forced Level-1 clear; the real Meta call
   and the leak scan of 5 have the new sections.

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
import time
from typing import Any, Callable

from harness.model import AbortExperiment
from evolve import levels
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
    if levels.target_level(cfg) is None:
        # #23: the config's limits (no turn cap); 12 actions or 300 s end it
        small["budget"] |= {"max_actions": 12, "wall_clock_s": 300}
    else:
        small["budget"] |= {"max_turns": 3, "max_actions": 12}
    small["meta"]["enabled"] = False
    if os.path.exists(root):
        shutil.rmtree(root)
    paths = loop.Paths(root, title="smoke test")
    seen: dict[int, list[str]] = {}
    first_seed = small["seeds"][0]
    delayed: set[int] = set()

    def factory(seed: int) -> Any:
        # #16: all seeds start together, but the others' first model call
        # waits STAGGER_S, so they are still playing when the first seed
        # finishes and the stop is requested: the cut-off path is exercised
        # (3-turn episodes started together all finish before a stop lands).
        delay = STAGGER_S if issue16 and seed != first_seed and seed not in delayed else 0.0
        delayed.add(seed)
        return _Capture(loop.make_client(small, "player", seed=seed), seen.setdefault(seed, []), delay)

    lock = RunLock(root)
    try:
        lock.acquire()
        first_part = _StopAfterFirstEpisode(root, small, log=log)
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
        if cfg.get("measures"):
            _issue18_checks(cfg, root, archive, check)
        if levels.target_level(cfg) is None:
            _issue23_checks(cfg, root, archive, seen, check)
        if cfg.get("fix_f"):
            _issue25_checks(cfg, root, archive, check)
        if cfg.get("fix_g"):
            _issue27_checks(cfg, root, archive, seen, check)
    except Exception as error:  # noqa: BLE001 - a failed check, reported
        lock.release()
        check("short episode + checkpoint + resume", False, redact(f"{type(error).__name__}: {error}")[:300])
    return _finish(root, checks, log)


STAGGER_S = 30.0


class _Capture:
    """Passes calls through to the player client and keeps each turn message.
    `delay_s` holds back the first call (the first part of the smoke run only)."""

    def __init__(self, client: Any, seen: list[str], delay_s: float = 0.0) -> None:
        self.client, self.seen, self.delay_s = client, seen, delay_s
        self.model = getattr(client, "model", None)

    def complete(self, messages: list[dict[str, str]], max_tokens: int | None = None) -> Any:
        if self.delay_s:
            time.sleep(self.delay_s)
            self.delay_s = 0.0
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
    sandbox, _counter, failed = build_sandbox(api, build_v0(cfg.get("v0_drop_prompts") or (), cfg.get("v0_task")), 10)
    api.begin_turn(0)
    api.restore(sandbox.namespace)
    move = sorted(api.available)[0] if api.available else 6
    cell = sandbox.run((f"action({move}, x=0, y=0)\n" if move == 6 else f"action({move})\n")
                       + "print(len(action_log), action_log[0]['step'], sorted(action_log[0]))")
    check("action_log in the sandbox", not failed and cell.stdout.startswith("1 1 "),
          (cell.stdout.strip() or cell.error or "")[:200])

    # #18: a game with no click (ls20) takes its first move instead; a click
    # there is refused and the check would run no env step.
    body = ('def smoke_click():\n    """Clicks the top-left cell once."""\n    action(6, x=0, y=0)\n' if move == 6 else
            f'def smoke_click():\n    """Takes action {move} once."""\n    action({move})\n')
    edit = normalise({"op": "add", "target": "skill", "name": "smoke_click", "test": "smoke_click()",
                      "content": body}, "meta")
    harness = build_v0(cfg.get("v0_drop_prompts") or (), cfg.get("v0_task"))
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


def _issue18_checks(cfg: dict[str, Any], root: str, archive: dict[str, Any],
                    check: Callable[[str, bool | None, str], None]) -> None:
    """#18: one real Meta LLM call (Analyze + Propose on the smoke run's v0),
    the round's player and Meta tokens kept apart by the measures, and the
    leak scan run on that real Meta input."""
    from evolve import analyze as analyze_mod
    from evolve import loop
    from evolve import measures
    from evolve.harness import load_harness
    from evolve.propose import SCORE_UNDISCLOSED, meta_edits, meta_messages
    from scorer import parts_disclosed, short_name

    v0 = load_harness("v0", os.path.join(root, "harnesses"))
    entry = archive["versions"][0]
    measures.refresh(archive, root, cfg, read_json(os.path.join(root, STATE_FILE)))
    played = archive["rounds"][0]["measures"]
    player = sum(e["tokens_in"] + e["tokens_out"] for e in entry["episodes"])
    report = analyze_mod.analyze(v0, entry, archive["versions"], game=cfg["game"], disclose=parts_disclosed(cfg))
    if cfg.get("fix_f"):  # #25: the call has the two new sections, as in the run
        from evolve import fix_f

        report["fix_f"] = fix_f.sections(root, archive["versions"], os.path.join(root, "harnesses"), v0, cfg)
    if cfg.get("fix_g"):  # #27: and its sections
        from evolve import fix_g
        from evolve.harness import load_harness

        report["fix_g"] = fix_g.sections(archive["versions"], lambda n: load_harness(n, os.path.join(root, "harnesses")), v0, cfg)
    started = time.monotonic()
    meta = meta_edits(report, v0, cfg, loop.make_client(cfg, "meta"))
    meta_round = measures.meta_round([{"meta": meta, "info": {}}])
    write_json_atomic(os.path.join(root, "smoke_meta.json"), {k: meta.get(k) for k in (
        "tokens_in", "tokens_out", "finish_reason", "prompt_chars", "parse_error", "analysis", "edits")})
    ok = (played["player_tokens"] == player > 0 and played["meta_tokens"] == 0 and meta["tokens_in"] > 0
          and meta["tokens_out"] > 0 and meta_round["tokens"] == meta["tokens_in"] + meta["tokens_out"])
    check("player and Meta LLM tokens recorded separately", ok,
          f"round 0: player tokens {played['player_tokens']} (5 episodes, from the responses), Meta tokens "
          f"{played['meta_tokens']}; one Meta call ({cfg['meta']['model']}): {meta['tokens_in']} in + "
          f"{meta['tokens_out']} out in {time.monotonic() - started:.0f}s, {len(meta.get('edits') or [])} edits"
          + (f", parse error {meta['parse_error'][:80]}" if meta.get("parse_error") else ""))
    full = "\n\n".join(m["content"] for m in meta_messages(report, v0, cfg))
    observed = "\n".join([player_text(analyze_mod.load_episodes(entry)),
                          (report.get("frame_evidence") or {}).get("text") or ""])
    ours, theirs = split_leaks(short_name(cfg["game"]), full, observed)
    check("leak scan of the real Meta LLM input", not ours and SCORE_UNDISCLOSED in full,
          f"{len(full)} chars, the neutral score paragraph, game-notes facts in text the harness wrote: "
          f"{ours or 'none'}" + (f"; only in the player's own text or the frame evidence (observations of its "
                                  f"own play, not a leak): {theirs}" if theirs else ""))


# The player's own text in a trajectory: what it wrote and what its code printed.
PLAYER_TEXT_KEYS = ("reply", "code", "stdout", "notes", "error")


def player_text(episodes: list[dict[str, Any]]) -> str:
    return "\n".join(str(r.get(k) or "") for e in episodes for r in e["records"]
                     if r.get("type") == "tool_call" for k in PLAYER_TEXT_KEYS)


def split_leaks(game: str, text: str, observed: str) -> tuple[list[str], list[str]]:
    """#18 smoke (job 75833): a real Meta input carries the player's notes
    and replies verbatim and the frame evidence of its clicks, so it can hold
    a game-notes fact the player saw or did (vc33: "maroon(61,33)" from the
    object list in its notes). Each hit of the leak patterns is split into
    those whose matched text is nowhere in the player's own text or the frame
    evidence (ours: a leak) and those that are (theirs: an observation). The
    scripted leak tests, with no such text, stay strict."""
    import re

    from scorer.tests import LEAK_PATTERNS

    def norm(value: str) -> str:
        return re.sub(r"\s+", " ", value).lower()

    seen = norm(observed)
    ours: list[str] = []
    theirs: list[str] = []
    for fact, patterns in LEAK_PATTERNS[game].items():
        for pattern in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                (theirs if norm(match.group(0)) in seen else ours).append(f"{fact}: {match.group(0)!r}")
    return ours, theirs


def _issue23_checks(cfg: dict[str, Any], root: str, archive: dict[str, Any], seen: dict[int, list[str]],
                    check: Callable[[str, bool | None, str], None]) -> None:
    """#23: the removed limits; a forced Level-1 clear played on into Level 2
    and (vc33) the game-over reset there, with the tests' own scripts
    (scorer/tests23.py); the frame evidence per level of that episode and a
    leak scan of its Meta input."""
    import re

    from evolve.analyze import load_episodes
    from evolve.propose import meta_messages
    from evolve.seed_v0 import build_v0
    from scorer import short_name
    from scorer.tests import WIN
    from scorer.tests23 import forced_clear, forced_clear_checks, report_for

    budget = cfg["budget"]
    nulls = {k: budget.get(k) for k in ("target_level", "max_turns", "max_tokens_per_episode", "max_resets")}
    nulls["global_token_cap"] = (cfg.get("limits") or {}).get("global_token_cap")
    episodes = archive["versions"][0]["episodes"]
    ends = sorted({e["end_reason"] for e in episodes})
    status = [line for turns in seen.values() for m in turns for line in m.splitlines() if line.startswith("STATUS:")]
    capped = [line for line in status if not re.match(r"STATUS: turn \d+ \|", line)]
    ok = (all(v is None for v in nulls.values()) and all(levels.limit(v) is None for v in nulls.values())
          and set(ends) <= {"budget_actions", "budget_wall_clock", "game_won"} and status and not capped
          and all(e.get("per_level") for e in episodes))
    check("removed limits", ok,
          f"config {nulls} (null = none); the short episodes ended by {ends} "
          f"({[(e['seed'], e['turns'], e['actions_used']) for e in episodes]} seed/turns/actions); "
          f"{len(status)} turn messages, none with a turn cap {capped[:1] or ''}; levels per episode "
          f"{[e.get('levels_completed') for e in episodes]}")

    game = short_name(cfg["game"])
    if game not in WIN:
        check("forced Level-1 clear plays on into Level 2", None,
              f"no scripted Level-1 solution for {game} in the tests; checked on ft09 and vc33 in this job")
        return
    run = forced_clear(game, os.path.join(root, "forced_clear"), cfg)
    problems = forced_clear_checks(game, run)
    out = run["outcome"]
    acts = [a for r in run["records"] if r.get("type") == "tool_call" for a in r.get("actions") or []]
    over = next((a for a in acts if a.get("auto_reset")), None)
    check("forced Level-1 clear plays on into Level 2", not problems,
          f"{game} seed 1: Level 1 cleared at action {out.steps_to_clear} ({acts[run['win'] - 1].get('effect')!r}), "
          f"then {out.actions_used - run['win']} actions; levels completed {out.levels_completed}, highest level "
          f"{out.highest_level} of {out.win_levels}; per level {out.per_level}; end {out.end_reason}"
          + (f"; problems: {problems}" if problems else ""))
    if game == "vc33":
        resets = [(a["action_index"], a.get("level_change") or a["effect"]) for a in acts if a["action"] == "RESET"]
        check("game over on Level 2: the harness's reset", over is not None and over.get("auto_reset") == "level",
              f"game over at action {over and over['action_index']} on Level 2; the harness's reset restarted the "
              f"{over and over.get('auto_reset')} (levels completed after it: "
              f"{over and over.get('auto_reset_levels_completed')}); then RESET, RESET: {resets}")
    report = report_for(run)
    sections = report["frame_evidence"]["levels"]
    player = build_v0(cfg["v0_drop_prompts"], cfg.get("v0_task"))
    full = "\n\n".join(m["content"] for m in meta_messages(report, player, cfg))
    observed = "\n".join([player_text(load_episodes({"episodes": [run["row"]]})), report["frame_evidence"]["text"]])
    ours, theirs = split_leaks(game, full, observed)
    with open(os.path.join(root, "smoke_meta_input_levels.txt"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(full)
    check("frame evidence per level; leak scan of that Meta input", sorted(sections) == ["1", "2"] and not ours,
          f"levels {sorted(sections)}, steps {[s['n_steps'] for s in sections.values()]}; {len(full)} chars, "
          f"game-notes facts in the harness's own text: {ours or 'none'}"
          + (f"; only in the scripted clicks and their frame evidence: {len(theirs)}" if theirs else "")
          + "; saved to smoke_meta_input_levels.txt")


def _issue25_checks(cfg: dict[str, Any], root: str, archive: dict[str, Any],
                    check: Callable[[str, bool | None, str], None]) -> None:
    """#25 (Fix F) on this smoke run's own episodes; see 7 in the module's
    text. The fixtures with hand counts (cleared and failed Levels 1 and 2,
    the guard at 4 h 05) are in scorer/tests25.py, run before in the job."""
    from evolve import fix_f, level_split, loop, skill_archive
    from evolve.action_loop import read_records, run_episode
    from evolve.analyze import load_episodes, source_hash
    from evolve.compose import ComposeChecker
    from evolve.harness import Harness, load_harness
    from evolve.replay import make_env
    from evolve.stub import StubPlayer
    from evolve.validate import validate
    from scorer import for_game
    from scorer.tests23 import CellPlayer

    v0 = load_harness("v0", os.path.join(root, "harnesses"))
    entry = archive["versions"][0]
    entries = skill_archive.load(root)
    calls = {n: u["calls"] for n, u in entry["skill_usage"].items()}
    made = fix_f.sections(root, archive["versions"], os.path.join(root, "harnesses"), v0, cfg)
    text = made["level_split"]["text"]
    check("skill archive and the two sections", {e["name"]: e["calls"] for e in entries} == calls
          and made["skill_archive"]["data"]["not_in_parent"] == 0 and "LEVEL 1: reached by" in text
          and len(text) <= int(cfg["fix_f"]["level_split_max_chars"]),
          f"{len(entries)} entries, calls {calls} as in the archive.json; sections "
          f"{ {k: len(v['text']) for k, v in made.items()} } chars")

    # the edits: one part restored from the archive, one compose edit that
    # returns what its parts return and one that returns nothing
    extra = 'def colours_seen():\n    """The colour numbers on the screen."""\n    return sorted(set(grid().ravel().tolist()))\n'
    sid = level_split.skill_id("colours_seen", source_hash(extra))
    store = {sid: {"id": sid, "name": "colours_seen", "source": extra, "test": "assert colours_seen()"}}
    parts = ["obstacle_map", "colours_seen"]

    def compose(name: str, last: str) -> dict[str, Any]:
        return {"op": "compose", "target": "skill", "name": name, "parts": parts, "test": f"{name}()",
                "content": f'def {name}():\n    """The obstacle map and the colours on the screen."""\n'
                           f"    blocked = obstacle_map()\n    colours = colours_seen()\n    {last}\n",
                "rationale": "smoke", "source": "meta"}

    edits = [compose("screen_facts", "return {'blocked': blocked, 'colours': colours}"),
             compose("screen_nothing", "return None"),
             {"op": "add", "target": "skill", "from_archive": sid, "rationale": "smoke", "source": "meta"}]
    episodes = load_episodes(entry)
    child, passed, dropped, info = validate(v0, edits, episodes, cfg, "v_smoke", 1, log=lambda _m: None,
                                            skill_archive=store, compose_checker=ComposeChecker(cfg, episodes))
    stages = {d["what"]: d["stage"] for d in dropped}
    check("compose edits and an archive import through Validate",
          sorted(p["id"] for p in passed) == ["r1-e1", "r1-e3"] and list(stages.values()) == ["compose_weaker"]
          and child.skills.get("colours_seen") == extra,
          f"passed {[p['what'] for p in passed]}; dropped {[(d['what'], d['reason']) for d in dropped]}; "
          f"{info['compose']['checked']} compose checks, {info['compose']['env_steps']} env steps")

    # a composed skill in play: its inner calls are its parts' calls, marked nested
    short = copy.deepcopy(cfg)
    short["budget"] |= {"max_turns": 2, "wall_clock_s": 120}
    player = Harness("v_smoke", "v0", 1, dict(child.prompts), list(child.steps), dict(child.skills))
    outcome = run_episode(env=make_env(cfg["game"], seed=1), harness=player, round_index=0, episode=1, seed=1, cfg=short,
                          client=CellPlayer(["print(screen_facts()['colours'])", "print(colours_seen())"]),
                          traj_root=os.path.join(root, "composed", "trajectories"),
                          frame_root=os.path.join(root, "composed", "frames"), log=lambda _m: None,
                          probe=for_game(cfg["game"]).read_state)
    turns = [r for r in read_records(outcome.trajectory) if r.get("type") == "tool_call"]
    counted = [(r.get("skill_calls"), r.get("skill_calls_nested")) for r in turns]
    check("nested calls counted", counted == [({"screen_facts": 1, "obstacle_map": 1, "colours_seen": 1},
                                              {"obstacle_map": 1, "colours_seen": 1}), ({"colours_seen": 1}, None)],
          f"(calls, of them nested) per turn: {counted}")

    # episodes that end on the time limit, then a part that starts a batch
    # only because of the margin; seconds here stand for minutes in the run
    timed = copy.deepcopy(cfg)
    timed["seeds"], timed["parallel_episodes"] = [1, 2], 2
    timed["budget"]["wall_clock_s"] = 12
    timed["checkpoint"]["episode_margin_min"] = 1 / 60
    folder = os.path.join(root, "time_guard")
    paths = loop.Paths(folder, title="time guard")
    saved = {k: os.environ.pop(k, None) for k in ("SLURM_JOB_START_TIME", "EVO_STUB_DELAY_S")}
    os.environ["EVO_STUB_DELAY_S"] = "0.5"
    parts_run: list[str] = []
    try:
        first = Checkpoint(folder, timed, time_limit_s=600, stop_by_s=600, log=log_nothing)
        rows = loop.evaluate(v0, 0, timed, paths, lambda seed: StubPlayer(seed=seed), log_nothing, first)
        first.finish("paused", "smoke test: end of the first part")
        first.disarm()
        longest = float(first.state["longest_s"]["episode"])
        room = longest + 3
        plain = copy.deepcopy(timed)
        del plain["checkpoint"]["episode_margin_min"]
        for name, settings in (("without the margin", plain), ("with it", timed)):
            part = Checkpoint(folder, settings, time_limit_s=room, stop_by_s=room, log=log_nothing)
            try:
                again = loop.evaluate(v0, 1, settings, paths, lambda seed: StubPlayer(seed=seed), log_nothing, part)
                parts_run.append(f"{name}: {len(again)} episodes played")
            except StopRun as stop:
                parts_run.append(f"{name}: {stop.reason}")
            finally:
                part.finish("paused", "smoke test")
                part.disarm()
    finally:
        os.environ.pop("EVO_STUB_DELAY_S", None)
        os.environ.update({k: v for k, v in saved.items() if v is not None})
    ends = [(r["end_reason"], r["actions_used"], round(float(r["wall_time_s"]), 1)) for r in rows]
    check("time limit, then a second part that starts a batch",
          all(e[0] == "budget_wall_clock" for e in ends) and "time guard" in parts_run[0]
          and parts_run[1] == "with it: 2 episodes played",
          f"limit 12 s: (end, actions, seconds) {ends}; a part with {room:.0f} s, {parts_run}")


def _issue27_checks(cfg: dict[str, Any], root: str, archive: dict[str, Any], seen: dict[int, list[str]],
                    check: Callable[[str, bool | None, str], None]) -> None:
    """#27 (Fix G); see 8 in the module's text. The hand-counted fixtures are
    in scorer/tests27.py, run before in the job."""
    import tempfile

    from evolve import fix_g, general_skills, key_changes, protected
    from evolve.action_loop import read_records
    from evolve.analyze import load_episodes
    from evolve.harness import Harness, load_harness
    from evolve.validate import validate
    from scorer import tests27

    messages = [m for turns in seen.values() for m in turns]
    episodes = load_episodes(archive["versions"][0])
    used = [fix_g.player_measures(read_records(e["trajectory"])) for e in archive["versions"][0]["episodes"]]
    check("KEY CHANGES in the player's context", bool(messages) and all(key_changes.TITLE in m for m in messages)
          and all(u["turns"] and not u["errors"] for u in used),
          f"{len(messages)} turn messages, all with the block; per episode {used}")
    folder = tempfile.mkdtemp(prefix="smoke27_")
    try:
        tests27.block_checks(folder)
        check("a KEY CHANGES block on a fixture", True, "hand-built frames, an ls20 episode and a level change (scorer/tests27.py)")
    except SystemExit as failed:
        check("a KEY CHANGES block on a fixture", False, str(failed))
    finally:
        shutil.rmtree(folder, ignore_errors=True)

    v0 = load_harness("v0", os.path.join(root, "harnesses"))
    parent = Harness("v0", None, 0, dict(v0.prompts) | {"strategy": tests27.PLAN}, list(v0.steps), dict(v0.skills))
    base = protected.base_lines(cfg)
    items = [dict(x, by="v0", clears={1: 3}, episodes=5) for x in protected.written_lines(parent, base)
             if x["prompt"] == "strategy"]
    edits = [{"op": "edit", "target": "prompt", "name": "strategy", "content": "Another plan.", "rationale": "smoke", "source": "meta"},
             {"op": "append", "target": "prompt", "name": "strategy", "content": "One more line.", "rationale": "smoke", "source": "meta"}]
    child, passed, dropped, _info = validate(parent, edits, episodes, cfg, "v_smoke", 1, log=lambda _m: None, protected=items)
    check("protected_text drop and an append edit", [d["stage"] for d in dropped] == [protected.STAGE]
          and [p["edit"]["op"] for p in passed] == ["append"]
          and child.prompts["strategy"] == tests27.PLAN + "\nOne more line.",
          f"passed {[p['what'] for p in passed]}; dropped {[(d['what'], d['stage'], d['reason']) for d in dropped]}")

    folder = tempfile.mkdtemp(prefix="smoke27_")
    try:
        tests27.general_checks(folder)
        made = general_skills.survey(v0, episodes, cfg)
        check("fixed-position, other-level and Level-1 checks", True,
              f"on ft09's forced clear (scorer/tests27.py); this run's v0: levels {made['levels']}, "
              f"{ {n: {k: r['results'] for k, r in s['levels'].items()} for n, s in made['skills'].items()} }")
    except SystemExit as failed:
        check("fixed-position, other-level and Level-1 checks", False, str(failed))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def log_nothing(_message: str) -> None:
    """For the parts of a check whose log lines would only confuse."""


def _finish(root: str, checks: list[dict[str, Any]], log: Callable[[str], None]) -> int:
    failed = [c for c in checks if c["result"] == "FAIL"]
    os.makedirs(root, exist_ok=True)
    write_json_atomic(os.path.join(root, "smoke_report.json"), {
        "host": socket.gethostname(), "slurm_job_id": os.environ.get("SLURM_JOB_ID"),
        "python": sys.version.split()[0], "checks": checks, "passed": not failed,
    })
    log(f"smoke test: {'PASSED' if not failed else 'FAILED: ' + ', '.join(c['check'] for c in failed)}")
    return 1 if failed else 0
