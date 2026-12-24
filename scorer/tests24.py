"""Self-tests for issue #24 (Fix E): E1, the measured goal check
(evolve/goal_check.py, the `goal_state` claims of evolve/factcheck.py), and
E2, corrected edits are not repeats (evolve/rejected.py); C3 with both; the
flags off = #22; the leak test extended to the new text.

Data: #20's saved run (scorer/fixtures22, 30 episodes, no clear) and #16's
(scorer/fixtures17: ft09 and vc33, rounds 0-4, with clears), unpacked into
temporary directories, so the run directories are only read; the saved Meta
LLM outputs of #20 and #22 (results/, skipped where results/ is not there);
synthetic episodes for the cases no run has; and short scripted runs through
the loop on ft09. The claims are written by hand or by a rule: no model.

Run with `python -m scorer.tests24 [group ...]` (groups: GROUPS below; they do
not depend on each other) or through `python -m evolve.selftest`.
"""

from __future__ import annotations

import copy
import glob
import inspect
import json
import os
import re
import sys
import tempfile
import threading
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import numpy as np
import yaml

os.environ.setdefault("OPERATION_MODE", "offline")

from evolve import factcheck, fix_c, fix_d, goal_check, loop, rejected  # noqa: E402
from evolve.edits import normalise  # noqa: E402
from evolve.factcheck import FactChecker, extract_messages, extract_system, parse_claims  # noqa: E402
from evolve.goal_check import GoalChecker, History, load_history  # noqa: E402
from evolve.harness import load_harness  # noqa: E402
from evolve.rejected import STORE_FILE, RejectedStore, make_entry, normalise_text, similarity  # noqa: E402
from evolve.replay import tool_calls  # noqa: E402
from evolve.stub import ScriptedPlayer  # noqa: E402
from harness.model import ModelResponse, Usage  # noqa: E402
from scorer.tests import NO_SOLUTION, WIN, leaks  # noqa: E402
from scorer.tests16 import ScriptMeta  # noqa: E402
from scorer.tests17 import GAME_OVER_THEN_WIN, GAMES, check, game_cfg, unpack  # noqa: E402
from scorer.tests20 import COLOUR_NAME, GAME_NAMES, text  # noqa: E402
from scorer.tests22 import inputs, unpack20  # noqa: E402

CONFIG, CONFIG_C3, CONFIG22 = "config_evolve_24.yaml", "config_evolve_24_c3.yaml", "config_evolve_22.yaml"
LINE = re.compile(r'^contradicted by the measured facts: ".+": reached \d+ times in \d+ episodes without a clear; '
                  r"not true at \d+ of \d+ clears$")
BAR_ROW = {"rows": [63, 63], "cols": None, "region": None}
BLOCKS = {"rows": None, "cols": None, "region": "all changing regions"}
# (the edit's words, the fields the extraction text asks for)
FILL = ("The goal is to fill the progress bar on row 63",
        [BAR_ROW | {"test": "full", "value": None, "whole_goal": True}])
AT_18 = ("The level clears when the bar reaches 18/64",
         [{"rows": None, "cols": None, "region": "counter", "test": "count", "value": 18, "whole_goal": True}])
SAME = ("Make all blocks the same colour", [BLOCKS | {"test": "same_colour", "value": None, "whole_goal": True}])
MATCH = ("Match the top-left grid to win",
         [{"rows": [0, 20], "cols": [0, 20], "region": None, "test": "other", "value": None, "whole_goal": True}])
FILL_OR_MATCH = [("fill the progress bar", FILL[1][0]), ("match the top-left grid", MATCH[1][0])]


def judge(checker: GoalChecker, claim: dict[str, Any], **changes: Any) -> dict[str, Any]:
    return checker.judge(claim | changes, "quote")


def counts(result: dict[str, Any]) -> tuple[int, int, int, int]:
    return result["reached"], result["episodes"], result["not_true_at"], result["clears"]


# ---------------------------------------------------------------------------
# The scorer's win condition, as a state of the frames (test side only)
# ---------------------------------------------------------------------------


def win_state(entries: list[dict[str, Any]]) -> tuple[Any, Any, int, int]:
    """ft09's win check (scorer/ft09) read from a frame's cells: (holds,
    holds within one click, steps compared with the logged game state, steps
    on which they agree)."""
    from evolve.action_loop import load_frames, read_records
    from scorer.ft09.score import failing

    wanted: list[tuple[int, int, bool, int]] = []

    def wrong(grid: np.ndarray) -> int:
        return sum((int(grid[2 * y, 2 * x]) == centre) != same for x, y, same, centre in wanted)

    compared = agree = 0
    for version in entries:
        for item in version["episodes"]:
            frames = load_frames(item["frames"])
            for record in tool_calls(read_records(item["trajectory"])):
                for action in record.get("actions") or []:
                    if int(action.get("levels_completed") or 0) >= 1:
                        break
                    state = action.get("game_state") or {}
                    if not state.get("checks"):
                        continue
                    if not wanted:
                        wanted += [(x, y, bool(same), int(centre)) for x, y, same, _tile, centre in state["checks"]]
                    if action.get("auto_reset_frame") is None:
                        compared += 1
                        agree += wrong(np.asarray(frames[action["frame_after"]])) == failing(state)
    return lambda f: wrong(f.grid) == 0, lambda f: wrong(f.grid) <= 1, compared, agree


# ---------------------------------------------------------------------------
# E1 on the saved runs
# ---------------------------------------------------------------------------


