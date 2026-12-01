"""Self-tests for issue #17 (Fix B): the "How the clear happened" block, the
board of the attempt that cleared kept out of the Meta LLM's input, and the
leak test extended to the clear.

Data: #16's saved runs (rounds 0-4 of ft09-v4 and vc33-v4, with round 5's
report: scorer/fixtures17/*.tgz, made by analysis/issue17_fixtures.py),
unpacked into a temporary directory, so #16's run directories are only read;
and short scripted episodes on the real games, which click known places (see
scorer/<game>/GAME_NOTES.md), so they live under scorer/ as #15's and #16's
tests do. No model is called.

Run with `python -m scorer.tests17` or through `python -m evolve.selftest`.
"""

from __future__ import annotations

import copy
import json
import os
import re
import tarfile
import tempfile
from dataclasses import dataclass
from typing import Any

import numpy as np
import yaml

os.environ.setdefault("OPERATION_MODE", "offline")

from evolve import analyze as analyze_mod  # noqa: E402
from evolve import clear_block, frame_evidence, loop  # noqa: E402
from evolve.action_loop import COLOUR_NAMES, load_frames, read_records  # noqa: E402
from evolve.harness import load_harness  # noqa: E402
from evolve.propose import CLEAR_TEXT, meta_messages  # noqa: E402
from evolve.replay import tool_calls  # noqa: E402
from evolve.stub import ScriptedPlayer, StubPlayer  # noqa: E402
from harness.model import ModelResponse  # noqa: E402
from scorer.tests import NO_SOLUTION, WIN, leaks  # noqa: E402
from scorer.tests16 import INTERPRETIVE, ScriptMeta  # noqa: E402

GAMES = ("ft09", "vc33")
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures17")

# #16's ft09 win the issue describes: v4, round 4, seed 5.
SEED5_BLOCK = [
    "How the clear happened (seed 5, round 4, v4)",
    "- Cleared at step 37.",
    "- Game over at step 33, then restart. 1 game over in this episode.",
    "- Clear came 4 actions after the restart.",
    "- Bar (row 63, cols 0–63) at the clear: 6 / 64 filled (9%). At the restart: 64 / 64 (100%).",
    "- Warning: the player's last notes were written at step 30, before the restart after step 33.",
    "  They describe the attempt that ended in game over, not the attempt that cleared.",
]
# What #16's round-5 Meta input showed of that win's board: the player's reply
# one step before the clear, the clearing step's colour counts, and a click
# after the restart with its colours. Fix B must take all of them out.
SEED5_SHOWN_IN_16 = [
    "Row 36: maroon(9), maroon(9), maroon(9)",
    "(36,36)=maroon, (36,44)=maroon, (36,52)=maroon",
    "536x 9->4, 476x 8->4",
    "38 cells changed in rows44-63,cols36-63 (36x 9->8, 2x 12->11)",
]
COLOUR_WORDS = re.compile(r"\b(colou?r\w*|" + "|".join(sorted({str(n).lower() for n in COLOUR_NAMES.values()}))
                          + r")\b", re.IGNORECASE)


def check(condition: bool, label: str) -> None:
    print(f"  {'ok  ' if condition else 'FAIL'} {label}")
    if not condition:
        raise SystemExit(f"self-test failed: {label}")


def game_cfg(game: str, config: str = "config_evolve_17.yaml") -> dict[str, Any]:
    from evolve_run import apply_game

    with open(config, encoding="utf-8") as handle:
        cfg = yaml.safe_load(handle)
    apply_game(cfg, game)
    return cfg


# ---------------------------------------------------------------------------
# #16's saved runs
# ---------------------------------------------------------------------------


