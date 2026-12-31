"""Self-tests for issue #18: `python -m scorer.tests18` (also run by
`python -m evolve.selftest`). No model calls; the games run offline.

1. config: 10 rounds, best@r5, the final check; everything else is #16's;
   #17's Fix B is off; ls20 under #16's rules (v0 without `knowledge`, score
   parts hidden), older configs unchanged; the job scripts.
2. measures (evolve/measures.py) on hand-built episodes and decisions.
3. a scripted 3-round ls20 run with config_evolve_18: the measures and the
   snapshots in archive.json, the Meta LLM tokens per round, resume.
4. leak test on ls20 (#15's and #16's, run on the third game): v0, the fixed
   texts, every Meta LLM input and "Rejected since current parent" section
   of that run, the stored reports, the player's turn messages and action
   record, the sandbox; and a full Meta input for all three games.
5. the final check on new seeds (evolve/final_check.py, the runner stage).
6. scripts/plot_final_check.py on a small saved results file.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import os
import shutil
import statistics
import sys
import tempfile
from typing import Any

import yaml

os.environ.setdefault("OPERATION_MODE", "offline")

from evolve import analyze as analyze_mod  # noqa: E402
from evolve import final_check, loop, measures  # noqa: E402
from evolve.checkpoint import Checkpoint, read_json  # noqa: E402
from evolve.harness import api_doc, load_harness  # noqa: E402
from evolve.propose import (CLEAR_TEXT, META_SYSTEM, PLAYER_RECORD_TEXT, REPEAT_TEXT, SCORE_DISCLOSED,  # noqa: E402
                            SCORE_UNDISCLOSED, STATE_CHANGE_TEXT, clear_block_on, meta_messages, score_text)
from evolve.sandbox import Sandbox  # noqa: E402
from evolve.seed_v0 import KNOWLEDGE_V0, build_v0  # noqa: E402
from evolve.stub import StubPlayer  # noqa: E402
from scorer import parts_disclosed  # noqa: E402
from scorer.tests import LEAK_PATTERNS, SAMPLES, leaks  # noqa: E402
from scorer.tests16 import (RECORD_KEYS, SECTION_SCRIPT, CapturePlayer, LivesExtractor, ScriptMeta,  # noqa: E402
                            logged_records, play)

GAMES = ("ls20", "ft09", "vc33")
# ls20 moves that never reach the switch (3 left and 3 up from the start) or
# the goal: a trajectory with no solution in it.
NO_SOLUTION_LS20 = [4, 4, 2, 3, 1, 4, 2, 2]


def check(condition: bool, label: str) -> None:
    print(f"  {'ok  ' if condition else 'FAIL'} {label}")
    if not condition:
        raise SystemExit(f"self-test failed: {label}")


def load(path: str, game: str | None = None) -> dict[str, Any]:
    from evolve_run import apply_game

    with open(path, encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)
    if game:
        apply_game(cfg, game)
    return cfg


def game_cfg(game: str) -> dict[str, Any]:
    cfg = load("config_evolve_18.yaml", game)
    cfg["budget"] |= {"max_actions": 40, "max_turns": 30}
    return cfg


# ---------------------------------------------------------------------------
# 1. config
# ---------------------------------------------------------------------------

CHANGED_KEYS = {"experiment", "rounds", "measures", "snapshots", "final_check", "limits"}


def config_checks() -> None:
    print("config_evolve_18.yaml: 10 rounds, the #16 setting, Fix B off, ls20 under #16's rules (#18)")
    for game in ("ft09", "vc33"):
        old, new = load("config_evolve_16.yaml", game), load("config_evolve_18.yaml", game)
        differ = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
        check(set(differ) <= CHANGED_KEYS and {k: v for k, v in old["limits"].items() if k != "global_token_cap"}
              == {k: v for k, v in new["limits"].items() if k != "global_token_cap"},
              f"{game}: the same as #16's config except {differ} (+ the token cap)")
    cfg = load("config_evolve_18.yaml")
    check(cfg["rounds"] == 10 and cfg["snapshots"] == [5, 10] and cfg["measures"] is True
          and cfg["seeds"] == [1, 2, 3, 4, 5] and cfg["parallel_episodes"] == 5,
          "10 rounds, 5 seeds in parallel, best@r5 and best@r10 snapshots, measures on")
    check(final_check.settings(cfg) == {"seeds": [6, 7, 8, 9, 10], "labels": ["v0", "best@r5", "best@r10"],
                                        "root": "runs/final_check_v6"},
          "final check: v0, best@r5, best@r10 on seeds 6-10 into runs/final_check_v6")
    check(int(cfg["limits"]["global_token_cap"]) >= 11 * 5 * int(cfg["budget"]["max_tokens_per_episode"]),
          f"the run-wide token cap ({cfg['limits']['global_token_cap']}) leaves room for 11 versions x 5 episodes "
          "at the episode cap, so it cannot end the run early")
    for game in GAMES:
        g = load("config_evolve_18.yaml", game)
        system = meta_messages(_tiny_report(game, g), build_v0(g["v0_drop_prompts"]), g)[0]["content"]
        check("analyze" not in g and not clear_block_on(g) and CLEAR_TEXT not in system,
              f"{game}: Fix B is off (no `analyze.clear_block`, no block paragraph in the Meta prompt)")
    ls20, ls20_14 = load("config_evolve_18.yaml", "ls20"), load("config_evolve.yaml")
    check(ls20["score"]["weights"] == ls20_14["score"]["weights"] and ls20["game"] == ls20_14["game"],
          f"ls20: #14's scorer weights {ls20['score']['weights']}")
    check(not parts_disclosed(ls20) and score_text(ls20) == SCORE_UNDISCLOSED,
          "ls20: score parts hidden, the neutral score paragraph (the user, 2026-12-08)")
    check(parts_disclosed(ls20_14) and score_text(ls20_14).startswith(SCORE_DISCLOSED.split("{")[0]),
          "#14's config for ls20: parts still disclosed, as before")
    for game in ("ft09", "vc33"):
        check("disclose_parts" not in load("config_evolve_16.yaml", game)["score"],
              f"#16's config for {game}: unchanged by the new key (same score section, same config hash)")
    v0s = {game: build_v0(load("config_evolve_18.yaml", game)["v0_drop_prompts"]) for game in GAMES}
    check(all(v0s[g].prompts == v0s["ft09"].prompts and v0s[g].skills == v0s["ft09"].skills
              and v0s[g].steps == v0s["ft09"].steps for g in GAMES) and "knowledge" not in v0s["ls20"].prompts,
          "ls20's v0 = ft09's and vc33's v0 (#14's v0 without `knowledge`)")

    for name, needles in {
        "cluster/job_v6.sh": ["#SBATCH --cpus-per-task=18", "#SBATCH --mem=60G", "#SBATCH --time=360",
                              "#SBATCH --signal=B:USR1@900", 'GAMES=${GAMES:-"ls20:ft09:vc33"}',
                              "--config config_evolve_18.yaml", '--run-dir "runs/${G}-v6"', "--rounds 10",
                              "--resume", "--stage final_check", "kill -USR1 $PIDS", "source ~/.evo_harness_env"],
        "cluster/job_smoke_v6.sh": ["#SBATCH --time=15", "#SBATCH --cpus-per-task=18", "#SBATCH --mem=60G",
                                    "python -m evolve.selftest", "--stage smoke", "ls20 ft09 vc33"],
    }.items():
        with open(name, "rb") as handle:
            raw = handle.read()
        text = raw.decode("utf-8")
        missing = [n for n in needles if n not in text]
        check(raw.startswith(b"#!/bin/bash\n") and b"\r" not in raw and not missing,
              f"{name}: Unix line endings, {', '.join(needles[:3])}, ... {missing or ''}")


def _tiny_report(game: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """An Analyze report of one scripted 4-action v0 episode (seed 1)."""
    root = tempfile.mkdtemp(prefix=f"t18_{game}_")
    c = copy.deepcopy(cfg)
    c["seeds"], c["parallel_episodes"] = [1], 1
    c["budget"] |= {"max_actions": 8, "max_turns": 3}
    actions = NO_SOLUTION_LS20[:4] if game == "ls20" else [(6, 5, 5)] * 4
    from evolve.stub import ScriptedPlayer

    archive = loop.run(c, loop.Paths(root, title="t18"), 0, lambda _s: ScriptedPlayer(list(actions)), None,
                       log=lambda _m: None)
    report = analyze_mod.analyze(build_v0(c["v0_drop_prompts"]), archive["versions"][0], archive["versions"],
                                 game=c["game"], disclose=parts_disclosed(c))
    shutil.rmtree(root, ignore_errors=True)
    return report


# ---------------------------------------------------------------------------
# 2. measures on hand-built data
# ---------------------------------------------------------------------------


def _ep(seed: int, score: float, solved: bool, actions: int, tin: int, tout: int) -> dict[str, Any]:
    return {"seed": seed, "episode": seed, "score": score, "solved": solved, "actions_used": actions,
            "steps_to_clear": actions if solved else None, "tokens_in": tin, "tokens_out": tout}


def measures_checks() -> None:
    print("measures: token efficiency, plateau start, snapshots (#18)")
    eps = [_ep(1, 1.0, True, 30, 300, 30), _ep(2, 0.5, False, 200, 1000, 100), _ep(3, 1.0, True, 50, 200, 20),
           _ep(4, 0.25, False, 200, 900, 90), _ep(5, 1.0, True, 40, 200, 20)]
    e = measures.efficiency(eps)
    total = 330 + 1100 + 220 + 990 + 220
    check(e["player_tokens"] == total and e["tokens_per_clear"] == round(total / 3)
          and e["player_tokens_in"] == 2600 and e["player_tokens_out"] == 260,
          f"tokens per clear = all 5 episodes' player tokens / 3 clears = {e['tokens_per_clear']} "
          "(failed episodes count)")
    check(e["tokens_per_cleared_episode"] == 220 and e["actions_per_cleared_episode"] == 40
          and e["tokens_per_episode"] == 330 and e["clear_rate"] == 0.6,
          "medians: 220 tokens and 40 actions per cleared episode, 330 tokens per episode; clear rate 0.6")
    check(e["cheapest_clear"] == {"tokens": 220, "actions": 50, "seed": 3},
          f"cheapest clear: fewest player tokens, then the lower seed ({e['cheapest_clear']})")
    check(e["score_per_1m_tokens"] == round(3.75 / total * 1e6, 4), "score per 1M player tokens")
    none = measures.efficiency([_ep(s, 0.2, False, 200, 500, 50) for s in range(1, 6)])
    check(none["tokens_per_clear"] is None and none["cheapest_clear"] is None and none["n_clears"] == 0
          and none["score_per_1m_tokens"] is not None, "no clear: tokens per clear is None (\"no clear\"), "
          "the score per token still gives a number")

    def rounds(decisions: list[str]) -> list[dict[str, Any]]:
        return [{"round": i, "decision": d} for i, d in enumerate(decisions)]

    acc, rej = "accepted", "rejected"
    check(measures.plateau_start(rounds(["baseline", acc, rej, acc, rej, rej, rej, acc, rej, "no valid edits", rej])) == 3,
          "plateau start: the first round after which 3 rounds in a row accept nothing (accepts at 1, 3, 7 -> 3)")
    check(measures.plateau_start(rounds(["baseline"] + [rej] * 10)) == 0
          and measures.plateau_start(rounds(["baseline"] + [acc] * 10)) is None
          and measures.plateau_start(rounds(["baseline", acc, rej, rej])) is None,
          "plateau start 0 when nothing is ever accepted; none when every round accepts or the window is short")
    check(measures.drop_check({"stage": "replay", "op": "merge"}) == "merge-eq"
          and measures.drop_check({"stage": "replay", "edit": {"op": "add"}}) == "replay",
          "a merge that fails its replay is counted as merge-eq")
    archive = {"versions": [{"version": v, "round": i, "score_mean": s, "clear_rate": 0.0}
                            for i, (v, s) in enumerate([("v0", 0.3), ("v1", 0.5), ("v2", 0.4)])],
               "rounds": [{"round": 0, "parent_after": "v0"}, {"round": 1, "parent_after": "v1"},
                          {"round": 2, "parent_after": "v1"}]}
    added = measures.record_snapshots(archive, [1, 2, 5])
    first = copy.deepcopy(archive["snapshots"])
    archive["rounds"][2]["parent_after"] = "v2"
    again = measures.record_snapshots(archive, [1, 2, 5])
    check(added == ["best@r1", "best@r2"] and first["best@r2"]["version"] == "v1" and again == []
          and archive["snapshots"] == first,
          "best@rS = the parent after round S's gate; written once; a round not played yet gets none")
    full, bare = build_v0(), build_v0(["knowledge"])
    cfg = load("config_evolve_18.yaml", "ls20")
    a, b = measures.harness_size(full, cfg), measures.harness_size(bare, cfg)
    check(b["skills"] == 4 and b["notes_chars"] == 0 and a["notes_chars"] == len(KNOWLEDGE_V0)
          and b["system_prompt_chars"] == len(bare.render_system(6, True)),
          f"harness size: v0 has {b['skills']} skills, no notes; the system prompt the player reads "
          f"({b['system_prompt_chars']} chars)")


# ---------------------------------------------------------------------------
# 3. a scripted ls20 run: measures and snapshots in archive.json
# ---------------------------------------------------------------------------


def ls20_run() -> dict[str, Any]:
    """3 rounds on ls20 with config_evolve_18 (snapshots at rounds 2 and 3,
    so that both are reached), the #16 scripted Meta LLM and extractor."""
    print("a scripted 3-round ls20 run with config_evolve_18 (#18)")
    root = tempfile.mkdtemp(prefix="run18_ls20_")
    cfg = game_cfg("ls20")
    cfg["meta"]["max_edits"] = 4
    cfg["snapshots"] = [2, 3]
    cfg["rounds"] = 3
    seen: list[list[dict[str, str]]] = []
    archive = loop.run(cfg, loop.Paths(root, title="self-test"), 3, lambda k: StubPlayer(seed=k),
                       lambda: ScriptMeta(SECTION_SCRIPT, seen), log=lambda _m: None, fact_factory=LivesExtractor)
    state = read_json(os.path.join(root, "run_state.json"))
    rows = archive["rounds"]
    check([r["round"] for r in rows] == [0, 1, 2, 3] and all("measures" in r for r in rows)
          and all("efficiency" in v and "harness_size" in v for v in archive["versions"]),
          f"every round has its measures and every version its efficiency and size ({[r['decision'] for r in rows]})")
    versions = {v["version"]: v for v in archive["versions"]}
    for row in rows:
        m = row["measures"]
        child = versions.get(row.get("child"))
        attempts = (read_json(os.path.join(root, "reports", f"round_{row['round']}", "validation.json")) or {}).get(
            "attempts") or []
        meta = sum(int(a["meta"]["tokens_in"]) + int(a["meta"]["tokens_out"]) for a in attempts if a.get("meta"))
        extraction = sum(int(((a.get("info") or {}).get("factcheck_extraction") or {}).get(k) or 0)
                         for a in attempts for k in ("tokens_in", "tokens_out"))
        player = sum(e["tokens_in"] + e["tokens_out"] for e in child["episodes"]) if child else 0
        ok = (m["player_tokens"] == player and m["meta_tokens"] == meta + extraction
              and m["meta"]["propose_calls"] == len(attempts)
              and (child is None or row["round"] == 0 or child["meta_tokens"] == m["meta_tokens"]))
        check(ok, f"round {row['round']}: player tokens {m['player_tokens']} (the candidate's episodes) and Meta "
                  f"tokens {m['meta_tokens']} (Propose {meta} + fact-check extraction {extraction}) kept apart")
    check(rows[-1]["measures"]["run_tokens_cumulative"]
          == sum(r["measures"]["player_tokens"] + r["measures"]["meta_tokens"] for r in rows),
          "cumulative run tokens = player + Meta tokens over the rounds")
    snaps = archive["snapshots"]
    check(snaps["best@r2"]["version"] == rows[2]["parent_after"] and snaps["best@r3"]["version"] == rows[3]["parent_after"],
          f"snapshots: best@r2 = {snaps['best@r2']['version']}, best@r3 = {snaps['best@r3']['version']} "
          "(the parent after each round's gate)")
    check(archive["summary"]["snapshots"] == snaps,
          "the run summary's copy of the snapshots includes the one taken at the last round")
    r1 = rows[1]["measures"]
    attempts1 = read_json(os.path.join(root, "reports", "round_1", "attempts.json"))
    proposed1 = sum(len(a["rules"]) + len(a["meta"]["edits"]) + len(a["meta"].get("over_cap") or []) for a in attempts1)
    stages1: dict[str, int] = {}
    for d in (d for a in attempts1 for d in a["dropped"]):
        stages1[d["stage"]] = stages1.get(d["stage"], 0) + 1
    check(r1["edits"]["proposed"] == proposed1 and r1["edits"]["dropped_by_check"] == stages1
          and r1["edits"]["dropped"] == sum(stages1.values()) and r1["meta_input"]["chars"] > 0
          and r1["meta_input"]["rejected_section_chars"] > 0,
          f"round 1: edits proposed and dropped by check {r1['edits']['dropped_by_check']}, Meta input "
          f"{r1['meta_input']['chars']} chars (section {r1['meta_input']['rejected_section_chars']})")
    summary = archive["summary"]
    block = summary["blocks"]["rounds 1-2"]
    check(block["rounds_played"] == [1, 2] and block["gain"] == round(
        versions[rows[2]["parent_after"]]["score_mean"] - versions["v0"]["score_mean"], 4)
          # Written at the last gate; the state file is saved once more at the loop's end.
          and summary["plateau_window"] == 3 and 0 < summary["time_used_s"] <= state["time_used_s"],
          f"run summary: rounds 1-2 vs 3-3 (gain {block['gain']}, run tokens {block['run_tokens']}), plateau start "
          f"{summary['plateau_start']}, last accepted round {summary['last_accepted_round']}")
    walls = [r["measures"]["wall_s"] for r in rows]
    check(all(w > 0 for w in walls), f"wall time per round from run_state.json's stages ({walls} s)")
    before = json.dumps({k: archive[k] for k in ("rounds", "snapshots")}, sort_keys=True)
    again = loop.run(cfg, loop.Paths(root, title="self-test"), 3, lambda k: StubPlayer(seed=k),
                     lambda: ScriptMeta(SECTION_SCRIPT, []), log=lambda _m: None, fact_factory=LivesExtractor)
    after = json.dumps({k: again[k] for k in ("rounds", "snapshots")}, sort_keys=True)
    check(json.loads(before)["snapshots"] == json.loads(after)["snapshots"]
          and [r["measures"]["player_tokens"] for r in again["rounds"]] == [r["measures"]["player_tokens"] for r in rows],
          "resuming the finished run plays nothing and leaves the measures and snapshots as they were")
    return {"root": root, "cfg": cfg, "seen": seen, "archive": archive}