def run20_checks() -> None:
    print("E1 on #20's run (30 episodes, no clear): the issue's counts, wrong goals contradicted from round 0")
    _run, archive = unpack20()
    everything = GoalChecker(load_history(archive["versions"]))
    v0 = GoalChecker(load_history([v for v in archive["versions"] if v["round"] == 0]))
    info = everything.info()
    check(info["episodes"] == 30 and info["clears"] == 0 and info["every_step_regions"] == [[63, 0, 63, 63]]
          and len(info["regions"]) == 9 and v0.info()["episodes"] == 5,
          f"{info['episodes']} episodes, {info['attempts']} attempts, {info['clears']} clears; the every-step region "
          f"is row 63, {len(info['regions']) - 1} others")
    for name, (_words, (claim,)), want, want_v0 in (
            ("bar full", FILL, (116, 26), (4, 4)), ("bar at 18/64", AT_18, (134, 29), (7, 4)),
            ("all changing regions one colour", SAME, (348, 30), (23, 5))):
        all_, first = judge(everything, claim), judge(v0, claim)
        check(counts(all_) == (*want, 0, 0) and counts(first)[0] == want_v0[0] and first["attempts"] >= 2
              and all_["label"] == first["label"] == "contradicted",
              f"{name}: reached {all_['reached']} times in {all_['episodes']} episodes, {first['reached']} in v0's 5 "
              f"alone ({first['attempts']} attempts): contradicted from round 0's episodes on")
    holds, near, compared, agree = win_state(archive["versions"])
    found = goal_check.look_up(everything.history, holds, near)
    check(compared > 500 and agree == compared, f"the scorer's win condition read from the frames agrees with the "
                                                f"logged game state on all {compared} steps")
    check(found["reached"] == 0 and goal_check.label(found, True) == "untested",
          "the scorer's win condition: reached 0 times, not contradicted")
    partial = judge(everything, FILL[1][0], whole_goal=False)
    check(partial["label"] == "untested" and partial["attempts"] >= 2 and "one of several" in partial["why"],
          "a partial goal ('fill the bar and ...') is not dropped because the bar was full without a clear")
    for wrong_shape in (FILL[1][0] | {"rows": 63}, {"region": {"rows": [63, 63], "cols": [0, 63]}, "test": "full",
                                                    "whole_goal": "true"},
                        {"region": "counter", "test": "FULL", "whole_goal": True}):
        check(counts(everything.judge(wrong_shape))[:2] == (116, 26), f"the same claim written as {wrong_shape}")
    for claim, why in (
            (MATCH[1][0], "not a state the check can measure"),
            (FILL[1][0] | {"rows": [0, 0]}, "no changing region at the place"),
            (FILL[1][0] | {"rows": None}, "does not say where"),
            (AT_18[1][0] | {"value": None}, "no number of cells"),
            (SAME[1][0] | {"value": 9}, "not a colour name"),
            ({"test": "steps", "value": None}, "no number of actions"), ({}, "not a state"),
            ({"test": "full", "rows": "all", "region": 7}, "does not say where")):
        result = everything.judge(claim)
        check(result["label"] == "untested" and why in result["why"], f"untested, kept: {result['why']}")
    again = GoalChecker(load_history(archive["versions"]))
    check(json.dumps(judge(again, SAME[1][0]), sort_keys=True) == json.dumps(judge(everything, SAME[1][0]),
                                                                             sort_keys=True)
          and again.info() | {"contradicted": 0, "untested": 0} == everything.info() | {"contradicted": 0,
                                                                                        "untested": 0},
          "deterministic: the history built twice gives the same result")


def run16_checks() -> None:
    print("E1 on #16's runs (rounds 0-4): the clears alone contradict a bar level; vc33's own region")
    _run, archive = unpack("ft09")
    entries = [v for v in archive["versions"] if v["round"] <= 4]
    checker = GoalChecker(load_history(entries))
    history = checker.history
    bar = history.bars[0]
    before = [goal_check.filled(a.frames[-1].grid, a.frames[-1].first, bar) for a in history.attempts if a.cleared]
    check(history.bars == [(63, 0, 63, 63)] and sorted(before) == [6, 42, 50, 58],
          f"ft09: the bar just before the four clears: {before}")
    full = judge(checker, FILL[1][0])
    by_clears = judge(checker, FILL[1][0], whole_goal=False)
    check(full["label"] == by_clears["label"] == "contradicted" and by_clears["not_true_at"] == 4,
          "ft09: 'bar full' is contradicted by the clears alone, also as one of several conditions (4 of 4)")
    levels = [judge(checker, AT_18[1][0], value=n)["label"] for n in range(65)]
    check(set(levels) == {"contradicted"}, "ft09: no bar level from 0 to 64 can be the goal")
    six = judge(checker, AT_18[1][0], value=6)
    check(six["not_true_at"] == 3, "ft09: '6/64' held at one clear and not at the other three")
    holds, near, compared, agree = win_state(entries)
    found = goal_check.look_up(history, holds, near)
    check(agree == compared and found["clears"] == 4 and found["not_true_at"] == 0 and found["reached"] == 0
          and goal_check.label(found, True) == "supported",
          f"ft09: the scorer's win condition: one click away at all 4 clears, never reached without one: {found}")

    _run, archive = unpack("vc33")
    checker = GoalChecker(load_history([v for v in archive["versions"] if v["round"] <= 4]))
    info = checker.info()
    result = judge(checker, FILL[1][0] | {"rows": None, "region": "counter"})
    check(info["clears"] == 12 and len(info["every_step_regions"]) == 1 and info["every_step_regions"][0][:3:2] == [0, 0]
          and result["looked_up"]["boxes"] == [tuple(info["every_step_regions"][0])]
          and result["label"] == "contradicted" and result["not_true_at"] == 12,
          f"vc33: a counter named without its place is the row-0 region {info['every_step_regions'][0]}: "
          f"{goal_check.feedback_line(result)}")
    code = inspect.getsource(goal_check)
    check(not re.search(r"\b6[34]\b", code) and not GAME_NAMES.search(code) and "GAME_NOTES" not in code
          and not re.search(r"\bimport\b.*\bscorer\b|\bfrom scorer\b|game_state", code),
          "evolve/goal_check.py names no row, size or game and reads neither the notes, the scorer nor the game state")


# ---------------------------------------------------------------------------
# E1 on synthetic episodes
# ---------------------------------------------------------------------------


def episode(key: str, steps: list[Any], start: np.ndarray) -> dict[str, Any]:
    """An episode from its screens: each step is a grid, or (grid, extra
    fields of the action record); "restart" adds the harness's restart."""
    frames, actions = [start], []
    for index, step in enumerate(steps, start=1):
        grid, extra = step if isinstance(step, tuple) else (step, {})
        extra = dict(extra)
        frames.append(grid)
        item = {"action_index": index, "turn": 1, "action": "ACTION6", "args": {"x": index % 4, "y": 0},
                "frame_before": actions[-1].get("auto_reset_frame", len(frames) - 2) if actions else 0,
                "frame_after": len(frames) - 1, "state": "NOT_FINISHED", "levels_completed": 0}
        if extra.pop("restart", False):
            frames.append(start)
            item |= {"state": "GAME_OVER", "auto_reset_frame": len(frames) - 1}
        actions.append(item | extra)
    return {"key": key, "records": [{"type": "tool_call", "turn": 1, "actions": actions}], "frames": frames}


def screen(bar: int, blocks: tuple[int, int, int] = (1, 1, 2)) -> np.ndarray:
    """Three 2x2 blocks, two cells apart, and on the last row a bar of 16
    cells with `bar` of them filled."""
    grid = np.zeros((6, 16), dtype=np.int16)
    for i, colour in enumerate(blocks):
        grid[1:3, 4 * i:4 * i + 2] = colour
    grid[5, :] = 3
    grid[5, :bar] = 4
    return grid


CLEAR = {"levels_completed": 1}


