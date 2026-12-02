"""Issue #17: tables and figures from the ft09 v5 run (Fix B), with #16's ft09
v4 run for comparison. No new play; works on a run that is not finished yet
(only the versions already evaluated are drawn).

    python -m analysis.issue17_report     # results/issue17/report.json, results/issue17/figures/

Inputs: runs/ft09-v5 (#17) and runs/ft09-v4 (#16), as copied back from TC1.

Figures:
- ft09_score_per_round.png   seeds 1-5 per version, mean +- spread, gate
                             decision, #16's mean and clears per round
- ft09_seed_scores.png       the score's one part per version and seed
- ft09_cost.png              cost per round; score vs cost per version
- ft09_lineage.png           v0 -> latest, gate decisions, Validate drops by check
- ft09_episode_ends.png      how each episode ended, per round, #17 next to #16
"""

from __future__ import annotations

import json
import os
from collections import Counter
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D

from analysis import issue16_report as report16
from analysis.evolution import DECISION_STYLE, _save
from analysis.figures import ROUND_COLOUR, SLOT3, SURFACE, TEXT_PRIMARY, TEXT_SECONDARY, _style

GAME = "ft09"
OUT_DIR = os.path.join("results", "issue17")
FIG_DIR = os.path.join(OUT_DIR, "figures")
ROOT17 = os.path.join("runs", f"{GAME}-v5")
ROOT16 = os.path.join("runs", f"{GAME}-v4")
RUN16 = TEXT_SECONDARY
END_STYLE = {   # end reason -> label, colour
    "cleared": ("cleared Level 1", SLOT3),
    "budget_actions": ("action budget (200)", ROUND_COLOUR[1]),
    "budget_tokens": ("token budget (1.2 M)", ROUND_COLOUR[0]),
    "budget_turns": ("turn budget", TEXT_SECONDARY),
}


def end_reasons(archive: dict[str, Any]) -> dict[int, Counter]:
    return {v["round"]: Counter("cleared" if e["solved"] else e["end_reason"] for e in v["episodes"])
            for v in archive["versions"]}


def figure_score(rows: list[dict[str, Any]], rows16: list[dict[str, Any]], archive: dict[str, Any], note: str) -> str:
    figure, axes = plt.subplots(figsize=(8.8, 4.8), facecolor=SURFACE)
    _style(axes, grid_axis="y")
    by_version = {r["version"]: r for r in rows}
    steps = [(r["round"], by_version[r["parent_after"]]["score_mean"]) for r in archive["rounds"]]
    xs, ys = zip(*steps)
    axes.step(xs, ys, where="post", color=TEXT_SECONDARY, linewidth=1.2, linestyle=(0, (4, 3)), zorder=2)
    for row in rows:
        style = DECISION_STYLE[row["decision"]]
        scores = [row["scores"][s] for s in sorted(row["scores"])]
        jitter = np.linspace(-0.16, 0.16, len(scores))
        axes.scatter(row["round"] + jitter, scores, s=22, color=style["colour"], alpha=0.4, edgecolors="none", zorder=3)
        axes.errorbar(row["round"], row["score_mean"], yerr=row["score_std"], color=style["colour"], capsize=4,
                      linewidth=1.2, zorder=4)
        axes.scatter([row["round"]], [row["score_mean"]], s=110, marker=style["marker"], color=style["colour"],
                     edgecolors=SURFACE, linewidths=2, zorder=5)
        axes.annotate(f"{row['version']} {row['score_mean']:.2f}\n{row['clears']}/{row['n']} clear",
                      (row["round"], row["score_mean"]), textcoords="offset points", xytext=(10, -4),
                      fontsize=7.5, color=TEXT_PRIMARY, va="top")
    shown16 = [r for r in rows16 if r["round"] <= max(r["round"] for r in rows)]
    axes.plot([r["round"] for r in shown16], [r["score_mean"] for r in shown16], color=RUN16, linewidth=1.2,
              marker="D", markersize=5, markerfacecolor=SURFACE, zorder=3)
    for row in shown16:
        if row["clears"]:   # left of the mark: #17's labels are on the right
            axes.annotate(f"#16: {row['clears']} clear", (row["round"], row["score_mean"]), textcoords="offset points",
                          xytext=(-9, 0), ha="right", va="center", fontsize=7, color=RUN16)
    axes.set_xticks([r["round"] for r in rows])
    axes.set_xticklabels([f"round {r['round']}" for r in rows], fontsize=8)
    axes.set_ylim(-0.04, 1.12)
    axes.set_xlim(-0.4, max(r["round"] for r in rows) + 0.75)
    axes.set_ylabel("goal-progress score (1 = Level 1 cleared)", fontsize=9, color=TEXT_PRIMARY)
    axes.set_title(f"{GAME} v5 (#17): score per round, seeds 1-5 (dots), mean +- spread (large marks)"
                   + (f"\n{note}" if note else ""), fontsize=11, color=TEXT_PRIMARY, loc="left")
    handles = [Line2D([], [], marker=s["marker"], linestyle="none", color=s["colour"], markersize=8, label=s["label"])
               for s in DECISION_STYLE.values()]
    handles.append(Line2D([], [], color=TEXT_SECONDARY, linestyle=(0, (4, 3)), label="parent's mean (score to beat)"))
    handles.append(Line2D([], [], color=RUN16, marker="D", markerfacecolor=SURFACE, label="#16, same round (seeds 1-5)"))
    axes.legend(handles=handles, frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=3)
    return _save(figure, FIG_DIR, f"{GAME}_score_per_round.png")