# ---------------------------------------------------------------------------
# 4. leak test on ls20, and a full Meta input for all three games
# ---------------------------------------------------------------------------


def leak_checks(run: dict[str, Any]) -> None:
    print("leak test on ls20 (#15 and #16's, under #18's rules), and all three games' Meta input (#18)")
    check(all(leaks("ls20", s) for s in SAMPLES["ls20"]), "ls20: the scanner finds each kind of fact")
    cfg = run["cfg"]
    v0 = build_v0(cfg["v0_drop_prompts"])
    v0_text = "\n".join([v0.render_system(int(cfg["budget"]["actions_per_turn"]), True),
                         *v0.prompts.values(), *v0.steps, *v0.skills.values()])
    check(leaks("ls20", v0_text) == [], "ls20: v0 (prompts, steps, skills, rendered system prompt): none")
    check(leaks("ls20", build_v0().render_system(6)) != [],
          "ls20: (#14's v0, with `knowledge`, is caught: the scan is not vacuous)")
    # Analyze's and the frame evidence's source code hold ls20's disclosed-
    # parts branch, which #18 switches off; their output is scanned below.
    templates = {"Meta LLM system prompt": META_SYSTEM, "the neutral score paragraph": SCORE_UNDISCLOSED,
                 "#16 Meta texts": STATE_CHANGE_TEXT + REPEAT_TEXT + PLAYER_RECORD_TEXT,
                 "sandbox API text (with action_log)": api_doc(6, True)}
    for name, text in templates.items():
        check(leaks("ls20", text) == [], f"ls20: {name}: none {leaks('ls20', text) or ''}")
    seen = run["seen"]
    fulls = ["\n\n".join(m["content"] for m in call) for call in seen]
    sections = [call[-1]["content"][call[-1]["content"].find("REJECTED SINCE CURRENT PARENT"):] for call in seen]
    check(len(fulls) >= 3 and all(leaks("ls20", t) == [] for t in fulls) and all(SCORE_UNDISCLOSED in t for t in fulls)
          and not any("LEARNED SKILL LIBRARY" in t or "position 0.4" in t for t in fulls),
          f"ls20: every full Meta LLM input of the run ({len(fulls)}): none; the neutral score paragraph")
    check(all(leaks("ls20", s) == [] for s in sections) and any("rejected at the Gate" in s for s in sections),
          "ls20: every \"Rejected since current parent\" section: none (one lists a Gate rejection)")
    check(not any("tokens_per_clear" in t or "harness_size" in t for t in fulls),
          "the #18 measures in archive.json do not reach the Meta LLM's input")
    reports = [read_json(os.path.join(run["root"], "reports", f"round_{k}", "analysis.json")) for k in (1, 2, 3)]
    check(all(r is not None and r["goal_parts"] == {} and all("goal_parts" not in e and "goal_failure" not in e
                                                               for e in r["episodes"]) for r in reports)
          and all(leaks("ls20", json.dumps(r, default=str)) == [] for r in reports),
          "ls20: the stored Analyze reports: scores only, no goal parts or failure lines; none")
    goal = json.dumps(run["archive"]["versions"][0]["episodes"][0]["goal"])
    check("moves_to_goal" in goal and "rotation" in goal,
          "ls20: (the scorer's own record holds its parts, so the scans are not vacuous)")

    root = tempfile.mkdtemp(prefix="leak18_ls20_")
    player = CapturePlayer(NO_SOLUTION_LS20 * 3)
    episode = play("ls20", player.actions, root, player=player, cfg=game_cfg("ls20"))
    records = logged_records(episode)
    context = "\n".join(player.seen)
    check(leaks("ls20", context) == [] and leaks("ls20", json.dumps(records)) == [] and "ACTION RECORD" in context,
          "ls20: the player's turn messages with the action record, and the logged records: none")
    keys = set().union(*(set(r) for r in records))
    check(keys <= RECORD_KEYS, f"ls20: the record holds frame observations only ({sorted(keys)})")
    sandbox = Sandbox(preload={}, time_limit_s=5)
    tries = ["open('scorer/ls20/GAME_NOTES.md').read()", "import scorer", "__import__('evolve.goal_score')"]
    check(all(sandbox.run(code).error for code in tries), "the sandbox cannot read scorer/ls20/ or import the scorer")

    for game in GAMES:
        g = game_cfg(game)
        full = "\n\n".join(m["content"] for m in meta_messages(_tiny_report(game, g), build_v0(g["v0_drop_prompts"]), g))
        check(leaks(game, full) == [] and SCORE_UNDISCLOSED in full and "LEARNED SKILL LIBRARY" not in full,
              f"{game}: a full Meta LLM input under config_evolve_18: none, the neutral score paragraph")
    check(set(GAMES) <= set(LEAK_PATTERNS), "all three games' notes are scanned")
    from evolve.smoke import split_leaks

    # Smoke job 75833: vc33's real Meta input held "maroon(61,33)" from the
    # player's own notes (its object list); that is an observation, a fact in
    # the harness's text is a leak.
    ours, theirs = split_leaks("vc33", "final_notes: Now testing maroon(61,33) size16\nHINT: press button (30, 16)",
                               "Now testing: maroon(61,33) size16")
    check(ours == ["solution: 'button (30, 16'"] and theirs == ["solution: '(61,33)'"],
          "smoke's scan of a real Meta input: a fact only in the player's own text is an observation, "
          "one in the harness's text is still a leak")