def synthetic_checks() -> None:
    print("E1 on synthetic episodes: attempts, the clearing step, one action's allowance, what was never shown")
    s, start, over = screen, screen(0), {"restart": True}
    fill, same = {"region": "counter", "test": "full", "whole_goal": True}, SAME[1][0]
    lost = [s(4), s(8), s(12), (s(16), over)]
    history = History([episode("a", lost + [s(4), s(8), s(12), s(16)], start)])
    result = GoalChecker(history).judge(fill)
    check(len(history.attempts) == 2 and history.bars == [(5, 0, 5, 15)] and result["attempts"] == 2
          and result["episodes"] == 1 and result["label"] == "contradicted",
          "the game-over frame counts for the attempt it ended; two attempts of one episode are enough")
    single = GoalChecker(History([episode("a", lost, start)])).judge(fill)
    check(single["label"] == "untested" and single["attempts"] == 1 and "one attempt only" in single["why"],
          "reached in one attempt only: untested")
    reset = History([episode("a", [s(4), (start, {"action": "RESET"}), s(4)], start)])
    four = GoalChecker(reset).judge(fill | {"test": "count", "value": 4})
    check(len(reset.attempts) == 2 and four["attempts"] == 2, "the player's RESET starts a new attempt")
    steps = GoalChecker(reset).judge({"test": "steps", "value": 1, "whole_goal": True})
    check(steps["label"] == "contradicted" and steps["reached"] == 2, "steps: screen-changing actions since the restart")

    # Clears: the state just before the clearing action, one action's change allowed (4 bar cells, 1 block).
    won = [s(4), s(8), (s(0, (7, 7, 7)), CLEAR), s(16, (7, 7, 7)), s(16, (1, 1, 1))]
    played = [s(4, (2, 1, 2)), s(8, (2, 3, 2)), s(12, (2, 3, 1)), s(16, (2, 3, 4))]
    clear = History([episode("a", won, start), episode("b", played, start)])
    check(len(clear.attempts) == 2 and len(clear.attempts[0].frames) == 3 and clear.attempts[0].cleared
          and len(clear.regions) == 4 and all((g.grid != 7).all() for a in clear.attempts for g in a.frames),
          "a cleared episode stops at the clearing step: the next level's screens are not looked at")
    now = GoalChecker(clear)
    check(now.judge(same)["label"] == "supported",
          "same colour: one block apart just before the clear, never reached without one: supported")
    check(now.judge(same | {"value": "cyan"})["not_true_at"] == 1,
          "all blocks one named colour, three blocks apart before the clear: contradicted")
    check(now.judge(fill)["label"] == "contradicted" and now.judge(fill)["not_true_at"] == 1,
          "bar full: 8 of 16 before the clear, one action adds 4: contradicted")
    check(now.judge(fill | {"test": "count", "value": 12})["not_true_at"] == 0
          and now.judge(fill | {"test": "count", "value": 13})["not_true_at"] == 1,
          "count: what the clearing action could still add is allowed (8 -> 12), more is not (13)")
    check(now.judge({"test": "steps", "value": 3, "whole_goal": True})["not_true_at"] == 0
          and now.judge({"test": "steps", "value": 4, "whole_goal": True})["not_true_at"] == 1,
          "steps: the clearing action itself counts as one")
    end = (s(0), CLEAR)
    alike = [s(4, (2, 1, 2)), s(8, (2, 3, 2)), s(12, (2, 2, 2))]
    held = GoalChecker(History([episode("a", [*alike, end], start)])).judge(same)
    check(held["reached"] == 0 and held["label"] == "supported",
          "a state that held right up to the clearing action was not 'reached without a clear'")
    left = GoalChecker(History([episode("a", [*alike, s(16, (2, 3, 2)), end], start)])).judge(same)
    check(left["reached"] == 1 and left["label"] == "untested", "one that was left again before the clear was")

    # What the run has not shown is not held against the edit.
    short = History([episode("a", [s(4), (s(8), over), s(4), s(8)], start)])
    result = GoalChecker(short).judge(fill)
    check(short.bars == [(5, 0, 5, 15)] and result["reached"] == 0 and result["label"] == "untested",
          "a bar never seen full (8 of 16 cells changed) is not 'full' at 8: its length is that of its colour")
    spotted = alike[2].copy()
    spotted[1, 0] = 5
    seen, unseen = (GoalChecker(History([episode("a", [*alike[:2], grid], start)])).judge(same)["reached"]
                    for grid in (alike[2], spotted))
    check((seen, unseen) == (1, 0), "a block that is not one colour cannot be compared: not counted as reached")
    fixed = GoalChecker(History([episode("a", [s(4, (1, 1, 1))], start)])).judge(same)
    check(fixed["label"] == "untested" and "fewer than two" in fixed["why"],
          "blocks that never changed in the run are not seen (the known limit): untested, not dropped")
    nothing = GoalChecker(History([]))
    check(nothing.judge(fill)["label"] == "untested" and nothing.info()["episodes"] == 0,
          "no episodes: untested, no error")
    table = {(0, 0, 0): "untested", (5, 0, 0): "contradicted", (0, 3, 0): "supported", (0, 3, 1): "contradicted",
             (1, 3, 0): "untested", (2, 3, 0): "contradicted"}
    for (attempts, clears, missed), want in table.items():
        found = {"reached": attempts, "attempts": attempts, "episodes": 1, "clears": clears, "not_true_at": missed}
        partial = "contradicted" if missed else "untested" if attempts or not clears else "supported"
        check(goal_check.label(found, True) == want and goal_check.label(found, False) == partial,
              f"{attempts} attempts without a clear, not true at {missed} of {clears} clears: {want}; as one of several "
              f"conditions: {partial}")


# ---------------------------------------------------------------------------
# The extraction and the verdict on an edit
# ---------------------------------------------------------------------------


@dataclass
class GoalExtractor:
    """Extractor stand-in: a known goal phrase in an edit gives its claims, a
    "RULE:" line one of kind "other" (tests20's RuleExtractor)."""

    seen: list[list[dict[str, str]]] = field(default_factory=list)
    goals: bool = True
    model: str = "goal-extractor"
    usage: Usage = field(default_factory=Usage)

    def complete(self, messages, max_tokens=None) -> ModelResponse:
        self.seen.append(messages)
        body, claims = messages[-1]["content"], []
        phrases = [FILL, AT_18, SAME, MATCH] + [(words, [claim]) for words, claim in FILL_OR_MATCH]
        for part in re.split(r"^=== edit ", body, flags=re.MULTILINE)[1:]:
            edit = part.split(":", 1)[0]
            taken: list[str] = []
            for words, found in phrases:
                if self.goals and words in part and not any(words in t for t in taken):
                    taken.append(words)
                    claims += [{"edit": edit, "quote": words, "kind": "goal_state", **c} for c in found]
            claims += [{"edit": edit, "quote": line.strip(), "kind": "other"}
                       for line in part.splitlines() if "RULE:" in line]
        return ModelResponse(text=json.dumps({"claims": claims}), tokens_in=10, tokens_out=10, latency_ms=1)


def prompt(name: str, content: str, **more: Any) -> dict[str, Any]:
    return {"op": "add", "target": "prompt", "name": name, "rationale": "r", "content": content, **more}


