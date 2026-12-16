"""Stage 1 · Analyze, "How the clear happened" (issue #17, Fix B).

After #16's one ft09 win of v4 (round 4, seed 5) the Meta LLM took the
player's last notes at face value: "progress = 58/64", "the goal is to fill
the bar". Those notes were written before a game over at step 33; the harness
restarted the level and the clear came 4 actions later, with the bar almost
empty. For every cleared episode this module measures, from the trajectory and
the saved frames:

- the clear step;
- the game overs and restarts before it (a game over the harness restarted,
  or a RESET the player called), and how many actions after the last restart
  the clear came (after the episode start if there was none);
- the bar: each region that changed on (almost) every action that changed the
  screen, found by #16's every-step detector (evolve/frame_diff.py) over the
  run's episodes. No screen location is written here. Its fill = its cells
  that differ from the episode's first frame, read from the frame before the
  clearing action and from the frame before the last restart;
- when the player's last notes were written (the step at which the code of
  the turn that set them was written), and whether that was before the last
  restart.

Rules this module keeps (the issue's):

- Observations only: what was measured, not what it means. No goal, no rule,
  no advice.
- It never reports the board at the clear: no cell values, no final frame, no
  diff between the restart and the clear. `final_attempt` gives the steps
  Analyze must hide elsewhere in the Meta LLM's input for the same reason.
- Deterministic, no model. Nothing from GAME_NOTES.md or the scorer.
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np

from evolve.action_loop import load_frames
from evolve.frame_diff import REGION_GAP, ActionRecorder, box_text
from evolve.replay import tool_calls

Box = tuple[int, int, int, int]  # (r0, c0, r1, c1), inclusive

HIDDEN_TEXT = "(left out: written during the attempt that cleared the level)"
_VALUE_PAIRS = re.compile(r" \((?:\d+x -?\d+->-?\d+(?:, )?)+\)")


def _actions(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item for record in tool_calls(records) for item in record.get("actions") or []]


def _clear_index(actions: list[dict[str, Any]]) -> int | None:
    return next((i for i, item in enumerate(actions) if int(item.get("levels_completed") or 0) >= 1), None)


def _frames(episode: dict[str, Any]) -> Any:
    frames = episode["frames"]
    return load_frames(frames) if isinstance(frames, str) else frames


# ---------------------------------------------------------------------------
# The bar
# ---------------------------------------------------------------------------


def episode_bars(records: list[dict[str, Any]], frames: Any) -> list[Box]:
    """Every-step regions of one episode, counted over the actions that
    changed something. The clearing action and a change of frame size are
    left out: the next level's screen is not this level's bar."""
    recorder = ActionRecorder(changing_only=True)
    for item in _actions(records):
        if int(item.get("levels_completed") or 0) >= 1:
            break
        before, after = np.asarray(frames[item["frame_before"]]), np.asarray(frames[item["frame_after"]])
        if before.shape != after.shape:
            continue
        recorder.add(item["action_index"], item["action"], item.get("args"), before, after)
    return recorder.every_step()


def _near(a: Box, b: Box) -> bool:
    return (a[0] - REGION_GAP <= b[2] and b[0] - REGION_GAP <= a[2]
            and a[1] - REGION_GAP <= b[3] and b[1] - REGION_GAP <= a[3])


def merge_boxes(boxes: list[Box]) -> list[Box]:
    """Boxes that overlap or lie within REGION_GAP of each other, as one."""
    merged = [tuple(int(v) for v in box) for box in boxes]
    changed = True
    while changed:
        changed = False
        for i in range(len(merged)):
            for j in range(i + 1, len(merged)):
                if _near(merged[i], merged[j]):
                    a, b = merged[i], merged.pop(j)
                    merged[i] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
                    changed = True
                    break
            if changed:
                break
    return sorted(merged)


def filled(frame: np.ndarray, first: np.ndarray, box: Box) -> int:
    """Cells of `box` in `frame` that differ from the episode's first frame
    (#22: also D1's count at game overs, restarts and clears)."""
    r0, c0, r1, c1 = box
    return int((frame[r0:r1 + 1, c0:c1 + 1] != first[r0:r1 + 1, c0:c1 + 1]).sum())


def bar_regions(episodes: list[dict[str, Any]]) -> list[Box]:
    """The bar(s) over `episodes` ([{"records", "frames"}], frames loaded or a
    path): each episode's every-step regions, merged. Analyze passes every
    episode of the run so far, so a version whose episodes are short (a clear
    in 3 actions) still gets the whole bar."""
    boxes: list[Box] = []
    for episode in episodes:
        boxes.extend(episode_bars(episode["records"], _frames(episode)))
    return merge_boxes(boxes)


# ---------------------------------------------------------------------------
# The facts of one cleared episode
# ---------------------------------------------------------------------------


def facts(records: list[dict[str, Any]], frames: Any, bars: list[Box]) -> dict[str, Any] | None:
    """What the block reports, as data; None when the episode did not clear."""
    actions = _actions(records)
    index = _clear_index(actions)
    if index is None:
        return None
    clear = actions[index]
    clear_step = int(clear["action_index"])
    game_overs: list[int] = []
    restarts: list[dict[str, Any]] = []  # in order; "frame" = the last frame before the restart
    for item in actions[:index]:
        step = int(item["action_index"])
        if item["action"] == "RESET":
            restarts.append({"step": step, "kind": "reset", "frame": int(item["frame_before"])})
        elif item.get("state") == "GAME_OVER":
            game_overs.append(step)
            if item.get("auto_reset_frame") is not None:
                restarts.append({"step": step, "kind": "game over", "frame": int(item["frame_after"])})
    last = restarts[-1] if restarts else None

    # The notes: the turn whose code last changed them, and the step its code
    # was written at (the actions taken before that turn).
    notes, written, steps_before = "", None, 0  # the sandbox starts `notes` empty
    for record in tool_calls(records):
        text = record.get("notes") or ""
        if text != notes:
            notes, written = text, {"turn": int(record["turn"]), "step": int(steps_before)}
        steps_before = int(record.get("actions_used", steps_before))
    # With no restart there is nothing to flag: `notes` starts empty in every
    # episode (evolve/sandbox.py), so no notes can be older than the episode.
    warning = last is not None and written is not None and written["step"] < last["step"]

    first = np.asarray(frames[0])
    at_clear = np.asarray(frames[clear["frame_before"]])
    at_restart = np.asarray(frames[last["frame"]]) if last else None
    measured = []
    for r0, c0, r1, c1 in bars:
        if r1 >= first.shape[0] or c1 >= first.shape[1] or at_clear.shape != first.shape:
            continue
        box = (r0, c0, r1, c1)
        bar = {"rows": [r0, r1], "cols": [c0, c1], "total": (r1 - r0 + 1) * (c1 - c0 + 1),
               "at_clear": filled(at_clear, first, box), "at_restart": None}
        if at_restart is not None and at_restart.shape == first.shape:
            bar["at_restart"] = filled(at_restart, first, box)
        measured.append(bar)
    return {
        "clear_step": clear_step,
        "game_overs": game_overs,
        "restarts": [{"step": r["step"], "kind": r["kind"]} for r in restarts],
        "actions_after_last_restart": clear_step - (last["step"] if last else 0),
        "bars": measured,
        "notes_written": written,
        "notes_warning": bool(warning),
        # steps after the last restart (or the start) up to the clear: the
        # attempt that cleared, whose board Analyze keeps out of the report
        "final_attempt": [last["step"] if last else 0, clear_step],
    }


# ---------------------------------------------------------------------------
# The block the Meta LLM reads
# ---------------------------------------------------------------------------


def _join(steps: list[int]) -> str:
    items = [str(s) for s in steps]
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _pct(part: int, whole: int) -> str:
    return f"{round(100 * part / whole)}%" if whole else "?"


def _restart_text(restart: dict[str, Any]) -> str:
    return (f"the restart after step {restart['step']}" if restart["kind"] == "game over"
            else f"the RESET at step {restart['step']}")


def render(data: dict[str, Any], seed: Any, round_index: Any, version: str) -> list[str]:
    """The block, one line per item. Observations only."""
    lines = [f"How the clear happened (seed {seed}, round {round_index}, {version})",
             f"- Cleared at step {data['clear_step']}."]
    overs, restarts = data["game_overs"], data["restarts"]
    if not overs:
        lines.append("- No game over before the clear.")
    elif len(overs) == 1:
        lines.append(f"- Game over at step {overs[0]}, then restart. 1 game over in this episode.")
    else:
        lines.append(f"- Game over at steps {_join(overs)}, each followed by a restart. "
                     f"{len(overs)} game overs in this episode.")
    resets = [r["step"] for r in restarts if r["kind"] == "reset"]
    if resets:
        lines.append(f"- The player reset the level (RESET) at step{'s' if len(resets) > 1 else ''} {_join(resets)}.")
    n = data["actions_after_last_restart"]
    actions = f"{n} action{'s' if n != 1 else ''}"
    last_word = "last " if len(restarts) > 1 else ""
    if restarts:
        lines.append(f"- Clear came {actions} after the {last_word}restart.")
    else:
        lines.append(f"- Clear came {actions} after the episode start.")
    if not data["bars"]:
        lines.append("- Bar: no region changed on every action that changed the screen, in this run's episodes.")
    for bar in data["bars"]:
        text = (f"- Bar ({box_text((bar['rows'][0], bar['cols'][0], bar['rows'][1], bar['cols'][1]))}) at the "
                f"clear: {bar['at_clear']} / {bar['total']} filled ({_pct(bar['at_clear'], bar['total'])}).")
        if bar["at_restart"] is not None:
            text += (f" At the {last_word}restart: {bar['at_restart']} / {bar['total']} "
                     f"({_pct(bar['at_restart'], bar['total'])}).")
        lines.append(text)
    if data["notes_warning"]:
        last = restarts[-1]
        ended = "ended in game over" if last["kind"] == "game over" else "ended with the RESET"
        lines.append(f"- Warning: the player's last notes were written at step {data['notes_written']['step']}, "
                     f"before {_restart_text(last)}.")
        lines.append(f"  They describe the attempt that {ended}, not the attempt that cleared.")
    return lines


def block(episode: dict[str, Any], bars: list[Box], round_index: Any, version: str) -> dict[str, Any] | None:
    """{"facts", "lines"} for one episode ({"records", "frames", "seed"}),
    None when it did not clear."""
    data = facts(episode["records"], _frames(episode), bars)
    if data is None:
        return None
    return {"facts": data, "lines": render(data, episode.get("seed", episode.get("episode")), round_index, version)}


# ---------------------------------------------------------------------------
# What the rest of the report must not show
# ---------------------------------------------------------------------------


def strip_values(effect: str) -> str:
    """An action's effect line without its before->after value counts."""
    return _VALUE_PAIRS.sub("", effect)


def hide_excerpt(turns: list[dict[str, Any]], records: list[dict[str, Any]], data: dict[str, Any]) -> list[dict[str, Any]]:
    """An excerpt of a cleared episode with nothing that shows its board after
    the last restart: the clearing action is "level cleared at step N", the
    other actions of the attempt that cleared lose their value counts, and the
    player's reply and printed output of a turn in that attempt are left out
    (a reply written after the restart, output printed after it)."""
    restart, clear_step = data["final_attempt"]
    spans: dict[int, tuple[int, int]] = {}  # turn -> (steps before it, steps after it)
    before = 0
    for record in tool_calls(records):
        spans[int(record["turn"])] = (before, int(record.get("actions_used", before)))
        before = int(record.get("actions_used", before))
    out = []
    for turn in turns:
        start, end = spans.get(int(turn["turn"]), (0, 0))
        record = next(r for r in tool_calls(records) if int(r["turn"]) == int(turn["turn"]))
        shown = dict(turn)
        actions = []
        for item, text in zip(record.get("actions") or [], turn.get("actions") or []):
            step = int(item["action_index"])
            if step == clear_step:
                actions.append(f"{item['action']} -> level cleared at step {clear_step}")
            elif step > restart:
                actions.append(f"{item['action']} -> {strip_values(item['effect'])}")
            else:
                actions.append(text)
        shown["actions"] = actions
        if start >= restart:
            shown["reply"] = HIDDEN_TEXT
        if start >= restart or end > restart:
            shown["stdout"] = HIDDEN_TEXT
        out.append(shown)
    return out
