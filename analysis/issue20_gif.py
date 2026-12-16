"""Issue #20: one animated GIF of the whole ft09 Fix C run, to show what happened.

As #17's (analysis/issue17_gif.py, whose board, captions and timing it
reuses): per round, that round's version replays its best episode on the
board (left, ring = click) next to the score chart, which fills in round by
round with #16's and #17's means for comparison (right); then the gate's
decision; a closing frame sums up the run. Everything shown is read from the
run's archive, trajectories and frames; nothing is re-run.

    python -m analysis.issue20_gif    # -> results/issue20/figures/ft09_run_story.gif
"""

from __future__ import annotations

import os
import textwrap
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from PIL import Image  # noqa: E402

from analysis import issue16_report as report16  # noqa: E402
from analysis.evolution import DECISION_STYLE  # noqa: E402
from analysis.figures import SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, _style  # noqa: E402
from analysis.issue17_gif import (DPI, END_MS, GATE_MS, INTRO_MS, PANELS, SIZE, STEP_MS, best_episode,  # noqa: E402
                                  draw_board, gate_caption, round_caption)
from analysis.issue20_report import FIG_DIR, GAME, OVERLAY, ROOTS  # noqa: E402
from evolve.action_loop import load_frames, read_records  # noqa: E402
from evolve.replay import tool_calls  # noqa: E402

OUT = f"{FIG_DIR}/{GAME}_run_story.gif"
ROOT = ROOTS["#20"]


def replay_steps(episode: dict[str, Any]) -> tuple[np.ndarray, list[tuple[int, dict[str, Any] | None]]]:
    frames = load_frames(report16._local(episode["frames"], ROOT))
    actions = [a for r in tool_calls(read_records(report16._local(episode["trajectory"], ROOT)))
               for a in r.get("actions") or []]
    picks = sorted(set(np.linspace(0, len(actions) - 1, min(PANELS - 1, len(actions))).round().astype(int)))
    steps = [(int(actions[i]["frame_before"]), actions[i]) for i in picks]
    steps.append((len(frames) - 1, None))
    return frames, steps


def draw_chart(axes: plt.Axes, rows: list[dict[str, Any]], others: dict[str, list[dict[str, Any]]], upto: int,
               show_current: bool) -> None:
    _style(axes, grid_axis="y")
    last = max(r["round"] for r in rows)
    if 0 <= upto <= last:   # the round being played
        axes.axvspan(upto - 0.45, upto + 0.45, color="#efeee9", zorder=0)
    for run, data in others.items():
        shown = [r for r in data if r["round"] <= min(upto, last)]
        axes.plot([r["round"] for r in shown], [r["score_mean"] for r in shown], color=TEXT_SECONDARY, linewidth=1.1,
                  markersize=5, markerfacecolor=SURFACE, zorder=3, **OVERLAY[run])
    for row in rows:
        if row["round"] > upto or (row["round"] == upto and not show_current):
            continue
        style = DECISION_STYLE[row["decision"]]
        scores = [row["scores"][s] for s in sorted(row["scores"])]
        axes.scatter(row["round"] + np.linspace(-0.16, 0.16, len(scores)), scores, s=18, color=style["colour"],
                     alpha=0.4, edgecolors="none", zorder=4)
        axes.scatter([row["round"]], [row["score_mean"]], s=120, marker=style["marker"], color=style["colour"],
                     edgecolors=SURFACE, linewidths=2, zorder=5)
        axes.annotate(f"{row['version']} {row['score_mean']:.2f}\n{row['clears']}/{row['n']} clear",
                      (row["round"], row["score_mean"]), textcoords="offset points", xytext=(10, -4),
                      fontsize=8, color=TEXT_PRIMARY, va="top")
    axes.set_xticks(range(last + 1))
    axes.set_xticklabels([f"r{i}" for i in range(last + 1)], fontsize=8)
    axes.set_xlim(-0.6, last + 1.1)
    axes.set_ylim(-0.04, 1.12)
    axes.set_ylabel("score (1 = Level 1 cleared)", fontsize=8.5, color=TEXT_PRIMARY)
    axes.set_title("mean score per round (dots = seeds 1-5)", fontsize=9.5, color=TEXT_PRIMARY, loc="left")
    handles = [Line2D([], [], marker=s["marker"], linestyle="none", color=s["colour"], markersize=7, label=s["label"])
               for s in DECISION_STYLE.values()]
    handles += [Line2D([], [], color=TEXT_SECONDARY, markerfacecolor=SURFACE, label=label, **OVERLAY[run])
                for run, label in (("#16", "#16 (no fix)"), ("#17", "#17 (Fix B)"))]
    axes.legend(handles=handles, frameon=False, fontsize=7.5, loc="upper left", ncol=2)