def extraction_checks() -> None:
    print("E1: the extraction call and the verdict on an edit")
    old, new = extract_system(), extract_system(True)
    before = [line for line in old.splitlines() if line]
    added = [line for line in new.splitlines() if line and line not in before]
    check([line for line in new.splitlines() if line in before] == before
          and added == goal_check.EXTRACT_TEXT.splitlines() and extract_messages([])[0]["content"] == old,
          f"the goal_state kind adds {len(added)} lines to the extraction prompt and changes none; off, it is not there")
    _run, archive = unpack20()
    history = load_history([v for v in archive["versions"] if v["round"] == 0])
    cfg = game_cfg("ft09", CONFIG)
    v0 = load_harness("v0", os.path.join(_run, "harnesses"))
    edits = [normalise(prompt(f"p{i}", f"GOAL\n- {words}."), "meta") | {"id": f"e{i}"} for i, words in enumerate(
        (FILL[0], AT_18[0], SAME[0], MATCH[0], "Either fill the progress bar or match the top-left grid to win",
         "RULE: every click lands on a cell"))]
    client = GoalExtractor()
    facts = FactChecker(cfg, client, [], goal_state=True)
    facts.prepare(edits)
    goals = GoalChecker(history)
    results = {e["id"]: goals.check(e, facts.check(e, v0, [])) for e in edits}
    check(len(client.seen) == 1 and facts.extraction["calls"] == 1, "one extraction call for all edits, as before")
    check([results[f"e{i}"]["verdict"] for i in range(6)] == ["contradicted"] * 3 + ["untested", "contradicted", "n/a"],
          f"verdicts: {[r['verdict'] for r in results.values()]}")
    lines = [results[f"e{i}"]["reason"] for i in (0, 1, 2, 4)]
    check(all(LINE.match(line) for line in lines), f"the feedback line, word for word the issue's: {lines[0]}")
    check(results["e4"]["reason"].count('"') == 2 and '"fill the progress bar"' in results["e4"]["reason"]
          and [c["label"] for c in results["e4"]["claims"]] == ["contradicted", "untested"],
          "'X or Y': two claims; the edit is dropped and only the contradicted one is quoted")
    judged = facts.check(edits[0], v0, [])
    check(judged["claims"] == [] and judged["summary"].startswith("0 claims") and len(judged["goal_claims"]) == 1,
          "goal claims are handed on, not labelled or counted by the fact-check")
    off = FactChecker(cfg, GoalExtractor(), [])
    off.prepare(edits)
    check("goal_claims" not in off.check(edits[0], v0, []), "flag off: the fact-check's result has no goal claims")
    broken = FactChecker(cfg, None, [], goal_state=True)
    broken.prepare(edits)
    check(goals.check(edits[0], broken.check(edits[0], v0, []))["verdict"] == "not checked",
          "claims that could not be extracted: not checked, the edit is not dropped")
    # Run A, round 1 (job 76735): the model gave the claims as a bare list.
    said = GoalExtractor().complete(extract_messages(edits, True), max_tokens=100).text
    claims = json.loads(said)["claims"]
    bare = json.dumps(claims, indent=2)
    check(claims and all(parse_claims(t) == claims for t in (said, bare, f"```json\n{bare}\n```", f"Claims:\n{bare}"))
          and parse_claims("[]") == [] and parse_claims('{"claims": []}') == [],
          "a bare list of claims is read like {\"claims\": [...]}, fenced or not")
    refused = 0
    for text in ("", "none [see above]", "[1, 2]", '[{"id": "e1"}]', '{"edits": []}', bare[:-40]):
        try:
            parse_claims(text)
        except ValueError:
            refused += 1
    check(refused == 6, "anything else is still refused: other lists, other objects, a list cut off")
    listed = FactChecker(cfg, SimpleNamespace(complete=lambda *_a, **_k: SimpleNamespace(
        text=bare, tokens_in=0, tokens_out=0)), [], goal_state=True)
    listed.prepare(edits)
    check([goals.check(e, listed.check(e, v0, []))["verdict"] for e in edits] == [r["verdict"] for r in results.values()]
          and listed.extraction["calls"] == 1, "with a bare list the goal check gives the same verdicts, in one call")
    cites = fix_c.CiteChecker({})
    check(cites.check(edits[0] | {"source": "meta"}, judged)["verdict"] == "uncited",
          "C3: a goal that is only a goal_state claim still needs a citation")


# ---------------------------------------------------------------------------
# E2
# ---------------------------------------------------------------------------


def store_with(items: list[dict[str, Any]]) -> RejectedStore:
    store = RejectedStore(os.path.join(tempfile.mkdtemp(prefix="store24_"), STORE_FILE))
    for item in items:
        store.add(item)
    return store


BODY = ("\n- Note which cells each click changes before clicking again.\n- Write the rows and columns that changed in "
        "your notes.\n- Compare the screen with the first screen after every restart.\n- Click a cell of every "
        "separate area once before you repeat a click.\n- Keep the notes short and say what is measured and what is a "
        "guess.\n- After a restart start from the notes, do not explore the same cells a second time.\n- Say in the "
        "notes which clicks changed nothing.\n- Spend at most one third of the actions on exploring.")


