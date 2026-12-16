"""Stage 1 · Analyze, frame evidence (issue #14, fix 2).

#12's Analyze told the Meta LLM how each episode scored but nothing about
where the player went or what else happened on screen. This module measures
both from the saved frames, by comparing each frame with the one before it:

A. Player movement. The player's block is found, not given: it is the patch
   that keeps re-appearing shifted while what it leaves behind is the common
   background. Per step: the action, the block's position before and after,
   and whether it moved. Per episode: path, cells visited, blocked moves,
   final position. Across episodes: visit counts, and open cells never
   visited.
B. Other on-screen changes: every changed cell the block's move does not
   explain. Changed cells are grouped into regions; a region that changes on
   most steps is "regular" and gets one line, one that changes on few steps is
   "rare" and every change is an event with the cell values before and after.
C. The link: for each rare event the action, the block's position before and
   after, and what was on the cell it stepped onto; and per cell, how often
   the block entered it and how often the change followed.

Rules this module keeps (the issue's):

- Frames only. Nothing here reads the game's state or source, and no screen
  location is written into the code: the block and the regions are whatever
  the frame comparison finds, so the same code runs on another level.
- Observations only. The rendered section reports what changed and where. It
  does not say what a change means and gives no advice.
- Deterministic, no model.

Limit: the block is found from moves that shift it by at least its own size
(the old and the new patch do not overlap), which is how ls20 moves.

Issue #15, games with no single moving block. When most actions are clicks
(ACTION6 with coordinates), or no block is found, there is no player position
to report. Part A then reports each action and where it landed (row = y,
col = x of the click), Part B groups every changed cell (no block to set
apart), and Part C links each rare change to the click right before it: per
clicked cell, how often it was clicked and how often the change followed.
Nothing game-specific is added: the switch is made on what the trajectory's
actions are.

Issue #17 (Fix B), for an episode that cleared the level (passed in as
"clear"): the clearing step is left out of parts A-C and shown only as
"level cleared at step N" (its screen change is the next level, and would
show the board at the clear), and changes between the last restart and the
clear are listed without their cell values (they are the board's way from
the restart to the clear). Without "clear" the evidence is #16's.

Issue #22 (Fix D, D1), with `dependence`: each regular region of part B gets
measured lines under its own line: what its change depends on (after which
actions it changed, by how many cells, and whether that amount differed by
action or by clicked cell; restarts apart), and how many of its cells differ
from the episode's first frame at every game over, after every restart and
at every clear (Fix B's count, evolve/clear_block.py). Counts only: no role,
no name, no colour. With `sentence` (D1c), one fixed sentence follows the
regular regions, only when there is one. Without both the evidence is #20's.
"""

from __future__ import annotations

import csv
import os
from collections import Counter, defaultdict
from typing import Any

import numpy as np

from evolve.clear_block import filled
# #16: the change regions and the moved-patch test are shared with the action
# record and the state-change check (one frame-diff code for all three).
from evolve.frame_diff import MIN_BLOCK_CELLS, REGION_GAP, SEARCH  # noqa: F401 - re-exported
from evolve.frame_diff import moved_patch as _moved_patch
from evolve.frame_diff import regions as _regions

TEMPLATE_VOTES = 3     # detections that must agree on the block's pattern
REGULAR_SHARE = 0.5    # a region changing on at least this share of changing steps is regular
MAX_GRID_CELLS = 144   # larger regions are summarised, not printed cell by cell
MAX_EVENTS_SHOWN = 12  # rare events printed in the report (all are in the data)
MAX_PATH_POINTS = 40   # path waypoints printed per episode (all are in the per-step file)
CLICK_SHARE = 0.5      # #15: at least this share of actions are clicks -> report clicks, not a block
MAX_CLICK_CELLS = 30   # clicked cells printed across episodes (all are in the data)
HARNESS_RESTART = "LEVEL RESTART (by the harness, after game over)"
GAME_OVER_RESTART = "after a game over"   # #22: the two kinds of restart D1 counts
PLAYER_RESET = "RESET by the player"


# ---------------------------------------------------------------------------
# Finding the block
# ---------------------------------------------------------------------------


class Block:
    """The player's block: a pattern of cell values and which cells carry it."""

    def __init__(self, values: np.ndarray, mask: np.ndarray) -> None:
        self.values, self.mask = values, mask
        self.height, self.width = values.shape

    def signature(self) -> bytes:
        return self.values.tobytes() + self.mask.tobytes() + bytes(self.values.shape)

    def at(self, grid: np.ndarray, row: int, col: int) -> bool:
        if row < 0 or col < 0 or row + self.height > grid.shape[0] or col + self.width > grid.shape[1]:
            return False
        patch = grid[row:row + self.height, col:col + self.width]
        return bool(np.all((patch == self.values) | ~self.mask))

    def find(self, grid: np.ndarray) -> list[tuple[int, int]]:
        if grid.shape[0] < self.height or grid.shape[1] < self.width:
            return []
        windows = np.lib.stride_tricks.sliding_window_view(grid, (self.height, self.width))
        hits = np.all((windows == self.values) | ~self.mask, axis=(2, 3))
        return [(int(r), int(c)) for r, c in np.argwhere(hits)]

    def cells(self, row: int, col: int) -> np.ndarray:
        offsets = np.argwhere(self.mask)
        return offsets + np.array([row, col])


def find_block(episodes: list[dict[str, Any]]) -> Block | None:
    """The pattern most often seen moving, from the first agreeing detections."""
    votes: Counter = Counter()
    blocks: dict[bytes, Block] = {}
    for episode in episodes:
        for step in episode["transitions"]:
            found = _moved_patch(step["before"], step["after"])
            if found is None:
                continue
            cells, _shift = found
            r0, c0 = cells.min(axis=0)
            r1, c1 = cells.max(axis=0)
            mask = np.zeros((r1 - r0 + 1, c1 - c0 + 1), dtype=bool)
            mask[cells[:, 0] - r0, cells[:, 1] - c0] = True
            values = np.where(mask, step["before"][r0:r1 + 1, c0:c1 + 1], 0).astype(np.int16)
            block = Block(values, mask)
            votes[block.signature()] += 1
            blocks.setdefault(block.signature(), block)
            if votes[block.signature()] >= TEMPLATE_VOTES:
                return block
    return blocks[votes.most_common(1)[0][0]] if votes else None


# ---------------------------------------------------------------------------
# Steps of one episode
# ---------------------------------------------------------------------------


