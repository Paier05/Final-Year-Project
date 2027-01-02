"""Fix G, G2 (issue #27): KEY CHANGES ON THIS LEVEL, in the player's turn
message.

In #25 the ls20 player touched the one square that matters 61 times. Every
time the action record listed the matching change elsewhere on the screen, and
no reply or note ever used it. The record has one line per action for the last
20 actions; this block has one line per screen region, over the whole level,
and stays.

What is listed: the regions that changed on few of the level's actions and
that the block's own move does not explain or, in a game played by clicks, that
are away from the click. Per region: where it is, on which steps it changed,
what those steps had in common (the cell the block entered, or the cell
clicked, and how often the change followed), and the values before and after the
latest change.

Measured from the frames by code: the same block finding, region grouping and
rare/regular split as the Meta LLM's frame evidence (evolve/frame_evidence.py),
with the action record's every-step regions left out first. Observations only:
it never says what a change means, and it knows nothing about any game. The
harness's restarts and the player's RESETs are not listed; a level change
starts the block afresh.

The request (`key_changes_ask`, 2027-01-01, the owner's decision after the
first offline test, where 22 of 26 replies did not use the block): while the
block lists something, the turn message ends by asking the player to begin its
reply with one line on what a listed change could mean and which action would
test it, and to keep that line in its notes. The same words for every game.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import numpy as np

from evolve.frame_diff import ActionRecorder, bbox, box_text, in_box, split_every_step

MAX_LINES = 8
MAX_CHARS = 1500
MAX_STEPS_SHOWN = 6      # step numbers per region, the latest
MAX_PATTERN_CELLS = 64   # larger regions: counts of value changes, not the cells

TITLE = "KEY CHANGES ON THIS LEVEL"
NONE = f"{TITLE}: none so far."
# One neutral line after the turn procedure, the same for every game.
STEP_LINE = "If KEY CHANGES lists something, write in your notes what it could mean and how to test it."
# The end of the turn message while the block lists something.
ASK_LINE = ("Begin your reply with one line that starts with \"KEY CHANGES:\" and says what a listed change could mean and which "
            "action would test it. Put that line in `notes` too.")
ANSWER = "KEY CHANGES:"
PLAYER_ASK_TEXT = ("; while it lists\nsomething, the player is asked to begin its reply with one line on what a change\n"
                   "could mean and which action would test it (fixed too)")
# What the Meta LLM is told the player gets.
PLAYER_TEXT = (", KEY CHANGES ON\nTHIS LEVEL (screen regions that changed on few of the level's actions, with what\n"
               "those actions had in common; measured from the frames; fixed, not part of the\nharness, like the line after "
               "the turn procedure that says to write in the notes\nwhat a listed change could mean)")


def settings(cfg: dict[str, Any]) -> dict[str, Any] | None:
    fix = cfg.get("fix_g") or {}
    if not fix.get("key_changes"):
        return None
    return {"max_lines": int(fix.get("key_changes_max_lines", MAX_LINES)),
            "max_chars": int(fix.get("key_changes_max_chars", MAX_CHARS)),
            "ask": bool(fix.get("key_changes_ask"))}


def player_text(cfg: dict[str, Any]) -> str:
    made = settings(cfg)
    if made is None:
        return ""
    return PLAYER_TEXT[:-1] + PLAYER_ASK_TEXT + ")" if made["ask"] else PLAYER_TEXT


def answered(reply: str) -> bool:
    """Does the reply begin with the line that was asked for? (Markdown marks
    before it are ignored.)"""
    first = next((line for line in reply.splitlines() if line.strip()), "")
    return first.strip().lstrip("*#`>-_ ").upper().startswith(ANSWER)


def every_step_boxes(transitions: list[dict[str, Any]]) -> list[tuple[int, int, int, int]]:
    """The action record's every-step regions, for frames that come without a
    recorder (the offline tests)."""
    recorder = ActionRecorder()
    for t in transitions:
        if t["action"].startswith("ACTION"):
            args = {"x": t["click"][1], "y": t["click"][0]} if t["click"] else None
            recorder.add(t["step"], t["action"], args, t["before"], t["after"])
    return recorder.every_step()


def measure(transitions: list[dict[str, Any]], every_step: list | tuple = ()) -> list[dict[str, Any]]:
    """The listed regions, the rarest first. `transitions`: every frame change
    of the level so far, as frame_evidence.load_transitions gives them."""
    from evolve import frame_evidence as fe  # here: it imports the player loop, which imports this module

    played = [t for t in transitions if t["action"].startswith("ACTION")]
    if not played:
        return []
    clicks = sum(1 for t in played if t["click"] is not None)
    block = None if clicks >= fe.CLICK_SHARE * len(played) else fe.find_block([{"transitions": played}])
    if block is not None:
        # restarts stay in while tracking: they put the block somewhere else
        rows = [dict(r, click=None) for r in fe.track(block, transitions)]
    else:
        rows = []
        for t in transitions:
            same = t["before"].shape == t["after"].shape
            changed = (t["before"] != t["after"]) if same else np.zeros(t["before"].shape, dtype=bool)
            rows.append({"step": t["step"], "action": t["action"], "click": t["click"], "before": None, "after": None,
                         "moved": False, "n_changed": int(changed.sum()) if same else None,
                         "other": np.argwhere(changed), "frame_before": t["before"], "frame_after": t["after"]})
    rows = [r for r in rows if r["action"].startswith("ACTION") and r["n_changed"] is not None]
    for row in rows:
        _every, rest = split_every_step({(int(r), int(c)) for r, c in row["other"]}, list(every_step))
        if row["click"] is not None:
            rest = [cluster for cluster in rest if not in_box(row["click"], bbox(cluster), 1)]
        cells = sorted(cell for cluster in rest for cell in cluster)
        row["other"] = np.array(cells, dtype=int).reshape(-1, 2)
    _n, boxes, hits, regions = fe._change_regions({0: rows})
    lengths = Counter(abs(r["after"][0] - r["before"][0]) + abs(r["after"][1] - r["before"][1]) for r in rows if r["moved"])
    step_length = lengths.most_common(1)[0][0] if lengths else None
    entered = Counter(tuple(r["after"]) for r in rows if r["moved"])
    clicked = Counter(r["click"] for r in rows if r["click"] is not None)
    out = []
    for index, box in enumerate(boxes):
        if regions[index]["kind"] != "rare":
            continue
        mine = [row for _seed, row, _cells in hits[index]]
        by_cell: Counter = Counter()
        other = 0
        for row in mine:
            if row["click"] is not None:
                by_cell[row["click"]] += 1
            elif fe._move_kind(row, step_length) == "moved":
                by_cell[tuple(row["after"])] += 1
            else:
                other += 1
        last = mine[-1]
        total = clicked if block is None else entered
        item = {
            "rows": [box[0], box[2]], "cols": [box[1], box[3]], "steps": [r["step"] for r in mine],
            "kind": "clicks" if block is None else "block",
            "links": [{"cell": list(cell), "times": total[cell], "followed": n}
                      for cell, n in sorted(by_cell.items(), key=lambda kv: (-kv[1], kv[0]))],
            "without_link": other, "actions": dict(Counter(r["action"] for r in mine)),
        }
        if (box[2] - box[0] + 1) * (box[3] - box[1] + 1) <= MAX_PATTERN_CELLS:
            item["before"], item["after"] = fe._hex_rows(last["frame_before"], box), fe._hex_rows(last["frame_after"], box)
        else:
            cells = hits[index][-1][2]
            pairs = Counter((int(last["frame_before"][r, c]), int(last["frame_after"][r, c])) for r, c in cells)
            item["values"] = [[a, b, n] for (a, b), n in pairs.most_common(3)]
        out.append(item)
    out.sort(key=lambda i: (len(i["steps"]), -i["steps"][-1], i["rows"], i["cols"]))
    return out


def _times(n: int) -> str:
    return f"{n} step{'' if n == 1 else 's'}"


def line(item: dict[str, Any], values: bool = True) -> str:
    steps = item["steps"]
    shown = ", ".join(str(s) for s in steps[-MAX_STEPS_SHOWN:])
    text = f"- {box_text([item['rows'][0], item['cols'][0], item['rows'][1], item['cols'][1]])}: changed on {_times(len(steps))} " \
           f"({'latest ' if len(steps) > MAX_STEPS_SHOWN else ''}{shown})."
    for link in item["links"][:2]:
        row, col = link["cell"]
        if item["kind"] == "clicks":
            text += f" You clicked ({col}, {row}) on {_times(link['times'])}, and this region changed on {link['followed']} of them."
        else:
            text += f" The block entered ({row}, {col}) on {_times(link['times'])}, and this region changed on {link['followed']} of them."
    if len(item["links"]) > 2:
        text += f" The other {sum(k['followed'] for k in item['links'][2:])} changes: {len(item['links']) - 2} other cells."
    if item["without_link"]:
        how = "without a click" if item["kind"] == "clicks" else "when the block did not make a normal move"
        text += f" It changed {item['without_link']} time{'' if item['without_link'] == 1 else 's'} {how}."
    if values and "before" in item:
        text += f" Latest: {'/'.join(item['before'])} -> {'/'.join(item['after'])}."
    elif values and item.get("values"):
        text += " Latest: " + ", ".join(f"{a}→{b} ×{n}" for a, b, n in item["values"]) + "."
    return text


def render(items: list[dict[str, Any]], max_lines: int = MAX_LINES, max_chars: int = MAX_CHARS) -> str:
    """The block. Too long: the values go first, from the last line up, then
    whole lines from the end."""
    if not items:
        return NONE
    clicks = items[0]["kind"] == "clicks"
    head = (f"{TITLE} (measured from the frames: regions that changed on few of this level's actions and that "
            + ("are away from the click; clicks as (x, y)" if clicks else
               "the block's own move does not explain; the block = what moves when you act, at its top-left cell (row, col)")
            + ("; values as one hex digit per cell, rows split by /" if any("before" in i for i in items) else "") + ")")
    shown = items[:max_lines]
    plain = 0
    while True:
        lines = [line(item, values=i < len(shown) - plain) for i, item in enumerate(shown)]
        left = len(items) - len(shown)
        text = "\n".join([head] + lines + ([f"({left} more regions)"] if left else []))
        if len(text) <= max_chars or len(shown) == 1 and plain:
            return text[:max_chars]
        if plain < len(shown):
            plain += 1
        else:
            shown = shown[:-1]


def level_transitions(records: list[dict[str, Any]], frames: Any) -> list[dict[str, Any]]:
    """`records`: the action records of the current level, in order."""
    from evolve import frame_evidence as fe

    return fe.load_transitions([{"type": "tool_call", "turn": 0, "actions": records}], frames)