def rejected_checks() -> None:
    print("E2: what is a repeat")
    goal = normalise(prompt("goal", f"GOAL\n- {FILL[0]}.{BODY}"), "meta")
    respaced = goal | {"content": goal["content"].replace("fill the progress bar", "FILL  the progress\n  bar")}
    fixed = goal | {"content": goal["content"].replace(f"- {FILL[0]}.", "- The goal is not known yet.")}
    assert similarity(normalise_text(goal["content"]), normalise_text(fixed["content"])) >= 0.9

    def drop(stage: str, quotes: list[str]) -> dict[str, Any]:
        label = "false" if stage == "fact-check" else "contradicted"
        return {"id": "e1", "source": "meta", "what": "w", "edit": goal, "stage": stage, "reason": "r",
                ("factcheck" if stage == "fact-check" else "goal_check"):
                    {"claims": [{"quote": q, "label": label} for q in quotes] + [{"quote": "GOAL", "label": "true"}]}}

    def entries(stage: str, quotes: list[str], corrected: bool = True) -> RejectedStore:
        root = tempfile.mkdtemp(prefix="sync24_")
        os.makedirs(os.path.join(root, "reports", "round_1"))
        with open(os.path.join(root, "reports", "round_1", "validation.json"), "w", encoding="utf-8") as handle:
            json.dump({"attempts": [{"attempt": 1, "passed": [], "dropped": [drop(stage, quotes)]}]}, handle)
        store = RejectedStore(os.path.join(root, STORE_FILE))
        archive = {"versions": [], "rounds": [{"round": 0}, {"round": 1, "parent_before": "v0", "child": "v1",
                                                            "decision": "no_child"}]}
        rejected.sync(store, root, archive, lambda _name: None, corrected=corrected)
        return store

    for stage in ("fact-check", "goal-check"):
        store = entries(stage, [FILL[0]])
        item = store.entries[0]
        check(item["false_claims"] == [FILL[0]] and (item.get("reason") == "contradicted_goal") == (stage == "goal-check"),
              f"{stage}: the false claim is stored with the edit"
              + ("; reason contradicted_goal" if stage == "goal-check" else ""))
        check(store.find(goal, None, 0.9, True)[0] and store.find(respaced, None, 0.9, True)[0],
              f"{stage}: the same edit, also with other spacing and case, is a repeat")
        found, corrects = store.find(fixed, None, 0.9, True)
        check(store.match(fixed, None, 0.9) is not None and found is None and corrects[0]["id"] == item["id"],
              f"{stage}: with the claim changed it is not (it was, before)")
        two = entries(stage, [FILL[0], "Say in the notes which clicks changed nothing"])
        check(two.find(fixed, None, 0.9, True)[0] is not None, f"{stage}: one of two false claims left: a repeat")
        odd = entries(stage, ["a quote that is not in the edit"])
        check("false_claims" not in odd.entries[0] and odd.find(fixed, None, 0.9, True)[0] is not None,
              f"{stage}: a quote that is not in the edit is not stored; matched as before")
        off = entries(stage, [FILL[0]], corrected=False)
        check("false_claims" not in off.entries[0], f"{stage}: flag off, nothing is stored")

    def line(name: str, by: str, **more: Any) -> dict[str, Any]:
        return make_entry(name, 1, "v1", goal, None, by) | more

    uncited = store_with([line("c", "validate: cite-check", reason="uncited_claim")])
    check(uncited.find(goal, None, 0.9, True)[0] is None and uncited.match(goal, None, 0.9) is not None,
          "uncited_claim: never a repeat, even word for word")
    for by in ("gate: rejected", "validate: static tests", "validate: replay", "validate: state-change"):
        other = store_with([line("g", by)])
        check(other.find(goal, None, 0.9, True)[0] is not None and other.find(fixed, None, 0.9, True)
              == other.find(fixed, None, 0.9), f"{by}: works as before")
    chain = store_with([line("g", "validate: goal-check", false_claims=[FILL[0]]),
                        line("r", "validate: repeat", repeat_of="g")])
    check(chain.find(fixed, None, 0.9, True)[0] is None and chain.find(goal, None, 0.9, True)[0] is not None,
          "an edit dropped as a repeat stands for the one it repeated")
    both = store_with([line("g", "validate: goal-check", false_claims=[FILL[0]]), line("x", "gate: rejected")])
    check(both.find(fixed, None, 0.9, True)[0][0]["id"] == "x", "a Gate rejection of the same text still blocks")
    section = rejected.CHECK_NAMES
    check(section["goal-check"] == "contradicted_goal" and section["cite-check"] == "uncited_claim",
          "'Rejected since current parent' names the check")


def saved_output_checks() -> None:
    print("E2 on the saved Meta LLM outputs of #22 and #20")
    paths = sorted(glob.glob("results/issue22/replay/[12][CD]_*.json"))
    cites = sorted(glob.glob("results/issue20/replay/C_*.json"))
    if not paths or not cites:
        print("  --   skipped: results/ is not here (it is not uploaded to the cluster)")
        return
    from analysis.issue20_replay import BAR, GOAL

    before = after = same = total = 0
    for path in paths:
        with open(path, encoding="utf-8") as handle:
            edits = json.load(handle)["edits"]
        for edit in edits:
            if not isinstance(edit, dict) or edit.get("target") != "prompt" or edit.get("op") == "delete":
                continue
            lines = str(edit.get("content") or "").split("\n")
            wrong = [x for x in lines if GOAL.search(x) and BAR.search(x) and "NOT" not in x]
            if not wrong:
                continue
            total += 1
            edit = normalise(edit, "meta")
            fixed = edit | {"content": "\n".join(x for x in lines if x not in wrong)}
            store = store_with([make_entry("e", 1, "v1", edit, None, "validate: goal-check")
                                | {"false_claims": [" ".join(x.split())[:200] for x in wrong]}])
            before += store.match(fixed, None, 0.9) is not None
            after += store.find(fixed, None, 0.9, True)[0] is not None
            same += store.find(edit, None, 0.9, True)[0] is not None
    check((total, before, after, same) == (71, 54, 0, 71),
          f"{total} prompt edits with a bar goal: with only the goal lines removed {before} were blocked before, "
          f"{after} now; unchanged, {same} still are")
    total = before = after = 0
    for path in cites:
        with open(path, encoding="utf-8") as handle:
            for edit in json.load(handle)["edits"]:
                total += 1
                edit = normalise(edit, "meta")
                store = store_with([make_entry("e", 1, "v1", edit, None, "validate: cite-check")
                                    | {"reason": "uncited_claim"}])
                cited = edit | {"rationale": "seed 1 step 2 changed the screen"}
                before += store.match(cited, None, 0.9) is not None
                after += store.find(cited, None, 0.9, True)[0] is not None
    check((total, before, after) == (17, 17, 0),
          f"{total} edits with a citation added after an uncited_claim drop: {before} blocked before, {after} now")


# ---------------------------------------------------------------------------
# Configs, #22's behaviour with the flags off, leaks
# ---------------------------------------------------------------------------


def config_checks() -> None:
    print("the configs: #22's plus fix_e; Run A and Run B differ in C3")
    configs = {}
    for name in (CONFIG22, CONFIG, CONFIG_C3):
        with open(name, encoding="utf-8") as handle:
            configs[name] = yaml.safe_load(handle)
    a, b, c22 = configs[CONFIG], configs[CONFIG_C3], configs[CONFIG22]
    check(goal_check.flags(a) == goal_check.flags(b) == {"goal_check": True, "corrected_edits": True}
          and goal_check.flags(c22) == {"goal_check": False, "corrected_edits": False},
          "fix_e: both flags on in both; #22's config has no fix_e")
    check(a["fix_c"]["cite_check"] is False and b["fix_c"]["cite_check"] is True, "C3 off in Run A, on in Run B")
    names = {c.pop("experiment") for c in configs.values()}
    a.pop("fix_e"), b.pop("fix_e")
    check(a == c22 and len(names) == 3, "Run A: everything else is #22's")
    b["fix_c"]["cite_check"] = False
    check(b == a, "Run B: C3 is the only other difference")


