"""Issue #20: figures for the progress comments and the final report.

    python -m analysis.issue20_figures

- results/issue20/figures/replay_counts.png: the offline replay test's 3 x 3
  table as grouped bars, from the by-eye review (results/issue20/replay/
  review.json; the automatic rule counts are in table.json), plus how many
  outputs use the Fix B block's facts: per count, one bar per condition (A
  #16, B #17 Fix B, C #20 Fix B + C), out of the outputs labelled. Every bar
  carries its count (the green slot is below 3:1 contrast on the surface, so
  the numbers are always shown).

Colours: the project's fixed categorical slots (analysis/figures.py), in
order A, B, C; checked with the dataviz validator (light surface #fcfcfb:
all checks pass, contrast warning on slot 3, hence the labels).
"""

from __future__ import annotations

import json
import os
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from analysis.evolution import _save  # noqa: E402
from analysis.figures import ROUND_COLOUR, SLOT3, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, _style  # noqa: E402

OUT = "results/issue20/figures"
REPLAY = "results/issue20/replay"
CONDITION_COLOUR = {"A": ROUND_COLOUR[0], "B": ROUND_COLOUR[1], "C": SLOT3}
COUNTS = [("bar_only_goal", "\"fill the bar\"\nthe only goal"),
          ("unsupported_game_over_rule", "a game-over rule the\nframes do not support"),
          ("all_claims_match", "all claims match\nthe measured facts"),
          ("uses_block", "uses the clear block's\nmeasured facts")]


def replay_figure(table: dict[str, Any]) -> str:
    rows = table["rows"]
    n = max(r["outputs"] for r in rows.values()) or 1
    figure, axes = plt.subplots(figsize=(9.6, 4.4), facecolor=SURFACE)
    _style(axes, grid_axis="y")
    width = 0.26
    xs = np.arange(len(COUNTS))
    for offset, (condition, row) in zip((-width, 0.0, width), rows.items()):
        values = [row.get(key, 0) for key, _label in COUNTS]
        bars = axes.bar(xs + offset, values, width, color=CONDITION_COLOUR[condition], edgecolor=SURFACE,
                        linewidth=2, zorder=3, label=f"{condition}: {row['name']} ({row['outputs']} outputs)")
        for bar, value in zip(bars, values):
            axes.annotate(f"{value}", (bar.get_x() + bar.get_width() / 2, value), textcoords="offset points",
                          xytext=(0, 3), ha="center", va="bottom", fontsize=9, color=TEXT_PRIMARY)
    axes.set_xticks(xs)
    axes.set_xticklabels([label for _key, label in COUNTS], fontsize=9, color=TEXT_PRIMARY)
    axes.set_ylim(0, n + 1)
    axes.set_yticks(range(0, n + 1, 2 if n > 5 else 1))
    axes.set_ylabel(f"Meta LLM outputs (of {n} per condition)", fontsize=9, color=TEXT_PRIMARY)
    axes.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3, frameon=False, fontsize=8.5,
                labelcolor=TEXT_PRIMARY)
    figure.suptitle("ft09: offline replay of #16's round-5 Meta input (Qwen3.8-27B, temperature 0.3)",
                    fontsize=10.5, color=TEXT_PRIMARY, x=0.02, ha="left")
    axes.set_title("each output read and judged by hand (review.json); nothing here was shown to the Meta LLM",
                   fontsize=8.5, color=TEXT_SECONDARY, loc="left")
    return _save(figure, OUT, "replay_counts.png")


def main() -> None:
    with open(os.path.join(REPLAY, "review.json"), encoding="utf-8") as handle:
        table = json.load(handle)
    print(replay_figure(table))


if __name__ == "__main__":
    main()