def figure_episode_ends(archive: dict[str, Any], archive16: dict[str, Any]) -> str:
    ends, ends16 = end_reasons(archive), end_reasons(archive16)
    rounds = sorted(ends)
    figure, axes = plt.subplots(figsize=(8.8, 4.2), facecolor=SURFACE)
    _style(axes, grid_axis="y")
    width = 0.36
    seen = set()
    for offset, data, run in ((-width / 2 - 0.02, ends, "#17"), (width / 2 + 0.02, ends16, "#16")):
        bottom = np.zeros(len(rounds))
        for reason, (label, colour) in END_STYLE.items():
            counts = np.array([data.get(r, Counter())[reason] for r in rounds], dtype=float)
            if not counts.any():
                continue
            seen.add(reason)
            axes.bar(np.array(rounds) + offset, counts, width, bottom=bottom, color=colour, edgecolor=SURFACE,
                     linewidth=1, alpha=1.0 if run == "#17" else 0.45)
            bottom += counts
        for r, total in zip(rounds, bottom):
            axes.text(r + offset, total + 0.1, run, ha="center", fontsize=7.5, color=TEXT_PRIMARY)
    axes.set_xticks(rounds)
    axes.set_xticklabels([f"round {r}" for r in rounds], fontsize=8)
    axes.set_ylim(0, 6)
    axes.set_ylabel("episodes (of 5)", fontsize=9, color=TEXT_PRIMARY)
    axes.set_title(f"{GAME}: how each episode ended, #17 (solid) next to #16 (faded)", fontsize=11,
                   color=TEXT_PRIMARY, loc="left")
    handles = [Line2D([], [], marker="s", linestyle="none", color=colour, markersize=9, label=label)
               for reason, (label, colour) in END_STYLE.items() if reason in seen]
    axes.legend(handles=handles, frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=4)
    return _save(figure, FIG_DIR, f"{GAME}_episode_ends.png")


def main() -> int:
    report16.FIG_DIR = FIG_DIR   # #16's figure functions save to this module-level directory
    archive, archive16 = report16.load_archive(ROOT17), report16.load_archive(ROOT16)
    rows, rows16 = report16.round_rows(archive), report16.round_rows(archive16)
    edits = report16.edit_rows(ROOT17, archive)
    state = json.load(open(os.path.join(ROOT17, "run_state.json"), encoding="utf-8"))
    note = "" if state["status"] == "finished" else \
        f"run {state['status']} at round {state['round']} ({state['stage']}): round {state['round']} not shown yet"
    figures = [
        figure_score(rows, rows16, archive, note),
        report16.figure_seed_scores(GAME, rows, archive),
        report16.figure_cost(GAME, rows, archive, []),
        report16.figure_lineage(GAME, rows, edits),
        figure_episode_ends(archive, archive16),
    ]
    report = {
        "run": ROOT17, "status": state["status"], "round": state["round"], "stage": state["stage"],
        "parent": state["parent_version"], "models": state.get("models"),
        "rounds": rows, "edits": edits,
        "issue16_rounds": [{k: r[k] for k in ("round", "version", "score_mean", "clears", "cost_mean", "decision")}
                           for r in rows16],
        "episode_ends": {"issue17": {r: dict(c) for r, c in end_reasons(archive).items()},
                         "issue16": {r: dict(c) for r, c in end_reasons(archive16).items()}},
        "figures": figures,
    }
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "report.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=1, ensure_ascii=False)
    for path in figures:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