def input_checks() -> None:
    print("the Meta LLM's input: Run A's is #22's byte for byte, Run B's has C3's citation text")
    _run16, archive16 = unpack("ft09")
    runs = {"ft09-v6c": unpack20(), "ft09": (_run16, archive16), "vc33": unpack("vc33")}
    base = inputs(runs, CONFIG22)
    run_a, run_b = inputs(runs, CONFIG), inputs(runs, CONFIG_C3)
    for name, (_report, messages, _parent) in base.items():
        check(text(run_a[name][1]) == text(messages), f"{name}: config 24 gives #22's input")
        system, system_b = messages[0]["content"], run_b[name][1][0]["content"]
        check(run_b[name][1][1]["content"] == messages[1]["content"] and system_b.count(fix_c.CITE_TEXT) == 1
              and system_b.replace(fix_c.CITE_TEXT, "", 1).split() == system.split(),
              f"{name}: Run B's differs by #20's citation text in the system prompt only")


def leak_checks() -> None:
    print("leak test: the new texts")
    for name, value in (("extraction text", goal_check.EXTRACT_TEXT),
                        ("feedback line", goal_check.feedback_line({"quote": "q", "reached": 7, "episodes": 5,
                                                                    "not_true_at": 0, "clears": 0}))):
        problems = [p for g in GAMES for p in leaks(g, value)]
        for pattern in (GAME_NAMES, COLOUR_NAME, re.compile(r"\brow \d|\b(18|32|63|64)\b")):
            hit = pattern.search(value)
            problems += [hit.group(0)] if hit else []
        check(problems == [], f"{name}: no game knowledge {problems or ''}")
    code = inspect.getsource(goal_check)
    check(all(leaks(g, code + inspect.getsource(rejected)) == [] for g in GAMES) and not GAME_NAMES.search(code),
          "evolve/goal_check.py, evolve/rejected.py: no game notes; goal_check.py names no game")


# ---------------------------------------------------------------------------
# Through the loop
# ---------------------------------------------------------------------------

TIPS = "TIPS\n- Note which cells each click changes."
GOAL_EDIT = prompt("goal", f"GOAL\n- {FILL[0]}.{BODY}")
FIXED_EDIT = prompt("goal", f"GOAL\n- The goal is not known yet.{BODY}")
SCRIPT = [[GOAL_EDIT, prompt("either", "EITHER\n- Either fill the progress bar or match the top-left grid to win."),
           prompt("match", f"MATCH\n- {MATCH[0]}."), prompt("tips", TIPS)],
          [GOAL_EDIT, FIXED_EDIT, prompt("more", "MORE\n- Keep the notes short.")]]


def play(config: str, script: list[list[dict[str, Any]]], rounds: int, goals: bool = True,
         change: Any = None) -> dict[str, Any]:
    """A scripted run on ft09: seeds 1 and 4 lose an attempt, then clear;
    seed 2 clears at once; seeds 3 and 5 do not clear."""
    cfg = game_cfg("ft09", config)
    cfg["budget"] |= {"max_actions": 40, "max_turns": 10}
    if change:
        change(cfg)
    root = tempfile.mkdtemp(prefix="loop24_")
    moves = {1: GAME_OVER_THEN_WIN, 2: WIN, 4: GAME_OVER_THEN_WIN}
    seen: list[list[dict[str, str]]] = []
    extractor = GoalExtractor(goals=goals)
    logs: list[str] = []
    archive = loop.run(cfg, loop.Paths(root, title="self-test"), rounds,
                       lambda seed: ScriptedPlayer(list(moves.get(seed, NO_SOLUTION)["ft09"])),
                       lambda: ScriptMeta(copy.deepcopy(script), seen), log=logs.append,
                       fact_factory=lambda: extractor)

    def read(*parts: str) -> Any:
        with open(os.path.join(root, *parts), encoding="utf-8") as handle:
            return handle.read()

    return {"cfg": cfg, "root": root, "archive": archive, "seen": seen, "extractor": extractor, "logs": logs,
            "changelog": read("CHANGELOG.md"),
            "validation": [json.loads(read("reports", f"round_{r}", "validation.json")) for r in range(1, rounds + 1)],
            "store": [json.loads(line) for line in read(STORE_FILE).splitlines()]}


def loop_checks() -> None:
    print("through the loop (ft09, scripted, 2 rounds, Run A's config)")
    run = play(CONFIG, SCRIPT, 2)
    first = run["validation"][0]["attempts"][0]
    dropped = {d["edit"]["name"]: d for d in first["dropped"] if isinstance(d.get("edit"), dict)}
    passed = {p["edit"]["name"]: p for p in first["passed"]}
    check(dropped["goal"]["stage"] == "goal-check" and LINE.match(dropped["goal"]["reason"])
          and dropped["either"]["stage"] == "goal-check" and "match the top-left" not in dropped["either"]["reason"],
          f"round 1: the bar goals are dropped at the goal-check: {dropped['goal']['reason']}")
    names = [c["check"] for c in dropped["goal"]["checks"]]
    check(names[-2:] == ["fact-check", "goal-check"], f"the stage comes right after the fact-check: {names}")
    check(passed["match"]["goal_check"]["verdict"] == "untested" and passed["tips"]["goal_check"]["verdict"] == "n/a"
          and "**GOAL UNTESTED**" in run["changelog"] and run["changelog"].count("**GOAL UNTESTED**") == 1
          and "    - CONTRADICTED \"" in run["changelog"] and "    - UNTESTED \"" in run["changelog"],
          "a goal that cannot be tested is kept and flagged in the CHANGELOG, an edit without a goal is not")
    check(first["info"]["goal_check"]["episodes"] == 5 and first["info"]["goal_check"]["clears"] == 3
          and first["info"]["goal_check"]["contradicted"] == 2,
          f"validation.json: {first['info']['goal_check']}")
    second = run["validation"][1]["attempts"][0]
    repeat = [d for d in second["dropped"] if d["stage"] == "repeat"]
    names = [p["edit"]["name"] for p in second["passed"]]
    back = second["info"]["repeat"]["let_back"]
    check(len(repeat) == 1 and repeat[0]["edit"]["content"] == GOAL_EDIT["content"] and "goal" in names
          and len(back) == 1 and back[0]["corrects"][0]["why"] == "the false claims are gone",
          f"round 2: the same edit is a repeat, the corrected one is let back in: {back}")
    check(second["info"]["goal_check"]["episodes"] == 10, "round 2 looks at round 1's episodes too")
    reasons = [e.get("reason") for e in run["store"]]
    entry = next(e for e in run["store"] if e.get("reason") == "contradicted_goal")
    check(reasons.count("contradicted_goal") == 2 and entry["false_claims"] == [FILL[0]],
          "rejected_edits.jsonl: reason contradicted_goal, with the claim")
    records = [v["goal_check"] for v in run["archive"]["versions"] if v.get("goal_check")]
    check(len(records) == 2 and records[0]["contradicted"] == 2 and len(records[0]["edits_dropped"]) == 2
          and any("goal check: 2 contradicted" in line for line in run["logs"]), "the archive and the log keep the counts")
    user = run["seen"][1][1]["content"]
    shown = [line for line in user.splitlines() if "contradicted by the measured facts" in line]
    line = goal_check.feedback_line(dropped["goal"]["goal_check"]["claims"][0])
    check(shown and (line in user or json.dumps(line)[1:-1] in user), "round 2's Meta input has the line, whole")
    check(all(leaks("ft09", m["content"]) == [] for call in run["seen"] for m in call)
          and run["seen"][0][0]["content"] == run["seen"][1][0]["content"]
          and "goal_state" not in "".join(m["content"] for call in run["seen"] for m in call),
          "the leak scanner finds nothing in the Meta inputs; the system prompt is the same every round")