# ---------------------------------------------------------------------------
# 5. the final check
# ---------------------------------------------------------------------------


def final_check_checks(run: dict[str, Any]) -> None:
    print("final check on new seeds (#18)")
    cfg = copy.deepcopy(run["cfg"])
    out = tempfile.mkdtemp(prefix="fc18_")
    snaps = run["archive"]["snapshots"]
    cfg["final_check"] = {"seeds": [6, 7], "labels": ["v0", "best@r2", "best@r3"], "root": out}
    saved = read_json(os.path.join(run["root"], "archive.json"))
    plan = final_check.plan(saved, ["v0", "best@r2", "best@r3"])
    check([p["version"] for p in plan] == ["v0", snaps["best@r2"]["version"], snaps["best@r3"]["version"]],
          f"the plan reads the versions from archive.json's snapshots ({plan})")
    try:
        final_check.plan(saved, ["v0", "best@r10"])
        missing = False
    except ValueError:
        missing = True
    check(missing, "a label whose snapshot is not in the archive (the run has not reached it) is refused")
    synthetic = {"snapshots": {"best@r5": {"version": "v3"}, "best@r10": {"version": "v3"}}}
    check(final_check.plan(synthetic, ["v0", "best@r5", "best@r10"])[2]["same_as"] == "best@r5"
          and final_check.plan({"snapshots": {"best@r5": {"version": "v0"}}}, ["v0", "best@r5"])[1]["same_as"] == "v0",
          "best@r10 = best@r5 (or best@r5 = v0) is played once and marked same_as")

    ccfg = final_check.check_cfg(cfg)
    ckpt = Checkpoint(os.path.join(out, "ls20"), ccfg, log=lambda _m: None)
    lines = final_check.run(ccfg, run["root"], out, lambda s: StubPlayer(seed=s), lambda _m: None, ckpt)
    merged = final_check.read_lines(os.path.join(out, "results.jsonl"))
    played = [p for p in plan if not p["same_as"]]
    episodes = [read_json(os.path.join(out, "ls20", "reports", f"round_{i}", "episodes.json")) for i, p in
                enumerate(plan) if not p["same_as"]]
    check(len(lines) == 6 and merged == lines and all(set(line) == set(final_check.FIELDS) for line in lines)
          and [line["seed"] for line in lines] == [6, 7] * 3,
          f"results.jsonl: one line per episode, 3 labels x seeds 6-7, the issue's fields "
          f"({len(played)} version(s) played)")
    check(all(len(e) == 2 for e in episodes) and all(line["player_tokens"] == line["tokens_in"] + line["tokens_out"]
                                                     for line in lines),
          "each played version's episodes are saved; player tokens = in + out")
    for p in plan:
        if p["same_as"]:
            mine = [line for line in lines if line["version_label"] == p["label"]]
            theirs = [line for line in lines if line["version_label"] == p["same_as"]]
            check(all(m["same_as"] == p["same_as"] and m["score"] == t["score"] for m, t in zip(mine, theirs)),
                  f"{p['label']} = {p['same_as']} ({p['version']}): copied, not replayed")
    trajectory = os.path.join(out, "ls20", "trajectories", "round_0", "seed_6.jsonl")
    stamp = os.path.getmtime(trajectory)
    from evolve_run import stage_final_check

    args = argparse.Namespace(resume=True, stub=True, break_lock=False, time_limit_min=None, elapsed_min=0.0,
                              stop_by_min=None)
    code = stage_final_check(cfg, run["root"], args)
    check(code == 0 and os.path.getmtime(trajectory) == stamp,
          "the runner stage on the same output: finished episodes are not played again")
    later = [i for i, p in enumerate(plan) if i > 0 and not p["same_as"]]
    if later:
        shutil.rmtree(os.path.join(out, "ls20", "reports", f"round_{later[-1]}"))
        os.remove(os.path.join(out, "ls20", "run_state.json"))
        code = stage_final_check(cfg, run["root"], argparse.Namespace(**{**vars(args), "resume": False}))
        lines2 = final_check.read_lines(os.path.join(out, "ls20", "results.jsonl"))
        check(code == 0 and os.path.getmtime(trajectory) == stamp and len(lines2) == 6
              and len(read_json(os.path.join(out, "ls20", "reports", f"round_{later[-1]}", "episodes.json"))) == 2
              and read_json(os.path.join(out, "ls20", "run_state.json"))["status"] == "finished",
              f"a label whose episodes are gone (label {later[-1]}) is played again; v0's are kept, not replayed")
    check(stage_final_check(cfg, run["root"], argparse.Namespace(**{**vars(args), "resume": False})) == 3,
          "an output that holds a final check is refused without --resume")


