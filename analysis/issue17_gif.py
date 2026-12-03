"""Issue #17: one animated GIF of the whole ft09 v5 run, to show what happened.

Per round: that round's version replays its best episode on the board (left,
ring = click) next to the score chart, which fills in round by round with #16's
curve for comparison (right). Then the gate's decision. A closing frame sums up
the run. Everything shown is read from the run's archive, trajectories and
frames; nothing is re-run.

    python -m analysis.issue17_gif    # -> results/issue17/figures/ft09_run_story.gif
"""

from __future__ import annotations

import os
import textwrap
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from PIL import Image

from analysis import issue16_report as report16
from analysis.evolution import DECISION_STYLE
from analysis.figures import SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, _style
from analysis.issue17_report import FIG_DIR, GAME, ROOT16, ROOT17, RUN16
from evolve.action_loop import load_frames, read_records
from evolve.replay import tool_calls

OUT = os.path.join(FIG_DIR, f"{GAME}_run_story.gif")
PANELS = 10                                          # board frames per round
STEP_MS, GATE_MS, INTRO_MS, END_MS = 450, 2800, 4000, 8000
SIZE, DPI = (10.0, 6.0), 90


def best_episode(entry: dict[str, Any]) -> dict[str, Any]:
    """Same pick as the replay figure: fewest actions among clears, else the top score."""
    cleared = [e for e in entry["episodes"] if e["solved"]]
    if cleared:
        return min(cleared, key=lambda e: (e["actions_used"], e["seed"]))
    return max(entry["episodes"], key=lambda e: (e["score"], -e["seed"]))


def replay_steps(episode: dict[str, Any]) -> tuple[np.ndarray, list[tuple[int, dict[str, Any] | None]]]:
    frames = load_frames(report16._local(episode["frames"], ROOT17))
    actions = [a for r in tool_calls(read_records(report16._local(episode["trajectory"], ROOT17)))
               for a in r.get("actions") or []]
    picks = sorted(set(np.linspace(0, len(actions) - 1, min(PANELS - 1, len(actions))).round().astype(int)))
    steps = [(int(actions[i]["frame_before"]), actions[i]) for i in picks]
    steps.append((len(frames) - 1, None))
    return frames, steps


def draw_board(axes: plt.Axes, grid: np.ndarray, action: dict[str, Any] | None) -> None:
    report16._board(axes, grid)
    args = (action or {}).get("args") or {}
    if "x" in args:
        axes.scatter([args["x"]], [args["y"]], s=260, facecolors="none", edgecolors="#ffffff", linewidths=3, zorder=3)
        axes.scatter([args["x"]], [args["y"]], s=260, facecolors="none", edgecolors=TEXT_PRIMARY, linewidths=1.3,
                     zorder=4)


def draw_chart(axes: plt.Axes, rows: list[dict[str, Any]], rows16: list[dict[str, Any]], upto: int,
               show_current: bool) -> None:
    _style(axes, grid_axis="y")
    last = max(r["round"] for r in rows)
    if 0 <= upto <= last:   # the round being played
        axes.axvspan(upto - 0.45, upto + 0.45, color="#efeee9", zorder=0)
    shown16 = [r for r in rows16 if r["round"] <= min(upto, last)]
    axes.plot([r["round"] for r in shown16], [r["score_mean"] for r in shown16], color=RUN16, linewidth=1.2,
              marker="D", markersize=5, markerfacecolor=SURFACE, zorder=3)
    for row in shown16:
        if row["clears"]:
            axes.annotate(f"#16: {row['clears']} clear", (row["round"], row["score_mean"]), textcoords="offset points",
                          xytext=(-9, 0), ha="right", va="center", fontsize=7.5, color=RUN16)
    for row in rows:
        if row["round"] > upto or (row["round"] == upto and not show_current):
            continue
        style = DECISION_STYLE[row["decision"]]
        scores = [row["scores"][s] for s in sorted(row["scores"])]
        axes.scatter(row["round"] + np.linspace(-0.16, 0.16, len(scores)), scores, s=18, color=style["colour"],
                     alpha=0.4, edgecolors="none", zorder=3)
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
    handles.append(Line2D([], [], color=RUN16, marker="D", markerfacecolor=SURFACE, label="#16 (no Fix B)"))
    axes.legend(handles=handles, frameon=False, fontsize=7.5, loc="upper left", ncol=2)


def frame(rows: list[dict[str, Any]], rows16: list[dict[str, Any]], upto: int, show_current: bool, heading: str,
          grid: np.ndarray, action: dict[str, Any] | None, board_title: str, caption: str) -> Image.Image:
    figure = plt.figure(figsize=SIZE, dpi=DPI, facecolor=SURFACE)
    layout = figure.add_gridspec(2, 2, width_ratios=[1, 1.45], height_ratios=[1, 0.27], left=0.03, right=0.97,
                                 top=0.89, bottom=0.03, wspace=0.12, hspace=0.18)
    board = figure.add_subplot(layout[0, 0])
    draw_board(board, grid, action)
    board.set_title(board_title, fontsize=9, color=TEXT_PRIMARY, loc="left")
    draw_chart(figure.add_subplot(layout[0, 1]), rows, rows16, upto, show_current)
    text = figure.add_subplot(layout[1, :])
    text.axis("off")
    text.text(0, 1, "\n".join(textwrap.wrap(caption, 125)), fontsize=9.5, color=TEXT_PRIMARY, va="top",
              transform=text.transAxes)
    figure.suptitle(heading, x=0.03, ha="left", fontsize=12.5, color=TEXT_PRIMARY, fontweight="bold")
    figure.canvas.draw()
    image = Image.fromarray(np.asarray(figure.canvas.buffer_rgba())[..., :3])
    plt.close(figure)
    return image