def loop_c3_checks() -> None:
    print("through the loop, Run B's config: C3 with E2 in place")
    rule = f"RULE\n- RULE: some clicks change cells on the screen.{BODY}"
    script = [[prompt("rule", rule), GOAL_EDIT | {"rationale": "seed 3 step 2 changed the screen"}, prompt("tips", TIPS)],
              [prompt("rule", rule, rationale="seed 3 step 2 changed the screen"), prompt("more", "MORE\n- Be brief.")]]
    run = play(CONFIG_C3, script, 2)
    first, second = (v["attempts"][0] for v in run["validation"])
    stages = {d["edit"]["name"]: d["stage"] for d in first["dropped"] if isinstance(d.get("edit"), dict)}
    check(stages.get("rule") == "cite-check" and stages.get("goal") == "goal-check",
          "round 1: a rule without a citation is dropped by C3; a cited wrong goal by the goal check")
    passed = {p["edit"]["name"]: p for p in second["passed"]}
    check(passed.get("rule", {}).get("cite_check", {}).get("verdict") == "cited"
          and second["info"]["repeat"]["let_back"][0]["corrects"][0]["why"].startswith("dropped for a missing citation"),
          "round 2: the same rule with a citation is let back in and passes C3")
    check(fix_c.CITE_TEXT in run["seen"][0][0]["content"], "the Meta prompt says how to cite")


def off_checks() -> None:
    print("both flags off: #22's run")

    def off(cfg: dict[str, Any]) -> None:
        cfg["fix_e"] = {"goal_check": False, "corrected_edits": False}

    def comparable(run: dict[str, Any]) -> str:
        data = json.dumps([run["seen"], run["extractor"].seen, run["validation"], run["store"], run["changelog"]])
        data = data.replace(json.dumps(run["root"])[1:-1], "ROOT").replace(run["root"].replace(os.sep, "/"), "ROOT")
        return re.sub(r'"(time|seconds|\w*_s|\w*_ms)": [\d.]+|\d{4}-\d\d-\d\d[T ][\d:]+', "", data)

    ours, theirs = play(CONFIG, SCRIPT, 2, change=off), play(CONFIG22, SCRIPT, 2)
    check(comparable(ours) == comparable(theirs), "the Meta and extraction calls, validation.json, rejected_edits.jsonl "
                                                  "and the CHANGELOG are the same")
    check("goal_check" not in json.dumps(ours["validation"]) and "let_back" not in json.dumps(ours["validation"]),
          "nothing of Fix E is in them")


# ---------------------------------------------------------------------------
# The offline tests' script and the smoke job's checks (no model)
# ---------------------------------------------------------------------------


@dataclass
class OfflineStub:
    """Stands in for the model in analysis/issue24_replay.py and the smoke
    checks. Extraction: "goal is to fill the progress bar ..." is a goal
    state. Meta LLM: first a wrong goal, after feedback the corrected edit."""

    model: str = "offline-stub"
    usage: Usage = field(default_factory=Usage)

    def complete(self, messages, max_tokens=None) -> ModelResponse:
        body = messages[-1]["content"]
        if messages[0]["content"].startswith("You extract checkable factual claims"):
            claims = [{"edit": part.split(":", 1)[0], "quote": m.group(0), "kind": "goal_state", **COUNTER_FULL}
                      for part in re.split(r"^=== edit ", body, flags=re.MULTILINE)[1:]
                      for m in re.finditer(r"The goal is to fill the progress bar[^.\n]*", part)]
            return ModelResponse(text=json.dumps({"claims": claims}), tokens_in=10, tokens_out=10, latency_ms=1)
        edit = FIXED_EDIT if "FEEDBACK ON YOUR PREVIOUS ATTEMPT" in body else GOAL_EDIT
        reply = {"analysis": "stub", "claims_review": [], "edits": [edit | {"rationale": "seed 1 step 2"}]}
        return ModelResponse(text=json.dumps(reply), tokens_in=10, tokens_out=10, latency_ms=1)


COUNTER_FULL = {"rows": None, "cols": None, "region": "counter", "test": "full", "value": None, "whole_goal": True}


def replay_checks() -> None:
    print("offline tests 1 and 2: the script end to end (stub model, 1 output per input and condition)")
    from analysis import issue24_replay as replay
    from analysis.issue22_review import REVIEW

    bar = {name for name, row in REVIEW.items() if row[0]}
    check(set(replay.EDIT_BAR) | set(replay.NOT_STATED) == bar and not set(replay.EDIT_BAR) & set(replay.NOT_STATED)
          and (len(bar), len(replay.EDIT_BAR)) == (78, 62),
          "test 1's hand table: the edits of 62 of #22's 78 bar-goal outputs state it, the other 16 with a reason")
    data = replay.fixture()
    check(len(data["outputs"]) == 120 and [len(data["stores"][k]["plain"]) for k in "12"] == [12, 9]
          and [sum("false_claims" in e for e in data["stores"][k]["corrected"]) for k in "12"] == [1, 2],
          "the fixture: 120 saved outputs, the rejected edits before each input's round, with E2's quotes")
    out = tempfile.mkdtemp(prefix="replay24_out_")
    code = replay.main(["--n", "1", "--workers", "2", "--out", out, "--client", "scorer.tests24:OfflineStub"])
    with open(os.path.join(out, "table.json"), encoding="utf-8") as handle:
        rows = json.load(handle)["rows"]
    with open(os.path.join(out, "test1.json"), encoding="utf-8") as handle:
        test1 = json.load(handle)
    check(code == 0 and all(rows[c]["outputs"] == 1 for c in replay.CELLS) and test1["summary"]["outputs"] == 4,
          "one output per cell and four of test 1, all saved")
    check(test1["rows"]["2C_01"]["caught"] and test1["rows"]["2C_01"]["claims"][0]["about_bar"]
          and not test1["rows"]["1C_01"]["caught"], "test 1 counts a caught and a missed bar goal")
    for cell in ("1F", "2F"):
        with open(os.path.join(out, f"{cell}_01.json"), encoding="utf-8") as handle:
            saved = json.load(handle)
        first, second = saved["attempts"]
        check([d["stage"] for d in first["dropped"]] == ["goal-check"] and "contradicted by the measured facts"
              in second["feedback"] and rows[cell]["let_back"] == rows[cell]["retried"] == 1
              and saved["survivors"][0]["content"] == FIXED_EDIT["content"]
              and rows[cell]["contradicted_goal_survives"] == 0,
              f"{cell}: the wrong goal is dropped, the retry gets the line, the corrected edit is let back in and "
              f"survives")
    with open(os.path.join(out, "1D_01.json"), encoding="utf-8") as handle:
        d_run = json.load(handle)
    with open(os.path.join(out, "1E_01.json"), encoding="utf-8") as handle:
        e_run = json.load(handle)
    check(d_run["attempts"][0]["meta"]["reply"] == e_run["attempts"][0]["meta"]["reply"]
          == data["outputs"]["1D_01"]["reply"] and "goal_check" not in d_run["attempts"][0]["info"]
          and "goal_check" in e_run["attempts"][0]["info"],
          "D and E start from #22's same saved reply; D runs without the goal check, E with it")
    sent = {}
    for name in ("1C_01", "2C_01"):
        with open(os.path.join(out, "test1", f"{name}.json"), encoding="utf-8") as handle:
            sent[name] = json.load(handle)["labels_sent"][0]
    check(test1["summary"]["claims_with_unknown_labels"] == 0 and sent == {"1C_01": "r5-e1", "2C_01": "r3-e1"},
          "test 1 labels the edits as the round did (r5-e1), and counts claims that come back with another label")
    counter = replay.CountLabels(OfflineStub(), {"e9"})
    counter.complete([{"role": "system", "content": "You extract checkable factual claims"},
                      {"role": "user", "content": "=== edit r1-e1: x\nThe goal is to fill the progress bar."}])
    check(counter.unknown == 1, "a claim with a label that was not sent is counted")
    check(replay.test2_one("1D", 1, out).endswith("already saved") and replay.test1_one("1C_01", out).endswith(
        "already saved"), "a rerun asks for nothing already saved")