def unpack(game: str) -> tuple[str, dict[str, Any]]:
    """#16's run of `game` in a temporary directory, the archive's paths
    pointing there."""
    root = tempfile.mkdtemp(prefix=f"fix17_{game}_")
    with tarfile.open(os.path.join(FIXTURES, f"{game}-v4.tgz")) as tar:
        tar.extractall(root, filter="data")
    run = os.path.join(root, "runs", f"{game}-v4").replace(os.sep, "/")
    with open(os.path.join(run, "archive.json"), encoding="utf-8") as handle:
        archive = json.load(handle)
    for version in archive["versions"]:
        for episode in version["episodes"]:
            for key in ("trajectory", "frames"):
                episode[key] = episode[key].replace(f"runs/{game}-v4/", run + "/")
    return run, archive


def entry(archive: dict[str, Any], version: str) -> dict[str, Any]:
    return next(v for v in archive["versions"] if v["version"] == version)


def saved(run: str, name: str) -> Any:
    with open(os.path.join(run, "reports", "round_5", name), encoding="utf-8") as handle:
        return json.load(handle)


def round5(game: str, run: str, archive: dict[str, Any], clear: bool) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Round 5's report and Meta input, as the loop builds them: parent v4,
    the archive as of round 4. "Rejected since current parent" is #16's,
    taken from the saved report (Fix B does not change it)."""
    rounds = archive["rounds"][:5]
    parent_name = rounds[-1]["parent_after"]
    versions = [v for v in archive["versions"] if v["round"] <= 4]
    rejected = [entry(archive, r["child"]) for r in rounds
                if r.get("parent_before") == parent_name and r.get("decision") == "rejected"][-1:]
    parent = load_harness(parent_name, os.path.join(run, "harnesses"))
    report = analyze_mod.analyze(parent, entry(archive, parent_name), versions, rejected, game=game,
                                 clear_block=clear)
    report["rejected_since_parent"] = saved(run, "analysis.json")["rejected_since_parent"]
    config = "config_evolve_17.yaml" if clear else "config_evolve_16.yaml"
    return report, meta_messages(report, parent, game_cfg(game, config))


def episode_of(archive: dict[str, Any], round_index: int, seed: int) -> dict[str, Any]:
    version = next(v for v in archive["versions"] if v["round"] == round_index)
    item = next(e for e in version["episodes"] if e["seed"] == seed)
    return {"seed": seed, "episode": item["episode"], "records": read_records(item["trajectory"]),
            "frames": item["frames"], "solved": item["solved"]}


def run_episodes(archive: dict[str, Any], last_round: int = 4) -> list[dict[str, Any]]:
    return [{"records": read_records(e["trajectory"]), "frames": e["frames"]}
            for v in archive["versions"] if v["round"] <= last_round for e in v["episodes"]]


# ---------------------------------------------------------------------------
# The leak checks for one cleared episode
# ---------------------------------------------------------------------------


def block_problems(game: str, lines: list[str]) -> list[str]:
    """The block reports observations: no cell values or colours, no
    before->after changes, no interpretive words, no game notes."""
    text = "\n".join(lines)
    problems = []
    if "->" in text or "→" in text:
        problems.append("a before->after change")
    if COLOUR_WORDS.search(text):
        problems.append(f"a colour: {COLOUR_WORDS.search(text).group(0)!r}")
    if INTERPRETIVE.search(text):
        problems.append(f"an interpretive word: {INTERPRETIVE.search(text).group(0)!r}")
    problems += leaks(game, text)
    return problems


def clear_problems(text: str, report: dict[str, Any], episode: dict[str, Any], data: dict[str, Any]) -> list[str]:
    """What the Meta input `text` (built from `report`) may not show of a
    cleared episode: its clearing step other than as "level cleared at step
    N", the cell values of its attempt that cleared (the restart-to-clear
    diff), its final frame or the board before the clear, and the player's
    reply or output from that attempt."""
    seed, (restart, clear) = episode["seed"], data["final_attempt"]
    problems = []
    if f"level cleared at step {clear}" not in text:
        problems.append("no 'level cleared at step N' line")
    for line in text.splitlines():
        match = re.search(rf"\bseed {seed} step (\d+)\b", line)
        if not match:
            continue
        step = int(match.group(1))
        if step == clear:
            problems.append(f"the clearing step as an event: {line.strip()[:120]}")
        elif restart < step < clear and ("values before" in line or "->" in line
                                         or frame_evidence.VALUES_LEFT_OUT not in line):
            problems.append(f"cell values after the restart: {line.strip()[:120]}")
    actions = [a for r in tool_calls(episode["records"]) for a in r.get("actions") or []]
    clearing = next(a for a in actions if int(a["action_index"]) == clear)
    pairs = re.search(r"\((\d+x -?\d+->-?\d+(?:, )?)+\)", clearing["effect"])
    if clearing["effect"] in text or (pairs and pairs.group(0) in text):
        problems.append("the clearing step's effect with its value counts")
    frames = load_frames(episode["frames"]) if isinstance(episode["frames"], str) else episode["frames"]
    for name, grid in (("the board before the clear", np.asarray(frames[clearing["frame_before"]])),
                       ("the final frame", np.asarray(frames[clearing["frame_after"]]))):
        for row in grid:
            if "".join(format(int(v), "x") for v in row) in text or ", ".join(str(int(v)) for v in row) in text:
                problems.append(f"a full row of {name}")
                break
    spans, before = {}, 0
    for record in tool_calls(episode["records"]):
        spans[record["turn"]] = (before, record["actions_used"])
        before = record["actions_used"]
    by_turn = {r["turn"]: r for r in tool_calls(episode["records"])}
    of = (report.get("clear_blocks") or {}).get("excerpt_episodes") or {}
    for kind in ("best_episode", "worst_episode"):
        if kind in of and of[kind] != episode["episode"]:
            continue  # an excerpt of another episode
        if not of and not any(t["reply"] == (by_turn.get(t["turn"], {}).get("reply") or "")[:1400]
                              for t in report["excerpts"][kind]):
            continue  # #16's report: an excerpt of another episode
        for turn in report["excerpts"][kind]:
            start, end = spans[turn["turn"]]
            if start >= restart and turn["reply"] != clear_block.HIDDEN_TEXT:
                problems.append(f"{kind}: the reply of turn {turn['turn']}, written after the restart")
            if (start >= restart or end > restart) and turn["stdout"] != clear_block.HIDDEN_TEXT:
                problems.append(f"{kind}: the output of turn {turn['turn']}, printed after the restart")
            for line, item in zip(turn["actions"], by_turn[turn["turn"]]["actions"]):
                if int(item["action_index"]) > restart and re.search(r"\d+x -?\d+->-?\d+", line):
                    problems.append(f"{kind}: step {item['action_index']} with its value counts")
    return problems


# ---------------------------------------------------------------------------
# 1. #16's seed-5 win
# ---------------------------------------------------------------------------


def seed5_checks(runs: dict[str, Any]) -> None:
    print("\"How the clear happened\" on #16's seed-5 win (ft09, v4, round 4)")
    run, archive = runs["ft09"]
    episode = episode_of(archive, 4, 5)
    bars = clear_block.bar_regions(run_episodes(archive))
    check(bars == [(63, 0, 63, 63)], f"the bar is found from the frames, not given: {bars}")
    made = clear_block.block(episode, bars, 4, "v4")
    data = made["facts"]
    check(made["lines"] == SEED5_BLOCK, "the block:\n      " + "\n      ".join(made["lines"]))
    check(data["clear_step"] == 37 and data["game_overs"] == [33] and data["actions_after_last_restart"] == 4,
          "clear step 37, a game over and restart at step 33 before it, the clear 4 actions after the restart")
    bar = data["bars"][0]
    check(bar["at_clear"] / bar["total"] <= 0.1 and bar["at_restart"] == bar["total"] == 64,
          f"the bar almost empty at the clear ({bar['at_clear']}/{bar['total']}), full at the restart")
    check(data["notes_warning"] and data["notes_written"] == {"turn": 9, "step": 30},
          "the notes warning: the last notes are turn 9's, written at step 30, before the restart after step 33")
    again = clear_block.block(episode_of(archive, 4, 5), clear_block.bar_regions(run_episodes(archive)), 4, "v4")
    check(again == made, "the same trajectory gives the same block twice")
    check(block_problems("ft09", made["lines"]) == [],
          f"the block reports observations only {block_problems('ft09', made['lines']) or ''}")


# ---------------------------------------------------------------------------
# 2-3. a clear with no game over; no clear
# ---------------------------------------------------------------------------


@dataclass
class NotesPlayer(ScriptedPlayer):
    """A scripted player whose cell sets `notes` first, every turn."""

    def complete(self, messages, max_tokens=None) -> ModelResponse:
        response = super().complete(messages, max_tokens)
        turn = re.search(r"^STATUS: turn (\d+)/", messages[-1]["content"], re.MULTILINE)
        text = response.text.replace("```python\n", f"```python\nnotes = 'turn {turn.group(1) if turn else 0}'\n", 1)
        return ModelResponse(text=text, tokens_in=10, tokens_out=10, latency_ms=1)


def played(game: str, actions: list[Any], root: str, seed: int) -> dict[str, Any]:
    from scorer.tests16 import play

    episode = play(game, actions, root, seed=seed, player=NotesPlayer(list(actions)))
    episode["solved"] = episode["outcome"].solved
    return episode


# ft09: 32 clicks on one tile end in game over (the bar fills), then the
# winning clicks on the restarted board: the seed-5 pattern, played.
GAME_OVER_THEN_WIN = {"ft09": [(6, 45, 37)] * 32 + WIN["ft09"]}


def scripted_checks() -> None:
    print("a clear with no game over, a clear after a game over, and no clear (played, scripted)")
    for game in GAMES:
        root = tempfile.mkdtemp(prefix=f"clear17_{game}_")
        direct = played(game, WIN[game], root, seed=1)
        none = played(game, NO_SOLUTION[game], root, seed=2)
        bars = clear_block.bar_regions([direct, none])
        made = clear_block.block(direct, bars, 0, "v0")
        lines = made["lines"]
        check(direct["solved"] and "- No game over before the clear." in lines
              and not any("Warning" in line for line in lines)
              and f"- Clear came {len(WIN[game])} actions after the episode start." in lines,
              f"{game}: a clear with no game over says so plainly, with no notes warning")
        check(clear_block.block(none, bars, 0, "v0") is None and not none["solved"],
              f"{game}: an episode without a clear gets no block")
    episode = played("ft09", GAME_OVER_THEN_WIN["ft09"], tempfile.mkdtemp(prefix="clear17_go_"), seed=3)
    made = clear_block.block(episode, clear_block.bar_regions([episode]), 0, "v0")
    data = made["facts"]
    check(episode["solved"] and data["game_overs"] == [32] and data["clear_step"] == 36
          and data["actions_after_last_restart"] == 4,
          f"ft09 played: game over at step 32, restart, clear at step 36, 4 actions after ({data['game_overs']}, "
          f"{data['clear_step']})")
    check(data["notes_warning"] and data["notes_written"]["step"] == 30
          and "before the restart after step 32." in "\n".join(made["lines"]),
          "ft09 played: the notes were last set by the turn written at step 30, before the restart: warned")


# ---------------------------------------------------------------------------
# 4. vc33's cleared episodes from #16
# ---------------------------------------------------------------------------


def vc33_checks(runs: dict[str, Any]) -> None:
    print("vc33's cleared episodes from #16 (a second game, no new play)")
    run, archive = runs["vc33"]
    bars = clear_block.bar_regions(run_episodes(archive))
    check(bars == [(0, 0, 0, 63)], f"vc33's bar is found too: {bars}")
    made = []
    for version in archive["versions"]:
        if version["round"] > 4:
            continue
        for item in version["episodes"]:
            if item["solved"]:
                episode = episode_of(archive, version["round"], item["seed"])
                made.append(clear_block.block(episode, bars, version["round"], version["version"]))
    check(len(made) == 12 and all(m and m["lines"][1].startswith("- Cleared at step") for m in made),
          f"a block for each of the {len(made)} cleared episodes (v2 x3, v3 x4, v4 x5), without errors")
    check(all(block_problems("vc33", m["lines"]) == [] for m in made), "each reports observations only")
    plain = [m for m in made if not m["facts"]["game_overs"]]
    check(len(plain) == 9 and all("- No game over before the clear." in m["lines"]
                                   and not any("Warning" in line for line in m["lines"]) for m in plain),
          f"the {len(plain)} clears with no game over say so, with no warning")


# ---------------------------------------------------------------------------
# 5. the leak test, on #16's data and on a scripted run through the loop
# ---------------------------------------------------------------------------


def leak_checks(runs: dict[str, Any]) -> None:
    print("leak test: nothing of the board at the clear in the Meta LLM's input (#17)")
    check(leaks("ft09", CLEAR_TEXT) == [] and leaks("vc33", CLEAR_TEXT) == [] and not INTERPRETIVE.search(CLEAR_TEXT),
          "the Meta prompt's paragraph on the block: no game notes, no interpretive words")
    for game in GAMES:
        run, archive = runs[game]
        old_report, old_messages = round5(game, run, archive, clear=False)
        report, messages = round5(game, run, archive, clear=True)
        full = "\n\n".join(m["content"] for m in messages)
        blocks = report["clear_blocks"]["blocks"]
        version = blocks[0]["version"]
        episodes = {b["seed"]: episode_of(archive, 4, b["seed"]) for b in blocks}
        problems = {b["seed"]: clear_problems(full, report, episodes[b["seed"]], b["facts"]) for b in blocks}
        check(blocks and all(p == [] for p in problems.values()),
              f"{game} round 5 ({version}, seeds {sorted(problems)} cleared): no clearing step but 'level cleared at "
              f"step N', no cell values from the restart to the clear, no final frame or board before the clear, no "
              f"player reply or output from the attempt that cleared {[p for p in problems.values() if p] or ''}")
        check(all(block_problems(game, b["lines"]) == [] for b in blocks), f"{game}: every block: none")
        old_full = "\n\n".join(m["content"] for m in old_messages)
        found = [p for s in problems for p in clear_problems(old_full, old_report, episodes[s], next(
            b["facts"] for b in blocks if b["seed"] == s)) if not p.startswith("no 'level cleared")]
        check(found != [], f"{game}: the same checks find what #16's input showed ({len(found)} items, e.g. "
                           f"{found[0] if found else ''!r})")
        if game == "ft09":
            check(all(p in old_full for p in SEED5_SHOWN_IN_16) and not any(p in full for p in SEED5_SHOWN_IN_16),
                  "ft09: #16's input showed the seed-5 board one step before the clear, the clearing step's colour "
                  "counts and the colours after the restart; #17's shows none of them")
            digest = next(e for e in report["episodes"] if e["seed"] == 5)
            keys = list(digest)
            check(keys.index("how_the_clear_happened") == keys.index("final_notes") - 1
                  and digest["how_the_clear_happened"] == SEED5_BLOCK
                  and full.index("How the clear happened (seed 5") < full.index(json.dumps(digest["final_notes"],
                                                                                         ensure_ascii=False)[:60]),
                  "ft09: the block is in the Meta input, right before seed 5's notes")
    # Through the loop: v0 on 5 seeds, two of them clear (one after a game
    # over), then round 1's Meta input.
    cfg = game_cfg("ft09")
    cfg["budget"] |= {"max_actions": 40, "max_turns": 10}
    cfg["factcheck"]["enabled"] = False
    root = tempfile.mkdtemp(prefix="loop17_")
    scripts = {1: GAME_OVER_THEN_WIN["ft09"], 2: WIN["ft09"]}
    seen: list[list[dict[str, str]]] = []
    meta_script = [[{"op": "add", "target": "prompt", "name": "tips", "rationale": "r",
                     "content": "TIPS\n- Note which cells each click changes."}]]
    archive = loop.run(cfg, loop.Paths(root, title="self-test"), 1,
                       lambda seed: NotesPlayer(list(scripts.get(seed, NO_SOLUTION["ft09"]))),
                       lambda: ScriptMeta(meta_script, seen), log=lambda _m: None)
    v0 = entry(archive, "v0")
    full = "\n\n".join(m["content"] for m in seen[0])
    report = json.load(open(os.path.join(root, "reports", "round_1", "analysis.json"), encoding="utf-8"))
    blocks = report["clear_blocks"]["blocks"]
    check(sorted(b["seed"] for b in blocks) == [1, 2] and seen[0][1]["content"].count("\"how_the_clear_happened\"") == 2
          and "level cleared at step 36" in full and "level cleared at step 4" in full,
          "loop: round 1's Meta input has a block for each of v0's two clears, and none for the other three")
    by_seed = {b["seed"]: b for b in blocks}
    problems = {s: clear_problems(full, report, {"seed": s, **episode_of(archive, 0, s)}, b["facts"])
                for s, b in by_seed.items()}
    check(all(p == [] for p in problems.values()) and leaks("ft09", full) == []
          and all(block_problems("ft09", b["lines"]) == [] for b in blocks),
          f"loop: the leak test on that input: none {[p for p in problems.values() if p] or ''}")
    check(any("Warning" in line for line in by_seed[1]["lines"])
          and not any("Warning" in line for line in by_seed[2]["lines"]) and v0["clear_rate"] == 0.4,
          "loop: the clear after a game over carries the notes warning, the direct clear does not")
    check(CLEAR_TEXT in seen[0][0]["content"], "loop: the Meta prompt describes the block")


# ---------------------------------------------------------------------------
# 6. old configs unchanged
# ---------------------------------------------------------------------------


def unchanged_checks(runs: dict[str, Any]) -> None:
    print("#16's configs unchanged: without clear_block, Analyze and the Meta input are #16's")
    for game in GAMES:
        run, archive = runs[game]
        report, messages = round5(game, run, archive, clear=False)
        stored = saved(run, "analysis.json")
        for item in (report, stored):
            item["frame_evidence"].pop("per_step_files")
        differing = sorted(k for k in set(report) | set(stored) if report.get(k) != stored.get(k))
        check(differing == [], f"{game}: round 5's report rebuilt is #16's saved one {differing or ''}")
        chars = sum(len(m["content"]) for m in messages)
        logged = saved(run, "attempts.json")[0]["meta"]["prompt_chars"]
        check(chars == logged and "how_the_clear_happened" not in messages[0]["content"] + messages[1]["content"],
              f"{game}: its Meta input has the length #16 logged ({chars} = {logged}), and no block")
    evidence = frame_evidence.build([{"seed": 1, "records": [], "frames": []}])
    check("cleared" not in evidence, "the frame evidence without clears has no 'cleared' key")
    cfg = game_cfg("ft09", "config_evolve_16.yaml")
    check(not (cfg.get("analyze") or {}).get("clear_block") and game_cfg("ft09")["analyze"]["clear_block"],
          "config_evolve_16.yaml has no clear_block; config_evolve_17.yaml turns it on")


def main() -> None:
    runs = {game: unpack(game) for game in GAMES}
    seed5_checks(runs)
    scripted_checks()
    vc33_checks(runs)
    leak_checks(runs)
    unchanged_checks(runs)


if __name__ == "__main__":
    main()
    print("all #17 self-tests passed")