def load_transitions(records: list[dict[str, Any]], frames: Any, clear_step: int | None = None) -> list[dict[str, Any]]:
    """One item per frame change: every action, and every level reset the
    harness made after a game over (which adds a frame of its own). #17: the
    action at `clear_step` (the one that cleared the level) is left out."""
    out = []
    for record in records:
        if record.get("type") != "tool_call":
            continue
        for item in record.get("actions") or []:
            if clear_step is not None and int(item["action_index"]) == clear_step:
                continue
            args = item.get("args") or {}
            out.append({
                "step": int(item["action_index"]), "turn": int(item.get("turn", record.get("turn", 0))),
                "action": item["action"],
                "click": (int(args["y"]), int(args["x"])) if "x" in args and "y" in args else None,
                "before": np.asarray(frames[item["frame_before"]]), "after": np.asarray(frames[item["frame_after"]]),
            })
            if item.get("auto_reset_frame") is not None:
                out.append({
                    "step": int(item["action_index"]), "turn": int(item.get("turn", record.get("turn", 0))),
                    "action": HARNESS_RESTART, "click": None,
                    "before": np.asarray(frames[item["frame_after"]]),
                    "after": np.asarray(frames[item["auto_reset_frame"]]),
                })
    return out


def _nearest(points: list[tuple[int, int]], to: tuple[int, int] | None) -> tuple[int, int] | None:
    if not points:
        return None
    if to is None:
        return points[0] if len(points) == 1 else None
    return min(points, key=lambda p: (abs(p[0] - to[0]) + abs(p[1] - to[1]), p))


def _start_position(block: Block, transitions: list[dict[str, Any]]) -> tuple[int, int] | None:
    """Where the block is in the first frame. If the pattern appears more than
    once, the copy that moves away first is the block."""
    if not transitions:
        return None
    candidates = block.find(transitions[0]["before"])
    if len(candidates) <= 1:
        return candidates[0] if candidates else None
    for step in transitions:
        gone = [p for p in candidates if not block.at(step["after"], *p)]
        if len(gone) == 1:
            return gone[0]
    return None