def frame(rows: list[dict[str, Any]], others: dict[str, list[dict[str, Any]]], upto: int, show_current: bool,
          heading: str, grid: np.ndarray, action: dict[str, Any] | None, board_title: str, caption: str) -> Image.Image:
    figure = plt.figure(figsize=SIZE, dpi=DPI, facecolor=SURFACE)
    layout = figure.add_gridspec(2, 2, width_ratios=[1, 1.45], height_ratios=[1, 0.27], left=0.03, right=0.97,
                                 top=0.89, bottom=0.03, wspace=0.12, hspace=0.18)
    board = figure.add_subplot(layout[0, 0])
    draw_board(board, grid, action)
    board.set_title(board_title, fontsize=9, color=TEXT_PRIMARY, loc="left")
    draw_chart(figure.add_subplot(layout[0, 1]), rows, others, upto, show_current)
    text = figure.add_subplot(layout[1, :])
    text.axis("off")
    text.text(0, 1, "\n".join(textwrap.wrap(caption, 125)), fontsize=9.5, color=TEXT_PRIMARY, va="top",
              transform=text.transAxes)
    figure.suptitle(heading, x=0.03, ha="left", fontsize=12.5, color=TEXT_PRIMARY, fontweight="bold")
    figure.canvas.draw()
    image = Image.fromarray(np.asarray(figure.canvas.buffer_rgba())[..., :3])
    plt.close(figure)
    return image


def main() -> int:
    archives = {run: report16.load_archive(path) for run, path in ROOTS.items()}
    archive = archives["#20"]
    rows = report16.round_rows(archive)
    others = {run: report16.round_rows(archives[run]) for run in ("#16", "#17")}
    by_version = {r["version"]: r for r in rows}
    edits = {e["round"]: e for e in report16.edit_rows(ROOT, archive)}
    rounds = {r["round"]: r for r in archive["rounds"]}
    last = max(r["round"] for r in rows)
    images: list[Image.Image] = []
    durations: list[int] = []

    def add(image: Image.Image, ms: int) -> None:
        images.append(image)
        durations.append(ms)

    first = load_frames(report16._local(archive["versions"][0]["episodes"][0]["frames"], ROOT))[0]
    add(frame(rows, others, -1, False, f"{GAME}: evolving the game-playing harness (issue #20, Fix C)", first, None,
              f"{GAME} Level 1, start of the game",
              "Each round, a Meta LLM edits the current best harness (prompt + skills), the new version plays 5 games "
              "(seeds 1-5), and a gate keeps it only if it scores better than its parent. Fix C: the Meta LLM is told "
              "to trust what was measured from the game over the player's own notes, and each game's measured facts "
              f"come before its notes. {last} rounds, Qwen3.8-27B for player and Meta. Grey lines = #16 (no fix) and "
              "#17 (Fix B), the same loop."), INTRO_MS)

    for entry in archive["versions"]:
        row = by_version[entry["version"]]
        parent_mean = by_version[row["parent"]]["score_mean"] if row["parent"] in by_version else None
        episode = best_episode(entry)
        frames, steps = replay_steps(episode)
        heading = f"{GAME} (#20): round {row['round']} of {last}, {row['version']} playing"
        caption = round_caption(row, edits.get(row["round"]), parent_mean)
        for frame_index, action in steps:
            if action is None:
                result = "cleared!" if episode["solved"] else f"not cleared, score {episode['score']:.2f}"
                title = f"{row['version']} seed {episode['seed']} (best of 5): end, {result}"
            else:
                args = action.get("args") or {}
                what = f"click ({args['x']}, {args['y']})" if "x" in args else action["action"]
                title = f"{row['version']} seed {episode['seed']} (best of 5): step {action['action_index']}, {what}"
            add(frame(rows, others, row["round"], False, heading, frames[frame_index], action, title, caption),
                STEP_MS)
        parent_after = rounds[row["round"]].get("parent_after") or row["version"]
        add(frame(rows, others, row["round"], True, f"{GAME} (#20): round {row['round']} of {last}, gate",
                  frames[-1], None, f"{row['version']} seed {episode['seed']}: final board",
                  gate_caption(row, parent_mean, f"parent: {parent_after}")), GATE_MS)

    final = report16.final_parent(archive)
    episodes = [e for v in archive["versions"] for e in v["episodes"]]
    clears = sum(1 for e in episodes if e["solved"])
    clears16 = sum(r["clears"] for r in others["#16"] if r["round"] <= last)
    action_ends = sum(1 for e in episodes if e["end_reason"] == "budget_actions")
    best = by_version[final]
    best_episode_final = best_episode(next(v for v in archive["versions"] if v["version"] == final))
    add(frame(rows, others, last + 1, False, f"{GAME} (#20): result after {last} rounds",
              load_frames(report16._local(best_episode_final["frames"], ROOT))[-1], None,
              f"final parent {final}, seed {best_episode_final['seed']}: end of its best game",
              f"{clears} of {len(episodes)} games cleared Level 1 (#16: {clears16}; #17 with Fix B: 0). Best version: "
              f"{final}, mean {best['score_mean']:.2f}. All {action_ends} games used the 200 actions; under {final} the "
              "player clicks only the 8 tiles, fills the bar (its click budget), gets a game over and starts again, "
              "5-6 times a game. The Meta LLM read the measured evidence over the notes, but still wrote 'the goal is "
              "to fill the bar' into every accepted version."), END_MS)

    os.makedirs(FIG_DIR, exist_ok=True)
    images[0].save(OUT, save_all=True, append_images=images[1:], duration=durations, loop=0, optimize=True)
    print(f"wrote {OUT}: {len(images)} frames, {sum(durations) / 1000:.0f} s, {os.path.getsize(OUT) / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