def round_caption(row: dict[str, Any], edit: dict[str, Any] | None, parent_mean: float | None) -> str:
    if edit is None:
        return f"Round 0: the starting harness {row['version']} plays seeds 1-5. Its scores are the bar every later version must beat."
    written = "; ".join(e.rsplit(" (", 1)[0] for e in edit["written_edits"])
    dropped = sum(edit["dropped_by_check"].values())
    return (f"Round {row['round']}: the Meta LLM read parent {row['parent']}'s episodes (mean {parent_mean:.2f}) and "
            f"wrote {row['version']} with {edit['written']} edit(s): {written}."
            + (f" Validate dropped {dropped} more." if dropped else ""))


def gate_caption(row: dict[str, Any], parent_mean: float | None, parent_after: str) -> str:
    if row["decision"] == "baseline":
        return (f"{row['version']} scored a mean of {row['score_mean']:.2f}, with {row['clears']}/{row['n']} seeds "
                f"cleared. It becomes the first parent.")
    verdict = "ACCEPTED: it becomes the new parent" if row["decision"] == "accepted" else "REJECTED: the parent stays"
    return (f"Gate: {row['version']} scored {row['score_mean']:.2f} vs parent {row['parent']} {parent_mean:.2f}, with "
            f"{row['clears']}/{row['n']} cleared, so it is {verdict} ({parent_after}).")


def main() -> int:
    archive, archive16 = report16.load_archive(ROOT17), report16.load_archive(ROOT16)
    rows, rows16 = report16.round_rows(archive), report16.round_rows(archive16)
    by_version = {r["version"]: r for r in rows}
    edits = {e["round"]: e for e in report16.edit_rows(ROOT17, archive)}
    rounds = {r["round"]: r for r in archive["rounds"]}
    last = max(r["round"] for r in rows)
    images: list[Image.Image] = []
    durations: list[int] = []

    def add(image: Image.Image, ms: int) -> None:
        images.append(image)
        durations.append(ms)

    first = load_frames(report16._local(archive["versions"][0]["episodes"][0]["frames"], ROOT17))[0]
    add(frame(rows, rows16, -1, False, f"{GAME}: evolving the game-playing harness (issue #17, Fix B)", first, None,
              f"{GAME} Level 1, start of the game",
              f"Each round, a Meta LLM edits the current best harness (prompt + skills), the new version plays 5 games "
              f"(seeds 1-5), and a gate keeps it only if it scores better than its parent. Fix B: when a game is "
              f"cleared, the Meta LLM is shown a 'how the clear happened' note. {last} rounds, Qwen3.8-27B for "
              f"player and Meta. Grey line = #16, the same loop without Fix B."), INTRO_MS)

    for entry in archive["versions"]:
        row = by_version[entry["version"]]
        parent_mean = by_version[row["parent"]]["score_mean"] if row["parent"] in by_version else None
        episode = best_episode(entry)
        frames, steps = replay_steps(episode)
        heading = f"{GAME} v5 (#17): round {row['round']} of {last}, {row['version']} playing"
        caption = round_caption(row, edits.get(row["round"]), parent_mean)
        for frame_index, action in steps:
            if action is None:
                result = "cleared!" if episode["solved"] else f"not cleared, score {episode['score']:.2f}"
                title = f"{row['version']} seed {episode['seed']} (best of 5): end, {result}"
            else:
                args = action.get("args") or {}
                what = f"click ({args['x']}, {args['y']})" if "x" in args else action["action"]
                title = f"{row['version']} seed {episode['seed']} (best of 5): step {action['action_index']}, {what}"
            add(frame(rows, rows16, row["round"], False, heading, frames[frame_index], action, title, caption),
                STEP_MS)
        parent_after = rounds[row["round"]].get("parent_after") or row["version"]
        add(frame(rows, rows16, row["round"], True, f"{GAME} v5 (#17): round {row['round']} of {last}, gate",
                  frames[-1], None, f"{row['version']} seed {episode['seed']}: final board",
                  gate_caption(row, parent_mean, f"parent: {parent_after}")), GATE_MS)

    final = report16.final_parent(archive)
    clears = sum(r["clears"] for r in rows)
    clears16 = sum(r["clears"] for r in rows16 if r["round"] <= last)
    episodes = [e for v in archive["versions"] for e in v["episodes"]]
    token_ends = sum(1 for e in episodes if e["end_reason"] == "budget_tokens")
    action_ends = sum(1 for e in episodes if e["end_reason"] == "budget_actions")
    best = by_version[final]
    best_episode_final = best_episode(next(v for v in archive["versions"] if v["version"] == final))
    add(frame(rows, rows16, last + 1, False, f"{GAME} v5 (#17): result after {last} rounds",
              load_frames(report16._local(best_episode_final["frames"], ROOT17))[-1], None,
              f"final parent {final}, seed {best_episode_final['seed']}: end of its best game",
              f"{clears} of {len(episodes)} games cleared Level 1 (#16 without Fix B: {clears16} in the same rounds). "
              f"Best version: {final}, mean {best['score_mean']:.2f}. {action_ends} games used all 200 actions and "
              f"{token_ends} ran out of the 1.2 M-token budget first (every game of the last two rounds). With no clear, Fix B never had a note to show the "
              f"Meta LLM, so this run cannot say whether Fix B helps."), END_MS)

    os.makedirs(FIG_DIR, exist_ok=True)
    images[0].save(OUT, save_all=True, append_images=images[1:], duration=durations, loop=0, optimize=True)
    print(f"wrote {OUT}: {len(images)} frames, {sum(durations) / 1000:.0f} s, {os.path.getsize(OUT) / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