def track(block: Block, transitions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Per step: the block's position before and after, and the changed cells
    its move does not explain."""
    position = _start_position(block, transitions)
    rows = []
    for step in transitions:
        before, after = step["before"], step["after"]
        changed = before != after
        if position is None:  # lost (or never found): look again
            position = _nearest(block.find(before), None)
        start = position
        if before.shape != after.shape:
            end = None
        elif start is not None and block.at(after, *start):
            end = start
        else:
            end = _nearest(block.find(after), start)
        explained = np.zeros(changed.shape, dtype=bool)
        for point in (start, end):
            if point is not None and before.shape == after.shape:
                cells = block.cells(*point)
                explained[cells[:, 0], cells[:, 1]] = True
        other = changed & ~explained if before.shape == after.shape else changed
        entered = None
        if end is not None and end != start and before.shape == after.shape:
            entered = before[end[0]:end[0] + block.height, end[1]:end[1] + block.width].copy()
        rows.append({
            "step": step["step"], "turn": step["turn"], "action": step["action"],
            "before": start, "after": end, "moved": start is not None and end is not None and end != start,
            "n_changed": int(changed.sum()) if before.shape == after.shape else None,
            "other": np.argwhere(other), "entered": entered,
            "frame_before": before, "frame_after": after,
        })
        position = end
    return rows


# ---------------------------------------------------------------------------
# Regions of other changes
# ---------------------------------------------------------------------------


def _in_box(cells: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    r0, c0, r1, c1 = box
    return cells[(cells[:, 0] >= r0) & (cells[:, 0] <= r1) & (cells[:, 1] >= c0) & (cells[:, 1] <= c1)]


def _hex_rows(grid: np.ndarray, box: tuple[int, int, int, int]) -> list[str]:
    r0, c0, r1, c1 = box
    return ["".join(format(int(v), "x") for v in row) for row in grid[r0:r1 + 1, c0:c1 + 1]]


# ---------------------------------------------------------------------------
# The evidence
# ---------------------------------------------------------------------------


def _pos(point: Any) -> list[int] | None:
    return None if point is None else [int(point[0]), int(point[1])]


def build(episodes: list[dict[str, Any]], dependence: bool = False, sentence: str | None = None) -> dict[str, Any]:
    """Frame evidence for one version.

    `episodes`: [{"seed", "records", "frames"}], `frames` being the array (or
    list) of the episode's frames in the order the trajectory indexes them.
    Returns the evidence as plain data; `per_step` holds the full table.
    #22: `dependence` adds D1's measured lines for the regular regions;
    `sentence` (D1c) is shown after them when there is a regular region.
    """
    evidence = _build(episodes)
    regular = [r for r in evidence.get("regions") or [] if r["kind"] == "regular"]
    if dependence and regular:
        evidence["region_dependence"] = region_dependence(episodes, evidence, regular)
    if sentence and regular:
        evidence["region_sentence"] = sentence
    evidence.pop("_tracked", None)
    return evidence


def _build(episodes: list[dict[str, Any]]) -> dict[str, Any]:
    loaded = []
    clears = {e["seed"]: e["clear"] for e in episodes if e.get("clear")}  # #17
    for episode in episodes:
        clear = clears.get(episode["seed"])
        loaded.append({"seed": episode["seed"],
                       "transitions": load_transitions(episode["records"], episode["frames"],
                                                       clear["step"] if clear else None)})
    n_steps = sum(len(e["transitions"]) for e in loaded)
    evidence: dict[str, Any] = {"n_episodes": len(loaded), "n_steps": n_steps, "block": None,
                                "episodes": [], "per_step": []}
    if clears:
        evidence["cleared"] = [{"seed": seed, "step": clears[seed]["step"]} for seed in sorted(clears)]
    actions = [t for e in loaded for t in e["transitions"] if t["action"].startswith("ACTION")]
    clicks = [t for t in actions if t["click"] is not None]
    if actions and len(clicks) >= CLICK_SHARE * len(actions):
        return _hide_values(_build_clicks(loaded, evidence, "the actions are clicks"), clears)
    block = find_block(loaded)
    if block is None:
        if actions:
            return _hide_values(_build_clicks(loaded, evidence, "no block was seen moving in the frames"), clears)
        evidence["note"] = "no moving block was found in the frames"
        return evidence
    evidence["block"] = {"height": block.height, "width": block.width,
                         "pattern": ["".join(format(int(v), "x") if m else "." for v, m in zip(vr, mr))
                                     for vr, mr in zip(block.values, block.mask)]}

    tracked = {e["seed"]: track(block, e["transitions"]) for e in loaded}

    # Step vectors: a displacement seen at least twice is a normal move; any
    # other displacement is a jump.
    vectors: Counter = Counter()
    for rows in tracked.values():
        for row in rows:
            if row["moved"]:
                vectors[(row["after"][0] - row["before"][0], row["after"][1] - row["before"][1])] += 1
    lengths = Counter(abs(v[0]) + abs(v[1]) for v, n in vectors.items() for _ in range(n))
    step_length = lengths.most_common(1)[0][0] if lengths else None
    step_vectors = sorted(v for v in vectors if abs(v[0]) + abs(v[1]) == step_length)
    evidence["block"]["typical_move_cells"] = step_length

    # ---- B: regions of change outside the block, pooled over the episodes ----
    changing_steps, boxes, hits, regions = _change_regions(tracked)
    evidence["changing_steps"] = changing_steps
    evidence["regions"] = regions
    evidence["_tracked"] = tracked  # #22: D1 reads the rows; build() drops them

    # ---- B + C: one event per rare change, with what the block was doing -----
    entries: Counter = Counter()  # times the block moved onto each cell
    for rows in tracked.values():
        for row in rows:
            if row["moved"]:
                entries[tuple(row["after"])] += 1
    events = []
    for index, box in enumerate(boxes):
        if regions[index]["kind"] != "rare":
            continue
        for seed, row, cells in hits[index]:
            size = (box[2] - box[0] + 1) * (box[3] - box[1] + 1)
            event = {
                "region": regions[index]["id"], "rows": [box[0], box[2]], "cols": [box[1], box[3]],
                "seed": seed, "step": row["step"], "action": row["action"], "cells_changed": int(len(cells)),
                "block_before": _pos(row["before"]), "block_after": _pos(row["after"]),
                "block_move": _move_kind(row, step_length),
            }
            if size <= MAX_GRID_CELLS:
                event["values_before"] = _hex_rows(row["frame_before"], box)
                event["values_after"] = _hex_rows(row["frame_after"], box)
            else:
                pairs = Counter((int(row["frame_before"][r, c]), int(row["frame_after"][r, c])) for r, c in cells)
                event["value_changes"] = [{"from": a, "to": b, "cells": n} for (a, b), n in pairs.most_common(6)]
            if row["entered"] is not None:
                event["cell_stepped_onto_before"] = ["".join(format(int(v), "x") for v in r) for r in row["entered"]]
            events.append(event)
    events.sort(key=lambda e: (e["seed"], e["step"], e["region"]))
    evidence["rare_events"] = events

    links = []
    for region in regions:
        if region["kind"] != "rare":
            continue
        mine = [e for e in events if e["region"] == region["id"]]
        by_cell: Counter = Counter()
        elsewhere = 0
        for event in mine:
            if event["block_move"] == "moved" and event["block_after"] is not None:
                by_cell[tuple(event["block_after"])] += 1
            else:
                elsewhere += 1
        links.append({
            "region": region["id"], "rows": region["rows"], "cols": region["cols"], "events": len(mine),
            "after_block_entered_cell": [
                {"cell": list(cell), "times_entered": entries[cell], "times_change_followed": n}
                for cell, n in sorted(by_cell.items(), key=lambda kv: (-kv[1], kv[0]))
            ],
            "events_without_a_normal_move": elsewhere,
        })
    evidence["links"] = links
    rare_seeds = {e["seed"] for e in events}

    # ---- A: movement ------------------------------------------------------
    visits: Counter = Counter()
    floor: Counter = Counter()
    for episode in loaded:
        seed = episode["seed"]
        rows = tracked[seed]
        path: list[list[int]] = []
        blocked: Counter = Counter()
        counts = Counter()
        for row in rows:
            kind = _move_kind(row, step_length)
            counts[kind] += 1
            if not path and row["before"] is not None:
                path.append(_pos(row["before"]))
                visits[tuple(row["before"])] += 1
            if row["moved"]:
                path.append(_pos(row["after"]))
                visits[tuple(row["after"])] += 1
                vacated = block.cells(*row["before"])
                for value in row["frame_after"][vacated[:, 0], vacated[:, 1]]:
                    floor[int(value)] += 1
            elif kind == "blocked":
                blocked[(row["action"], tuple(row["before"]))] += 1
            evidence["per_step"].append({
                "seed": seed, "step": row["step"], "turn": row["turn"], "action": row["action"],
                "block_before": _pos(row["before"]), "block_after": _pos(row["after"]), "move": kind,
                "cells_changed": row["n_changed"], "cells_changed_outside_block": int(len(row["other"])),
                "regions_changed": [regions[i]["id"] for i, box in enumerate(boxes) if len(_in_box(row["other"], box))]
                if len(row["other"]) else [],
            })
        final = next((row["after"] for row in reversed(rows) if row["after"] is not None), None)
        evidence["episodes"].append({
            "seed": seed, "steps": len(rows), "moved": counts["moved"], "blocked": counts["blocked"],
            "jumps": counts["jump"], "cells_visited": len({tuple(p) for p in path}),
            "start": path[0] if path else None, "final": _pos(final), "path": path,
            "blocked_moves": [{"action": a, "at": list(p), "times": n} for (a, p), n in blocked.most_common(6)],
            "rare_changes": sum(1 for e in events if e["seed"] == seed),
        })
    evidence["visits"] = [{"cell": list(cell), "times": n} for cell, n in sorted(visits.items(), key=lambda kv: (-kv[1], kv[0]))]
    evidence["moved_without_rare_change"] = sorted(
        e["seed"] for e in evidence["episodes"] if e["moved"] and e["seed"] not in rare_seeds
    )

    # Open cells never visited: cells one normal move from a visited or open
    # cell, where the first frame shows only what the block leaves behind.
    never: list[list[int]] = []
    if floor and step_vectors and loaded and loaded[0]["transitions"]:
        floor_values = {value for value, n in floor.items() if n >= 0.05 * sum(floor.values())}
        first = loaded[0]["transitions"][0]["before"]
        seen = set(visits)
        frontier = list(seen)
        open_cells: set[tuple[int, int]] = set()
        while frontier:
            r, c = frontier.pop()
            for dr, dc in step_vectors:
                nxt = (r + dr, c + dc)
                if nxt in seen or nxt in open_cells:
                    continue
                if not (0 <= nxt[0] <= first.shape[0] - block.height and 0 <= nxt[1] <= first.shape[1] - block.width):
                    continue
                cells = block.cells(*nxt)
                if all(int(v) in floor_values for v in first[cells[:, 0], cells[:, 1]]):
                    open_cells.add(nxt)
                    frontier.append(nxt)
        never = [list(p) for p in sorted(open_cells)]
    evidence["open_cells_never_visited"] = never
    return _hide_values(evidence, clears)


def _hide_values(evidence: dict[str, Any], clears: dict[Any, dict[str, Any]]) -> dict[str, Any]:
    """#17: the rare changes of a cleared episode between its last restart (or
    its start) and the clear keep where and how many cells, not the values."""
    for event in evidence.get("rare_events") or []:
        clear = clears.get(event["seed"])
        if clear and clear["after"] < event["step"] < clear["step"]:
            for key in ("values_before", "values_after", "value_changes"):
                event.pop(key, None)
            event["values_left_out"] = True
    return evidence


def _change_regions(tracked: dict[int, list[dict[str, Any]]]) -> tuple[int, list, dict[int, list], list[dict]]:
    """Regions of the cells in each step's row["other"], pooled over the
    episodes: (steps that changed anything, boxes, per-box hits, regions)."""
    all_other: set[tuple[int, int]] = set()
    changing_steps = 0
    for rows in tracked.values():
        for row in rows:
            if row["n_changed"]:
                changing_steps += 1
            all_other.update((int(r), int(c)) for r, c in row["other"])
    def hits_for(candidates: list[tuple[int, int, int, int]]) -> dict[int, list]:
        found: dict[int, list[tuple[int, dict[str, Any], np.ndarray]]] = defaultdict(list)
        for seed, rows in tracked.items():
            for row in rows:
                if len(row["other"]) == 0:
                    continue
                for index, box in enumerate(candidates):
                    cells = _in_box(row["other"], box)
                    if len(cells):
                        found[index].append((seed, row, cells))
        return found

    # Clusters that change on exactly the same steps are one region: parts of
    # one thing that is redrawn as a whole.
    clusters = _regions(all_other)
    together: dict[frozenset, list[tuple[int, int, int, int]]] = defaultdict(list)
    for index, found in hits_for(clusters).items():
        together[frozenset((seed, row["step"], row["action"]) for seed, row, _c in found)].append(clusters[index])
    boxes = sorted(
        (min(b[0] for b in group), min(b[1] for b in group), max(b[2] for b in group), max(b[3] for b in group))
        for group in together.values()
    )
    hits = hits_for(boxes)
    regions = []
    for index, box in enumerate(boxes):
        share = len(hits[index]) / changing_steps if changing_steps else 0.0
        sizes = Counter(len(cells) for _s, _r, cells in hits[index])
        regions.append({
            "id": f"R{index + 1}", "rows": [box[0], box[2]], "cols": [box[1], box[3]],
            "steps_changed": len(hits[index]), "share_of_changing_steps": round(share, 3),
            "kind": "regular" if share >= REGULAR_SHARE else "rare",
            "typical_cells_per_change": sizes.most_common(1)[0][0] if sizes else 0,
        })
    return changing_steps, boxes, hits, regions


# ---------------------------------------------------------------------------
# #22 (Fix D, D1): what a regular region's change depends on
# ---------------------------------------------------------------------------


def _counts(counter: Counter) -> dict[str, int]:
    """A Counter as JSON-safe data, most common first."""
    return {str(k): int(n) for k, n in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))}


def region_dependence(episodes: list[dict[str, Any]], evidence: dict[str, Any],
                      regular: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """D1's data for each regular region, pooled over the episodes as the
    region is: per game action (ACTION1-7) on the steps that changed the
    screen, how many of the region's cells changed (0: it did not); for a
    click, the same per clicked cell; the restarts (the player's RESET, the
    harness's restart after a game over) apart; and how many of its cells
    differ from the episode's first frame on the step of every game over, on
    the first frame after every restart and on the frame before every
    clearing action (Fix B's count)."""
    tracked = evidence["_tracked"]
    clears = {e["seed"]: e["clear"] for e in episodes if e.get("clear")}
    out = []
    for region in regular:
        box = (region["rows"][0], region["cols"][0], region["rows"][1], region["cols"][1])
        actions: dict[str, Counter] = defaultdict(Counter)
        cells: dict[tuple[int, int], Counter] = defaultdict(Counter)
        restarts: dict[str, Counter] = defaultdict(Counter)
        unchanged: Counter = Counter()  # game actions that changed nothing on screen
        clicks = 0
        for rows in tracked.values():
            for row in rows:
                if row["n_changed"] is None:  # the frame changed size
                    continue
                amount = int(len(_in_box(row["other"], box)))
                if not row["action"].startswith("ACTION"):
                    if row["n_changed"]:
                        restarts[row["action"]][amount] += 1
                    continue
                if not row["n_changed"]:
                    unchanged[row["action"]] += 1
                    continue
                actions[row["action"]][amount] += 1
                if row.get("click") is not None:
                    cells[row["click"]][amount] += 1
                    clicks += 1

        game_overs: Counter = Counter()
        after: Counter = Counter()
        kinds: Counter = Counter()
        at_clears = []
        for episode in episodes:
            frames = episode["frames"]
            first = np.asarray(frames[0])
            clear = clears.get(episode["seed"])

            def fill(index: int) -> int | None:
                frame = np.asarray(frames[index])
                return filled(frame, first, box) if frame.shape == first.shape else None

            for record in episode["records"]:
                if record.get("type") != "tool_call":
                    continue
                for item in record.get("actions") or []:
                    if clear and int(item["action_index"]) == clear["step"]:
                        value = fill(item["frame_before"])
                        if value is not None:
                            at_clears.append({"seed": episode["seed"], "filled": value})
                        continue
                    restart = None
                    if item["action"] == "RESET":
                        restart = (PLAYER_RESET, item["frame_after"])
                    elif item.get("state") == "GAME_OVER":
                        value = fill(item["frame_after"])
                        if value is not None:
                            game_overs[value] += 1
                        if item.get("auto_reset_frame") is not None:
                            restart = (GAME_OVER_RESTART, item["auto_reset_frame"])
                    if restart is not None:
                        value = fill(restart[1])
                        if value is not None:
                            after[value] += 1
                            kinds[restart[0]] += 1
        steps = sum(sum(c.values()) for c in actions.values())
        amounts = Counter()
        for counter in actions.values():
            amounts.update(counter)
        out.append({
            "region": region["id"], "rows": region["rows"], "cols": region["cols"],
            "cells": (box[2] - box[0] + 1) * (box[3] - box[1] + 1),
            "steps": steps, "click_steps": clicks,
            "same_amount": int(next(iter(amounts))) if len(amounts) == 1 and next(iter(amounts)) > 0 else None,
            "actions": {a: _counts(c) for a, c in sorted(actions.items())},
            "clicked_cells": [{"cell": list(cell), "amounts": _counts(c)}
                              for cell, c in sorted(cells.items(), key=lambda kv: (-sum(kv[1].values()), kv[0]))],
            "unchanged": dict(sorted(unchanged.items())),
            "restarts": {a: _counts(c) for a, c in sorted(restarts.items())},
            "game_overs": _counts(game_overs), "after_restarts": _counts(after),
            "restart_kinds": dict(sorted(kinds.items())), "clears": at_clears,
        })
    return out


def _cells(n: int) -> str:
    return f"{n} cell{'' if n == 1 else 's'}"


def _spread(amounts: dict[str, int]) -> str:
    """"2 cells" when every step had the same amount, else "2 cells x880, 0 cells x10"."""
    if len(amounts) == 1:
        return _cells(int(next(iter(amounts))))
    return ", ".join(f"{_cells(int(a))} x{n}" for a, n in amounts.items())


def _times(items: dict[str, int]) -> str:
    return ", ".join(f"{a} x{n}" for a, n in items.items())


def _fill_text(fills: dict[str, int], total: int) -> str:
    """"64 / 64" when all agree, else "64 / 64 at 24, 63 / 64 at 1"."""
    if len(fills) == 1:
        return f"{next(iter(fills))} / {total}"
    return ", ".join(f"{v} / {total} at {n}" for v, n in fills.items())


def dependence_lines(item: dict[str, Any]) -> list[str]:
    """D1's lines for one regular region, as part B prints them under it."""
    total, steps, clicks = item["cells"], item["steps"], item["click_steps"]
    noun = "click" if steps and clicks == steps else "action"
    n_cells = len(item["clicked_cells"])
    lines = []
    if not steps:
        lines.append("    - no game action changed the screen")
    elif item["same_amount"] is not None:
        if noun == "click":
            text = (f"changed by {_cells(item['same_amount'])} after every screen-changing click ({steps} of "
                    f"{steps}), on all {n_cells} cells where a click changed the screen; the amount was the same "
                    "whatever cell was clicked")
        else:
            taken = _times({a: sum(c.values()) for a, c in item["actions"].items()})
            text = (f"changed by {_cells(item['same_amount'])} after every screen-changing action ({steps} of "
                    f"{steps}: {taken}" + (f"; the clicks on {n_cells} cells" if clicks else "") + "); the amount "
                    "was the same whatever the action" + (" and whatever cell was clicked" if clicks else ""))
        lines.append("    - does not depend on the action: " + text)
    else:
        groups = [frozenset(c) for c in item["actions"].values()]
        groups += [frozenset(c["amounts"]) for c in item["clicked_cells"]]
        changed = steps - sum(int(c.get("0", 0)) for c in item["actions"].values())
        head = ("depends on the action" if len(set(groups)) > 1
                else "the amount varied, the same way after every action and on every clicked cell")
        lines.append(f"    - {head}: changed after {changed} of the {steps} screen-changing {noun}s; by action: "
                     + "; ".join(f"{a} x{sum(c.values())}: {_spread(c)}" for a, c in item["actions"].items()))
        if item["clicked_cells"]:
            shown = item["clicked_cells"][:MAX_CLICK_CELLS]
            text = "; ".join(f"({c['cell'][0]},{c['cell'][1]}) x{sum(c['amounts'].values())}: {_spread(c['amounts'])}"
                             for c in shown)
            if len(item["clicked_cells"]) > len(shown):
                text += f"; ... {len(item['clicked_cells']) - len(shown)} more cells"
            lines.append(f"      by clicked cell: {text}")
    if item["unchanged"]:
        # The count after the noun: "the <n> clicks" reads as a game fact to
        # the leak scanner for one value of n, whatever the count measures.
        n = sum(item["unchanged"].values())
        what = (f"clicks that changed nothing on screen ({n})"
                if noun == "click" and set(item["unchanged"]) <= set(item["actions"])
                else f"actions that changed nothing on screen ({_times(item['unchanged'])})")
        lines[-1] += f"; the {what} did not change it either"
    if item["restarts"]:
        lines.append("    - on restarts: " + "; ".join(
            f"after {a} x{sum(c.values())}: {_spread(c)}" for a, c in item["restarts"].items()))
    overs = sum(item["game_overs"].values())
    restarts = sum(item["after_restarts"].values())
    if overs:
        text = (f"at the {overs} game over: " if overs == 1 else f"at each of the {overs} game overs: "
                if len(item["game_overs"]) == 1 else f"at the {overs} game overs: ")
        text += f"{_fill_text(item['game_overs'], total)} differ from the start"
    else:
        text = "no game over in these episodes"
    if restarts:
        kinds = item["restart_kinds"]
        how = "" if set(kinds) <= {GAME_OVER_RESTART} else " (" + ", ".join(
            f"{kinds[k]} {k}" for k in (GAME_OVER_RESTART, PLAYER_RESET) if k in kinds) + ")"
        text += ((f"; after the {restarts} restart{how}: " if restarts == 1
                  else f"; after each of the {restarts} restarts{how}: " if len(item["after_restarts"]) == 1
                  else f"; after the {restarts} restarts{how}: ") + _fill_text(item["after_restarts"], total))
    lines.append("    - " + text)
    if item["clears"]:
        fills = _counts(Counter(c["filled"] for c in item["clears"]))
        seeds = ", ".join(str(c["seed"]) for c in item["clears"])
        n = len(item["clears"])
        lines.append(f"    - at {'the clear' if n == 1 else f'the {n} clears'} (seed{'s' if n > 1 else ''} {seeds}): "
                     f"{_fill_text(fills, total)} differ from the start, on the frame before the clearing action")
    return lines


def _regular_lines(evidence: dict[str, Any], regular: list[dict[str, Any]]) -> list[str]:
    """Part B's regular-region lines (#14-#20's text), each followed by D1's
    lines (#22), and D1c's sentence after them."""
    dependence = {d["region"]: d for d in evidence.get("region_dependence") or []}
    lines = []
    for region in regular:
        lines.append(
            f"- regular: rows {region['rows'][0]}-{region['rows'][1]}, cols {region['cols'][0]}-"
            f"{region['cols'][1]} changed on {region['steps_changed']} of {evidence['changing_steps']} steps "
            f"that changed anything ({region['share_of_changing_steps']:.0%}); usually "
            f"{region['typical_cells_per_change']} cells at a time"
        )
        if region["id"] in dependence:
            lines += dependence_lines(dependence[region["id"]])
    if not regular:
        lines.append("- regular: none")
    elif evidence.get("region_sentence"):
        lines.append(evidence["region_sentence"])
    return lines


def _build_clicks(loaded: list[dict[str, Any]], evidence: dict[str, Any], why: str) -> dict[str, Any]:
    """Frame evidence with no block (#15): A = actions and where they landed,
    B = regions of every changed cell, C = rare changes against the clicks."""
    evidence["mode"] = "clicks"
    evidence["why_no_block"] = why
    tracked: dict[int, list[dict[str, Any]]] = {}
    for episode in loaded:
        rows = []
        for step in episode["transitions"]:
            before, after = step["before"], step["after"]
            same_shape = before.shape == after.shape
            changed = (before != after) if same_shape else np.zeros(before.shape, dtype=bool)
            rows.append({
                "step": step["step"], "turn": step["turn"], "action": step["action"], "click": step["click"],
                "n_changed": int(changed.sum()) if same_shape else None,
                "other": np.argwhere(changed), "frame_before": before, "frame_after": after,
            })
        tracked[episode["seed"]] = rows

    changing_steps, boxes, hits, regions = _change_regions(tracked)
    evidence["changing_steps"] = changing_steps
    evidence["regions"] = regions
    evidence["_tracked"] = tracked  # #22: D1 reads the rows; build() drops them

    clicked: Counter = Counter()          # cell -> times clicked, all episodes
    clicked_changed: Counter = Counter()  # cell -> clicks there that changed the screen
    sizes: dict[tuple[int, int], list[int]] = defaultdict(list)  # cell -> cells changed per click
    for rows in tracked.values():
        for row in rows:
            if row["click"] is not None:
                clicked[row["click"]] += 1
                sizes[row["click"]].append(int(row["n_changed"] or 0))
                if row["n_changed"]:
                    clicked_changed[row["click"]] += 1

    events = []
    for index, box in enumerate(boxes):
        if regions[index]["kind"] != "rare":
            continue
        for seed, row, cells in hits[index]:
            size = (box[2] - box[0] + 1) * (box[3] - box[1] + 1)
            click = row["click"]
            event = {
                "region": regions[index]["id"], "rows": [box[0], box[2]], "cols": [box[1], box[3]],
                "seed": seed, "step": row["step"], "action": row["action"], "click": _pos(click),
                "click_inside_region": click is not None
                and box[0] <= click[0] <= box[2] and box[1] <= click[1] <= box[3],
                "cells_changed": int(len(cells)),
            }
            if size <= MAX_GRID_CELLS:
                event["values_before"] = _hex_rows(row["frame_before"], box)
                event["values_after"] = _hex_rows(row["frame_after"], box)
            else:
                pairs = Counter((int(row["frame_before"][r, c]), int(row["frame_after"][r, c])) for r, c in cells)
                event["value_changes"] = [{"from": a, "to": b, "cells": n} for (a, b), n in pairs.most_common(6)]
            events.append(event)
    events.sort(key=lambda e: (e["seed"], e["step"], e["region"]))
    evidence["rare_events"] = events

    links = []
    for region in regions:
        if region["kind"] != "rare":
            continue
        mine = [e for e in events if e["region"] == region["id"]]
        by_cell: Counter = Counter(tuple(e["click"]) for e in mine if e["click"] is not None)
        links.append({
            "region": region["id"], "rows": region["rows"], "cols": region["cols"], "events": len(mine),
            "after_click_at_cell": [
                {"cell": list(cell), "times_clicked": clicked[cell], "times_change_followed": n}
                for cell, n in sorted(by_cell.items(), key=lambda kv: (-kv[1], kv[0]))
            ],
            "after_click_inside_region": sum(1 for e in mine if e["click_inside_region"]),
            "events_without_a_click": sum(1 for e in mine if e["click"] is None),
        })
    evidence["links"] = links
    rare_seeds = {e["seed"] for e in events}

    for seed, rows in tracked.items():
        counts: Counter = Counter()
        cells: Counter = Counter()
        others: Counter = Counter()
        sequence: list[list[int]] = []
        for row in rows:
            if row["click"] is not None:
                counts["changed" if row["n_changed"] else "no_change"] += 1
                cells[row["click"]] += 1
                sequence.append(_pos(row["click"]))
            else:
                others[row["action"]] += 1
            evidence["per_step"].append({
                "seed": seed, "step": row["step"], "turn": row["turn"], "action": row["action"],
                "block_before": None, "block_after": None, "move": "click" if row["click"] is not None else "none",
                "cells_changed": row["n_changed"], "cells_changed_outside_block": row["n_changed"],
                "regions_changed": [regions[i]["id"] for i, box in enumerate(boxes) if len(_in_box(row["other"], box))]
                if len(row["other"]) else [],
                "click": _pos(row["click"]),
            })
        evidence["episodes"].append({
            "seed": seed, "steps": len(rows), "clicks": sum(cells.values()),
            "clicks_changed": counts["changed"], "clicks_no_change": counts["no_change"],
            "cells_clicked": len(cells), "clicks_in_order": sequence,
            "clicked_most": [{"cell": list(c), "times": n} for c, n in cells.most_common(6)],
            "other_actions": dict(sorted(others.items())),
            "rare_changes": sum(1 for e in events if e["seed"] == seed),
        })
    evidence["clicks"] = [
        {"cell": list(cell), "times": n, "changed": clicked_changed[cell],
         "cells_changed_median": int(np.median(sizes[cell]))}
        for cell, n in sorted(clicked.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    evidence["clicked_without_rare_change"] = sorted(
        e["seed"] for e in evidence["episodes"] if e["clicks_changed"] and e["seed"] not in rare_seeds
    )
    return evidence


def _move_kind(row: dict[str, Any], step_length: int | None) -> str:
    if row["before"] is None or row["after"] is None:
        return "unknown"
    if not row["moved"]:
        return "blocked" if row["action"].startswith("ACTION") else "none"
    length = abs(row["after"][0] - row["before"][0]) + abs(row["after"][1] - row["before"][1])
    return "moved" if length == step_length and row["action"].startswith("ACTION") else "jump"


# ---------------------------------------------------------------------------
# Report section (what the Meta LLM reads) and the per-step file
# ---------------------------------------------------------------------------


def _cell(point: Any) -> str:
    return "?" if point is None else f"({point[0]},{point[1]})"


def _path_text(path: list[list[int]]) -> str:
    shown = " > ".join(_cell(p) for p in path[:MAX_PATH_POINTS])
    if len(path) > MAX_PATH_POINTS:
        shown += f" > ... ({len(path) - MAX_PATH_POINTS} more positions; last {_cell(path[-1])})"
    return shown


def render(evidence: dict[str, Any], version: str = "") -> str:
    """The Frame evidence section of the Analyze report. Observations only."""
    head = (f"FRAME EVIDENCE{' for ' + version if version else ''} ({evidence['n_episodes']} episodes, "
            f"{evidence['n_steps']} steps). Measured by plain code from the saved frames, by comparing each "
            "frame with the one before it. Positions are (row, col); row 0 is the top.")
    if evidence.get("mode") == "clicks":
        return _render_clicks(evidence, head)
    block = evidence.get("block")
    if not block:
        return head + "\n" + evidence.get("note", "no moving block was found in the frames")
    lines = [
        head,
        f"The block that moves when the player acts is {block['height']}x{block['width']} cells "
        f"(pattern, one hex digit per cell: {' / '.join(block['pattern'])}). Its position is its top-left "
        f"cell. A normal move shifts it {block['typical_move_cells']} cells.",
        "",
        "A. PLAYER MOVEMENT",
    ]
    for episode in evidence["episodes"]:
        lines += _block_episode_lines(evidence, episode)
    lines.append("- all episodes, times the block was on each cell: " + ", ".join(
        f"{_cell(v['cell'])} {v['times']}" for v in evidence["visits"]))
    never = evidence["open_cells_never_visited"]
    lines.append("- open cells never visited (one normal move from a visited or open cell, showing only what "
                 "the block leaves behind): " + (", ".join(_cell(p) for p in never) if never else "none"))

    lines += ["", "B. OTHER ON-SCREEN CHANGES (cells that changed and are not the block's old or new position)"]
    regular = [r for r in evidence["regions"] if r["kind"] == "regular"]
    rare = [r for r in evidence["regions"] if r["kind"] == "rare"]
    lines += _regular_lines(evidence, regular)
    events = evidence["rare_events"]
    if not events:
        lines.append("- rare: none")
    else:
        lines.append(f"- rare: {len(events)} change(s) in {len(rare)} region(s):")
        for region in rare:
            lines.append(f"    {region['id']}: rows {region['rows'][0]}-{region['rows'][1]}, cols "
                         f"{region['cols'][0]}-{region['cols'][1]}: changed on {region['steps_changed']} step(s)")
        for event in events[:MAX_EVENTS_SHOWN]:
            lines.append(_event_text(event))
        if len(events) > MAX_EVENTS_SHOWN:
            lines.append(f"    ... {len(events) - MAX_EVENTS_SHOWN} more rare changes, counted in part C")

    lines += ["", "C. RARE CHANGES AND THE BLOCK'S POSITION"]
    if not events:
        lines.append("- no rare change in these episodes")
    for link in evidence["links"]:
        lines.append(f"- {link['region']} (rows {link['rows'][0]}-{link['rows'][1]}, cols {link['cols'][0]}-"
                     f"{link['cols'][1]}), {link['events']} change(s):")
        for item in link["after_block_entered_cell"]:
            lines.append(f"    the block entered {_cell(item['cell'])} on {item['times_entered']} step(s) in "
                         f"all episodes; this region changed on {item['times_change_followed']} of them")
        if link["events_without_a_normal_move"]:
            lines.append(f"    {link['events_without_a_normal_move']} change(s) came on steps where the block "
                         "did not make a normal move (blocked, jumped, or restarted)")
    quiet = evidence["moved_without_rare_change"]
    lines.append("- episodes where the block moved and no rare change happened: "
                 + (", ".join(f"seed {s}" for s in quiet) if quiet else "none"))
    return "\n".join(lines)


def _block_episode_lines(evidence: dict[str, Any], episode: dict[str, Any]) -> list[str]:
    """Part A's lines for one episode, when a block moves."""
    lines = [
        f"- seed {episode['seed']}: {episode['steps']} steps: {episode['moved']} moved the block, "
        f"{episode['blocked']} were blocked (action taken, block did not move), {episode['jumps']} jump(s) "
        f"(block re-appeared elsewhere); {episode['cells_visited']} cells visited; start "
        f"{_cell(episode['start'])}, final {_cell(episode['final'])}" + _cleared_text(evidence, episode["seed"]),
        f"    path: {_path_text(episode['path'])}",
    ]
    if episode["blocked_moves"]:
        lines.append("    blocked most: " + ", ".join(
            f"{b['action']} at {_cell(b['at'])} x{b['times']}" for b in episode["blocked_moves"]))
    return lines


def _click_episode_lines(evidence: dict[str, Any], episode: dict[str, Any]) -> list[str]:
    """Part A's lines for one episode, when the actions are clicks."""
    others = ", ".join(f"{a} x{n}" for a, n in episode["other_actions"].items())
    lines = [
        f"- seed {episode['seed']}: {episode['steps']} steps: {episode['clicks']} clicks "
        f"({episode['clicks_changed']} changed the screen, {episode['clicks_no_change']} changed nothing) on "
        f"{episode['cells_clicked']} distinct cells" + (f"; other steps: {others}" if others else "")
        + _cleared_text(evidence, episode["seed"])
    ]
    if episode["clicks_in_order"]:
        lines.append(f"    clicks in order: {_path_text(episode['clicks_in_order'])}")
    if episode["clicked_most"]:
        lines.append("    clicked most: " + ", ".join(
            f"{_cell(c['cell'])} x{c['times']}" for c in episode["clicked_most"]))
    return lines


def episode_lines(evidence: dict[str, Any], seed: Any) -> tuple[list[str], int]:
    """#20 (Fix C): part A's lines for one seed, exactly as render() writes
    them, and the episode's number of steps. ([], 0) if the evidence has no
    per-episode part (no moving block found) or no such seed."""
    if evidence.get("mode") != "clicks" and not evidence.get("block"):
        return [], 0
    for episode in evidence.get("episodes") or []:
        if episode["seed"] == seed:
            lines = (_click_episode_lines if evidence.get("mode") == "clicks" else _block_episode_lines)(
                evidence, episode)
            return lines, int(episode["steps"])
    return [], 0


def _cleared_text(evidence: dict[str, Any], seed: Any) -> str:
    """#17: the clearing step, shown only as its step number."""
    step = next((c["step"] for c in evidence.get("cleared") or [] if c["seed"] == seed), None)
    return "" if step is None else f"; level cleared at step {step}"


VALUES_LEFT_OUT = "; cell values left out (the attempt that cleared the level)"


def _event_text(event: dict[str, Any]) -> str:
    move = {"moved": "moved", "blocked": "did not move", "jump": "jumped", "none": "did not move",
            "unknown": "position unknown"}[event["block_move"]]
    text = (f"    {event['region']} seed {event['seed']} step {event['step']}: after {event['action']}, block "
            f"{_cell(event['block_before'])} -> {_cell(event['block_after'])} ({move}); "
            f"{event['cells_changed']} cells changed")
    if event.get("values_left_out"):
        text += VALUES_LEFT_OUT
    elif "values_before" in event:
        text += f"; values before {'/'.join(event['values_before'])} after {'/'.join(event['values_after'])}"
    else:
        text += "; " + ", ".join(f"{c['cells']} cells {c['from']:x}->{c['to']:x}" for c in event["value_changes"])
    if event.get("cell_stepped_onto_before"):
        text += f"; the cell stepped onto held {'/'.join(event['cell_stepped_onto_before'])} before"
    return text


def _render_clicks(evidence: dict[str, Any], head: str) -> str:
    """Parts A-C when there is no block (#15). Observations only."""
    lines = [
        head,
        f"No single block moves when the player acts ({evidence['why_no_block']}). Part A reports each action "
        "and, for a click, where it landed: (row, col) = (y, x) of the click.",
        "",
        "A. ACTIONS AND WHERE THEY LANDED",
    ]
    for episode in evidence["episodes"]:
        lines += _click_episode_lines(evidence, episode)
    shown = evidence["clicks"][:MAX_CLICK_CELLS]
    lines.append("- all episodes, times each cell was clicked (of which changed the screen; median cells "
                 "changed per click): " + (", ".join(
                     f"{_cell(c['cell'])} {c['times']} ({c['changed']}; {c['cells_changed_median']})"
                     for c in shown) or "none"))
    if len(evidence["clicks"]) > MAX_CLICK_CELLS:
        lines.append(f"    ... {len(evidence['clicks']) - MAX_CLICK_CELLS} more cells")

    lines += ["", "B. ON-SCREEN CHANGES (every changed cell; there is no block to set apart)"]
    regular = [r for r in evidence["regions"] if r["kind"] == "regular"]
    rare = [r for r in evidence["regions"] if r["kind"] == "rare"]
    lines += _regular_lines(evidence, regular)
    events = evidence["rare_events"]
    if not events:
        lines.append("- rare: none")
    else:
        lines.append(f"- rare: {len(events)} change(s) in {len(rare)} region(s):")
        for region in rare:
            lines.append(f"    {region['id']}: rows {region['rows'][0]}-{region['rows'][1]}, cols "
                         f"{region['cols'][0]}-{region['cols'][1]}: changed on {region['steps_changed']} step(s)")
        for event in events[:MAX_EVENTS_SHOWN]:
            text = (f"    {event['region']} seed {event['seed']} step {event['step']}: after {event['action']}"
                    + (f" at {_cell(event['click'])}" if event["click"] is not None else "")
                    + f"; {event['cells_changed']} cells changed")
            if event.get("values_left_out"):
                text += VALUES_LEFT_OUT
            elif "values_before" in event:
                text += f"; values before {'/'.join(event['values_before'])} after {'/'.join(event['values_after'])}"
            else:
                text += "; " + ", ".join(f"{c['cells']} cells {c['from']:x}->{c['to']:x}"
                                         for c in event["value_changes"])
            lines.append(text)
        if len(events) > MAX_EVENTS_SHOWN:
            lines.append(f"    ... {len(events) - MAX_EVENTS_SHOWN} more rare changes, counted in part C")

    lines += ["", "C. RARE CHANGES AND THE CLICKS BEFORE THEM"]
    if not events:
        lines.append("- no rare change in these episodes")
    for link in evidence["links"]:
        lines.append(f"- {link['region']} (rows {link['rows'][0]}-{link['rows'][1]}, cols {link['cols'][0]}-"
                     f"{link['cols'][1]}), {link['events']} change(s); {link['after_click_inside_region']} of them "
                     "right after a click inside the region:")
        for item in link["after_click_at_cell"][:MAX_EVENTS_SHOWN]:
            lines.append(f"    after a click at {_cell(item['cell'])}: {item['times_change_followed']} of the "
                         f"{item['times_clicked']} click(s) there in all episodes")
        if len(link["after_click_at_cell"]) > MAX_EVENTS_SHOWN:
            lines.append(f"    ... {len(link['after_click_at_cell']) - MAX_EVENTS_SHOWN} more clicked cells")
        if link["events_without_a_click"]:
            lines.append(f"    {link['events_without_a_click']} change(s) came on steps that were not clicks "
                         "(another action, or a restart)")
    quiet = evidence["clicked_without_rare_change"]
    lines.append("- episodes where clicks changed the screen and no rare change happened: "
                 + (", ".join(f"seed {s}" for s in quiet) if quiet else "none"))
    return "\n".join(lines)


STEP_COLUMNS = ("seed", "step", "turn", "action", "block_before", "block_after", "move", "cells_changed",
                "cells_changed_outside_block", "regions_changed", "click")


def write_per_step(evidence: dict[str, Any], trajectory_paths: dict[int, str]) -> list[str]:
    """The full per-step table, one CSV next to each trajectory."""
    written = []
    for seed, path in trajectory_paths.items():
        out = os.path.splitext(path)[0] + ".frame_steps.csv"
        with open(out, "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(STEP_COLUMNS)
            for row in evidence["per_step"]:
                if row["seed"] != seed:
                    continue
                writer.writerow([
                    row["seed"], row["step"], row["turn"], row["action"],
                    "" if row["block_before"] is None else f"{row['block_before'][0]},{row['block_before'][1]}",
                    "" if row["block_after"] is None else f"{row['block_after'][0]},{row['block_after'][1]}",
                    row["move"], row["cells_changed"], row["cells_changed_outside_block"],
                    " ".join(row["regions_changed"]),
                    "" if row.get("click") is None else f"{row['click'][0]},{row['click'][1]}",
                ])
        written.append(out.replace(os.sep, "/"))
    return written
