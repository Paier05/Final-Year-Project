"""Fix E, E1 (issue #24): the measured goal check, a Validate stage.

#22 gave the Meta LLM the measured facts and the wrong goal still got into the
harness: nothing in Validate tested a goal against the frames. Here an edit's
goal is looked up in what the run has already recorded. A state that was on
screen again and again without completing the level is not the goal, and
neither is one that was not there when the level did clear.

1. **Extract**: the fact-check's one extraction call (evolve/factcheck.py)
   gets one more claim kind, `goal_state` (EXTRACT_TEXT below). The extractor
   fills in the fields and does not judge.
2. **Look up** (code, no model): the state is searched in the saved frames of
   every episode of the run so far (`History`), and the claim is labelled:

   - `contradicted`: reached in REACHED_ATTEMPTS or more separate attempts
     without the level clearing (only if the text gives the state as all that
     is needed), or not true at a clear. The edit is dropped, stage
     `goal-check`, logged with the reason `contradicted_goal`;
   - `supported`: true at every clear (at least one), never reached without one;
   - `untested`: anything else. The edit is kept and flagged in the CHANGELOG.

Definitions:

- An attempt runs from the episode's start, or a restart (the harness's after
  a game over, or the player's RESET), to the next restart. The game-over
  frame, before the restart, belongs to the attempt it ended.
- *Reached*: a frame an action led to on which the state holds, and did not on
  the frame before it. The state an attempt starts in is not counted.
- A cleared episode stops at the clearing step: that step's own frame is the
  next level's screen. If the state held on the frames right up to the
  clearing action, that stretch is not counted as reached without a clear.
- *At a clear*: the frame before the clearing action, allowing for that one
  action: the state counts as not true only if one action could not have made
  it true. One action changes at most as many cells of the region, and as many
  regions, as any single action of the run did (at least one region).
- *Full* and *empty* are Fix B's count: all, or none, of the region's cells
  differ from the episode's first frame. What the run has not shown is read in
  the edit's favour: "reached full" needs every cell of the region, a bar's
  length being that of its first-frame colour (it may never have been full);
  "not full at a clear" is measured against the most the region was ever
  filled (some of its cells may never change); and at a clear, full and empty
  both pass at either end, since a bar can also run down.
- Whatever cannot be measured (a region that is not there, regions that are
  not one colour each) counts neither as reached nor as not true: a doubt
  never drops an edit.

Regions are part B's regular and rare ones (evolve/frame_evidence.py), found
over the run's episodes; the every-step ones are Fix B's bars
(evolve/clear_block.py). Limit: a region that never changed in the run so far
is not seen.

The Meta LLM gets one line per contradicted claim: the quoted claim and
counts. No region, no colour, no board. Deterministic; nothing here reads the
game's state, its notes or the scorer.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from typing import Any, Callable, Iterable

import numpy as np

from evolve import clear_block, frame_evidence
from evolve.action_loop import load_frames, read_records
from evolve.clear_block import Box, filled
from evolve.replay import tool_calls
from harness.perception import COLOUR_NAMES

STAGE = "goal-check"
REASON = "contradicted_goal"
KIND = "goal_state"
REACHED_ATTEMPTS = 2
TESTS = ("full", "empty", "count", "same_colour", "steps")
COUNTER, ALL_REGIONS = "counter", "all changing regions"
FLAGS = ("goal_check", "corrected_edits")
QUOTE_CHARS = 200  # the fact-check's cut of a quote

# Added to the fact-check's extraction prompt (EXTRACT_SYSTEM) when E1 is on.
EXTRACT_TEXT = """\
- "goal_state": a state of the screen that the text itself says completes
  (clears, wins, solves) the level. Give it in addition to the
  goal_requirement claim, not instead of it.
  {"rows": [lo, hi] or null, "cols": [lo, hi] or null, "region": "counter"|"all changing regions"|null,
   "test": "full"|"empty"|"count"|"same_colour"|"steps"|"other", "value": integer, <colour name> or null,
   "whole_goal": true|false}
  Where: "rows" and "cols" if the text says where the state is. If it does
  not, "region": "counter" for a bar, meter or counter, "all changing regions"
  for all the blocks or tiles the player can change.
  "test": "full" = the region is completely filled; "empty" = not filled at
  all; "count" = "value" of its cells are filled; "same_colour" = all the
  blocks or tiles have the same colour ("value" = that colour, if the text
  names it); "steps" = the number of actions alone completes the level,
  whatever they are ("value" = that number); "other" = any other state, such
  as a pattern or a match with a picture.
  "whole_goal": true if the text gives this state as all that is needed; false
  if other conditions must hold as well ("A and B": one claim each, both false).
  "A or B" gives one claim each, both true.
  An instruction to reach a state in order to win counts, also without the
  word "goal". Code counts only if its name, docstring or comments say that
  the state wins, clears or solves the level. For this kind only, extract the
  claim also when the text is unsure of it ("likely", "possibly"). A state
  that the text says does NOT complete the level, or that ends the game, is
  not a goal_state.
  These are not a goal_state either; give no goal_state claim for them:
  - the game's own report of the win (a status, "levels_completed > 0"), or code
    that stops on it: that is the win itself, not a counter on the screen;
  - a report of how things stood when a level was once completed ("it was won
    while the meter stood at 10"), unless the text says to reach that state;
  - what a function does ("fills the meter", "makes the tiles alike") or when it
    stops ("runs until the meter is full"): that is a plan. It becomes a
    goal_state only where the text says that this completes the level.
"quote" is always copied word for word from the edit's text.
"""


def flags(cfg: dict[str, Any]) -> dict[str, bool]:
    fix = cfg.get("fix_e") or {}
    return {key: bool(fix.get(key)) for key in FLAGS}


# ---------------------------------------------------------------------------
# The run so far
# ---------------------------------------------------------------------------


class Frame:
    """One screen of an attempt: the grid, the episode's first grid, and the
    screen-changing actions since the attempt began."""

    __slots__ = ("grid", "first", "steps")

    def __init__(self, grid: np.ndarray, first: np.ndarray, steps: int) -> None:
        self.grid, self.first, self.steps = grid, first, steps


class Attempt:
    def __init__(self, episode: Any, start: Frame) -> None:
        self.episode = episode
        self.frames = [start]     # the start, then one per action
        self.cleared = False      # the next action cleared the level


def attempts_of(key: Any, records: list[dict[str, Any]], frames: Any) -> list[Attempt]:
    """The attempts of one episode, up to the clearing action."""
    first = np.asarray(frames[0])
    out = [Attempt(key, Frame(first, first, 0))]
    for record in tool_calls(records):
        for item in record.get("actions") or []:
            if int(item.get("levels_completed") or 0) >= 1:
                out[-1].cleared = True
                return out
            before, after = np.asarray(frames[item["frame_before"]]), np.asarray(frames[item["frame_after"]])
            if item["action"] == "RESET":
                out.append(Attempt(key, Frame(after, first, 0)))
                continue
            changed = before.shape != after.shape or bool((before != after).any())
            out[-1].frames.append(Frame(after, first, out[-1].frames[-1].steps + changed))
            if item.get("auto_reset_frame") is not None:
                out.append(Attempt(key, Frame(np.asarray(frames[item["auto_reset_frame"]]), first, 0)))
    return out


def _clear_step(records: list[dict[str, Any]]) -> int | None:
    return next((int(a["action_index"]) for r in tool_calls(records) for a in r.get("actions") or []
                 if int(a.get("levels_completed") or 0) >= 1), None)


def whole_length(box: Box, first: np.ndarray) -> Box:
    """A bar's box, extended along its long side while the first frame goes on
    in the same colour: a bar that was never full changed only in part."""
    r0, c0, r1, c1 = box
    grid = first if c1 - c0 >= r1 - r0 else first.T
    if grid is not first:
        r0, c0, r1, c1 = c0, r0, c1, r1
    while c0 > 0 and (grid[r0:r1 + 1, c0 - 1] == grid[r0:r1 + 1, c0]).all():
        c0 -= 1
    while c1 + 1 < grid.shape[1] and (grid[r0:r1 + 1, c1 + 1] == grid[r0:r1 + 1, c1]).all():
        c1 += 1
    return (r0, c0, r1, c1) if grid is first else (c0, r0, c1, r1)


def _inside(a: Box, b: Box) -> bool:
    return b[0] <= a[0] and b[1] <= a[1] and a[2] <= b[2] and a[3] <= b[3]


class History:
    """Every episode of the run so far: its attempts, and the regions that
    changed. `episodes`: [{"key", "records", "frames"}], keys unique."""

    def __init__(self, episodes: list[dict[str, Any]]) -> None:
        self.n_episodes = len(episodes)
        self.attempts = [a for e in episodes for a in attempts_of(e["key"], e["records"], e["frames"])]
        bars = clear_block.bar_regions(episodes) if episodes else []
        self.bars: list[Box] = [whole_length(box, self.attempts[0].frames[0].first) for box in bars]
        evidence = frame_evidence.build([
            {"seed": e["key"], "records": e["records"], "frames": e["frames"],
             **({"clear": {"step": step, "after": 0}} if (step := _clear_step(e["records"])) is not None else {})}
            for e in episodes]) if episodes else {}
        found = [(r["rows"][0], r["cols"][0], r["rows"][1], r["cols"][1]) for r in evidence.get("regions") or []]
        self.regions: list[Box] = [next((bar for bar in self.bars if _inside(box, bar)), box) for box in found]
        self._most: dict[tuple[Box, ...], tuple[int, int]] = {}

    def one_action(self, boxes: list[Box]) -> tuple[int, int]:
        """The most cells of `boxes`, and the most of the boxes, that one
        action of the run changed (restarts are not actions)."""
        key = tuple(boxes)
        if key not in self._most:
            cells = regions = 0
            for attempt in self.attempts:
                for before, after in zip(attempt.frames, attempt.frames[1:]):
                    if before.grid.shape != after.grid.shape or after.steps == before.steps:
                        continue
                    changed = [int((before.grid[r0:r1 + 1, c0:c1 + 1] != after.grid[r0:r1 + 1, c0:c1 + 1]).sum())
                               for r0, c0, r1, c1 in boxes]
                    cells = max(cells, sum(changed))
                    regions = max(regions, sum(1 for n in changed if n))
            self._most[key] = (cells, regions)
        return self._most[key]

    def most_filled(self, boxes: list[Box]) -> int:
        """The most cells of `boxes` that differed from the first frame at once."""
        return max((sum(filled(f.grid, f.first, box) for box in boxes)
                    for a in self.attempts for f in a.frames if f.grid.shape == f.first.shape), default=0)


def load_history(entries: Iterable[dict[str, Any]]) -> History:
    """From archive entries (every version evaluated so far, accepted or not),
    each trajectory once, as Fix B's bars are found (analyze.run_bars)."""
    seen: set[str] = set()
    episodes = []
    for entry in entries:
        for item in entry.get("episodes") or []:
            if item["trajectory"] in seen or not os.path.exists(item["trajectory"]):
                continue
            seen.add(item["trajectory"])
            episodes.append({"key": f"{entry['version']} seed {item['seed']}",
                             "records": read_records(item["trajectory"]), "frames": load_frames(item["frames"])})
    return History(episodes)


# ---------------------------------------------------------------------------
# Looking a state up
# ---------------------------------------------------------------------------

State = Callable[[Frame], "bool | None"]  # None: cannot be measured on this frame


def look_up(history: History, holds: State, within_one_action: State) -> dict[str, int]:
    """How often the state was reached without a clear (times, attempts,
    episodes), and at how many of the clears it was not true."""
    times = 0
    attempts: set[int] = set()
    episodes: set[Any] = set()
    clears = not_true = 0
    for index, attempt in enumerate(history.attempts):
        truth = [holds(frame) for frame in attempt.frames]
        entered = [i for i in range(1, len(truth)) if truth[i] is True and truth[i - 1] is not True]
        if attempt.cleared:
            if entered and all(t is True for t in truth[entered[-1]:]):
                entered.pop()  # it still held when the clearing action came
            near = within_one_action(attempt.frames[-1])
            if near is not None:
                clears += 1
                not_true += not near
        if entered:
            times += len(entered)
            attempts.add(index)
            episodes.add(attempt.episode)
    return {"reached": times, "attempts": len(attempts), "episodes": len(episodes),
            "clears": clears, "not_true_at": not_true}


def label(found: dict[str, int], whole_goal: bool) -> str:
    if found["not_true_at"]:
        return "contradicted"
    if whole_goal and found["attempts"] >= REACHED_ATTEMPTS:
        return "contradicted"
    if found["clears"] and not found["reached"]:
        return "supported"
    return "untested"


# ---------------------------------------------------------------------------
# From a claim's fields to a state
# ---------------------------------------------------------------------------


class NotMeasurable(ValueError):
    """The claim names no state the frames can be searched for."""


def _span(value: Any) -> tuple[int, int] | None:
    numbers = value if isinstance(value, (list, tuple)) else [value]
    numbers = [int(v) for v in numbers if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return (min(numbers), max(numbers)) if numbers else None


def _integer(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value) if int(value) == value else None
    match = re.match(r"\s*(\d+)\b(?!\.\d)", str(value))
    return int(match.group(1)) if match else None


def _colour(value: Any) -> int | None:
    from evolve.factcheck import _colour_name

    name = _colour_name(value)
    return next((index for index, known in COLOUR_NAMES.items() if known == name), None)


def _true(value: Any) -> bool:
    return value is True or str(value).strip().lower() == "true"


def _place(claim: dict[str, Any]) -> tuple[tuple[int, int] | None, tuple[int, int] | None, str]:
    """(rows, cols, region word); rows and cols may also come nested in "region"."""
    region = claim.get("region")
    rows, cols = _span(claim.get("rows")), _span(claim.get("cols"))
    if isinstance(region, dict):
        rows, cols = rows or _span(region.get("rows")), cols or _span(region.get("cols"))
        region = None
    return rows, cols, str(region or "").strip().lower()


def _overlap(a: Box, b: Box) -> Box | None:
    r0, c0, r1, c1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return (r0, c0, r1, c1) if r0 <= r1 and c0 <= c1 else None


def find_boxes(claim: dict[str, Any], history: History, blocks: bool) -> list[Box]:
    """The cells a claim is about. `blocks` (same_colour): the changing
    regions apart from the every-step ones."""
    rows, cols, word = _place(claim)
    if not history.regions:
        raise NotMeasurable("nothing changed on screen in this run's episodes")
    others = [box for box in history.regions if not any(_overlap(box, bar) for bar in history.bars)]
    if rows is not None or cols is not None:
        rows, cols = rows or (0, 10 ** 6), cols or (0, 10 ** 6)
        claimed = (rows[0], cols[0], rows[1], cols[1])
        boxes = [part for box in (others if blocks else history.regions)
                 if (part := _overlap(box, claimed)) is not None]
        if not boxes:
            raise NotMeasurable("no changing region at the place the claim gives")
    elif word == ALL_REGIONS or word.startswith("all"):
        boxes = others
    elif word == COUNTER and not blocks:
        if len(history.bars) != 1:
            raise NotMeasurable(f"names a counter without its place; {len(history.bars)} regions change on every step")
        boxes = list(history.bars)
    else:
        raise NotMeasurable("does not say where the state is")
    if not boxes:
        raise NotMeasurable("no changing region apart from the every-step ones")
    if blocks and len(boxes) < 2:
        raise NotMeasurable("fewer than two changing regions to compare")
    return boxes


def _colours(frame: Frame, boxes: list[Box]) -> list[int] | None:
    """Each region's colour; None if a region is not one colour."""
    out = []
    for r0, c0, r1, c1 in boxes:
        values = frame.grid[r0:r1 + 1, c0:c1 + 1]
        if values.size == 0 or (values != values.flat[0]).any():
            return None
        out.append(int(values.flat[0]))
    return out


def state_of(claim: dict[str, Any], history: History) -> tuple[State, State, dict[str, Any]]:
    """(the state, the state give or take one action, what was looked up).
    Raises NotMeasurable."""
    test = str(claim.get("test") or "").strip().lower()
    if test not in TESTS:
        raise NotMeasurable("not a state the check can measure")
    if test == "steps":
        wanted = _integer(claim.get("value"))
        if not wanted:
            raise NotMeasurable("no number of actions given")
        # The clearing action is one more than the frame before it has seen.
        return (lambda f: f.steps == wanted, lambda f: f.steps in (wanted, wanted - 1),
                {"test": test, "value": wanted, "boxes": []})
    boxes = find_boxes(claim, history, blocks=test == "same_colour")
    most_cells, most_regions = history.one_action(boxes)
    if not most_cells:
        raise NotMeasurable("no action changed anything at the place the claim gives")
    if test == "same_colour":
        # A bare number is not read as a colour: it may be how many blocks there are.
        wanted = claim.get("value")
        colour = _colour(wanted) if re.search(r"[a-z]", str(wanted or ""), re.IGNORECASE) else None
        if wanted not in (None, "") and colour is None:
            raise NotMeasurable("the value is not a colour name the check knows")

        def differing(frame: Frame) -> int | None:
            colours = _colours(frame, boxes) if frame.grid.shape == frame.first.shape else None
            if colours is None:
                return None
            return len(colours) - (max(Counter(colours).values()) if colour is None else colours.count(colour))

        allowed = max(1, most_regions)
        return (lambda f: None if (n := differing(f)) is None else n == 0,
                lambda f: None if (n := differing(f)) is None else n <= allowed,
                {"test": test, "value": None if colour is None else COLOUR_NAMES[colour], "boxes": boxes})
    total = sum((r1 - r0 + 1) * (c1 - c0 + 1) for r0, c0, r1, c1 in boxes)
    wanted = {"full": total, "empty": 0}.get(test, _integer(claim.get("value")))
    if wanted is None:
        raise NotMeasurable("no number of cells given")

    def fill(frame: Frame) -> int | None:
        if frame.grid.shape != frame.first.shape:
            return None
        return sum(filled(frame.grid, frame.first, box) for box in boxes)

    if test == "count":
        ends = (wanted,)
    else:
        ends = (0, history.most_filled(boxes))
    return (lambda f: None if (n := fill(f)) is None else n == wanted,
            lambda f: None if (n := fill(f)) is None else any(abs(n - end) <= most_cells for end in ends),
            {"test": test, "value": wanted, "boxes": boxes, "cells": total, "most_cells_per_action": most_cells})


# ---------------------------------------------------------------------------
# The stage
# ---------------------------------------------------------------------------


def feedback_line(claim: dict[str, Any]) -> str:
    """What the Meta LLM reads about a contradicted claim: the quote, counts."""
    return (f"contradicted by the measured facts: \"{claim['quote']}\": reached {claim['reached']} times in "
            f"{claim['episodes']} episodes without a clear; not true at {claim['not_true_at']} of "
            f"{claim['clears']} clears")


class GoalChecker:
    """Built once per Validate attempt from the run's episodes."""

    def __init__(self, history: History) -> None:
        self.history = history
        self.counts: Counter = Counter()

    def judge(self, claim: dict[str, Any], quote: str = "") -> dict[str, Any]:
        out: dict[str, Any] = {"quote": str(quote)[:QUOTE_CHARS], "claim": claim,
                               "whole_goal": _true(claim.get("whole_goal"))}
        empty = {"reached": 0, "attempts": 0, "episodes": 0, "clears": 0, "not_true_at": 0}
        try:
            holds, near, looked_up = state_of(claim, self.history)
        except NotMeasurable as why:
            return out | {"label": "untested", "why": str(why), "looked_up": None, **empty}
        found = look_up(self.history, holds, near)
        verdict = label(found, out["whole_goal"])
        why = None
        if verdict == "untested":
            why = ("reached without a clear, but the text gives it as one of several conditions"
                   if found["attempts"] >= REACHED_ATTEMPTS else
                   "reached in one attempt only" if found["attempts"] else
                   "never reached, no clear to compare with")
            if found["clears"] and found["reached"]:
                why += "; possible at every clear"
        return out | {"label": verdict, "why": why, "looked_up": looked_up, **found}

    def check(self, edit: dict[str, Any], facts: dict[str, Any] | None) -> dict[str, Any]:
        """verdict: "n/a" (nothing asserted, or no goal stated), "not checked"
        (the claims could not be extracted), "contradicted", "untested" or
        "supported" (every goal it states)."""
        if facts is None or facts.get("verdict") == "n/a":
            return {"verdict": "n/a", "claims": [], "summary": "n/a (nothing asserted)"}
        if "goal_claims" not in facts:
            self.counts["not checked"] += 1
            return {"verdict": "not checked", "claims": [], "summary": "not checked (claims could not be extracted)"}
        claims, seen = [], set()
        for item in facts["goal_claims"]:
            key = repr((item["quote"], sorted((k, repr(v)) for k, v in item["claim"].items())))
            if key not in seen:
                seen.add(key)
                claims.append(self.judge(item["claim"], item["quote"]))
        if not claims:
            return {"verdict": "n/a", "claims": [], "summary": "n/a (no goal state)"}
        counts = Counter(c["label"] for c in claims)
        self.counts.update(counts)
        verdict = next(v for v in ("contradicted", "untested", "supported") if counts[v])
        out = {"verdict": verdict, "claims": claims,
               "summary": f"{len(claims)} goal states: {counts['contradicted']} contradicted, "
                          f"{counts['supported']} supported, {counts['untested']} untested"}
        if verdict == "contradicted":
            lines = list(dict.fromkeys(feedback_line(c) for c in claims if c["label"] == "contradicted"))
            out["reason"] = " | ".join(lines)
        return out

    def info(self) -> dict[str, Any]:
        history = self.history
        return {"episodes": history.n_episodes, "attempts": len(history.attempts),
                "clears": sum(a.cleared for a in history.attempts),
                "regions": [list(b) for b in history.regions], "every_step_regions": [list(b) for b in history.bars],
                **{k: self.counts[k] for k in ("contradicted", "supported", "untested", "not checked")}}


def changelog_lines(item: dict[str, Any]) -> list[str]:
    """The CHANGELOG's lines for one edit (not shown to the Meta LLM)."""
    result = item.get("goal_check") or {}
    if not result.get("claims"):
        return []
    lines = [f"  - goal-check: {result['summary']}"]
    for claim in result["claims"]:
        lines.append(f"    - {claim['label'].upper()} \"{claim['quote']}\": reached {claim['reached']} times in "
                     f"{claim['episodes']} episodes without a clear; not true at {claim['not_true_at']} of "
                     f"{claim['clears']} clears" + (f" ({claim['why']})" if claim.get("why") else ""))
    return lines


def round_record(attempts: list[dict[str, Any]]) -> dict[str, Any]:
    """Every goal state the round's edits claimed, for the archive."""
    out: dict[str, Any] = {"contradicted": 0, "supported": 0, "untested": 0, "edits_dropped": [], "claims": []}
    for attempt in attempts:
        for item in (attempt.get("passed") or []) + (attempt.get("dropped") or []):
            for claim in (item.get("goal_check") or {}).get("claims") or []:
                out[claim["label"]] += 1
                out["claims"].append({"attempt": attempt["attempt"], "edit": item["id"], "source": item["source"],
                                      "what": item["what"], **claim})
            if item.get("stage") == STAGE:
                out["edits_dropped"].append({"attempt": attempt["attempt"], "edit": item["id"], "what": item["what"]})
    return out