# ---------------------------------------------------------------------------
# 6. the graphs
# ---------------------------------------------------------------------------


def plot_checks() -> None:
    print("scripts/plot_final_check.py on a small saved results file (#18)")
    try:
        import matplotlib  # noqa: F401
    except ImportError:
        print("  skip: matplotlib is not installed here (the script runs on the agent's machine)")
        return
    sys.path.insert(0, "scripts")
    import plot_final_check

    fixtures = os.path.join("scripts", "fixtures")
    out = tempfile.mkdtemp(prefix="plot18_")
    results = os.path.join(fixtures, "final_check_sample.jsonl")
    paths = plot_final_check.main(["--results", results, "--out", out]
                                  + sum((["--archive", f"{g}={os.path.join(fixtures, f'archive_{g}.json')}"]
                                         for g in GAMES), []))
    pngs = [paths[n] for n in ("final_check_score.png", "final_check_efficiency.png", "seen_vs_unseen.png")]
    ok = True
    for path in pngs:
        with open(path, "rb") as handle:
            ok = ok and handle.read(8) == b"\x89PNG\r\n\x1a\n" and os.path.getsize(path) > 20000
    check(ok, "the three figures are written as PNGs")
    from PIL import Image

    sizes = [Image.open(p).info.get("dpi") for p in pngs]
    check(all(d and round(d[0]) == 150 for d in sizes), f"PNG at 150 dpi ({[d and round(d[0]) for d in sizes]})")
    with open(paths["final_check.csv"], encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    lines = final_check.read_lines(results)
    seen = {g: {v["version"]: v["score_mean"] for v in json.load(open(os.path.join(fixtures, f"archive_{g}.json")))["versions"]}
            for g in GAMES}
    bad = []
    for row in rows:
        eps = [line for line in lines if line["game"] == row["game"] and line["version_label"] == row["version_label"]]
        clears = [e for e in eps if e["cleared"]]
        tokens = sum(e["player_tokens"] for e in eps)
        want = {"n_episodes": len(eps), "score_mean": round(statistics.fmean(e["score"] for e in eps), 4),
                "clear_rate": round(len(clears) / len(eps), 4), "n_clears": len(clears),
                "tokens_per_clear": round(tokens / len(clears)) if clears else None,
                "tokens_per_cleared_episode": statistics.median([e["player_tokens"] for e in clears]) if clears else None,
                "actions_per_cleared_episode": statistics.median([e["actions"] for e in clears]) if clears else None,
                "tokens_per_episode": statistics.median([e["player_tokens"] for e in eps]),
                "score_mean_seeds_1_5": seen[row["game"]].get(row["version_id"])}
        for key, value in want.items():
            got = row[key]
            if (value is None and got != "") or (value is not None and abs(float(got) - float(value)) > 1e-9):
                bad.append(f"{row['game']} {row['version_label']} {key}: {got} != {value}")
    check(len(rows) == 9 and not bad, f"final_check.csv: 9 rows, every number matches the results file {bad or ''}")
    ft09 = [r for r in rows if r["game"] == "ft09"]
    check(ft09[2]["same_as"] == "best@r5" and ft09[0]["tokens_per_clear"] == "",
          "a version with no clear has an empty tokens-per-clear cell (\"no clear\" in the graph); same_as kept")


def main() -> None:
    config_checks()
    measures_checks()
    run = ls20_run()
    leak_checks(run)
    final_check_checks(run)
    plot_checks()


if __name__ == "__main__":
    main()
    print("all #18 self-tests passed")