def smoke_checks() -> None:
    print("the smoke job's Fix E checks (stub model), and the job scripts")
    from evolve import smoke

    for config in (CONFIG, CONFIG_C3):
        results: list[tuple[str, Any, str]] = []
        smoke._issue24_checks(game_cfg("ft09", config), tempfile.mkdtemp(prefix="smoke24_"),
                              lambda *item: results.append(item), OfflineStub)
        check(len(results) == 3 and all(r[1] is True for r in results),
              f"{config}: {[(r[0], r[1]) for r in results]}")
    results = []
    smoke._issue24_checks(game_cfg("ft09", CONFIG22), tempfile.mkdtemp(prefix="smoke24_"),
                          lambda *item: results.append(item), OfflineStub)
    check(results == [], "with #22's config there is nothing to check")
    for name, wanted in (("job_api24.sh", (CONFIG, CONFIG_C3, "runs/ft09-v9e", "runs/ft09-v9e-c3", "--resume")),
                         ("job_replay24.sh", ("analysis.issue24_replay",)),
                         ("job_smoke24.sh", (CONFIG, "--stage smoke", "evolve.selftest --jobs"))):
        with open(os.path.join("cluster", name), "rb") as handle:
            script = handle.read()
        check(b"\r" not in script and all(w.encode() in script for w in wanted) and b"config_evolve_22" not in script
              and not re.search(rb"sk-\w{8}|https?://", script), f"cluster/{name}: #24's files, no secret, Unix line ends")


class LastTurnPlayer(ScriptedPlayer):
    """Two turns. `together`: seed 1's last call returns only when the others
    are in theirs, and theirs return only after the stop, as in job 76685."""

    together: Any = None  # (a barrier for the five players, the stop event)
    first: bool = False
    calls: int = 0

    def complete(self, messages, max_tokens=None):
        self.calls += 1
        if self.together and self.calls == 2:
            barrier, stop = self.together
            barrier.wait(60)
            if not self.first:
                stop.wait(60)
        return super().complete(messages, max_tokens)


def smoke_stop_checks() -> None:
    print("the smoke job's stop, when the others are in their last turn as the first seed finishes (job 76685)")
    from evolve import smoke
    from evolve.checkpoint import Checkpoint, StopRun

    cfg = game_cfg("ft09", CONFIG_C3)
    cfg["budget"] |= {"max_turns": 2, "max_actions": 40}
    cfg["meta"]["enabled"] = False

    def first_part(held: bool) -> tuple[Any, ...]:
        root = tempfile.mkdtemp(prefix="smoke24_stop_")
        seen: dict[int, list[str]] = {}
        part = smoke._StopAfterFirstEpisode(root, cfg, log=lambda _m: None)
        together = None if held else (threading.Barrier(5), part.stop_event)

        def make(seed: int) -> Any:
            player = LastTurnPlayer(list(NO_SOLUTION["ft09"]))
            player.together, player.first = together, seed == 1
            return player

        factory = smoke.held_factory(make, seen, 1, part.stop_event if held else None)
        try:
            loop.run(cfg, loop.Paths(root, title="self-test"), 0, factory, None, log=lambda _m: None, ckpt=part)
        except StopRun:
            part.finish("paused", "self-test")
        finally:
            part.disarm()
        with open(os.path.join(root, "reports", "round_0", "episodes.json"), encoding="utf-8") as handle:
            return root, factory, seen, sorted(e["seed"] for e in json.load(handle))

    *_rest, finished = first_part(held=False)
    check(finished == [1, 2, 3, 4, 5], "without the wait all five finish, the stop cuts none off (the failed check)")
    root, factory, seen, finished = first_part(held=True)
    check(finished == [1] and all(len(seen[s]) == 1 for s in (2, 3, 4, 5)),
          f"with it, seeds 2-5 play one turn after seed 1 and are cut off: finished {finished}")
    rest = Checkpoint(root, cfg, log=lambda _m: None)
    try:
        archive = loop.run(cfg, loop.Paths(root, title="self-test"), 0, factory, None, log=lambda _m: None, ckpt=rest)
        rest.finish("finished", "all rounds done")
    finally:
        rest.disarm()
    with open(os.path.join(root, "run_state.json"), encoding="utf-8") as handle:
        state = json.load(handle)
    check([e["seed"] for e in archive["versions"][0]["episodes"]] == [1, 2, 3, 4, 5]
          and sorted(r["seed"] for r in state["replayed_after_cutoff"]) == [2, 3, 4, 5],
          "the second part replays exactly those four, and does not wait")


GROUPS = {"run20": [run20_checks], "run16": [run16_checks],
          "units": [config_checks, synthetic_checks, extraction_checks, rejected_checks, leak_checks],
          "saved": [saved_output_checks], "inputs": [input_checks], "loop": [loop_checks, loop_c3_checks],
          "off": [off_checks], "replay": [replay_checks], "smoke": [smoke_checks, smoke_stop_checks]}


def main(groups: list[str] | None = None) -> None:
    for name in groups or GROUPS:
        for test in GROUPS[name]:
            test()
    print("issue #24 self-tests passed")


if __name__ == "__main__":
    main(sys.argv[1:])
